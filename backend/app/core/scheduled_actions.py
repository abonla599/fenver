"""Owner-scoped confirmed reminders and bounded literal public-search monitors."""
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import json
import os
import threading
import uuid
from urllib.parse import urlsplit

from app.core.atomic_write import write_json_atomic
from app.core.paths import data_root
from app.core.scheduled_recurrence import RULES, next_due, zone_for
from app.session.message_time import public_message_created_at

MAX_ACTIONS = 1000
MAX_OWNER_ACTIONS = 50
MAX_OWNER_ACTIVE = 10
MAX_PENDING = 8
MAX_OWNER_PROPOSALS = 100
MAX_PROPOSALS = 3000
MAX_RUNS = 30
OWNER_DAILY_SEARCH_CAP = 24
GLOBAL_DAILY_SEARCH_CAP = 96
SOURCES = frozenset(("bocha", "tavily"))
TERMINAL = frozenset(("completed", "failed", "cancelled"))
_lock = threading.RLock()
_singleton = None


class ActionError(ValueError):
    def __init__(self, reason, status=409):
        super().__init__(reason)
        self.status = status


def path():
    return os.path.abspath(os.getenv("SCHEDULED_ACTIONS_DB_PATH") or
                           os.path.join(data_root(), "data", "scheduled_actions.json"))


def utcnow():
    return datetime.now(timezone.utc)


def _iso(dt):
    return dt.astimezone(timezone.utc).isoformat()


def _when(value):
    if not isinstance(value, str):
        raise ActionError("需要带时区偏移的 ISO 日期", 422)
    try:
        dt = datetime.fromisoformat(value)
        if dt.tzinfo is None or dt.utcoffset() is None:
            raise ValueError
        return dt.astimezone(timezone.utc)
    except (ValueError, OverflowError) as exc:
        raise ActionError("日期格式无效", 422) from exc


def _text(value, limit):
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise ActionError("文字超出限制或为空", 422)
    return value.strip()


def _integer(value, minimum, maximum):
    if type(value) is not int or not minimum <= value <= maximum:
        raise ActionError("频率或次数超出允许范围", 422)
    return value


def normalize(spec):
    kind = spec.get("kind")
    if kind not in ("reminder", "search_monitor"):
        raise ActionError("不支持的计划类型", 422)
    interval = spec.get("interval_minutes")
    rule = spec.get("recurrence") or ("periodic" if interval is not None else "once")
    if rule not in RULES:
        raise ActionError("不支持的重复规则", 422)
    if rule == "periodic":
        interval = _integer(interval, 60 if kind == "search_monitor" else 5, 10080)
    elif interval is not None:
        raise ActionError("日历重复规则不接受固定分钟参数", 422)
    if kind == "search_monitor" and (rule == "once" or spec.get("source") not in SOURCES):
        raise ActionError("搜索监控需指定官方来源及重复检查规则", 422)
    tz_name = spec.get("timezone") or "UTC"
    try:
        tz = zone_for(tz_name)
    except Exception as exc:
        raise ActionError("该时区不可用，请选择有效 IANA 时区", 422) from exc
    anchor = _when(spec.get("due_at"))
    if rule == "weekdays" and anchor.astimezone(tz).weekday() >= 5:
        raise ActionError("工作日首个日期必须是周一至周五", 422)
    notify = spec.get("notification_enabled", True)
    if type(notify) is not bool:
        raise ActionError("通知开关必须是布尔值", 422)
    for field in ("query", "match_text", "source"):
        if kind == "reminder" and spec.get(field) is not None:
            raise ActionError("提醒不包含搜索配置", 422)
    max_runs = spec.get("max_runs")
    max_runs = (1 if rule == "once" else MAX_RUNS) if max_runs is None else _integer(max_runs, 1, MAX_RUNS)
    if kind == "search_monitor" and max_runs < 3:
        raise ActionError("监控至少需要三次检查（基线及连续验证）", 422)
    if rule == "once" and max_runs != 1:
        raise ActionError("单次提醒只能运行一次", 422)
    return {"kind": kind, "title": _text(spec.get("title"), 80),
            "text": _text(spec.get("text"), 800), "due_at": _iso(anchor),
            "recurrence": rule, "timezone": tz_name, "notification_enabled": notify,
            "interval_minutes": interval, "max_runs": max_runs,
            "query": _text(spec.get("query"), 160) if kind == "search_monitor" else None,
            "match_text": _text(spec.get("match_text"), 80) if kind == "search_monitor" else None,
            "source": spec.get("source") if kind == "search_monitor" else None}


def search_caps():
    def cap(name, maximum):
        try:
            return max(0, min(int(os.getenv(name, str(maximum))), maximum))
        except ValueError:
            return 0
    return (cap("FENVER_SCHEDULED_SEARCH_OWNER_DAILY_CAP", OWNER_DAILY_SEARCH_CAP),
            cap("FENVER_SCHEDULED_SEARCH_GLOBAL_DAILY_CAP", GLOBAL_DAILY_SEARCH_CAP))


def search_enabled(source):
    """Only operator-enabled configured official APIs; never scrape as fallback."""
    if (os.getenv("FENVER_SCHEDULED_SEARCH_ENABLED", "0") != "1"
            or source not in SOURCES or not all(search_caps())):
        return False
    from app.core import search_keys
    return bool(search_keys.get(source))


