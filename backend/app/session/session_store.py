"""会话持久化存储：JSON 落盘，进程重启后历史不丢失。

uvicorn 的同步端点在线程池中执行，因此读写由一把锁保护；写入走临时文件 +
os.replace 原子替换，避免进程中途退出留下半截 JSON。

每条会话都带 owner：同一份文件里住着多个人的聊天记录，任何一次读写都必须先
证明"这条会话属于你"，否则别人的会话就跟公开目录没区别。
"""
import hashlib
import json
import os
import threading
import uuid
from collections import Counter
from copy import deepcopy
from datetime import datetime

from app.core.calculator_display import calculator_write_enabled, valid_number
from app.core.readonly_display import display_sidecar
from app.core import stream_events as se
from app.core import task_link_clock
from app.core.atomic_write import write_json_atomic
from app.core.limits import MAX_SESSION_MESSAGES
from app.core.owner_backfill import backfill_owner
from app.core.paths import data_root
from app.session.message_time import message_created_now, public_message_created_at


REACTION_EMOJI = frozenset(("❤️", "👍", "👎", "‼️", "😂", "✅"))
REPLY_EXCERPT_CHARS = 500
MAX_TASK_RESULT_RECEIPTS = 2000
# Bound the read-only search; callers must distinguish a partial scan from
# a complete empty result. No new history index or additional stored text.
SEARCH_MAX_QUERY_CHARS = 128
SEARCH_MAX_SESSIONS = 500
SEARCH_MAX_MESSAGES = 4000
SEARCH_MAX_CHARS = 2_000_000
SEARCH_MAX_RESULTS = 50
# Internal association, deliberately absent from the public message projection.
ORDINARY_ANSWER_BINDING = "_ordinary_answer_binding"
ORDINARY_REPLAY_CONTEXT = "_ordinary_replay_context"


class SessionLimitError(ValueError):
    """整份回写的消息条数超过 `MAX_SESSION_MESSAGES`。

    单独一个类型是为了让路由能把它翻成 422：`replace()` 的另一条失败分支是
    "没有这条会话"（返回 False → 404），把"太大了"混进那条路，客户端会把一次
    永远存不下的回写当成会话丢了。
    """


def _default_path() -> str:
    env_path = os.getenv("SESSION_DB_PATH")
    if env_path:
        return os.path.abspath(env_path)
    return os.path.join(data_root(), "data", "sessions.json")


class SessionMessageConflict(ValueError):
    """The requested history edit cannot be safely applied."""


class AutomationMessageConflict(SessionMessageConflict):
    """Do not overwrite an asynchronously published notice."""


class FeedbackMessageAmbiguous(ValueError):
    """A feedback identity aliases multiple rows in one owner history."""


