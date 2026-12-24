"""身份存储：用户、密码校验、可撤销会话令牌。

刻意不 import FastAPI——身份规则必须能离线测，也不该被 web 框架绑住。

2026-09-17 凭据模型换过一次：注册不再需要邀请码，改成用户名 + 自设密码。
密码**只用来换一枚会话令牌**，运行时鉴权走的仍然是令牌，密码不作为每请求
凭据——否则它会出现在每一次请求头、代理与访问日志里。

2026-09-18 密保从"每人自设一个问题"换成全站固定的三题（RECOVERY_QUESTIONS）：
记录里只存三个答案的 bcrypt 摘要（answer_hashes，顺序与常量对齐），不再有自设
问题，也就不再有"报出问题"这条免凭据信道——问服务器要一句服务器抄出来的话，
只是白白多一条能回答"这个用户名存在吗"的路。

令牌只存 SHA-256：本文件的数据与 sessions.json 同目录，而本仓库有过 .env
被跟踪导致密钥泄露 5 个月的前科，明文存令牌等于把所有人的访问权一起放在
一个随时可能被误提交的文件里。令牌本身是 256 位随机值，故 sha256 足够，
不需要慢哈希。密码反过来必须用慢哈希（bcrypt），它是人会自己编的东西。
"""
import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import threading
import time
from dataclasses import dataclass
from datetime import datetime, timedelta

import bcrypt

from app.core.atomic_write import write_json_atomic
from app.core import avatar
from app.core.paths import data_root

RESERVED_NAMES = {"admin", "default_user"}
USERNAME_MAX = 24
PASSWORD_MIN = 8
PASSWORD_MAX = 512          # 上限只为挡"贴进来一本書"，真正的长度问题由预哈希解决

# 一个人同时在几台设备上用是正当需求（手机 + 桌面 + 浏览器），所以登录是"追加
# 一枚会话令牌"而不是"顶掉旧的"。但令牌表不能只进不出：一个脚本反复登录就能把
# 这个人的记录撑大，所以设上限，超了就丢最老的那一枚。
# v0.28.1：8 收紧到会把「同一人一天内在手机+网页往返登录」挤下线（真机事故：
# 一次 401 撞上旧壳的 clearAuth 放大成全机身份丢失）。30 仍然挡脚本刷表，
# 但正常多设备使用碰不到边。
MAX_SESSION_TOKENS = 30

# 会话令牌的有效期。此前这枚令牌**永不过期**——一枚 2026-09-18 签发的令牌到
# 2027 年仍然有效。MAX_SESSION_TOKENS 只防表膨胀，不是过期。
# 30 天是权衡出来的：短到"令牌躺在磁盘上被翻出来"时还有窗口收敛，长到
# 正常用户不会天天重登。同仓的导出票据早就有 300 秒 TTL，这里是同一类东西。
SESSION_TOKEN_TTL_SECONDS = 30 * 24 * 3600

# **存量令牌**的宽限期（升级到带TTL 的版本之前签发的那些）。
#
# 它们在落盘格式里没有签发时刻（token_issued_at 是新加的表，旧记录里没有），
# 而这份库里13 个真实账号的 24 枚令牌全都还活着——直接判它们过期等于全员
# 被登出。所以给一次**有界**的宽限：首次升级时为每个账号钉一个
# token_legacy_deadline，此后**永不改动**。
#
# deadline 是**日历时刻**（钉上时就是 now + 宽限期），判过期用 `now > deadline`。
# v0.33.1 之前这里比的是 `now - deadline > 宽限期`——减掉一个未来时间，等于把
# 宽限期悄悄翻倍，和发布说明对用户承诺的"30 天"不一致。
#
# 为什么不按 last_used_at 给每枚令牌算：那个字段是每账号一个（resolve 每命中
# 任意一枚令牌就刷新它），用它背书等于"手机上活跃就顺带让另一枚三个月没碰的
# 令牌也永不过期"。详见 _token_expired 的注释。
LEGACY_TOKEN_GRACE_SECONDS = 30 * 24 * 3600

# ---------- v0.34.0：三段时钟与续命凭据 ----------
# 一句话验收（PRD 20261007 第一节）：一直用的人永远不需要再输口令，连续 400 天
# 不打开的人必须重新输。三段各管一件事，少任何一段都退回原来的病：
# 只有滑动期 → 一枚偷到的令牌可以无限续；只有绝对上限 → 正常人半年被登出一次。

# 滑动期之外的**会话绝对上限**：从 session_anchor 起算， renew 不许把它往后推。
SESSION_TOKEN_ABSOLUTE_CAP_SECONDS = 180 * 24 * 3600

# 剩多少才允许 renew。剩余多于这个值时 /v1/auth/renew 直接 401：客户端不许把续期
# 当成心跳来打（判据 1 的负向锁钉的就是"改成每次都续"必须红）。
RENEW_ALLOWED_BELOW_SECONDS = 7 * 24 * 3600

# 轮换式续期唯一一处有意的让步：renew 签出新令牌后，老 digest 在这个窗口内还能过
# resolve()——否则同时在途的 SSE 回答会当场断。常量，**不开放配置**（PRD 第九节
# 定稿 2）：可配置的安全让步迟早被调成 0 或被调成一天，两个方向都是事故。
# 只对 renew 生效：改密、退出、封号的吊销一律立即（判据 6）。
TOKEN_DRAIN_WINDOW_SECONDS = 60

# 续命凭据的不活动上限：连续这么久没用它换过会话，就作废（reauth 回 410）。
DEVICE_SECRET_INACTIVE_SECONDS = 400 * 24 * 3600

# reauth 的失败措辞只有一句：secret 不对、没这个 secret、所属账号被封或改过密，
# 全走同一句、同一格预算（与 _LOGIN_FAIL 同一条理由——免凭据端点不许是名单）。
REAUTH_FAIL = "续命凭据不正确"

# renew 的四个拒绝条件同一句话（PRD 第三节"全部 401，且不签发任何东西"）。
# 这句话不区分"令牌不对"与"还早不用续"，是有意的：后者对已经出示会话令牌的调用方
# 本可以说实话，但同一个端点上多一种措辞就多一条"这枚令牌是什么状态"的可问信道，
# 而客户端要的行为完全一样（继续用老令牌，或去登录）。
RENEW_FAIL = "现在不能续期，请继续使用或重新登录"

# 32 字节强随机：与会话令牌同一档熵，所以同样只存 sha256 摘要（hash_secret 复用
# hash_token 的形状），明文永不同库。
DEVICE_SECRET_BYTES = 32

# bootstrap 管理员口令的 env 名：authz 与 main 共用这一个，别再各写一份字面量
BOOTSTRAP_TOKEN_ENV = "ACCESS_TOKEN"

# last_used_at 只是运维参考信息，不值地为每一次鉴权重写文件：磁盘满、
# 或 Windows 上文件被编辑器/杀软/同步盘锁住时，热路径上的写会把一枚有效令牌
# 变成 500。内存里照常刷新，落盘按这个阈值降频。
LAST_USED_FLUSH_AFTER = timedelta(hours=1)

_LOGIN_FAIL = "用户名或密码不正确"
# RESET_FAIL 是同一条免凭据路径上四种失败的同一句话：答案错、这个人没留找回
# 答案、查无此人、账号被停用。多说一个字，这个端点就是一份用户名存在性名单；
# 耗时也一样，见 reset_password 里那三枚 dummy 摘要。
RESET_FAIL = "答案不正确"

# 找回问题全站固定，这一份就是唯一事实来源：界面自己渲染这三句，不必问服务器要，
# 于是"报出问题"那条能回答"这个用户名存在吗"的信道整个不存在了。列表顺序即答案
# 顺序：记录里按这个次序存三枚摘要，问题文本本身不进库。
RECOVERY_QUESTIONS: tuple[str, str, str] = ("你的手机号后四位是什么？",
                                            "你小学在哪上？",
                                            "你父母姓氏的拼音首字母各一个是什么？")
# 条数从常量取，不留第二个"三"：以后加一句问题，比对与文案自己就跟上了。
ANSWER_COUNT = len(RECOVERY_QUESTIONS)

ANSWER_MIN = 2
ANSWER_MAX = 64


def _now_dt() -> datetime:
    return datetime.now()


def _now() -> str:
    return _now_dt().isoformat()


def hash_token(token: str) -> str:
    return "sha256:" + hashlib.sha256(token.encode("utf-8")).hexdigest()


def hash_secret(secret: str) -> str:
    """续命凭据的摘要：与会话令牌同一套哈希纪律（同一前缀、同一函数形状）。

    刻意与 hash_token 是两个名字而不是共用一个调用点：受众隔离要靠读代码也看得出
    "这条路径算的是哪一类凭据"，而 device_secret 的摘要**只**进 device_secrets 表。
    """
    return hash_token(secret)