def official_check(spec, owner):
    from app.core import credits, search_usage
    from app.tools.search_api_sources import search_named
    if not search_enabled(spec["source"]) or credits.shadow_limit_exceeded(owner):
        return [], "not_enabled_or_budget"
    rows, reason = search_named(spec["source"], spec["query"], max_results=5)
    # Same real search ledger as interactive tools: record every attempt.
    try:
        search_usage.record_search([{"source": spec["source"], "reason": reason}], bool(rows))
    except Exception:
        # The independent durable scheduler attempt quota was already charged.
        print("[计划] 搜索用量记账暂不可用")
    return rows, reason


def _blank():
    return {"schema": 1, "proposals": {}, "automations": {}, "budget": {}}


def _public(row):
    public = {key: deepcopy(value) for key, value in row.items()
              if key not in ("owner", "request_id", "baseline", "candidate", "notice", "manual_receipts",
                             "config_history", "run_sequence", "candidate_since")}
    if row.get("kind") == "search_monitor":
        owner_cap, total_cap = search_caps()
        public.update(daily_search_cap=owner_cap, global_daily_search_cap=total_cap)
    return public


def _uuid(*parts):
    return str(uuid.uuid5(uuid.NAMESPACE_URL, json.dumps(parts, ensure_ascii=False)))


def _valid_url(value):
    if not isinstance(value, str) or not 1 <= len(value) <= 500 or any(c.isspace() or ord(c) < 32 for c in value):
        return None
    try:
        url = urlsplit(value)
        if url.scheme != "https" or not url.hostname or url.username or url.password:
            return None
        return value.split("#", 1)[0]
    except ValueError:
        return None


def _matches(rows, literal):
    valid, matches = 0, {}
    for row in rows[:5] if isinstance(rows, list) else []:
        if not isinstance(row, dict):
            continue
        url = _valid_url(row.get("url"))
        if url is None:
            continue
        valid += 1
        title = str(row.get("title") or "")[:160]
        snippet = str(row.get("snippet") or "")[:500]
        if literal.casefold() in (title + "\n" + snippet).casefold():
            matches[url] = title
    return valid, matches


def proposal_anchor_available(proposal, session):
    """Model proposals can only follow a unique server-admitted assistant row.

    A whole-history PUT can create a new message with an old/guessed message_id,
    but can only preserve created_at and message_ref on an unchanged canonical
    record. Never retarget the proposal to a client-authored replacement.
    Manual proposals have no assistant anchor.
    """
    mid = proposal.get("assistant_message_id")
    if mid is None:
        return True
    rows = [row for row in session["messages"] if isinstance(row, dict)]
    matches = [row for row in rows if row.get("message_id") == mid]
    if len(matches) != 1:
        return False
    message = matches[0]
    ref = message.get("message_ref")
    return (message.get("role") == "assistant"
            and isinstance(ref, str) and bool(ref)
            and public_message_created_at(message.get("created_at")) is not None
            and not any(message.get(key) is not None for key in
                        ("task_result_id", "automation_id", "automation_event_id"))
            and sum(row.get("message_ref") == ref for row in rows) == 1)