class SessionStore:
    # 只用于两件事：给历史记录补 owner、给 bootstrap 身份起名字。
    # 绝不作为任何方法的默认参数——那样漏传 owner 的调用点会静默以
    # default_user（也就是管理员）身份执行，而这正是本层要堵的洞。
    LEGACY_OWNER = "default_user"

    def __init__(self, path: str = None):
        self.path = os.path.abspath(path or _default_path())
        self._lock = threading.Lock()
        self._sessions = {}
        self._load()

    def _load(self):
        if not os.path.isfile(self.path):
            return
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                data = json.load(f)
        except (ValueError, OSError) as e:
            backup = self.path + ".corrupt"
            try:
                os.replace(self.path, backup)
                print(f"⚠️ 会话文件损坏（{e}），已备份为 {backup}，从空会话开始")
            except OSError:
                print(f"⚠️ 会话文件损坏且无法备份（{e}），从空会话开始")
            return
        if isinstance(data, dict):
            self._sessions = data
        self._backfill_owner()
        # Legacy messages have no action identity. Derive stable refs for
        # unchanged legacy snapshots, without a startup rewrite; the next
        # successful mutation persists them.
        for sid, session in self._sessions.items():
            if not isinstance(session, dict):
                continue
            used = set()
            for index, message in enumerate(session.get("messages") or []):
                if (not isinstance(message, dict)
                        or message.get("role") not in ("user", "assistant")
                        or not isinstance(message.get("content"), str)):
                    continue
                ref = message.get("message_ref")
                if not isinstance(ref, str) or not ref or ref in used:
                    name = json.dumps([sid, index, message["role"], message["content"],
                                       message.get("message_id")], ensure_ascii=False, sort_keys=True)
                    ref = str(uuid.uuid5(uuid.NAMESPACE_URL, "fenver-message-ref:" + name))
                    if ref in used:
                        ref = self._new_ref()
                    message["message_ref"] = ref
                used.add(ref)

    @staticmethod
    def _new_ref():
        return str(uuid.uuid4())

    def _backfill_owner(self):
        """把身份层之前建的会话认给本机管理员：它们确实都是他一个人聊出来的。

        回填的具体规矩（只在真的缺 owner 时发生一次、字段齐了一个字节都不写、
        备份或写回失败一律向上抛）与会话/附件共用一份实现，见
        app/core/owner_backfill.py。

        ⚠️ 本方法是导入期跑的：构造 SessionStore 就等于迁移 $SESSION_DB_PATH
        （未设置时是仓库真实的 data/sessions.json）。见 main.py 里
        `sessions_store = SessionStore()` 那段注释。
        """
        backfill_owner(self._sessions, self.path, entity="会话",
                       legacy_owner=self.LEGACY_OWNER, flush=self._flush)

    def _flush(self):
        # os.replace 只保证原子替换，不保证落盘：写完还在页缓存里，断电/蓝屏
        # 就丢，而 watchdog 会自动拉起，风险更实在。统一走公共函数（fsync 在
        # replace 之前），判据见 tests/test_v024_foundation_contract.py 的静态检查。
        write_json_atomic(self.path, self._sessions)

    @staticmethod
    def _entry(role, content, message_id=None, memory_ids=None, trace=None):
        """规范化单条消息；形状不对就返回 None，由调用方决定丢弃还是拒绝。"""
        if not isinstance(role, str) or not isinstance(content, str):
            return None
        entry = {"role": role, "content": content}
        if message_id:
            entry["message_id"] = str(message_id)
        # 必须保留，否则客户端一次整体回写就会让该条回答失去反馈效力
        if memory_ids:
            entry["memory_ids"] = [str(m) for m in memory_ids]
        # 过程留痕：只认「非空、且每一项是带 kind 的 dict」这份形状。存之前
        # 一律过 compact_trace 再裁一道——这条路径也吃客户端 PUT 回来的整份回写，
        # 不重裁就等于把"客户端能往磁盘塞多大一份 trace"交给对面。老会话没有这个
        # 字段，原样加载、原样回显，一个字节都不动（向后兼容是硬要求）。
        if isinstance(trace, list) and trace:
            steps = [t for t in trace if isinstance(t, dict) and t.get("kind")]
            if steps:
                entry["trace"] = se.compact_trace(steps)
        return entry

    @classmethod
    def _clean(cls, messages: list) -> list:
        """整份回写的逐条清洗。逻辑与 _entry 同源，两处各自演化迟早对不上。"""
        cleaned = []
        for item in messages or []:
            if not isinstance(item, dict):
                continue
            entry = cls._entry(item.get("role"), item.get("content"),
                               item.get("message_id"), item.get("memory_ids"),
                               item.get("trace"))
            if entry is not None:
                cleaned.append(entry)
        return cleaned

    def create(self, model: str, owner: str) -> dict:
        session_id = str(uuid.uuid4())
        now = datetime.now().isoformat()
        with self._lock:
            self._sessions[session_id] = {
                "session_id": session_id,
                "title": "新对话",
                "created_at": now,
                "model": model,
                "messages": [],
                "owner": owner,
            }
            try:
                self._flush()
            except Exception:
                # The atomic writer raises before replacing the file. Do not
                # expose a failed create or commit it with the next mutation.
                del self._sessions[session_id]
                raise
        return {"session_id": session_id, "created_at": now}

    # 对外字段白名单。owner 不在其中：归属是存储内部实现，不是对客户端的承诺，
    # 而它原先会被 GET /v1/sessions/{id} 原样回显（列表侧一直有白名单）。
    SUMMARY_FIELDS = ("session_id", "title", "created_at", "model")
    _OUT_DEFAULTS = {"session_id": "", "title": "新对话", "created_at": "", "model": ""}

    @classmethod
    def _summary(cls, session_id: str, record: dict) -> dict:
        """列表与详情共用的那半份对外字段——白名单只有这一处。"""
        out = {key: record.get(key, cls._OUT_DEFAULTS[key]) for key in cls.SUMMARY_FIELDS}
        # 索引里的 key 才是权威 id：回填前的老记录可能压根没写 session_id 字段
        out["session_id"] = session_id or out["session_id"]
        return out

    @classmethod
    def public(cls, record: dict) -> dict:
        """会话详情的对外形状 = 列表字段 + messages，仅此而已。

        投影放在存储里而不是路由里，是为了让"哪些字段能出门"只有一处可改；
        uploads 那边早就是这个形状（`store.public(record)`）。
        """
        out = cls._summary("", record)
        messages = []
        for message in record.get("messages", []):
            if not isinstance(message, dict):
                messages.append(message)
                continue
            row = {k: v for k, v in message.items()
                   if k not in ("source_epoch", "source_tick", "created_at", ORDINARY_ANSWER_BINDING, ORDINARY_REPLAY_CONTEXT)}
            row["reaction"] = message.get("reaction")
            # Only an existing durable user/assistant row can expose its time.
            # Missing or malformed legacy times are omitted rather than guessed.
            if row.get("role") in ("user", "assistant") and row.get("message_ref"):
                created_at = public_message_created_at(message.get("created_at"))
                if created_at is not None:
                    row["created_at"] = created_at
            messages.append(row)
        out["messages"] = messages
        return out

    def list_summaries(self, owner: str) -> list:
        with self._lock:
            summaries = [self._summary(sid, data)
                         for sid, data in self._sessions.items()
                         if data.get("owner") == owner]
        summaries.sort(key=lambda x: x["created_at"], reverse=True)
        return summaries

    def archived_session_ids(self, owner: str) -> list:
        """Only archive metadata, separate from the legacy catalog and search."""
        with self._lock:
            return sorted(sid for sid, session in self._sessions.items()
                          if isinstance(session, dict) and session.get("owner") == owner
                          and session.get("archived") is True)

    def set_archived(self, session_id: str, owner: str, archived: bool) -> bool:
        """Archive is reversible organization, not a history mutation or deletion.

        Keep legacy clients able to find every session. New clients can filter
        using the separate archive catalog; existing pending task deliveries and
        history revisions continue to refer to the same durable session.
        """
        if not isinstance(archived, bool):
            raise ValueError("archive state must be a boolean")
        with self._lock:
            session = self._sessions.get(session_id)
            if not isinstance(session, dict) or session.get("owner") != owner:
                return False
            if (session.get("archived") is True) == archived:
                return True
            had_flag = "archived" in session
            previous = session.get("archived")
            if archived:
                session["archived"] = True
            else:
                session.pop("archived", None)
            try:
                self._flush()
            except Exception:
                if had_flag:
                    session["archived"] = previous
                else:
                    session.pop("archived", None)
                raise
            return True

    def search_summaries(self, owner: str, query: str) -> dict:
        """Search only the authenticated owner's persisted chat text.

        Return the same public summary shape as the catalog, never matched
        excerpts, trace, memory context or raw records. Search is read-only
        and bounded; complete=False means more history may match.
        """
        if not isinstance(query, str) or not query.strip() or len(query) > SEARCH_MAX_QUERY_CHARS:
            raise ValueError("请输入有效的搜索关键词")
        keyword = query.strip().casefold()
        results = []
        remaining_chars = SEARCH_MAX_CHARS
        remaining_messages = SEARCH_MAX_MESSAGES
        with self._lock:
            candidates = [(sid, data) for sid, data in self._sessions.items()
                          if isinstance(data, dict) and data.get("owner") == owner]
            candidates.sort(key=lambda pair: str(pair[1].get("created_at") or ""), reverse=True)
            for index, (sid, data) in enumerate(candidates):
                if index >= SEARCH_MAX_SESSIONS or len(results) >= SEARCH_MAX_RESULTS:
                    return {"sessions": results, "complete": False}
                title = data.get("title")
                matched = (isinstance(title, str) and keyword in title.casefold()
                           or keyword in sid.casefold())
                if not matched:
                    rows = data.get("messages")
                    if not isinstance(rows, list):
                        rows = []
                    for row in reversed(rows):
                        if remaining_messages <= 0 or remaining_chars <= 0:
                            return {"sessions": results, "complete": False}
                        remaining_messages -= 1
                        if not isinstance(row, dict) or row.get("role") not in ("user", "assistant"):
                            continue
                        content = row.get("content")
                        if not isinstance(content, str):
                            continue
                        excerpt = content[:remaining_chars]
                        remaining_chars -= len(excerpt)
                        if keyword in excerpt.casefold():
                            matched = True
                            break
                        if len(excerpt) < len(content):
                            return {"sessions": results, "complete": False}
                if matched:
                    results.append(self._summary(sid, data))
        return {"sessions": results, "complete": True}

    def get(self, session_id: str, owner: str):
        """只认属主；别人的会话与不存在的会话返回同一个 None，不制造枚举信道。"""
        with self._lock:
            data = self._sessions.get(session_id)
            if not data or data.get("owner") != owner:
                return None
            return json.loads(json.dumps(data))

    def add_message(self, session_id: str, owner: str, role: str, content: str,
                    message_id: str = None, memory_ids: list = None,
                    trace: list = None, *, reply_to: dict = None,
                    source_provider_id: str = None) -> bool:
        return bool(self._append_message(session_id, owner, role, content, message_id,
                                         memory_ids, trace, reply_to=reply_to,
                                         source_provider_id=source_provider_id))

    def add_chat_user_message(self, session_id, owner, content, *, source_provider_id,
                              reply_to=None):
        """Return the exact durable reference, never infer it from message text."""
        return self._append_message(
            session_id, owner, "user", content, reply_to=reply_to,
            source_provider_id=source_provider_id)

    def add_chat_assistant_message(self, session_id, owner, content, message_id,
                                   memory_ids=None, trace=None, *, user_message_ref=None,
                                   reply_to=None, ordinary_status=None, ordinary_replay_admission=None,
                                   calculator_value=None):
        """Persist actual output; only trusted producers may declare ordinary_status.

        A quote retains its existing public relation. For ordinary plain user
        input, keep the exact admitted user receipt and actual terminal status
        privately. This proves association, not the complete model context or
        permission to replace an answer. Missing proof never loses reply text.
        """
        return bool(self._append_message(
            session_id, owner, "assistant", content, message_id, memory_ids, trace,
            reply_to=reply_to, reply_user_ref=user_message_ref,
            ordinary_status=ordinary_status, ordinary_replay_admission=ordinary_replay_admission,
            calculator_value=calculator_value))

    def _append_message(self, session_id, owner, role, content, message_id=None,
                        memory_ids=None, trace=None, *, reply_to=None,
                        source_provider_id=None, reply_user_ref=None, ordinary_status=None,
                        ordinary_replay_admission=None, calculator_value=None):
        entry = self._entry(role, content, message_id, memory_ids, trace)
        if entry is None:
            return False
        if role in ("user", "assistant"):
            entry["message_ref"] = self._new_ref()
        if role == "user" and reply_to is not None:
            entry["reply_to"] = deepcopy(reply_to)
        if role == "user" and isinstance(source_provider_id, str) and source_provider_id:
            entry["source_provider_id"] = source_provider_id
            entry["source_epoch"], entry["source_tick"] = task_link_clock.stamp()
        with self._lock:
            session = self._sessions.get(session_id)
            if session is None or session.get("owner") != owner:
                return False
            if role == "assistant" and reply_to is not None:
                verified = self._verified_assistant_quote(session, reply_user_ref, reply_to)
                if verified is not None:
                    # A replay may only recognize an already server-authored
                    # association, not a client-supplied message_id alone.
                    previous = [m for m in session["messages"] if isinstance(m, dict)
                                and m.get("role") == "assistant"
                                and m.get("reply_user_ref") == reply_user_ref]
                    if previous:
                        if (len(previous) == 1 and previous[0].get("message_id") == entry.get("message_id")
                                and previous[0].get("content") == entry["content"]
                                and previous[0].get("reply_to") == verified):
                            return previous[0].get("message_ref", False)
                        return False
                    entry["reply_to"] = deepcopy(verified)
                    entry["reply_user_ref"] = reply_user_ref
            had_title = "title" in session
            previous_title = session.get("title")
            if role in ("user", "assistant"):
                entry["created_at"] = message_created_now()
            if (role == "assistant" and reply_to is None
                    and ordinary_status in ("completed", "cancelled")):
                proof = self._make_ordinary_answer_binding(
                    session_id, owner, [*session["messages"], entry], entry,
                    reply_user_ref, ordinary_status,
                    calculator_value if calculator_write_enabled() else None)
                if proof is not None:
                    entry[ORDINARY_ANSWER_BINDING] = proof
                    if ordinary_replay_admission is not None:
                        from .ordinary_replay import make_proof
                        replay = make_proof(self, session_id, {**session, "messages": [*session["messages"], entry]},
                                            entry, ordinary_replay_admission)
                        if replay is not None:
                            entry[ORDINARY_REPLAY_CONTEXT] = replay
            session["messages"].append(entry)
            if len(session["messages"]) == 1 and entry["content"]:
                session["title"] = entry["content"][:20]
            try:
                self._flush()
            except Exception:
                # Keep RAM and the previous durable snapshot in agreement:
                # otherwise a later reaction could persist this failed reply.
                session["messages"].pop()
                if had_title:
                    session["title"] = previous_title
                else:
                    session.pop("title", None)
                raise
            return entry.get("message_ref", True)

    @staticmethod
    def _find_ref(session, message_ref):
        matches = [m for m in session.get("messages", [])
                   if isinstance(m, dict) and m.get("message_ref") == message_ref
                   and m.get("role") in ("user", "assistant")
                   and isinstance(m.get("content"), str)]
        return matches[0] if len(matches) == 1 else None

    @classmethod
    def _quote_for_ref(cls, session, message_ref):
        if not isinstance(message_ref, str) or not message_ref:
            return None
        entry = cls._find_ref(session, message_ref)
        if entry is None:
            return None
        content = entry["content"]
        excerpt = content[:REPLY_EXCERPT_CHARS]
        if len(content) > REPLY_EXCERPT_CHARS:
            excerpt += "…"
        return {"message_ref": message_ref, "role": entry["role"], "excerpt": excerpt}

    @classmethod
    def _verified_assistant_quote(cls, session, user_ref, admitted_quote):
        """Only a genuine user append for this exact session and admitted quote
        can authorize linking a generated assistant reply to the same target.
        Called under the session lock or on a private replacement snapshot.
        """
        if not isinstance(user_ref, str) or not user_ref or not isinstance(admitted_quote, dict):
            return None
        target_ref = admitted_quote.get("message_ref")
        if target_ref == user_ref:
            return None
        source = cls._find_ref(session, user_ref)
        if (source is None or source.get("role") != "user"
                or not isinstance(source.get("source_provider_id"), str)
                or not source["source_provider_id"] or source.get("reply_to") != admitted_quote):
            return None
        canonical = cls._quote_for_ref(session, target_ref)
        return canonical if canonical == admitted_quote else None

    @staticmethod
    def _make_ordinary_answer_binding(session_id, owner, messages, answer, user_ref, status,
                                      calculator_value=None):
        """Called under the owner lock (append/read) or on a private PUT snapshot.

        The digest is a consistency check over private server-owned metadata,
        not a signature supplied by a client. Source and answer must both be
        intact, uniquely identified durable rows. Interleaving is permitted;
        adjacency, text matches, and client message IDs alone prove nothing.
        """
        if (status not in ("completed", "cancelled") or not isinstance(user_ref, str)
                or not user_ref or answer.get("role") != "assistant"):
            return None
        answer_ref, message_id = answer.get("message_ref"), answer.get("message_id")
        if (not isinstance(answer_ref, str) or not answer_ref or answer_ref == user_ref
                or not isinstance(message_id, str) or not message_id):
            return None
        source_matches = [(i, row) for i, row in enumerate(messages)
                          if isinstance(row, dict) and row.get("message_ref") == user_ref]
        answer_matches = [(i, row) for i, row in enumerate(messages)
                          if isinstance(row, dict) and row.get("message_ref") == answer_ref]
        if (len(source_matches) != 1 or len(answer_matches) != 1
                or answer_matches[0][1] is not answer
                or source_matches[0][0] >= answer_matches[0][0]
                or sum(isinstance(row, dict) and row.get("message_id") == message_id
                       for row in messages) != 1):
            return None
        source = source_matches[0][1]
        provider, epoch, tick = (source.get("source_provider_id"), source.get("source_epoch"),
                                 source.get("source_tick"))
        excluded = ("reply_to", "reply_user_ref", "task_result_id", "automation_id",
                    "automation_event_id", "attachments", "upload_ids")
        if (source.get("role") != "user" or not isinstance(provider, str) or not provider
                or not isinstance(epoch, str) or not epoch or type(tick) is not int or tick < 0
                or any(key in row for row in (source, answer) for key in excluded)
                or any(not isinstance(row.get("content"), str) or not row["content"].strip()
                       for row in (source, answer))
                or "[附件]" in source["content"]
                or any(public_message_created_at(row.get("created_at")) is None
                       for row in (source, answer))):
            return None
        for row in messages:
            if not isinstance(row, dict) or row is answer:
                continue
            other = row.get(ORDINARY_ANSWER_BINDING)
            if isinstance(other, dict) and other.get("user_message_ref") == user_ref:
                return None
        payload = ["ordinary-answer-association-v1", session_id, owner, status,
                   user_ref, provider, epoch, tick, source["content"], source["created_at"],
                   answer_ref, message_id, answer["content"], answer["created_at"]]
        # Verification must reproduce either stored format even when new writes are off.
        extra = {}
        if status == "completed" and valid_number(calculator_value):
            extra["calculator_value"] = calculator_value
            payload.append(extra)
        digest = hashlib.sha256(json.dumps(payload, ensure_ascii=True,
                                separators=(",", ":")).encode("utf-8")).hexdigest()
        return {"version": 1, "user_message_ref": user_ref, "status": status,
                "binding_digest": digest, **extra}

    @classmethod
    def _verified_ordinary_answer_binding(cls, session_id, owner, messages, answer):
        """Revalidate exact private association; do not reconstruct old rows."""
        saved = answer.get(ORDINARY_ANSWER_BINDING)
        if not isinstance(saved, dict) or type(saved.get("version")) is not int:
            return None
        expected = cls._make_ordinary_answer_binding(
            session_id, owner, messages, answer, saved.get("user_message_ref"), saved.get("status"),
            saved.get("calculator_value"))
        return expected if expected is not None and saved == expected else None

    @classmethod
    def calculator_displays(cls, session_id, owner, session):
        """Project only from the same authorized snapshot as the history revision."""
        cards = {}
        messages = session["messages"]
        for row in messages:
            saved = row.get(ORDINARY_ANSWER_BINDING) if isinstance(row, dict) else None
            if not isinstance(saved, dict) or not valid_number(saved.get("calculator_value")):
                continue
            proof = cls._verified_ordinary_answer_binding(session_id, owner, messages, row)
            if proof is None or proof["status"] != "completed":
                continue
            source = {"version": 1, "type": "Text", "text": f"计算器结果：{proof['calculator_value']}"}
            display = display_sidecar(json.dumps(source, ensure_ascii=False), enabled=True)
            if display is not None:
                cards[row["message_ref"]] = {"message_id": row["message_id"], "readonly_display": display}
        return cards

    def get_ordinary_answer_provenance(self, session_id, owner, assistant_ref, *, base_revision):
        """Internal owner/CAS read only. Complete re-generation admission is separate.

        Cancelled answers are identified as partial, never completed. Historical
        rows without a genuine stored receipt remain unknown; reading cannot
        invent or upgrade their relation.
        """
        if not all(isinstance(value, str) and value for value in
                   (session_id, owner, assistant_ref, base_revision)):
            return None
        with self._lock:
            session = self._sessions.get(session_id)
            if (not isinstance(session, dict) or session.get("owner") != owner
                    or session.get("session_id") not in (None, session_id)
                    or self.history_revision(session_id, session) != base_revision):
                return None
            messages = session.get("messages", [])
            if not isinstance(messages, list):
                return None
            answer = self._find_ref(session, assistant_ref)
            proof = (self._verified_ordinary_answer_binding(session_id, owner, messages, answer)
                     if answer is not None else None)
            if proof is None:
                return None
            source = self._find_ref(session, proof["user_message_ref"])
            return {"user_message_ref": proof["user_message_ref"], "status": proof["status"],
                    "source_provider_id": source["source_provider_id"]}

    @classmethod
    def _prune_ordinary_answer_bindings(cls, session_id, owner, messages):
        # Decide from the same pre-prune snapshot: two conflicting proofs must
        # not become valid merely because the first invalid entry was removed.
        invalid = [row for row in messages if isinstance(row, dict)
                   and ORDINARY_ANSWER_BINDING in row
                   and cls._verified_ordinary_answer_binding(session_id, owner, messages, row) is None]
        for row in invalid:
            row.pop(ORDINARY_ANSWER_BINDING, None)

    def resolve_reply(self, session_id: str, owner: str, message_ref: str):
        """Resolve an immutable, bounded quote in the caller's own conversation."""
        with self._lock:
            session = self._sessions.get(session_id)
            if not session or session.get("owner") != owner:
                return None
            return self._quote_for_ref(session, message_ref)

    @staticmethod
    def task_result_ref(session_id, owner, task_id):
        return str(uuid.uuid5(uuid.NAMESPACE_URL, json.dumps(
            ["fenver-task-result", owner, session_id, task_id], ensure_ascii=False)))

    def publish_task_result(self, session_id, owner, task_id, answer):
        """Append the real task result once; a durable receipt survives retries."""
        ref = self.task_result_ref(session_id, owner, task_id)
        with self._lock:
            session = self._sessions.get(session_id)
            if session is None or session.get("owner") != owner:
                return "session_missing", None
            before = session.get("task_result_receipts")
            receipts = before if isinstance(before, dict) else {}
            if before is not None and not isinstance(before, dict):
                return "conflict", None
            if task_id in receipts:
                return ("published", ref) if receipts[task_id] == ref else ("conflict", None)
            # A matching ID without the receipt is not proof of publication
            # (client history can contain untrusted assistant message IDs).
            if any(isinstance(m, dict) and (
                    m.get("message_ref") == ref or m.get("message_id") == ref
                    or m.get("task_result_id") == task_id) for m in session["messages"]):
                return "conflict", None
            if len(receipts) >= MAX_TASK_RESULT_RECEIPTS or len(session["messages"]) >= MAX_SESSION_MESSAGES:
                return "capacity", None
            session["messages"].append({
                "role": "assistant", "content": answer, "message_id": ref,
                "message_ref": ref, "task_result_id": task_id,
                "created_at": message_created_now(),
            })
            session["task_result_receipts"] = {**receipts, task_id: ref}
            try:
                self._flush()
            except Exception:
                session["messages"].pop()
                if before is None:
                    session.pop("task_result_receipts", None)
                else:
                    session["task_result_receipts"] = before
                raise
            return "published", ref

    def resolve_task_followup(self, session_id, owner, message_ref):
        """Read a unique actual user message with optional server provenance."""
        with self._lock:
            session = self._sessions.get(session_id)
            if not session or session.get("owner") != owner:
                return None
            entry = self._find_ref(session, message_ref)
            if entry is None or entry["role"] != "user":
                return None
            return {"content": entry["content"], "provider_id": entry.get("source_provider_id"),
                    "source_epoch": entry.get("source_epoch"), "source_tick": entry.get("source_tick")}

    def set_reaction(self, session_id: str, owner: str, message_ref: str, emoji):
        """Set or clear the caller's own single reaction; never model feedback."""
        if emoji is not None and emoji not in REACTION_EMOJI:
            raise ValueError("不支持的表情")
        with self._lock:
            session = self._sessions.get(session_id)
            if not session or session.get("owner") != owner:
                return None
            entry = self._find_ref(session, message_ref)
            if entry is None:
                return None
            previous = entry.get("reaction")
            if previous != emoji:
                had_value = "reaction" in entry
                if emoji is None:
                    entry.pop("reaction", None)
                else:
                    entry["reaction"] = emoji
                try:
                    self._flush()
                except Exception:
                    if had_value:
                        entry["reaction"] = previous
                    else:
                        entry.pop("reaction", None)
                    raise
            return {"message_ref": message_ref, "reaction": emoji}

    def _find_unique_message_locked(self, message_id: str, owner: str):
        located = None
        for sid, session in self._sessions.items():
            if session.get("owner") != owner:
                continue
            for msg in session.get("messages", []):
                if isinstance(msg, dict) and msg.get("message_id") == message_id:
                    if located is not None:
                        raise FeedbackMessageAmbiguous()
                    located = {"session_id": sid, "message": deepcopy(msg)}
        return located

    def find_message(self, message_id: str, owner: str):
        """Legacy owned lookup; never choose an ambiguous identity."""
        if not message_id:
            return None
        with self._lock:
            return self._find_unique_message_locked(message_id, owner)

    def find_scoped_feedback_message(self, session_id, owner, message_ref, message_id):
        if not all(isinstance(v, str) and v.strip() for v in (session_id, message_ref, message_id)):
            return None
        with self._lock:
            session = self._sessions.get(session_id)
            if session is None or session.get("owner") != owner:
                return None
            row = self._find_ref(session, message_ref)
            if (row is None or row.get("role") != "assistant" or row.get("message_id") != message_id
                    or any(row.get(k) is not None for k in ("task_result_id", "automation_id", "automation_event_id"))):
                return None
            located = self._find_unique_message_locked(message_id, owner)
            if (located is None or located["session_id"] != session_id
                    or located["message"].get("message_ref") != message_ref):
                return None
            return located

    def delete(self, session_id: str, owner: str) -> bool:
        with self._lock:
            session = self._sessions.get(session_id)
            if session is None or session.get("owner") != owner:
                return False
            del self._sessions[session_id]
            try:
                self._flush()
            except Exception:
                # A failed delete remains a live session until retry succeeds.
                self._sessions[session_id] = session
                raise
            return True

    def publish_automation_notice(self, session_id, owner, automation_id, event_id, content):
        """Atomic append plus tombstone for an actual, confirmed plan event."""
        ref = str(uuid.uuid5(uuid.NAMESPACE_URL, json.dumps(
            ["fenver-automation", owner, session_id, event_id], ensure_ascii=False)))
        with self._lock:
            session = self._sessions.get(session_id)
            if session is None or session.get("owner") != owner:
                return "session_missing", None
            before = session.get("automation_receipts")
            if before is not None and not isinstance(before, dict):
                return "conflict", None
            receipts = before or {}
            if event_id in receipts:
                return ("published", ref) if receipts[event_id] == ref else ("conflict", None)
            if any(isinstance(m, dict) and (m.get("message_ref") == ref
                    or m.get("message_id") == ref or m.get("automation_event_id") == event_id)
                   for m in session["messages"]):
                return "conflict", None
            if len(receipts) >= 2000 or len(session["messages"]) >= MAX_SESSION_MESSAGES:
                return "capacity", None
            session["messages"].append({
                "role": "assistant", "content": content, "message_id": ref,
                "message_ref": ref, "automation_id": automation_id,
                "automation_event_id": event_id, "created_at": message_created_now(),
            })
            session["automation_receipts"] = {**receipts, event_id: ref}
            try:
                self._flush()
            except Exception:
                session["messages"].pop()
                if before is None:
                    session.pop("automation_receipts", None)
                else:
                    session["automation_receipts"] = before
                raise
            return "published", ref

    @staticmethod
    def _preserve_automation_notices(old, new):
        for index, prior in enumerate(old):
            if not isinstance(prior, dict) or not prior.get("automation_event_id"):
                continue
            ref = prior.get("message_ref")
            matches = [m for m in new if m.get("message_ref") == ref
                       or m.get("message_id") == prior.get("message_id")]
            if matches:
                if (len(matches) != 1 or matches[0].get("message_ref") != ref
                        or matches[0].get("automation_event_id") != prior["automation_event_id"]):
                    raise AutomationMessageConflict("后台计划消息不可被历史回写覆盖")
                # The verified notice is server-authored, not a model row
                # that a client's PUT may decorate with invented tool traces.
                new[new.index(matches[0])] = deepcopy(prior)
                continue
            later = {m.get("message_ref") for m in old[index + 1:]
                     if isinstance(m, dict) and m.get("message_ref")}
            point = next((i for i, m in enumerate(new) if m.get("message_ref") in later), len(new))
            new.insert(point, deepcopy(prior))

    @staticmethod
    def history_revision(session_id: str, record: dict) -> str:
        """Opaque, owner-scoped revision of one exact durable history snapshot.

        Deterministic across a restart, no persisted schema migration. A new
        revision depends on message identities and server-authored metadata,
        not on a device clock. The digest is returned only after owner
        authorization and never exposes the stored fields themselves.
        """
        # The dictionary key from the owner-scoped lookup is authoritative,
        # including migrated records that have no session_id field.
        snapshot = [session_id, record.get("owner", ""), record.get("messages", [])]
        payload = json.dumps(snapshot, sort_keys=True, ensure_ascii=True,
                             separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(payload).hexdigest()

    @classmethod
    def _android43_ack_models(cls, session_id, owner, session, current, incoming, encode):
        """Return required terminal model proofs, or None for an unsafe projection.

        0.43 SessionApi.replaceMessages has exactly these wire fields;
        metadata unavailable to that writer may be omitted, never changed.
        Whole-row order and every supplied identity are checked. A missing ref
        is allowed only at the final proven ordinary turn, never guessed by
        matching text. Nonempty traces and attachments cannot be ignored.
        """
        fields = {"role", "content", "message_id", "message_ref", "model", "trace"}
        server_fields = {"created_at", "reaction", "source_provider_id", "memory_ids",
                         "reply_to", "reply_user_ref", "task_result_id",
                         "automation_id", "automation_event_id"}
        if not isinstance(incoming, list) or len(incoming) != len(current):
            return None
        refs, ids, missing_refs, models = set(), set(), [], {}
        raw_rows = session["messages"]
        bindings = {}

        def binding(index):
            if index not in bindings:
                bindings[index] = cls._verified_ordinary_answer_binding(
                    session_id, owner, raw_rows, raw_rows[index])
            return bindings[index]

        for index, (row, proposed) in enumerate(zip(current, incoming)):
            if (not isinstance(row, dict) or not isinstance(proposed, dict)
                    or set(proposed) - fields or set(row) - fields - server_fields
                    or row.get("role") not in ("user", "assistant")
                    or not isinstance(row.get("content"), str)
                    or proposed.get("role") != row["role"] or proposed.get("content") != row["content"]):
                return None
            ref, message_id = row.get("message_ref"), row.get("message_id")
            if not isinstance(ref, str) or not ref or ref in refs:
                return None
            refs.add(ref)
            if "message_ref" in proposed:
                if not isinstance(proposed["message_ref"], str) or proposed["message_ref"] != ref:
                    return None
            else:
                missing_refs.append(index)
            if message_id is not None:
                if not isinstance(message_id, str) or not message_id or message_id in ids:
                    return None
                ids.add(message_id)
                if proposed.get("message_id") != message_id:
                    return None
            elif "message_id" in proposed:
                return None

            trace = row.get("trace")
            if trace is not None and not isinstance(trace, list):
                return None
            if trace:
                if encode(proposed.get("trace")) != encode(trace):
                    return None
            elif "trace" in proposed:
                return None  # 0.43 never emits an empty trace.

            model = row.get("model")
            if model is not None:
                if not isinstance(model, str) or proposed.get("model") != model:
                    return None
            elif "model" in proposed:
                # The real DONE has a model but _entry does not persist it.
                # Never substitute provider_id, guess from text or trust the
                # incoming value. Verify a genuine completed stream afterward.
                value = proposed["model"]
                proof = binding(index) if row["role"] == "assistant" else None
                if (not isinstance(value, str) or not value or not message_id
                        or proof is None or proof["status"] != "completed"):
                    return None
                models[message_id] = (row["content"], value)

        if missing_refs:
            count = len(current)
            if count < 2 or any(i not in (count - 2, count - 1) for i in missing_refs):
                return None
            user, answer = current[-2:]
            proof = binding(count - 1)
            model = incoming[-1].get("model")
            message_id = answer.get("message_id")
            if (user["role"] != "user" or answer["role"] != "assistant" or not message_id
                    or not isinstance(model, str) or not model
                    or proof is None or proof["status"] != "completed"
                    or proof["user_message_ref"] != user["message_ref"]):
                return None
            # Even if the history carries a model, missing refs require the
            # actual recent completed ordinary stream, not textual inference.
            models[message_id] = (answer["content"], model)
        return models

    def confirm_legacy_snapshot(self, session_id: str, owner: str, messages: list) -> bool:
        """An unversioned PUT can acknowledge only the exact current history.

        Besides the full GET, recognize 0.43's provably equivalent reduced
        projection. No merge, write, revision change or receipt reconstruction.
        Any real difference, uncertainty or stale prefix remains a conflict.
        """
        if len(messages) > MAX_SESSION_MESSAGES:
            raise SessionLimitError(f"messages 最多 {MAX_SESSION_MESSAGES} 条")
        conflict = "历史未修改，请升级客户端并重新打开会话，勿重复发送。"

        def encode(value):
            return json.dumps(value, ensure_ascii=True, sort_keys=True,
                              allow_nan=False, separators=(",", ":"))

        with self._lock:
            session = self._sessions.get(session_id)
            if session is None or session.get("owner") != owner:
                return False
            current = self.public(session)["messages"]
            try:
                if isinstance(messages, list) and encode(current) == encode(messages):
                    return True
                models = self._android43_ack_models(session_id, owner, session, current, messages, encode)
            except (TypeError, ValueError):
                models = None
            if models is None:
                raise SessionMessageConflict(conflict)
            if not models:
                return True
            revision = self.history_revision(session_id, session)

        # No nested store / run-registry locks. An actual append, reaction or
        # history edit while inspecting run evidence invalidates the ACK.
        from app.core.stream_runs import verify_recent_history_models
        if not verify_recent_history_models(owner, session_id, models):
            raise SessionMessageConflict(conflict)
        with self._lock:
            session = self._sessions.get(session_id)
            if session is None or session.get("owner") != owner:
                return False
            if self.history_revision(session_id, session) != revision:
                raise SessionMessageConflict(conflict)
            return True

    def replace(self, session_id: str, owner: str, messages: list, *, base_revision=None) -> bool:
        """整体替换会话消息，使前端编辑/删除/重新生成后的视图与存储一致。

        New clients can opt into compare-and-swap with the exact revision from
        their last GET. Legacy callers omitting it keep the original contract.
        Compare inside the same lock as the mutation, before any merge/write.


        条数在清洗**之前**判：清洗会丢掉形状不对的条目，先清洗再判等于让一份
        501 条的请求因为其中几条不合法而"恰好"过关，而解析与内存已经吃下了它。
        超限抛 `SessionLimitError`（ValueError 子类），不返回 False——False 在
        本层的意思是"没有这条会话"，路由会把它翻成 404。
        """
        if len(messages or []) > MAX_SESSION_MESSAGES:
            raise SessionLimitError(
                f"messages 最多 {MAX_SESSION_MESSAGES} 条，现在 {len(messages)} 条")
        cleaned = []
        hints = []
        for item in messages or []:
            if not isinstance(item, dict):
                continue
            entry = self._entry(item.get("role"), item.get("content"),
                                item.get("message_id"), item.get("memory_ids"),
                                item.get("trace"))
            if entry is not None:
                cleaned.append(entry)
                hint = item.get("message_ref")
                hints.append(hint if isinstance(hint, str) and hint else None)
        with self._lock:
            session = self._sessions.get(session_id)
            if session is None or session.get("owner") != owner:
                return False
            if base_revision is not None and base_revision != self.history_revision(session_id, session):
                raise SessionMessageConflict("会话历史已更新，请刷新后重试。")
            previous = session["messages"]
            had_title = "title" in session
            previous_title = session.get("title")
            self._merge_message_state(previous, cleaned, hints)
            # A server-authored asynchronous result can arrive between a
            # client's read and whole-history PUT. Omission is not verified
            # deletion; preserve these immutable results and their order.
            self._preserve_task_results(previous, cleaned)
            self._preserve_automation_notices(previous, cleaned)
            self._prune_assistant_quote_links(cleaned)
            self._prune_ordinary_answer_bindings(session_id, owner, cleaned)
            if any(ORDINARY_REPLAY_CONTEXT in row for row in cleaned):
                from .ordinary_replay import prune_proofs
                prune_proofs(self, session_id, {**session, "messages": cleaned})
            if len(cleaned) > MAX_SESSION_MESSAGES:
                raise SessionLimitError(f"messages 最多 {MAX_SESSION_MESSAGES} 条")
            session["messages"] = cleaned
            first_user = next((m for m in cleaned if m["role"] == "user"), None)
            if first_user:
                session["title"] = first_user["content"][:20]
            try:
                self._flush()
            except Exception:
                session["messages"] = previous
                if had_title:
                    session["title"] = previous_title
                else:
                    session.pop("title", None)
                raise
            return True

    @staticmethod
    def _preserve_task_results(old, new):
        for index, prior in enumerate(old):
            if not isinstance(prior, dict) or not prior.get("task_result_id"):
                continue
            ref = prior.get("message_ref")
            if not isinstance(ref, str) or not ref or not isinstance(prior["task_result_id"], str):
                raise SessionMessageConflict("任务结果身份无效，请刷新后重试。")
            matches = [m for m in new if m.get("message_ref") == ref
                       or m.get("message_id") == prior.get("message_id")]
            if matches:
                if (len(matches) != 1 or matches[0].get("message_ref") != ref
                        or matches[0].get("task_result_id") != prior["task_result_id"]):
                    raise SessionMessageConflict("任务结果不能通过历史回写覆盖，请刷新后重试。")
                # Preserve the exact server result, including any current
                # reaction, rather than accepting client-authored metadata.
                new[new.index(matches[0])] = deepcopy(prior)
                continue
            # Insert before the first surviving later server message, not at
            # a guessed text position. If no later anchor survives, append.
            later_refs = {m.get("message_ref") for m in old[index + 1:]
                          if isinstance(m, dict) and m.get("message_ref")}
            point = next((i for i, m in enumerate(new) if m.get("message_ref") in later_refs),
                         len(new))
            new.insert(point, deepcopy(prior))

    @staticmethod
    def _message_identity(message):
        return (message.get("role"), message.get("content"), message.get("message_id"))

    @classmethod
    def _merge_message_state(cls, old, new, hints):
        """Whole-history writes cannot author server action metadata.

        Explicit refs match only unedited records and cannot be reused twice.
        Old clients without refs can preserve a uniquely matching unchanged
        record (including a just-sent user message); ambiguous duplicates are
        never guessed. Resolve explicit matches before legacy fallback.
        """
        old_by_ref = {}
        for message in old:
            if isinstance(message, dict) and isinstance(message.get("message_ref"), str):
                old_by_ref.setdefault(message["message_ref"], []).append(message)
        matches = {}
        claimed = set()
        hint_counts = Counter(h for h in hints if h is not None)
        for index, hint in enumerate(hints):
            candidates = old_by_ref.get(hint, [])
            if (hint is not None and hint_counts[hint] == 1 and len(candidates) == 1
                    and cls._message_identity(candidates[0]) == cls._message_identity(new[index])):
                matches[index] = candidates[0]
                claimed.add(hint)
        old_by_identity = {}
        for message in old:
            if not isinstance(message, dict):
                continue
            ref = message.get("message_ref")
            ident = cls._message_identity(message)
            # A stale/duplicate explicit ref must not be recovered through
            # another ref-less row merely because its content happened to match.
            if (ref not in claimed and ref not in hint_counts and isinstance(ref, str)
                    and all(v is None or isinstance(v, str) for v in ident)):
                old_by_identity.setdefault(ident, []).append(message)
        unmatched = Counter(cls._message_identity(m) for i, m in enumerate(new)
                            if i not in matches)
        for i, message in enumerate(new):
            if hints[i] is not None:
                continue
            ident = cls._message_identity(message)
            candidates = old_by_identity.get(ident, [])
            if unmatched[ident] == 1 and len(candidates) == 1:
                matches[i] = candidates[0]
        for i, message in enumerate(new):
            if message["role"] not in ("user", "assistant"):
                continue
            # A PUT can preserve an unchanged durable time, but a new/edited
            # client history row has no proven server admission instant.
            prior = matches.get(i)
            message["message_ref"] = prior["message_ref"] if prior else cls._new_ref()
            if prior:
                for key in ("reaction", "reply_to", "reply_user_ref", "source_provider_id", "source_epoch", "source_tick",
                            "task_result_id", "automation_id", "automation_event_id", "created_at",
                            "memory_ids", "trace", ORDINARY_ANSWER_BINDING, ORDINARY_REPLAY_CONTEXT):
                    # A legacy client may omit these fields, and a matching
                    # unchanged durable identity is not a new model receipt.
                    if key in prior:
                        message[key] = deepcopy(prior[key])
                # A valid durable admission timestamp is server-only. On such
                # an unchanged modern row, even absence of model metadata is
                # authoritative. Timestamp-less migrated history may still
                # legitimately receive a previously missing legacy backfill.
                if public_message_created_at(prior.get("created_at")) is not None:
                    for key in ("memory_ids", "trace"):
                        if key not in prior:
                            message.pop(key, None)


    @classmethod
    def _prune_assistant_quote_links(cls, messages):
        """A history edit/delete cannot retarget a reply to a different row.
        Preserve only unchanged, provably linked assistant records. A deleted
        or edited source/quote removes the linkage, not the response text.
        """
        snapshot = {"messages": messages}
        for row in messages:
            if not isinstance(row, dict) or row.get("role") != "assistant":
                continue
            if "reply_to" not in row and "reply_user_ref" not in row:
                continue
            if cls._verified_assistant_quote(snapshot, row.get("reply_user_ref"), row.get("reply_to")) is None:
                row.pop("reply_to", None)
                row.pop("reply_user_ref", None)