def new_device_secret() -> str:
    """32 字节强随机、base64url 给客户端（PRD 第九节定稿 1）。

    用 urlsafe_b64encode 而不是 token_urlsafe：前者长度可预测（43 字符去掉填充），
    客户端与日志里都不会出现 "+/"——会话令牌那边用 token_urlsafe 是历史形状，
    新凭据不必跟着，两种编码互不相干也不会被拿错。
    """
    return base64.urlsafe_b64encode(secrets.token_bytes(DEVICE_SECRET_BYTES)) \
        .decode("ascii").rstrip("=")


def _prehash(password: str) -> bytes:
    """bcrypt 只吃前 72 字节，长密码会被静默截断成同一个哈希。

    先 SHA-256 再 base64（44 字节，恒小于 72），于是 "正确但很长" 的密码不会
    在若干年后变成另一个人的密码。
    """
    return base64.b64encode(hashlib.sha256(password.encode("utf-8")).digest())


def hash_password(password: str) -> str:
    # 带算法前缀，和令牌那边的 "sha256:" 同一个理由：以后换哈希方案时，
    # 旧记录还认得自己是用什么散的，校验分支不必靠猜。
    return "bcrypt:" + bcrypt.hashpw(_prehash(password), bcrypt.gensalt()).decode("ascii")


def _check_password(password: str, stored) -> bool:
    if not isinstance(stored, str) or not stored.startswith("bcrypt:"):
        return False        # 没有密码的旧记录：一律登不进，而不是抛异常
    try:
        return bcrypt.checkpw(_prehash(password), stored[7:].encode("ascii"))
    except ValueError:
        # 摘要被人手改坏（非法 base64 等）→ "这枚密码不对"，不是 500
        return False


# "用户名不存在"与"密码错"必须连时间都一样，否则响应快慢本身就是一份用户名名单。
# 这个固定摘要只在 import 时算一次，让"查无此人"那一支也付一次 bcrypt 的代价。
# 找回密码的三条答案各走一枚这样的摘要：答案错、没留答案、查无此人三件事同样
# 不许有快慢差，而且这个"同样"是拿三条 dummy 凑出来的，不是靠运气。
_DUMMY_PW_HASH = "bcrypt:" + bcrypt.hashpw(_prehash("timing-equalizer"),
                                           bcrypt.gensalt()).decode("ascii")


def _answer_key(answer: str) -> str:
    """比对用的宽松归一化：人会输入 "Hehai University " 而不是精确串。

    这里刻意**不**做长度校验——"答案太短"这种话一旦出现在找回流程的比对环节，
    它就成了一条新的、可区分的失败措辞。严格校验属于形状闸门（_check_answer_shapes），
    它在读库之前跑完，说的只是调用方刚提交的东西。
    """
    return (answer or "").strip().casefold()


def _check_answer_shape(answer: str) -> str:
    key = _answer_key(answer)
    if len(key) < ANSWER_MIN:
        raise AuthError(f"答案至少 {ANSWER_MIN} 个字符")
    if len(key) > ANSWER_MAX:
        raise AuthError(f"答案最长 {ANSWER_MAX} 个字符")
    return key


def _check_answer_shapes(answers) -> list:
    """找回答案的形状闸门：条数必须是 ANSWER_COUNT，逐条还得是能用的东西。

    条数**先**查：少一条就抛，而不是后面比对时悄悄少跑一次 bcrypt——静默截断等于
    把"第几题没填"漏成耗时差，那正是这条路径要挡的事。这句话只描述调用方提交的
    内容，与库里任何一枚摘要无关，所以它不构成"答案猜对了"的信号。
    """
    if not isinstance(answers, list) or len(answers) != ANSWER_COUNT:
        raise AuthError(f"找回的 {ANSWER_COUNT} 题答案都要填，"
                        f"且每题至少 {ANSWER_MIN} 个字符")
    return [_check_answer_shape(a) for a in answers]


def _as_hash_bytes(value) -> bytes:
    # 令牌摘要本恒为 ASCII，但 users.json 和 sessions.json 同目录、是可被人手
    # 改的文件：hmac.compare_digest 遇到非 ASCII str 会抛 TypeError，而非 str
    # 会抛别的。鉴权读到坏数据的正确表现是"这枚令牌解不出来"，不是 500。
    if not isinstance(value, str):
        return b"\x00not-a-token-hash"
    return value.encode("utf-8", "surrogatepass")


def _token_matches(stored, digest: str) -> bool:
    return hmac.compare_digest(_as_hash_bytes(stored), _as_hash_bytes(digest))


def session_id(user_id: str, anchor: float) -> str:
    """一段会话的对账编号（PRD 第三节响应里的 `session_id`）。

    刻意不是新造的一套标识：它就是"这个人 + 这个锚点"的一个不可逆短摘要。客户端
    拿它只做一件事——判断"我手里这枚令牌和服务器认为的那段会话是不是同一段"，
    所以它**不是凭据**：既不在任何鉴权路径上被查询，也不许诺唯一性。
    """
    raw = ("%s|%.6f" % (user_id, anchor)).encode("utf-8")
    return "s_" + hashlib.sha256(raw).hexdigest()[:12]


def _stale_for_flush(stored, moment: datetime) -> bool:
    """时间戳缺失或被人改坏时按"该落盘"处理：宁可多写一次，不可丢记录。"""
    try:
        return moment - datetime.fromisoformat(stored) >= LAST_USED_FLUSH_AFTER
    except (TypeError, ValueError):
        return True


@dataclass(frozen=True)
class Principal:
    user_id: str
    username: str
    role: str      # "user" | "admin"
    # v0.34.0：这枚会话还剩几秒（滑动期与绝对上限里更近的那个）。
    # 默认 None 是**语义**而不是 convenience：bootstrap 管理员口令与 Cookie 之外的
    # 非会话凭据没有"到期"这回事，中间件据此**不发** X-Token-Expires-In，
    # 客户端就不会拿一个不存在的时间去触发 renew。
    # 放在 Principal 上而不是让中间件再解一次：鉴权热路径只该做一次哈希与一次查表。
    expires_in: float | None = None


class AuthError(Exception):
    """注册/登录/找回失败。

    reason 是面向用户的那句话。登录失败不分"没这个用户"还是"密码错"——两句
    必须逐字节相同（test_auth.py 钉着），否则免凭据的登录端点就是用户名探测器。
    注册端的"该用户名已存在"是有意保留的实话（改名是用户自己能解决的事），
    但它前面没有闸门，所以那份预算改由 HTTP 层按真实 IP 计费（AuthError.taken）。

    charge 是同一件事在找回那一侧的写法：**这句要不要进 _RESET_FAILS**。找回端点上
    "答案错 / 没留答案 / 查无此人 / 已停用"四种原因同一句话、同一格预算，而新密码太短、
    答案条数不对那些是当事人自己改得好的手滑，422 且不计费。

    这两个标记都必须显式带着：HTTP 层靠它们决定"这句要不要进限流账本"。靠 reason 里
    有没有某个字、或等于哪句文案来判，等于把一条安全预算挂在文案上——改文案的那天计费
    静默失效。终审 F4 抓到的就是没带 charge 时的具体形状：路由写 `e.reason == RESET_FAIL`，
    第五种内部原因一旦新增就静默落到 else 那一支——不计费，还把它原话说给一个免凭据端点。
    """

    def __init__(self, reason: str, *, taken: bool = False, charge: bool = False,
                 reauth: bool = False, gone: bool = False):
        super().__init__(reason)
        self.reason = reason
        self.taken = taken
        self.charge = charge
        # v0.24 T3.1：本人改密这一支的"要重新出示凭据"标记（原口令不对、或
        # 身份已不在库里）——HTTP 层据此发 401，不靠 reason 等于哪句文案判。
        self.reauth = reauth
        # v0.34.0：reauth 端点上"这把续命凭据过期太久了"（连续 400 天没用），
        # HTTP 层据此发 410 而不是 401。同样走显式标记，不走文案相等——与
        # taken/charge/reauth 一条纪律（终审 F4）：换措辞不许悄悄改状态码。
        self.gone = gone


def _quarantine(path: str, why: str) -> None:
    """把读不懂的身份文件先挪走，再允许从空库开始。

    "就地留着、以空库启动"是不够的：下一次 register/login/disable 就会
    用内存里那份空表把它覆盖掉，被删掉的人连找回的原始材料都没有。先改名成
    .corrupt，坏数据至少还在磁盘上、也还在人眼里（会话与附件两个兄弟存储同一套
    做法，见 session_store._load、uploads._load）。
    """
    backup = path + ".corrupt"
    try:
        os.replace(path, backup)
        print(f"⚠️ {why}，已备份为 {backup}")
    except OSError as e:
        print(f"⚠️ {why}，但备份失败（{e}）：{path} 未被挪走，请先手工备份再重启")