class ScheduledActions:
    """One durable file. Copy-write-commit means failed saves cannot appear accepted."""
    def __init__(self, file, *, clock=utcnow):
        self.file, self.clock = file, clock
        self.lock, self.tick = threading.RLock(), threading.Lock()
        self.data = _blank()
        try:
            with open(file, encoding="utf-8") as stream:
                loaded = json.load(stream)
        except FileNotFoundError:
            return
        except (OSError, ValueError) as exc:
            raise ActionError("计划存储不可读取", 503) from exc
        if not isinstance(loaded, dict) or loaded.get("schema") != 1 or any(
                not isinstance(loaded.get(k), dict) for k in ("proposals", "automations", "budget")):
            raise ActionError("计划存储格式无效", 503)
        # All active rows must originate from an immutable confirmed typed
        # proposal. A malformed persisted record disables execution, not just
        # the visible card; never interpret arbitrary file content as a plan.
        try:
            if len(loaded["proposals"]) > MAX_PROPOSALS or len(loaded["automations"]) > MAX_ACTIONS:
                raise ValueError("oversize")
            for pid, row in loaded["proposals"].items():
                if isinstance(row, dict):
                    row.setdefault("recurrence", "periodic" if row.get("interval_minutes") is not None else "once")
                    row.setdefault("timezone", "UTC")
                    row.setdefault("notification_enabled", True)
                if (not isinstance(row, dict) or row["proposal_id"] != pid
                        or str(uuid.UUID(pid)) != pid or not _text(row["owner"], 256)
                        or not _text(row["session_id"], 128)
                        or row["status"] not in ("pending", "confirmed", "rejected", "expired")
                        or any(row[k] != v for k, v in normalize(row).items())
                        or (row["status"] == "confirmed" and row["automation_id"] != _uuid("automation", pid))
                        or (row["status"] != "confirmed" and row["automation_id"] is not None)):
                    raise ValueError("invalid proposal")
                _when(row["expires_at"])
            for day, budget in loaded["budget"].items():
                datetime.strptime(day, "%Y-%m-%d")
                counts = budget["owners"]
                if (type(budget["total"]) is not int or budget["total"] < 0
                        or not isinstance(counts, dict)
                        or any(type(n) is not int or n < 0 for n in counts.values())
                        or sum(counts.values()) != budget["total"]):
                    raise ValueError("invalid budget")
            for aid, row in loaded["automations"].items():
                proposals = [r for r in loaded["proposals"].values() if isinstance(r, dict)
                             and r.get("status") == "confirmed" and r.get("automation_id") == aid]
                row.setdefault("recurrence", "periodic" if row.get("interval_minutes") is not None else "once")
                row.setdefault("timezone", "UTC")
                row.setdefault("notification_enabled", True)
                row.setdefault("revision", 0)
                row.setdefault("config_history", [])
                row.setdefault("candidate_since", {})
                row.setdefault("total_runs_started", row.get("runs_started", 0))
                row.setdefault("manual_runs_started", 0)
                row.setdefault("run_sequence", row["total_runs_started"] + row["manual_runs_started"])
                history = row["config_history"]
                if (not isinstance(history, list) or len(history) > 30
                        or type(row["revision"]) is not int or row["revision"] != len(history)
                        or any(item.get("revision") != i + 1 for i, item in enumerate(history))):
                    raise ValueError("invalid config revisions")
                expected = history[-1]["spec"] if history else (normalize(proposals[0]) if proposals else {})
                if (len(proposals) != 1 or row["automation_id"] != aid
                        or row["owner"] != proposals[0]["owner"]
                        or row["session_id"] != proposals[0]["session_id"]
                        or normalize(row) != expected
                        or row["status"] not in ("active", "paused", *TERMINAL)
                        or type(row["runs_started"]) is not int
                        or not 0 <= row["runs_started"] <= row["max_runs"]
                        or type(row["total_runs_started"]) is not int
                        or row["total_runs_started"] < row["runs_started"]
                        or type(row["manual_runs_started"]) is not int
                        or not 0 <= row["manual_runs_started"] <= MAX_RUNS
                        or type(row["run_sequence"]) is not int
                        or row["run_sequence"] != row["total_runs_started"] + row["manual_runs_started"]):
                    raise ValueError("invalid action")
                if row["next_run_at"] is not None:
                    _when(row["next_run_at"])
                last = row["last_run"]
                if last is not None:
                    last.setdefault("manual", False)
                    last.setdefault("sequence", row["run_sequence"])
                    if (last["sequence"] != row["run_sequence"]
                            or last["run_id"] != _uuid("automation-run", aid, last["sequence"])
                            or last["status"] not in ("running", "succeeded", "failed", "discarded")):
                        raise ValueError("invalid run")
                    _when(last["started_at"])
                    if last["finished_at"] is not None:
                        _when(last["finished_at"])
                elif row["runs_started"] != 0:
                    raise ValueError("missing run")
                if row["notice"] is not None and (last is None
                        or row["notice"]["event_id"] != last["run_id"]
                        or not _text(row["notice"]["content"], 4000)):
                    raise ValueError("invalid notice")
                if (not isinstance(row["manual_receipts"], dict)
                        or len(row["manual_receipts"]) > MAX_RUNS
                        or not isinstance(row["candidate"], dict)
                        or (row["baseline"] is not None and not isinstance(row["baseline"], list))):
                    raise ValueError("invalid run state")
        except (AttributeError, KeyError, TypeError, ValueError) as exc:
            raise ActionError("计划存储校验失败，未启动计划", 503) from exc
        self.data = loaded

    def _commit(self, data):
        try:
            write_json_atomic(self.file, data)
        except OSError as exc:
            raise ActionError("未能保存计划变更，请重试", 503) from exc
        self.data = data

    def _owned(self, table, ident, owner):
        row = self.data[table].get(ident)
        if not isinstance(row, dict) or row.get("owner") != owner:
            raise ActionError("计划不存在", 404)
        return row

    def propose(self, owner, session_id, request_id, spec, *, assistant_message_id=None,
                available=search_enabled):
        clean = normalize(spec)
        now = self.clock()
        with self.lock:
            self._expire(now)
            rows = self.data["proposals"].values()
            for row in rows:
                if row.get("owner") != owner:
                    continue
                if row["request_id"] == request_id or (
                        assistant_message_id and row["assistant_message_id"] == assistant_message_id
                        and row["session_id"] == session_id):
                    if (row["session_id"] != session_id or row["assistant_message_id"] != assistant_message_id
                            or any(row[k] != v for k, v in clean.items())):
                        raise ActionError("该提议编号已用于其他计划")
                    return self._proposal_view(row, now)
            if _when(clean["due_at"]) <= now:
                raise ActionError("首次运行时间必须在未来", 422)
            if clean["kind"] == "search_monitor" and not available(clean["source"]):
                raise ActionError("当前部署未启用该后台搜索来源")
            owned = [r for r in rows if r.get("owner") == owner]
            if (len(rows) >= MAX_PROPOSALS or len(owned) >= MAX_OWNER_PROPOSALS
                    or sum(r["status"] == "pending" and _when(r["expires_at"]) > now
                           for r in owned) >= MAX_PENDING):
                raise ActionError("待确认计划数量已达上限", 429)
            data = deepcopy(self.data)
            pid = str(uuid.uuid4())
            row = {**clean, "proposal_id": pid, "owner": owner, "session_id": session_id,
                   "request_id": request_id, "assistant_message_id": assistant_message_id,
                   "status": "pending", "automation_id": None,
                   "expires_at": _iso(min(now + timedelta(hours=24), _when(clean["due_at"])))}
            data["proposals"][pid] = row
            self._commit(data)
            return self._proposal_view(row, now)

    def _expire(self, now):
        # Once an expiry is observed, a backwards wall-clock adjustment must
        # not resurrect an authorization card. Retain the original idempotency
        # record, with only its irreversible terminal status changed.
        expired = [pid for pid, row in self.data["proposals"].items()
                   if row["status"] == "pending" and _when(row["expires_at"]) <= now]
        if expired:
            data = deepcopy(self.data)
            for pid in expired:
                data["proposals"][pid]["status"] = "expired"
            self._commit(data)

    def _proposal_view(self, row, now):
        view = {**_public(row), "scheduler_poll_seconds": 30}
        if row["status"] == "pending" and _when(row["expires_at"]) <= now:
            view["status"] = "expired"
        elif row["status"] == "confirmed":
            action = self.data["automations"].get(row["automation_id"])
            if action:
                view.update(automation_status=action["status"],
                            automation_revision=action["revision"],
                            next_run_at=action["next_run_at"],
                            can_run_now=self._action_view(action)["can_run_now"])
        return view

    def proposals(self, owner, session_id):
        with self.lock:
            now = self.clock()
            self._expire(now)
            return [self._proposal_view(r, now) for r in self.data["proposals"].values()
                    if r.get("owner") == owner and r.get("session_id") == session_id]

    def confirmation(self, owner, pid, session_id, decision, sessions, available=search_enabled):
        with self.lock:
            old = self._owned("proposals", pid, owner)
            if old["session_id"] != session_id:
                raise ActionError("计划不存在", 404)
            self._expire(self.clock())
            old = self._owned("proposals", pid, owner)
            if old["status"] == "expired":
                raise ActionError("该提议已过期")
            if old["status"] != "pending":
                if (old["status"] == "confirmed") != (decision == "allow"):
                    raise ActionError("该确认已处理")
                return {"proposal_id": pid, "status": old["status"],
                        "automation_id": old["automation_id"], "replayed": True}
            session = sessions.get(session_id, owner)
            if session is None:
                raise ActionError("会话不存在", 404)
            if not proposal_anchor_available(old, session):
                raise ActionError("提议所关联的助手消息未保存或已变更，请重新发起计划")
            data = deepcopy(self.data)
            row = data["proposals"][pid]
            if decision == "reject":
                row["status"] = "rejected"
            elif decision == "allow":
                if old["kind"] == "search_monitor" and not available(old["source"]):
                    raise ActionError("当前部署未启用该后台搜索来源")
                actions = data["automations"]
                owned = [r for r in actions.values() if r["owner"] == owner]
                if (len(actions) >= MAX_ACTIONS or len(owned) >= MAX_OWNER_ACTIONS
                        or sum(r["status"] not in TERMINAL for r in owned) >= MAX_OWNER_ACTIVE):
                    raise ActionError("计划数量已达上限", 429)
                aid = _uuid("automation", pid)
                row.update(status="confirmed", automation_id=aid)
                action = {key: deepcopy(row[key]) for key in normalize(row)}
                action.update(automation_id=aid, owner=owner, session_id=session_id,
                              status="active", next_run_at=row["due_at"], runs_started=0,
                              last_run=None, baseline=None, candidate={}, candidate_since={},
                              confirmation_delivery={"status": "pending", "message_ref": None},
                              notice=None, manual_receipts={}, revision=0, config_history=[],
                              total_runs_started=0, manual_runs_started=0, run_sequence=0)
                actions[aid] = action
            else:
                raise ActionError("不支持的确认操作", 422)
            self._commit(data)
            return {"proposal_id": pid, "status": row["status"],
                    "automation_id": row["automation_id"], "replayed": False}

    @staticmethod
    def _can_manual(row):
        return (row["status"] in ("active", "paused") and row["manual_runs_started"] < MAX_RUNS
                and (row["last_run"] or {}).get("status") != "running" and row["notice"] is None)

    def _action_view(self, row):
        view = _public(row)
        can_run = self._can_manual(row)
        if can_run and row["kind"] == "search_monitor":
            owner_cap, total_cap = search_caps()
            day = self.clock().date().isoformat()
            budget = self.data["budget"].get(day, {"total": 0, "owners": {}})
            can_run = (search_enabled(row["source"]) and
                       (not self.data["budget"] or day >= max(self.data["budget"])) and
                       budget["total"] < total_cap and budget["owners"].get(row["owner"], 0) < owner_cap)
        return {**view, "can_run_now": bool(can_run), "max_manual_runs": MAX_RUNS,
                "scheduler_poll_seconds": 30}

    def actions(self, owner, session_id=None):
        with self.lock:
            return [self._action_view(r) for r in self.data["automations"].values()
                    if r.get("owner") == owner and (session_id is None or r["session_id"] == session_id)]

    def detail(self, owner, aid):
        with self.lock:
            return self._action_view(self._owned("automations", aid, owner))

    def edit(self, owner, aid, session_id, request_id, expected_revision, spec,
             *, available=search_enabled):
        clean = normalize(spec)
        with self.lock:
            old = self._owned("automations", aid, owner)
            if old["session_id"] != session_id:
                raise ActionError("计划不存在", 404)
            for receipt in old["config_history"]:
                if receipt["request_id"] == request_id:
                    if receipt["spec"] != clean:
                        raise ActionError("编辑请求编号已用于不同内容")
                    return {**self._action_view(old), "applied_revision": receipt["revision"],
                            "request_id": request_id, "replayed": True}
            if (old["revision"] != expected_revision or old["status"] not in ("active", "paused")
                    or (old["last_run"] or {}).get("status") == "running" or old["notice"] is not None
                    or clean["kind"] != old["kind"] or len(old["config_history"]) >= 30):
                raise ActionError("计划状态、版本或编辑范围已变更")
            changed_schedule = any(clean[k] != old[k] for k in (
                "due_at", "recurrence", "timezone", "interval_minutes"))
            if changed_schedule and _when(clean["due_at"]) <= self.clock():
                raise ActionError("修改后的首个运行时间必须在未来", 422)
            prior_runs = 0 if changed_schedule else old["runs_started"]
            if clean["max_runs"] <= prior_runs:
                raise ActionError("计划次数必须大于已完成的定时次数", 422)
            changed_condition = any(clean[k] != old[k] for k in ("query", "match_text", "source"))
            if clean["kind"] == "search_monitor":
                if not available(clean["source"]):
                    raise ActionError("当前部署未启用该后台搜索来源")
                if changed_condition and clean["max_runs"] - prior_runs < 3:
                    raise ActionError("新监控条件至少还需要三次检查", 422)
            data = deepcopy(self.data)
            row = data["automations"][aid]
            row.update(clean, revision=old["revision"] + 1)
            if changed_schedule:
                row.update(next_run_at=clean["due_at"], runs_started=0)
            if changed_condition:
                row.update(baseline=None, candidate={}, candidate_since={})
            row["config_history"].append({"revision": row["revision"], "request_id": request_id,
                                          "spec": clean})
            self._commit(data)
            return {**self._action_view(row), "applied_revision": row["revision"],
                    "request_id": request_id, "replayed": False}

    def transition(self, owner, aid, session_id, action, *, expected_revision=None, expected_state=None):
        with self.lock:
            old = self._owned("automations", aid, owner)
            if old["session_id"] != session_id:
                raise ActionError("计划不存在", 404)
            if expected_revision is not None and old["revision"] != expected_revision:
                raise ActionError("计划配置已经变更，请重新查看后操作", 412)
            if expected_state is not None and old["status"] != expected_state:
                raise ActionError("计划状态已经变更，请重新查看后操作")
            data = deepcopy(self.data)
            row = data["automations"][aid]
            if action == "pause" and old["status"] in ("active", "paused"):
                row["status"] = "paused"
            elif action == "resume" and old["status"] in ("active", "paused"):
                if (old["last_run"] or {}).get("status") == "running":
                    raise ActionError("上一次执行尚未结束")
                # A resume retry must not skip an active occurrence awaiting the next poll.
                if old["status"] == "active":
                    return self._action_view(old)
                row["status"] = "active"
                # A paused repeat skips missed occurrences rather than
                # suddenly replaying them. A paused single reminder can
                # deliver once upon an explicit resume.
                if not row["next_run_at"] or _when(row["next_run_at"]) <= self.clock():
                    following = next_due(_when(row["due_at"]), row["recurrence"], row["timezone"],
                                         row["interval_minutes"], self.clock())
                    row["next_run_at"] = _iso(following or self.clock())
            elif action == "cancel" and old["status"] not in ("completed", "failed"):
                row.update(status="cancelled", next_run_at=None)
            else:
                raise ActionError("当前状态无法进行该操作")
            if action in ("pause", "cancel") and row["notice"] is not None:
                row["notice"] = None
                row["last_run"]["notification_status"] = "suppressed_by_user"
                self._sync_manual(row)
            if row != old:
                self._commit(data)
            return self._action_view(row)

    @staticmethod
    def _recipient_available(row, sessions, owner_active):
        return owner_active(row["owner"]) and sessions.get(row["session_id"], row["owner"]) is not None

    @staticmethod
    def _state_changed(row, last):
        return row["status"] == "cancelled" or (row["status"] == "paused" and
                not (last.get("manual") and last.get("started_status") == "paused"))

    @staticmethod
    def _mark_unavailable(row):
        last = row["last_run"]
        last.update(status="failed", reason="owner_or_session_unavailable")
        row["candidate"] = {}
        row["candidate_since"] = {}
        if not last.get("manual"):
            row.update(status="failed", next_run_at=None)

    def _recover(self, sessions, owner_active):
        data = deepcopy(self.data)
        changed = False
        for row in data["automations"].values():
            last = row.get("last_run") or {}
            if last.get("status") != "running":
                continue
            # A claimed network request may already have cost money. Never
            # replay it; record interrupted. The reminder has no egress, but
            # owner/session and cancellation are checked just as for live runs.
            last["finished_at"] = _iso(max(self.clock(), _when(last["started_at"])))
            if self._state_changed(row, last):
                last.update(status="discarded", reason="user_state_changed")
            elif not self._recipient_available(row, sessions, owner_active):
                self._mark_unavailable(row)
            elif row["kind"] == "reminder":
                self._notify(row, "提醒：" + row["text"])
                last.update(status="succeeded")
            else:
                last.update(status="failed", reason="interrupted")
                row["candidate"] = {}
                row["candidate_since"] = {}
            if row["status"] != "failed":
                self._advance(row)
            self._sync_manual(row)
            changed = True
        if changed:
            self._commit(data)

    @staticmethod
    def _sync_manual(row):
        last = row["last_run"]
        for key, receipt in row.get("manual_receipts", {}).items():
            if receipt["run_id"] == last["run_id"]:
                row["manual_receipts"][key] = deepcopy(last)

    @staticmethod
    def _notify(row, content):
        if row["notification_enabled"]:
            row["notice"] = {"event_id": row["last_run"]["run_id"], "content": content}
        else:
            row["last_run"]["notification_status"] = "disabled"

    def _advance(self, row):
        # A manually requested execution owns a separate receipt/budget and
        # does not consume the original timetable or its repeat count.
        if row["last_run"].get("manual"):
            return
        if row["status"] == "cancelled":
            row["next_run_at"] = None
            return
        if row["status"] == "completed":
            row["next_run_at"] = None
            return
        if row["runs_started"] >= row["max_runs"]:
            row["status"] = "failed" if row["last_run"]["status"] == "failed" else "completed"
            row["next_run_at"] = None
        else:
            reference = max(self.clock(), _when(row["next_run_at"])) if row["next_run_at"] else self.clock()
            following = next_due(_when(row["due_at"]), row["recurrence"], row["timezone"],
                                 row["interval_minutes"], reference)
            row["next_run_at"] = _iso(following) if following else None
            if following is None:
                row["status"] = "completed"

    def _claim(self, aid, *, manual=False, request_id=None, recipient_available=None):
        old = self.data["automations"].get(aid)
        if old is None:
            return None
        if manual:
            if not self._can_manual(old):
                return None
        elif (old["status"] != "active" or not old["next_run_at"]
                or (old["last_run"] or {}).get("status") == "running" or old["notice"] is not None
                or old["runs_started"] >= old["max_runs"]):
            return None
        now = self.clock()
        if not manual and _when(old["next_run_at"]) > now:
            return None
        # Known missing/disabled targets need a terminal local receipt, not a
        # network reservation. Settle it atomically before touching the budget.
        # If a target disappears after a live claim, keep the reservation:
        # the network attempt may already have incurred cost.
        unavailable = recipient_available is not None and not recipient_available(old)
        data = deepcopy(self.data)
        row = data["automations"][aid]
        if row["kind"] == "search_monitor" and not unavailable:
            day = now.date().isoformat()
            # A rolled-back wall clock must not erase an existing day's cap.
            if data["budget"] and day < max(data["budget"]):
                if manual:
                    raise ActionError("服务时间回拨，后台搜索暂不可用", 429)
                return None
            budget = data["budget"].get(day, {"total": 0, "owners": {}})
            owner_cap, total_cap = search_caps()
            if (budget["total"] >= total_cap
                    or budget["owners"].get(row["owner"], 0) >= owner_cap):
                if manual:
                    raise ActionError("今日后台搜索预算已用完", 429)
                return None
            budget["total"] += 1
            budget["owners"][row["owner"]] = budget["owners"].get(row["owner"], 0) + 1
            data["budget"] = {day: budget}
        row["run_sequence"] += 1
        if manual:
            row["manual_runs_started"] += 1
        else:
            row["runs_started"] += 1
            row["total_runs_started"] += 1
        row["last_run"] = {"run_id": _uuid("automation-run", aid, row["run_sequence"]),
                           "sequence": row["run_sequence"], "manual": manual,
                           "started_status": row["status"],
                           "status": "running", "started_at": _iso(now), "finished_at": None,
                           "notified": False, "message_ref": None, "reason": None}
        if unavailable:
            row["last_run"]["finished_at"] = row["last_run"]["started_at"]
            self._mark_unavailable(row)
        if request_id:
            row["manual_receipts"][request_id] = deepcopy(row["last_run"])
        self._commit(data)
        return deepcopy(row)

    def _finish(self, claimed, result):
        with self.lock:
            aid = claimed["automation_id"]
            data = deepcopy(self.data)
            row = data["automations"][aid]
            last = row["last_run"]
            if last["run_id"] != claimed["last_run"]["run_id"] or last["status"] != "running":
                return
            last["finished_at"] = _iso(max(self.clock(), _when(last["started_at"])))
            if self._state_changed(row, last):
                last.update(status="discarded", reason="user_state_changed")
            elif result is None:
                self._mark_unavailable(row)
                self._sync_manual(row)
                self._commit(data)
                return
            elif row["kind"] == "reminder":
                last["status"] = "succeeded"
                self._notify(row, "提醒：" + row["text"])
            else:
                rows, reason = result
                valid, matches = _matches(rows, row["match_text"])
                if reason != "ok" or not valid:
                    last.update(status="failed", reason="search_unverified")
                    row["candidate"] = {}
                    row["candidate_since"] = {}
                elif row["baseline"] is None:
                    last.update(status="succeeded", reason="baseline_recorded")
                    row["baseline"] = sorted(matches)
                else:
                    new = {url: title for url, title in matches.items() if url not in row["baseline"]}
                    previous = row["candidate_since"]
                    verified = sorted(url for url in new if url in previous and
                                      self.clock() - _when(previous[url]) >= timedelta(minutes=60))
                    last.update(status="succeeded", reason="new_result_verified" if verified else "no_verified_change")
                    row["candidate"] = new
                    row["candidate_since"] = {url: previous.get(url, _iso(self.clock())) for url in new}
                    if verified:
                        lines = ["监控发现连续两次检索均出现的新匹配搜索结果（不代表现实事件已证实）："]
                        lines.extend(f"{new[url]}\n{url}" for url in verified[:5])
                        self._notify(row, "\n".join(lines))
                        # A manual check must not silently replace the original
                        # schedule. Record confirmed links so it won't notify
                        # the same result again.
                        if last.get("manual"):
                            row["baseline"] = sorted(set(row["baseline"]) | set(verified))
                            row["candidate"] = {}
                            row["candidate_since"] = {}
                        else:
                            row["status"] = "completed"
            self._advance(row)
            self._sync_manual(row)
            self._commit(data)

    def deliver(self, sessions, owner_active, *, only=None, tolerate_session_io=False, skip=()):
        # Local durable append + session receipt. No model calls, no push.
        # Background ticks may isolate retryable session append failures.
        # Explicit API delivery remains strict, as does scheduler-store I/O.
        blocked = set()
        with self.lock:
            for aid in list(self.data["automations"]):
                if (only and aid != only) or aid in skip:
                    continue
                row = self.data["automations"][aid]
                if row["confirmation_delivery"]["status"] == "pending":
                    if not self._deliver_one(sessions, owner_active, row, confirmation=True,
                                             tolerate_session_io=tolerate_session_io):
                        blocked.add(aid)
                        continue
                row = self.data["automations"][aid]
                if row["notice"] is not None:
                    if not self._deliver_one(sessions, owner_active, row, confirmation=False,
                                             tolerate_session_io=tolerate_session_io):
                        blocked.add(aid)
        if blocked:
            print("[计划] 部分会话通知暂不可保存，保留待重试记录")
        return blocked

    def _deliver_one(self, sessions, owner_active, row, *, confirmation, tolerate_session_io=False):
        aid = row["automation_id"]
        if confirmation:
            event = _uuid("automation-confirmed", aid)
            # Edits may occur before outbox publication (including after a
            # crash). This receipt always describes the immutable confirmation.
            original = next(p for p in self.data["proposals"].values()
                            if p["status"] == "confirmed" and p["automation_id"] == aid)
            text = f"已创建计划：{original['title']}。首次运行：{original['due_at']}。"
        else:
            event, text = row["notice"]["event_id"], row["notice"]["content"]
        if not owner_active(row["owner"]):
            status, ref = "owner_unavailable", None
        else:
            try:
                status, ref = sessions.publish_automation_notice(
                    row["session_id"], row["owner"], aid, event, text)
            except OSError:
                if not tolerate_session_io:
                    raise
                # SessionStore rolls back a failed append. Keep the durable
                # scheduler outbox pending, and retry the same event next tick.
                return False
        data = deepcopy(self.data)
        updated = data["automations"][aid]
        if confirmation:
            updated["confirmation_delivery"] = {"status": status, "message_ref": ref}
        else:
            updated["last_run"].update(notified=(status == "published"), message_ref=ref,
                                       notification_status=status)
            updated["notice"] = None
            self._sync_manual(updated)
        self._commit(data)
        return True

    def _run(self, claimed, sessions, owner_active, check):
        if claimed["last_run"]["status"] != "running":
            # Recipient preflight already wrote a terminal receipt. A later
            # reactivation cannot turn an unbudgeted claim into a search.
            return
        # The durable claim reserves the attempt/budget, but is not the
        # external dispatch boundary. A pause/cancel can already have returned
        # successfully in the gap after _claim releases this lock. Recheck
        # the exact current run and recipient before authorizing any check.
        # Once this local gate succeeds a concurrent stop may suppress the
        # result, but cannot promise to retract an admitted external request.
        with self.lock:
            current = self.data["automations"].get(claimed["automation_id"])
            last = (current or {}).get("last_run") or {}
            if (current is None
                    or any(current[k] != claimed[k] for k in
                           ("automation_id", "owner", "session_id", "revision"))
                    or last.get("run_id") != claimed["last_run"]["run_id"]
                    or last.get("status") != "running"):
                return
            if (self._state_changed(current, last)
                    or not self._recipient_available(current, sessions, owner_active)):
                # Same run, no egress: finalize the reserved attempt through
                # the existing discard/unavailable path; never replay/refund.
                self._finish(claimed, None)
                return
            if current["status"] not in ("active", "paused"):
                return
        # Do not hold scheduler, auth or session locks across network I/O.
        if claimed["kind"] == "reminder":
            result = True
        else:
            try:
                result = check(claimed, claimed["owner"])
            except Exception:
                result = ([], "search_failed")
        # A network call may have been in progress while its owner or session
        # was removed. Do not report a verified match/success for that target.
        if result is not None and not self._recipient_available(claimed, sessions, owner_active):
            result = None
        self._finish(claimed, result)

    def run_due(self, sessions, owner_active, *, check=official_check, limit=3):
        if not self.tick.acquire(blocking=False):
            return
        try:
            with self.lock:
                self._expire(self.clock())
                self._recover(sessions, owner_active)
                ids = list(self.data["automations"])
            blocked = self.deliver(sessions, owner_active, tolerate_session_io=True)
            count = 0
            for aid in ids:
                if count >= limit:
                    break
                # Preserve the original delivery-before-dispatch gate for
                # that action, not for unrelated recipients. No egress for
                # a plan whose existing notice could not be persisted.
                if aid in blocked:
                    continue
                with self.lock:
                    claimed = self._claim(aid, recipient_available=lambda row:
                                          self._recipient_available(row, sessions, owner_active))
                if claimed:
                    count += 1
                    self._run(claimed, sessions, owner_active, check)
            self.deliver(sessions, owner_active, tolerate_session_io=True, skip=blocked)
        finally:
            self.tick.release()

    def run_now(self, owner, aid, session_id, sessions, owner_active, request_id, check=official_check,
                *, expected_revision=None, expected_state=None):
        if not self.tick.acquire(blocking=False):
            raise ActionError("计划执行中，请稍后再试", 409)
        try:
            with self.lock:
                row = self._owned("automations", aid, owner)
                if row["session_id"] != session_id:
                    raise ActionError("计划不存在", 404)
                self._recover(sessions, owner_active)
                # Existing receipts belong to the original request even if a
                # different client edited or paused its plan after the run.
                # Unknown requests must never execute a changed configuration.
                current = self.data["automations"][aid]
                previous = current.get("manual_receipts", {}).get(request_id)
                if previous is not None:
                    # Recovery may have completed a local reminder but not yet
                    # checkpointed its outbox. Return the post-delivery receipt,
                    # using session event deduplication rather than rerunning.
                    if (current.get("notice") or {}).get("event_id") == previous["run_id"]:
                        self.deliver(sessions, owner_active, only=aid)
                        previous = self.data["automations"][aid]["manual_receipts"][request_id]
                    return {**self.detail(owner, aid), "manual_run": {**deepcopy(previous), "request_id": request_id}, "replayed": True}
                if expected_revision is not None and current["revision"] != expected_revision:
                    # Revision is monotonic, and the receipt lookup above found
                    # nothing. This old request can never claim its original
                    # configuration now. The client may safely retire its id.
                    raise ActionError("计划配置已经变更，旧请求未执行", 412)
                if expected_state is not None and current["status"] != expected_state:
                    raise ActionError("计划状态已经变更，请重新查看后立即运行")
                claimed = self._claim(aid, manual=True, request_id=request_id,
                                      recipient_available=lambda row:
                                      self._recipient_available(row, sessions, owner_active))
            if claimed is None:
                raise ActionError("当前计划不能立即运行")
            self._run(claimed, sessions, owner_active, check)
            self.deliver(sessions, owner_active, only=aid)
            row = self.detail(owner, aid)
            return {**row, "manual_run": {**deepcopy(self.data["automations"][aid]["manual_receipts"][request_id]),
                                                     "request_id": request_id},
                    "replayed": False}
        finally:
            self.tick.release()