def _is_disabled(record: dict) -> bool:
    """账号是否停用——v0.24 起权威字段是 status（"active"/"disabled"）。

    老记录只有 disabled 布尔，读取侧继续认它（真实库里就有这样的号）；两边
    任何一边说停用就算停用，宁可严一档，不做"看哪个字段新一点"的花活。
    """
    return record.get("disabled") is True or record.get("status") == "disabled"


def _default_users_path() -> str:
    # env 覆盖是硬需求：conftest 必须把它指向临时目录，否则测试会写进用户
    # 真实的 data/users.json——那是越出本次改动范围的副作用。
    env_path = os.getenv("USERS_DB_PATH")
    if env_path:
        return os.path.abspath(env_path)
    return os.path.join(data_root(), "data", "users.json")


class AuthStore:
    def __init__(self, path: str = None):
        self.path = os.path.abspath(path or _default_users_path())
        self._lock = threading.Lock()
        self._users = {}
        # 有内存改动但还没落盘。用于那些"读路径顺手写的字段"（如首次写入
        # token_legacy_deadline）——它们不紧急，但丢了会导致 TTL 判据在下次
        # 进程启动后重新计时。跟着 LAST_USED_FLUSH_AFTER 的节流一起flush。
        self._dirty = False
        self._load(self._users, self.path)

    @staticmethod
    def _load(target: dict, path: str):
        if not os.path.isfile(path):
            return
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
        except (ValueError, OSError) as e:
            # 身份库坏了绝不能"静默当空库继续跑"——那会让已发令牌全部失效，
            # 并可能在下一次写入时覆盖掉真实数据。备份后从空开始并显式告警。
            _quarantine(path, f"身份文件损坏（{e}）")
            return
        if isinstance(data, dict):
            target.update(data)
            return
        # 同一句话也管这一支：能 parse、但顶层不是对象（整份被写成了一个列表、
        # 一个字符串、甚至手工写成了 `[]`）。原先这里什么都不做，于是库以空表
        # 启动、下一次 register/disable 把 users.json 整个覆盖掉，
        # 坏数据连一个字都不剩——上面那条不变量就是这么被绕过去的。
        _quarantine(path, f"身份文件形状不对（{path} 顶层是 "
                          f"{type(data).__name__}，应为对象）")

    def _flush(self):
        # replace 原子不等于落盘：身份库丢一次重写就是全员锁死，公共函数里
        # flush + fsync 之后才 replace。
        write_json_atomic(self.path, self._users)

    # ---------- 用户 ----------

    @staticmethod
    def _normalize_username(username: str) -> str:
        cleaned = (username or "").strip()
        if not cleaned:
            raise AuthError("用户名不能为空")
        if len(cleaned) > USERNAME_MAX:
            raise AuthError(f"用户名最长 {USERNAME_MAX} 个字符")
        if re.search(r"[\x00-\x1f\x7f]", cleaned):
            raise AuthError("用户名含不可见字符")
        if cleaned.casefold() in RESERVED_NAMES:
            raise AuthError("该用户名为系统保留字")
        return cleaned

    @staticmethod
    def _check_password_shape(password: str) -> str:
        pw = password or ""
        if not pw.strip():
            raise AuthError("密码不能为空")
        if len(pw) < PASSWORD_MIN:
            raise AuthError(f"密码至少 {PASSWORD_MIN} 位")
        if len(pw) > PASSWORD_MAX:
            raise AuthError(f"密码最长 {PASSWORD_MAX} 位")
        return pw

    def list_users(self) -> list:
        with self._lock:
            return [dict(u) for u in self._users.values()]

    def has_role(self, role: str) -> bool:
        """库里有没有这个角色的账号——fail-closed 那道门**每个请求**都要问一次。

        刻意不复制记录：list_users() 会给每人新建一份 dict(...)，而一条记录里躺着
        口令散列和全部令牌哈希，只为读一个 role 字段实在不划算。这里在同一把锁内
        就地遍历，读到的仍是当下真值——没有缓存，也就没有"停用/删号之后还认旧身份"
        那一类失效 bug（那正是 list_users 那份拷贝换来的东西，不能省成表外记忆）。
        """
        with self._lock:
            return any(u.get("role") == role for u in self._users.values())

    def role_of(self, user_id: str) -> str:
        """这个 user_id 当前的角色；查不到（或记录里没有合法 role）返回 ``"user"``。

        v0.37.5 T5：MCP stdio 工具的管理员闸用它。与 ``has_role`` 同一条纪律——
        同一把锁内就地读，**不复制记录、不缓存**：停用/删号/改角色必须下一次调用
        就生效，而记录里躺着口令散列与全部令牌哈希，复制出来的那份没有理由多活一格。
        只做类型检查，不做角色白名单归一：库里写的是什么就答什么，判 "admin" 是
        调用方的事；``default_user`` 不在库里，由桥接层单独视为管理员。

        N4：停用账号一律答 ``"user"``——``status == "disabled"`` 或老的
        ``disabled is True`` 任一成立都算。否则一个被停用的 admin 仍能通过
        MCP stdio 的管理员闸拉起子进程，那等于停用只停了登录、没停权限。
        """
        with self._lock:
            record = self._users.get(user_id) if isinstance(user_id, str) else None
            if not isinstance(record, dict) or _is_disabled(record):
                return "user"
            role = record.get("role")
        return role if isinstance(role, str) and role else "user"

    def _new_user_id(self) -> str:
        # 取 id 那处必须重取：两个线程撞上同一个 id 时，
        # `self._users[user_id] = record` 会把已有那个人整条记录覆盖掉——
        # 他的令牌当场失效，而且没有任何报错。32 bit 撞上的概率极低，
        # 但"极低"不是"检查只要一行就别省"的理由。
        user_id = "u_" + secrets.token_hex(4)
        while user_id in self._users:
            user_id = "u_" + secrets.token_hex(4)
        return user_id

    def _issue_token(self, record: dict, absolute_deadline: float = None) -> str:
        """给这个账号追加一枚会话令牌，超出上限就丢最老的那一枚。

        `absolute_deadline` 是 v0.34.0 的**会话**绝对到期时刻：
        - 不传（登录、管理员轮换）= 一段新会话，用 now + 绝对上限；
        - 传（renew）= 继承老令牌的同一个值。
        继承这一条是整个设计的轴：让 renew 自己算 now + 180d，等于每续一次白送
        半年，绝对上限形同虚设（判据 3 的负向锁钉的就是这个）。
        """
        token = secrets.token_urlsafe(32)
        tokens = record.setdefault("tokens", [])
        digest = hash_token(token)
        tokens.append(digest)
        # 签发时刻存在**一张平行的表**里，不去改 tokens 项的形状。
        #
        # 为什么不用 [{"h":..., "iat":...}]：令牌项的形状被 _token_matches 抽象着
        # （resolve 走的就是它），但 revoke / change_password / rotate_token 三处
        # 都在按 stored 做列表推导——改形状要动五处，加平行表只动这里与 resolve。
        issued = record.setdefault("token_issued_at", {})
        issued[digest] = time.time()
        # 绝对上限同样是一张平行表（PRD 第二节）。它的键**只在两种时刻写**：
        # 新会话（= 锚点 + 上限）与 renew 继承。没有任何代码路径往后推它。
        absolute = record.setdefault("token_absolute_deadline", {})
        absolute[digest] = (absolute_deadline if absolute_deadline is not None
                            else time.time() + SESSION_TOKEN_ABSOLUTE_CAP_SECONDS)
        if len(tokens) > MAX_SESSION_TOKENS:
            dropped = tokens[:len(tokens) - MAX_SESSION_TOKENS]
            del tokens[:len(tokens) - MAX_SESSION_TOKENS]
            # 三张平行表必须同步裁剪，否则 token_issued_at 随登录次数无界增长，
            # 而它本身就是"某个曾经存在的令牌的签发时刻"这份留痕。
            # v0.34.0 把这条从"两张"变成"三张"：漏一张就是漂移（PRD 第二节第 3 条
            # 点名的正是这件事，而 token_issued_at 已经踩过一次）。
            for old in dropped:
                issued.pop(old, None)
                absolute.pop(old, None)
                record.get("token_revoked_at", {}).pop(old, None)
        # 顺手清掉过期的签发记录：只在**签发时**做，不在 resolve 里做。
        # resolve 是热路径（每个请求都过），在那里落盘会废掉 LAST_USED_FLUSH_AFTER
        # 的降频设计。
        self._prune_token_issued_at(record)
        return token

    @staticmethod
    def _prune_token_issued_at(record: dict) -> None:
        """丢掉已过期的签发记录。O(令牌数)，最多 30 项。"""
        issued = record.get("token_issued_at")
        if not isinstance(issued, dict) or not issued:
            return
        now = time.time()
        for digest, ts in list(issued.items()):
            try:
                if now - float(ts) > SESSION_TOKEN_TTL_SECONDS:
                    issued.pop(digest, None)
            except (TypeError, ValueError):
                issued.pop(digest, None)
        # 绝对上限表跟着 tokens 走：令牌已经不在了，它的"什么时候必须重登"也就是
        # 一条没人认领的留痕。不清它，这张表就只进不出。
        absolute = record.get("token_absolute_deadline")
        if isinstance(absolute, dict):
            for digest in [d for d in absolute if d not in (record.get("tokens") or [])]:
                absolute.pop(digest, None)
        # 排水窗记录只活 60 秒：过期就删，否则每 renew 一次留一条永久痕迹。
        drain = record.get("token_revoked_at")
        if isinstance(drain, dict):
            for digest, revoked_at in list(drain.items()):
                try:
                    if now - float(revoked_at) > TOKEN_DRAIN_WINDOW_SECONDS:
                        drain.pop(digest, None)
                except (TypeError, ValueError):
                    drain.pop(digest, None)

    def _token_expired(self, record: dict, digest: str) -> bool:
        """这枚令牌是不是过期了。判据两路，**顺序不能反**：

        - `token_issued_at` 里有它 → 按签发时刻 + TTL 判。
        - 没有它 → 存量令牌（升级前签发的）。比 `token_legacy_deadline`，
          那个值是**全账号一个固定常量**，首次写入后永不改动。

        **刻意不用 `last_used_at` 参与判据**：那个字段是**每账号一个**，resolve
        每命中任意一枚令牌就刷新它（且按 LAST_USED_FLUSH_AFTER 一小时才落盘）。
        一个账号可能挂着多枚令牌，用它给存量令牌背书，等于"手机上活跃就顺带
        让另一枚三个月没碰过的令牌永不过期"，TTL 形同虚设。

        存量令牌的宽限期是**有界**的：deadline 到了就是到了，不因持续活跃而
        延长。这是有意的取舍——用一次有界的宽限换存量用户零登出，而不是留一个
        能永远续命的口子。
        """
        issued = record.get("token_issued_at")
        if isinstance(issued, dict) and digest in issued:
            try:
                if time.time() - float(issued[digest]) > SESSION_TOKEN_TTL_SECONDS:
                    return True
            except (TypeError, ValueError):
                return True              # 时间戳坏掉按"过期"处理（fail-closed）
            # v0.34.0 第二道闸：**绝对上限也归在这里判**。
            # 这条不能只写在 renew 里——renew 只是"能不能续"的判据，而绝对上限的
            # 含义是"过了这个点，任何路径都不该再认这枚令牌"。只靠 renew 拒绝的
            # 话，一枚到点的令牌仍然能正常调用全部业务端点（实测症状：
            # resolve 返回 expires_in 为负的 Principal 并放行），那 180 天就是一句
            # 写在文档里的数字。负向锁：tests/test_v0340_reauth.py 判据 4。
            absolute = record.get("token_absolute_deadline")
            if isinstance(absolute, dict) and digest in absolute:
                try:
                    return time.time() > float(absolute[digest])
                except (TypeError, ValueError):
                    return True
            return False
        # 存量令牌：比全账号固定的宽限期 deadline
        deadline = record.get("token_legacy_deadline")
        if deadline is None:
            # 还没写过 deadline —— 升级后第一次落盘时钉上。
            # 写在读路径而不是登录流程里：存量用户可能一直不重新登录，
            # 读路径每命中一次就有一��写入机会。
            record["token_legacy_deadline"] = time.time() + LEGACY_TOKEN_GRACE_SECONDS
            self._dirty = True
            return False
        try:
            # 这个字段的名字就是 **deadline**：写进去的那一刻它就已经是"未来的
            # 某个时刻"（上面那行 = now + 宽限期），所以判过期只能拿 now 直接比。
            # 从前这里写的是 `now - deadline > 宽限期`，而减掉的是个未来时间——
            # 差值要再涨满一个宽限期才成立，于是每枚存量令牌实际吃到**两倍**宽限。
            # 2026-10-07 第一次真实流量回读时这件事是看得见的：那一次钉上的
            # deadline 是 2026-11-06，按旧写法要到 2026-12-06 才失效，而 v0.33.0
            # 的发布说明对用户承诺的是"30 天"。
            return time.time() > float(deadline)
        except (TypeError, ValueError):
            return True

    def _token_seconds_left(self, record: dict, digest: str):
        """这枚令牌还剩几秒到"**最近的那道闸**"；算不出来时返回 None。

        两道闸取更近的：滑动期（issued + 30d）与会话绝对上限（anchor + 180d）。
        只报滑动期的话，客户端会一直以为"还有二十九天"而从不去 renew，等到绝对
        上限那天直接 401——那正是本版要消灭的掉线。

        返回 None 是**有信息量的**：存量令牌没有绝对上限记录，v0.34 之前的会话
        也就没有可承诺的到期时间，中间件据此不发 X-Token-Expires-In。

        纯读，不落盘：这条走的是每个请求的热路径。
        """
        now = time.time()
        issued = record.get("token_issued_at")
        if not isinstance(issued, dict) or digest not in issued:
            return None          # 存量令牌：没有签发时刻可算
        try:
            left = float(issued[digest]) + SESSION_TOKEN_TTL_SECONDS - now
        except (TypeError, ValueError):
            return None
        absolute = record.get("token_absolute_deadline")
        if isinstance(absolute, dict) and digest in absolute:
            try:
                left = min(left, float(absolute[digest]) - now)
            except (TypeError, ValueError):
                return None      # 上限读不懂按"不知道"处理，不承诺一个可能为负的时间
        return left

    def _in_drain_window(self, record: dict, digest: str) -> bool:
        """老令牌是不是还在 renew 的 60 秒排水窗里（判据 6 的边界就在这）。

        这张表**只有 renew 会写**。改密、退出、封号走的是"整表清掉 + 立即生效"，
        永远不会把一次吊销放进这里——所以"排水窗普遍延迟吊销"这种外溢在结构上
        不成立，不靠调用点自觉。
        """
        drain = record.get("token_revoked_at")
        if not isinstance(drain, dict) or digest not in drain:
            return False
        try:
            return time.time() - float(drain[digest]) <= TOKEN_DRAIN_WINDOW_SECONDS
        except (TypeError, ValueError):
            return False         # 时间戳坏掉 = 不放行（fail-closed）

    def _clear_token_tables(self, record: dict) -> None:
        """`tokens` 被整张清空时，三张平行表跟着清空。

        漏一张就是漂移：留下的条目是"某个曾经存在的令牌的签发时刻/绝对上限/排水
        窗"，没人认领却永久占位，而 PRD 第二节第 3 条点名的正是这件事。
        """
        for table_name in ("token_issued_at", "token_absolute_deadline",
                           "token_revoked_at"):
            record[table_name] = {}

    def _wipe_secrets_only(self, record: dict) -> None:
        """吊销"静默重登"这项能力，并让排水窗一并失效（判据 6 的前半）。

        device_secrets 整张清空；token_revoked_at 整张清空是关键：排水窗记录是
        "一枚刚被 renew 顶掉的老令牌还允许再用 60 秒"，而改密/退出/封号之后这条
        宽容必须立刻作废，否则"我改了密码"就留下一个 60 秒的假动作。
        """
        record["device_secrets"] = {}
        record["token_revoked_at"] = {}

    def _new_session(self, record: dict):
        """口令或注册换来的**全新会话**：钉锚点、发令牌、发一把新的续命凭据。

        返回 (token, device_secret)。session_anchor 只在这里与 reauth 里写——
        renew 走 `_renew_locked`，它**不许**动锚点（PRD 第二节第 2 条：reauth 是
        唯一能重设锚点的非登录动作，这条把"续期"和"重登"分开，是整个设计的轴）。

        刻意**不清**这个人已有的其它 device_secrets：登录是"追加一台设备"，与
        tokens 的多设备并存同一条语义。如果登录清全表，用户在新手机上登录一次
        就把旧手机的静默重登能力收走了——那与本版目标正好相反。
        """
        now = time.time()
        record["session_anchor"] = now
        token = self._issue_token(record)
        secret = self._issue_device_secret(record, now)
        return token, secret

    def _issue_device_secret(self, record: dict, moment: float) -> str:
        """发一把续命凭据：明文只在这一刻存在于返回值里，库里只有摘要。"""
        secret = new_device_secret()
        digest = hash_secret(secret)
        secrets_table = record.setdefault("device_secrets", {})
        secrets_table[digest] = {"created_at": moment, "last_used_at": moment,
                                 "reauth_count": 0}
        return secret

    def register(self, username: str, password: str, security_answers: list = None):
        """兼容旧调用形状 (principal, token)：不返回续命凭据。

        生产路径（HTTP 注册）走 register_for_new_session()。保留这条两元组的意义
        只是不惊动几十处按老形状解包的测试与工具脚本；新调用点忘了也只是"这个
        客户端拿不到静默重登"，不会松掉任何一道鉴权。
        """
        principal, token, _secret = self.register_for_new_session(
            username, password, security_answers)
        return principal, token

    def register_for_new_session(self, username: str, password: str,
                                 security_answers: list = None):
        """用户名 + 自设密码换一个可撤销的会话令牌。注册即登录。

        三条找回答案在这里是**可选**的，因为真实库里就有它们之前注册的账号，
        历史数据与测试都靠"一条不给"这条走路。但只要给，就必须给满三条：半套
        凭据比没有更糟——界面会以为能自助，走到第二步才发现答不上来。
        """
        # 形状校验与慢哈希全部挪到锁外：这把锁与鉴权中间件的 resolve/has_role
        # 共用，bcrypt 一枚要几百毫秒，锁内计算等于把整个事件循环（连同所有
        # SSE 流）冻住那么久。哈希结果与"用户名是否已存在"无关，提前算不泄漏
        # 任何新信道——失败分支只会更慢，不会更快。
        cleaned = self._normalize_username(username)
        pw = self._check_password_shape(password)
        keys = None
        if security_answers is not None:
            keys = _check_answer_shapes(security_answers)
        pw_hash = hash_password(pw)
        # 答案与密码同一个慢哈希：它往往是个能猜的地名，熵比密码还低。
        answer_hashes = [hash_password(k) for k in keys] if keys is not None else None

        lc = cleaned.casefold()
        with self._lock:
            if any(u.get("username_lc") == lc for u in self._users.values()):
                raise AuthError("该用户名已存在", taken=True)

            record = {
                "user_id": self._new_user_id(),
                "username": cleaned,
                "username_lc": lc,
                "pw_hash": pw_hash,
                "tokens": [],
                "role": "user",
                "disabled": False,
                # v0.24 R2 前置：status 是停用判定字段，disabled 保留兼容旧记录；
                # must_change_password 给"管理员建号/重置后首登改密"用，读取缺省 False。
                "status": "active",
                "must_change_password": False,
                "created_at": _now(),
                "last_used_at": _now(),
                "avatar_preset_id": avatar.random_preset(),
                "avatar_key": self._new_avatar_key_locked(),
            }
            if answer_hashes is not None:
                # 问题本身不进库——它是全站那三句常量。
                record["answer_hashes"] = answer_hashes
            self._users[record["user_id"]] = record
            token, secret = self._new_session(record)
            self._flush()
        return (Principal(user_id=record["user_id"], username=cleaned, role="user"),
                token, secret)

    def login(self, username: str, password: str):
        """兼容旧调用形状 (principal, token)：不返回续命凭据（见 register 同条理由）。"""
        principal, token, _secret = self.login_for_new_session(username, password)
        return principal, token

    def login_for_new_session(self, username: str, password: str):
        """校验用户名与密码，成功则追加一枚会话令牌。

        查无此人与密码错走的是同一条出口：同一句 reason、同一个状态码，而且
        查无此人也要跑一次 bcrypt（_DUMMY_PW_HASH），否则"立刻返回"的快慢差
        就把这个端点变成用户名探测器——时序与文案都得一样。
        """
        want = (username or "").strip().casefold()
        with self._lock:
            record = next((u for u in self._users.values()
                           if u.get("username_lc") == want), None)
            # 旧模型留下的账号没有 pw_hash，也要走同一份假摘要：否则"有这个人但
            # 没密码"会比"有这个人且密码错"快一截，时序又漏了信息。
            stored = (record or {}).get("pw_hash") or _DUMMY_PW_HASH
        # bcrypt 挪出锁（与 register 同一条理由）：锁内只留两个字符串读取，慢哈希
        # 在锁外跑，鉴权中间件不再被登录请求冻在事件循环上。
        ok = _check_password(password, stored)
        if not ok:
            raise AuthError(_LOGIN_FAIL)
        with self._lock:
            # 出锁的这段时间里状态可能变了：发令牌前重读，鉴权不建立在过期快照上。
            record = next((u for u in self._users.values()
                           if u.get("username_lc") == want), None)
            if record is None or _is_disabled(record):
                # 停用与密码错也说同一句话：告诉调用方"这个账号被停用了"等于
                # 让任何人确认账号存在、并知道该去找谁求情。查无此人同样走这句，
                # 而且三支都已经在锁外付过一次 bcrypt 的耗时。
                raise AuthError(_LOGIN_FAIL)
            token, secret = self._new_session(record)
            record["last_used_at"] = _now()
            self._flush()
        return (Principal(user_id=record["user_id"], username=record["username"],
                          role=record.get("role", "user")), token, secret)

    def verify_password(self, user_id: str, password: str) -> bool:
        """只校验"这个人当前的口令对不对"，不发会话、不写库。

        管理员高危操作的二次验证用它。bcrypt 同样在锁外跑，且查无此人/停用都走
        同一份假摘要，别让时序把"这个 user_id 存不存在"漏出去。
        """
        if not user_id or not password:
            return False
        with self._lock:
            record = self._users.get(user_id)
            stored = (record or {}).get("pw_hash") or _DUMMY_PW_HASH
        if not _check_password(password, stored):
            return False
        with self._lock:
            record = self._users.get(user_id)
            return bool(record and not _is_disabled(record))

    def reset_password(self, username: str, answers: list, new_password: str,
                       new_answers: list = None):
        """三题全答对就换密码（顺手也能换答案），并作废这个人名下所有会话令牌。

        三处顺序是安全属性，不是风格：
        1. 新密码与两组答案的形状先查，再读库。反过来时"密码太短"会变成"答案
           猜对了"的确认信号，一个免凭据端点就多了一比特可问的东西；
        2. 三条比对全部算完再判，不因为某一条错了就提前返回。短路等于把"第几题
           猜对了"漏进耗时里，三题于是拆成三份互相独立的预算，整条路的强度除以三；
        3. 改密必须清令牌。"我改了密码，因为手机丢了"是这条路径存在的理由，
           旧令牌还活着的话它就是个假动作。
        """
        pw = self._check_password_shape(new_password)
        keys = _check_answer_shapes(answers)
        # 轮换：固定问题不等于固定答案，答案泄露过就该换得掉。不给就原样留着。
        replacement = _check_answer_shapes(new_answers) if new_answers is not None else None

        want = (username or "").strip().casefold()
        with self._lock:
            record = next((u for u in self._users.values()
                           if u.get("username_lc") == want), None)
            user_id_at_read = (record or {}).get("user_id")
            # 查无此人与没留答案都补齐成 ANSWER_COUNT 枚 dummy：比对的条数与耗时
            # 都不随人变，否则"这一次回得快一点"本身就是一份用户名名单。
            digests = list((record or {}).get("answer_hashes") or []) \
                + [_DUMMY_PW_HASH] * ANSWER_COUNT
        # bcrypt 全部在锁外算（与 register/login 同一条理由）。显式循环，不是
        # any/all 生成式：三条 bool 必须先全算完再判。早退一处，"第几题猜对了"
        # 就漏进耗时里，三题变成三份互相独立的预算。
        results = []
        for index, key in enumerate(keys):
            results.append(_check_password(key, digests[index]))
        # 新密码/新答案的慢哈希也提前算好——成功才哈希的原写法会把 bcrypt 留在
        # 锁内；失败分支多付一次哈希只会更慢，不产生新的可区分信道。
        new_pw_hash = hash_password(pw)
        new_answer_hashes = ([hash_password(k) for k in replacement]
                             if replacement is not None else None)
        # 查无此人与没留答案也归到同一句 RESET_FAIL——挪到循环之前判断，就是给
        # 它们开一条"秒回"的快路径。all() 之后仍要判这两条：dummy 摘要理论上
        # 会被 "timing-equalizer" 这个答案撞中，只靠 all() 不够硬。
        if not all(results):
            raise AuthError(RESET_FAIL, charge=True)
        with self._lock:
            # 出锁期间账号可能被删除或以同名重建：重读并要求还是同一个人，
            # 不把答案校验的通过结果落到一条换过的记录上。
            record = next((u for u in self._users.values()
                           if u.get("username_lc") == want), None)
            if (record is None or not record.get("answer_hashes")
                    or record.get("user_id") != user_id_at_read):
                raise AuthError(RESET_FAIL, charge=True)
            if _is_disabled(record):
                # 停用与答案错也说同一句话：告诉调用方"这个账号被停用了"等于让
                # 任何人确认账号存在、并知道该去找谁求情。
                raise AuthError(RESET_FAIL, charge=True)
            record["pw_hash"] = new_pw_hash
            if new_answer_hashes is not None:
                record["answer_hashes"] = new_answer_hashes
            record["tokens"] = []
            self._clear_token_tables(record)
            self._wipe_secrets_only(record)
            record["last_used_at"] = _now()
            self._flush()

    def resolve(self, token: str):
        """把一枚**会话令牌**换成 Principal。

        受众隔离（PRD 第三节，本版最容易做错的一处）：这条查找路径**不知道**
        `device_secrets` 这张表的存在——不是"查到了也拒绝"，而是根本没有那一步。
        续命凭据能换到的只有"一次全新会话"（/v1/auth/reauth），它换不到任何业务
        身份。负向锁：tests/test_v0340_reauth.py 判据 5 + 本函数源码级检查。
        """
        if not token:
            return None
        digest = hash_token(token)
        moment = _now_dt()
        with self._lock:
            for record in self._users.values():
                if _is_disabled(record):
                    continue
                in_tokens = any(_token_matches(stored, digest)
                                for stored in (record.get("tokens") or []))
                if not in_tokens:
                    # 排水窗：只有 renew 会让一枚"已经不在 tokens 里"的 digest 进这张表。
                    # 命中它**不刷新 last_used_at**：一条 60 秒后就硬的在途凭据不该
                    # 获得"我还活着"的记账，否则排水窗会变成第二个滑动期。
                    if self._in_drain_window(record, digest):
                        return Principal(user_id=record["user_id"],
                                         username=record["username"],
                                         role=record.get("role", "user"))
                    continue
                if self._token_expired(record, digest):
                    # 过期即拒。不从 tokens 里删——那是热路径，删了就要落盘；
                    # 清理交给 _issue_token 的 prune（下次登录时顺带做）。
                    continue
                # 热路径：先判断该不该落盘，再改内存——顺序反了阈值就永远不满。
                stale = _stale_for_flush(record.get("last_used_at"), moment)
                record["last_used_at"] = moment.isoformat()
                if stale or self._dirty:
                    self._dirty = False
                    self._flush()
                return Principal(user_id=record["user_id"],
                                 username=record["username"],
                                 role=record.get("role", "user"),
                                 expires_in=self._token_seconds_left(record, digest))
        return None

    def _find_record_by_token(self, digest: str):
        """按摘要找出持有这枚**当前有效**会话令牌的记录（renew 用；调用方须已持锁）。

        刻意不认排水窗里的那一枚：续期要的是"当前还活着的会话"。用一条 60 秒后就
        硬的在途凭据去换一枚全新的 30 天令牌，等于把排水窗变成续期入口。
        """
        for record in self._users.values():
            if _is_disabled(record):
                continue
            if any(_token_matches(stored, digest) for stored in (record.get("tokens") or [])):
                return record
        return None

    def renew(self, token: str):
        """换一枚新令牌，**不换会话**：绝对上限原样继承（PRD 第三节）。

        四个拒绝条件全部走同一句、同一个 401，而且**不签发任何东西**：
        ① 出示的不是这个账号当前有效的会话令牌（含排水窗外的老 digest）；
        ② 存量令牌——`token_absolute_deadline` 里没有它，v0.34 之前签发的会话
          没有绝对上限可继承，让它续期等于把 v0.33 留的那个口子重新打开（判据 8）；
        ③ 剩余有效期（滑动期与绝对上限里更近的那个）还多于 7 天；
        ④ 已经过了绝对上限。

        成功：新 digest 的绝对上限 = **老令牌那同一个值**（= session_anchor + 180d），
        老 digest 移出 tokens 并进 60 秒排水窗。
        """
        if not token:
            raise AuthError(RENEW_FAIL)
        digest = hash_token(token)
        moment = time.time()
        with self._lock:
            record = self._find_record_by_token(digest)
            if record is None:
                raise AuthError(RENEW_FAIL)
            absolute = record.get("token_absolute_deadline")
            if not isinstance(absolute, dict) or digest not in absolute:
                raise AuthError(RENEW_FAIL)          # 条件 ②：存量令牌没有绝对上限
            if self._token_expired(record, digest):
                raise AuthError(RENEW_FAIL)          # 滑动期已过：走登录，不走续期
            try:
                cap = float(absolute[digest])
            except (TypeError, ValueError):
                raise AuthError(RENEW_FAIL)          # 上限读不懂 = 不放行（fail-closed）
            if moment > cap:
                raise AuthError(RENEW_FAIL)          # 条件 ④
            left = self._token_seconds_left(record, digest)
            if left is None or left > RENEW_ALLOWED_BELOW_SECONDS:
                raise AuthError(RENEW_FAIL)          # 条件 ③：还早，别把续期当心跳
            # 锚点：正常路径登录时就写了；这里兜一次"记录里没有锚点"——把老令牌的
            # 签发时刻提升进来（PRD 第二节对 session_anchor 的定义就是这个动作），
            # 而不是 now，否则又是一次白送 180 天。
            if record.get("session_anchor") is None:
                issued = record.get("token_issued_at") or {}
                try:
                    record["session_anchor"] = float(issued[digest])
                except (KeyError, TypeError, ValueError):
                    raise AuthError(RENEW_FAIL)
            new_token = self._issue_token(record, absolute_deadline=cap)
            record["tokens"] = [s for s in (record.get("tokens") or [])
                                if not _token_matches(s, digest)]
            # 老 digest 的滑动/绝对记录**当场**删掉，只留排水窗那一条时间戳。
            # 两个理由：① 平行的三张表与 tokens 一一对应，驱逐与断言都不用解释
            # "为什么这里多一项"；② 排水窗里的那一枚因此**不可能**再被算进任何
            # 到期判据——它只剩"还能用几秒"这一个属性，续不了、也延不长（判据 2、6）。
            for table_name in ("token_issued_at", "token_absolute_deadline"):
                table = record.get(table_name)
                if isinstance(table, dict):
                    table.pop(digest, None)
            record.setdefault("token_revoked_at", {})[digest] = moment
            self._flush()
            principal = Principal(user_id=record["user_id"], username=record["username"],
                                  role=record.get("role", "user"))
            return principal, new_token, self._token_payload(record, new_token)

    def _token_payload(self, record: dict, token: str) -> dict:
        """签发一条会话令牌时，随响应给客户端的那份"这枚令牌几点到点"。

        expires_at 是滑动到期（issued + 30d），absolute_deadline 是会话绝对到期
        （锚点 + 180d）。两个都是**epoch 秒**，与时区无关：客户端拿去做
        "剩几天"的算式，不该碰任何本地日历。
        """
        digest = hash_token(token)
        issued = (record.get("token_issued_at") or {}).get(digest)
        absolute = (record.get("token_absolute_deadline") or {}).get(digest)
        return {"expires_at": float(issued) + SESSION_TOKEN_TTL_SECONDS,
                "absolute_deadline": float(absolute),
                "session_id": session_id(record["user_id"],
                                         float(record.get("session_anchor") or issued))}

    def reauth(self, secret: str):
        """用续命凭据开一段**全新会话**：这是唯一接受 device_secret 的入口。

        受众隔离的反向半边（判据 5）：这里只查 `device_secrets` 一张表，会话令牌
        打到这条路径上算不出摘要命中，必然 401——不是"查到了也拒绝"，而是那条
        路径不存在。

        三条失败出口各有自己的语义，但**不构成用户名或 secret 存在性名单**：
        - 401（REAUTH_FAIL 同一句）：摘要对不上任何一把、所属账号被封、记录坏掉。
          猜一把 256 位随机值与猜一枚令牌同样不可行，所以"这句只有一种含义"不是
          泄露，而是省下一条可以问的问题。
        - 410（gone=True）：摘要命中了，但连续 400 天没用过——同时把它从表里删掉，
          重试不会把它变成"活着但被拒"。
        - 429：限速，在路由层（reauth 是免会话凭据的端点，账按来源与 secret 各一本）。

        成功即单次使用轮换：老 secret 立即消失，新 secret 与全新会话一起发出去。
        """
        if not isinstance(secret, str) or not secret:
            raise AuthError(REAUTH_FAIL)
        digest = hash_secret(secret)
        moment = time.time()
        with self._lock:
            record = None
            for candidate in self._users.values():
                table = candidate.get("device_secrets")
                if not isinstance(table, dict) or not table:
                    continue
                if any(_token_matches(stored, digest) for stored in table):
                    record = candidate
                    break
            if record is None or _is_disabled(record):
                raise AuthError(REAUTH_FAIL)
            entry = record["device_secrets"].get(digest)
            # 用摘要反查回来的 entry 可能因为人手改库而形状不对：与令牌那边同一套
            # 纪律——读到坏数据是"这把凭据不对"，不是 500。
            if not isinstance(entry, dict):
                raise AuthError(REAUTH_FAIL)
            try:
                last_used = float(entry.get("last_used_at"))
                used_count = int(entry.get("reauth_count") or 0)
            except (TypeError, ValueError):
                raise AuthError(REAUTH_FAIL)
            if moment - last_used > DEVICE_SECRET_INACTIVE_SECONDS:
                record["device_secrets"].pop(digest, None)
                self._flush()
                raise AuthError("这把续命凭据太久没用了，请重新输入密码一次", gone=True)
            record["device_secrets"].pop(digest, None)      # 单次使用
            token, new_secret = self._new_session(record)
            record["device_secrets"][hash_secret(new_secret)]["reauth_count"] = used_count + 1
            record["last_used_at"] = _now()
            self._flush()
            principal = Principal(user_id=record["user_id"], username=record["username"],
                                  role=record.get("role", "user"))
            return principal, token, new_secret, self._token_payload(record, token)

    def revoke(self, token: str) -> None:
        """摘掉这一枚会话令牌——"退出这台机器"的全部含义。

        与 renew 的排水窗相反，这里是**立即**吊销：令牌从 tokens 里删掉，
        `token_revoked_at` 里同一条也删掉（那 60 秒的宽容只属于 renew，一次退出
        不该在身后留一条还能用一分钟的凭据——判据 6 的负向锁盯的就是这件事）。

        v0.34.0 起，退出同时清掉这个人**全部** device_secrets（PRD 判据 6 的原文
        是"改密/退出/封号连带吊销全部 secrets"）。代价如实认：另一台设备上的静默
        重登能力会跟着没了，它现在还能用手里的令牌用到绝对上限，但到点必须重新输
        一次口令。选这一边而不是"只清这台设备的 secret"，是因为退出这个动作最常见的
        动机就是"这台机器不是我的/我借了别人的电脑"，而"只清本地一枚"让攻击者留在
        服务器上的续命凭据一根手指头都不用动。改成按设备清理是 0.34.1 可以谈的
        收紧，不是本版默认。

        认不出这枚令牌时不抛、也不返回"在不在"：返回值上的任何差别都是一个
        oracle，外面可以拿它试探某枚令牌是否曾经有效过。
        """
        if not token:
            return
        digest = hash_token(token)
        with self._lock:
            for record in self._users.values():
                stored = record.get("tokens") or []
                kept = [s for s in stored if not _token_matches(s, digest)]
                if len(kept) == len(stored):
                    # 令牌不在 tokens 里——还有一种可能：它是刚被 renew 顶掉、正躺在
                    # 排水窗里的那一枚。退出必须能把它当场收走，否则"我退出了"留出
                    # 一条最长 60 秒的假动作（判据 6 的负向锁盯的就是这个形状）。
                    drain = record.get("token_revoked_at")
                    if isinstance(drain, dict) and any(
                            _token_matches(stale, digest) for stale in list(drain)):
                        for stale in [s for s in list(drain)
                                      if _token_matches(s, digest)]:
                            drain.pop(stale, None)
                        self._wipe_secrets_only(record)
                        self._flush()
                        return
                    continue
                record["tokens"] = kept
                self._drop_token_tables(record, digest)
                self._wipe_secrets_only(record)
                self._flush()       # 不落盘的退出等于没退出：重启就又登得回来
                return

    @staticmethod
    def _drop_token_tables(record: dict, digest: str) -> None:
        """一枚令牌被摘掉时，它在三张平行表里的条目跟着消失。

        排水窗表也在内不是顺手：revoke 的语义是"吊销立即生效"，而这条记录正是
        "这条 digest 还允许再用一会儿"的唯一凭证。留着它，退出就只是把令牌从
        tokens 里删了，而 resolve 仍然认它。
        """
        for table_name in ("token_issued_at", "token_absolute_deadline",
                           "token_revoked_at"):
            table = record.get(table_name)
            if isinstance(table, dict):
                table.pop(digest, None)

    def disable_user(self, user_id: str) -> bool:
        with self._lock:
            record = self._users.get(user_id)
            if record is None:
                return False
            if record.get("role") == "admin":
                # 服务层闸门：管理员停用等于自断唯一能恢复访问的身份——全站
                # fail-closed 开关只有这一个号能拧。R2 验收项，路由绕不过来。
                return False
            record["disabled"] = True
            record["status"] = "disabled"
            # 封号也要连带清掉静默重登（判据 6）：否则"我先停用你"只是把人挡在
            # 业务端点之外，而他手里那把 secret 还在，一旦有人误开 enable 或被别的
            # 路径绕过停用判定，会话就自己回来了。令牌这边不删（enable_user 的
            # 对称语义靠 status/disabled 判定，删了反而无法解释"恢复访问"）。
            self._wipe_secrets_only(record)
            self._flush()
            return True

    def enable_user(self, user_id: str) -> bool:
        # disable 的对称动作。rotate_token 刻意不再顺手清掉 disabled（那等于把
        # 撤销抵消掉），所以"恢复访问"这条路径必须显式存在，否则运维只能删号重建。
        with self._lock:
            record = self._users.get(user_id)
            if record is None:
                return False
            record["disabled"] = False
            record["status"] = "active"
            self._flush()
            return True

    def admin_create_user(self, username: str, password: str,
                          security_answers: list = None,
                          role: str = "user") -> dict:
        """管理端建号（v0.24 T3.1）：初始口令由管理员设定，新账号首登必须改密。

        与 register 同一个形状闸门与"慢哈希挪到锁外"的纪律；两处刻意的不同：
        ① 不发会话令牌——建号动作是管理操作，执行者没有以新身份登录的资格；
        ② must_change_password 恒为 True：口令经了别人的手，就还不属于这个人的秘密。
        找回答案依旧可选、给就给满三条（与 register 同一判据）。role 默认 user；
        HTTP 面永不传它（管理员提权只能走 offline 工具 + 重启，见
        tools/create_admin_account.py），这里保留参数是为了让那条工具复用同一套
        形状校验与慢哈希纪律。
        """
        cleaned = self._normalize_username(username)
        pw = self._check_password_shape(password)
        if role not in ("user", "admin"):
            raise AuthError("角色不合法")
        keys = None
        if security_answers is not None:
            keys = _check_answer_shapes(security_answers)
        pw_hash = hash_password(pw)
        answer_hashes = [hash_password(k) for k in keys] if keys is not None else None

        lc = cleaned.casefold()
        with self._lock:
            if any(u.get("username_lc") == lc for u in self._users.values()):
                raise AuthError("该用户名已存在", taken=True)
            record = {
                "user_id": self._new_user_id(),
                "username": cleaned,
                "username_lc": lc,
                "pw_hash": pw_hash,
                "tokens": [],
                "role": role,
                "disabled": False,
                "status": "active",
                "must_change_password": True,
                "created_at": _now(),
                "last_used_at": _now(),
                "avatar_preset_id": avatar.random_preset(),
                "avatar_key": self._new_avatar_key_locked(),
            }
            if answer_hashes is not None:
                record["answer_hashes"] = answer_hashes
            self._users[record["user_id"]] = record
            self._flush()
            return dict(record)

    def admin_reset_password(self, user_id: str, new_password: str) -> bool:
        """管理员替某人重置口令：名下令牌全部作废，并要求该人首登改密。

        形状校验在读库之前——"新口令太短"是管理员自己的手滑，不该先替对方回答
        "这个人存在吗"。不碰 disabled：重置口令与解除停用是两件事，混在一起
        等于把停用闸门只对 login 生效的老病重新生一遍（对照 test_auth.py 的
        结构性锁）。落盘走 _flush 的原子写，与全库同一口径。
        """
        pw = self._check_password_shape(new_password)
        pw_hash = hash_password(pw)
        with self._lock:
            record = self._users.get(user_id)
            if record is None:
                return False
            record["pw_hash"] = pw_hash
            record["tokens"] = []
            self._clear_token_tables(record)
            self._wipe_secrets_only(record)
            record["must_change_password"] = True
            self._flush()
            return True

    def change_password(self, user_id: str, current_password: str,
                        new_password: str, keep_token: str = None) -> dict:
        """本人出示原口令改密：除 keep_token 外名下其余会话作废，并清改密旗标。

        与三题自助 reset 的"全端掉线"刻意不同：这里的动机通常是"换个口令"而不是
        "口令可能泄露"，把正在敲键的这台设备一起踢下线是 rude 且没必要。
        失败措辞可以说实话：这是一个已出示有效会话凭据的端点，"原口令不正确"
        不构成新的免凭据信道。状态码靠 reauth 标记传递，不靠文案相等判——
        与 taken/charge 同一纪律（终审 F4）。
        """
        new_pw = self._check_password_shape(new_password)
        new_hash = hash_password(new_pw)
        keep_digest = hash_token(keep_token) if keep_token else None
        with self._lock:
            record = self._users.get(user_id)
            if record is None:
                raise AuthError("身份已不在库里，请重新登录", reauth=True)
            if not _check_password(current_password, record.get("pw_hash")):
                raise AuthError("原口令不正确", reauth=True)
            record["pw_hash"] = new_hash
            if keep_digest is not None:
                # 留下调用方这一枚、作废其余——filter 的方向就是这句："留匹配、
                # 删不匹配"。写反过一次，症状是改密的这台设备自己先掉线。
                dropped = [s for s in (record.get("tokens") or [])
                           if not _token_matches(s, keep_digest)]
                record["tokens"] = [s for s in (record.get("tokens") or [])
                                    if _token_matches(s, keep_digest)]
            else:
                dropped = list(record.get("tokens") or [])
                record["tokens"] = []
            # 被作废的那些枚，平行表跟着删；排水窗整张清空——改密是一次**吊销**，
            # 吊销不许继承 renew 那 60 秒的宽容（判据 6 的后半）。
            for stale in dropped:
                for table_name in ("token_issued_at", "token_absolute_deadline"):
                    table = record.get(table_name)
                    if isinstance(table, dict):
                        table.pop(stale, None)
            record["token_revoked_at"] = {}
            self._wipe_secrets_only(record)
            record["must_change_password"] = False
            self._flush()
            return dict(record)

    def set_must_change_password(self, user_id: str, flag: bool = True) -> bool:
        """给"管理员建号/重置口令后首登必须改密"预留的服务层开关（R2 用）。"""
        with self._lock:
            record = self._users.get(user_id)
            if record is None:
                return False
            record["must_change_password"] = bool(flag)
            self._flush()
            return True

    def must_change_password(self, user_id: str) -> bool:
        """读取侧：缺字段按 False 兼容——老库里本来就没有这一列。"""
        with self._lock:
            record = self._users.get(user_id)
            return bool(record and record.get("must_change_password"))

    # ---------- owner-private avatar ----------

    def _avatar_record_locked(self, user_id: str) -> dict:
        record = self._users.get(user_id)
        if not isinstance(record, dict) or _is_disabled(record):
            raise avatar.AvatarUnavailable("此账号不可修改头像")
        return record

    def _new_avatar_key_locked(self) -> str:
        # Refuse reuse even if a key collides with a still-live account or a
        # sidecar left after an older-server deletion / failed cleanup.
        directory = os.path.join(os.path.dirname(self.path), "avatars")
        while True:
            key = secrets.token_hex(16)
            path = os.path.join(directory, key + ".json")
            if (not any(u.get("avatar_key") == key for u in self._users.values())
                    and not os.path.lexists(path)):
                return key

    def _avatar_path_locked(self, record: dict) -> str | None:
        key = record.get("avatar_key")
        if key is None:
            return None
        if (not avatar.valid_key(key) or
                any(other is not record and other.get("avatar_key") == key
                    for other in self._users.values())):
            # Manual/legacy corrupt records must not share a private sidecar.
            raise avatar.AvatarError("头像记录无效")
        # Private sidecar is next to the actual AuthStore, including USERS_DB_PATH
        # override; no caller-provided filename, URL, or raw user ID in filesystem path.
        return os.path.join(os.path.dirname(self.path), "avatars", key + ".json")

    def _avatar_profile_locked(self, record: dict) -> avatar.AvatarProfile:
        path = self._avatar_path_locked(record)
        if path:
            stored = avatar.load_profile(path)
            if stored is not None:
                return stored
        return avatar.default_profile(record["user_id"], record.get("avatar_preset_id"))

    def avatar_profile(self, user_id: str) -> avatar.AvatarProfile:
        # BOOTSTRAP_PRINCIPAL is not a registered account; no shared mutable blob
        # is invented for default_user and no bootstrap credentials enter avatar storage.
        if user_id == "default_user":
            return avatar.default_profile(user_id, editable=False)
        with self._lock:
            return self._avatar_profile_locked(self._avatar_record_locked(user_id))

    def _write_avatar_locked(self, record: dict, profile: avatar.AvatarProfile) -> avatar.AvatarProfile:
        path = self._avatar_path_locked(record)
        if path is None:
            # Legacy records retain their deterministic old preset. Allocate an
            # unguessable sidecar key only on edit; atomically persist key first.
            record["avatar_key"] = self._new_avatar_key_locked()
            try:
                self._flush()
            except BaseException:
                record.pop("avatar_key", None)
                raise
            path = self._avatar_path_locked(record)
        # One atomic sidecar contains the complete current avatar revision. The
        # large raster never inflates users.json, which login/renew write frequently.
        avatar.ensure_private_directory(os.path.dirname(path))
        if os.path.islink(path):
            raise avatar.AvatarError("头像记录无效")
        write_json_atomic(path, profile.stored())
        return profile

    def set_avatar_preset(self, user_id: str, preset_id: str) -> avatar.AvatarProfile:
        preset = avatar.require_preset(preset_id)
        with self._lock:
            record = self._avatar_record_locked(user_id)
            return self._write_avatar_locked(record, avatar.changed_profile(preset))

    def set_avatar_image(self, user_id: str, blob: bytes, mime: str) -> avatar.AvatarProfile:
        with self._lock:
            record = self._avatar_record_locked(user_id)
        # Bound image decoding off the identity lock: unrelated auth requests
        # shouldn't stall, and disabled/deleted accounts cannot commit after decode.
        canonical = avatar.normalize_image(blob, mime)
        with self._lock:
            current = self._avatar_record_locked(user_id)
            if current is not record:
                raise avatar.AvatarUnavailable("此账号不可修改头像")
            old = self._avatar_profile_locked(current)
            return self._write_avatar_locked(current, avatar.changed_profile(old.preset_id, canonical))

    def rotate_token(self, user_id: str) -> str:
        """强制全端重登：清掉所有旧会话令牌，只留新发的这一枚。

        有了多设备并存之后，"撤销"必须是清空整张令牌表——只换掉其中一枚等于什么
        都没撤销，别人手机上的那枚还能继续用。这里刻意不碰 disabled：换令牌是
        凭证动作，不是重新启用账号。
        """
        with self._lock:
            record = self._users.get(user_id)
            if record is None:
                raise AuthError("用户不存在")
            record["tokens"] = []
            self._clear_token_tables(record)
            self._wipe_secrets_only(record)
            # 强制全端重登 = 一段**新**会话的起点：锚点必须跟着挪，否则当老锚点
            # 已经贴近绝对上限时，刚发出来的这枚令牌生下来就带着一条"马上过期"的
            # 绝对到期时间（症状：管理员点了轮换，当事人几秒后被踢下线）。
            # 这里**不**发 device_secret：调用方是管理员，不是当事人本人，把静默
            # 重登能力交给一个没有出示当事人凭据的响应，等于多一条凭据分发面。
            record["session_anchor"] = time.time()
            token = self._issue_token(record)
            self._flush()
            return token

    def delete_user(self, user_id: str) -> bool:
        with self._lock:
            if user_id not in self._users:
                return False
            record = self._users[user_id]
            try:
                avatar_path = self._avatar_path_locked(record)
            except avatar.AvatarError:
                avatar_path = None              # never trust malformed paths
            del self._users[user_id]
            self._flush()
            if avatar_path:
                try:
                    directory = os.path.dirname(avatar_path)
                    if os.path.islink(directory) or getattr(os.path, "isjunction", lambda _: False)(directory):
                        raise OSError("unsafe avatar directory")
                    os.unlink(avatar_path)
                except FileNotFoundError:
                    pass
                except OSError:
                    # The account is already deleted; its random sidecar key is
                    # never reused or returned to callers. Do not log its path.
                    print("⚠️ 删除账号时头像文件未能清理，请检查数据目录权限")
            return True


auth_store = AuthStore()