def service():
    global _singleton
    with _lock:
        target = path()
        if _singleton is None or _singleton.file != target:
            _singleton = ScheduledActions(target)
        return _singleton

# Dedicated lightweight scheduler: no model calls or notifications outside
# the service. Stop and join before the data-root lock is released.
_worker_gate = threading.Lock()
_worker_stop = threading.Event()
_worker_wake = threading.Event()
_worker = None


def _scheduler_loop(sessions, owner_active):
    while not _worker_stop.is_set():
        try:
            service().run_due(sessions(), owner_active)
        except Exception:
            print("[计划] 本轮执行暂不可用，保留已持久化状态")
        _worker_wake.wait(30)
        _worker_wake.clear()


def enable_scheduler(sessions, owner_active):
    global _worker
    with _worker_gate:
        if _worker is not None and _worker.is_alive():
            return
        _worker_stop.clear()
        _worker_wake.clear()
        _worker = threading.Thread(target=_scheduler_loop, args=(sessions, owner_active),
                                   daemon=True, name="scheduled-actions")
        _worker.start()


def wake_scheduler():
    _worker_wake.set()


def disable_scheduler():
    global _worker
    with _worker_gate:
        _worker_stop.set()
        _worker_wake.set()
        if _worker is not None:
            _worker.join()
        _worker = None
