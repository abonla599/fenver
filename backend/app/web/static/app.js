/* Fenver PWA 主逻辑 */
/* release-marker-v0.62.0 */
/* release-marker-v0.60.0 */
/* release-marker-v0.59.0 */
/* release-marker-v0.58.0 */
/* release-marker-v0.57.0 */
/* release-marker-v0.56.0 */
/* release-marker-v0.55.0 */
/* release-marker-v0.54.0 */
/* release-marker-v0.53.0 */
/* release-marker-v0.52.0 */
/* release-marker-v0.51.0 */
/* release-marker-v0.50.0 */
/* release-marker-v0.49.0 */
/* release-marker-v0.48.0 */
/* release-marker-v0.47.1 */
/* release-marker-v0.47.0 */
/* release-marker-v0.46.1 */
/* release-marker-v0.46.0 */
/* release-marker-v0.45.1 */
/* release-marker-v0.45.0 */
/* release-marker-v0.44.0 */
/* release-marker-v0.43.0：用户主动授权的单文件元数据找回，严格确认、撤销及发布验收。 */
/* release-marker-v0.42.0：安卓核心与服务端模块化候选，正式签名物料及真机、服务端验收后发布。 */
/* release-marker-v0.36.9：本版只出安卓包（冷启动会话/设置首帧用本机快照，不再空等网络）；服务端仍 v0.40.0。 */
/* release-marker-v0.36.8：本版只出安卓包（语音界面铺满屏幕底、输入卡里重复的模型切换按钮移除、键盘弹出时长按不再进语音）；服务端仍 v0.40.0。 */
/* release-marker-v0.36.7：本版只出安卓包（安卓真机三条反馈：长按语音闸门不再被键盘排除、系统栏钉成画布色消除四角缝隙、检查更新胶囊改成只有发现新版才出现的「发现新版本」按钮并一步下载）；服务端仍 v0.40.0，后端源码未动。 */
/* release-marker-v0.40.1：本版只换服务端（#283 二次验证成功清本人失败预算、#225 审计落盘路径掩码、#230 个人面模型写操作补审计、#231 PUT id 口径统一、#229 编辑模型不洗全站默认、#293 嵌入返回值验形状与维度、#291 发版闸门补「上一版内容还在不在」、#326 闸门读 build 不走系统代理、#296 客户端自建连接判据改语法树、#334/#290 假话与判据源改正）；APK 仍 0.36.9。 */
/* release-marker-v0.40.0：本版只换服务端（官网安卓包下载提速：强 ETag 按版本号钉死 + 答 304 + 流式 FileResponse 支持断点续传，缓存头从 no-cache 改 must-revalidate；上下文界面整块退场、改由对话接近模型上限时自动压缩并把被移出的那几条交给模型压成前情摘要，原文一条不删；新增无副作用的 /v1/chat/summarize；模型芯片从输入卡搬到顶栏；网页版高度改 dvh 铺满屏幕）；APK 仍 0.36.6。 */
/* release-marker-v0.39.2：本版只换服务端（界面统一到官网墨绿单主题：网页版 App 与管理台改用官网色板、字体、圆角与组件形态，去掉外观切换，官网成为三端色板唯一真源；安卓源码同步改了但本版不出包）；APK 仍 0.36.4。 */
/* release-marker-v0.39.1：本版只换服务端（v0.39.0 从未上线，本版把模型驾驶舱一并带上线：上下文环与账本、按模型各存一份的会话预算、接力队列与立即插话、两栏模型菜单、终帧回传本轮 token 数；另修四处出站客户端误读会话代理导致的静默降级，启动脚本拉起后端前先清代理变量；思考档位这一格今天不出网）；APK 仍 0.36.4。 */
/* release-marker-v0.39.0：本版只换服务端（网页版 App 的模型驾驶舱：上下文环与账本、按模型各存一份的会话预算、接力队列与立即插话、两栏模型菜单、终帧回传本轮 token 数；思考档位这一格今天不出网）；APK 仍 0.36.4。 */
/* release-marker-v0.38.4：本版只换服务端（官网整轮改版：墨绿单主题、首屏标题回归品牌名、全站文案去 AI 腔、首屏改说价值并新增「不一样的地方」一节）；APK 仍 0.36.4。 */
/* release-marker-v0.38.3：本版只换服务端（官网视觉终版：首屏主次、浅色实拍、区块头绿带、全站去深色）；APK 仍 0.36.4。 */
/* release-marker-v0.38.2：本版只换服务端（官网产品化重设计与移动端适配）；APK 仍 0.36.4。 */
/* release-marker-v0.38.1：本版只换服务端（M-9 日志治理 B1，app/watchdog/cloudflared 日志移出 data）；APK 仍 0.36.4。 */
/* release-marker-v0.38.0：本版只换服务端（provider DNS pin + 审批清理 + 认证限速 + Actions SHA）；APK 仍 0.36.4。 */
/* release-marker-v0.37.7：本版只换服务端（#176 安全约束 + 审计 P0/H-1 代码项）；APK 仍 0.36.4。 */
/* release-marker-v0.37.6：本版只换服务端（管理台 MCP 外部工具分区 + 桌面 mobile-only 卡片回归锁）；APK 仍 0.36.4。 */
/* swap-marker-v0375-rebuild-20261026：历史改写后重建包与旧线上包的判别串，不参与版本推导。 */
/* release-marker-v0.37.5：本版只换服务端（MCP stdio 外部工具，管理员配置、默认关闭、逐次审批、进程树回收）；APK 仍 0.36.4。 */
/* release-marker-v0.37.4：本版只换服务端（搜索结果正文读取 web_read + fetch_core 单源出站判据 + local-use NAT64 拒绝）；APK 仍 0.36.4。 */
/* release-marker-v0.36.6：本版有安卓包（设置页版本行并入「检查更新」胶囊，更新各态的号码只进带标签的瞬态提示）；服务端仍是 v0.39.2。 */
/* release-marker-v0.36.5：本版有安卓包（界面统一到官网墨绿单主题：配色、字体、圆角、组件形态三端同源，去掉外观切换）；服务端仍是 v0.39.2。 */
/* release-marker-v0.36.4：本版有安卓包（管理台安全页攻击可视化；APK 0.36.4，native 与 0.36.1 相同）；服务端与壳同版。 */
/* release-marker-v0.36.3：本版只换服务端（管理台五分区改版、安全监控、反馈分页导出与审计脱敏）；APK 仍 0.36.1。 */
/* release-marker-v0.34.1：本版只换服务端（?v= 资源水印只接受纯数字；发给手机的安装包
 * 地址只许落在自家两个域上），前端代码一字未改。这一行的存在就是为了给
 * deploy\swap-package.ps1 的 -Marker 一个**真判据**——"只改后端"那一版的 app.js 与上一版
 * 逐字节相同，合法 marker 根本不存在，挑一个两边都有的串会让 ACCEPT 变成空转验收。
 * 下次发版若前端真改了内容，这行可以删；若又是只换后端，把这行改成新的版本号。 */
/* release-marker-v0.34.2：本版换的是安卓壳（设置 → 关于 → 版本 只显示一个号码）与后端
 * （SSRF 先解析再判段、索引 path 越界闸、token 总额熔断），前端这一份除本行外与在装机
 * 逐字节相同。同样是为了给 deploy\swap-package.ps1 的 -Marker 留一个**真判据**：上一版那
 * 一行标记在装机里也有，拿它当标记就是空转验收，所以这一版另起一行、上一行留着
 * （往回退时 -Rollback 指的正是被退掉的那一版）。
 * 下次发版若前端真改了内容，这两行都可以删；若又是只换后端，照此再补一行新的版本号。 */
/* release-marker-v0.36.2：本版只换服务端（嵌入密钥单源 EMBEDDINGS_PROVIDER_ID +
 * 更新通道 _self_origin 的 Host 白名单与 XFP 可信对端闸），没有安卓包，versionName
 * 保持 0.36.1。这一行的存在是给 deploy\swap-package.ps1 的 -Marker 一个**真判据**：
 * 它是新包 app.js 里有、而 0.36.1 线上包里绝对没有的串。 */
/* release-marker-v0.36.1：本版有安卓包（设置/模型/记忆首帧直出、会话切换挤入卡片动效与流式跨会话守卫、原创图标语言）；服务端与壳同版。 */
/* release-marker-v0.36.0：本版有安卓包（极简原生 UI、气泡星芒图标与流畅度优化）；服务端与壳同版。 */
/* release-marker-v0.35.5：本版有安卓包（设置页首帧直接显示已加载模型，不再闪读取中）；服务端与壳同版。 */
/* release-marker-v0.35.4：本版有安卓包（会话抽屉取消异常修复）；服务端与壳同版。 */
/* release-marker-v0.35.3：本版只换服务端（修复官网更新日志页 CSP 行尾哈希）。 */
/* release-marker-v0.35.2：本版只换服务端（记忆嵌入后端恢复与存量向量迁移）。 */
/* release-marker-v0.35.1：本版只换服务端（任务面/安全/发版链收口）。 */
/* release-marker-v0.35.0：本版有安卓包（任务「需要你输入」卡片 + 挂起续跑）；服务端与壳同版。 */
/* release-marker-v0.34.3：本版只换服务端（公开可读的那几面自述不再带出这台机器的文件夹
 * 位置与所用的模型名；补发给别人的执行记录里，那一条要人拍板准不准的动作也遮掉了名字和
 * 当时的参数原文），前端这一份除本行外与在装机逐字节相同。同样是为了给
 * deploy\swap-package.ps1 的 -Marker 留一个**真判据**：只换服务端的一版不 bump 安卓版本号，
 * 装机侧读不到这一串、暂存侧读得到，两侧才分得开，拿两边都有的串当标记就是空转验收。
 * 这一串由 tools\release_marker.py 从本版版本号算出来，不是人挑的。 */
"use strict";

const $ = (id) => document.getElementById(id);

/* ---------------- 本机身份清单（方案 C：只记"谁"，不记"凭什么"） ----------------
 * 一台机器上可能同时记着几个人（设置 → 账户）。清单条目只是显示与偏好用的人名册
 * （userId/username/role/lastSessionId/providerId），**不含任何凭据明文**：运行时的
 * 会话身份是服务端签发的 httpOnly Cookie，JS 读不到、也替不了它换人。
 * 直接后果两条，都是方案 C 明说的代价：
 * - 换到清单里的另一个人 = 重新登录一次（switchTo 只是把登录表单预填好）；
 * - 移除一个非当前的人 = 只忘掉这台机器上他的名字，服务端他那枚令牌无从代撤销。
 * pref.sessionId / pref.provider 都只是"当前那一条"的派生读取，写只能走
 * addIdentity / setCurrent / dropIdentity 三个入口。
 *
 * 老版本（Bearer 头时代）留在 localStorage 里的明文由 upgradeIdentitiesToCookie
 * 一次性洗掉：当前那位的那一枚会先被 adopt 成 Cookie（升级不掉线），其余的连同
 * 键名一起蒸发。
 */
const IDENTITY_CAP = 5;
const ID_KEY = "identities", CURRENT_KEY = "currentId";

function readIdentities() {
  let raw;
  try { raw = JSON.parse(localStorage.getItem(ID_KEY) || "[]"); }
  catch (e) { return []; }          // 手改坏的 JSON 不该把 app 锁死：当没记过人
  // 判据不再要 x.token：方案 C 的条目本来就不存凭据。老清单里残留的明文由
  // upgradeIdentitiesToCookie 在启动时统一洗掉。
  return Array.isArray(raw) ? raw.filter((x) => x && x.userId) : [];
}

function saveIdentities(list) { localStorage.setItem(ID_KEY, JSON.stringify(list)); }

/** 当前那一条。currentId 缺失、或指向一个已经不在清单里的人 → 取最新那条并写回。
 *  没有这条兜底就会出现「记着 5 个人但开 app 说没登录」，而那个症状有两种实现。 */
function currentEntry() {
  const list = readIdentities();
  if (!list.length) return null;
  const want = localStorage.getItem(CURRENT_KEY);
  let hit = list.find((x) => x.userId === want);
  if (!hit) {
    hit = list.slice().sort((a, b) => (b.addedAt || "").localeCompare(a.addedAt || ""))[0];
    localStorage.setItem(CURRENT_KEY, hit.userId);
  }
  return hit;
}

function patchCurrent(fields) {
  const hit = currentEntry();
  if (!hit) return;
  saveIdentities(readIdentities().map((x) =>
    x.userId === hit.userId ? Object.assign(x, fields) : x));
}

function setCurrent(userId) { localStorage.setItem(CURRENT_KEY, userId); }

function addIdentity(res) {
  // res 里可能有 token（登录/注册响应体），这里**一个字都不落**：清单只记"谁"。
  // adopt 已在 afterAuth 里把那枚明文换成了 httpOnly Cookie，明文到此为止。
  const list = readIdentities().filter((x) => x.userId !== res.user_id);
  list.push({ userId: res.user_id, username: res.username || "", role: res.role || "user",
              lastSessionId: "", providerId: "",
              addedAt: new Date().toISOString() });
  setCurrent(res.user_id);
  while (list.length > IDENTITY_CAP) {
    const oldest = list.slice().sort((a, b) =>
      (a.addedAt || "").localeCompare(b.addedAt || ""))[0];
    list.splice(list.indexOf(oldest), 1);
    // 顶号只忘本机：明文早就不在 JS 手里，替他撤销服务端会话这件事做不到了。
    // 兜底在服务端——每人令牌总数封顶（auth.MAX_SESSION_TOKENS）加管理员撤销。
  }
  saveIdentities(list);
}

/** 移除 = 忘掉这台机器上的人。
 *  当前这个人多一步真撤销：让服务端作废会话 Cookie 里那枚，再把 Cookie 本身刮掉。
 *  非当前的人只能忘本机——JS 早就不碰他的凭据明文，服务端那一枚只能靠
 *  总数封顶与管理员撤销收尾（方案 C 的既成代价，写在文件头那段里）。 */
async function dropIdentity(userId) {
  const hit = readIdentities().find((x) => x.userId === userId);
  if (!hit) return true;
  if ((currentEntry() || {}).userId === userId) {
    try {
      await API.logout();
    } catch (e) {
      /* 401/403 是"服务器本来就不认这枚会话"（账号被管理员删过、或被轮换过）：
         撤销要达到的目的已经达成，本机条目照删。其余失败（断网、5xx）留着条目——
         那种情况下会话可能还活着，"看起来删掉了但那枚还能用"比没删更糟。
         判据只看 HTTP 状态：文案会被服务端改，状态码不会。 */
      if (e.status !== 401 && e.status !== 403) {
        setStatus("没能退出那个账号：" + e.message + "；他还留在这台机器的清单里", true);
        return false;
      }
    }
  }
  saveIdentities(readIdentities().filter((x) => x.userId !== userId));
  // v0.35.0 #143②：本机不再保存续命凭据（它住在 httpOnly Cookie 里，JS 碰不到）。
  // 退当前会话时服务端已吊销这个人的全部 secrets 并刮掉 Cookie；移除别人的条目
  // 只忘名字，不再有本机那一格要清。
  return true;
}

/** 服务端已经认出人、这台机器却一个人都没记过 —— AUTH_MODE=disabled 的本机管理员
 *  就是这一路：不需要登录，/v1/auth/me 直接回 default_user。此时清单为空，
 *  currentEntry() 回 null，patchCurrent 整块空转，于是 pref.sessionId / pref.provider
 *  写进去就蒸发：每条消息各自新建一个会话（replaceMessages 第一句 return 走人，
 *  服务端里留下若干条空「新对话」而正文一个字都没有），刷新即丢对话，导出永远
 *  换不到票据（拼出 /v1/sessions//export-ticket），连选中的模型也不落地。
 *  只在清单为空时补这一条；清单里已有任何人的时候一个字都不动——那是别人在这台
 *  机器上的账户面。写入仍走 addIdentity 这个唯一出口，不另开第二条写路径。 */
function ensureIdentityFromMe(me) {
  if (!me || !me.user_id || currentEntry()) return;
  addIdentity(me);
}

/** loadWho 成功之后把服务端说的"我是谁"写回当前那条：清单里的 username/role
 *  只是显示用的，真身永远以 /v1/auth/me 为准。 */
function touchIdentity(me) {
  if (me) patchCurrent({ username: me.username, role: me.role });
}

/** 一次性的老键迁移：多身份之前这台机器只记着一个人。
 *  方案 C 之后它的职责多一条：accessToken 这个键现在是**要洗掉的明文**，
 *  无论清单迁没迁过，它都不许活过这一次启动。 */
function migrateLegacyIdentity() {
  const token = localStorage.getItem("accessToken");
  if (token && !localStorage.getItem(ID_KEY)) {
    const entry = { userId: localStorage.getItem("userId") || "manual",
                    username: "", role: "user",
                    lastSessionId: localStorage.getItem("sessionId") || "",
                    providerId: localStorage.getItem("provider") || "",
                    addedAt: new Date().toISOString() };
    saveIdentities([entry]);
    setCurrent(entry.userId);
  }
  ["accessToken", "userId", "sessionId", "provider"].forEach((k) => localStorage.removeItem(k));
}

/** 一次性升级到方案 C：把清单与老键里所有凭据明文洗出本机。
 *
 *  Bearer 头的年代里清单条目带 token 字段——那是躺在 localStorage 里谁都能读的
 *  会话凭据。升级路径只有一条正确的：当前那位的那枚先 adopt 成 httpOnly Cookie
 *  （人不掉线、也不逼他重打密码），其余的连同键名一起删——非当前那位的明文
 *  本来就不该再被任何请求头带上场，留着只有泄露价值。adopt 失败（口令已被撤销）
 *  同样删：拿一枚废令牌换一次"看起来在线"是自欺。
 *  跑完这条之后，全机任何存储里都不再存在凭据明文，这是本函数的唯一判据。
 */
async function upgradeIdentitiesToCookie() {
  migrateLegacyIdentity();
  let raw;
  try { raw = JSON.parse(localStorage.getItem(ID_KEY) || "[]"); }
  catch (e) { raw = []; }
  if (!Array.isArray(raw)) raw = [];
  const cur = currentEntry();
  let dirty = false;
  for (const x of raw) {
    if (x && typeof x.token === "string" && x.token) {
      if (cur && x.userId === cur.userId) {
        try { await API.adopt(x.token); } catch (e) { /* 废令牌：删得理直气壮 */ }
      }
      delete x.token;
      dirty = true;
    }
  }
  if (dirty) saveIdentities(raw.filter((x) => x && x.userId));
}

const pref = {
  get provider() { return (currentEntry() || {}).providerId || ""; },
  set provider(v) { patchCurrent({ providerId: v || "" }); },
  get sessionId() { return (currentEntry() || {}).lastSessionId || ""; },
  set sessionId(v) { patchCurrent({ lastSessionId: v || "" }); },
  get temperature() { return Number(localStorage.getItem("temperature") || 0.7); },
  set temperature(v) { localStorage.setItem("temperature", String(v)); },
  get contextTokensK() { return Number(localStorage.getItem("contextTokensK") || 8); },
  set contextTokensK(v) { localStorage.setItem("contextTokensK", String(v)); },
  /* 单主题：不再存 theme 偏好、不再读系统明暗。配色只有官网那一套墨绿。 */
  /* 方案 C 起 pref 不再有 token 这一项——运行时凭据是 httpOnly Cookie，
   * JS 既读不到也不该想读。userId 仍是清单字段，只是"这台机器记着谁"。 */
  get userId() { return (currentEntry() || {}).userId || ""; },
  persona(sessionId) { return localStorage.getItem("persona:" + sessionId) || ""; },
  setPersona(sessionId, text) {
    text ? localStorage.setItem("persona:" + sessionId, text) : localStorage.removeItem("persona:" + sessionId);
  },
};

const state = {
  sessions: [],
  sessionListRequest: null,
  messages: [],
  providers: [],          // /v1/models 派生的清单
  serverDefault: null,    // /v1/models 报的"不给 id 时服务端会用哪个"；唯一答案
  presets: {},
  pending: [],            // 待发送附件 [{id,name,kind,size,url}]
  streaming: false,
  registering: false,     // 注册请求在途：与 streaming 同一个套路，挡双击
  switching: false,       // 切换在途：双击清单会并发跑两套"清屏 + 重取"，后到的盖住先到的
  controller: null,
  filter: "",
  sessionContentSearch: null,
  sessionArchive: null,
  sessionArchiveView: false,
  sessionArchiveMutation: null,
  memoryQuery: "",
  editingProvider: null,
  editingScope: null,     // "admin"=改共享条目（管理员面）| "mine"=我的模型 | null=表单没开
  myDefault: null,        // /v1/me/providers 报的"我的默认"，服务端持久化那份
  me: null,               // /v1/auth/me 的结果；null = 还不知道自己是谁
  currentRunId: null,     // 这一轮流式对话的 run_id：停止要打服务端取消、断线续播也认它
  // v0.40 自动压缩：compactingBySession 是"这个会话已经有一个摘要请求在途"的闸——
  // renderContextRing 一轮会调十几次，不设闸就是十几次并发的付费调用。
  compactingBySession: {},
  // contextSummaryBySession 是"被移出发送范围的那几条"压成的前情摘要，
  // 由 outbound 挂在 persona 之后发出去。换身份时与 contextDropBySession 一起清。
  contextSummaryBySession: {},
  // v0.39.x 驾驶舱（Task 4）：环与账本的两张按会话表，都是内存态、随换身份清空。
  // contextDropBySession 是"轻量整理后本轮发送从最早切掉几条"（只影响发送，不动历史原文）；
  // lastUsageBySession 记上一轮 done.usage 的校准锚点 {prompt_tokens, clientK, providerId}。
  contextDropBySession: {},
  lastUsageBySession: {},
  // v0.39.x 驾驶舱（Task 9）：模型卡与能力写口的本机态。
  // providerRecords 是 PUT 的**唯一**完整记录来源（/v1/me/providers 的 shared+mine 按 id
  // 缓存）——PUT 是全量语义，拿 /v1/models 的目录项凑等于把 base_url 洗掉。随身份清：
  // 上一个人的 base_url/记录不许跟着下一次保存发出去。
  providerRecords: {},
  providerViewEpoch: 0, // invalidates in-flight model reads and receipts on identity reset
  modelDetailId: "",        // 高级选项所对应的模型
  modelPinned: "",          // 本次高级选项固定到哪条模型
  modelCardOpen: false,     // 默认只显示快切清单，显式打开高级选项才展开
  modelManage: false,       // 能力编辑区开没开（模型管理与模型卡共用同一份字段）
  modelDetailError: "",     // 服务端那句人话落在卡上，不弹窗
  // 保存成功那一句绑着**它属于哪张卡**：保存要等一次 PUT + 两次重读，期间 hover 到别的行
  // 是常事；不绑 id 的话成功句会印在别人家（模型名不同，看起来像"改完 A 结果 B 变了"）。
  modelSaved: null,         // { id, text } | null
  // Task 13A §5.3：那句"偏好里的档位不在清单里、已回到默认档"只说一次，本机态记着
  // 它属于哪张卡（同一张卡重复渲染不刷第二行）。它不是偏好的第二份真相——偏好仍然
  // 只有 fv.thinking.<userId>.v1 那一份（§1.3），这里只记"这句话印过没有"。随身份清。
  thinkingStaleLevel: null, // { id, level } | null
  // 预置（DeepSeek 那一排按钮）带来的初始上限，只在**新建**那一次随表单发出去。
  // 上限本身从此由模型卡单源持有；这一格不是"表单还能改上限"，是"新建时别把
  // PRESETS 里写好的 1000K 丢掉"（providers.py 的 PRESETS["deepseek"]，官方 v4 系 1M token）。
  // 编辑已有条目、开空白表单都必须清成 null，否则一次编辑会把预置值盖回库里那份。
  presetMaxContextK: null,
  // 预算被模型上限夹过一次的那笔账：{ id, from, to }，由 syncCtxRow/setContextBudget 记，
  // 卡片印一次就清（spec §3.2「提示一次，不静默保留越界值」）。也是本机态，随身份清。
  budgetClamped: null,
  // A claimed, not yet admitted ordinary send remains visible as a local
  // pending bubble. It never enters state.messages or the outbound transcript.
  pendingDispatch: null,
};

// 实例只在三个工厂齐备后建立。旧缓存 HTML 可能仍只有 app.js。
let accumulateTrace, closePendingTrace, paintTrace, setTraceOpen, traceTickStart, traceTickStop;
let feedbackPage, taskCenter, schedulePage, deviceContextPage, scheduledChatCards, personalUsagePage;

function initializePageModules() {
  if (taskCenter) return;
  ({
    accumulateTrace, closePendingTrace, paintTrace, setTraceOpen, traceTickStart, traceTickStop,
  } = createChatTrace($));
  feedbackPage = createFeedbackPage({ $, API });
  // Optional feature: old cached HTML or an absent/newer factory cannot block login or chat.
  if ($("rowDeviceContext") && $("paneDeviceContext") && $("deviceContextState")
      && $("deviceContextAge") && $("deviceContextScope") && $("deviceContextRefresh")
      && $("deviceContextRevoke") && typeof API.deviceContextStatus === "function"
      && typeof API.revokeDeviceContext === "function" && typeof createDeviceContextPage !== "undefined"
      && pageModuleReady(createDeviceContextPage)) {
    deviceContextPage = createDeviceContextPage({ $, API, ownerId: () => {
      const confirmed = state.me && state.me.user_id;
      return confirmed && confirmed === pref.userId ? confirmed : "";
    } });
  }
  if (["rowPersonalUsage","panePersonalUsage","personalUsageDay","personalUsageCalls","personalUsageTokens",
       "personalUsageUnknown","personalUsageStatus","personalUsageRows","personalUsageRefresh"].every(id => $(id))
      && typeof API.personalUsage === "function" && typeof createPersonalUsagePage !== "undefined"
      && pageModuleReady(createPersonalUsagePage)) {
    personalUsagePage = createPersonalUsagePage({ $, API,
      scope: () => {
        const owner = state.me?.user_id;
        return owner && owner === pref.userId && !state.composerAuthBlocked && !state.switching
          ? { owner, generation: state.composerAuthGeneration || 0, origin: location.origin } : null;
      },
      visible: () => document.visibilityState === "visible" &&
        !$("settings").classList.contains("hidden") && !$("setPages").classList.contains("hidden") &&
        !$("panePersonalUsage").classList.contains("hidden"),
    });
  }
  schedulePage = createSchedulePage({ $, API, needsAuth, ownerId: () => {
    const confirmed = state.me && state.me.user_id;
    return confirmed && confirmed === pref.userId ? confirmed : "";
  } });
  if (typeof createScheduledChatCards === "function" &&
      typeof API.automationChatProposals === "function" &&
      typeof API.automationChatList === "function" &&
      typeof API.automationChatDetail === "function" &&
      typeof API.automationChatConfirm === "function") {
    scheduledChatCards = createScheduledChatCards({
      API, scopeCurrent: (scope,rows) => sameComposerScope(scope) && rows === state.messages &&
        !state.streaming && !state.composerPreparing && !state.regeneration &&
        !hasUnsafeHistory() && document.visibilityState === "visible"
    });
  }
  taskCenter = createTaskCenter({
    $, API, NetMinder, needsAuth,
    ownerId: () => {
      const confirmed = state.me && state.me.user_id;
      return !state.composerAuthBlocked && confirmed === pref.userId ? confirmed || "" : "";
    },
    providerId: () => pref.provider,
    sessionScope: () => {
      const scope = composerScope();
      return scope.sid && sameComposerScope(scope) ? scope : null;
    },
    sessionCurrent: scope => sameComposerScope(scope),
  });
}

/* 当前 HTML 会按序加载三个经典脚本，正常启动不额外请求。旧骨架或资源漏载时，
   只补取本页约定的同源文件；工厂版本不匹配必须停止，不能把不兼容模块接到身份/聊天上。 */
function pageModuleReady(factory) {
  return typeof factory === "function" && factory.pageModuleVersion === 1;
}

async function ensurePageModules() {
  const modules = [
    ["task-center.js", () => typeof createTaskCenter !== "undefined" && createTaskCenter],
    ["chat-trace.js", () => typeof createChatTrace !== "undefined" && createChatTrace],
    ["settings-feedback.js", () => typeof createFeedbackPage !== "undefined" && createFeedbackPage],
    ["schedule-page.js", () => typeof createSchedulePage !== "undefined" && createSchedulePage],
  ];
  const token = String(window.__ASSETS__ || "");
  await Promise.all(modules.map(([name, getFactory]) => {
    if (pageModuleReady(getFactory())) return Promise.resolve();
    return new Promise((resolve, reject) => {
      const script = document.createElement("script");
      script.src = name + (/^[0-9]+$/.test(token) ? "?v=" + token : "");
      script.onload = () => {
        if (pageModuleReady(getFactory())) resolve();
        else reject(new Error(name + " incompatible"));
      };
      script.onerror = () => reject(new Error(name + " unavailable"));
      document.head.appendChild(script);
    });
  }));
}

/* ---------------- 小工具 ---------------- */
function setStatus(text, isErr) {
  const el = $("statusHint");
  el.textContent = text || "";
  el.classList.toggle("err", !!isErr);
}

/* 单主题：theme-color 固定写在 index.html 的 <head>，这里不再覆写，
   也不再切 data-theme——CSS 里只有 :root 那一份色板。 */

function fmtSize(bytes) {
  if (bytes < 1024) return bytes + " B";
  if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(0) + " KB";
  return (bytes / 1024 / 1024).toFixed(1) + " MB";
}

/* token 估算：中日韩一个字≈一个 token，其余约四个字符一个。
   是估算不是分词器——目的只有一个：让"上下文长度"用模型的真实刻度说话，
   而不是"一句很长的话"和"一个空洞"都算一条。 */
function estimateTokens(text) {
  const s = String(text || "");
  const cjk = (s.match(/[\u2e80-\u9fff\uf900-\ufaff\uff01-\uff60]/g) || []).length;
  return cjk + Math.ceil((s.length - cjk) / 4);
}

/* 按 token 预算从最近一条往回收：最后一条永远带上（它就是本轮要回答的话），
   往前遇到塞不下的就到此为止——不回头丢中间，那会把对话剪成读不懂的碎片。 */
function truncateWithin(list, budgetTokens) {
  const out = [];
  let used = 0;
  for (let i = list.length - 1; i >= 0; i--) {
    const cost = estimateTokens(list[i].content) + 4;   // +4：role/包装的固定开销
    if (out.length && used + cost > budgetTokens) break;
    out.unshift({ role: list[i].role, content: list[i].content });
    used += cost;
  }
  return out;
}

/* 老键存的是"条数"（2..40 条）。条和 token 不是一个刻度，就地按一条≈0.5k 换算
   写进新键；换算只发生一次，之后读数只走 contextTokensK。 */
function migrateContextPref() {
  if (localStorage.getItem("contextTokensK") !== null) return;
  const old = Number(localStorage.getItem("contextWindow") || 0);
  if (old > 0) {
    localStorage.setItem("contextTokensK",
      String(Math.min(60, Math.max(2, Math.round(old / 2)))));
  }
}

/* v0.39.x 模型驾驶舱：本会话预算按「用户 + provider」存；旧 contextTokensK 只用于迁移。 */
function contextBudgetStorageKey() {
  return "fv.contextBudget." + (pref.userId || "anon") + ".v1";
}

function readContextBudgets() {
  try {
    const raw = JSON.parse(localStorage.getItem(contextBudgetStorageKey()) || "{}");
    return raw && typeof raw === "object" ? raw : {};
  } catch (_) { return {}; }
}

function contextBudgetK(providerId) {
  const p = state.providers.find((x) => x.id === providerId);
  const cap = Math.max(1, Number(p && p.max_context_k) || 64);
  const map = readContextBudgets();
  const raw = map[providerId];
  const fallback = Number(pref.contextTokensK) || 8;
  const wanted = Number.isFinite(Number(raw)) ? Number(raw) : fallback;
  return Math.max(1, Math.min(cap, Math.round(wanted)));
}

function setContextBudget(providerId, k) {
  const p = state.providers.find((x) => x.id === providerId);
  const cap = Math.max(1, Number(p && p.max_context_k) || 64);
  const wanted = Math.round(Number(k) || 8);
  noteBudgetClamp(providerId, wanted, cap);   // 越界被夹：留一句该说的话，别静默
  const map = readContextBudgets();
  map[providerId] = Math.max(1, Math.min(cap, wanted));
  localStorage.setItem(contextBudgetStorageKey(), JSON.stringify(map));
}

/* 上限被调低时把预算夹下来必须吭一声（spec §3.2「夹到新上限并提示一次，不静默保留
   越界值」）。夹紧这个动作有两处：setContextBudget 写入时、syncCtxRow 发现存着的
   预算越过新上限而重写时——提示就钉在这两处，不在第三处猜。
   为什么必须先记一份 state.budgetClamped 而不是渲染时现算：夹紧会把越界值**覆盖掉**
   （spec 要的就是"不静默保留越界值"），下一次渲染再想算"夹了多少"已经没有原料了。
   这正是"提示一次"这四个字的含义，也是它必须绑 id 的原因（与 modelSaved 同一纪律：
   话只印在它属于的那张卡上）。 */
function contextBudgetWantedK(providerId) {
  const raw = Number(readContextBudgets()[providerId]);
  return Number.isFinite(raw) ? Math.round(raw) : 0;
}

function noteBudgetClamp(providerId, wanted, cap) {
  const from = Math.round(Number(wanted) || 0);
  const to = Math.max(1, Math.round(Number(cap) || 64));
  if (from > to) state.budgetClamped = { id: providerId, from: from, to: to };
}

function budgetClampNoteK(providerId) {
  const hit = state.budgetClamped;
  if (!hit || hit.id !== providerId) return "";
  return `这条模型的上限降到了 ${hit.to}K：这台设备上原本记着的预算是 ${hit.from}K，`
    + "已经按上限夹小，多出来的那部分不会带上。要把窗口放大，先把上限调回去、再拖"
    + "这只滑杆（原来那个数已经被夹掉，不会自己回来）。";
}

function migrateContextBudget() {
  if (localStorage.getItem(contextBudgetStorageKey()) !== null) return;
  const pid = pref.provider;
  if (!pid) return;
  setContextBudget(pid, Number(pref.contextTokensK) || 8);
  localStorage.removeItem("contextTokensK");
}

/* 校准：客户端估算与服务端真实 prompt_tokens 的比值夹在 [1,4] 内乘回读数。
   没有上一轮锚点（首条消息、或服务端没回 usage）时不校准，原样返回。 */
function calibrateUsedK(clientK, lastPromptK, lastClientK) {
  const c = Math.max(0, Number(clientK) || 0);
  const lp = Number(lastPromptK) || 0;
  const lc = Number(lastClientK) || 0;
  if (lp <= 0 || lc <= 0) return Math.round(c);
  const ratio = Math.max(1, Math.min(4, lp / lc));
  return Math.round(c * ratio);
}

/* 分段：已知段（persona/history/input，原始估算口径）之外的一切——系统提示、
   检索注入、校准差额——收进 residual，不在客户端假装认识服务端注入了什么。 */
function contextSegments(usedK, parts) {
  const known = Math.max(0, Number(parts.persona) || 0) +
    Math.max(0, Number(parts.history) || 0) +
    Math.max(0, Number(parts.input) || 0);
  const residual = Math.max(0, Math.round(Number(usedK) || 0) - Math.round(known));
  return { known, residual, parts: { ...parts, residual } };
}

/* 轻量整理：整段历史按 token 预算从最近一条往回收（truncateWithin 的规则），
   丢了多少按条数差算——truncateWithin 重建了对象，按引用比对会把每条都数成丢的。
   下限取 0 不取 500：这是"整理"不是"发送"，小预算（甚至 0）也得真吐出差额，
   最后一条仍由 truncateWithin 的"必带"规则兜住，行为与 outbound 同一口径。 */
function dropOldestToBudget(list, budgetTokens) {
  const before = (list || []).reduce((n, m) => n + estimateTokens(m.content) + 4, 0);
  const kept = truncateWithin(list || [], Math.max(0, Number(budgetTokens) || 0));
  const droppedCount = Math.max(0, (list || []).length - kept.length);
  return {
    kept, droppedCount,
    keptRoles: kept.map((m) => m.role),
    freedK: Math.max(0, Math.round((before - kept.reduce((n, m) => n + estimateTokens(m.content) + 4, 0)) / 1000)),
  };
}

/* 当前模型允许把预算拖到多远（K token）：读模型档案的 max_context_k。
   后端 catalog/_public 已过一遍归一，这里拿到的必是数字；清单还没回来
   （冷启动、未登录）时兜到 64，与服务端缺省同一口径。 */
function modelCapK() {
  const p = currentProvider();
  return (p && p.max_context_k) || 64;
}

/* 上下文账本里那一行「预算/上限 + 滑杆」：量程、步长与读数随当前模型重画。
   Task 9 起这行住在账本里（设置页那份已删），模型卡的预算滑杆读写同一份 map；
   读数与写数都走「用户 + provider」预算（contextBudgetK/setContextBudget），
   与 outbound 同源；清单没回来时只读不写，冷启动不会把大模型的设置误砍成 64。 */
function syncCtxRow() {
  // v0.40：滑杆与读数行随账本一起退场，这里只剩"夹预算"这一件真事——
  // 管理员把模型上限调小时把本机存着的越界值夹回来，并提示一次。原来那几行
  // 直接摸 DOM（range.max / ctxVal / ctxCap），元素没了再摸就是 TypeError 打断
  // loadModels 整条链路，所以先判存在再走。夹预算不依赖界面。
  const known = state.providers.length > 0;
  const cap = Math.max(2, modelCapK());
  const pid = budgetProviderId();
  const budget = contextBudgetK(pid);
  // 存着的那份预算越过**新**上限（管理员把上限调小了）：当场夹进 map 并记下这一笔，
  // 由模型卡提示一次。判据取 contextBudgetWantedK（map 里的原始值）而不是
  // contextBudgetK（读数时已经夹过）——拿夹过的数比上限，这个条件永远不成立，
  // 于是"夹到新上限"只发生在显示层，本机那份越界值一直躺着（spec §3.2）。
  const stored = contextBudgetWantedK(pid);
  if (known && stored > cap) {
    noteBudgetClamp(pid, stored, cap);
    setContextBudget(pid, cap);
  }
  renderContextRing();   // 这个钩子现在是自动压缩的触发点，不再是"画环"
}

/* ---------------- 自动压缩（v0.40） ----------------
 * 用户点名要的口径：「对话一长自动压缩，保留数据，保持上下文记忆」。
 *
 * 三件事必须同时成立，缺一条这个功能就是假的：
 *  ① 数据不丢——只把最早几条移出**本轮发送范围**（state.contextDropBySession），
 *     state.messages 一条都不删，往上翻还是原文，导出也还是全文；
 *  ② 不报错——发送前把历史压进当前模型的预算里，用户不会撞上"上下文超限"；
 *  ③ 记忆还在——被移出的那几条压成一段摘要挂在最前面，模型仍知道前面聊过什么。
 *
 * 摘要用**确定性抽取**（每条取首句、截到固定长度），不花一次模型调用：
 * 自动触发的东西如果每次都要钱，用户会在不知情的时候被扣费；而且要它
 * 同步出结果的话，发送会被网络拖住。确定性摘要至少稳定、免费、不发不出网。
 *
 * 触发点在 renderContextRing()——它本来就是"消息/预算/模型变了，重算发送
 * 范围"那个钩子，现在界面没了，钩子还在，正好给这件事用。
 */
const AUTO_COMPACT_RATIO = 0.75;     // 用量过预算的 75% 就提前压，不等撞墙
const AUTO_COMPACT_MAX_SRC = 12000;  // 送进摘要器的最长原文（字符）；再多就再切一半
const AUTO_COMPACT_TIMEOUT_MS = 20000;

/* 兜底摘要：模型摘要失败（断网/超时/无模型/接口报错）时用它。
 * 抽取式（每条取首句）不如模型总结，但它确定、免费、不会失败——自动触发的
 * 功能必须有一条永远走得通的路，否则断网时用户会直接撞"上下文超限"。
 * 判据：前情摘要这个说法与格式在 test_v0391_web_cockpit_ui 里被钉着。 */
const AUTO_COMPACT_HEAD = 80;

function extractiveSummaryOf(msgs) {
  const lines = msgs.map((m) => {
    const who = m.role === "user" ? "用户" : "助手";
    const one = String(m.content || "").replace(/\s+/g, " ").trim();
    const cut = one.length > AUTO_COMPACT_HEAD ? one.slice(0, AUTO_COMPACT_HEAD) + "…" : one;
    return who + "：" + cut;
  });
  return "【前情摘要】以下是本次对话更早的内容（原文仍在本会话里，可往上翻）：\n" + lines.join("\n");
}

/* 模型摘要：把要移出发送范围的那几条交给当前模型总结成一段前情。
 * ⚠️ 这是唯一一处"为用户动作之外再花一次模型调用"的地方，所以纪律很硬：
 *  ① 只在真的越过阈值那一刻触发一次，不是每轮都花；
 *  ② 请求里不带工具、不带附件、只要纯文本——它是一段摘要，不是一次对话；
 *  ③ 任何失败（无模型/断网/超时/非 2xx）都退回 extractiveSummaryOf，
 *     绝不因为摘要失败把用户这一轮卡住；
 *  ④ 摘要本身也占预算，超过预算 1/4 就从最早那几条继续丢，直到塞得下。
 * 原文进摘要器前先切到 AUTO_COMPACT_MAX_SRC 以内：摘要请求自己也要装得下。 */
async function compactWithModel(msgs, budgetTokens, scope) {
  if (!sameComposerScope(scope)) return extractiveSummaryOf(msgs);
  const cm = currentProvider();
  if (!cm) return extractiveSummaryOf(msgs);
  let src = msgs;
  while (src.length > 1 && estimateTokens(src.map((m) => m.content).join("")) > AUTO_COMPACT_MAX_SRC) {
    src = src.slice(Math.ceil(src.length / 2));
  }
  const transcript = src.map((m) => (m.role === "user" ? "用户：" : "助手：")
    + String(m.content || "")).join("\n\n");
  const payload = {
    model: cm.id, provider: cm.id,
    messages: [
      { role: "system", content:
        "你负责把一段对话压缩成前情摘要，供后续轮次继续使用。"
        + "只输出摘要正文，不要开场白、不要分点符号、不要评价。"
        + "必须保留：用户明确说过的偏好与约束、已经做出的决定、"
        + "尚未完成的事项、涉及的具体名字/数字/路径。"
        + "可以省略：寒暄、重复确认、已经解决的失败尝试。"
        + "长度控制在 300 字以内，用陈述句写成一段。" },
      { role: "user", content: "以下是需要压缩的对话：\n\n" + transcript },
    ],
  };
  try {
    const ctrl = typeof AbortController === "function" ? new AbortController() : null;
    const timer = ctrl ? setTimeout(() => ctrl.abort(), AUTO_COMPACT_TIMEOUT_MS) : null;
    let out = "";
    try {
      // 走专用端点，不走 /v1/chat：后者有 session_id 就落历史，摘要会变成
      // 用户说过的话。这里要的是"无副作用地问一句、拿一段文本"。
      const res = await API.summarize(Object.assign({ signal: ctrl ? ctrl.signal : undefined }, payload), scope.owner);
      out = String((res && res.reply) || "").trim();
    } finally {
      if (timer) clearTimeout(timer);
    }
    if (!out) return extractiveSummaryOf(msgs);
    let summary = "【前情摘要】下面是这次对话更早的内容（原文仍在本会话里，可往上翻）：\n" + out;
    // 摘要自己不能把预算吃光：超了就继续从最早处丢源材料再问一次是浪费，
    // 直接截断到 1/4 预算更稳——它只是前情，不是原文。
    const capTokens = Math.max(200, budgetTokens / 4);
    if (estimateTokens(summary) > capTokens) {
      const keepChars = Math.max(200, Math.floor(capTokens * 0.8));
      summary = summary.slice(0, keepChars) + "…";
    }
    return summary;
  } catch (_) {
    return extractiveSummaryOf(msgs);
  }
}

function ensureContextFits() {
  if (typeof activeIdleHistoryConflict === "function" && activeIdleHistoryConflict()) return;
  const scope = composerScope();
  if (!sameComposerScope(scope)) return;
  const cm = currentProvider();
  if (!cm) return;
  const sid = pref.sessionId;
  const persona = pref.persona(sid);
  const reserve = persona ? estimateTokens(persona) + 4 : 0;
  const budgetK = contextBudgetK(budgetProviderId());
  const budgetTokens = Math.max(500, budgetK * 1000 - reserve);
  const drop = state.contextDropBySession[sid] || 0;
  const live = state.messages.slice(drop).filter((m) => m.content && !m.transient);
  const used = live.reduce((n, m) => n + estimateTokens(m.content) + 4, 0);
  // 没到阈值就不动。阈值用比例而不是绝对值：小预算的模型（16K）和大预算的
  // （200K）都该在"还剩四分之一"的时候开始压，而不是各自定一个数字。
  if (used <= budgetTokens * AUTO_COMPACT_RATIO) return;
  const keep = dropOldestToBudget(live, budgetTokens).droppedCount;
  if (!keep) return;
  const moved = state.messages.slice(drop, drop + keep).filter((m) => m.content && !m.transient);
  if (!moved.length) return;

  // 发送范围立刻收窄——这一步不等网络，用户这一轮马上就不会超限。
  state.contextDropBySession[sid] = drop + keep;
  state.contextSummaryBySession = state.contextSummaryBySession || {};

  // 摘要是**异步**补上的：模型要多花一次调用，绝不把发送卡在它身上。
  // 这就是"先保证不超限，再保证不失忆"——两件事分开做，各自的失败不牵连对方。
  // 兜底摘要先落位：它确定、免费、不会失败。模型摘要回来后再覆盖。
  state.contextSummaryBySession[sid] = extractiveSummaryOf(moved);

  // 同一会话同一时刻只允许一个摘要请求在途。renderContextRing 是十余处共用的
  // 钩子，一轮里会连调十几次；不设闸就是十几次并发的付费调用。
  if (state.compactingBySession && state.compactingBySession[sid]) return;
  state.compactingBySession = state.compactingBySession || {};
  const compacting = state.compactingBySession;
  compacting[sid] = true;
  compactWithModel(moved, budgetTokens, scope).then((summary) => {
    // 只写回还是同一个会话的那一份：期间用户可能已经切走，
    // 把 A 的前情摘要挂到 B 的头上就是串会话（v0.36.1 那道守卫的同族）。
    if (summary && sameComposerScope(scope)) {
      state.contextSummaryBySession[sid] = summary;
    }
  }).catch(() => { /* 兜底摘要已经在了，这里失败不影响任何东西 */ })
    .then(() => { if (state.compactingBySession === compacting) compacting[sid] = false; });
}

function outbound() {
  const persona = pref.persona(pref.sessionId);
  const reserve = persona ? estimateTokens(persona) + 4 : 0;
  // 读数时再对模型上限取一次 min：这层夹逼现在住在 contextBudgetK 里
  // （按 provider 档案的 max_context_k），别指望界面刷新当唯一防线。
  // 预算的 provider 口径与环/账本/实发同源（budgetProviderId），各读各的必分叉。
  const budgetK = contextBudgetK(budgetProviderId());
  // v0.39.x 驾驶舱：轻量整理过的条数在这里真的生效——先按 drop 从最早处切掉，
  // 再走原有的过滤/截断。环上的读数（clientContextK）用的是同一个 offset，
  // "显示降了、实发也降"才是整理，只改显示是假功能。
  const drop = state.contextDropBySession[pref.sessionId] || 0;
  const msgs = truncateWithin(
    state.messages.slice(drop).filter((m) => m.content && !m.transient),
    Math.max(500, budgetK * 1000 - reserve));
  // v0.40 自动压缩：被移出发送范围的那几条，用一段确定性摘要顶在前面，
  // 于是"少发了历史"和"模型忘了前面"不是同一件事。摘要挂在 persona 之后，
  // 因为它比角色设定次要、但比本轮新消息更早。
  const summary = (state.contextSummaryBySession || {})[pref.sessionId];
  if (summary) msgs.unshift({ role: "system", content: summary });
  if (persona) msgs.unshift({ role: "system", content: persona });
  return msgs;
}

/* ---------------- 驾驶舱：上下文环与账本（Task 4） ----------------
 * 环的读数口径与 outbound 同源：clientContextK 里那条 slice(drop) 就是
 * outbound 的 drop，两边各自维护一套 offset 迟早分叉。校准锚点取
 * lastUsageBySession（done.usage 落账那份），预算取 contextBudgetK（按模型）。
 * renderContextRing 只做环自己的样式/无障碍标签，绝不回调 renderMessages——
 * 它挂在 renderMessages 的尾巴上，回调就是递归。 */
function clientContextK() {
  const drop = state.contextDropBySession[pref.sessionId] || 0;
  const msgs = state.messages.slice(drop).filter((m) => m.content && !m.transient);
  const persona = pref.persona(pref.sessionId) || "";
  const known = (persona ? estimateTokens(persona) + 4 : 0) +
    msgs.reduce((n, m) => n + estimateTokens(m.content) + 4, 0);
  return { known, msgs, persona };
}

function sessionQueueK() {
  const q = (state.queues && state.queues[queueKey(pref.sessionId)]) || { items: [] };
  return q.items.reduce((n, x) => n + (Number(x.k) || 0), 0);
}

function renderContextRing() {
  // v0.40 退场占位：上下文环已从界面移除，但 renderContextRing() 仍被
  // renderMessages / renderModelChip / queueUiRefresh 等十来处当"账本变了"的
  // 通用钩子调用。直接删函数会让那些调用点抛 ReferenceError，而那些调用点
  // 分散在消息、队列、模型三条链路里——为一次纯界面退场去改它们，风险远大于
  // 收益。这里保留同名函数、留一行 no-op，并把新的事（自动压缩）挂在这里，
  // 因为"发送范围要重算"恰好就是这些调用点在表达的意思。
  if (typeof ensureContextFits === "function") ensureContextFits();
}

/* ---------------- 上下文界面已整块退场（v0.40） ----------------
 * 用户点名「上下文长度撤掉」，但同一句话里给了替代口径：
 * 「对话一长自动压缩，保留数据，保持上下文记忆」。
 *
 * 所以退场的是**界面**，不是功能：
 *   · 环、账本面板、预算滑杆、"轻量整理"/"恢复完整发送"两颗按钮 —— 全删；
 *   · 预算与截断本身照旧在跑（contextBudgetK / truncateWithin / dropOldestToBudget），
 *     只是用户再也看不见、也调不动那个数字；
 *   · 压不下的部分由 ensureContextFits() 在发送前自动处理，并把被移出的
 *     那几条压成一段摘要挂回 outbound —— 原文一条不删，模型也不失忆。
 *
 * 这里删掉的五个函数（renderContextPanel / openContextPanel / closeContextPanel /
 * hideContextPanel / applyContextTidy）在退场后已无任何调用点；留着只会继续
 * 引用 ctxPanelBody 这类早已不存在的元素 id，而 app.js 引用不存在的 id
 * 是"静默打断其后所有事件绑定"的经典故障形状（test_web_pwa 的
 * test_all_js_element_ids_exist_in_html 判的就是它）。
 *
 * renderContextRing() 仍保留（见上），因为它是十余处代码共用的"发送范围要重算"
 * 钩子；它现在只做一件事：调 ensureContextFits()。 */
/* ---------------- 接力队列：内存状态机 ----------------
   首版队列只在内存：state.queues[sessionId] = {items, paused, sendingId}。
   不落 localStorage；每标签页一份；切身份由 resetQueuesForIdentity 清空。
   queueKey 是桶键的唯一归一点：空会话（""/null/undefined）落哨兵 "__draft__"，
   调用方混用 ""/null/"draft" 不再出现"同桶不同键"；真 id 恰为 "__draft__" 时
   与空会话同桶，是"真 id 用 String()"口径的固有局限，现网会话 id 非此形状。
   queueFor 惰性建桶——不假设页面启动时已经建好，draft/旧会话都从这一句进。 */
function queueKey(sessionId) {
  if (sessionId === null || sessionId === undefined || sessionId === "") return "__draft__";
  return String(sessionId);
}

function queueFor(sessionId) {
  const key = queueKey(sessionId);
  if (!state.queues) state.queues = {};
  if (!state.queues[key]) state.queues[key] = { items: [], paused: false, sendingId: null };
  return state.queues[key];
}

function enqueueQueueItem(sessionId, item) {
  const q = queueFor(sessionId);
  const chars = q.items.reduce((n, x) => n + String(x.text || "").length, 0);
  if (q.items.length >= 20 || chars + String(item.text || "").length > 20000) return false;
  q.items.push(item);
  q.paused = false;
  queueUiRefresh();
  return true;
}

function nextQueueItem(sessionId) {
  const q = queueFor(sessionId);
  /* 锁判据用 !== null，不用真值：条目 id 可能是 0 或 ""，真值判据会把锁漏掉。 */
  if (q.sendingId !== null) return null;
  const item = q.items.shift() || null;
  if (item) q.sendingId = item.id;
  queueUiRefresh();
  return item;
}

function finishQueueItem(sessionId, id) {
  const q = queueFor(sessionId);
  if (q.sendingId === id) q.sendingId = null;
  queueUiRefresh();
}

function pauseQueue(sessionId, paused) {
  queueFor(sessionId).paused = !!paused;
  queueUiRefresh();
}

/* 队列量一变，环上"待发 +NK"与排队条都得跟上（Task 4 接线 + Task 5 排队条）。
 * 守卫是必需的：Task 3 的纯状态机测试把这些函数单摘进无 DOM 的 vm 里跑，typeof 对未声明
 * 标识符不抛错，无环/无条可刷的环境里这两行等于不存在。 */
function queueUiRefresh() {
  if (typeof renderContextRing === "function") renderContextRing();
  if (typeof renderQueueStrip === "function") renderQueueStrip();
}

function canRelay(sessionId, currentSessionId, streaming, visibility) {
  /* 纯读：查询不许顺手建空桶（建桶是 queueFor 的写侧职责）。 */
  const q = state.queues && state.queues[queueKey(sessionId)];
  return !!q && q.items.length > 0 && !q.paused && !streaming &&
    queueKey(sessionId) === queueKey(currentSessionId) && visibility === "visible";
}

function resetQueuesForIdentity() {
  state.queues = {};
}

/* ---------------- 接力队列：网页排队条与自动发送（Task 5）----------------
 * 忙时 send 入队；上一条"正常完成"后隔一拍自动发下一条（maybeRelay）。
 * 任何一条闸（非正常结束 / 换了会话 / 换了身份 / 页面在后台）合上，队列就
 * 原地暂停并把话说明白——自动发送只能建立在"上一条真的发完了"上，半截流
 * 后面追发是新付费轮。条目永远只留一份：发不出去（send 回 false）就 unshift
 * 回队首，绝不静默丢用户的原文。排队条只活在内存：刷新即清空，与 state.queues 同生死。 */

/* 视觉闸：条目带图片附件、而当前（即将实发的）模型没声明 supports_vision，
 * 就不能自动发——发出去是白花一轮钱换一个读不到图的回答。 */
function relayImageBlocked(item) {
  return !!item && (item.attachments || []).some((a) => a && a.kind === "image") &&
    (currentProvider() || {}).supports_vision !== true;
}

/* 失败回队：放回队首（保持用户顺序）、暂停、清掉预载的待发附件引用——
 * 不 revoke：那些 blob url 还挂在条目上，等真发出去那一拍才轮到回收。 */
function putBackQueueItem(sessionId, item) {
  const q = queueFor(sessionId);
  if (!q.items.some((x) => x.id === item.id)) q.items.unshift(item);
  q.paused = true;
  renderQueueStrip();
  renderContextRing();
}

// UI-only representation of a captured pending user intent. Never fabricates
// message_ref/message_id and never participates in state.messages/history/outbound.
function pendingChatRows(route) {
  if (!sameComposerRoute(route)) return [];
  const q = state.queues && state.queues[queueKey(route.sid)];
  const claimed = state.pendingDispatch;
  const rows = (q?.items || []).map((item,index) => ({
    item, status: q.paused ? "未发送" : "等待发送",
    canRetry: index === 0 && q.paused && !state.streaming,
    editing: false
  }));
  if (claimed && !(q?.items || []).includes(claimed.item) && claimed.route.sid === route.sid && claimed.route.owner === route.owner &&
      claimed.route.origin === route.origin && claimed.route.epoch === route.epoch &&
      claimed.route.authGen === route.authGen)
    rows.unshift({item:claimed.item,status:"正在准备",canRetry:false,editing:true});
  return rows;
}
function pendingChatBubble(row, route) {
  const {item,status,canRetry,editing} = row;
  const node = document.createElement("div");
  node.className = "msg user pending-chat-row";
  const body = document.createElement("div");
  body.className = "msg-body";
  body.textContent = item.text || "";
  if (item.text || !item.attachments?.length) node.appendChild(body);
  if (item.attachments?.length) {
    const atts = document.createElement("div");
    atts.className = "msg-atts";
    for (const attachment of item.attachments) {
      const label = document.createElement("span");
      label.className = "att-tag";
      label.textContent = attachment.name || "附件";
      atts.appendChild(label);
    }
    node.appendChild(atts);
  }
  const controls = document.createElement("div");
  controls.className = "pending-chat-controls";
  const statusNode = document.createElement("span");
  statusNode.className = "pending-chat-status";
  statusNode.textContent = status;
  controls.appendChild(statusNode);
  const current = () => !editing && sameComposerScope(route) && queueFor(route.sid).items.includes(item);
  const action = (symbol,label,fn) => {
    const button=document.createElement("button");
    button.type="button";button.className="icon-btn";button.textContent=symbol;button.setAttribute("aria-label",label);
    button.title=label;button.onclick=()=>{if(current())fn()};
    controls.appendChild(button);
  };
  if (!editing) {
    action("✎","编辑未发送消息",()=>recoverPendingMessage(route,item));
    action("×","删除未发送消息",()=>{
      const q=queueFor(route.sid);
      q.items=q.items.filter(x=>x!==item);
      if (typeof revokeAttachmentUrl === "function") item.attachments?.forEach(revokeAttachmentUrl);
      renderQueueStrip();renderContextRing();
    });
    if (canRetry) action("↻","重新发送这条消息",()=>retryPendingMessage(route,item));
  }
  node.appendChild(controls);
  return node;
}
function recoverPendingMessage(route,item) {
  if (!sameComposerScope(route) || state.composerPreparing || !queueFor(route.sid).items.includes(item) ||
      $("input").value.trim() || state.pending.length || replyDraft ||
      (typeof attachmentOperationsBusy === "function" && attachmentOperationsBusy())) {
    setStatus("先发送或清理当前草稿，再编辑这条消息",true);return false;
  }
  if (item.attachments?.length && (typeof adoptAttachmentDraft !== "function" ||
      !adoptAttachmentDraft(route,item.attachments))) return false;
  const q=queueFor(route.sid);
  q.items=q.items.filter(x=>x!==item);
  $("input").value=item.text || "";autosize($("input"));$("input").focus();
  updateSendEnabled();renderQueueStrip();renderContextRing();
  return true;
}
function retryPendingMessage(route,item) {
  if (!sameComposerScope(route) || state.streaming || state.composerPreparing ||
      !requireConfirmedHistory()) return;
  const q=queueFor(route.sid);
  // A retry only admits the paused head, not an insert-ahead/interrupt action.
  if (!q.paused || q.sendingId !== null || q.items[0] !== item) return;
  if (relayImageBlocked(item)) {setStatus("当前模型不支持图片，请更换模型后再试",true);return;}
  q.paused=false;renderQueueStrip();
  maybeRelay({normal:true},route.sid,route.owner);
}
function renderPendingChatRows(inner) {
  if (!inner) return;
  inner.querySelector(".pending-chat-group")?.remove();
  const route=composerScope(), rows=pendingChatRows(route);
  if (!rows.length) return;
  const group=document.createElement("div");
  group.className="pending-chat-group";
  group.setAttribute("aria-live","polite");
  for (const row of rows) group.appendChild(pendingChatBubble(row,route));
  inner.appendChild(group);
}
function renderQueueStrip() {
  const host=$("messages");
  const inner=host?.querySelector(".messages-inner");
  const stick=host && host.scrollHeight-host.scrollTop-host.clientHeight<120;
  renderPendingChatRows(inner);
  if (stick) host.scrollTop=host.scrollHeight;
}

function restoreQueuedIntent(route,item,status) {
  if (route.owner !== pref.userId || route.owner !== state.me?.user_id ||
      route.origin !== location.origin || route.authGen !== (state.composerAuthGeneration || 0) ||
      state.composerAuthBlocked) return;
  putBackQueueItem(route.sid,item);
  if (sameComposerRoute(route)) setStatus(status,true);
}
function maybeRelay(result, sidAtSend, userAtSend) {
  if (pref.userId !== userAtSend || state.me?.user_id !== userAtSend || state.composerAuthBlocked) return;
  const route = composerScope();
  const q = queueFor(sidAtSend);
  if (!result || !result.normal || pref.sessionId !== sidAtSend ||
      pref.userId !== userAtSend || document.visibilityState !== "visible") {
    q.paused = true; renderQueueStrip(); return;
  }
  setTimeout(() => {
    if (!sameComposerScope(route) || state.streaming ||
        pref.sessionId !== sidAtSend || pref.userId !== userAtSend ||
        !canRelay(sidAtSend, pref.sessionId, state.streaming, document.visibilityState)) return;
    if (relayImageBlocked(q.items[0])) {
      q.paused = true; renderQueueStrip();
      setStatus("这条消息包含图片，当前模型不支持。更换支持图片的模型后重试。", true);
      return;
    }
    const item = nextQueueItem(sidAtSend);
    if (!item) return;
    if (!sameComposerScope(route)) { restoreQueuedIntent(route,item,"这条消息未发送"); finishQueueItem(route.sid,item.id); return; }
    state.pendingDispatch={route,item};renderQueueStrip();
    sendComposerIntent(item.text,item).then((started) => {
      if (started === false) restoreQueuedIntent(route,item,"这条消息未发送，内容已保留。");
    }).catch(() => restoreQueuedIntent(route,item,"发送遇到问题，内容已保留。"))
      .finally(() => {
        if (state.pendingDispatch?.item === item && state.pendingDispatch.route === route) {
          state.pendingDispatch=null;renderQueueStrip();
        }
        if (route.owner === pref.userId && route.owner === state.me?.user_id &&
            route.origin === location.origin && route.authGen === (state.composerAuthGeneration || 0) &&
            !state.composerAuthBlocked)
          finishQueueItem(route.sid,item.id);
      });
  }, 300);
}

/* 页面切到后台 = 自动发送不再可信（看不见的页面上替你花钱发下一轮）：
 * 当场暂停当前会话队列，pauseQueue 经 queueUiRefresh 把排队条与环一起刷了。
 * 回到前台不自动恢复——由人点「继续」，因为后台期间可能已经错过了最佳接力时机。 */
document.addEventListener("visibilitychange", () => {
  if (document.visibilityState === "visible") return;
  pauseQueue(pref.sessionId, true);
});

/** 401 有两种，糊成一句话会把人支使去填一个已经填对的框。
 *  - 本机压根没记过任何人：首启，该注册一个账号；
 *  - 记着人却被服务端拒：管理员撤销或轮换过会话，或这台机器换了人。
 * 两种都要把首屏凭据层挡在面前——它就在眼前，不必再去「设置」里找入口。
 * 403 不走这里：那是"身份是真的、角色不够"，换凭据没有用。
 *
 * 但"弹层已经开着"是第三种情况：那时人是坐在这层里敲字的，一条与表单不相干的后台
 * 401（同步消息、建会话、载入旧会话都会打到）不该把他敲到一半的密码整格抹掉——
 * showAuth 那一路经过 setAuthMode → clearAuthCredentials，见那里。所以这里只在
 * 弹层不可见时把它挡回来，可见时只更新状态条那一句话。
 */
function needsAuth(err) {
  if (!err || err.status !== 401) return false;
  // 判据从"本机有没有令牌"换成"本机记不记得人"：方案 C 下 JS 没有令牌可看。
  setStatus(currentEntry()
    ? "登录已失效，可能是管理员撤销了，重新登录即可"
    : "还没登录，用用户名和密码进来，或者注册一个", true);
  if ($("authModal").classList.contains("hidden")) showAuth(currentEntry() ? "login" : "register");
  return true;
}

/* ---------------- 层栈：返回键与 Esc ----------------
 * 系统的返回键和键盘的 Esc 从这里走同一条路：退掉最上面那一层（实现见 layers.js）。
 * 每个界面自己负责"显示"，关闭只由栈在 popstate 里执行一次。所以规矩是：
 * 开一层调 openX()，收一层调 closeX()（它只是朝历史发一个请求），而 hideX() 是那段
 * 纯 DOM 的收尾、由栈来调。按钮里直接 classList.add("hidden") 就是让历史比屏幕上
 * 多出一层——症状是"返回要按两下才关一层"，正是本仓最恨的"效果没了但不报错"。
 */
const Layers = makeLayerStack(window.history);
window.addEventListener("popstate", (e) => Layers.reconcile(e.state));

/* ---------------- 首屏凭据层 ----------------
 * 登录与注册共用一张表单：注册只是多走一步——第一步定用户名与密码，第二步留三道
 * 找回题的答案。找回密码在同一层里换另一张表单（recoverForm），谁都不该是第二个弹窗。
 * 全程锁住按钮：手机双击会发出第二个 POST，注册那枪在第二下只会拿回"该用户名已存在"
 * （auth.py 里那句实话，界面把它落在用户名那一格下面），把已经成功的人显示成失败，
 * 还会两次一起抢会话落地（adopt→addIdentity）与渲染顺序。
 */
let authMode = "login";
let regStep = 1;

/* 找回的三道题全站固定，这一份就是前端唯一的那三句：界面自己渲染，不必问服务器要，
 * 于是"报出问题"那条能回答"这个用户名存在吗"的信道整个不存在了。列表顺序即答案
 * 顺序——记录里按这个次序存三枚摘要，第一格的答案不该拿去跟第三题比。
 *
 * 后端 app/core/auth.py 里有同一条常量。两边各改一版题面是**没有任何运行时报错**的
 * 坏法（人答的是另一套问题，找回永远只回一句"答案不正确"），所以由
 * tests/test_web_pwa.py 拿后端那份逐字比一次。别把这三句再抄到 index.html 里去。
 */
const RECOVERY_QUESTIONS = ["你的手机号后四位是什么？", "你小学在哪上？", "你父母姓氏的拼音首字母各一个是什么？"];

/** 题面从常量渲染进那六格（注册与找回各三道）。HTML 里没有第二份文字。 */
function renderRecoveryQuestions() {
  $("regQ1").textContent = RECOVERY_QUESTIONS[0];
  $("regQ2").textContent = RECOVERY_QUESTIONS[1];
  $("regQ3").textContent = RECOVERY_QUESTIONS[2];
  $("rcQ1").textContent = RECOVERY_QUESTIONS[0];
  $("rcQ2").textContent = RECOVERY_QUESTIONS[1];
  $("rcQ3").textContent = RECOVERY_QUESTIONS[2];
}

/** 三条答案按 RECOVERY_QUESTIONS 的次序交出去，后端按同一个次序比对三枚摘要。 */
function registerAnswers() {
  return [$("regAns1").value.trim(), $("regAns2").value.trim(), $("regAns3").value.trim()];
}

function recoveryAnswers() {
  return [$("rcAns1").value.trim(), $("rcAns2").value.trim(), $("rcAns3").value.trim()];
}

/** 离开一条流程 = 这一层的凭据格子一律清空。**进出这一层时清格子的地方只有这一处。**
 *  hidden 只是"看不见"，不是"没内容"：猜错拿 401 之后人还留在这一层，三句找回答案与
 *  新密码就躺在 DOM 里，点「回去登录」或被 needsAuth 重新弹层时一个字都没清。找回答案
 *  走的是和密码同一个慢哈希，它往往是个能猜的地名，所以同样是凭据。
 *  用户名不在名单里：留在屏内重试的人不该重敲名字，改密成功后还要把它回填给登录框。
 *  afterAuth 里那几行逐格清是另一回事（那里钉的是"清空必须晚于令牌落库"），别把两处并成
 *  一处：并了就把那条锁牵进来一起动了。
 */
function clearAuthCredentials() {
  $("authPass").value = "";
  $("authPass2").value = "";
  $("regAns1").value = "";
  $("regAns2").value = "";
  $("regAns3").value = "";
  $("rcAns1").value = "";
  $("rcAns2").value = "";
  $("rcAns3").value = "";
  $("rcNew").value = "";
  $("rcNew2").value = "";
}

function setAuthMode(mode) {
  authMode = mode === "register" ? "register" : "login";
  // 每次进这一层都从第一步开始：第二步那三格是上一次没提交出去的答案，
  // 留着它们再进来等于让人对着一屏填过的格子不知道从哪儿改。
  regStep = 1;
  // 先复位提示与 err 态，再清凭据：改密成功那句好消息是 showAuth→这里之后才写的，
  // 不复位就会沿用上一次的红色（.auth-hint.err）被读成失败。
  authFail("");
  setUserError("");
  clearAuthCredentials();
  const reg = authMode === "register";
  $("authSwitch").textContent = reg ? "已有账号？去登录" : "立即注册";
  // 密码管理器要分清"改密/新建"与"登录"，填错一半的话注册那枪会带上旧密码。
  $("authPass").autocomplete = reg ? "new-password" : "current-password";
  // "至少 8 位"这条规则只写在这里（placeholder）：后端改了下限而这里没改，
  // 用户就会在被拒之后对着一个看起来合规的框反复重试。
  $("authPass").placeholder = reg ? "请设置密码，至少 8 位" : "请输入密码";
  $("authSub").textContent = reg
    ? "两步：先定用户名和密码，再留三道找回题的答案。"
    : "登录后继续。没有账号就点「立即注册」。";
  renderRegister();
}

/** 按模式与步骤决定哪些格子在场、主按钮叫什么——只有这一处在算这两件事。
 *  用户名那一格两步都留着：撞名（409）那句话就挂在它下面，藏起来那条信道就没落点了。
 */
function renderRegister() {
  const reg = authMode === "register";
  const step2 = reg && regStep === 2;
  $("authPassRow").classList.toggle("hidden", step2);
  $("authPass2Row").classList.toggle("hidden", !reg || step2);
  $("regStep2").classList.toggle("hidden", !step2);
  $("regBack").classList.toggle("hidden", !step2);
  // 还没有账号的人没有可找回的东西，这一步不该给他一条点了只会失败的链接
  $("authForgot").classList.toggle("hidden", reg);
  $("authGo").textContent = !reg ? "登录" : step2 ? "注册并登录" : "下一步";
}

/** 登录/注册那一块与找回那一块在同一层里互换：谁都不该是第二个弹窗。 */
function showAuthView(which) {
  const recovering = which === "recover";
  $("authForm").classList.toggle("hidden", recovering);
  $("recoverForm").classList.toggle("hidden", !recovering);
  if (recovering) {
    rcStep = 1;
    renderRecovery();
    rcFail("");
  }
}

/** 冷启动的中性第一态：整层盖住外壳，但只露品牌行和那句「正在确认身份…」。
 *  令牌是本机同步就读得到的，可"这枚令牌还有效吗"必须问服务端一趟；不问完就露出
 *  表单或外壳，用户看到的都是一次闪变。三条出路——认出人、要凭据、连不上——
 *  分别由 hideAuth / showAuth 收掉这一态，所以那两个函数里各清一次。
 */
function showAuthPending() {
  invalidateComposerAuth();
  const modal = $("authModal");
  modal.classList.add("pending");
  modal.classList.remove("hidden");
  // 冷启动真正"第一次露出登录层"的是这里，不是 showAuth——showAuth 要等服务端答话。
  // 字标那一段在这里播；面板那一段等 clearAuthPending 摘掉中性态时才播。
  playAuthIntro();
}

function clearAuthPending() {
  const modal = $("authModal");
  modal.classList.remove("pending");
  // 中性态摘掉的那一刻才是"表单真的在屏上了"，面板那一段动画挂在这里而不是挂在
  // 弹层出现时——早一步播就是在空盒子上掀一下（pending 期间两张表单是 display:none）。
  playAuthSheet();
}

/* 开场动画的"只播一次"记在内存里：刷新一次就算一次新的冷启动，所以它该重来。
   落盘（pref.* 会进 localStorage）就变成"这台设备有生之年只看一次"，不是这个意思。 */
let introPlayed = false;
let introSheetPlayed = false;

/** 第一段：字标。冷启动第一帧上除了它什么都没有，所以它可以立刻播。 */
function playAuthIntro() {
  if (introPlayed) return;
  introPlayed = true;
  const modal = $("authModal");
  modal.classList.add("intro-brand");
  window.setTimeout(() => modal.classList.remove("intro-brand"), 500);
}

/** 第二段：弧形面板掀开。由 clearAuthPending 触发，一次页面生命周期只播一遍。 */
function playAuthSheet() {
  if (introSheetPlayed || !introPlayed) return;
  introSheetPlayed = true;
  const modal = $("authModal");
  modal.classList.add("intro-sheet");
  // 跑完摘类：CSS 里那些规则只以 .intro-sheet 为开关，摘掉之后切找回、掉线重弹
  // 都不会再放一遍；时长取动画本身（.5s）再加一点余量。
  window.setTimeout(() => modal.classList.remove("intro-sheet"), 700);
}

function showAuth(mode) {
  invalidateComposerAuth();
  clearAuthPending();
  setAuthMode(mode || authMode);
  showAuthView("auth");
  $("authModal").classList.remove("hidden");
}

/** 眼睛只翻首屏这一格的 type：点一下是为了核对，不该顺手把人敲好的密码清掉。 */
function toggleAuthPass() {
  const pass = $("authPass");
  pass.type = pass.type === "text" ? "password" : "text";
  $("authEye").setAttribute("aria-label", pass.type === "text" ? "隐藏密码" : "显示密码");
}

function authFail(text) {
  const hint = $("authHint");
  hint.textContent = text || "";
  hint.classList.toggle("err", !!text);
}

function setUserError(text) {
  const el = $("authUserErr");
  el.textContent = text || "";
  el.classList.toggle("hidden", !text);
  if (text) $("authUser").focus();
}

/** 注册第一步的「下一步」：只做本地校验，一个字节都不发出去。
 *  此刻三道答案还空着，POST /v1/auth/register 必然 422，人看到的只是一句莫名的
 *  "注册失败"。确认密码本来就是纯前端语义（后端不该多一个 confirm_password 字段），
 *  不一致就该在这里停下，而不是带着不一致去挨一次服务器的手。
 */
function regNext() {
  authFail("");
  setUserError("");
  const username = $("authUser").value.trim();
  const password = $("authPass").value;
  if (!username) { authFail("用户名不能空着"); return; }
  if (!password) { authFail("密码不能空着"); return; }
  if (password !== $("authPass2").value) { authFail("两次输入的密码不一样"); return; }
  regStep = 2;
  renderRegister();
  $("regAns1").focus();
}

async function submitAuth() {
  if (state.registering) return;
  const reg = authMode === "register";
  // 步骤闸门贴在发请求这一侧再判一次：注册第一步的那一枪由 regNext() 接走，
  // 这里不留第二条能绕过它的路。
  if (reg && regStep === 1) { regNext(); return; }
  const username = $("authUser").value.trim();
  const password = $("authPass").value;
  authFail("");
  setUserError("");
  if (!username || !password) { authFail("用户名和密码都要填"); return; }
  let answers = null;
  if (reg) {
    answers = registerAnswers();
    // 少一格是手滑，本地先停下：后端那句"3 题答案都要填"没必要让人挨一次请求才看到
    if (answers.some((a) => !a)) { authFail("三道题的答案都要填，空一格就没法自救"); return; }
  }

  state.registering = true;
  $("authGo").disabled = true;
  $("authHint").textContent = reg ? "注册中…" : "登录中…";
  try {
    const res = reg
      ? await API.register(username, password, answers)
      : await API.login(username, password);
    await afterAuth(res);
  } catch (e) {
    if (e.status === 409) {
      // 重名是"改一下就好"的事，所以它写在用户名那一格下面，且不把表单末尾
      // 那句一起染红：两句话同屏时人会先去改密码。
      setUserError(e.message);
      authFail("");
    } else {
      // 后端已经把原因说成人话（密码太短 / 用户名或密码不正确 / 尝试次数过多），
      // 照实转述。
      authFail((reg ? "注册失败：" : "登录失败：") + e.message);
    }
  } finally {
    // 失败也得解锁：一次网络抖动不该把登录入口按死到刷新页面为止
    state.registering = false;
    $("authGo").disabled = false;
  }
}

/* ---------------- 密码找回（用户名 → 三道题 + 新密码，同一层里换字段） ----------
 * 第一步只收用户名，本地校验完就进第二步：服务器上已经没有"把问题念给你听"那个
 * 端点了，三题是常量、这里自己渲染。答案与新密码**一次**提交——分开验答案就等于
 * 给外人一个"这个答案对不对"的 oracle，那条免凭据信道上不该有这种东西。
 */
let rcStep = 1;
let rcName = "";

function renderRecovery() {
  const step2 = rcStep === 2;
  $("rcStep2").classList.toggle("hidden", !step2);
  // 第一步之后名字就定死了：改它得回去登录重来，不留"半路换人"的状态
  $("rcUser").disabled = step2;
  $("rcSub").textContent = step2
    ? "第 2 步：三道题的答案和新密码一起提交。"
    : "第 1 步：先输入你的用户名。";
  $("rcGo").textContent = step2 ? "改密码并去登录" : "下一步";
}

function rcFail(text) {
  const hint = $("rcHint");
  hint.textContent = text || "";
  hint.classList.toggle("err", !!text);
}

/** 找回第一步：只核对用户名填了没有，不发请求（没东西可问服务器）。 */
function rcNext() {
  rcFail("");
  rcName = $("rcUser").value.trim();
  if (!rcName) { rcFail("先填用户名"); return; }
  rcStep = 2;
  renderRecovery();
  $("rcAns1").focus();
}

async function submitRecovery() {
  if (state.registering) return;
  if (rcStep === 1) { rcNext(); return; }      // 第一步那一枪不发：题面是常量
  const answers = recoveryAnswers();
  const pw = $("rcNew").value;
  rcFail("");
  if (answers.some((a) => !a)) { rcFail("三道题的答案都要填"); return; }
  if (!pw) { rcFail("新密码不能空着"); return; }
  if (pw !== $("rcNew2").value) { rcFail("两次输入的新密码不一样"); return; }

  state.registering = true;
  $("rcGo").disabled = true;
  $("rcHint").textContent = "改密码中…";
  try {
    await API.resetPassword(rcName, answers, pw);
    // 改完密码就地续用（v0.21 双端同契约）：新密码刚被服务端验过，拿它直接登录，
    // 不再把人退回登录表单要求"再登一次"。别的设备掉线仍是这条路的**设计后果**，
    // 那句话不藏，只是不再挡在本人中间。
    rcStep = 1;
    renderRecovery();
    // 以前这一步是 showAuth→setAuthMode 顺路做的；续用不再经过 showAuth，就得在这儿
    // 亲手清——找回答案与新密码都是凭据，不许留在 DOM 里。用户名照旧留着。
    clearAuthCredentials();
    try {
      const res = await API.login(rcName, pw);
      await afterAuth(res);        // 收起弹层、落名册、拉数据，和正常登录一字不差
    } catch (e2) {
      // 自动登录没成（比如撞上限流）：退回老收口，名字预填好，只说一句人话。
      // 顺序是硬约束：showAuth 里的 setAuthMode 先把提示与 err 态复位，
      // 这句才不会被上一次失败的红色显示成错误。
      $("authUser").value = rcName;
      showAuth("login");
      $("authHint").textContent = "密码已重置，但自动登录没成：请用新密码再登一次。其他设备需要重新登录一次。";
    }
  } catch (e) {
    rcFail(e.message);
  } finally {
    state.registering = false;
    $("rcGo").disabled = false;
  }
}

function hideAuth() {
  clearAuthPending(); $("authModal").classList.add("hidden");
  state.composerAuthBlocked = false;
  if (state.composerReady) markComposerReady(state.composerReady);
  updateSendEnabled();
}

/** 拿到令牌之后的固定动作：明文当场收编成 httpOnly Cookie、落地人名册、重取身份
 *  与数据、收起这层。adopt 是全页面对 res.token 唯一的一次消费——它失败就等
 *  失败，让异常冒到调用处：没有 Cookie 的"登录成功"是假的，绝不能继续渲染。
 *  boot 那一次是在没有凭据的状态下跑的，模型清单与会话列表全是 401，不重跑就得
 *  叫用户手动刷新一次页面才算登录成功。 */
async function afterAuth(res) {
  invalidateComposerAuth();
  await API.adopt(res.token);       // 凭据落地 = 换 Cookie；明文到此为止
  addIdentity(res);                 // 只记名字进来并把这个人设为当前身份，不记凭什么
  // v0.35.0 #143②：续命凭据已由服务端在注册/登录响应里种进 httpOnly Cookie
  // （Path 收口在 /v1/auth/reauth）。页面不再碰 device_secret，也没有本机那一格要落。
  SHELL.setOwner(res.user_id);      // 告诉壳"现在是谁"：没这一步他看见的提醒是空集
  resetViewForIdentity();           // 从设置里添加第二个账户时，屏幕上正挂着第一个人的对话
  $("authPass").value = "";        // 密码不是运行时凭据，用完就清出输入框
  $("authPass2").value = "";
  // 找回答案走的是和密码同一个慢哈希，它往往是个能猜的地名——同样清出去
  $("regAns1").value = "";
  $("regAns2").value = "";
  $("regAns3").value = "";
  $("authHint").textContent = "";
  hideAuth();
  syncConnPane();
  $("registerHint").textContent = `已登录为 ${res.username}，正在载入…`;
  await loadWho();
  await loadServerData();
  // #151：换身份把 taskEpoch +1 并清空任务面；若此刻任务页正开着，回来必须补读一次，
  // 否则 A→B→A 之后 A 的在途结果被 epoch 丢掉，页面停在空壳，只能手点刷新。
  if (taskCenter.isOpen()) taskCenter.load();
  if (schedulePage.isOpen()) schedulePage.load();
  renderMessages();
  $("registerHint").textContent = `已登录为 ${res.username}`;
}

/* ---------------- 身份与角色 ----------------
 * 角色只决定"看得见什么"，它从来不是边界：模型服务那 7 条路由在后端就是管理员
 * 专属，手搓请求照样 403。这里把入口收起来，是为了不让普通用户点进一个只会报
 * "需要管理员权限"的面板——那句话他自己解决不了，只会以为东西坏了。
 */
function isAdmin() {
  return (state.me || {}).role === "admin";
}

async function loadWho() {
  const generation = state.composerAuthGeneration;
  const previousOwner = state.me?.user_id;
  try {
    const me = await API.me();
    if (generation !== state.composerAuthGeneration) return null;
    state.me = me;
    setStatus("");      // 认出人了：上一轮"还没登录/连不上"那句已经过期
    // The auth generation rejects stale login probes. On the same owner,
    // keep the memory form and list; on a changed owner, clear before rendering.
    if (previousOwner !== me?.user_id && typeof resetMemoryView === "function") resetMemoryView();
    ensureIdentityFromMe(state.me);   // 清单还空着就先把他记进来，否则下面三行全是空转
    touchIdentity(state.me);
    // 冷启动已登录、以及切换之后都走这一条：服务端说他是谁，壳那边就按谁隔离提醒
    // 与分享件。身份只多这一处出口，是因为清单里的 userId 只是本机记的，可能已作废。
    SHELL.setOwner(state.me.user_id);
  } catch (e) {
    if (generation !== state.composerAuthGeneration) return null;
    if (typeof resetMemoryView === "function") resetMemoryView();
    state.me = null;
    // 401/403 是"这台设备还没登录"这一种正常状态；其余（连不上、服务端没配凭据
    // 的 503）得照原样抛出去，由 boot 说成后端连接问题。
    if (e.status !== 401 && e.status !== 403) throw e;
  }
  applyRole();
  return state.me;
}

function applyRole() {
  const admin = isAdmin();
  document.querySelectorAll("[data-admin-only]")
    .forEach((el) => el.classList.toggle("hidden", !admin));
  const name = (state.me || {}).username || "";
  $("userName").textContent = name || "未登录";
  $("userAvatar").textContent = name ? name[0] : "·";
  syncSetIdentity();
  globalThis.profileAvatar?.load(state.me?.user_id, state.composerAuthGeneration);
  // 首登强制改密的旗子只在服务端（login 与 me 都报），这里负责"认出人时顺手看一眼"：
  // 冷启动、刚登录后、换身份后三条路都汇在这一个出口，不必各自再判一遍。
  if ((state.me || {}).must_change_password) showPwChange();
}

/* ---------------- 首登强制改密（v0.24 T3.3 管理员建号） ----------------
 * 管理员建号/重置发出的是服务端生成的随机初始密码，这种号没留找回三题，
 * 「旧密换新密」是它唯一的自救路径。"稍后再改"只是收掉这一层：旗子还在服务端，
 * 下一次认人还会再问——提醒不是处置，界面从不假装替他把密码改了。
 * 三个输入框在卡片收起时一起清空：旧密只用过一次请求 body，不该留在框里等第二眼。
 */
function showPwChange() {
  if (!$("pwModal").classList.contains("hidden")) return;   // 已在屏上：不往层栈里再压一份
  $("pwHint").textContent = "";
  $("pwHint").classList.remove("err");
  $("pwModal").classList.remove("hidden");
  Layers.open("pw", hidePwChange);
  $("pwOld").focus();
}

function hidePwChange() {
  $("pwModal").classList.add("hidden");
  ["pwOld", "pwNew", "pwNew2"].forEach((id) => { $(id).value = ""; });
}

async function submitPwChange() {
  const hint = $("pwHint");
  hint.classList.remove("err");
  const oldP = $("pwOld").value;
  const p1 = $("pwNew").value;
  if (!oldP || !p1) { hint.textContent = "旧密码和新密码都要填"; hint.classList.add("err"); return; }
  if (p1.length < 8) { hint.textContent = "新密码至少要 8 个字符"; hint.classList.add("err"); return; }
  if (p1 !== $("pwNew2").value) { hint.textContent = "两次输入的新密码不一样"; hint.classList.add("err"); return; }
  $("pwGo").disabled = true;
  try {
    await API.changePassword(oldP, p1);
    Layers.close("pw");           // 走栈收起：返回键与历史条目才不会和屏幕上的层漂移
    setStatus("密码已改好，之后就用新密码登录");
  } catch (e) {
    hint.textContent = "没能改掉：" + e.message;
    hint.classList.add("err");
  } finally {
    $("pwGo").disabled = false;
  }
}

/* ---------------- 模型服务 ---------------- */
function providerViewScope() {
  return { owner: pref.userId, epoch: state.providerViewEpoch };
}
function sameProviderView(scope) {
  return scope.owner === pref.userId && scope.epoch === state.providerViewEpoch;
}

async function loadModels() {
  const scope = providerViewScope();
  let data;
  try { data = await API.models(); }
  catch (e) { if (!sameProviderView(scope)) return; throw e; }
  if (!sameProviderView(scope)) return;
  state.providers = data.models || [];
  // "默认是哪个"只有服务端知道答案（providers.ProviderStore.default() 已经只在
  // 可用的里面挑）。这里抄下来就用它，不再自己按 usable 顺序挑一遍——两侧各挑一次
  // 就是那条漂移：界面显示 B、实际调用用 A。
  state.serverDefault = data.default || null;
  state.presets = data.presets || {};

  const usable = state.providers.filter((p) => p.usable);
  if (!usable.length) {
    // 没有可用模型时两条路都通：管理员配全站共享，普通用户也能在同一个页面
    // 用自带 key 添加"我的模型"。所以不再把普通用户挡在页外，只给指路的一句话。
    if (isAdmin()) {
      setStatus("还没有配置模型服务，去「设置 → 模型服务」加一个", true);
      openSettings("providers");
    } else {
      setStatus("还没有可用模型：可在「设置 → 模型服务」用自己的 API Key 添加，或联系管理员配置", true);
    }
  } else {
    setStatus("");      // 有模型可用了：那句"没有服务"到此为止
  }
  /* "几个模型可用"这句现在有了正经落点：就写在选模型那一格下面，不再是侧栏
     底部那颗没人知道是什么意思的小圆点。 */
  $("chatNote").textContent = usable.length
    ? `${usable.length} 个模型可用` : "服务端还没有可用的模型";

  if (!usable.some((p) => p.id === pref.provider)) {
    const def = serverDefaultProvider();
    if (def) pref.provider = def.id;
  }
  renderModelSelect();
}

function renderModelSelect() {
  const sel = $("modelSel");
  sel.innerHTML = "";
  if (!state.providers.length) {
    const opt = document.createElement("option");
    opt.value = ""; opt.textContent = "未配置模型";
    sel.appendChild(opt);
    return;
  }
  state.providers.forEach((p) => {
    const opt = document.createElement("option");
    opt.value = p.id;
    if (p.usable) {
      opt.textContent = p.supports_vision ? `${p.name} · 支持图片` : p.name;
    } else {
      opt.textContent = `${p.name}（${p.reason || "不可用"}）`;
    }
    opt.disabled = !p.usable;
    sel.appendChild(opt);
  });
  sel.value = pref.provider;
  // 顺序有理由：syncCtxRow 是"存着的预算越过新上限"这件事唯一会当场夹、并记下提示的
  // 地方，而卡片（renderModelChip → renderModelDetail）是那句提示唯一的落点。
  // 反过来写的话保存一次"把上限从 512K 调到 64K"，卡片渲染时还没有可提示的记录，
  // 用户只看到预算数字自己变小了——正是 spec §3.2 禁止的"静默"。
  syncCtxRow();          // 模型清单/当前模型变了，上下文行的量程与「/上限」跟着变
  renderModelChip();
}

/* ---------------- 模型卡：能力、三态与本机思考偏好（Task 9） ----------------
 * 模型卡是「这个模型能干什么」与「我这一轮让它干多少」的落点：上限与思考能力写在
 * 服务端（provider 记录），本会话预算与思考开关写在本机。四条纪律写在这里：
 *   1. 动态文本一律 createElement + textContent（fvEl 是唯一出口）——模型名、档位
 *      标签、服务端报错原文都可能是别人写的字，拼 innerHTML 等于给他们开门；
 *   2. 预算只有一份真相：contextBudgetK/setContextBudget 那张「用户 + provider」的
 *      map，卡片与账本谁都不另写 localStorage；
 *   3. 思考开关只在 verified 可点。本版服务端白名单只有 none（P0c 才核实参数配方），
 *      所以 supports_thinking=true 的条目全落在 unverified：卡上说的是「参数未核实，
 *      暂时不能开」，不假装已开启——一个点了会写偏好却发不出去的开关比没有更坏；
 *   4. 能力 PUT 的唯一记录来源是 state.providerRecords（/v1/me/providers 那份）。
 */
function fvEl(tag, cls, text) {
  const el = document.createElement(tag);
  if (cls) el.className = cls;
  if (text !== undefined && text !== null) el.textContent = String(text);
  return el;
}

function clearNode(el) {
  while (el && el.firstChild) el.removeChild(el.firstChild);
}

/* 三态文案一眼可懂且不许说谎：verified 的含义是「这个 profile 的参数形状已核实」，
 * 不是「这个模型一定支持思考」，所以措辞落在"可切换强度"；unverified 必须把
 * "暂时不能开"说在前面，别让人以为开关坏了。 */
function thinkingStatusLabel(status) {
  if (status === "verified") return "可切换思考强度";
  if (status === "unverified") return "支持思考（参数未核实，暂时不能开）";
  return "不支持思考";
}

function thinkingStateReason(status) {
  if (status === "unsupported") return "这个模型没有思考能力，所以开关不给点。";
  if (status === "unverified") return "这个模型标了支持思考，但参数配方还未核实"
    + "（本版服务端白名单只有 none）：现在把开关打开也发不出去，所以这里禁用，"
    + "核实通过后（P0c）这一栏自动能用。";
  return "";
}

/* 三态合成只写这一处，判据只认服务端给的 thinking_status（界面不按模型名猜）：
 * enabled=false 时 reason 必须非空——禁用要说清为什么，不然就是"控件坏了"。 */
function thinkingControlState(item) {
  const status = (item && item.thinking_status) || "unsupported";
  return {
    status,
    label: thinkingStatusLabel(status),
    enabled: status === "verified",
    reason: status === "verified" ? "" : thinkingStateReason(status),
  };
}

/* ---------------- Task 13A：发不发这一格，只由这一条路决定 ----------------
 * 今天的事实基线：生产登记表只有 none ⇒ 两条现网记录的 thinking_status 都是 unverified
 * ⇒ 这一格今天一次都不该出现在请求体里。返回 ""（含 null/0 之类"填了但空着"的形状）
 * 一律由调用方**整格省略**：服务端把"没带这一格"和"带了一格但值是空的"当两件事。
 * 三道闸的顺序是刻意的：
 *   1. 状态不是 verified ⇒ 不产出（prefs 是历史值，能力是服务端给的，不一致时以服务端为准）；
 *   2. 本机开关没开 ⇒ 不产出（禁用态在请求构造路径上不可能产出这一格，§1.2）；
 *   3. 要发的标签必须在这条记录**当前**那份清单里（§5.3：界面不缓存"有几个档"，
 *      服务端发送点现在会重判序号上界，客户端猜一份副本只会发出一个换不出参数的标签）。 */
function thinkingLevelForSend(item) {
  if (!item || item.thinking_status !== "verified") return "";
  const levels = item.thinking_levels || [];
  if (!levels.length) return "";
  const choice = thinkingChoice(item.id || "", item);
  if (choice.enabled !== true) return "";
  return levels.indexOf(choice.level) >= 0 ? choice.level : "";
}

/* §5.2：回落要能复盘。12B 那句留痕是服务端一条 debug，客户端看不见，所以"点了档位
 * 没生效"必须由这张卡自己说出来——只有 prefs 记着"开"而状态不许发时才有这一句，
 * 否则常驻一句警告等于没有警告。措辞受 §0 禁句清单约束：只能说"参数不生效"，
 * 不许写成「已关闭思考」「思考已关闭」「支持关闭」。 */
function thinkingInactiveNote(item, choice) {
  if (!item || !choice || choice.enabled !== true) return "";
  const status = item.thinking_status || "unsupported";
  if (status === "verified") return "";
  return "这台设备记着你要开思考（档位「" + (choice.level || "默认档") + "」），但"
    + (status === "unverified" ? "这条记录未核实" : "这条记录不支持思考")
    + "，参数不生效：这一轮请求里不会带上档位，发出去的回答与开关无关。";
}

/* §5.3：偏好里的标签在这条记录当前的清单里找不到 ⇒ 回到默认档，并**说一次**。
 * "一次"照 state.budgetClamped 那一组的口径：本机态记着"这句已经印给这张卡了"，
 * 印过就认，换身份清（resetViewForIdentity）。归回动作本身在 thinkingChoice 里，
 * 这里只负责把它讲出来——沉默是不行的，用户看到的是"我点的档位自己变了"。
 * 13A 复审 Finding 2：讲的内容必须与「这一轮到底发不发」一致。发不发由
 * thinkingLevelForSend 那三道闸说了算，所以"按默认档发"只许在**状态 verified 且本机开关
 * 开着**（也就是真会产出一格）时说；未核实与开关关这两种情况一整格都不出网，这里就
 * 老实说不发这一格——开关关着时卡上只有这一句可说（thinkingInactiveNote 那条对
 * enabled !== true 直接返回空），它更不能承诺要发。措辞同样受 §2 禁句清单约束。 */
function thinkingStaleLevelNote(item, choice) {
  const id = (item && item.id) || "";
  const saved = readThinkingPrefs()[id] || {};
  const wanted = saved.level || "";
  const levels = (item && item.thinking_levels) || [];
  if (!wanted || levels.indexOf(wanted) >= 0) return "";
  const hit = state.thinkingStaleLevel;
  if (hit && hit.id === id && hit.level === wanted) return "";
  state.thinkingStaleLevel = { id, level: wanted };
  const head = "偏好里存的档位「" + wanted + "」在这条记录当前的清单里已经没有了，";
  const level = (choice && choice.level) || "无";
  const status = (item && item.thinking_status) || "";
  const willSend = status === "verified" && !!choice && choice.enabled === true
    && levels.indexOf(choice.level) >= 0;
  if (!willSend) {
    let why = "这条记录当前的清单里没有可发的档位";
    if (!choice || choice.enabled !== true) why = "本机开关没开";
    else if (status !== "verified") why = "这条记录未核实";
    return head + "界面回到默认档「" + level + "」，但这一轮不发档位这一格（" + why + "）。";
  }
  return head + "这一轮按默认档「" + level + "」发"
    + "（且只在服务端说这条记录已核实时才发）。";
}

/* 本机思考偏好：按「用户 + provider」分键。换身份读的是自己那一格，上一个人的
 * 开关不会跟着 provider id 回来（键里带 userId，天然隔离，不需要再清一遍）。 */
function thinkingPrefsKey() {
  return "fv.thinking." + (pref.userId || "anon") + ".v1";
}

function readThinkingPrefs() {
  try {
    const raw = JSON.parse(localStorage.getItem(thinkingPrefsKey()) || "{}");
    return raw && typeof raw === "object" ? raw : {};
  } catch (_) { return {}; }
}

function writeThinkingPref(providerId, patch) {
  const all = readThinkingPrefs();
  all[providerId] = Object.assign({}, all[providerId] || {}, patch);
  localStorage.setItem(thinkingPrefsKey(), JSON.stringify(all));
}

/* 读偏好的唯一口径：enabled 缺省 **false**（不给全站悄悄改计费行为）；level 取
 * 该模型的 thinking_default，该值不在候选里时落 levels[0]——与服务端 _thinking_view
 * 同一份归一，界面上不存在"有档位但没有默认档"这个状态，也不说它能存。 */
function thinkingChoice(providerId, item) {
  const saved = readThinkingPrefs()[providerId] || {};
  const levels = (item && item.thinking_levels) || [];
  const wanted = saved.level;
  const fallback = levels.indexOf((item && item.thinking_default) || "") >= 0
    ? item.thinking_default : (levels[0] || "");
  return {
    enabled: saved.enabled === true,
    level: levels.indexOf(wanted) >= 0 ? wanted : fallback,
  };
}

/* 档位标签只清洗不截断：>3 个交给服务端拒收（"思考档位最多 3 个"落在卡上），
 * 界面悄悄砍掉第 4 档等于把"没配上"演成"配上了"。
 * 分隔判据与后端对齐（providers._clean_levels）：后端拿到的是**列表**，对每一项只
 * strip() 首尾空白，从不按空格劈开一项。所以这里也不能把 `\s` 当分隔符——
 * 之前按 `[,，、;；\s]+` 切，"快速 思考" 这种带空格的标签会被劈成两档，
 * 管理员填两个、库里存四个，撞上"最多 3 个"那句拒收，报错还指着没填错的那一格。
 * 现在只认显式分隔符（半/全角逗号与顿号、分号），首尾空白照旧 strip；长度上限、
 * 去重、去空一律由服务端那一处判（界面不复制第二份口径）。 */
function parseThinkingLevels(text) {
  const out = [];
  String(text || "").split(/[,，、;；]+/).forEach((x) => {
    const t = x.trim();
    if (t && out.indexOf(t) < 0) out.push(t);
  });
  return out;
}

/* §5.1（12B 复审点名留给本单）：上限在界面先说话，而不是在前端动手。
 * 这个数字的唯一出处是服务端 `providers.MAX_THINKING_LEVELS`，这里只借它写一句话，
 * 不参与清洗（清洗那条路继续"只 strip、只去重、绝不截断"）：把四个标签悄悄砍成三个
 * 等于把"没配上"演成"配上了"，而那次 PUT 其实根本没落库。那句拒绝原文照抄
 * `ProviderError(f"思考档位最多 {MAX_THINKING_LEVELS} 个")`，让保存失败时卡上那句
 * `state.modelDetailError`（服务端原文）和这里预先说出的话是同一句，不用猜。 */
const THINKING_LEVELS_CAP = 3;

function thinkingLevelsCapNote(levels) {
  const n = (levels || []).length;
  if (n <= THINKING_LEVELS_CAP) return "";
  return `档位清单现在有 ${n} 个，超过服务端上限 ${THINKING_LEVELS_CAP} 个：保存会被原样拒回`
    + `「思考档位最多 ${THINKING_LEVELS_CAP} 个」。界面不替你砍掉多出来的那几档——砍掉等于把`
    + "「没配上」演成「配上了」。请把清单删到 3 个以内再保存；真按了保存，服务端那句理由"
    + "会原样写在这张卡下方。";
}

/* PUT 是全量语义：body = 这条记录的完整一份 + 这次要改的那几格。三格不许省：
 *   api_key 传空串 → 服务端按占位符保留原密钥（掩码永不出服务端，回显不了）；
 *   is_default 原样带上 → 否则一次改上限就把全站那颗 ★ 洗掉；
 *   thinking_profile 原样带上 → 否则已核实的配方被洗回 none。
 * pricing 为 null（未定价）时不发这一格：没带=保留，显式 null=主动取消定价。
 * 不带记录 id——路由按 path 钉这一条。
 * 这里**没有** paid_by，也不是遗漏：`main.ProviderRequest` 就没有这一格，客户端发了
 * 也会被 Pydantic 丢掉，写进 body 只会让下一个人以为"计费归属是界面能改的"。
 * 真正保住它的是服务端那份保留（`providers.ProviderStore.upsert`：请求里没带 paid_by
 * 就沿用库里那一份，锁在 test_review_fixes_20260923.py
 * ::test_upsert_keeps_paid_by_when_update_omits_it）。 */
function providerCapabilityBody(rec, patch) {
  const body = {
    label: rec.label,
    base_url: rec.base_url,
    model: rec.model,
    api_key: "",
    supports_vision: !!rec.supports_vision,
    is_default: !!rec.is_default,
    max_context_k: rec.max_context_k,
    supports_thinking: !!rec.supports_thinking,
    thinking_levels: rec.thinking_levels || [],
    thinking_default: rec.thinking_default || "",
    thinking_profile: rec.thinking_profile || "none",
  };
  if (rec.pricing !== undefined && rec.pricing !== null) body.pricing = rec.pricing;
  return Object.assign(body, patch);
}

/* 打哪扇门只由归属决定（服务端那份 can_edit 已经算过角色，这里不再猜）：
 * 共享条目 → 管理员面 /v1/providers（真门是 RequireAdmin）；我的条目 → /v1/me/providers。 */
function providerCapabilityScope(rec) {
  return rec && rec.shared ? "admin" : "mine";
}

async function ensureProviderRecord(recordId) {
  if (state.providerRecords[recordId]) return state.providerRecords[recordId];
  try { await loadProviders(); } catch (_) { /* 读不到就在卡上明说，不猜 */ }
  return state.providerRecords[recordId] || null;
}

/* 能力/上限的写口：成功重读两份真值（清单 + 完整记录），让卡片和清单都跟着
 * 服务端说话；失败把服务端那句人话写在卡上——弹窗会盖掉他正在读的那几个字段。 */
async function saveModelCapabilities(recordId, patch) {
  const scope = providerViewScope();
  const rec = state.providerRecords[recordId];
  if (!rec) {
    state.modelDetailError = "没拿到这条模型的完整记录，保存已禁用：模型目录里没有 base_url，"
      + "拿它 PUT 等于把上游地址洗掉。请先开一次「设置 → 模型服务」再回来。";
    await showModelDetail(recordId);
    return false;
  }
  try {
    await API.updateProviderCapabilities(providerCapabilityScope(rec), recordId,
      providerCapabilityBody(rec, patch));
    if (!sameProviderView(scope)) return false;
    state.modelDetailError = "";
    state.modelSaved = { id: recordId, text: `${rec.label} 的能力已保存` };
    // 先重读记录、再重读清单：反过来的话 renderModelChip 会在新缓存落地之前重画卡片，
    // 于是卡片再自己去发一次 /v1/me/providers（第三枪），而两处真值短暂不一致。
    await loadProviders();
    if (!sameProviderView(scope)) return false;
    await loadModels();
    if (!sameProviderView(scope)) return false;
    setStatus("模型能力已保存", false);
    return true;
  } catch (e) {
    if (!sameProviderView(scope)) return false;
    state.modelDetailError = (e && e.message) ? e.message : "保存失败：服务端没给理由";
    await showModelDetail(recordId);
    return false;
  }
}

/* 卡片上的预算写入与账本同一条路：写完让 syncCtxRow 重读，两处读数一起动。
 * 各自算一遍就是"卡上写 128K、账本显示 64K"那类漂移的形状。 */
function applyCardBudget(recordId, k) {
  setContextBudget(recordId, k);
  syncCtxRow();
  showModelDetail(state.modelDetailId || recordId);
}

/* 快切与高级设置分开；高级编辑不通过 hover，也不会在用户切换模型时误触。 */
function showModelDetail(id) {
  if (state.modelDetailId !== id) state.modelDetailError = "";
  state.modelDetailId = id;
  return renderModelDetail(id);
}

function openModelManage(id) {
  const item = state.providers.find(p => p.id === id && p.usable);
  if (!state.modelCardOpen || state.modelDetailId !== id || item?.can_edit !== true) return;
  state.modelManage = true;
  return showModelDetail(id);
}

function closeModelManage() {
  state.modelManage = false;
  return showModelDetail(state.modelDetailId || budgetProviderId());
}

/* 一行的可操作性由服务端的 can_edit 决定，不由"看起来像谁的"决定。 */
async function renderModelDetail(id) {
  const scope = providerViewScope();
  const box = $("modelDetail"), menu = $("modelMenu");
  if (!box || !menu || menu.classList.contains("hidden") || !state.modelCardOpen) return;
  const active = document.activeElement;
  const focusedLabel = box.contains(active) ? active.getAttribute("aria-label") : null;
  clearNode(box);
  const item = state.providers.find((p) => p.id === id && p.usable);
  if (!item) { closeModelDetail(); return; }
  const pid = item.id;
  const canEdit = item.can_edit === true;
  const back = fvEl("button", "mm-back", "‹　高级选项");
  back.type = "button";
  back.setAttribute("aria-label", "返回模型选择");
  back.onclick = closeModelDetail;
  box.appendChild(back);
  // 完整记录仅用于真正展开能力编辑，快切清单不需要读取连接配置。
  const needRecord = canEdit && state.modelManage;
  const rec = needRecord ? await ensureProviderRecord(pid) : null;
  if (!sameProviderView(scope) || state.modelDetailId !== id || !state.modelCardOpen ||
      menu.classList.contains("hidden") || !box.contains(back)) return;
  const ctl = thinkingControlState(item);
  const choice = thinkingChoice(pid, item);
  const capK = Math.max(1, Number(item.max_context_k) || 64);
  const budget = contextBudgetK(pid);

  const card = fvEl("div", "mm-card");
  card.setAttribute("data-thinking", ctl.status);
  card.appendChild(fvEl("p", "mm-title", item.name));
  card.appendChild(fvEl("p", "mm-sub",
    `上游 ${item.model || "未填"} · ${item.shared ? (canEdit ? "共享模型" : "共享模型 · 能力只读") : "我的模型"} · `
    + `${item.priced ? (item.multiplier || "?x") : "未定价"}`));

  const chips = fvEl("div", "mm-chips");
  // 容器自己不挂 data-thinking：样式只认 .mm-chip[data-thinking=...] 与卡片那层，
  // 给一个没人消费的属性等于骗下一个读代码的人"这里还有样式在管"（派生锁
  // test_every_thinking_state_attribute_is_actually_styled 钉的就是这件事）。
  [["思考", ctl.label, ctl.status],
   ["模型上限", `${capK}K`, ""],
   ["输入", item.supports_vision ? "支持图片" : "只收文字", ""],
   ["本会话预算", `${budget}K`, ""]].forEach(([kind, text, tone]) => {
    const c = fvEl("span", "mm-chip", `${kind}：${text}`);
    if (tone) c.setAttribute("data-thinking", tone);
    chips.appendChild(c);
  });
  card.appendChild(chips);

  // 本会话预算：与上下文账本那只滑杆读写同一份 map（上限之外的快捷档夹到上限）。
  const bRow = fvEl("div", "mm-row");
  bRow.appendChild(fvEl("span", "mm-lbl", "本机会话长度（K token）"));
  const bRange = fvEl("input", "mm-range");
  bRange.type = "range";
  bRange.min = "1";
  bRange.max = String(capK);
  bRange.step = "1";
  bRange.value = String(budget);
  bRange.setAttribute("aria-label", `${item.name} 的本会话上下文预算（k），上限随模型`);
  const bVal = fvEl("b", "mm-val", String(budget));
  bRange.oninput = (e) => {
    setContextBudget(pid, e.target.value);   // 同一份 map，不是卡片自己那一份
    bVal.textContent = String(contextBudgetK(pid));
    syncCtxRow();                            // 账本那行跟着重读，不各写各的
  };
  bRow.append(bRange, bVal);
  const quick = fvEl("div", "mm-quick");
  [8, 32, 64, 128].forEach((k) => {
    if (k > capK) return;   // 超过模型上限的档不给：点了只会夹回来，不如不点
    const b = fvEl("button", "mm-mini", `${k}K`);
    b.type = "button";
    b.setAttribute("aria-label", `本会话预算设为 ${k}K`);
    b.onclick = () => applyCardBudget(pid, k);
    quick.appendChild(b);
  });
  const full = fvEl("button", "mm-mini", "用满");
  full.type = "button";
  full.setAttribute("aria-label", `本会话预算用满 ${capK}K`);
  full.onclick = () => applyCardBudget(pid, capK);
  quick.appendChild(full);
  bRow.appendChild(quick);
  card.appendChild(bRow);
  // 上限被调低过、这一格预算因此被夹小：说一句人话（提示一次，印完就清）。
  // 沉默是不行的——用户看到的是"预算自己变小了"，那正是他猜不到的那一格。
  const clampNote = budgetClampNoteK(pid);
  if (clampNote) {
    card.appendChild(fvEl("p", "mm-note", clampNote));
    state.budgetClamped = null;
  }

  // 思考：偏好开关 + 档位 chips。三态里只有 verified 给点，其余禁用并说明原因。
  const th = fvEl("div", "mm-row mm-thinking");
  th.setAttribute("data-thinking", ctl.status);
  const sw = fvEl("input", "mm-switch");
  sw.type = "checkbox";
  sw.checked = ctl.enabled && choice.enabled;
  sw.disabled = !ctl.enabled;
  sw.setAttribute("aria-label", `本机思考开关：${item.name}`);
  sw.onchange = (e) => {
    writeThinkingPref(pid, { enabled: e.target.checked === true });
    showModelDetail(pid);
  };
  th.append(fvEl("span", "mm-lbl", "思考（这台设备自己的偏好）"), sw);
  (item.thinking_levels || []).forEach((lv) => {
    const chip = fvEl("button", "mm-mini", lv);
    chip.type = "button";
    chip.disabled = !ctl.enabled;
    if (ctl.enabled && choice.enabled && choice.level === lv) chip.classList.add("on");
    chip.setAttribute("aria-label", `思考档位：${lv}`);
    chip.onclick = () => {
      writeThinkingPref(pid, { enabled: true, level: lv });
      showModelDetail(pid);
    };
    th.appendChild(chip);
  });
  card.appendChild(th);
  // 「本轮会带上什么」问的是发送路径上那同一个判据（thinkingLevelForSend），不是卡片
  // 自己再算一遍：卡上说会带上、请求里没有那一格，就是界面说谎（§5.2 的反面）。
  // 措辞与安卓模型卡同句（test_v0391_native_cockpit.py:384 钉着两端一致）。
  const willSendLevel = thinkingLevelForSend(item);
  card.appendChild(fvEl("p", "mm-note", ctl.enabled
    ? `本轮会带上「${willSendLevel || "不带上思考参数"}」：`
      + "开关与档位是这台设备自己的偏好，服务端不存，换设备不同步。"
    : ctl.reason));
  // 回落要说得出原因（§5.2）+ 旧标签不在清单里回到默认档，只说一次（§5.3）。
  const inactiveNote = thinkingInactiveNote(item, choice);
  if (inactiveNote) card.appendChild(fvEl("p", "mm-note", inactiveNote));
  const staleLevelNote = thinkingStaleLevelNote(item, choice);
  if (staleLevelNote) card.appendChild(fvEl("p", "mm-note", staleLevelNote));

  // 能力只读状态已经在高级页标题下声明；可以编辑时才显示写口。
  if (state.modelManage && canEdit) {
    card.appendChild(modelManageSection(item, rec, capK));
  } else {
    const capRow = fvEl("div", "mm-row");
    capRow.append(fvEl("span", "mm-lbl", "模型上限（K token）"),
                  fvEl("b", "mm-val", String(capK)));
    card.appendChild(capRow);
    if (canEdit) {
      const mg = fvEl("button", "mm-mini", "编辑模型能力");
      mg.type = "button";
      mg.setAttribute("aria-label", "编辑模型能力");
      mg.onclick = () => openModelManage(pid);
      card.appendChild(mg);
    }
  }

  if (state.modelDetailError) card.appendChild(fvEl("p", "mm-err", state.modelDetailError));
  else if (state.modelSaved && state.modelSaved.id === pid) {
    // 只印给它自己那张卡：保存要等一次 PUT + 两次重读，期间 hover 到别的行是常事，
    // 不绑 id 的话"DeepSeek 的能力已保存"会印在 Qwen 的卡上。
    card.appendChild(fvEl("p", "mm-ok", state.modelSaved.text));
    state.modelSaved = null;   // 一句话一次，印过就不再跟着下次渲染跑
  }
  box.appendChild(card);
  // 重画预算或思考选项后，键盘焦点留在原控件；若控件消失则回到高级页返回键。
  const restored = focusedLabel && Array.from(box.querySelectorAll("[aria-label]"))
    .find(el => el.getAttribute("aria-label") === focusedLabel && !el.disabled);
  if (focusedLabel && (!document.activeElement || document.activeElement === document.body)) {
    (restored || back).focus({ preventScroll: true });
  }

}

/* 能力编辑区（模型管理展开的就是这一节）：字段与卡片同源，写口与卡片同一个
 * saveModelCapabilities。默认档只能从当前候选里选——界面上不存在"有档位却没有
 * 默认档"那个状态（服务端会把显式空的默认归一成 levels[0]，这里不假装能存下它）。 */
function modelManageSection(item, rec, capK) {
  const sec = fvEl("div", "mm-manage");
  // 这里不挂 data-thinking：编辑区改的是**服务端能力字段**，跟"当前这条的三态"是两件事。
  // 挂上它再配一条降饱和的规则，会把"你现在正在改的这个开关"画成灰的，看着像禁编辑。
  sec.appendChild(fvEl("p", "mm-h", "模型上限与思考能力"));

  const capRow = fvEl("div", "mm-row");
  const capInput = fvEl("input", "mm-input");
  capInput.type = "number";
  capInput.min = "1";
  capInput.max = "10000";
  capInput.step = "1";
  capInput.value = String(capK);
  capInput.disabled = !rec;
  capInput.setAttribute("aria-label", "模型上限（K token），1..10000，越界由服务端钳住");
  capRow.append(fvEl("span", "mm-lbl", "模型上限（K token）"), capInput);
  sec.appendChild(capRow);

  const supRow = fvEl("div", "mm-row");
  const sup = fvEl("input", "mm-switch");
  sup.type = "checkbox";
  sup.checked = !!item.supports_thinking;
  sup.disabled = !rec;
  sup.setAttribute("aria-label", "这个模型支持思考（服务端能力字段）");
  supRow.append(fvEl("span", "mm-lbl", "支持思考"), sup);
  sec.appendChild(supRow);

  const lvRow = fvEl("div", "mm-row");
  const levels = fvEl("input", "mm-input");
  levels.type = "text";
  levels.value = (item.thinking_levels || []).join("，");
  levels.placeholder = "最多 3 个，用逗号分开";
  levels.disabled = !rec;
  levels.setAttribute("aria-label", "思考档位标签，用逗号分开，最多 3 个");
  lvRow.append(fvEl("span", "mm-lbl", "档位标签"), levels);
  sec.appendChild(lvRow);
  // §5.1：上限这一句在按下保存**之前**就写出来，并且只说不裁——服务端那句
  // 「思考档位最多 3 个」原样出现在这里，保存失败时卡下方那句（服务端原文）与它是同一句。
  const capNote = fvEl("p", "mm-note", thinkingLevelsCapNote(parseThinkingLevels(levels.value)));
  sec.appendChild(capNote);

  const defRow = fvEl("div", "mm-row");
  const defSel = fvEl("select", "mm-input");
  defSel.setAttribute("aria-label", "默认思考档位（只能是候选之一）");
  const refill = () => {
    const keep = defSel.value;
    clearNode(defSel);
    const now = parseThinkingLevels(levels.value);
    now.forEach((lv) => {
      const opt = fvEl("option", "", lv);
      opt.value = lv;
      defSel.appendChild(opt);
    });
    if (defSel.options.length) {
      let hit = false;
      for (const o of defSel.options) if (o.value === keep) hit = true;
      defSel.value = hit ? keep : defSel.options[0].value;
    }
    defSel.disabled = !rec || !defSel.options.length;
    capNote.textContent = thinkingLevelsCapNote(now);
  };
  refill();
  // 默认档只能落在候选里：候选中有它就用它，没有就跟着 refill 落到的第一档。
  // 这里不造"有档位但默认档为空"那个状态（服务端会把显式空的默认归一成 levels[0]）。
  const wantDefault = item.thinking_default || "";
  if (parseThinkingLevels(levels.value).indexOf(wantDefault) >= 0) defSel.value = wantDefault;
  levels.oninput = refill;
  defRow.append(fvEl("span", "mm-lbl", "默认档"), defSel);
  sec.appendChild(defRow);

  const save = fvEl("button", "mm-pick", "保存能力");
  save.type = "button";
  save.disabled = !rec;
  save.onclick = () => {
    const patch = {
      supports_thinking: sup.checked === true,
      thinking_levels: parseThinkingLevels(levels.value),
      thinking_default: defSel.value || "",
    };
    const k = Math.floor(Number(capInput.value));
    if (Number.isFinite(k) && k > 0) patch.max_context_k = k;
    saveModelCapabilities(item.id, patch);
  };
  sec.appendChild(save);
  sec.appendChild(fvEl("p", "mm-note",
    `参数配方保持「${(rec && rec.thinking_profile) || "none"}」：本版服务端白名单只有 none，`
    + "没有可选项，所以能力改完思考状态仍是「未核实」。越界与超限由服务端判（钳 1..10000、"
    + "档位最多 3 个），这句理由会写在这里。"));
  if (!rec) {
    sec.appendChild(fvEl("p", "mm-err",
      "这条模型的完整记录还没读回来，保存键是禁用的：全量 PUT 缺了 base_url 会洗掉上游地址。"));
  }
  const hide = fvEl("button", "mm-mini", "收起管理");
  hide.type = "button";
  hide.onclick = closeModelManage;
  sec.appendChild(hide);
  return sec;
}

/* ---------------- 顶栏快速切换模型 ----------------
 * 普通行点一次就切换，独立的高级选项不切换模型、不写服务端默认。
 * 默认仅展示能力提示，不把 token 上限、价格倍率与管理表单放进选择过程。 */
function renderModelChip() {
  const usable = state.providers.filter((p) => p.usable);
  const chip = $("modelChip");
  if (!usable.length) {
    hideModelMenu();
    chip.classList.add("hidden");
    renderContextRing();
    return;
  }
  chip.classList.remove("hidden");
  const cur = currentProvider(), list = $("modelList");
  const view = providerViewScope();
  const active = document.activeElement;
  const previous = list.contains(active) ? { ...active.dataset } : null;
  $("modelChipName").textContent = cur ? cur.name : "选择模型";
  clearNode(list);
  list.appendChild(fvEl("p", "mm-list-title", "选择模型"));
  const ordered = usable.concat(state.providers.filter(p => !p.usable));
  ordered.forEach((p) => {
    const isCur = !!cur && p.id === cur.id;
    const status = p.thinking_status || "unsupported";
    const row = fvEl("div", "mm-item");
    row.setAttribute("data-thinking", status);
    const main = fvEl("button", "mm-row-main");
    main.type = "button";
    main.dataset.modelId = p.id;
    main.dataset.modelAction = "select";
    main.disabled = !p.usable;
    main.setAttribute("aria-pressed", String(isCur));
    if (isCur) main.classList.add("current");
    const info = fvEl("span", "mm-model-info");
    info.appendChild(fvEl("span", "mm-name", p.name));
    const capability = fvEl("span", "mm-sub mm-summary", p.usable
      ? (p.supports_vision ? "支持图片" : "文字对话") : "暂不可用");
    if (!p.usable && p.reason) main.title = p.reason;
    info.appendChild(capability);
    if (p.usable && status !== "unsupported") {
      const c = fvEl("span", "mm-chip", status === "verified" ? "思考选项可用" : "思考未核实");
      c.setAttribute("data-thinking", status);
      info.appendChild(c);
    }
    const mark = fvEl("span", "mm-check", isCur ? "✓" : "");
    mark.setAttribute("aria-hidden", "true");
    main.append(info, mark);
    main.onclick = () => { if (sameProviderView(view)) switchModel(p.id); };
    row.appendChild(main);
    if (p.usable) {
      const advanced = fvEl("button", "mm-more", "高级");
      advanced.type = "button";
      advanced.dataset.modelId = p.id;
      advanced.dataset.modelAction = "advanced";
      advanced.setAttribute("aria-label", `高级选项：${p.name}`);
      advanced.setAttribute("aria-controls", "modelDetail");
      advanced.setAttribute("aria-expanded", String(state.modelCardOpen && state.modelDetailId === p.id));
      advanced.title = "高级选项";
      advanced.onclick = () => { if (sameProviderView(view)) toggleModelDetail(p.id); };
      row.appendChild(advanced);
    }
    list.appendChild(row);
  });
  // 只在弹层可见、且确实打开了高级选项时重画，避免后台消耗一次性提示。
  if (state.modelCardOpen) {
    if (usable.some(p => p.id === state.modelDetailId)) showModelDetail(state.modelDetailId);
    else closeModelDetail();
  } else if (previous && !$('modelMenu').classList.contains("hidden")) {
    focusModelRow(previous.modelId, previous.modelAction);
  }
  renderContextRing();
}

function focusModelRow(id, action) {
  const list = $("modelList");
  const button = Array.from(list.querySelectorAll("button"))
    .find(el => el.dataset.modelId === id && el.dataset.modelAction === action && !el.disabled)
    || list.querySelector(".mm-row-main.current:not(:disabled), .mm-row-main:not(:disabled)");
  button?.focus();
}

function navigateModelRows(e) {
  if (e.defaultPrevented || e.isComposing || e.altKey || e.ctrlKey || e.metaKey || e.shiftKey ||
      !["ArrowDown", "ArrowUp", "Home", "End"].includes(e.key) ||
      e.target !== document.activeElement || state.modelCardOpen ||
      Layers.top() !== "modelMenu" || $("modelMenu").classList.contains("hidden")) return;
  const rows = Array.from(e.currentTarget.querySelectorAll(".mm-row-main:enabled"));
  const index = rows.indexOf(e.target);
  if (index < 0) return;
  e.preventDefault();
  const last = rows.length - 1;
  const next = { ArrowDown: Math.min(index + 1, last), ArrowUp: Math.max(index - 1, 0), Home: 0, End: last };
  rows[next[e.key]].focus();
}

function toggleModelDetail(id) {
  if (!state.providers.some(p => p.id === id && p.usable)) return;
  if (state.modelDetailId !== id) state.modelManage = false;
  state.modelPinned = id;
  state.modelCardOpen = true;
  $("modelMenu").classList.add("card-open");
  for (const button of $("modelList").querySelectorAll(".mm-more"))
    button.setAttribute("aria-expanded", String(button.dataset.modelId === id));
  showModelDetail(id);
  $("modelMenu").scrollTop = 0;
  $("modelDetail").querySelector(".mm-back")?.focus({ preventScroll: true });
}

function closeModelDetail() {
  const id = state.modelDetailId;
  state.modelPinned = "";
  state.modelCardOpen = false;
  state.modelManage = false;
  $("modelMenu").classList.remove("card-open");
  clearNode($("modelDetail"));
  for (const button of $("modelList").querySelectorAll(".mm-more")) button.setAttribute("aria-expanded", "false");
  focusModelRow(id, "advanced");
}

function switchModel(id) {
  // 即使目录刚刷新、旧按钮仍持有回调，也不能快切到不可用/未知模型。
  if (!state.providers.some(p => p.id === id && p.usable)) return;
  if ($("modelMenu").contains(document.activeElement)) $("modelChip").focus({ preventScroll: true });
  setModelMenu(false);
  if (id === pref.provider) return;
  pref.provider = id;
  API.setMyDefaultProvider(id).catch(() => {});
  setStatus("");
  renderModelSelect();
}

function setModelMenu(open) {
  if (!open) { Layers.close("modelMenu"); return; }
  $("modelMenu").classList.remove("hidden");
  $("modelChip").classList.add("open");
  $("modelChip").setAttribute("aria-expanded", "true");
  Layers.open("modelMenu", hideModelMenu);
  focusModelRow(currentProvider()?.id, "select");
}

function closeModelMenuOnOutsideClick(e) {
  const menu = $("modelMenu");
  // The event path survives synchronous re-rendering: the advanced Back
  // button, selection row and editing controls can all detach during click.
  // Checking the live DOM alone would mistake those clicks for outside clicks
  // and request a second history traversal after the target handled the event.
  const path = e.composedPath();
  if (!menu.classList.contains("hidden") && Layers.top() === "modelMenu" &&
      !path.includes(menu) && !path.includes($("modelChip"))) {
    setModelMenu(false);
  }
}

function hideModelMenu() {
  const menu = $("modelMenu"), chip = $("modelChip");
  const returnFocus = menu.contains(document.activeElement);
  menu.classList.add("hidden");
  chip.classList.remove("open");
  chip.setAttribute("aria-expanded", "false");
  // 每次打开都是清单。之前明确打开的同一模型高级编辑模式可以继续访问，
  // 但绝不让它在普通快速选择中自动露出。
  state.modelPinned = "";
  state.modelCardOpen = false;
  menu.classList.remove("card-open");
  clearNode($("modelDetail"));
  for (const button of $("modelList").querySelectorAll(".mm-more")) button.setAttribute("aria-expanded", "false");
  if (returnFocus) chip.focus({ preventScroll: true });
}

function serverDefaultProvider() {
  // 服务端说用哪个就用哪个；只留一道"它在清单里、而且真可用"的核对：
  // default() 在有可用配置时不会给出不可用的那条，给出的那条不可用就等于
  // 一条都没有可用——那时返回 null，由调用方去说"没有可用模型"。
  const listed = state.providers.find((p) => p.id === state.serverDefault);
  return listed && listed.usable ? listed : null;
}

function currentProvider() {
  const listed = state.providers.find((p) => p.id === pref.provider);
  // 没选中、或选中的那个已经不可用（新身份的 providerId 是空的，管理员也可能刚把
  // 某家的密钥填坏）：退回服务端会用的那个默认，而不是把人拦在发送键上。
  return listed && listed.usable ? listed : serverDefaultProvider();
}

/* Fix Round 1：预算/发送口径的唯一 provider id。环、账本、整理、滑杆、
   outbound 截断、runStream 实发 payload 全部读这一个——pref.provider 不在
   清单里时 currentProvider() 回落服务端默认，若只让显示侧跟着回落、发送侧
   仍读裸 pref.provider，环与实发就是两套口径（显示≠实发）。
   currentProvider 优先，pref.provider 兜底（清单还没回来时不把用户自己的
   选择抹成空串）；函数声明提升，前文的 outbound/syncCtxRow 可直接用。 */
function budgetProviderId() {
  return (currentProvider() || {}).id || pref.provider || "";
}

async function loadProviders() {
  const scope = providerViewScope();
  let data;
  try { data = await API.myProviders(); }
  catch (e) { if (!sameProviderView(scope)) return; throw e; }
  if (!sameProviderView(scope)) return;
  const admin = isAdmin();
  // 完整记录按 id 缓存这一份（shared + mine）：它是模型卡那次全量 PUT 的**唯一**来源。
  // /v1/models 的目录项不够——那里没有 base_url/api_key_masked/priced 之外的连接字段，
  // 拿它拼 PUT 等于一次保存就把上游地址洗掉。整表重建（不是增量合并），否则上一个人
  // 被删掉的条目会一直留在缓存里，下一次 PUT 就发到一条已经不存在的配置上。
  state.providerRecords = {};
  (data.shared || []).concat(data.mine || []).forEach((p) => {
    if (p && p.id) state.providerRecords[p.id] = p;
  });
  const shared = $("sharedProvList");
  shared.innerHTML = "";
  (data.shared || []).forEach((p) => shared.appendChild(providerRow(p, admin ? "admin" : "shared")));
  const mine = $("myProvList");
  mine.innerHTML = "";
  (data.mine || []).forEach((p) => mine.appendChild(providerRow(p, "mine")));
  state.myDefault = data.default || null;
  $("presetRow").innerHTML = "";
  Object.entries(data.presets || {}).forEach(([key, preset]) => {
    const b = document.createElement("button");
    b.type = "button";
    b.textContent = preset.label;
    b.onclick = () => fillFormFromPreset(preset);
    $("presetRow").appendChild(b);
  });
}

/* 一行的可操作性由 scope 决定，而不是由"看起来像谁的"决定：
   shared = 别人的/站级的共享条目，普通用户只读；
   admin  = 同一条共享条目，管理员拿 /v1/providers 那面全权管理；
   mine   = 这个人自己的私有条目，走 /v1/me/providers。
   ★「我的默认」人人可点（含共享条目）——它写的是这个人的偏好，不动别人的配置。 */
function providerRow(p, scope) {
  const view = providerViewScope();
  const el = document.createElement("div");
  el.className = "prov";

  const pm = document.createElement("div");
  pm.className = "pm";
  const b = document.createElement("b");
  let suffix = "";
  if (p.is_default && scope !== "mine") suffix += "（全站默认）";
  if (state.myDefault === p.id) suffix += "（我的默认）";
  b.textContent = p.label + suffix;
  const s = document.createElement("span");
  s.textContent = `${p.model} · ${p.base_url} · ${p.api_key_masked || "未填密钥"}`;
  pm.append(b, s);

  const tag = document.createElement("span");
  tag.className = "tag " + (p.has_key ? "ok" : "bad");
  tag.textContent = p.has_key ? (p.supports_vision ? "可用·视觉" : "可用") : "缺密钥";

  const ops = document.createElement("div");
  ops.className = "ops";
  const mk = (text, title, fn) => {
    const btn = document.createElement("button");
    btn.className = "icon-btn";
    btn.textContent = text;
    btn.title = title;
    btn.setAttribute("aria-label", title);
    btn.onclick = () => { if (sameProviderView(view)) return fn(); };
    return btn;
  };
  const reload = () => Promise.all([loadProviders(), loadModels()]);
  if (scope !== "shared") {
    ops.append(
      mk("✎", "编辑", () => openProviderForm(p, scope)),
      mk("⚡", "测试连通", async () => {
        const box = $("provTestResult");
        box.textContent = "测试中…";
        try {
          const r = scope === "admin" ? await API.testProvider(p.id) : await API.testMyProvider(p.id);
          box.textContent = (r.ok ? "✅ " : "❌ ") + r.detail;
        } catch (e) { box.textContent = "❌ " + e.message; }
      })
    );
  }
  if (p.has_key) {
    ops.append(mk("★", "设为我的默认", async () => {
      try { await API.setMyDefaultProvider(p.id); }
      catch (e) { /* 服务端存不住也要本机先生效：localStorage 是那台设备的答案 */ }
      if (!sameProviderView(view)) return;
      pref.provider = p.id;
      await reload();
      if (sameProviderView(view)) renderModelSelect();
    }));
  }
  if (scope === "admin") {
    ops.append(mk("◎", "设为全站默认", async () => {
      await API.setDefaultProvider(p.id);
      await reload();
    }));
  }
  if (scope !== "shared") {
    ops.append(mk("×", "删除", async () => {
      if (!confirm(`删除「${p.label}」？`)) return;
      if (scope === "admin") await API.deleteProvider(p.id);
      else await API.deleteMyProvider(p.id);
      await reload();
    }));
  }

  el.append(pm, tag, ops);
  return el;
}

function openProviderForm(p, scope) {
  state.editingProvider = p.id;
  state.editingScope = scope;
  // 编辑已有条目：上限这一格由模型卡单源持有，这次 PUT 不许带预置值（带了就是把库里
  // 那份覆盖掉）。清成 null 是这条纪律的开关，见 providerDraftFromForm。
  state.presetMaxContextK = null;
  showPresetCapNote(null);
  $("provId").value = p.id;
  $("provLabel").value = p.label;
  $("provBase").value = p.base_url;
  $("provModel").value = p.model;
  // Task 9：这里不再回填「上下文上限」——这一格搬进模型卡了，编辑路径这次 PUT 也不发它
  // （providers._pending 会按"这次没带"从库里保留那一份）。
  $("provVision").checked = !!p.supports_vision;
  $("provKey").value = ""; $("provKey").placeholder = p.api_key_masked ? `已设置（${p.api_key_masked}），留空则不修改` : "填入 API Key";
  $("provTestResult").textContent = "";
  $("provForm").classList.remove("hidden");
}

function openBlankProviderForm(scope) {
  state.editingProvider = null;
  state.editingScope = scope;
  state.presetMaxContextK = null;   // 空白表单没点预置 = 不发上限，服务端按缺省归一
  showPresetCapNote(null);
  $("provId").value = ""; $("provLabel").value = ""; $("provBase").value = "";
  $("provKey").value = ""; $("provModel").value = ""; $("provVision").checked = false;
  $("provKey").placeholder = "填入 API Key";
  $("provTestResult").textContent = "";
  $("provForm").classList.remove("hidden");
  $("provLabel").focus();
}

/* 预置带进来的初始上限只在**新建**那一次随表单走：PRESETS 里写好的 1000K（DeepSeek
 * v4 系 1M token）如果不发出去，就会落进 providers._validate 的缺省 64 —— 管理员新增
 * 一个 DeepSeek 拿到的是 64K 闸门，全站预算跟着缩 16 倍，一句提示都没有。
 * 上限之后归模型卡改（这一格从表单发第二次就是覆盖卡片刚写的值）。 */
function fillFormFromPreset(preset) {
  if (!state.editingProvider) $("provLabel").value = preset.label;
  $("provBase").value = preset.base_url;
  $("provModel").value = preset.model;
  const k = Number(preset.max_context_k);
  state.presetMaxContextK = Number.isFinite(k) && k > 0 ? Math.round(k) : null;
  showPresetCapNote(state.presetMaxContextK);
  $("provVision").checked = !!preset.supports_vision;
}

/* 那句说明只在预置真的带了上限时出现：没带上限的预置（OpenAI/Qwen 那几份）不该跟着说
 * "我给了你 1000K"。文案说清两件事——这是预置带来的**初始**值、之后归模型卡改。 */
function showPresetCapNote(k) {
  const box = $("provPresetCap");
  if (!box) return;
  box.textContent = k ? `这条预置带来的初始上限是 ${k}K：只有新建时随这一份表单发出去一次，`
    + "之后改上限请到「选择模型 → 模型管理」的卡片里，这个表单不再改它。" : "";
  box.classList.toggle("hidden", !k);
}

function closeProviderForm() {
  state.editingProvider = null;
  state.editingScope = null;
  state.presetMaxContextK = null;
  showPresetCapNote(null);
  $("provForm").classList.add("hidden");
}

/* 表单只发连接配置，外加"新建时那一份预置上限"。max_context_k 在**编辑**路径上不发是
 * 设计，不是遗漏：服务端 _pending 按"这次没带"保留库里那一份，所以改一次名字不会把
 * 1000K 洗成 64K，而模型卡那次 PUT 才负责改上限（见 providerCapabilityBody）。 */
function providerDraftFromForm() {
  const draft = {
    // id 只跟着"这次是在改哪一条"走，不跟隐藏域走（#224）：
    // 隐藏域 provId 的值由打开表单时填，closeProviderForm 不清它——一旦哪天
    // 新建态下它留着上一条的 id，这个草稿就会带着别人的身份去 POST，而后端
    // 现在会响亮地 400。创建一律不发 id（服务端生成），编辑的 id 由路径参数
    // 说话，这里的值会被后端覆盖，留着只是为了与 saveProvider 的判断同源。
    id: state.editingProvider || undefined,
    label: $("provLabel").value.trim(),
    base_url: $("provBase").value.trim(),
    api_key: $("provKey").value.trim(),
    model: $("provModel").value.trim(),
    supports_vision: $("provVision").checked,
    is_default: false,
  };
  if (!state.editingProvider && state.presetMaxContextK !== null) {
    draft.max_context_k = state.presetMaxContextK;
  }
  return draft;
}

/* 新条目默认落"我的模型"：表单从哪个按钮打开，保存就走哪一面。
   编辑共享条目只有管理员能进入表单（行上的 ✎ 只画给 admin），所以
   scope=admin 的编辑必然对得上 /v1/providers 的管理员要求。 */
function providerScopeIsMine() {
  return (state.editingScope || "mine") !== "admin";
}

async function saveProvider(ev) {
  ev.preventDefault();
  const draft = providerDraftFromForm();
  const box = $("provTestResult");
  const mine = providerScopeIsMine();
  try {
    if (state.editingProvider) {
      if (mine) await API.updateMyProvider(state.editingProvider, draft);
      else await API.updateProvider(state.editingProvider, draft);
    } else if (mine) {
      await API.addMyProvider(draft);
    } else {
      await API.addProvider(draft);
    }
    box.textContent = "✅ 已保存";
    closeProviderForm();
    await Promise.all([loadProviders(), loadModels()]);
  } catch (e) {
    box.textContent = "❌ " + e.message;
  }
}

async function testProviderDraft() {
  const box = $("provTestResult");
  box.textContent = "测试中…";
  try {
    const r = providerScopeIsMine()
      ? await API.testMyProviderDraft(providerDraftFromForm())
      : await API.testProviderDraft(providerDraftFromForm());
    box.textContent = (r.ok ? "✅ " : "❌ ") + r.detail;
  } catch (e) {
    box.textContent = "❌ " + e.message;
  }
}

/* ---------------- 附件 ---------------- */
function markChipFailed(chip, name, message) {
  chip.classList.remove("busy");
  chip.classList.add("failed");
  chip.innerHTML = "";
  const ico = document.createElement("span");
  ico.className = "att-ico";
  ico.textContent = "⚠";
  const msg = document.createElement("span");
  msg.className = "nm";
  msg.textContent = `${name}：${message}`;
  const rm = document.createElement("button");
  rm.type = "button";
  rm.textContent = "×";
  rm.setAttribute("aria-label", "移除失败的附件");
  rm.onclick = () => chip.remove();
  chip.append(ico, msg, rm);
}

// A picker is issued from a concrete composer, not whichever account/session
// happens to be visible when the OS returns its result. Confirmed drafts alone
// may leave this route; incomplete uploads and pending camera permission cannot.
let attachmentEpoch = 0;
let attachmentPickers = new WeakMap();
const attachmentUploads = new Set();
const attachmentDrafts = new Map();
let attachmentVisibleKey = null;

function captureAttachmentScope() {
  const scope = composerScope();
  return attachmentDraftReady(scope) ? Object.freeze({ ...scope, attachmentEpoch }) : null;
}

function attachmentScopeCurrent(scope) {
  return !!scope && scope.attachmentEpoch === attachmentEpoch && attachmentDraftReady(scope);
}

function attachmentOperationsBusy() { return attachmentUploads.size > 0; }

function revokeAttachmentUrl(rec) {
  if (typeof rec?.url === "string" && rec.url.startsWith("blob:")) URL.revokeObjectURL(rec.url);
}

function retireAttachmentOperations({ close = true } = {}) {
  attachmentEpoch += 1;
  attachmentPickers = new WeakMap();
  for (const op of attachmentUploads) {
    op.controller.abort();
    for (const chip of op.chips) chip.remove();
  }
  attachmentUploads.clear();
  if (cam.scope || cam.stream) {
    if (close) closeCamera();
    else releaseCameraCapture();
  }
}

function attachmentDraftKey(scope) {
  return scope?.owner && scope.origin ? JSON.stringify([scope.origin, scope.owner, scope.sid || ""]) : null;
}

function attachmentDraftReady(scope) {
  return sameComposerScope(scope) && (!state.pending.length || attachmentVisibleKey === attachmentDraftKey(scope));
}

// A session/account switch in another tab must not relabel the visible
// draft's attachments under the newest localStorage pointer.
function stashAttachmentDraft(scope) {
  const key = attachmentDraftKey(scope);
  retireAttachmentOperations();
  if (key && key === attachmentVisibleKey) {
    const old = attachmentDrafts.get(key) || [];
    old.filter(a => !state.pending.includes(a)).forEach(revokeAttachmentUrl);
    if (state.pending.length) attachmentDrafts.set(key, state.pending.slice());
    else attachmentDrafts.delete(key);
  } else {
    state.pending.forEach(revokeAttachmentUrl);
  }
  state.pending = [];
  attachmentVisibleKey = null;
  $("attRow").innerHTML = "";
}

function restoreAttachmentDraft(scope) {
  if (!sameComposerScope(scope)) return;
  const key = attachmentDraftKey(scope);
  if (!key) return;
  if (attachmentVisibleKey !== key) {
    state.pending.forEach(revokeAttachmentUrl);
    state.pending = [];
  }
  const saved = attachmentDrafts.get(key);
  if (saved) {
    attachmentDrafts.delete(key);
    const known = new Set(state.pending.map(rec => rec.id));
    state.pending.push(...saved.filter(rec => !known.has(rec.id)));
  }
  attachmentVisibleKey = key;
  $("attRow").innerHTML = "";
  state.pending.forEach(rec => $("attRow").appendChild(attachmentChip(rec)));
  updateSendEnabled();
}

// Only an explicitly scoped caller may adopt an attachment list. In
// particular, never overwrite an independent visible draft for queue replay.
function adoptAttachmentDraft(scope, items) {
  if (!attachmentDraftReady(scope) || state.pending.length || !Array.isArray(items)) return false;
  retireAttachmentOperations();
  state.pending = items.slice();
  attachmentVisibleKey = attachmentDraftKey(scope);
  $("attRow").innerHTML = "";
  state.pending.forEach(rec => $("attRow").appendChild(attachmentChip(rec)));
  updateSendEnabled();
  return true;
}

function discardAttachmentDraft(scope) {
  const key = attachmentDraftKey(scope);
  if (!key) return;
  (attachmentDrafts.get(key) || []).forEach(revokeAttachmentUrl);
  attachmentDrafts.delete(key);
}

function clearAttachmentDrafts() {
  clearPending();
  for (const saved of attachmentDrafts.values()) saved.forEach(revokeAttachmentUrl);
  attachmentDrafts.clear();
}

function migrateAttachmentDraft(oldScope, newScope) {
  if (!oldScope || oldScope.sid || !newScope?.sid || oldScope.owner !== newScope.owner ||
      oldScope.origin !== newScope.origin || !sameComposerScope(newScope)) return;
  retireAttachmentOperations();
  const oldKey = attachmentDraftKey(oldScope);
  if (attachmentVisibleKey !== oldKey) {
    state.pending.forEach(revokeAttachmentUrl);
    state.pending = [];
  }
  const saved = attachmentDrafts.get(oldKey);
  if (saved) {
    attachmentDrafts.delete(oldKey);
    // Creation belongs to the same composer. Do not replace newer visible
    // selections if it completed while a draft was already restored.
    const known = new Set(state.pending.map(rec => rec.id));
    state.pending.push(...saved.filter(rec => !known.has(rec.id)));
  }
  attachmentVisibleKey = attachmentDraftKey(newScope);
  $("attRow").innerHTML = "";
  state.pending.forEach(rec => $("attRow").appendChild(attachmentChip(rec)));
  updateSendEnabled();
}

function beginAttachmentPick(input) {
  const scope = captureAttachmentScope();
  if (!scope) return;
  attachmentPickers.set(input, scope);
  input.value = "";
  input.click();
}

async function pickFiles(input) {
  const scope = attachmentPickers.get(input);
  attachmentPickers.delete(input);
  const files = [...input.files];
  input.value = "";
  if (!attachmentScopeCurrent(scope) || !files.length) return;
  await uploadAttachmentBatch(files, scope, "附件上传失败：");
}

async function uploadAttachmentBatch(items, scope, failurePrefix, prepare = async file => file, consumed) {
  if (!attachmentScopeCurrent(scope)) return;
  const op = { controller: new AbortController(), chips: new Set() };
  attachmentUploads.add(op);
  const current = () => attachmentUploads.has(op) && !op.controller.signal.aborted && attachmentScopeCurrent(scope);
  // Show every selected file immediately; network uploads can remain bounded
  // and sequential without making the next selected filename disappear.
  const entries = items.map(item => {
    const name = item.name || "shared";
    // Presentation only. The confirmed kind still comes from the upload response.
    const kind = typeof item.type === "string" && item.type.startsWith("image/") ? "image" : "?";
    const chip = attachmentChip({ name, size: Number(item.size) || 0, kind }, true);
    op.chips.add(chip);
    $("attRow").appendChild(chip);
    return {item, name, chip};
  });
  updateSendEnabled();
  try {
    for (const {item, name, chip} of entries) {
      if (!current()) break;
      try {
        const file = await prepare(item);
        if (!current()) break;
        const rec = await API.upload(file, { expectedOwner: scope.owner, signal: op.controller.signal });
        if (!current()) { revokeAttachmentUrl(rec); break; }
        chip.replaceWith(attachmentChip(rec));
        state.pending.push(rec);
        attachmentVisibleKey = attachmentDraftKey(scope);
        if (consumed) consumed(item);
      } catch (e) {
        if (!current()) break;
        markChipFailed(chip, name, e.message);
        setStatus(failurePrefix + e.message, true);
        // A stale server Cookie cannot be followed by more uploads from the
        // same picker. The server fences the first mismatched request too.
        if ([401, 403, 409].includes(e.status)) break;
      } finally {
        if (!current()) chip.remove();
        op.chips.delete(chip);
      }
    }
  } finally {
    for (const chip of op.chips) chip.remove();
    attachmentUploads.delete(op);
    if (attachmentScopeCurrent(scope)) updateSendEnabled();
  }
}

function attachmentChip(rec, busy) {
  const el = document.createElement("div");
  el.className = "att-chip" + (busy ? " busy" : "");

  function icon() {
    const ico = document.createElement("span");
    ico.className = "att-ico";
    ico.textContent = rec.kind === "image" ? "🖼" : "📄";
    return ico;
  }
  if (rec.kind === "image" && rec.url) {
    const img = document.createElement("img");
    img.onerror = () => {
      if (el.parentNode === $("attRow") && img.parentNode === el) img.replaceWith(icon());
    };
    img.src = rec.url; img.alt = "";
    el.appendChild(img);
  } else {
    el.appendChild(icon());
  }

  const nm = document.createElement("span");
  nm.className = "nm";
  nm.textContent = rec.name;
  const sz = document.createElement("span");
  sz.className = "sz";
  sz.textContent = busy ? "上传中" : fmtSize(rec.size);
  el.append(nm, sz);

  if (!busy) {
    const rm = document.createElement("button");
    rm.type = "button";
    rm.textContent = "×";
    rm.setAttribute("aria-label", "移除附件");
    rm.onclick = () => {
      if (el.parentNode !== $("attRow")) return;
      state.pending = state.pending.filter((a) => a.id !== rec.id);
      revokeAttachmentUrl(rec);
      el.remove();
      updateSendEnabled();
    };
    el.appendChild(rm);
  }
  return el;
}

function clearPending() {
  retireAttachmentOperations();
  state.pending.forEach(revokeAttachmentUrl);
  state.pending = [];
  attachmentVisibleKey = null;
  $("attRow").innerHTML = "";
}

function updateSendEnabled() {
  const text = $("input").value.trim();
  const ready = attachmentDraftReady(composerScope()) && !attachmentOperationsBusy() &&
    !(typeof activeIdleHistoryConflict === "function" && activeIdleHistoryConflict());
  $("sendBtn").disabled = !ready || (!state.streaming && !(text || state.pending.length));
  const microphone = $("voiceComposeBtn");
  if (microphone) microphone.disabled = !ready || !!text;
  if (typeof refreshComposerPrediction === "function") refreshComposerPrediction();
}

/* 图片预览并发取（2026-09-22）。原先是 `for (const a of atts) { a.url = await ... }`：
 * 一张一张排队，历史里有 N 张图就是 N 趟串行往返，每趟走隧道实测 300~430ms，
 * 十条带图的历史光缩略图就要三秒多——这段等待和它锁住的 restore() 一起算在
 * 「打开网页到看见对话界面」那条链上。
 * 并发之后仍然保持的两条老语义，一条都不许松：
 * ① 每张图各自把结果写回**自己那条** a.url（不是先收齐再整批赋同一个值）；
 * ② catch 挂在每张图自己的链上、而不是整批上，所以坏一张只少一张缩略图，
 *    其余的照旧落地，整个函数也永远不会因为某一张 404 而 reject——
 *    「取不到就只显示文件名」说的是那一张，不是那一批。 */
async function hydrateImageUrls(atts) {
  const images = (atts || []).filter((a) => a.kind === "image" && !a.url);
  await Promise.all(images.map((a) => API.fileBlobUrl(a.id).then(
    (url) => { a.url = url; },
    () => { /* 取不到就只显示文件名 */ },
  )));
}

/* ---------------- 会话侧栏 ---------------- */
async function loadSessions() {
  const owner = pref.userId;
  const origin = location.origin, authGen = state.composerAuthGeneration || 0;
  if (!owner || owner !== state.me?.user_id) return;
  // Overlapping reads for the same account must not resurrect an older
  // catalogue after a new session, deletion or reply has already refreshed it.
  const ticket = {};
  state.sessionListRequest = ticket;
  const current = () => state.sessionListRequest === ticket &&
    owner === pref.userId && owner === state.me?.user_id && origin === location.origin &&
    authGen === (state.composerAuthGeneration || 0);
  let data;
  try {
    data = await API.listSessions(owner);
  } catch (error) {
    if (current()) throw error;
    return;
  }
  if (!current()) return;
  state.sessions = data.sessions || [];
  renderSessions();
  refreshSessionArchive().catch(() => {});
}

function sessionArchiveScope() {
  return { owner: pref.userId, origin: location.origin, authGen: state.composerAuthGeneration || 0 };
}

function currentSessionArchive(ticket) {
  return !!ticket && !!ticket.owner && ticket.owner === pref.userId && ticket.owner === state.me?.user_id &&
    ticket.origin === location.origin && ticket.authGen === (state.composerAuthGeneration || 0) &&
    !state.composerAuthBlocked;
}

function retireSessionArchive() {
  state.sessionArchive?.controller?.abort();
  state.sessionArchiveMutation?.controller?.abort();
  state.sessionArchive = null;
  state.sessionArchiveMutation = null;
  state.sessionArchiveView = false;
}

// Cold boot loads conversation summaries while the neutral auth overlay is
// still active. Do not weaken the archive identity guard; start its request
// once confirmed auth is ready, unless loadSessions already started one.
function refreshSessionArchiveAfterAuthReady() {
  if (!currentSessionArchive(state.sessionArchive)) refreshSessionArchive().catch(() => {});
}

async function refreshSessionArchive() {
  if (state.sessionArchiveMutation) return;
  const scope = sessionArchiveScope();
  if (!currentSessionArchive(scope)) return;
  const old = state.sessionArchive;
  old?.controller?.abort();
  const ticket = { ...scope, controller: new AbortController(),
    ids: currentSessionArchive(old) ? old.ids : null, failed: false };
  state.sessionArchive = ticket;
  try {
    const ids = await API.listSessionArchive(ticket.owner, ticket.controller.signal);
    if (state.sessionArchive !== ticket || !currentSessionArchive(ticket)) return;
    ticket.ids = new Set(ids);
  } catch (_) {
    if (state.sessionArchive !== ticket || !currentSessionArchive(ticket)) return;
    ticket.ids = null; ticket.failed = true; state.sessionArchiveView = false;
  }
  if (state.sessionArchive === ticket && currentSessionArchive(ticket)) renderSessions();
}

async function changeSessionArchive(sessionId, archived, catalog) {
  if (state.sessionArchiveMutation || state.sessionArchive !== catalog || !currentSessionArchive(catalog) ||
      !catalog.ids || catalog.ids.has(sessionId) === archived ||
      !state.sessions.some(row => row.session_id === sessionId)) return;
  const ticket = { ...sessionArchiveScope(), controller: new AbortController() };
  state.sessionArchiveMutation = ticket;
  catalog.controller?.abort();
  // The read and write have separate identities: an earlier read may never paint after a mutation.
  state.sessionArchive = { ...ticket, ids: catalog.ids, failed: false };
  renderSessions();
  try {
    await API.setSessionArchive(sessionId, archived, ticket.owner, ticket.controller.signal);
    if (state.sessionArchiveMutation !== ticket || !currentSessionArchive(ticket)) return;
    const ids = new Set(catalog.ids);
    if (archived) ids.add(sessionId); else ids.delete(sessionId);
    state.sessionArchive.ids = ids;
  } catch (_) {
    if (state.sessionArchiveMutation !== ticket || !currentSessionArchive(ticket)) return;
    state.sessionArchive.ids = null;
    state.sessionArchive.failed = true;
    state.sessionArchiveView = false;
    setStatus("归档操作结果未确认，正在重新核对，请勿重复操作", true);
  } finally {
    if (state.sessionArchiveMutation === ticket) {
      state.sessionArchiveMutation = null;
      if (currentSessionArchive(ticket)) {
        renderSessions();
        await refreshSessionArchive();
      }
    }
  }
}

function groupLabel(iso) {
  if (!iso) return "更早";
  const d = new Date(iso);
  if (isNaN(d)) return "更早";
  const today = new Date();
  const days = Math.floor((new Date(today.getFullYear(), today.getMonth(), today.getDate())
    - new Date(d.getFullYear(), d.getMonth(), d.getDate())) / 86400000);
  if (days <= 0) return "今天";
  if (days === 1) return "昨天";
  if (days <= 7) return "近 7 天";
  if (days <= 30) return "近 30 天";
  return "更早";
}

function retireSessionContentSearch(clearQuery = false) {
  const old = state.sessionContentSearch;
  state.sessionContentSearch = null;
  if (old) { clearTimeout(old.timer); old.controller?.abort(); }
  if (clearQuery) {
    state.filter = "";
    const input = $("sessionSearch");
    if (input) input.value = "";
  }
}

function currentSessionContentSearch(ticket) {
  return !!ticket && state.sessionContentSearch === ticket &&
    !!ticket.owner && ticket.owner === pref.userId && ticket.owner === state.me?.user_id &&
    ticket.origin === location.origin && ticket.authGen === (state.composerAuthGeneration || 0) &&
    ticket.query === state.filter.trim() && !state.composerAuthBlocked;
}

function setSessionContentQuery(value) {
  retireSessionContentSearch();
  state.filter = value;
  const query = value.trim();
  if (!query || !pref.userId || pref.userId !== state.me?.user_id || state.composerAuthBlocked) {
    renderSessions(); return;
  }
  const ticket = { query, owner: pref.userId, origin: location.origin,
    authGen: state.composerAuthGeneration || 0, result: null, failed: query.length > 128,
    controller: null, timer: null };
  state.sessionContentSearch = ticket;
  if (!ticket.failed) ticket.timer = setTimeout(() => fetchSessionContentSearch(ticket), 350);
  renderSessions();
}

async function fetchSessionContentSearch(ticket) {
  if (!currentSessionContentSearch(ticket)) return;
  ticket.controller = new AbortController();
  try {
    const data = await API.searchSessionContent(ticket.query, ticket.owner, ticket.controller.signal);
    if (!currentSessionContentSearch(ticket)) return;
    ticket.result = data;
  } catch (_) {
    if (!currentSessionContentSearch(ticket)) return;
    ticket.failed = true;
  }
  if (currentSessionContentSearch(ticket)) renderSessions();
}

function renderSessions() {
  const box = $("sessionGroups");
  box.innerHTML = "";
  const kw = state.filter.trim().toLowerCase();
  const ticket = currentSessionContentSearch(state.sessionContentSearch) ? state.sessionContentSearch : null;
  const result = ticket?.result;
  const ids = new Set((result?.sessions || []).map(row => row.session_id));
  const catalogue = new Set(state.sessions.map(row => row.session_id));
  const missing = [...ids].some(id => !catalogue.has(id));
  const complete = result?.complete === true && !missing;
  const archive = currentSessionArchive(state.sessionArchive) ? state.sessionArchive : null;
  const archiveIds = archive?.ids;
  const archiveToggle = $("sessionArchiveToggle");
  if (archiveToggle) {
    archiveToggle.hidden = !archiveIds;
    archiveToggle.classList.toggle("hidden", !archiveIds);
    archiveToggle.textContent = state.sessionArchiveView ? "返回会话列表" : "已归档 (" + (archiveIds?.size || 0) + ")";
    archiveToggle.setAttribute("aria-pressed", String(!!state.sessionArchiveView));
  }
  if (!kw && archive?.failed) {
    const status = document.createElement("div");
    status.className = "sb-group";
    status.setAttribute("role", "status");
    status.textContent = "归档状态暂不可用，显示全部会话";
    box.appendChild(status);
  }
  const list = state.sessions.filter(s => kw || !archiveIds ||
    archiveIds.has(s.session_id) === !!state.sessionArchiveView).filter(s => !kw || ids.has(s.session_id) ||
    (result?.complete !== true && ((s.title || "").toLowerCase().includes(kw) ||
      (s.session_id || "").toLowerCase().includes(kw))));
  if (kw && !complete) {
    const status = document.createElement("div");
    status.className = "sb-group";
    status.setAttribute("role", "status");
    status.textContent = state.filter.trim().length > 128 ? "正文关键词最多128字，仅显示标题匹配"
      : ticket?.failed ? "正文搜索暂不可用，仅显示标题匹配"
      : missing ? "部分匹配会话尚未载入，请重新打开会话列表"
      : result ? "仅显示部分匹配结果"
      : ticket ? "正在搜索正文，暂显示标题匹配"
      : "仅显示标题匹配";
    box.appendChild(status);
  }

  if (!list.length) {
    const p = document.createElement("div");
    p.className = "sb-group";
    p.textContent = kw ? (complete ? "没有匹配的会话" : "暂未找到匹配会话") : (archiveIds && state.sessionArchiveView ? "还没有归档会话" : "还没有会话");
    box.appendChild(p);
    return;
  }

  let group = null;
  list.forEach((s) => {
    const label = groupLabel(s.created_at);
    if (label !== group) {
      group = label;
      const h = document.createElement("div");
      h.className = "sb-group";
      h.textContent = label;
      box.appendChild(h);
    }
    box.appendChild(sessionItem(s));
  });
}

function sessionItem(s) {
  const el = document.createElement("div");
  el.className = "sb-item" + (s.session_id === pref.sessionId ? " active" : "");

  const btn = document.createElement("button");
  btn.className = "title";
  btn.textContent = s.title || "新对话";
  btn.onclick = () => { switchSession(s.session_id); closeSidebar(); };

  const ops = document.createElement("div");
  ops.className = "ops";
  const del = document.createElement("button");
  del.className = "icon-btn";
  del.textContent = "×";
  del.setAttribute("aria-label", "删除会话");
  del.onclick = async (ev) => {
    ev.stopPropagation();
    if (!confirm("删除这个会话？")) return;
    const scope = composerScope();
    if (!sameComposerScope(scope)) return;
    await API.deleteSession(s.session_id);
    if (!sameComposerRoute(scope)) return;
    const deleted = { ...scope, sid: s.session_id };
    composerTextDrafts.delete(composerDraftKey(deleted));
    if (typeof discardAttachmentDraft === "function") discardAttachmentDraft(deleted);
    if (scope.sid === s.session_id) {
      resetMessageScope(); retireComposerRoute(); pref.sessionId = ""; state.messages = [];
      clearPending(); restoreComposerText(composerScope()); markComposerReady(composerScope()); renderMessages();
    }
    await loadSessions();
    closeSidebar();
  };
  const archive = currentSessionArchive(state.sessionArchive) ? state.sessionArchive : null;
  if (archive?.ids) {
    const archived = archive.ids.has(s.session_id);
    if (archived) btn.textContent += " · 已归档";
    const action = document.createElement("button");
    action.type = "button";
    action.className = "icon-btn";
    action.textContent = archived ? "恢复" : "归档";
    action.setAttribute("aria-label", archived ? "恢复会话" : "归档会话");
    action.disabled = !!state.sessionArchiveMutation;
    action.onclick = ev => {
      ev.stopPropagation();
      changeSessionArchive(s.session_id, !archived, archive);
    };
    ops.appendChild(action);
  }
  ops.appendChild(del);

  el.append(btn, ops);
  return el;
}

async function ensureSession(scope = composerScope()) {
  if (!sameComposerRoute(scope) || state.composerCreate) return null;
  if (scope.sid) return scope;
  const creation = { scope };
  state.composerCreate = creation;
  updateSendEnabled();
  try {
    const created = await API.createSession(pref.provider, scope.owner);
    if (state.composerCreate !== creation || !sameComposerRoute(scope)) return null;
    if (!created || typeof created.session_id !== "string" || !created.session_id) throw Error("会话创建未确认");
    // The same unnamed draft now has a server ID. Retire any old picker lease
    // but retain confirmed attachments/text and this exact send reservation.
    if (typeof retireAttachmentOperations === "function") retireAttachmentOperations();
    pref.sessionId = created.session_id;
    messageViewEpoch += 1;
    const current = composerScope();
    state.messages = [];
    state.composerTextRoute = current;
    state.composerReady = current;
    state.composerCreate = null;
    if (typeof migrateAttachmentDraft === "function") migrateAttachmentDraft(scope, current);
    composerTextDrafts.delete(composerDraftKey(scope));
    // List refresh is not part of creation. A later route change cannot retarget
    // this returned scope or consume the unnamed draft in another conversation.
    loadSessions().catch(() => {});
    updateSendEnabled();
    return current;
  } finally {
    if (state.composerCreate === creation) {
      state.composerCreate = null;
      updateSendEnabled();
    }
  }
}

async function switchSession(id) {
  if (!id || state.composerAuthBlocked || pref.userId !== state.me?.user_id) return;
  stashComposerDraft(composerScope());
  resetMessageScope();
  retireComposerRoute();
  pref.sessionId = id;
  const scope = composerScope();
  state.messages = [];
  state.pending = [];
  $("attRow").innerHTML = "";
  restoreComposerText(scope);
  renderMessages();
  renderSessions();
  renderQueueStrip();
  updateSendEnabled();
  try {
    const full = await API.getSession(id, scope.owner);
    if (!sameComposerRoute(scope)) return;
    if (full?.session_id !== id || !Array.isArray(full.messages)) throw Error("会话加载未确认");
    const rows = full.messages.map(m => ({ ...projectCanonicalWebRow(m), trace: m.trace }));
    state.messages = rows;
    rememberHistoryRevision(scope, rows, full);
    await hydrateImageUrls(rows.flatMap(m => m.attachments || []));
    if (!sameComposerRoute(scope) || state.messages !== rows) return;
    markComposerReady(scope);
    renderMessages();
    renderSessions();
    renderQueueStrip();
    syncPersonaChip();
    if (full.historyRevisionRequired && !full.historyRevision)
      showHistoryVersionWarning();
  } catch (e) {
    if (!sameComposerRoute(scope)) return;
    state.composerReady = null;
    updateSendEnabled();
    if (!needsAuth(e)) setStatus("会话加载失败，请重新打开：" + e.message,true);
  }
}

async function newChat() {
  if (state.composerAuthBlocked || state.composerCreate || pref.userId !== state.me?.user_id) return;
  stashComposerDraft(composerScope());
  resetMessageScope();
  retireComposerRoute();
  pref.sessionId = "";
  state.messages = [];
  state.pending = [];
  $("attRow").innerHTML = "";
  const scope = composerScope();
  // Explicit New Chat starts a fresh local slot, as on Android.
  // Preserve named drafts, but never adopt an abandoned unnamed draft into
  // this new server session. A failed create keeps the current editor for retry.
  composerTextDrafts.delete(composerDraftKey(scope));
  discardAttachmentDraft(scope);
  restoreComposerText(scope);
  markComposerReady(scope);
  renderMessages();
  renderSessions();
  renderQueueStrip();
  syncPersonaChip();
  try {
    const created = await ensureSession(scope);
    if (!created || !sameComposerScope(created)) return;
    renderMessages();
    renderSessions();
    renderQueueStrip();
    syncPersonaChip();
    $("input").focus();
  } catch (e) {
    if (sameComposerRoute(scope) && !needsAuth(e))
      setStatus("会话创建失败，草稿已保留：" + e.message,true);
  }
}

/* ---------------- 渲染消息 ---------------- */
function syncTopTitle() {
  const s = state.sessions.find((x) => x.session_id === pref.sessionId);
  $("topTitle").textContent = (s && s.title) || "新对话";
  $("openSidebar")?.setAttribute?.("aria-label", "打开会话列表，当前会话：" + $("topTitle").textContent);
}

// The transcript itself, not its interactive descendants, owns boundary keys.
function handleTranscriptBoundaryKey(e) {
  const host = e.currentTarget;
  if (!host || host.tabIndex !== 0 || e.target !== host || e.defaultPrevented ||
      e.isComposing || e.ctrlKey || e.metaKey || e.altKey || e.shiftKey) return;
  if (e.key !== "Home" && e.key !== "End") return;
  e.preventDefault();
  host.scrollTop = e.key === "Home" ? 0 : host.scrollHeight;
}

function renderMessages(historyRecovery = false, previousRows = null) {
  globalThis.FenverReadAloud?.stop();
  closeMessageMenu();
  if (state.answerCopyDraft && !state.messages.some(m => sameAnswerCopyRow(state.answerCopyDraft, m))) retireAnswerCopyEditor();
  syncTopTitle();          /* 换会话、改名、首条消息之后都从这里过一次，标题不会漏 */
  const host = $("messages");
  // Empty home keeps its original focus order; only a real conversation
  // adds a navigable named transcript to the tab sequence.
  if (state.messages.length) {
    host.setAttribute?.("role", "log");
    host.setAttribute?.("aria-label", "对话记录");
    host.setAttribute?.("tabindex", "0");
  } else {
    host.removeAttribute?.("role");
    host.removeAttribute?.("aria-label");
    host.removeAttribute?.("tabindex");
  }
  // Ordinary stream settlement rebuilds the DOM after authoritative history
  // arrives. Decide from the *current* viewport, not the one at send time.
  // A stable old row also survives height changes or inserts above it.
  const reading = previousRows && host.scrollHeight - host.scrollTop - host.clientHeight >= 120;
  const previousTop = reading ? host.scrollTop : 0;
  let anchor = null;
  if (reading) {
    const viewport = host.getBoundingClientRect();
    for (const row of host.querySelectorAll(".msg[data-index]")) {
      const rect = row.getBoundingClientRect();
      if (rect.bottom <= viewport.top || rect.top >= viewport.bottom) continue;
      const old = previousRows[Number(row.dataset.index)];
      if (old?.message_ref) anchor = {ref:old.message_ref, role:old.role, offset:rect.top-viewport.top};
      break;
    }
  }
  host.parentElement?.classList?.remove("native-home-active", "native-home-expanded");
  if (typeof scheduledChatCards !== "undefined") scheduledChatCards?.reset?.();
  host.innerHTML = "";
  const inner = document.createElement("div");
  inner.className = "messages-inner";
  host.appendChild(inner);

  if (!state.messages.length && !pendingChatRows(composerScope()).length) {
    inner.appendChild(emptyState());
    mountOrphanedAnsweredEditDrafts(inner);
    if (!historyRecovery) { renderSuggestions(true); renderContextRing(); }
    return;
  }
  if (!historyRecovery) renderSuggestions(false);
  state.messages.forEach((m, i) => inner.appendChild(messageNode(m, i)));
  if (typeof scheduledChatCards !== "undefined" && scheduledChatCards)
    void scheduledChatCards.refresh(inner,composerScope(),state.messages);
  mountOrphanedAnsweredEditDrafts(inner);
  renderPendingChatRows(inner);
  if (reading) {
    const index = anchor ? state.messages.findIndex(m=>m.message_ref===anchor.ref && m.role===anchor.role) : -1;
    const row = index >= 0 ? inner.querySelector(`.msg[data-index="${index}"]`) : null;
    if (row) {
      host.scrollTop += row.getBoundingClientRect().top - host.getBoundingClientRect().top - anchor.offset;
    } else host.scrollTop = previousTop;
  } else host.scrollTop = host.scrollHeight;
  if (!historyRecovery) renderContextRing();   // Explicit history reload must not auto-compact or invoke a model.
}

function emptyState() {
  const el = document.createElement("div");
  el.className = "empty-state";
  const img = document.createElement("img");
  img.src = "icon.png"; img.alt = "";
  const h = document.createElement("h2");
  h.textContent = "今天，想推进哪件事？";
  const sub = document.createElement("p");
  sub.textContent = "开始一段对话";
  // 这里原先有一段"支持 Markdown…模型在设置里怎么挑"的说明：界面不教人怎么用，
  // 而且它指的那一页名已经变了。要读说明去 docs/用户手册.md。
  el.append(img, h, sub);
  if (globalThis.FenverHomeDeck?.mount) {
    const scope = composerScope();
    const current = () => sameComposerScope(scope) && !state.messages.length &&
      !pendingChatRows(scope).length && !state.streaming;
    globalThis.FenverHomeDeck.mount(el, h, sub, $("messages"), scope, current, text => {
      const input = $("input");
      if (!current() || state.composerPreparing || input.value.length || state.pending.length ||
          replyDraft || !attachmentDraftReady(scope) || attachmentOperationsBusy() || !requireConfirmedHistory()) return false;
      input.value = text;
      input.dispatchEvent(new Event("input", { bubbles: true }));
      input.focus();
      input.setSelectionRange(text.length, text.length);
      return true;
    });
  }
  return el;
}

// Local curated prompts: no history, account traits, model or network reads.
const HOME_PROMPT_GROUPS = [
  ["帮我想一个有趣的周末小项目", "设计一道简单但有创意的晚餐", "帮我把一段文字改得更自然", "给我一个值得思考的问题"],
  ["一起策划一次城市散步", "帮我想几个短篇故事开头", "怎样把一个旧物件改造成礼物？", "推荐一个今天可以练习的技能"],
  ["帮我制定一个轻松的学习计划", "设计一场不花钱的周末活动", "帮我想一个有趣的视频主题", "有什么好玩的探索性小实验？"],
  ["帮我整理一个实用的旅行清单", "给我一些布置房间的灵感", "怎样写一条简洁有礼貌的消息？", "一起制定一个读书计划"],
];
const TURN_PROMPT_GROUPS = [
  [["代码","编程","函数","报错","接口","python","kotlin","debug","code"],
    ["有哪些边界情况？","怎么验证这个方案？","解释一下关键逻辑","能补个测试示例吗？","还有更简洁的写法吗？"]],
  [["区别","比较","对比","怎么选","优缺点","comparison","versus"],
    ["关键差异是什么？","结合我的情况怎么选？","列一下优缺点","还有哪些因素要考虑？","给个具体建议"]],
  [["文案","措辞","邮件","请假","消息","润色","写作","draft","email"],
    ["再给一个版本","换个更自然的表达","再简洁一些","更正式一点怎么写？","有哪些措辞需要注意？"]],
  [["计划","阶段","项目","任务","进度","步骤","时间表","plan","project"],
    ["先做哪一步？","按优先级排一下","有哪些可能的阻塞？","每一步需要多久？","给一个检查清单"]],
  [["学习","复习","考试","知识点","公式","练习","study","lesson"],
    ["举个例子","出一道练习题","怎么记住这个知识点？","总结三个重点","哪里最容易出错？"]],
  [["晚饭","晚餐","吃什么","早餐","午饭","菜谱","菜单","食材","做饭","烹饪","meal","dinner","recipe"],
    ["列一份食材购物清单","哪些菜可以提前准备？","换成省时的快手做法","怎么安排烹饪顺序？","换个更省预算的搭配"]],
  [["为什么","什么意思","原理","解释","如何","是什么","explain","why"],
    ["用简单的话解释一下","举个具体例子","总结一下重点","还有什么例外？","能画个思路框架吗？"]],
];
const GENERAL_TURN_PROMPTS = ["继续展开说说","举个具体例子","给一个下一步建议","总结一下重点","还有什么要注意的？"];
let homeSuggestionLease = null, lastHomeGroup = -1, completedSuggestionTurn = null;
let suggestionRenderKey = "", lastTurnPromptSet = "", lastTurnOwner = "", suggestionPreferenceScope = null;
const suggestionModelDisabledInTab = new Set();
function suggestionRouteKey(scope) {
  return JSON.stringify([scope.origin,scope.owner,scope.sid,scope.epoch,scope.authGen]);
}
function suggestionPreferenceKey(scope) {
  return "fenver-follow-up-model:" + JSON.stringify([scope.origin,scope.owner]);
}
function suggestionModelEnabled(scope) {
  if (!scope?.owner || !sameComposerRoute(scope)) return false;
  const key = suggestionPreferenceKey(scope);
  if (suggestionModelDisabledInTab.has(key)) return false;
  try { return localStorage.getItem(key) === "1"; }
  catch (_) { return false; }
}
function syncSuggestionPreference() {
  const input = $("followUpModelEnabled");
  if (!input) return;
  const scope = composerScope();
  input.disabled = !sameComposerScope(scope);
  suggestionPreferenceScope = input.disabled ? null : scope;
  input.checked = suggestionModelEnabled(scope);
}
function changeSuggestionPreference(input) {
  const scope = suggestionPreferenceScope;
  if (!scope || !sameComposerScope(scope)) { syncSuggestionPreference(); return; }
  const key = suggestionPreferenceKey(scope);
  if (!input.checked) suggestionModelDisabledInTab.add(key);
  try {
    localStorage.setItem(key, input.checked ? "1" : "0");
    if (input.checked) suggestionModelDisabledInTab.delete(key);
  } catch (_) { input.checked = false; suggestionModelDisabledInTab.add(key); }
  if (!input.checked && completedSuggestionTurn?.scope &&
      suggestionRouteKey(completedSuggestionTurn.scope) === suggestionRouteKey(scope)) {
    completedSuggestionTurn.controller?.abort();
    completedSuggestionTurn.model = [];
  }
  refreshSuggestions();
}
function suggestionsAllowed(scope) {
  return sameComposerScope(scope) && document.visibilityState === "visible" &&
    !state.streaming && !state.composerPreparing && !state.regeneration && !state.pendingDispatch &&
    !hasUnsafeHistory() && !$("input").value && !state.pending.length && !replyDraft &&
    !attachmentOperationsBusy() && !pendingChatRows(scope).length &&
    $("settings").classList.contains("hidden");
}
function localHomePrompts(scope) {
  const key = suggestionRouteKey(scope);
  if (homeSuggestionLease?.key !== key) {
    let group = Math.floor(Math.random()*HOME_PROMPT_GROUPS.length);
    if (group === lastHomeGroup) group = (group+1)%HOME_PROMPT_GROUPS.length;
    homeSuggestionLease = {key,prompts:HOME_PROMPT_GROUPS[group]};
    lastHomeGroup = group;
  }
  return homeSuggestionLease.prompts;
}
function localTurnPrompts(user, answer, ref) {
  const u = user.slice(0,800).toLowerCase(), a = answer.slice(0,800).toLowerCase();
  let best = 0, choices = GENERAL_TURN_PROMPTS;
  for (const [terms, prompts] of TURN_PROMPT_GROUPS) {
    const score = terms.reduce((n,t) => n+(u.includes(t)?3:0)+(a.includes(t)?1:0),0);
    if (score > best) {best=score;choices=prompts;}
  }
  let seed = Array.from(ref).reduce((n,c)=>(n+c.charCodeAt(0))%choices.length,0);
  const choose = () => [0,1,2].map(i=>choices[(seed+i)%choices.length]);
  let prompts = choose();
  if (JSON.stringify(prompts) === lastTurnPromptSet) { seed=(seed+1)%choices.length; prompts=choose(); }
  lastTurnPromptSet=JSON.stringify(prompts);
  return prompts;
}
function safeModelSuggestions(reply) {
  if (reply?.source !== "model" || !Array.isArray(reply.suggestions) || reply.suggestions.length > 3) return [];
  return [...new Set(reply.suggestions.filter(v=>typeof v==="string")
    .map(v=>v.trim()).filter(v=>v.length>=2 && v.length<=60 && /[?？]$/.test(v) &&
      !/[\x00-\x1f\x7f\u202a-\u202e\u2066-\u2069<>\\\x60]|https?:\/\/|www\.|@|密码|口令|密钥|验证码|\d{5,}|\b(?:api[_ -]?key|password|bearer|token|secret|curl|wget|sudo|rm|cmd|powershell|bash)\b/i.test(v)))];
}
function currentSuggestionTurn(scope) {
  const turn = completedSuggestionTurn, rows = state.messages;
  if (!turn || suggestionRouteKey(turn.scope) !== suggestionRouteKey(scope) ||
      !sameComposerScope(turn.scope) || rows.length<2 ||
      confirmedHistoryRevision(scope,rows)!==turn.revision) return null;
  const answer=rows[rows.length-1], user=rows[rows.length-2];
  return answer.message_ref===turn.ref && answer.message_id===turn.id &&
    user.message_ref===turn.userRef && answer.role==="assistant" && user.role==="user" &&
    !isServerEvent(answer) && !isServerEvent(user) ? turn : null;
}
function requestModelSuggestionOnce(turn) {
  if (turn.attempted || !suggestionsAllowed(turn.scope) || !suggestionModelEnabled(turn.scope)) return;
  turn.attempted = true;
  const controller = new AbortController(); turn.controller=controller;
  const request={session_id:turn.scope.sid,message_ref:turn.ref,base_revision:turn.revision,
    local_hour:new Date().getHours()};
  // No auth healing, fallback or second paid attempt. Drop a late result.
  API.followUpSuggestions(request,turn.scope.owner,controller.signal).then(reply=>{
    if (controller.signal.aborted || currentSuggestionTurn(turn.scope)!==turn ||
        !suggestionsAllowed(turn.scope) || !suggestionModelEnabled(turn.scope)) return;
    turn.model=safeModelSuggestions(reply); refreshSuggestions();
  }).catch(()=>{}).finally(()=>{ if(turn.controller===controller) turn.controller=null; });
}
function recordCompletedSuggestionTurn(scope,messageId,userRef) {
  if (completedSuggestionTurn?.id===messageId && completedSuggestionTurn.userRef===userRef &&
      currentSuggestionTurn(scope)===completedSuggestionTurn) { refreshSuggestions(); return; }
  if (completedSuggestionTurn) completedSuggestionTurn.controller?.abort();
  completedSuggestionTurn = null;
  if (!sameComposerScope(scope) || document.visibilityState!=="visible" || !scope.sid ||
      typeof messageId!=="string" || !messageId || hasUnsafeHistory()) return;
  const rows=state.messages, revision=confirmedHistoryRevision(scope,rows);
  if (!revision || rows.length<2) return;
  const answer=rows[rows.length-1], user=rows[rows.length-2];
  if (answer.role!=="assistant" || user.role!=="user" || answer.message_id!==messageId ||
      !answer.message_ref || !userRef || user.message_ref!==userRef || !answer.content?.trim() || !user.content?.trim() ||
      rows.slice(-4).some(m=>isServerEvent(m) || m.transient || m.reply_to || m.attachments?.length || m.memory_ids?.length ||
        typeof m.content!=="string" || m.content.includes("[附件]"))) return;
  const ownerKey = JSON.stringify([scope.origin,scope.owner,scope.authGen]);
  if (lastTurnOwner!==ownerKey) { lastTurnPromptSet=""; lastTurnOwner=ownerKey; }
  completedSuggestionTurn={scope,revision,ref:answer.message_ref,id:messageId,userRef:user.message_ref,
    local:localTurnPrompts(user.content,answer.content,answer.message_ref),model:[],attempted:false,controller:null};
  refreshSuggestions();
}
function refreshSuggestions() {
  renderSuggestions(state.messages.length===0 && !pendingChatRows(composerScope()).length);
}
function renderSuggestions(show) {
  const box = $("suggestions"), scope=composerScope();
  if (completedSuggestionTurn && suggestionRouteKey(completedSuggestionTurn.scope)!==suggestionRouteKey(scope)) {
    completedSuggestionTurn.controller?.abort(); completedSuggestionTurn=null;
  }
  let turn=null, prompts=[];
  if (suggestionsAllowed(scope)) {
    if (show && !state.messages.length) prompts=localHomePrompts(scope).slice(0,3);
    else {
      turn=currentSuggestionTurn(scope);
      if (turn) prompts=(suggestionModelEnabled(scope) && turn.model.length ? turn.model : turn.local);
    }
  }
  const key=JSON.stringify([suggestionRouteKey(scope),show,turn?.ref, prompts]);
  if (key !== suggestionRenderKey) {
    suggestionRenderKey=key; box.innerHTML="";
    prompts.forEach(text=>{
      const b=document.createElement("button");
      b.type="button"; b.textContent=text;
      // Blurring an empty editor collapses the composer and moves the button
      // before mouseup. Keep focus until click, which alone applies the draft.
      b.onmousedown=e=>{
        if (e.button===0 && document.activeElement===$("input")) e.preventDefault();
      };
      b.onclick=()=>{
        if (b.isConnected === false || !suggestionsAllowed(scope) || (show ? state.messages.length!==0 :
            currentSuggestionTurn(scope)!==turn)) return;
        const el=$("input");
        el.value = text;
        el.dispatchEvent(new Event("input", { bubbles: true }));
        el.focus();
        el.setSelectionRange(text.length, text.length);
      };
      box.appendChild(b);
    });
  }
  if (turn) requestModelSuggestionOnce(turn);
  if (typeof refreshComposerPrediction === "function") refreshComposerPrediction();
}

// While typing, suggest only an appendable suffix from local, authored prompts.
// The current completed turn's local suggestions may rank first, never the raw
// history or a model/network call; an unconfirmed turn cannot influence this UI.
const COMPOSER_COMPLETION_PRESETS = [
  "帮我整理一下重点", "帮我制定一个清晰的计划", "帮我把这段文字改得更自然",
  "帮我列一份检查清单", "帮我写一条简洁有礼貌的消息", "帮我想几个新点子",
  "请用简单的话解释一下", "请给我一个具体的例子", "请帮我分析一下优缺点",
  "继续展开说说", "还有哪些需要注意的地方？", "能不能换一种更简单的方式？",
  "怎么验证这个方案？", "接下来应该先做什么？",
  "Could you give me an example?", "Please explain in simpler terms",
  "Help me make a plan", "Help me summarize the key points",
];
let composerPrediction = null, composerPredictionDismissed = null;
let composerPredictionComposing = false, composerPredictionPointer = null;
let composerPredictionTouch = null;
function computeComposerPrediction() {
  const input = $("input"), button = $("composerCompletion");
  if (!input || !button || input.disabled || input.readOnly ||
      (document.activeElement !== input && document.activeElement !== button) ||
      composerPredictionComposing || document.visibilityState !== "visible") return null;
  const prefix = input.value;
  if (prefix.length > 64 || Array.from(prefix).length < 2 || !prefix.trim() ||
      /^[\s]/.test(prefix) || /[\x00-\x1f\x7f\u202a-\u202e\u2066-\u2069]/.test(prefix) ||
      input.selectionStart !== prefix.length || input.selectionEnd !== prefix.length) return null;
  const scope = composerScope(), key = suggestionRouteKey(scope);
  if (!sameComposerScope(scope) || !attachmentDraftReady(scope) || state.streaming ||
      (typeof Layers !== "undefined" && Layers.depth() > 0) ||
      (typeof openMessageMenu !== "undefined" && openMessageMenu) ||
      state.composerPreparing || state.regeneration || state.pendingDispatch || hasUnsafeHistory() ||
      state.pending.length || replyDraft || attachmentOperationsBusy() || pendingChatRows(scope).length ||
      ["settings","attachMenu","modelMenu"].some(id=>!$(id)?.classList.contains("hidden"))) return null;
  if (composerPredictionDismissed?.key === key && composerPredictionDismissed.prefix === prefix) return null;
  const folded = prefix.toLowerCase();
  // English case folding is only for matching; acceptance always preserves
  // the user's original bytes by appending the suffix (no selection replace).
  const isLongerMatch = phrase => typeof phrase === "string" && phrase.length > prefix.length &&
    phrase.toLowerCase().startsWith(folded);
  const presets = state.messages.length
    ? [...GENERAL_TURN_PROMPTS,...COMPOSER_COMPLETION_PRESETS]
    : [...HOME_PROMPT_GROUPS.flat(),...COMPOSER_COMPLETION_PRESETS];
  // Only inspect the scoped local follow-ups if a potential match exists;
  // avoid repeatedly checking the entire durable history on unrelated input.
  const cached = completedSuggestionTurn;
  const local = cached?.local?.some(isLongerMatch) && currentSuggestionTurn(scope) === cached
    ? cached.local : [];
  const candidates = [...local,...presets];
  if (candidates.some(text=>text.toLowerCase() === folded)) return null;
  const match = candidates.find(isLongerMatch);
  return match ? {scope,key,prefix,suffix:match.slice(prefix.length),turn:local.includes(match) ? cached : null} : null;
}
function setComposerPredictionDescription(input, shown) {
  if (!input) return;
  const before = (input.getAttribute?.("aria-describedby") || "").split(/\s+/).filter(Boolean);
  const after = before.filter(id=>id !== "composerCompletion");
  if (shown) after.push("composerCompletion");
  if (before.join(" ") === after.join(" ")) return;
  if (after.length) input.setAttribute?.("aria-describedby",after.join(" "));
  else input.removeAttribute?.("aria-describedby");
}
function hideComposerPrediction() {
  composerPrediction = null;
  composerPredictionPointer = null;
  composerPredictionTouch = null;
  const button = $("composerCompletion");
  if (button && !button.hidden) {
    button.hidden = true;
    $("composerCompletionTail").textContent = "";
    button.removeAttribute("aria-label");
  }
  setComposerPredictionDescription($("input"),false);
}
function resetComposerPrediction() {
  composerPredictionDismissed = null;
  hideComposerPrediction();
}
function refreshComposerPrediction() {
  const input = $("input"), button = $("composerCompletion");
  if (!input || !button) return;
  if (composerPredictionDismissed &&
      (composerPredictionDismissed.prefix !== input.value ||
       composerPredictionDismissed.key !== suggestionRouteKey(composerScope())))
    composerPredictionDismissed = null;
  const next = computeComposerPrediction();
  if (!next) { hideComposerPrediction(); return; }
  if (composerPrediction && next.key === composerPrediction.key &&
      next.prefix === composerPrediction.prefix && next.suffix === composerPrediction.suffix &&
      next.turn === composerPrediction.turn && !button.hidden) return;
  composerPrediction = next;
  composerPredictionPointer = null;
  composerPredictionTouch = null;
  $("composerCompletionTail").textContent = next.suffix;
  const touch = window.matchMedia?.("(pointer: coarse), (hover: none)")?.matches;
  button.setAttribute("aria-label","补全为：" + next.prefix + next.suffix +
    (touch ? "，点击接受" : "，按 Tab 或点击接受"));
  button.hidden = false;
  setComposerPredictionDescription(input,true);
}
function visibleComposerPrediction() {
  const button = $("composerCompletion");
  if (!composerPrediction || !button?.isConnected || button.hidden ||
      !button.getClientRects().length || getComputedStyle(button).visibility !== "visible") return false;
  const rect = button.getBoundingClientRect(), vv = window.visualViewport;
  const left = vv?.offsetLeft ?? 0, top = vv?.offsetTop ?? 0;
  return rect.width > 0 && rect.height > 0 && rect.bottom > top && rect.right > left &&
    rect.top < top + (vv?.height ?? window.innerHeight) && rect.left < left + (vv?.width ?? window.innerWidth);
}
function acceptComposerPrediction(lease) {
  if (!lease || lease !== composerPrediction || !visibleComposerPrediction()) return false;
  const next = computeComposerPrediction();
  if (!next || !sameComposerScope(lease.scope) || next.key !== lease.key ||
      next.prefix !== lease.prefix || next.suffix !== lease.suffix || next.turn !== lease.turn) {
    hideComposerPrediction(); return false;
  }
  const input = $("input");
  // Insert the suffix only. No send, transport, draft overwrite or synthetic
  // submit action. Preserve the native editor and its normal input observers.
  hideComposerPrediction();
  input.focus({preventScroll:true});
  const refocused = computeComposerPrediction();
  if (!refocused || refocused.key !== lease.key || refocused.prefix !== lease.prefix ||
      refocused.suffix !== lease.suffix || refocused.turn !== lease.turn) { hideComposerPrediction(); return false; }
  const end = input.value.length;
  input.setRangeText(lease.suffix,end,end,"end");
  input.dispatchEvent(new Event("input",{bubbles:true}));
  return true;
}
function handleComposerPredictionKey(e) {
  if (e.isComposing || e.keyCode === 229 || composerPredictionComposing ||
      e.altKey || e.ctrlKey || e.metaKey || !visibleComposerPrediction()) return false;
  if (e.key === "Tab" && !e.shiftKey) {
    if (!acceptComposerPrediction(composerPrediction)) return false;
  } else if (e.key === "Escape") {
    const next = computeComposerPrediction();
    if (!next || next.key !== composerPrediction.key || next.prefix !== composerPrediction.prefix ||
        next.suffix !== composerPrediction.suffix || next.turn !== composerPrediction.turn) { hideComposerPrediction(); return false; }
    composerPredictionDismissed = {key:next.key,prefix:next.prefix};
    // Restore the editor before hiding a keyboard-focused completion.
    if (document.activeElement === $("composerCompletion")) $("input").focus({preventScroll:true});
    hideComposerPrediction();
  } else return false;
  e.preventDefault();
  e.stopPropagation();
  return true;
}

function bindComposerPredictionActivation(completion) {
  completion.addEventListener("pointerdown",e=>{
    if (e.pointerType === "touch" || e.button !== 0 || !visibleComposerPrediction()) return;
    // Pointer admission captures the visible proposal. A route/draft switch
    // between press and click invalidates this lease.
    composerPredictionPointer = composerPrediction;
    e.preventDefault();
  });
  completion.addEventListener("pointercancel",()=>{ composerPredictionPointer = null; });
  completion.addEventListener("click",e=>{
    const lease = e.detail > 0 ? composerPredictionPointer : composerPrediction;
    composerPredictionPointer = null;
    acceptComposerPrediction(lease);
  });
  // Touch must not depend on a compatibility mouse click after pointerdown:
  // WebKit may omit that click or focus the button and blur the editor first.
  // Cancel the native activation only on this explicit action. Accept once,
  // on release over it, while the same visible draft/scope is still valid.
  const moved = (gesture,touch) =>
    Math.hypot(gesture.x-touch.clientX,gesture.y-touch.clientY) > 12;
  completion.addEventListener("touchstart",e=>{
    composerPredictionTouch = null;
    composerPredictionPointer = null;
    if (!e.cancelable || e.touches.length !== 1 || e.changedTouches.length !== 1 ||
        !visibleComposerPrediction()) return;
    const touch = e.changedTouches[0];
    composerPredictionTouch = {lease:composerPrediction,id:touch.identifier,x:touch.clientX,y:touch.clientY};
    e.preventDefault();
  },{passive:false});
  completion.addEventListener("touchmove",e=>{
    const gesture = composerPredictionTouch;
    if (!gesture) return;
    const touch = Array.from(e.touches).find(t=>t.identifier === gesture.id);
    if (e.touches.length !== 1 || !touch || moved(gesture,touch)) composerPredictionTouch = null;
  },{passive:true});
  completion.addEventListener("touchcancel",()=>{ composerPredictionTouch = null; });
  completion.addEventListener("touchend",e=>{
    const gesture = composerPredictionTouch;
    composerPredictionTouch = null;
    if (!gesture || !e.cancelable || e.touches.length !== 0 || e.changedTouches.length !== 1) return;
    const touch = e.changedTouches[0];
    if (touch.identifier !== gesture.id || moved(gesture,touch) ||
        !completion.contains(document.elementFromPoint(touch.clientX,touch.clientY))) return;
    e.preventDefault();
    acceptComposerPrediction(gesture.lease);
  },{passive:false});
}

/* ---------- v0.31 审批确认卡片 ----------
 * 服务端在流中发 approval_request 帧 → 客户端画一张确认卡片（标题 + 正文 + 允许/拒绝）。
 * 文案与原生 ApprovalCard 逐字一致（契约测试钉死）：
 *   标题：「执行代码确认」
 *   正文：plan_summary（服务端已生成，形如「执行一段 python 代码：…」）
 *   按钮：「允许」/「拒绝」
 * 三条出路：
 *   ① 允许 → POST /v1/approval/confirm {decision:"allow"} → 卡片置灰
 *   ② 拒绝 → POST /v1/approval/confirm {decision:"reject"} → 卡片置灰，本轮该工具熔断
 *   ③ 超时/断线 → 票据 60s 后作废，卡片自动置灰（不重复弹）
 * 票据一次性消费：POST 返回 404 = 票据已失效（超时/已消费/跨属主），卡片置灰。 */

// 双端契约文案常量（与 backend/app/core/approval.py 的 APPROVAL_TITLE 等逐字对齐）
const APPROVAL_TITLE = "执行代码确认";
const APPROVAL_ALLOW_TEXT = "允许";
const APPROVAL_REJECT_TEXT = "拒绝";

/** 把审批卡片画进这条消息。holder._approval 有数据才显示，否则隐藏。 */
function paintApproval(node, holder) {
  const card = node && node.querySelector ? node.querySelector(".msg-approval") : null;
  if (!card) return;
  const ap = holder._approval;
  if (!ap) { card.classList.add("hidden"); return; }
  card.classList.remove("hidden");
  const head = card.querySelector(".approval-head");
  if (head) head.textContent = APPROVAL_TITLE;
  const summary = card.querySelector(".approval-summary");
  if (summary) summary.textContent = String(ap.plan_summary || "");
  const allowBtn = card.querySelector(".approval-allow");
  const rejectBtn = card.querySelector(".approval-reject");
  if (allowBtn) allowBtn.textContent = APPROVAL_ALLOW_TEXT;
  if (rejectBtn) rejectBtn.textContent = APPROVAL_REJECT_TEXT;
  // 已决态（已允许/已拒绝/已超时）→ 按钮灰掉
  card.classList.toggle("resolved", !!ap.resolved);
  // 按钮事件只绑一次（_approvalBound 标记）
  if (!card._approvalBound && !ap.resolved) {
    card._approvalBound = true;
    if (allowBtn) allowBtn.onclick = () => confirmApproval(holder, node, "allow");
    if (rejectBtn) rejectBtn.onclick = () => confirmApproval(holder, node, "reject");
  }
}

/** 用户点了允许或拒绝：POST 到服务端消费票据。 */
async function confirmApproval(holder, node, decision) {
  const ap = holder._approval;
  if (!ap || ap.resolved) return;
  try {
    await API.confirmApproval(ap.ticket_id, decision);
  } catch (e) {
    // 404 = 票据已失效（超时/已消费）；其他错误也不该杀流
    if (e.status !== 404) NetMinder.note(e);
  }
  ap.resolved = true;
  ap.decision = decision;
  paintApproval(node, holder);
}

/** 审批票据超时处理：60s 后自动置灰卡片（不重复弹）。 */
function startApprovalExpiry(holder, node) {
  const ap = holder._approval;
  if (!ap || ap.resolved) return;
  const remaining = (ap.expires_at * 1000) - Date.now();
  if (remaining <= 0) {
    ap.resolved = true;
    paintApproval(node, holder);
    return;
  }
  // 存 timer id 在 holder 上，renderMessages 重建时清掉
  if (holder._approvalTimer) clearTimeout(holder._approvalTimer);
  holder._approvalTimer = setTimeout(() => {
    if (!ap.resolved) {
      ap.resolved = true;
      paintApproval(node, holder);
    }
  }, remaining);
}

// 消息工具只打开一条。绑定原消息对象而非只记数组下标，避免切会话后旧节点操作新消息。
const MESSAGE_REACTIONS = ["❤️","👍","👎","‼️","😂","✅"];
const REACTION_NAMES = ["喜欢","赞同","不赞同","强调","好笑","完成"];
let openMessageMenu = null;
let replyDraft = null;
const pendingReactions = new Set();
const pendingModelFeedback = new Set();
let messageViewEpoch = 0;
// Confirmed input belongs to exactly one owner, origin and selected session.
// Text buckets live in this tab only; explicit auth transition discards them.
const composerTextDrafts = new Map();
function composerScope() {
  return { ...messageScope(), origin: location.origin, authGen:state.composerAuthGeneration || 0 };
}
function sameComposerRoute(scope) {
  return !!scope && !!scope.owner && scope.owner === state.me?.user_id &&
    scope.origin === location.origin && scope.authGen === (state.composerAuthGeneration || 0) &&
    sameMessageScope(scope);
}
function sameComposerScope(scope) {
  return sameComposerRoute(scope) && !state.composerAuthBlocked && !state.switching &&
    !state.composerCreate && !!state.composerReady &&
    sameMessageScope(state.composerReady) && state.composerReady.origin === scope.origin &&
    state.composerReady.authGen === scope.authGen;
}
function composerDraftKey(scope) { return JSON.stringify([scope.origin, scope.owner, scope.sid]); }
function stashComposerDraft(scope) {
  if (!sameComposerRoute(scope)) return;
  // The localStorage session pointer may have changed in another tab before
  // its storage event reaches us. Use the actual displayed editor route,
  // never relabel visible text or attachments under that newer pointer.
  const visible = state.composerTextRoute || state.composerReady;
  if (visible && visible.owner === scope.owner && visible.origin === scope.origin &&
      visible.authGen === scope.authGen && visible.epoch === scope.epoch) {
    const text = $("input").value;
    if (text) composerTextDrafts.set(composerDraftKey(visible), text);
    else composerTextDrafts.delete(composerDraftKey(visible));
    if (typeof stashAttachmentDraft === "function") stashAttachmentDraft(visible);
    else clearPending();
  } else clearPending();
  state.composerTextRoute = null;
}
function restoreComposerText(scope) {
  if (!sameComposerRoute(scope)) return;
  $("input").value = composerTextDrafts.get(composerDraftKey(scope)) || "";
  composerTextDrafts.delete(composerDraftKey(scope));
  state.composerTextRoute = scope;
  autosize($("input"));
}
function onComposerStorageChanged(e) {
  if ((e.key === CURRENT_KEY || e.key === ID_KEY) && pref.userId !== state.me?.user_id)
    globalThis.profileAvatar?.reset();
  if (e.key !== ID_KEY && e.key !== CURRENT_KEY) return;
  if (typeof resetMemoryView === "function") resetMemoryView();
  const ready = state.composerTextRoute || state.composerReady;
  if (!ready || sameComposerRoute(ready)) return;
  invalidateComposerAuth();
  state.messages = [];
  renderMessages();
  setStatus("账号或会话在另一标签页变更，请重新打开页面。",true);
}
function markComposerReady(scope) {
  if (!sameComposerRoute(scope) ||
      (state.composerTextRoute && !sameComposerRoute(state.composerTextRoute))) return false;
  state.composerTextRoute = scope;
  state.composerReady = scope;
  if (sameComposerScope(scope) && typeof restoreAttachmentDraft === "function")
    restoreAttachmentDraft(scope);
  updateSendEnabled();
  return true;
}
function retireComposerRoute() {
  if (typeof resetComposerPrediction === "function") resetComposerPrediction();
  if (typeof cancelIdleEventPoll === "function") cancelIdleEventPoll();
  if (typeof retireAttachmentOperations === "function") retireAttachmentOperations();
  if (typeof retireVoiceOperations === "function") retireVoiceOperations();
  state.pendingDispatch = null;
  state.composerReady = null;
  state.composerCreate = null;
  state.composerPreparing = null;
  // Detach the old local reader; never issue cancellation or replay its paid turn.
  // Backend producer remains independent of this browser's reader.
  if (state.controller) state.controller.abort();
  state.controller = null;
  state.streaming = false;
  $("messages")?.setAttribute?.("aria-busy", String(state.streaming));
  state.currentRunId = null;
  $("stopBtn").classList.add("hidden");
  $("sendBtn").classList.remove("hidden");
}
function invalidateComposerAuth() {
  if (typeof retireSessionContentSearch === "function") retireSessionContentSearch(true);
  if (typeof retireSessionArchive === "function") retireSessionArchive();
  if (typeof personalUsagePage !== "undefined") personalUsagePage?.reset();
  if (typeof resetMemoryView === "function") resetMemoryView();
  globalThis.FenverHomeDeck?.reset();
  globalThis.profileAvatar?.reset();
  state.composerAuthBlocked = true;
  state.composerAuthGeneration = (state.composerAuthGeneration || 0) + 1;
  resetMessageScope();
  retireComposerRoute();
  composerTextDrafts.clear();
  state.composerTextRoute = null;
  if (typeof clearAttachmentDrafts === "function") clearAttachmentDrafts();
  else clearPending();
  $("input").value = "";
  autosize($("input"));
  updateSendEnabled();
}
let historyWriteReceipt = null;
function showHistoryVersionWarning() {
  state.historyVersionWarning = "未能确认历史版本，暂时无法编辑或删除消息。请重新打开会话，若仍无效请刷新页面。";
  setStatus(state.historyVersionWarning, true);
}
const answeredEditDrafts = new Map(); // in-memory drafts, keyed by owner/session/message
// The token belongs to this exact owner/session/view and visible history, never just the session id.
function historyWriteSignature(list) {
  return JSON.stringify(list.map(m => [m.role,m.content,m.message_id,m.message_ref,m.memory_ids,m.model,m.trace,m.transient,
    m.task_result_id,m.automation_id,m.automation_event_id,m.reply_to,m.attachments?.length]));
}
function rememberHistoryRevision(scope, snapshot, full) {
  if (!sameMessageScope(scope) || snapshot !== state.messages) return;
  historyWriteReceipt = /^[0-9a-f]{64}$/.test(full?.historyRevision || "") && Array.isArray(full?.messages)
    ? { scope, snapshot, signature: historyWriteSignature(snapshot), revision: full.historyRevision,
        retryIndex: full.regenerationStream === true && full.session_id === scope.sid && scope.owner
          ? unansweredTextIndex(full.messages, snapshot) : -1 } : null;
  if (historyWriteReceipt && typeof bindIdleEventBaseline === "function") bindIdleEventBaseline(historyWriteReceipt,full);
  renderHistoryConflictRecovery();
  if (historyWriteReceipt && (full.answerReplacementStream === true || full.userEditStream === true ||
      full.currentChatStream === true) &&
      full.session_id === scope.sid && scope.owner && canonicalPairRows(full.messages, snapshot)) {
    const receipt = historyWriteReceipt;
    receipt.replacementRows = JSON.parse(JSON.stringify(full.messages));
    receipt.replacementSignature = answerReplacementSignature(snapshot);
    if (full.answerReplacementStream === true) void rememberAnswerReplacementEligibility(receipt);
    if (full.userEditStream === true) void rememberAnswerReplacementEligibility(receipt, true);
    if (full.currentChatStream === true) {
      void rememberAnswerReplacementEligibility(receipt, false, true);
      void rememberAnswerReplacementEligibility(receipt, true, true);
    }
  }
}
// Deterministic comparison of complete public server rows, not adjacency or
// content matching. A concurrent change to a task, reaction or earlier row
// invalidates readback rather than silently dropping it.
function canonicalRowString(value) {
  if (Array.isArray(value)) return "[" + value.map(canonicalRowString).join(",") + "]";
  if (value && typeof value === "object") return "{" + Object.keys(value).sort()
    .map(k=>JSON.stringify(k)+":"+canonicalRowString(value[k])).join(",") + "}";
  return JSON.stringify(value);
}
function answerReplacementSignature(snapshot) {
  return historyWriteSignature(snapshot) + canonicalRowString(snapshot.map(m=>
    [m.reaction,m.created_at,m.reply_pending,m.ref_unverified,m.feedback]));
}
function canonicalPairRows(rows, snapshot) {
  if (rows.length !== snapshot.length || hasUnsafeHistory(snapshot)) return false;
  const refs = new Set();
  for (const [i,row] of rows.entries()) {
    const m = snapshot[i];
    if (!row || !m || m.transient || typeof row.message_ref !== "string" || !row.message_ref ||
        refs.has(row.message_ref) || row.message_ref !== m.message_ref ||
        row.message_id !== m.message_id || row.role !== m.role || row.content !== m.content ||
        typeof row.content !== "string") return false;
    refs.add(row.message_ref);
  }
  return true;
}
// A background GET may append server-owned results, never replace the transcript.
// The raw canonical prefix is ephemeral, bound to the last proven history receipt.
const IDLE_EVENT_POLL_MS = 12000, IDLE_EVENT_TIMEOUT_MS = 6000, IDLE_EVENT_MAX_ROWS = 500;
let idleEventFlight = null, idleEventTimer = null, idleEventStarted = false, idleEventPageActive = true;

function activeIdleHistoryConflict() {
  const receipt = historyWriteReceipt;
  return !!(receipt?.idleConflict && receipt.idleConflictScope &&
      sameComposerRoute(receipt.idleConflictScope));
}
function renderHistoryConflictRecovery() {
  // The element is optional for older cached shell/test fixtures.
  if (typeof $ !== "function") return;
  const button = $("historyConflictRecovery");
  if (!button?.classList?.toggle || typeof button.setAttribute !== "function") return;
  const visible = activeIdleHistoryConflict();
  const recovering = visible && !!idleEventFlight?.explicitRefresh;
  button.classList.toggle("hidden", !visible);
  button.setAttribute("aria-disabled", String(recovering));
  button.textContent = recovering ? "正在刷新会话…" : "会话已更新，刷新并保留草稿";
}
function markIdleHistoryConflict(receipt, scope) {
  if (!receipt || historyWriteReceipt !== receipt || !sameComposerScope(scope)) return;
  receipt.idleConflict = true;
  receipt.idleConflictScope = scope;
  renderHistoryConflictRecovery();
  if (typeof updateSendEnabled === "function") updateSendEnabled();
}

function idleEventFingerprint(rows, inFlight = false) {
  return historyWriteSignature(rows) + canonicalRowString(rows.map(m =>
    [m.reaction,m.created_at,m.reply_pending,m.ref_unverified,
      m.attachments?.map(a=>[a.id,a.name,a.kind,a.size,...(inFlight?[a.url]:[])]),
      ...(inFlight?[m.feedback]:[])]));
}
function bindIdleEventBaseline(receipt, full) {
  if (full.session_id !== receipt.scope.sid || !receipt.scope.owner ||
      full.messages.length > IDLE_EVENT_MAX_ROWS || !canonicalPairRows(full.messages,receipt.snapshot)) return;
  receipt.idleCanonicalRows = full.messages.map(canonicalRowString);
  receipt.idleFingerprint = idleEventFingerprint(receipt.snapshot);
}
function idleEventAllowed(scope, explicitRefresh = false) {
  const input = $("input"), focus = document.activeElement, vv = window.visualViewport;
  const keyboard = vv && (vv.scale > 1.02 || window.innerHeight - vv.height > 100);
  const touchInput = focus === input && window.matchMedia?.("(pointer: coarse)").matches;
  if (!scope.sid || !idleEventPageActive || document.visibilityState !== "visible" || !sameComposerScope(scope) ||
      !$("authModal").classList.contains("hidden") || Layers.depth() || keyboard || touchInput ||
      (focus !== input && (focus?.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(focus?.tagName || ""))) ||
      window.getSelection?.()?.toString() || state.streaming || state.regeneration || state.controller ||
      state.currentRunId || state.composerPreparing || state.pendingDispatch || pendingChatRows(scope).length ||
      state.compactingBySession?.[scope.sid] || attachmentOperationsBusy() || !attachmentDraftReady(scope) ||
      voice.armed || voice.active || cam.scope || cam.stream || pendingReactions.size || pendingModelFeedback.size ||
      openMessageMenu || replyDraft || Array.from(answeredEditDrafts.values()).some(d=>d.owner===scope.owner && d.sid===scope.sid) ||
      $("messages").querySelector(".edit-box") || hasUnsafeHistory(state.messages,explicitRefresh) ||
      state.messages.some(m=>m.transient || (m._approval && !m._approval.resolved))) return false;
  return !!globalThis.crypto?.subtle;
}
function idleEventDraftSnapshot() {
  const input = $("input");
  return {input, text:input.value, start:input.selectionStart, end:input.selectionEnd,
    focus:document.activeElement, pending:state.pending.slice(), pendingSignature:canonicalRowString(state.pending)};
}
function idleEventDraftCurrent(draft) {
  const input = $("input");
  return input === draft.input && input.value === draft.text && input.selectionStart === draft.start &&
    input.selectionEnd === draft.end && document.activeElement === draft.focus &&
    state.pending.length === draft.pending.length && state.pending.every((a,i)=>a===draft.pending[i]) &&
    canonicalRowString(state.pending) === draft.pendingSignature;
}
async function idleEventRef(parts) {
  // Python's json.dumps(...,ensure_ascii=False) uses a comma-space separator.
  const ns = Uint8Array.from("6ba7b8119dad11d180b400c04fd430c8".match(/../g),x=>parseInt(x,16));
  const payload = new TextEncoder().encode("[" + parts.map(v=>JSON.stringify(v)).join(", ") + "]");
  const bytes = new Uint8Array(ns.length + payload.length);
  bytes.set(ns); bytes.set(payload,ns.length);
  const hash = new Uint8Array(await globalThis.crypto.subtle.digest("SHA-1",bytes)).slice(0,16);
  hash[6] = (hash[6]&15) | 80; hash[8] = (hash[8]&63) | 128;
  const hex = Array.from(hash,x=>x.toString(16).padStart(2,"0")).join("");
  return [hex.slice(0,8),hex.slice(8,12),hex.slice(12,16),hex.slice(16,20),hex.slice(20)].join("-");
}
async function idleEventSuffix(rows, scope, prefixLength, current) {
  const uuid = (v,version)=>typeof v==="string" && new RegExp("^[0-9a-f]{8}-[0-9a-f]{4}-"+version+
    "[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$").test(v);
  const ids = new Set(), receipts = new Set(), suffix = [];
  for (const [i,row] of rows.entries()) {
    if (!row || typeof row !== "object" || !["user","assistant"].includes(row.role) ||
        typeof row.content !== "string" || typeof row.message_ref !== "string" || !row.message_ref) return null;
    for (const id of new Set([row.message_ref,row.message_id].filter(Boolean))) {
      if (typeof id !== "string" || ids.has(id)) return null;
      ids.add(id);
    }
    const marked = ["task_result_id","automation_id","automation_event_id"].some(k=>k in row);
    if (!marked && i<prefixLength) continue;
    if (!row.content.trim() ||
        ("created_at" in row && (typeof row.created_at !== "string" ||
          !/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,6})?\+00:00$/.test(row.created_at) ||
          !Number.isFinite(Date.parse(row.created_at.replace(/(\.\d{3})\d+(?=\+00:00$)/,"$1"))))) ||
        ("reaction" in row && row.reaction !== null && !MESSAGE_REACTIONS.includes(row.reaction))) return null;
    const common = ["role","content","message_ref","created_at","reaction"];
    if (!marked) {
      // Only server-stamped plain chat rows. A question can arrive a poll
      // before its answer. Never infer their association or grant retry rights.
      const user = row.role === "user";
      const fields = new Set([...common, ...(user ? ["source_provider_id"] : ["message_id","trace","memory_ids"])]);
      if (!uuid(row.message_ref,"4") || !("created_at" in row) || Object.keys(row).some(k=>!fields.has(k)) ||
          (user ? typeof row.source_provider_id !== "string" || !row.source_provider_id :
            !uuid(row.message_id,"4") || row.message_id === row.message_ref)) return null;
      suffix.push(projectCanonicalWebRow(row));
      continue;
    }
    const task = uuid(row.task_result_id,"4") && !("automation_id" in row || "automation_event_id" in row);
    const automation = uuid(row.automation_id,"5") && uuid(row.automation_event_id,"5") &&
      row.automation_id !== row.automation_event_id && !("task_result_id" in row);
    const allowed = new Set([...common,"message_id",...(task ? ["task_result_id"] : ["automation_id","automation_event_id"])]);
    if (!(task || automation) || row.role !== "assistant" ||
        row.message_ref !== row.message_id || Object.keys(row).some(k=>!allowed.has(k))) return null;
    const kind = task ? "fenver-task-result" : "fenver-automation";
    const event = task ? row.task_result_id : row.automation_event_id;
    if (receipts.has(kind+event)) return null;
    receipts.add(kind+event);
    if (await idleEventRef([kind,scope.owner,scope.sid,event]) !== row.message_ref || !current()) return null;
    if (i>=prefixLength) suffix.push(projectCanonicalWebRow(row));
  }
  return suffix;
}
function appendIdleEventSuffix(scope, snapshot, suffix, full, current) {
  const host = $("messages"), inner = host.querySelector(".messages-inner");
  if (!inner) return false;
  const oldNodes = Array.from(inner.querySelectorAll(".msg[data-index]"));
  if (oldNodes.length !== snapshot.length || oldNodes.some((n,i)=>n.dataset.index!==String(i))) return false;
  const fragment = document.createDocumentFragment();
  for (const [i,m] of suffix.entries()) fragment.appendChild(messageNode(m,snapshot.length+i));
  if (!current()) return false;
  // Existing nodes, local feedback, composer input and selected attachments stay intact.
  const atBottom = host.scrollHeight - host.clientHeight - host.scrollTop <= 32;
  const scrollTop = host.scrollTop;
  const next = snapshot.concat(suffix);
  if (!snapshot.length) {
    inner.querySelector(".empty-state")?.remove();
    host.parentElement?.classList?.remove("native-home-active", "native-home-expanded");
    globalThis.FenverHomeDeck?.reset();
    $("suggestions").replaceChildren();
  }
  state.messages = next;
  inner.appendChild(fragment);
  rememberHistoryRevision(scope,next,full);
  if (typeof scheduledChatCards !== "undefined" && scheduledChatCards)
    void scheduledChatCards.refresh(inner,scope,next);
  // Disable stale write offers immediately; fresh eligibility reads may re-enable them.
  oldNodes.forEach((node,i)=>{
    node.querySelector('[data-act="edit"]')?.classList.toggle("hidden",!(canEditLastUser(i)||canEditAnsweredUser(i)));
    node.querySelector('[data-act="regen"]')?.classList.toggle("hidden",!(canRetryAnswer(i)||canReplaceAnswer(i)));
  });
  host.scrollTop = atBottom ? host.scrollHeight : scrollTop;
  return true;
}
async function pollIdleEvents() {
  if (idleEventFlight) return;
  const scope = composerScope(), snapshot = state.messages, receipt = historyWriteReceipt;
  if (!idleEventAllowed(scope) || snapshot.length > IDLE_EVENT_MAX_ROWS) return;
  if (receipt ? (receipt.idleConflict || !receipt.idleCanonicalRows ||
      confirmedHistoryRevision(scope,snapshot)!==receipt.revision ||
      receipt.idleFingerprint!==idleEventFingerprint(snapshot)) : snapshot.length) return;
  const draft = idleEventDraftSnapshot(), original = snapshot.slice(), fingerprint = idleEventFingerprint(snapshot,true);
  const controller = new AbortController(), flight = {controller};
  idleEventFlight = flight;
  const current = ()=> idleEventFlight===flight && !controller.signal.aborted && idleEventAllowed(scope) &&
    historyWriteReceipt===receipt && state.messages===snapshot && snapshot.length===original.length &&
    snapshot.every((m,i)=>m===original[i]) && idleEventFingerprint(snapshot,true)===fingerprint && idleEventDraftCurrent(draft);
  const timeout = setTimeout(()=>controller.abort(),IDLE_EVENT_TIMEOUT_MS);
  try {
    const full = await API.getAnswerReplacementHistory({sessionId:scope.sid,expectedOwner:scope.owner,includeDisplays:true,
      signal:controller.signal,scopeCurrent:()=>current()});
    if (!current() || full?.session_id!==scope.sid || !Array.isArray(full.messages) ||
        !/^[0-9a-f]{64}$/.test(full.historyRevision || "")) return;
    const rows = full.messages;
    if (rows.length < snapshot.length || rows.length > IDLE_EVENT_MAX_ROWS ||
        snapshot.length && !receipt.idleCanonicalRows.every((r,i)=>r===canonicalRowString(rows[i]))) {
      markIdleHistoryConflict(receipt,scope);
      return;
    }
    if (rows.length === snapshot.length) {
      if (!receipt) rememberHistoryRevision(scope,snapshot,full);
      return;
    }
    const suffix = await idleEventSuffix(rows,scope,snapshot.length,
      ()=>!controller.signal.aborted && sameComposerScope(scope));
    if (!current()) return;
    if (!suffix) { markIdleHistoryConflict(receipt,scope); return; }
    appendIdleEventSuffix(scope,snapshot,suffix,full,current);
  } catch (_) { /* silent bounded read, no auth recovery or paid call */ }
  finally {
    clearTimeout(timeout);
    if (idleEventFlight===flight) idleEventFlight=null;
  }
}
// Explicit recovery shares the idle GET slot: a switch, hidden page or timeout
// aborts it, and no late result can target the next account or conversation.
async function refreshKnownHistoryConflict() {
  const receipt = historyWriteReceipt, scope = receipt?.idleConflictScope, snapshot = state.messages;
  if (idleEventFlight || !activeIdleHistoryConflict()) return false;
  if (receipt.snapshot !== snapshot || !idleEventAllowed(scope,true) || receipt.signature !== historyWriteSignature(snapshot)) {
    if (typeof setStatus === "function") setStatus("请先完成当前操作，再刷新会话",true);
    return false;
  }
  const draft = idleEventDraftSnapshot(), original = snapshot.slice(), fingerprint = idleEventFingerprint(snapshot,true);
  const controller = new AbortController(), flight = {controller,explicitRefresh:true};
  idleEventFlight = flight;
  renderHistoryConflictRecovery();
  const current = () => idleEventFlight === flight && !controller.signal.aborted &&
    activeIdleHistoryConflict() && idleEventAllowed(scope,true) && historyWriteReceipt === receipt &&
    state.messages === snapshot && snapshot.length === original.length &&
    snapshot.every((m,i)=>m===original[i]) && idleEventFingerprint(snapshot,true) === fingerprint &&
    idleEventDraftCurrent(draft);
  const timeout = setTimeout(()=>controller.abort(),IDLE_EVENT_TIMEOUT_MS);
  try {
    const full = await API.getAnswerReplacementHistory({sessionId:scope.sid,expectedOwner:scope.owner,includeDisplays:true,
      signal:controller.signal,scopeCurrent:current});
    if (!current()) return false;
    if (full?.session_id !== scope.sid || !Array.isArray(full.messages) ||
        !/^[0-9a-f]{64}$/.test(full.historyRevision || "") || full.messages.length > IDLE_EVENT_MAX_ROWS)
      throw Error("unverified history");
    // This is a full authoritative GET, not an append or an inferred write
    // receipt. Still verify every ref and every server-owned event's proof.
    if (full.historyRevision === receipt.revision &&
        (full.messages.length !== receipt.idleCanonicalRows.length ||
          full.messages.some((row,i)=>canonicalRowString(row)!==receipt.idleCanonicalRows[i])))
      throw Error("inconsistent revision");
    if (!await idleEventSuffix(full.messages,scope,full.messages.length,current))
      throw Error("invalid history");
    if (!current()) return false;
    const byRef = new Map(snapshot.map(m=>[m.message_ref,m]));
    const rows = full.messages.map(row=>{
      if (("created_at" in row && (typeof row.created_at !== "string" ||
          !/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,6})?\+00:00$/.test(row.created_at) ||
          !Number.isFinite(Date.parse(row.created_at.replace(/(\.\d{3})\d+(?=\+00:00$)/,"$1"))))) ||
          ("reaction" in row && row.reaction !== null && !MESSAGE_REACTIONS.includes(row.reaction)) ||
          (row.reply_to != null && (typeof row.reply_to.message_ref !== "string" || !row.reply_to.message_ref ||
            typeof row.reply_to.excerpt !== "string" || !["user","assistant"].includes(row.reply_to.role))))
        throw Error("invalid history metadata");
      if (row.attachments != null && (!Array.isArray(row.attachments) ||
          row.attachments.some(a=>!a || typeof a !== "object" || typeof a.name !== "string")))
        throw Error("invalid attachment projection");
      // Retain only local feedback and in-memory previews for unchanged rows.
      // Never hydrate extra attachment URLs across an owner/view transition.
      const old = byRef.get(row.message_ref);
      const local = old && old.role === row.role && old.content === row.content &&
        old.message_id === row.message_id ? old : null;
      const projected = projectCanonicalWebRow(row,local);
      projected.attachments = row.attachments?.map(a=>{
        const previous = typeof a.id === "string" && a.id && local?.attachments?.find(x=>x.id === a.id && x.name === a.name &&
          x.kind === a.kind && x.size === a.size);
        return {...a, url:previous?.url};
      });
      return projected;
    });
    if (!current()) return false;
    const host = $("messages"), top = host.scrollTop;
    const atBottom = host.scrollHeight - host.clientHeight - top <= 32;
    const oldNodes = Array.from(host.childNodes || []);
    // Publish once. No send, replacement, compression or suggestion request.
    // If rendering unexpectedly fails, restore the original view and lock.
    state.messages = rows;
    try {
      rememberHistoryRevision(scope,rows,full);
      renderMessages(true);
    } catch (error) {
      state.messages = snapshot;
      historyWriteReceipt = receipt;
      host.replaceChildren(...oldNodes);
      host.scrollTop = top;
      throw error;
    }
    if (state.contextDropBySession) delete state.contextDropBySession[scope.sid];
    if (state.contextSummaryBySession) delete state.contextSummaryBySession[scope.sid];
    if (typeof completedSuggestionTurn !== "undefined") {
      completedSuggestionTurn?.controller?.abort();
      completedSuggestionTurn = null;
      suggestionRenderKey = null;
      $("suggestions").replaceChildren();
    }
    host.scrollTop = atBottom ? host.scrollHeight : top;
    if (typeof setStatus === "function") setStatus("会话已刷新，草稿已保留");
    return true;
  } catch (_) {
    if (sameComposerScope(scope) && historyWriteReceipt === receipt && activeIdleHistoryConflict() &&
        typeof setStatus === "function") setStatus("刷新未完成，原会话和草稿已保留",true);
    return false;
  } finally {
    clearTimeout(timeout);
    if (idleEventFlight === flight) idleEventFlight = null;
    renderHistoryConflictRecovery();
    if (typeof updateSendEnabled === "function") updateSendEnabled();
  }
}
function cancelIdleEventPoll() { idleEventFlight?.controller.abort(); }
function scheduleIdleEventPoll() {
  if (idleEventTimer !== null || !idleEventPageActive || document.visibilityState !== "visible") return;
  idleEventTimer = setTimeout(()=>{
    idleEventTimer=null;
    void pollIdleEvents().finally(scheduleIdleEventPoll);
  },IDLE_EVENT_POLL_MS);
}
function suspendIdleEventPolling() {
  clearTimeout(idleEventTimer); idleEventTimer=null; cancelIdleEventPoll();
}
function startIdleEventPolling() {
  if (idleEventStarted) return;
  idleEventStarted=true;
  document.addEventListener("visibilitychange",()=>{
    if(document.visibilityState==="visible") scheduleIdleEventPoll();
    else suspendIdleEventPolling();
  });
  window.addEventListener("pagehide",()=>{idleEventPageActive=false;suspendIdleEventPolling();});
  window.addEventListener("pageshow",()=>{idleEventPageActive=true;scheduleIdleEventPoll();});
  scheduleIdleEventPoll();
}

function currentReplacementReceipt(receipt) {
  return historyWriteReceipt === receipt && !receipt.idleConflict && sameMessageScope(receipt.scope) &&
    receipt.snapshot === state.messages && receipt.replacementSignature === answerReplacementSignature(state.messages) &&
    !hasUnsafeHistory();
}
async function rememberAnswerReplacementEligibility(receipt, edit = false, fresh = false) {
  const scope = receipt.scope;
  try {
    const result = await (fresh ? (edit ? API.currentChatEditEligibility : API.currentChatEligibility)
      : edit ? API.userEditEligibility : API.answerReplacementEligibility)({
      sessionId:scope.sid, expectedOwner:scope.owner, baseRevision:receipt.revision,
      scopeCurrent:()=>currentReplacementReceipt(receipt),
    });
    if (!currentReplacementReceipt(receipt) || result.eligible !== true) return;
    const rows = receipt.replacementRows;
    const userIndex = rows.findIndex(r=>r.message_ref===result.user_message_ref);
    const answerIndex = rows.findIndex(r=>r.message_ref===result.assistant_message_ref);
    if (userIndex < 0 || answerIndex <= userIndex || rows[userIndex].role !== "user" ||
        rows[answerIndex].role !== "assistant" || isServerEvent(rows[userIndex]) ||
        isServerEvent(rows[answerIndex])) return;
    const offer = Object.freeze({userIndex,answerIndex,
      userRef:result.user_message_ref,answerRef:result.assistant_message_ref,
      ...(fresh ? {contextPolicy:result.context_policy} : {})});
    // The exact mode wins if somehow both versions are offered. Never infer a
    // different policy based on a transport failure or stale reply.
    if (fresh && (edit ? receipt.editOffer : receipt.replacementOffer)) return;
    if (edit) receipt.editOffer = offer;
    else receipt.replacementOffer = offer;
    // No whole-history rerender here: it closes an open menu and scrolls to
    // the bottom. Initial mounting also reads this offer from messageNode.
    if (!state.streaming) {
      const button=$("messages").querySelector(edit
        ? `.msg[data-index="${userIndex}"] [data-act="edit"]`
        : `.msg[data-index="${answerIndex}"] [data-act="regen"]`);
      if(button){button.textContent=edit ? "编辑" : fresh ? "按当前对话重新生成" : "重新生成";button.classList.remove("hidden");}
    }
  } catch (_) { /* unavailable / stale / old server: do not show action */ }
}
function canReplaceAnswer(index) {
  const receipt = historyWriteReceipt;
  return !state.streaming && index >= 0 && receipt?.replacementOffer?.answerIndex===index &&
    currentReplacementReceipt(receipt) && typeof globalThis.crypto?.randomUUID==="function";
}
function canEditAnsweredUser(index) {
  const receipt = historyWriteReceipt;
  return !state.streaming && index >= 0 && receipt?.editOffer?.userIndex === index &&
    currentReplacementReceipt(receipt) && typeof globalThis.crypto?.randomUUID === "function";
}
// Mirror the visible plain-text-v1 limits. Only the server can verify private
// task receipts and the original provider against the submitted revision.
function unansweredTextIndex(rows, snapshot) {
  if (rows.length !== snapshot.length) return -1;
  const nonempty = value => typeof value === "string" && !!value.trim();
  const refs = new Set();
  let last = -1, count = 0;
  for (const [i, row] of rows.entries()) {
    const m = snapshot[i];
    if (!row || m.transient || row.role !== m.role || row.content !== m.content ||
        row.message_ref !== m.message_ref || row.message_id !== m.message_id ||
        typeof row.content !== "string" || (row.message_ref && refs.has(row.message_ref))) return -1;
    refs.add(row.message_ref);
    if (isServerEvent(row)) {
      const task = nonempty(row.task_result_id) && !("automation_id" in row || "automation_event_id" in row);
      const automation = nonempty(row.automation_id) && nonempty(row.automation_event_id) && !("task_result_id" in row);
      if (row.role !== "assistant" || !nonempty(row.message_ref) || row.message_ref !== row.message_id ||
          !(task || automation)) return -1;
      continue;
    }
    if (!["user","assistant"].includes(row.role) || ++count > 50 || [...row.content].length > 32000 ||
        row.content.includes("[附件]") || m.attachments?.length || m.reply_to ||
        ["reply_to","reply_user_ref","attachments","upload_ids","task_result_id","automation_id",
          "automation_event_id"].some(key => key in row)) return -1;
    last = i;
  }
  const target = rows[last];
  return target?.role === "user" && target.content.trim() && nonempty(target.message_ref) &&
    nonempty(target.source_provider_id) && target.source_provider_id.length <= 256 ? last : -1;
}
function canRetryAnswer(index) {
  return !state.streaming && index >= 0 && historyWriteReceipt?.retryIndex === index &&
    !!confirmedHistoryRevision(messageScope(), state.messages) && !hasUnsafeHistory() &&
    typeof globalThis.crypto?.randomUUID === "function";
}
function confirmedHistoryRevision(scope, snapshot) {
  const receipt = historyWriteReceipt;
  return receipt && !receipt.idleConflict && sameMessageScope(receipt.scope) && sameMessageScope(scope) &&
    receipt.snapshot === snapshot && receipt.signature === historyWriteSignature(snapshot)
    ? receipt.revision : null;
}
function clearReplyDraft() {
  replyDraft = null;
  $("replyDraft").classList.add("hidden");
  $("replyDraftText").textContent = "";
}
function resetMessageScope() {
  globalThis.FenverReadAloud?.stop();
  if (state.answerCopyDraft) retireAnswerCopyEditor();
  state.answerCopyDraft = null;
  if (typeof scheduledChatCards !== "undefined") scheduledChatCards?.reset?.();
  if (typeof resetComposerPrediction === "function") resetComposerPrediction();
  if (state.regeneration) releaseRegeneration(state.regeneration);
  messageViewEpoch += 1;
  if (state.historyVersionWarning && $("statusHint")?.textContent === state.historyVersionWarning) setStatus("");
  state.historyVersionWarning = null;
  historyWriteReceipt = null;
  $("historyConflictRecovery")?.classList?.add("hidden");
  closeMessageMenu();
  clearReplyDraft();
}
function messageScope() {
  return { epoch: messageViewEpoch, sid: pref.sessionId, owner: pref.userId };
}
function sameMessageScope(scope) {
  return scope.epoch === messageViewEpoch && scope.sid === pref.sessionId && scope.owner === pref.userId;
}
function hasUnconfirmedReply(list = state.messages) {
  return list.some(m => m.reply_pending === true);
}
function hasUnsafeHistory(list = state.messages, explicitRefresh = false) {
  // The only exception is a verified, user-initiated read recovery; ordinary
  // sends, edits, retries and suggestions cannot use a known conflict receipt.
  return (!explicitRefresh && list === state.messages && historyWriteReceipt?.idleConflict &&
    sameMessageScope(historyWriteReceipt.scope)) || hasUnconfirmedReply(list) ||
    list.some(m => m.ref_unverified === true);
}
function requireConfirmedHistory() {
  if (!hasUnsafeHistory()) return true;
  if (historyWriteReceipt?.idleConflict && sameMessageScope(historyWriteReceipt.scope)) {
    setStatus("会话已更新，请刷新并保留草稿后再继续",true);
    return false;
  }
  setStatus(hasUnconfirmedReply() ? "上一条引用尚未确认，请重新打开会话后再继续"
    : "消息历史尚未核对，请重新打开会话后再继续", true);
  return false;
}
function editedUserMessage(m, content) {
  return { ...m, content, message_ref: null, message_id: null, reaction: null,
    reply_to: null, reply_pending: false };
}
function isServerEvent(m) {
  return !!(m.task_result_id || m.automation_id || m.automation_event_id);
}
function messageTimeLabel(m) {
  if (!m.message_ref?.trim() || m.ref_unverified || m.reply_pending ||
      !["user", "assistant"].includes(m.role) || typeof m.created_at !== "string") return;
  // Public history is UTC. Reject dates that JS would roll into another day.
  const parts = /^(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)(?:\.\d{1,6})?\+00:00$/.exec(m.created_at);
  if (!parts || parts[1].startsWith("0000")) return;
  const instant = new Date(parts[1] + "Z");
  if (!Number.isFinite(+instant) || instant.toISOString().slice(0, 19) !== parts[1]) return;
  const pad = n => String(n).padStart(2, "0");
  return [String(instant.getFullYear()).padStart(4, "0"), pad(instant.getMonth() + 1), pad(instant.getDate())].join("-") +
    " " + [instant.getHours(), instant.getMinutes(), instant.getSeconds()].map(pad).join(":");
}

function messageMeta(m) {
  return { message_ref: typeof m.message_ref === "string" && m.message_ref ? m.message_ref : null,
    task_result_id: m.task_result_id || null, automation_id: m.automation_id || null,
    automation_event_id: m.automation_event_id || null,
    created_at: m.message_ref && typeof m.created_at === "string" ? m.created_at : null,
    reaction: MESSAGE_REACTIONS.includes(m.reaction) ? m.reaction : null,
    reply_pending: false, ref_unverified: false,
    reply_to: m.reply_to && typeof m.reply_to.message_ref === "string" && typeof m.reply_to.excerpt === "string"
      ? { message_ref: m.reply_to.message_ref, role: m.reply_to.role, excerpt: m.reply_to.excerpt } : null };
}
function projectCanonicalWebRow(m, local) {
  // Optional v1 presentation supplied explicitly on a canonical ordinary
  // assistant row or associated by the history transport. The original text
  // remains canonical and this view-only value is never a history write.
  const display = m.role === "assistant" && !isServerEvent(m) && !m.transient &&
    m.message_ref && m.message_id && typeof m.content === "string" && m.content.trim()
    ? globalThis.FenverReadonlyDisplay?.canonicalSource(m.readonly_display ??
        (typeof API !== "undefined" ? API.historyDisplay?.(m) : null)) : null;
  return { role: m.role, content: m.content, message_id: m.message_id,
    ...(display ? { _readonlyDisplay: display } : {}),
    memory_ids: m.memory_ids, trace: m.trace, model: m.model || local?.model,
    feedback: !isServerEvent(m) ? local?.feedback : undefined,
    attachments: m.attachments || local?.attachments, ...messageMeta(m) };
}
function quoteMessage(m, node) {
  if (!m.message_ref || state.streaming || m.transient) return;
  replyDraft = { ...messageScope(), ref: m.message_ref, role: m.role, excerpt: (node?.querySelector(".msg-body")?.textContent || m.content).trim().slice(0,180) };
  $("replyDraftText").textContent = "回复 " + (m.role === "user" ? "我" : "助手") + "：" + replyDraft.excerpt;
  $("replyDraft").classList.remove("hidden");
  closeMessageMenu();
  $("input").focus();
}
function paintReaction(node, m) {
  const badge = node.querySelector(".msg-reaction-badge");
  badge.textContent = m.reaction || "";
  badge.classList.toggle("hidden", !m.reaction);
  node.querySelectorAll("[data-emoji]").forEach(b => b.setAttribute("aria-pressed", String(b.dataset.emoji === m.reaction)));
}
async function reactToMessage(m, index, node, emoji, renderedScope) {
  if ((typeof activeIdleHistoryConflict === "function" && activeIdleHistoryConflict()) ||
      !sameMessageScope(renderedScope) || !node.isConnected || state.messages[index] !== m || state.streaming || !m.message_ref || !MESSAGE_REACTIONS.includes(emoji)) return;
  const scope = messageScope(), ref = m.message_ref, content = m.content;
  const current = () => sameMessageScope(scope) && state.messages[index] === m &&
    m.message_ref === ref && m.content === content;
  const key = JSON.stringify([scope.epoch,scope.sid,scope.owner,ref]);
  if (pendingReactions.has(key)) return;
  pendingReactions.add(key);
  try {
    const desired = m.reaction === emoji ? null : emoji;
    const result = await API.setMessageReaction(scope.sid, ref, desired);
    if (!current()) return;
    if (!result || result.message_ref !== ref || !(result.reaction === null || MESSAGE_REACTIONS.includes(result.reaction))) throw Error("表情回执无效");
    m.reaction = result.reaction;
    // An independent answer rating may rebuild the DOM while this reaction
    // is pending. Keep the confirmed canonical row and repaint only its view;
    // never close a newly opened menu or move focus to an older node.
    const liveNode = node.isConnected ? node : $("messages")?.querySelector(`.msg[data-index="${index}"]`);
    if (liveNode?.isConnected) paintReaction(liveNode,m);
    if (openMessageMenu?.node === node) closeMessageMenu(true);
  } catch (e) {
    if (!current() || !node.isConnected) return;
    if (e.status === 404 || e.status === 409) { m.message_ref = null; m.ref_unverified = true; closeMessageMenu(); renderMessages(); }
    setStatus("表情未确认，刷新会话后再试", true);
  } finally { pendingReactions.delete(key); }
}
async function refreshMessageMeta(scope, snapshot) {
  if (!sameMessageScope(scope) || !scope.sid || snapshot !== state.messages) return;
  const snapshotSignature = historyWriteSignature(snapshot);
  try {
    const full = await API.getSession(scope.sid, scope.owner);
    if (!sameMessageScope(scope) || snapshot !== state.messages || snapshotSignature !== historyWriteSignature(snapshot)) return;
    historyWriteReceipt = null;
    const local = snapshot.filter(m => !m.transient), remote = full.messages || [];
    // 只认权威 GET；长度、角色、正文、已有稳定 ID 必须完全一致，绝不拿错位下标猜引用。
    if (local.length !== remote.length || local.some((m,i) => m.role !== remote[i].role || m.content !== remote[i].content
        || (m.message_id && m.message_id !== remote[i].message_id)
        || (m.message_ref && m.message_ref !== remote[i].message_ref))) {
      // 新条目因附件文本等原因读不齐，并不抹掉此前已经确认且仍然吻合的引用。
      // 只要权威 GET 与已知的标识/元数据矛盾，就禁止后续全量写入，直到重新打开历史。
      local.forEach((m,i) => {
        const r = remote[i];
        if (m.message_ref && r && m.message_ref === r.message_ref && m.role === r.role && m.content === r.content) return;
        if (m.message_ref || m.reaction || m.reply_to) m.ref_unverified = true;
        m.message_ref = null;
      });
      return;
    }
    // 没有稳定标识的相同消息不猜绑定关系：留着正文，需要重开历史再操作。
    const unmatched = new Map();
    local.filter(m => !m.message_ref && !m.message_id).forEach(m => {
      const key = JSON.stringify([m.role,m.content]);
      unmatched.set(key,(unmatched.get(key)||0)+1);
    });
    local.forEach((m,i) => {
      if (!m.message_ref && !m.message_id && unmatched.get(JSON.stringify([m.role,m.content])) > 1) return;
      const canonical = messageMeta(remote[i]);
      if (m.reply_pending && canonical.reply_to?.message_ref !== m.reply_to?.message_ref) {
        canonical.reply_to = m.reply_to; canonical.reply_pending = true;
      }
      Object.assign(m,canonical);
      const display = projectCanonicalWebRow(remote[i])._readonlyDisplay;
      if (display) m._readonlyDisplay = display;
      else delete m._readonlyDisplay;
    });
    if (!hasUnsafeHistory() && local.length === snapshot.length && local.every(m => m.message_ref || m.message_id))
      rememberHistoryRevision(scope, snapshot, full);
  } catch (_) { /* 老服务/断网：不新造引用。 */ }
}
function closeMessageMenu(restoreFocus = false) {
  const open = openMessageMenu;
  if (!open) return false;
  // A late reaction receipt or Escape must not pull focus away from another control.
  const active = document.activeElement;
  const returnFocus = restoreFocus && open.node.isConnected &&
    (active === open.node || open.tools.contains(active));
  openMessageMenu = null;
  open.tools.classList.add("hidden");
  const feedback = open.tools.querySelector(".msg-feedback");
  if (feedback?.open) feedback.open = false;
  open.node.classList.remove("menu-open");
  if (returnFocus) open.node.focus({ preventScroll: true });
  return true;
}

function bindMessageMenu(node, m, index, tools) {
  const scope = messageScope();
  const current = () => sameMessageScope(scope) && node.isConnected && state.messages[index] === m && !state.streaming && !m.transient;
  const selected = () => !!window.getSelection()?.toString();
  const interactive = (el) => el.closest("a,button,input,textarea,select,pre,code,summary,[contenteditable]");
  const open = (focus = false) => {
    if (!current()) return;
    if (openMessageMenu?.node !== node) {
      closeMessageMenu();
      openMessageMenu = { node, tools };
      tools.classList.remove("hidden");
      node.classList.add("menu-open");
    }
    // The keyboard shortcut must enter the actions even if already visible.
    if (focus) {
      const first = Array.from(tools.querySelectorAll("button,summary")).find(control =>
        !control.disabled && control.getClientRects().length &&
        (!control.closest("details:not([open])") || control.tagName === "SUMMARY"));
      first?.focus();
    }
  };
  // 消息自身是键盘焦点，不再占用一个常驻的三点按钮。
  node.tabIndex = 0;
  node.setAttribute("aria-describedby", "messageActionHint");
  node.setAttribute("aria-keyshortcuts", "Shift+F10 ContextMenu");
  node.addEventListener("keydown", (e) => {
    if (e.target !== node || !current() || selected()) return;
    if (e.key === "ContextMenu" || (e.shiftKey && e.key === "F10")) {
      e.preventDefault(); open(true);
    }
  });
  node.addEventListener("focusout", (e) => {
    if (openMessageMenu?.node === node && !node.contains(e.relatedTarget)) closeMessageMenu();
  });
  // 右键与键盘 ContextMenu/Shift+F10。选中的原文、链接和代码保留浏览器自己的菜单。
  node.addEventListener("contextmenu", (e) => {
    if (!current() || selected() || interactive(e.target)) return;
    e.preventDefault(); open(e.detail === 0);
  });
  // 不夺走滚动/文本选择：手指移动、取消、抬起或原文选中都取消计时。
  let timer = 0, origin = null;
  const cancel = () => { clearTimeout(timer); timer = 0; origin = null; };
  node.addEventListener("pointerdown", (e) => {
    cancel();
    if (e.pointerType !== "touch" || !e.isPrimary || !current() || interactive(e.target) || selected()) return;
    origin = { x: e.clientX, y: e.clientY, id: e.pointerId };
    timer = setTimeout(() => { if (!selected()) open(); cancel(); }, 550);
  });
  node.addEventListener("pointermove", (e) => {
    if (origin && (e.pointerId !== origin.id || Math.hypot(e.clientX-origin.x,e.clientY-origin.y)>10)) cancel();
  });
  ["pointerup", "pointercancel", "pointerleave"].forEach(type => node.addEventListener(type, cancel));
}

function messageNode(m, index) {
  const node = $("msgTpl").content.firstElementChild.cloneNode(true);
  node.classList.add(m.role === "user" ? "user" : "assistant");

  const role = node.querySelector(".msg-role");
  role.textContent = m.role === "user" ? "我" : "助手";
  if (m.role !== "user" && m.model) role.textContent += " · " + m.model;

  // 落盘回放：重开一条会话也要看得见过程（服务端那份 trace 就是为这一句留的）。
  // 这一步必须在 body 之前画完，面板排在正文上方由模板顺序决定，不靠 JS 挪节点。
  paintTrace(node, m, { full: true });
  node.querySelector(".trace-head").onclick = () => {
    // 人点过就不再替他改主意（流式期间展开、落定折叠那套默认到此为止）
    const panel = node.querySelector(".msg-trace");
    if (panel) panel.dataset.manual = "1";
    setTraceOpen(panel, !(panel && panel.classList.contains("open")));
  };

  const body = node.querySelector(".msg-body");
  if (m.role === "user") body.textContent = m.content;
  else MD.render(body, m.content);
  if (m.role === "assistant" && !m.transient && !isServerEvent(m) && m._readonlyDisplay) {
    globalThis.FenverReadonlyDisplay?.mountDisclosure(body, m._readonlyDisplay);
  }

  // v0.31 审批卡片：落盘回放时如果 holder 上挂着未决的审批，也要画出来。
  paintApproval(node, m);
  if (m._approval && !m._approval.resolved) startApprovalExpiry(m, node);

  const atts = node.querySelector(".msg-atts");
  (m.attachments || []).forEach((a) => {
    if (a.kind === "image" && a.url) {
      const img = document.createElement("img");
      img.src = a.url; img.alt = a.name;
      atts.appendChild(img);
    } else {
      const tag = document.createElement("span");
      tag.className = "att-tag";
      tag.textContent = "📄 " + a.name;
      atts.appendChild(tag);
    }
  });
  if (!m.attachments) atts.remove();

  const tools = node.querySelector(".msg-tools");
  const complete = !state.streaming && !m.transient && (m.role === "user" || !!m.content);
  if (m.role !== "user") {
    tools.querySelector('[data-act="edit"]').remove();
    tools.querySelector('[data-act="del"]').remove();
  }
  if (m.role === "user") tools.querySelector('[data-act="edit"]').classList.toggle("hidden",
    !complete || !(canEditLastUser(index) || canEditAnsweredUser(index)));
  // Existing long-press/keyboard message menu only. The old cached HTML
  // needs no new node; missing local read-aloud module hides the action.
  if (complete && m.role === "assistant" && !isServerEvent(m) &&
      m.content?.trim() && !m.ref_unverified && globalThis.FenverReadAloud?.supported()) {
    const read = document.createElement("button");
    read.type = "button"; read.dataset.act = "readLocal";
    read.textContent = "本机朗读";
    tools.insertBefore(read, tools.querySelector('[data-act="copy"]'));
  }
  if (complete) bindMessageMenu(node, m, index, tools);
  const label = complete && messageTimeLabel(m);
  if (label) {
    const time = document.createElement("time");
    time.id = "messageTime-" + index;
    time.dateTime = m.created_at;
    time.textContent = label;
    role.appendChild(time);
    node.setAttribute("aria-describedby", time.id + " messageActionHint");
  }
  const scopeAtRender = messageScope();
  const reactions = tools.querySelector(".msg-reactions");
  const capable = !!m.message_ref && complete;
  reactions.classList.toggle("hidden", !capable);
  tools.querySelector('[data-act="reply"]').classList.toggle("hidden", !capable);
  if (capable) MESSAGE_REACTIONS.forEach((emoji,i) => {
    const b = document.createElement("button"); b.type = "button"; b.dataset.emoji = emoji;
    b.textContent = emoji; b.setAttribute("aria-label", REACTION_NAMES[i]);
    b.onclick = () => reactToMessage(m,index,node,emoji,scopeAtRender);
    reactions.appendChild(b);
  });
  const badge = document.createElement("span"); badge.className = "msg-reaction-badge hidden";
  node.insertBefore(badge, tools); paintReaction(node,m);
  if (m.reply_to && m.reply_to.excerpt) {
    const quote = document.createElement("div"); quote.className = "msg-quote";
    quote.textContent = (m.reply_pending ? "引用待确认 · " : "回复 ") + (m.reply_to.role === "user" ? "我" : "助手") + "：" + m.reply_to.excerpt;
    node.insertBefore(quote,body);
  }
  const retry = tools.querySelector('[data-act="regen"]');
  const replaceAnswer = canReplaceAnswer(index);
  retry.textContent = replaceAnswer ? (historyWriteReceipt?.replacementOffer?.contextPolicy
    ? "按当前对话重新生成" : "重新生成") : "重试回答";
  retry.classList.toggle("hidden", !complete || !(replaceAnswer || canRetryAnswer(index)));
  let feedback = tools.querySelector(".msg-feedback");
  // HTML can remain cached briefly while the new script arrives. Wrap the
  // previous template's exact buttons instead of crashing on a missing node.
  if (!feedback) {
    const good = tools.querySelector('[data-act="good"]'), bad = tools.querySelector('[data-act="bad"]');
    if (good && bad) {
      feedback = document.createElement("details"); feedback.className = "msg-feedback";
      const summary = document.createElement("summary"); summary.textContent = "评价回复";
      summary.setAttribute("aria-label", "评价回复，影响后续回答");
      const controls = document.createElement("div"); controls.className = "msg-feedback-controls";
      controls.setAttribute("role", "group"); controls.setAttribute("aria-label", "评价回复");
      const caution = document.createElement("p"); caution.textContent = "用于改进后续回答";
      tools.insertBefore(feedback, good);
      controls.append(caution, good, bad); feedback.append(summary, controls);
    }
  }
  if (feedback) {
    feedback.classList.toggle("hidden", !complete || m.role !== "assistant" ||
      isServerEvent(m) || !m.message_ref || !m.message_id || m.ref_unverified ||
      !scopeAtRender.sid || !scopeAtRender.owner);
    feedback.querySelectorAll("button[data-act]").forEach(b => {
      const selected = m.feedback === (b.dataset.act === "good" ? 1 : -1);
      b.classList.toggle("on", selected);
      b.setAttribute("aria-pressed", String(selected));
    });
  }
  if (complete && canDownloadAnswer(m)) {
    const download = document.createElement("button");
    download.type = "button";
    download.dataset.act = "downloadAnswer";
    download.textContent = "下载回答";
    tools.appendChild(download);
    const editCopy = document.createElement("button");
    editCopy.type = "button";
    editCopy.dataset.act = "editAnswerCopy";
    editCopy.textContent = "编辑文稿副本";
    tools.appendChild(editCopy);
  }
  tools.querySelectorAll("button[data-act]").forEach((btn) => {
    btn.onclick = () => onTool(btn.dataset.act, index, btn, m, scopeAtRender);
  });

  node.dataset.index = String(index);
  if (m.role === "user" && m.message_ref) {
    const draft = answeredEditDrafts.get(answeredEditKey(messageScope(), m.message_ref));
    if (draft) mountAnsweredEditDraft(node, index, m, draft);
  }
  if (state.answerCopyDraft) mountAnswerCopyEditor(node, index, m);
  return node;
}

// A selected, confirmed assistant reply can be saved as an ordinary local
// Markdown document. Never call a model, issue a ticket or include other rows.
function canDownloadAnswer(m) {
  return !!m && m.role === "assistant" && !m.transient && !m.ref_unverified &&
    !!m.message_ref && !!m.message_id && !isServerEvent(m) &&
    typeof m.content === "string" && !!m.content.trim() && m.content.length <= 200000 &&
    !/[\uD800-\uDFFF]/u.test(m.content) &&
    typeof SHELL !== "undefined" && !SHELL.present && typeof window !== "undefined" &&
    typeof window.AssistantShell === "undefined" &&
    typeof Blob === "function" && typeof URL.createObjectURL === "function" &&
    typeof URL.revokeObjectURL === "function" && "download" in document.createElement("a");
}
function downloadAnswerFile(content) {
  let url = null, anchor = null;
  try {
    url = URL.createObjectURL(new Blob([content], {type:"text/markdown;charset=utf-8"}));
    anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = "Fenver-回答.md";
    anchor.rel = "noopener noreferrer";
    anchor.hidden = true;
    document.body.appendChild(anchor);
    anchor.click();
    // Do not revoke synchronously: some browsers start reading after click.
    const accepted = url;
    setTimeout(() => URL.revokeObjectURL(accepted), 30000);
    url = null;
    return true;
  } catch (_) {
    return false;
  } finally {
    anchor?.remove();
    if (url !== null) URL.revokeObjectURL(url);
  }
}

// A temporary document copy is separate from ordinary history and composer
// drafts. It has no save/sync/send operation and never changes the original.
function sameAnswerCopyRow(draft, row) {
  return !!draft && !!row && sameComposerRoute(draft.route) &&
    canDownloadAnswer(row) && row.message_ref === draft.ref &&
    row.message_id === draft.id && row.content === draft.source;
}
function retireAnswerCopyEditor() {
  const old = state.answerCopyDraft;
  state.answerCopyDraft = null;
  if (old?.panel) {
    const box = old.panel.querySelector(".edit-box");
    if (box) box.value = "";
    old.panel.remove();
  }
}
function beginAnswerCopyEdit(node, index, row, scope) {
  const route = composerScope();
  if (!node?.isConnected || !scope || !sameMessageScope(scope) ||
      !sameComposerScope(route) || state.composerAuthBlocked || state.switching ||
      state.streaming || document.visibilityState === "hidden" ||
      state.messages[index] !== row || !canDownloadAnswer(row)) return false;
  if (state.answerCopyDraft) {
    if (sameAnswerCopyRow(state.answerCopyDraft, row)) {
      const box = state.answerCopyDraft.panel?.querySelector(".edit-box");
      if (box?.isConnected) { closeMessageMenu(); box.focus(); return true; }
    }
    setStatus("请先下载或取消正在编辑的文稿。", true);
    return false;
  }
  closeMessageMenu();
  state.answerCopyDraft = {route, ref:row.message_ref, id:row.message_id,
    source:row.content, text:row.content, panel:null};
  const box = mountAnswerCopyEditor(node, index, row);
  box?.focus();
  return !!box;
}
function mountAnswerCopyEditor(node, index, row) {
  const draft = state.answerCopyDraft;
  if (!sameAnswerCopyRow(draft, row)) return null;
  const panel = document.createElement("div");
  panel.className = "answered-edit-draft answer-copy-editor";
  panel.setAttribute("role", "group");
  panel.setAttribute("aria-label", "临时文稿副本");
  const note = document.createElement("p");
  note.textContent = "只编辑本页副本，不修改原回答。请在换会话或刷新前下载。";
  const box = document.createElement("textarea");
  box.className = "edit-box"; box.rows = 8; box.maxLength = 200000;
  box.value = draft.text;
  box.setAttribute("aria-label", "编辑文稿副本");
  const save = document.createElement("button"), dismiss = document.createElement("button");
  save.type = dismiss.type = "button";
  save.className = "btn btn-small btn-primary"; dismiss.className = "btn btn-small btn-ghost";
  save.textContent = "下载文稿"; dismiss.textContent = "取消编辑";
  // Check both the live scope and the exact mounted panel. A stale callback
  // from a replaced DOM cannot read/export the new editor or its contents.
  const current = () => state.answerCopyDraft === draft && draft.panel === panel &&
    node.isConnected && panel.isConnected && state.messages[index] === row &&
    sameAnswerCopyRow(draft, row) && sameComposerScope(draft.route) &&
    !state.composerAuthBlocked && !state.switching && document.visibilityState !== "hidden";
  box.oninput = () => { if (current()) draft.text = box.value; };
  save.onclick = () => {
    if (!current() || state.streaming) return;
    const text = box.value;
    if (typeof text !== "string" || !text.trim() || text.length > 200000 ||
        /[\uD800-\uDFFF]/u.test(text)) {
      setStatus("文稿为空、过长或含无效字符，请检查后重试。", true); return;
    }
    draft.text = text;
    if (downloadAnswerFile(text)) setStatus("已交给浏览器下载，原回答未改变。");
    else setStatus("未能下载文稿，编辑内容仍保留。", true);
  };
  dismiss.onclick = () => {
    if (!current()) return;
    retireAnswerCopyEditor(); node.focus?.({preventScroll:true});
  };
  panel.append(note,box,save,dismiss);
  node.appendChild(panel);
  draft.panel = panel;
  return box;
}

function scrollBottom() {
  const host = $("messages");
  host.scrollTop = host.scrollHeight;
}

/* ---------------- 消息操作 ---------------- */
async function onTool(act, index, btn, expected, scope) {
  const m = state.messages[index];
  if (!m || (scope && !sameMessageScope(scope)) || (expected && expected !== m) || !btn.isConnected || state.streaming || m.transient) return;
  if ((act === "edit" || act === "del") && m.role !== "user") return;
  if (act === "regen" && !canRetryAnswer(index) && !canReplaceAnswer(index)) return;
  if (act === "edit" && !canEditLastUser(index) && !canEditAnsweredUser(index)) return;
  if ((m.task_result_id || m.automation_id || m.automation_event_id) && ["regen","good","bad"].includes(act)) return;
  if (["edit","del","regen","reply"].includes(act) && !requireConfirmedHistory()) return;
  if (act === "reply") { quoteMessage(m, btn.closest(".msg")); }
  else if (act === "select") {
    const body = btn.closest(".msg")?.querySelector(".msg-body");
    const selected = window.getSelection();
    if (!body || !selected) return;
    closeMessageMenu();
    const range = document.createRange(); range.selectNodeContents(body);
    selected.removeAllRanges(); selected.addRange(range);
  }
  else if (act === "readLocal") {
    const reader = globalThis.FenverReadAloud;
    if (!reader?.supported() || m.role !== "assistant" || isServerEvent(m) ||
        m.ref_unverified || voice.armed || voice.active) return;
    const route = composerScope();
    const current = () => sameComposerRoute(route) && !state.composerAuthBlocked && !state.switching &&
      state.messages[index] === m && !state.streaming && !m.transient &&
      btn.isConnected && document.visibilityState !== "hidden";
    const stopControl = $("readAloudStop");
    const showStop = show => {
      if (stopControl) {
        stopControl.hidden = !show;
        stopControl.classList.toggle("hidden", !show);
        stopControl.onclick = show ? () => reader.stop() : null;
      }
    };
    const failures = {
      no_local_voice: "当前设备没有可用的本机朗读语音，不会改用联网语音。",
      invalid: "这条回答为空或过长，暂不能朗读。",
      error: "本机朗读未能继续，请稍后重试。",
      unavailable: "这台设备暂不支持本机朗读。"
    };
    const result = reader.start(m, m.content, current, reason => {
      if (btn.isConnected) btn.textContent = "本机朗读";
      showStop(false);
      if (current() && failures[reason]) setStatus(failures[reason], true);
    });
    if (result === "started") {
      btn.textContent = "停止朗读";
      showStop(true);
    }
    else if (failures[result]) setStatus(failures[result], true);
  }
  else if (act === "editAnswerCopy") {
    if (!scope || expected !== m) return;
    beginAnswerCopyEdit(btn.closest(".msg"), index, m, scope);
  }
  else if (act === "downloadAnswer") {
    // The button's rendered identity and current confirmed account/session
    // must still match; never export a pending or stale row.
    const route = composerScope();
    if (!scope || expected !== m || !sameComposerScope(route) ||
        state.composerAuthBlocked || state.switching ||
        document.visibilityState === "hidden" || !canDownloadAnswer(m)) return;
    if (downloadAnswerFile(m.content)) setStatus("已交给浏览器下载。");
    else setStatus("未能下载这条回答，请稍后重试。", true);
  }
  else if (act === "copy") {
    try { await navigator.clipboard.writeText(m.content); btn.textContent = "已复制"; }
    catch (_) { btn.textContent = "失败"; }
    setTimeout(() => { btn.textContent = "复制"; }, 1500);
  } else if (act === "del") {
    const scope = messageScope();
    if (!await replaceMessages(state.messages.filter((_, i) => i !== index))) return;
    if (!sameMessageScope(scope) || state.messages[index] !== m) return;
    state.messages.splice(index, 1);
    await refreshMessageMeta(scope,state.messages);
    if (!sameMessageScope(scope)) return;
    if (replyDraft && replyDraft.ref === m.message_ref) clearReplyDraft();
    renderMessages();
  } else if (act === "regen") {
    if (canReplaceAnswer(index)) await regenerateAnswered(index);
    else await regenerate(index);
  } else if (act === "edit") {
    if (canEditAnsweredUser(index)) openAnsweredEdit(index);
    else await editMessage(index, btn);
  } else if (act === "good" || act === "bad") {
    // Ratings change later answers; a visible reaction must never imply
    // consent to that separate write. The user opens this disclosure first.
    if (!btn.closest("details.msg-feedback")?.open) return;
    await sendFeedback(index, act === "good" ? 1 : -1, btn);
  }
}

// Editing is an explicit save only. Never truncate an answer or a task event.
function canEditLastUser(index) {
  const m = state.messages[index];
  return index === state.messages.length - 1 && m?.role === "user" && !isServerEvent(m) &&
    !m.attachments?.length && !m.content.includes("[附件]") && !m.reply_to;
}
function answeredEditKey(scope, ref) {
  return JSON.stringify([scope.owner, scope.sid, ref]);
}
function validAnsweredEdit(text, previous) {
  return typeof text === "string" && !!text && text === text.trim() && text !== previous &&
    [...text].length <= 32000 && !text.includes("[附件]") && !/[\uD800-\uDFFF]/u.test(text);
}
function mountAnsweredEditDraft(node, index, expected, draft) {
  const scope = messageScope(), key = answeredEditKey(scope, expected.message_ref);
  const panel = document.createElement("div");
  panel.className = "answered-edit-draft";
  const box = document.createElement("textarea");
  box.className = "edit-box";
  box.rows = 3;
  box.value = draft.text;
  box.setAttribute("aria-label","编辑消息草稿");
  const save = document.createElement("button"), dismiss = document.createElement("button");
  save.type = dismiss.type = "button";
  save.className = "btn btn-small btn-primary";
  dismiss.className = "btn btn-small btn-ghost";
  save.textContent = "保存并重新生成"; dismiss.textContent = "取消编辑";
  const current = () => sameMessageScope(scope) && state.messages[index] === expected &&
    answeredEditDrafts.get(key) === draft && !state.streaming && node.isConnected;
  box.readOnly = state.streaming;
  box.oninput = () => { if(current()) draft.text = box.value; };
  const commit = async () => {
    if (!current()) return;
    draft.text = box.value; // retain even if the offer or operation fails
    if (!canEditAnsweredUser(index) || !requireConfirmedHistory()) {
      setStatus("编辑资格未确认，请刷新会话后再继续",true); return;
    }
    if (!validAnsweredEdit(draft.text.trim(), expected.content)) {
      setStatus("请输入不同的有效纯文本",true); return;
    }
    box.readOnly = save.disabled = dismiss.disabled = true;
    await regenerateAnswered(historyWriteReceipt.editOffer.answerIndex, draft);
    if (current()) box.readOnly = save.disabled = dismiss.disabled = false;
  };
  save.onclick = commit;
  dismiss.onclick = () => { if(current()){answeredEditDrafts.delete(key);panel.remove();} };
  box.onkeydown = e => { if(e.key === "Escape"){e.preventDefault();dismiss.onclick();} };
  panel.appendChild(box);panel.appendChild(save);panel.appendChild(dismiss);
  node.appendChild(panel);
  return box;
}
// When an uncertain operation is later refreshed to a different canonical ref,
// keep the user's unsent text reachable without turning it into a new send.
function mountOrphanedAnsweredEditDrafts(host) {
  const scope = messageScope();
  for (const draft of answeredEditDrafts.values()) {
    if (draft.owner !== scope.owner || draft.sid !== scope.sid ||
        state.messages.some(m=>m.message_ref===draft.userRef)) continue;
    const panel = document.createElement("div"), box = document.createElement("textarea");
    const dismiss = document.createElement("button"), label = document.createElement("div");
    panel.className = "answered-edit-draft";
    label.textContent = "未确认的编辑草稿";
    box.className = "edit-box"; box.rows = 3; box.value = draft.text;
    box.setAttribute("aria-label","未确认的编辑草稿"); box.readOnly = true;
    dismiss.type = "button"; dismiss.className = "btn btn-small btn-ghost";
    dismiss.textContent = "丢弃草稿";
    dismiss.onclick = () => {
      if (sameMessageScope(scope) && answeredEditDrafts.get(draft.key)===draft) {
        answeredEditDrafts.delete(draft.key);panel.remove();
      }
    };
    panel.appendChild(label);panel.appendChild(box);panel.appendChild(dismiss);
    host.appendChild(panel);
  }
}
function openAnsweredEdit(index) {
  if (!canEditAnsweredUser(index) || !requireConfirmedHistory()) return;
  const scope = messageScope(), user = state.messages[index];
  const key = answeredEditKey(scope,user.message_ref);
  closeMessageMenu();
  if (!answeredEditDrafts.has(key)) {
    answeredEditDrafts.set(key,{key, owner:scope.owner,sid:scope.sid,userRef:user.message_ref,text:user.content});
  }
  const node = $("messages").querySelector(`.msg[data-index="${index}"]`);
  if (!node) { renderMessages(); return; }
  const box = node.querySelector(".answered-edit-draft textarea") ||
    mountAnsweredEditDraft(node,index,user,answeredEditDrafts.get(key));
  box.focus?.({preventScroll:true});
}
async function editMessage(index, btn) {
  const expected = state.messages[index];
  if (!canEditLastUser(index) || state.streaming || !requireConfirmedHistory()) return;
  const sid = pref.sessionId, owner = pref.userId;
  const node = $("messages").querySelector(`.msg[data-index="${index}"]`);
  if (!node) return;
  node.querySelector('[data-act="regen"]')?.classList?.add("hidden");
  const body = node.querySelector(".msg-body");
  body.innerHTML = "";
  const box = document.createElement("textarea");
  box.className = "edit-box";
  box.rows = 3;
  box.value = state.messages[index].content;
  body.appendChild(box);
  box.focus();

  const commit = async (save) => {
    if (state.messages[index] !== expected || pref.sessionId !== sid || pref.userId !== owner || state.streaming) return;
    if (!save) { renderMessages(); return; }
    const text = box.value.trim();
    if (!text || text === expected.content) { renderMessages(); return; }
    if (!requireConfirmedHistory()) return;
    const scope = messageScope();
    if (!canEditLastUser(index)) return;
    const next = state.messages.slice();
    next[index] = editedUserMessage(expected,text);
    if (!await replaceMessages(next)) return;
    if (!sameMessageScope(scope) || state.messages[index] !== expected || pref.sessionId !== sid || pref.userId !== owner) return;
    clearReplyDraft();
    state.messages = next;
    await refreshMessageMeta(scope,next);
    if (!sameMessageScope(scope) || state.messages !== next) return;
    renderMessages();
    setStatus("已保存修改，未发送");
  };

  box.onkeydown = (e) => {
    if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); commit(true); }
    if (e.key === "Escape") commit(false);
  };
  btn.textContent = "保存";
  btn.onclick = () => commit(true);
}

function releaseRegeneration(job) {
  if (state.regeneration !== job) return;
  state.regeneration = null;
  job.controller.abort();
  job.node.remove();
  if (state.controller !== job.controller) return;
  state.controller = null;
  state.streaming = false;
  $("messages")?.setAttribute?.("aria-busy", String(state.streaming));
  $("stopBtn").classList.add("hidden");
  $("sendBtn").classList.remove("hidden");
  updateSendEnabled();
}

async function regenerate(index) {
  if (!requireConfirmedHistory() || !canRetryAnswer(index)) return;
  const scope = messageScope(), snapshot = state.messages, target = snapshot[index];
  const holder = { role: "assistant", content: "", transient: true };
  const controller = new AbortController();
  const node = messageNode(holder, snapshot.length);
  const body = node.querySelector(".msg-body");
  const job = { controller, node, lastEventId: "", stopping: false, finished: false };
  const signature = historyWriteReceipt.signature;
  const current = () => state.regeneration === job && state.controller === controller &&
    sameMessageScope(scope) && !controller.signal.aborted && state.messages === snapshot;
  const opts = {
    sessionId: scope.sid, expectedOwner: scope.owner, userMessageRef: target.message_ref,
    operationId: crypto.randomUUID(), baseRevision: confirmedHistoryRevision(scope, snapshot),
    signal: controller.signal, scopeCurrent: current,
    onCursor: cursor => {
      job.lastEventId = cursor;
      if (job.stopPending && current()) {
        job.stopPending = false;
        void stop();
      }
    },
    onStatus: text => { if (current()) setStatus(text); },
  };
  job.opts = opts;
  historyWriteReceipt = null;
  state.regeneration = job;
  state.controller = controller;
  state.streaming = true;
  $("messages")?.setAttribute?.("aria-busy", String(state.streaming));
  closeMessageMenu();
  $("sendBtn").classList.add("hidden");
  $("stopBtn").classList.remove("hidden");
  setStatus("正在重试回答…");
  body.classList.add("is-streaming");
  $("messages").querySelector(".messages-inner").appendChild(node);
  scrollBottom();
  let confirmed = false, cancelled = false;
  try {
    const done = await API.streamRegeneration(opts, text => {
      if (!current()) return;
      holder.content += text;
      body.textContent = holder.content;
      scrollBottom();
    });
    if (!current()) return;
    if (signature !== historyWriteSignature(snapshot)) throw Error("历史已变化");
    job.finished = true;
    cancelled = done.status === "cancelled";
    holder.content = body.textContent = done.full_text;
    confirmed = await persistCurrent(scope, snapshot, holder, target,
      { userRef: opts.userMessageRef, messageId: done.message_id }, done, { regeneration: true }, current);
  } catch (_) {
    // No new operation, ordinary send, or full-history write on uncertain delivery.
  } finally {
    const visible = current() || (confirmed && state.regeneration === job && sameMessageScope(scope));
    releaseRegeneration(job);
    if (visible) {
      if (!confirmed) target.ref_unverified = true;
      renderMessages();
      setStatus(confirmed ? (cancelled ? "已停止重试" : "") : "重试结果未确认，请刷新会话；不要重发", !confirmed);
    }
  }
}

// A V2 operation consumes one exact read-only eligibility offer. The old
// answer remains in state and on screen until a fresh canonical GET proves
// replacement of that same slot. Never PUT history or send a new user turn.
async function regenerateAnswered(index, editDraft = null) {
  const edit = editDraft !== null;
  if (!requireConfirmedHistory() || (edit
      ? !canEditAnsweredUser(historyWriteReceipt?.editOffer?.userIndex)
      : !canReplaceAnswer(index))) return;
  const receipt = historyWriteReceipt, offer = edit ? receipt.editOffer : receipt.replacementOffer;
  const scope = receipt.scope, snapshot = receipt.snapshot, target = snapshot[index];
  const before = receipt.replacementRows;
  const editedContent = edit ? editDraft.text.trim() : null;
  if (edit && (offer.answerIndex !== index || offer.userRef !== editDraft.userRef ||
      answeredEditDrafts.get(answeredEditKey(scope,offer.userRef)) !== editDraft ||
      !validAnsweredEdit(editedContent,before[offer.userIndex].content))) return;
  const fresh = offer.contextPolicy === "current-transcript-no-tools-no-memory";
  if (offer.contextPolicy && !fresh) return;
  if (fresh) {
    // Explicit, per-operation consent: this is not replay of the hidden context.
    if (!window.confirm("仅根据当前对话文字生成新回答，不读取长期记忆和个人偏好，也不调用工具。继续吗？")) return;
    if (!currentReplacementReceipt(receipt) || (edit ? receipt.editOffer : receipt.replacementOffer) !== offer ||
        state.streaming) return;
  }
  const controller = new AbortController();
  const holder = {role:"assistant",content:"",transient:true};
  const node = messageNode(holder, snapshot.length);
  const body = node.querySelector(".msg-body");
  const job = {controller,node,lastEventId:"",stopping:false,finished:false,replacement:true,userEdit:edit,freshContext:fresh};
  const current = () => state.regeneration===job && state.controller===controller &&
    sameMessageScope(scope) && !controller.signal.aborted && state.messages===snapshot &&
    receipt.replacementSignature===answerReplacementSignature(snapshot);
  const opts = {sessionId:scope.sid, expectedOwner:scope.owner, userMessageRef:offer.userRef,
    assistantMessageRef:offer.answerRef, operationId:crypto.randomUUID(), baseRevision:receipt.revision,
    ...(edit ? {content:editedContent} : {}), ...(fresh ? {contextPolicy:offer.contextPolicy} : {}),
    signal:controller.signal,scopeCurrent:current,
    onCursor:cursor=>{job.lastEventId=cursor; if(job.stopPending && current()){
      job.stopPending=false; void stop();
    }},
    onStatus:text=>{if(current())setStatus(text);}};
  job.opts=opts;
  historyWriteReceipt=null;
  state.regeneration=job;state.controller=controller;state.streaming=true;
  $("messages")?.setAttribute?.("aria-busy", String(state.streaming));
  closeMessageMenu();
  $("sendBtn").classList.add("hidden");$("stopBtn").classList.remove("hidden");
  setStatus(edit ? "正在保存并重新生成…" : "正在重新生成回答…");
  body.classList.add("is-streaming");
  $("messages").querySelector(".messages-inner").appendChild(node);
  scrollBottom();
  let confirmed=false,cancelled=false;
  try {
    const done=await (fresh ? (edit ? API.streamCurrentChatEdit : API.streamCurrentChat)
      : edit ? API.streamUserEdit : API.streamAnswerReplacement)(opts,text=>{
      if(!current())return;
      holder.content+=text;body.textContent=holder.content;scrollBottom();
    });
    if(!current())return;
    job.finished=true;cancelled=done.status==="cancelled";
    const full=await API.getAnswerReplacementHistory(opts);
    if(!current())return;
    const rows=full.messages;
    if (rows.length!==before.length) throw Error("历史已变化");
    if(cancelled) {
      if(canonicalRowString(rows)!==canonicalRowString(before) ||
          full.historyRevision!==receipt.revision) throw Error("取消未确认");
      confirmed=true;
      rememberHistoryRevision(scope,snapshot,full);
    } else {
      const newAnswer=rows[index];
      const uuid4=v=>typeof v==="string" &&
        /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/.test(v);
      const newUser = edit ? rows[offer.userIndex] : null;
      if (edit && (!newUser || newUser.role !== "user" || isServerEvent(newUser) ||
          newUser.content !== editedContent || !uuid4(newUser.message_ref) ||
          newUser.message_id != null || newUser.source_provider_id !== before[offer.userIndex].source_provider_id ||
          before.some(r=>[r.message_ref,r.message_id].includes(newUser.message_ref)) ||
          newUser.message_ref === newAnswer?.message_ref || newUser.message_ref === newAnswer?.message_id ||
          newUser.reply_to || newUser.reply_user_ref || newUser.attachments || newUser.reaction))
        throw Error("编辑未确认");
      if(full.historyRevision===receipt.revision || !newAnswer || newAnswer.role!=="assistant" ||
          isServerEvent(newAnswer) || newAnswer.message_id!==done.message_id ||
          !uuid4(newAnswer.message_id) || !uuid4(newAnswer.message_ref) ||
          before.some(r=>[r.message_ref,r.message_id].includes(newAnswer.message_ref) ||
            [r.message_ref,r.message_id].includes(newAnswer.message_id)) ||
          newAnswer.content!==done.full_text || !done.full_text.trim() ||
          newAnswer.reply_to || newAnswer.reply_user_ref || newAnswer.attachments || newAnswer.reaction ||
          rows.some((r,i)=>i!==index && (!edit || i!==offer.userIndex) &&
            canonicalRowString(r)!==canonicalRowString(before[i])))
        throw Error("替换未确认");
      const projected=snapshot.slice();
      projected[index]=projectCanonicalWebRow(newAnswer);
      if(edit) projected[offer.userIndex]=projectCanonicalWebRow(newUser);
      if(!current())return;
      state.messages=projected;
      if(edit) answeredEditDrafts.delete(editDraft.key);
      confirmed=true;
      if(replyDraft?.ref===offer.answerRef || (edit && replyDraft?.ref===offer.userRef))clearReplyDraft(); // old target no longer exists
      rememberHistoryRevision(scope,projected,full);
    }
  } catch (_) { /* do not retry with a new operation or modify old history */ }
  finally {
    const visible=current() || (confirmed && state.regeneration===job && sameMessageScope(scope));
    releaseRegeneration(job);
    if(visible){
      if(!confirmed){
        target.ref_unverified=true;
        if(edit) snapshot[offer.userIndex].ref_unverified=true;
      }
      renderMessages();
      setStatus(confirmed ? (cancelled ? (edit ? "已取消保存，草稿保留" : "已停止重新生成") : "") :
        (edit ? "编辑结果未确认，草稿保留，请刷新会话；不要重发" : "重新生成结果未确认，请刷新会话；不要重发"),!confirmed);
    }
  }
}

async function streamInto() {
  const holder = { role: "assistant", content: "", trace: [] };
  state.messages.push(holder);
  renderMessages();
  const route = composerScope(), sidAtSend = route.sid, userAtSend = route.owner;
  const result = await runStream(holder);
  if (!sameComposerScope(route)) return false;
  maybeRelay(result,sidAtSend,userAtSend);
  return true;
}

async function replaceMessages(list) {
  if (!pref.sessionId || !requireConfirmedHistory()) return false;
  const scope = messageScope(), snapshot = state.messages;
  const snapshotSignature = historyWriteSignature(snapshot);
  const baseRevision = confirmedHistoryRevision(scope,snapshot);
  if (!baseRevision) { setStatus("历史版本尚未确认，无法安全修改；请保留编辑内容并重新打开会话",true); return false; }
  if (hasUnsafeHistory(list)) { setStatus("消息历史尚未核对，请重新打开会话",true); return false; }
  const payload = list
    .filter((m) => !m.transient)
    .map(({ role, content, message_id, memory_ids, model, trace, message_ref }) => {
      const out = { role, content };
      if (message_id) out.message_id = message_id;
      // 只交权威 GET 带回的引用作为既有行匹配提示；反应和引用内容由服务端保管。
      if (typeof message_ref === "string" && message_ref) out.message_ref = message_ref;
      if (memory_ids) out.memory_ids = memory_ids;
      if (model) out.model = model;
      // 整份历史回写是 PUT 全量替换：这一句不带 trace，服务端落好的过程留痕就在
      // 每一次保存之后被抹平（v0.29.0 落盘回放的那半条命在这里）。空数组不发——
      // 发出去等于用「没有过程」覆盖掉服务端那一份紧凑 trace。
      if (Array.isArray(trace) && trace.length) out.trace = trace;
      return out;
    });
  // Consume before sending: duplicate clicks, lost ACKs and stale writes cannot reuse the token.
  historyWriteReceipt = null;
  try {
    await API.replaceMessages(scope.sid, payload, baseRevision);
    return sameMessageScope(scope) && snapshot === state.messages && snapshotSignature === historyWriteSignature(snapshot);
  } catch (e) {
    if (!sameMessageScope(scope) || snapshot !== state.messages) return false;
    if (e.status === 409) setStatus("会话已在其他位置更新，修改未保存；请保留编辑内容并重新打开会话", true);
    else if (!needsAuth(e)) setStatus("修改结果未确认，请保留编辑内容并重新打开会话", true);
    return false;
  }
}

/* ---------------- 发送与流式 ----------------
 * send 对调用方回布尔："这一轮真的开始了"或"忙时已被队列接住"= true；
 * 无文本/无 provider/ensureSession 失败/队列满等早退 = false。
 * 自动接力（maybeRelay）拿到 false 必须把条目放回原会话——
 * false 意味着原文哪儿都没去，静默吞掉就是丢用户的消息。 */
async function send(text) {
  return sendComposerIntent(text, null);
}
async function sendComposerIntent(text, queuedItem) {
  text = (text || "").trim();
  if (!requireConfirmedHistory()) return false;
  const scope = composerScope();
  if (!sameComposerScope(scope) || state.composerPreparing || state.regeneration ||
      (!queuedItem && typeof attachmentDraftReady === "function" && !attachmentDraftReady(scope)) ||
      (typeof attachmentOperationsBusy === "function" && attachmentOperationsBusy())) return false;
  const inputAtSend = $("input").value;
  const attachments = (queuedItem ? queuedItem.attachments || [] : state.pending).slice();
  if (!text && !attachments.length) return false;
  globalThis.FenverReadAloud?.stop();
  if (replyDraft && !sameMessageScope(replyDraft)) clearReplyDraft();
  const draftAtSend = queuedItem ? null : replyDraft;
  if (draftAtSend && attachments.length) { setStatus("引用回复暂不支持同时发送附件，请移除附件或取消引用",true); return false; }
  if (queuedItem && (state.streaming || state.pendingDispatch?.item !== queuedItem ||
      !sameComposerScope(state.pendingDispatch.route))) return false;
  const backlog = !queuedItem && (state.streaming || queueFor(scope.sid).items.length > 0 ||
    queueFor(scope.sid).sendingId !== null);
  if (backlog && draftAtSend) return false;
  if (backlog) {
    const paused = queueFor(scope.sid).paused && queueFor(scope.sid).items.length > 0;
    const item = { id: `q_${Date.now()}_${Math.random().toString(16).slice(2)}`,
                   text, attachments, model: (currentProvider() || {}).name || "",
                   k: Math.round(estimateTokens(text) / 1000) + 1 };
    if (!enqueueQueueItem(scope.sid,item)) {setStatus("待发送消息较多，请稍后再发",true);return false;}
    if (paused) pauseQueue(scope.sid,true);
    // Retire only the accepted attachment draft; queue owns the original refs.
    // Keep blob URLs alive until the queue actually dispatches/discards them.
    if (typeof retireAttachmentOperations === "function") retireAttachmentOperations();
    state.pending = []; $("attRow").innerHTML = "";
    if ($("input").value === inputAtSend && inputAtSend.trim() === text) {
      $("input").value = ""; autosize($("input"));
    }
    updateSendEnabled();renderQueueStrip();renderContextRing();
    if (!state.streaming && !paused && queueFor(scope.sid).sendingId === null)
      maybeRelay({normal:true},scope.sid,scope.owner);
    return true;
  }

  const ticket = { scope };
  state.composerPreparing = ticket;
  updateSendEnabled();
  let route = scope, admitted = false;
  let userRow = null;
  const current = () => state.composerPreparing === ticket && sameComposerScope(route);
  try {
    if (!state.providers.length) {
      try { await loadModels(); } catch (_) {}
    }
    if (!current()) return false;
    if (!currentProvider()) {
      if (isAdmin()) {
        setStatus("当前没有可用模型，请在「设置 → 模型服务」中配置",true);
        openSettings("providers");
      } else setStatus("当前没有可用模型",true);
      return false;
    }
    if (!route.sid) {
      const created = await ensureSession(route);
      if (!created || state.composerPreparing !== ticket || !sameComposerScope(created)) return false;
      route = created;
    }
    if (!current() || !requireConfirmedHistory() || state.regeneration ||
        (!queuedItem && typeof attachmentDraftReady === "function" && !attachmentDraftReady(route)) ||
        state.streaming || (!queuedItem && (typeof attachmentOperationsBusy === "function" && attachmentOperationsBusy()))) return false;
    // A changing input is not authority to send new attachments. Preserve the
    // draft on any mismatch, rather than consuming the new selection.
    if (!queuedItem && (attachments.length !== state.pending.length ||
        attachments.some((a,i) => a !== state.pending[i]))) return false;
    if (draftAtSend && (replyDraft !== draftAtSend || !sameMessageScope(draftAtSend))) return false;
    const reply = draftAtSend && state.messages.some(m => m.message_ref === draftAtSend.ref)
      ? { message_ref: draftAtSend.ref, role: draftAtSend.role, excerpt: draftAtSend.excerpt } : null;
    if (draftAtSend && !reply) { clearReplyDraft(); setStatus("引用已失效，请重新选择",true); return false; }
    if (queuedItem && replyDraft) return false;
    const atts = attachments.map(a => ({ id:a.id,name:a.name,kind:a.kind,size:a.size,url:a.url }));
    userRow = {role:"user",content:text,attachments:atts,reply_to:reply,reply_pending:!!reply};
    state.messages.push(userRow);
    admitted = true;
    if (queuedItem && state.pendingDispatch?.item === queuedItem) state.pendingDispatch=null;
    if (!queuedItem) {
      clearReplyDraft(); clearPending();
      if ($("input").value === inputAtSend && inputAtSend.trim() === text) {
      $("input").value = ""; autosize($("input"));
    }
    }
    renderMessages();
    // No yield between accepting the immutable draft and reserving the stream.
    // The ordinary stream captures this same route/owner before its first fetch.
    state.composerPreparing = null;
    await streamInto();
    return true;
  } catch (e) {
    if (admitted) {
      // The user row is already accepted. No false return may requeue and
      // automatically repeat a possibly paid request.
      if (sameComposerRoute(route) && state.messages.includes(userRow)) {
        userRow.ref_unverified = true;
        state.composerReady = null;
        updateSendEnabled();
        setStatus("发送结果未确认，请重新打开会话；不会重发",true);
      }
      return true;
    }
    if (current() && !needsAuth(e)) setStatus("发送准备失败，草稿已保留：" + e.message,true);
    return false;
  } finally {
    if (state.composerPreparing === ticket) {
      state.composerPreparing = null;
      updateSendEnabled();
    }
  }
}

/* 触屏那一侧发完问题把输入框焦点交出去，软键盘随之收起；桌面留着焦点，下一句直接打字。
 * 判据用 (hover: none) and (pointer: coarse) 而不是"有没有 touch 事件"：带触屏的笔记本
 * 用鼠标打字时收键盘纯属添乱。认不到 matchMedia 的老 WebView 退回 maxTouchPoints。 */
function isTouchPrimary() {
  try {
    if (typeof window !== "undefined" && typeof window.matchMedia === "function") {
      return !!window.matchMedia("(hover: none) and (pointer: coarse)").matches;
    }
  } catch (_) { /* 老 WebView 没有 matchMedia：落到下面那条兜底 */ }
  const points = (typeof navigator !== "undefined" && navigator.maxTouchPoints) || 0;
  return points > 0;
}

function stashKeyboardAfterSend() {
  if (!isTouchPrimary()) return;
  const el = $("input");
  if (el && typeof el.blur === "function") el.blur();
}

// 流式重画的节流窗口（ms）：v0.39 性能 A 包把 runStream 的 rAF 闸门换成固定
// 定时器——paint 现在只做一行 textContent + 过程面板重画，50ms 的"手感延迟"
// 换掉逐帧重排；判据见 backend/tests/test_v0390_stream_perf_contract.py。
const STREAM_PAINT_MS = 50;

async function runStream(holder) {
  state.streaming = true;
  $("messages")?.setAttribute?.("aria-busy", String(state.streaming));
  state.controller = new AbortController();
  const controllerAtSend = state.controller;
  $("sendBtn").classList.remove("hidden");
  $("stopBtn").classList.remove("hidden");
  updateSendEnabled();

  const nodes = $("messages").querySelector(".messages-inner").children;
  const realRows = Array.from(nodes || []).filter(el=>el.classList.contains("msg"));
  const node = realRows[realRows.length-1];
  if (node) node.classList.add("typing");
  const body = node ? node.querySelector(".msg-body") : null;
  // 标记"这里正在流式渲染"：markdown.js 的 highlightPending() 补扫会跳过带
  // data-live 的容器——半截代码块此刻高亮是无效功，流结束后的全量渲染才补。
  // 等权威历史读回并重建后，在 finally 摘除旧节点上的标记：等待期间仍是纯文本。
  // is-streaming 是同一拍的样式开关：流式期 body 只有裸 textContent（见 paint），
  // pre-wrap 由 style.css 挂在这个类上——没有它，整段回答会被压成一行。
  if (body) {
    body.setAttribute("data-live", "1");
    body.classList.add("is-streaming");
  }
  // 过程面板进入"正在进行"态：默认展开、底部挂实时状态条；摘除在下面的 finally 里，
  // 与 .typing / data-live 同一拍，所以一条已经答完的消息不会还在闪。
  holder._traceLive = true;
  // 实时状态条那格秒数自己走：帧可以几十秒不来一条（正在跑的那一步在等结果），
  // 那时 rAF 闸门根本不拍，秒表必须靠这条独立的心跳才不像卡死。
  traceTickStart();
  // v0.30 与原生对齐：发完问题把键盘收掉，人直接看输出，少一次手动收键盘的动作。
  // 原生那边是 stashIme()（clearFocus + 连发压 IME），网页这边 blur() 就够——而且
  // 现网输入框的 blur 监听本来就在键盘收起后清 body 高度，正好走同一条收尾路。
  stashKeyboardAfterSend();

  /* v0.39 性能 A 包：流式期只做纯文本落地。旧形状是每个窗口拍都
     MD.render(整段 content)——重解析 + innerHTML 重建 + 高亮，长回答 O(n²)；
     现在 paint 只写 body.textContent（屏幕上短暂看到原始 Markdown 标记，
     是明说的取舍：排版由 finally 之后 persistCurrent() + renderMessages()
     走 messageNode 的完整 MD.render 一次性补回，字与样式都不丢）。
     闸门从 rAF 换成固定 STREAM_PAINT_MS 的 setTimeout 节流：paint 到点读的是
     最新的 holder.content；终帧抵达时立即补画未显示的正文，不让只读历史对账
     的耗时遮住尾字。finally 取消未决 timer，且 paint 自身核对当前会话/节点。
     滚底仍只在本来贴底时做，上翻阅读不被打断；过程面板共用同一道闸门。 */
  const host = $("messages");
  let pending = 0;
  let paintedContent = null;
  const paint = () => {
    pending = 0;
    if (!body || body.isConnected === false || !streamStillCurrent()) return;
    // 贴底要先于渲染判断：渲染会撑高滚动区，渲染后再算就永远"不贴底"了。
    const stick = host.scrollHeight - host.scrollTop - host.clientHeight < 120;
    // 工具/思考帧常常没有新正文；这时重写整段会多做一次 DOM 变更并中断文本选择。
    if (paintedContent !== holder.content) {
      body.textContent = holder.content;
      paintedContent = holder.content;
    }
    // 过程帧与正文共用这一条节流闸门：帧洪泛最多也就是每窗口重画一次，
    // 而且只补新步、只重画脏掉的那一步。
    paintTrace(node, holder);
    if (stick) host.scrollTop = host.scrollHeight;
  };
  const schedulePaint = () => {
    if (!pending) pending = setTimeout(paint, STREAM_PAINT_MS);
  };

  const lastUser = state.messages[state.messages.length - 2] || {};
  const sent = outbound();
  const attachments = (lastUser.attachments || []).map((a) => a.id);
  // Empty OLD history rows are filtered from context, but the accepted
  // attachment-only current user is the actual last request message.
  if (lastUser.role === "user" && !lastUser.transient && lastUser.content === "" &&
      attachments.length && !(sent[sent.length - 1]?.role === "user" && sent[sent.length - 1].content === ""))
    sent.push({ role: "user", content: "" });
  // 与环/账本/截断同一口径：显示哪条模型与预算，就实发哪条（pref.provider 兜底）。
  const providerId = budgetProviderId();
  // v0.39.x 驾驶舱账本锚点：这一轮"发出去时"的会话、客户端估算与所用模型。
  // done.usage 回来时只写给出发时那个会话（下面 pref.sessionId === sidAtSend 那道闸）——
  // 流还在途人就切了会话/换了模型的话，把 A 轮的用量记到 B 头上，校准就成系统性偏差。
  const sidAtSend = pref.sessionId;
  const scopeAtSend = messageScope();
  const streamStillCurrent = () => state.controller === controllerAtSend && sameMessageScope(scopeAtSend);
  const clientKAtSend = clientContextK().known;
  const providerAtSend = (currentProvider() || {}).id || null;
  let failed = false;
  let aborted = false;
  // resumed：这一轮没有从流里真正"跑完"，而是走了断线取回（cannot_resume / 续不上）。
  // 取回的结果虽然能看，但它不是"模型正常答完"的终帧——接力闸不认它（Task 5 裁定）。
  let resumed = false;
  const snapshotAtSend = state.messages;
  let receipt = null, receiptConflict = false, terminal = null;

  try {
    const done = await API.streamChat(
      { model: providerId, provider: providerId, messages: sent, attachments,
        sessionId: sidAtSend, expectedOwner: scopeAtSend.owner, signal: controllerAtSend.signal,
        replyTo: lastUser.reply_to?.message_ref,
        scopeCurrent: streamStillCurrent,
        // Task 13A：发不发这一格由那一个判据决定，取值用**这一轮真正会用的那条记录**
        // （budgetProviderId 的同一口径），拿到 "" 时 api.js 整格省略。清单在这里现读，
        // 不留"这条记录有几个档"的副本（§5.3）——今天两条现网记录都是 unverified，
        // 所以这一格今天恒为 ""，那是判据不是巧合，锁在 test_v0391_web_cockpit_ui.py。
        thinkingLevel: thinkingLevelForSend(
          state.providers.find((p) => p.id === providerId)),
        // 记住这一轮的 run_id：停止要打服务端取消、断线续播也认它（来自 start 帧/帧元数据）。
        onRun: (runId) => { if (streamStillCurrent()) state.currentRunId = runId; },
        // 断线重连的人话状态直接落状态条；错误码不许裸奔到这一行。
        onStatus: (m) => { if (streamStillCurrent()) setStatus(m); },
        // 看不懂的帧不静默丢：内核已经记了一笔，这里不打断正常收尾。
        onUnknown: () => {},
        // 过程帧（thinking/tool_call/tool_result/search）从这条缝进来：并进 holder.trace
        // 之后挂上同一拍 rAF 重画。onChunk 不变，仍然只吃正文文本。
        onEvent: (evt) => {
          if (!streamStillCurrent()) return;
          if (evt.type === "start" && typeof evt.message_id === "string" && evt.message_id) {
            const next = { messageId: evt.message_id,
              userRef: typeof evt.user_message_ref === "string" && evt.user_message_ref ? evt.user_message_ref : null };
            if (receipt && (receipt.messageId !== next.messageId || receipt.userRef !== next.userRef)) receiptConflict = true;
            else receipt = next;
          }
          // v0.31 审批帧：不进 trace 面板，单独画确认卡片。同一拍 rAF 重画。
          if (evt.type === "approval_request") {
            holder._approval = {
              ticket_id: String(evt.ticket_id || ""),
              tool_name: String(evt.tool_name || ""),
              plan_summary: String(evt.plan_summary || ""),
              expires_at: Number(evt.expires_at) || 0,
              resolved: false,
            };
            paintApproval(node, holder);
            startApprovalExpiry(holder, node);
            return;
          }
          if (accumulateTrace(holder, evt) && node) schedulePaint();
        },
      },
      (chunk) => {
        if (!streamStillCurrent()) return;
        holder.content += chunk;
        if (body) schedulePaint();
      });
    terminal = done;
    if (done && done.message_id) holder.message_id = done.message_id;
    if (done && done.model) holder.model = done.model;
    // done 带回的 usage 落账（含 cancelled 终帧——Task 1 已钉住它也带 billed 部分）。
    // 闸：会话仍是出发时那一个才写；切走了这一轮就不落账，别让用量记到新会话头上。
    if (done && done.usage && pref.sessionId === sidAtSend && streamStillCurrent()) {
      state.lastUsageBySession[sidAtSend] = {
        prompt_tokens: Number(done.usage.prompt_tokens) || 0,
        clientK: clientKAtSend,
        providerId: providerAtSend,
      };
      renderContextRing();
    }
    // done 带回来的那一份 trace 是服务端裁过的权威步序（含 omitted），也是马上要落盘的
    // 形状——拿它覆盖本地累积的那份，屏幕上的过程与重开会话后看到的过程才是同一份。
    if (done && Array.isArray(done.trace) && done.trace.length) holder.trace = done.trace;
    // 被停的流以旧解析器认得的 done 收尾：status=cancelled 说明是"停止"或宽限到点。
    if (done && done.status === "cancelled") {
      aborted = true;
      holder.content = (holder.content || done.full_text || "") + "\n\n_（已停止生成）_";
      if (streamStillCurrent()) setStatus("已停止生成");
    } else if (done && done.status === "cannot_resume") {
      // 这条连接追不上服务端缓冲：去会话里取回已落库的结果，不重发生成。
      // 终态统一只读核对本轮的 receipt；不能猜服务端最后一句属于这轮。
      resumed = true;
    }
  } catch (e) {
    if (e.name === "AbortError") {
      aborted = true;
      holder.content = (holder.content || "") + "\n\n_（已停止生成）_";
      if (streamStillCurrent()) setStatus("已停止生成");
    } else if (e.kind === "error" || e.retryable === false) {
      // 模型真故障：原因已给出，绝不重发整轮去二次付费。
      failed = true;
      holder.transient = true;
      holder.content = holder.content ? holder.content + "\n\n⚠️ " + e.message : "⚠️ " + e.message;
      if (streamStillCurrent() && !needsAuth(e)) setStatus(e.message, true);
    } else if (e.needHistory) {
      // 断线续不上 / 试到上限：从会话历史取回这一轮已经落库的结果，不重发生成。
      // 终态统一只读核对本轮的 receipt；不能猜服务端最后一句属于这轮。
      resumed = true;
    } else {
      // 其余是这一轮请求本身没被服务端接受（如限流）：说句实话，同样不重发整段。
      failed = true;
      holder.transient = true;
      holder.content = "⚠️ " + e.message;
      if (streamStillCurrent() && !needsAuth(e)) setStatus(e.message, true);
    }
  } finally {
    // 未决的那拍要取消：流结束后 renderMessages 会整棵重建消息区，
    // 迟到的 paint 会打到已经摘掉的旧节点上。
    if (pending) { clearTimeout(pending); pending = 0; }
    // 终帧可能在50ms窗口内就到。历史 GET 可能还要等几秒，先补齐这一轮的可见正文。
    if (body && paintedContent !== holder.content && streamStillCurrent()) paint();
    if (state.controller === controllerAtSend) traceTickStop();
    // v0.31 审批超时定时器：流结束后不再需要，重建消息时 startApprovalExpiry 会重挂。
    if (holder._approvalTimer) { clearTimeout(holder._approvalTimer); holder._approvalTimer = 0; }
    if (node) node.classList.remove("typing");
    // 旧纯文本节点的标记保留到对账重建结束，避免网络等待期塌掉换行/阅读位置。
    // 过程面板跟着落定：摘掉"进行中"的呼吸态、把没等到结果的步收落成一句话、
    // 默认折叠（人手动点过开合就不动它）。整块重画一次，因为 done.trace 已经换掉了
    // 本地累积的那份，步序与落盘的形状在这里对齐。
    holder._traceLive = false;
    closePendingTrace(holder);
    paintTrace(node, holder, { full: true, open: false });
  }

  // 所有服务端流处理都由服务端落盘。普通、引用、停止、断线都只读核对；
  // 全量 PUT 会覆盖另一端在这一轮期间新发的消息甚至伪造停止文案。
  if (resumed && streamStillCurrent()) setStatus("这一轮接不上了，正在去会话里取回结果…");
  let confirmed;
  try {
    confirmed = streamStillCurrent() && await persistCurrent(scopeAtSend, snapshotAtSend, holder, lastUser,
      receiptConflict ? null : receipt, terminal, { failed, aborted, resumed, receiptConflict },
      streamStillCurrent);
    // Identity switch may already have started a new controller; only release our own.
    if (state.controller !== controllerAtSend) return { normal: false };
    state.streaming = false;
    $("messages")?.setAttribute?.("aria-busy", String(state.streaming));
    state.controller = null;
    state.currentRunId = null;
    $("stopBtn").classList.add("hidden");
    $("sendBtn").classList.remove("hidden");
    if (!sameMessageScope(scopeAtSend)) return { normal: false };
    renderMessages(false, snapshotAtSend);
  } finally {
    // The reading anchor above was measured while old plain text still preserved line breaks.
    // Cleanup is also scoped to this old node after a tab/account switch.
    if (body) {
      body.removeAttribute("data-live");
      body.classList.remove("is-streaming");
    }
  }
  await loadSessions().catch(() => {});
  if (!sameMessageScope(scopeAtSend)) return { normal: false };
  if (hasUnsafeHistory()) requireConfirmedHistory();
  else if (!failed && !aborted) setStatus("");
  updateSendEnabled();
  // 手机上这一句会把刚收起来的键盘又顶出来（用户诉求就是"发完直接看输出"）；
  // 桌面留着焦点，下一句直接打字才对。判据与 stashKeyboardAfterSend 同一把尺子。
  if (!isTouchPrimary()) $("input").focus();
  // 接力闸读的结局（Task 5）：只有"这一轮从流里正常答完"才算 normal——
  // 停止、模型/请求报错、cannot_resume 与断线取回都不放行自动发送。
  if (typeof recordCompletedSuggestionTurn === "function" && confirmed && !failed && !aborted &&
      !resumed && receipt?.userRef && terminal?.status === "completed" && !hasUnsafeHistory())
    recordCompletedSuggestionTurn(composerScope(), receipt.messageId, receipt.userRef);
  return { normal: confirmed && !failed && !aborted && !resumed && !hasUnsafeHistory() };
}

async function persistCurrent(scope, snapshot, holder, lastUser, receipt, terminal, outcome, controllerCurrent = () => true) {
  const current = () => controllerCurrent() && sameMessageScope(scope) && snapshot === state.messages;
  if (!current()) return false;
  function unresolved() {
    if (!current()) return false;
    lastUser.ref_unverified = true;
    holder.ref_unverified = true;
    holder.message_ref = null;
    setStatus("这一轮的历史尚未确认，请重新打开会话；不会重发", true);
    return false;
  }
  if (!scope.sid || outcome.receiptConflict) return unresolved();
  try {
    const full = await API.getSession(scope.sid, scope.owner);
    if (!current()) return false;
    const remote = full?.messages;
    if (!Array.isArray(remote) || remote.some(m => !m || typeof m.content !== "string" ||
        typeof m.role !== "string")) return unresolved();
    const refs = remote.map(m=>m.message_ref).filter(Boolean);
    if (new Set(refs).size !== refs.length) return unresolved();
    // 新服务：start 带真实用户回执，assistant 用同一轮的唯一 message_id；
    // 后台结果永远不能冒充这个回复。其它端追加行按权威顺序一起读回。
    if (receipt?.userRef) {
      const users = remote.filter(m=>m.message_ref === receipt.userRef);
      const answers = remote.filter(m=>m.message_id === receipt.messageId);
      const user = users[0], answer = answers[0];
      const emptyCancel = terminal?.status === "cancelled" && !terminal.full_text && answers.length === 0;
      const userAttachments = lastUser.attachments || [];
      const submittedContent = userAttachments.length
        ? (lastUser.content ? lastUser.content + "\n" : "") + "[附件] " + userAttachments.map(a=>a.name).join("、")
        : lastUser.content;
      if (users.length !== 1 || user.role !== "user" || isServerEvent(user) ||
          (user.content !== lastUser.content && user.content !== submittedContent) ||
          (terminal?.message_id && terminal.message_id !== receipt.messageId) ||
          (!emptyCancel && (answers.length !== 1 || answer.role !== "assistant" ||
            isServerEvent(answer) || !answer.message_ref || remote.indexOf(answer) <= remote.indexOf(user)))) return unresolved();
      if (outcome.regeneration && (full.session_id !== scope.sid || !full.historyRevision ||
          (!emptyCancel && (!terminal.full_text || answer.content !== terminal.full_text)) ||
          remote.length < snapshot.length || snapshot.some((m,i) => m.message_ref !== remote[i].message_ref ||
            m.message_id !== remote[i].message_id || m.role !== remote[i].role || m.content !== remote[i].content)))
        return unresolved();
      const byRef = new Map(snapshot.filter(m=>m.message_ref).map(m=>[m.message_ref,m]));
      const projected = remote.map(m=>{
        const local = m === user ? lastUser : m === answer ? holder : byRef.get(m.message_ref);
        return projectCanonicalWebRow(m, local && (m === user || m === answer ||
          (local.role === m.role && local.content === m.content)) ? local : null);
      });
      await hydrateImageUrls(projected.flatMap(m=>m.attachments || []));
      if (!current()) return false;
      state.messages = projected;
      rememberHistoryRevision(scope, projected, full);
      return true;
    }
    // 旧服务：不新造用户回执；只有明确完成、整份可见历史逐行吻合时才解除保护。
    // 不能证明时保留屏幕原文、提示重开，但绝不盲 PUT 或猜最后一条回复。
    if (outcome.failed || outcome.aborted || outcome.resumed || !terminal ||
        (terminal.status && terminal.status !== "completed")) return unresolved();
    const local = snapshot.filter(m=>!m.transient);
    if (local.length !== remote.length || local.some((m,i)=>m.role !== remote[i].role ||
      m.content !== remote[i].content || (m.message_id && m.message_id !== remote[i].message_id) ||
      (m.message_ref && m.message_ref !== remote[i].message_ref))) return unresolved();
    const unmatched = new Map();
    local.filter(m=>!m.message_ref && !m.message_id).forEach(m=>{
      const key = JSON.stringify([m.role,m.content]);
      unmatched.set(key,(unmatched.get(key)||0)+1);
    });
    local.forEach((m,i)=>{
      if (!m.message_ref && !m.message_id && unmatched.get(JSON.stringify([m.role,m.content])) > 1) return;
      const metadata = messageMeta(remote[i]);
      if (m.reply_pending && metadata.reply_to?.message_ref !== m.reply_to?.message_ref) {
        metadata.reply_to = m.reply_to; metadata.reply_pending = true;
      }
      Object.assign(m,metadata);
    });
    if (!hasUnsafeHistory() && local.length === snapshot.length && local.every(m => m.message_ref || m.message_id))
      rememberHistoryRevision(scope, snapshot, full);
    return !hasUnsafeHistory();
  } catch (_) { return unresolved(); }
}

/* 停止是一个"动作"，不再只是关页面的副作用：先让服务端真取消这一轮。
 * 主路径 = POST /v1/chat/stream/{run_id}/cancel（翻标志、尽力当场关上游、下一个付费轮
 * 不发生，见 core/stream_runs.py + main.py）；本地 abort 只是兜底——只在客户端断连等于
 * 没停生产，还把这个动作伪装成了"关页面"。取消成功后不 abort：那条连接会自己收到
 * cancelled→done 终帧并正常收尾。run_id 是 runStream 里从流元数据抓来落在 state 上的。 */
async function stop() {
  // 显式停止 = 这一轮的结局不是"答完"：当前会话的接力队列原地暂停（Task 5），
  // 未发送行继续保留；手动重试只允许队首，放在最前面避免 cancel 提前返回。
  pauseQueue(pref.sessionId, true);
  const job = state.regeneration;
  if (job) {
    if (job.finished || job.stopping || !job.opts.scopeCurrent()) return;
    setStatus("正在停止重试…");
    // Wait for the reservation before cancelling. A premature POST can race
    // admission and return 410 while the actual run keeps producing.
    if (!job.lastEventId) { job.stopPending = true; return; }
    job.stopping = true;
    try {
      const result = await (job.freshContext ? (job.userEdit ? API.cancelCurrentChatEdit : API.cancelCurrentChat)
        : job.userEdit ? API.cancelUserEdit : job.replacement ? API.cancelAnswerReplacement : API.cancelRegeneration)(
        { ...job.opts, lastEventId: job.lastEventId });
      if (!["cancelled","warning"].includes(result.status)) throw Error();
    } catch (_) {
      if (job.opts.scopeCurrent() && !job.finished) {
        job.stopping = false;
        setStatus("停止结果未确认，请刷新会话；不要重发", true);
      }
    }
    return;
  }
  const runId = state.currentRunId;
  if (runId) {
    try {
      await API.cancelStreamRun(runId);
      return;   // 服务端已收到取消，让流自己的终帧收尾，不硬断本地连接
    } catch (e) {
      // 取消这一枪没打出去（网络断了 / run 已终态 404）：落到下面的本地兜底。
    }
  }
  if (state.controller) { try { state.controller.abort(); } catch (_) {} }
}

async function sendFeedback(index, rating, btn) {
  const m = state.messages[index], scope = messageScope();
  if ((typeof activeIdleHistoryConflict === "function" && activeIdleHistoryConflict()) ||
      !m || m.role !== "assistant" || isServerEvent(m) || m.transient || m.ref_unverified ||
      !scope.sid || !scope.owner || !m.message_id || !m.message_ref ||
      (rating !== 1 && rating !== -1) || state.streaming) {
    setStatus("这条回复尚无已确认的模型反馈身份，请刷新会话", true); return;
  }
  const ref = m.message_ref, id = m.message_id;
  const current = () => sameMessageScope(scope) && state.messages[index] === m &&
    m.message_ref === ref && m.message_id === id;
  const key = JSON.stringify([scope.epoch, scope.sid, scope.owner, ref, id]);
  if (!current() || pendingModelFeedback.has(key) || m.feedback === rating) return;
  pendingModelFeedback.add(key);
  try {
    // No legacy fallback: a 404 may mean old service, deleted row or another owner.
    const result = await API.feedbackScoped(scope.sid, ref, id, rating);
    if (!current()) return;
    if (!result || result.status !== "success" || result.session_id !== scope.sid ||
        result.message_ref !== ref || result.message_id !== id || result.rating !== rating ||
        typeof result.replayed !== "boolean") throw Error("模型反馈回执无效");
    m.feedback = rating;  // same-rating replay is a receipt, never an undo
    renderMessages();
  } catch (e) {
    if (current()) setStatus(e.status === 404
      ? "这条反馈未确认：服务或消息不支持当前反馈合同，请刷新会话"
      : "反馈未确认：" + e.message, true);
  } finally { pendingModelFeedback.delete(key); }
}

/* ---------------- 搜索源（v0.32 W2；v0.39 L-1）----------------
 * 浏览器不再保存源站 key：这一页的搜索走 POST /v1/search/source，源名过
 * core.search_keys.ALLOWED_SOURCES 白名单，key 只在服务端由 search_api_sources
 * 取用；响应只有 rows/reason，key 一个字符都不回显。
 * 管理员面仍可登记服务端密钥（/v1/search-keys），页面只显示末四位。
 * 旧的本机 key 路径已移除；用户侧清理由浏览数据管理负责。
 */
const SD_COUNT = 5;                 // 与后端 web_search.MAX_RESULTS 同值，不多要

function sdEndpoints() {
  // 源名→显示名清单住在 index.html 的 data-search-endpoints；读不出就当场说。
  const raw = document.getElementById("paneSearchKeys").dataset.searchEndpoints;
  let eps = null;
  try { eps = JSON.parse(raw); } catch (_) { /* 落到下面那句实话 */ }
  if (!eps || typeof eps !== "object") throw new Error("搜索源的配置读不出来");
  return eps;
}

function sdSetStatus(text, bad) {
  const el = $("sdStatus");
  el.textContent = text || "";
  el.classList.toggle("err", !!bad);
}

function sdRenderLocal() {
  const eps = sdEndpoints();
  const sel = $("sdSource");
  if (!sel.options.length) {
    for (const [name, cfg] of Object.entries(eps)) {
      const o = document.createElement("option");
      o.value = name;
      o.textContent = cfg.label || name;
      sel.appendChild(o);
    }
  }
  $("sdLocalNote").textContent = "查询走本站服务端，浏览器里不存 key。";
}

function sdSummaryVal() {
  // 设置列表那一行的小结：管理员看服务端登记数；其他人只看到"由管理员维护"。
  const eps = Object.keys(sdEndpoints());
  if (isAdmin()) {
    const n = eps.filter((s) => sdServerState[s]).length;
    $("searchKeysVal").textContent = n ? `服务端 ${n}/${eps.length}` : "";
    return;
  }
  $("searchKeysVal").textContent = "由管理员维护";
}
let sdServerState = {};   // name -> true，仅管理员面渲染用；来源永远是 /v1/search-keys

function serverKeyRow(row, label) {
  const el = document.createElement("div");
  el.className = "prov";
  const pm = document.createElement("div");
  pm.className = "pm";
  const b = document.createElement("b");
  b.textContent = label || row.name;
  const s = document.createElement("span");
  const status = () => row.configured ? `已登记（${row.masked}）` : "未登记";
  s.textContent = status();
  pm.append(b, s);

  const tag = document.createElement("span");
  tag.className = "tag " + (row.configured ? "ok" : "bad");
  tag.textContent = row.configured ? "启用" : "未启用";

  const input = document.createElement("input");
  input.type = "password";
  input.autocomplete = "off";
  input.spellcheck = false;
  input.placeholder = "sk-…";
  input.setAttribute("aria-label", (label || row.name) + " 服务端密钥");

  const ops = document.createElement("div");
  ops.className = "ops";
  const mk = (text, title, fn) => {
    const btn = document.createElement("button");
    btn.className = "icon-btn";
    btn.textContent = text;
    btn.title = title;
    btn.setAttribute("aria-label", title);
    btn.onclick = fn;
    return btn;
  };
  ops.append(
    mk("✔", "登记/更新", async () => {
      const key = input.value.trim();
      if (!key) { s.textContent = "先填一把真 key"; return; }
      try {
        const r = await API.setSearchKey(row.name, key);
        input.value = "";
        row.configured = true;
        row.masked = r.masked;
        s.textContent = `已登记（${r.masked}）`;   // 响应里本来就只有掩码，这里不造第二个来源
        tag.className = "tag ok";
        tag.textContent = "启用";
        sdServerState[row.name] = true;
        sdSummaryVal();
      } catch (e) { s.textContent = "登记失败：" + e.message; }
    }),
    mk("✕", "移除", async () => {
      try {
        await API.deleteSearchKey(row.name);
        row.configured = false;
        row.masked = "";
        s.textContent = "未登记";
        tag.className = "tag bad";
        tag.textContent = "未启用";
        sdServerState[row.name] = false;
        sdSummaryVal();
      } catch (e) { s.textContent = "移除失败：" + e.message; }
    }));
  el.append(pm, tag, input, ops);
  return el;
}

async function loadSearchKeys() {
  sdRenderLocal();
  const box = $("serverKeyList");
  box.innerHTML = "";
  sdServerState = {};
  if (!isAdmin()) { sdSummaryVal(); return; }   // 非管理员不发这枪：必然 403，那块面板本来也藏着
  try {
    const data = await API.searchKeys();
    const eps = sdEndpoints();
    for (const row of (data.sources || [])) {
      sdServerState[row.name] = !!row.configured;
      box.appendChild(serverKeyRow(row, (eps[row.name] || {}).label));
    }
  } catch (e) {
    const p = document.createElement("p");
    p.className = "pane-note";
    p.textContent = "服务端密钥读不出：" + e.message;
    box.appendChild(p);
  }
  sdSummaryVal();
}

$("sdSearchForm").onsubmit = async (e) => {
  e.preventDefault();
  const source = $("sdSource").value;
  const eps = sdEndpoints()[source] || {};
  const query = $("sdQuery").value.trim();
  const list = $("sdResults");
  list.innerHTML = "";
  if (!query) { sdSetStatus("要搜点什么？", true); return; }
  sdSetStatus(`正在搜索 ${eps.label || source}…`);
  const started = Date.now();
  try {
    const data = await API.searchSource(source, query, SD_COUNT);
    const rows = (data && Array.isArray(data.rows)) ? data.rows : [];
    if (!rows.length) {
      sdSetStatus(data && data.reason === "not_enabled"
        ? `${eps.label || source} 还没有服务端密钥；请让管理员在「搜索源」里登记`
        : "服务端这次没搜到，不代表它不存在", true);
      return;
    }
    for (const r of rows) {
      const title = String((r && r.title) || "").trim();
      const url = String((r && r.url) || "").trim();
      if (!title || !url.startsWith("http")) continue;
      const li = document.createElement("li");
      const a = document.createElement("a");
      a.href = url;
      a.target = "_blank";
      a.rel = "noopener noreferrer";
      a.textContent = title;            // 第三方可控文本：一律 textContent，一个标签不进 DOM
      li.appendChild(a);
      if (r.snippet) {
        const sn = document.createElement("span");
        sn.textContent = String(r.snippet);
        li.appendChild(sn);
      }
      list.appendChild(li);
    }
    sdSetStatus(`搜索 ${eps.label || source} · ${list.children.length} 条 · ${Date.now() - started}ms`);
  } catch (e) {
    sdSetStatus("搜索失败：" + e.message, true);
  }
};

/* ---------------- 设置弹层 ----------------
 * 一级是分组列表，二级页在同一个弹层内换 view（不新开一张弹层：手机上两层弹层
 * 意味着人不知道自己按哪个 × 才能出去）。二级页**不进弹层的 DOM 层级，但要进层栈**——
 * 返回键该先退回列表、再关弹层，而不是直接把整个设置关掉。
 */
const SET_PAGES = { providers: "模型服务", accounts: "账户",
                    persona: "角色设定", memory: "长期记忆", reminders: "提醒",
                    schedule: "日程", tasks: "任务", feedback: "意见反馈", searchkeys: "搜索源", devicecontext: "设备感知", personalusage: "我的用量" };

function openSettings(page, profileOnly = false) {
  // 从侧栏点进别的页面，也是离开日程页：先确认，再把弹层换掉。
  if (page && page !== "schedule" && !schedulePage.canLeave()) return;
  // One account view, one owner-scoped avatar and one dialog stack. The top
  // account entrance only presents account data; ordinary settings remains intact.
  const profileView = profileOnly && !!$("setListTitle");
  $("settings").classList.toggle("profile-only", profileView);
  const title = $("setListTitle");
  if (title) title.textContent = profileView ? "账号资料" : "设置";
  $("settings").setAttribute?.("aria-label", profileView ? "账号资料" : "设置");
  $("settings").classList.remove("hidden");
  Layers.open("settings", hideSettings);
  showSetList();
  syncSuggestionPreference();
  if (page) openSetPage(page);
}
function hideSettings() {
  if (typeof personalUsagePage !== "undefined") personalUsagePage?.reset();
  globalThis.profileAvatar?.close();
  if (typeof deviceContextPage !== "undefined" && deviceContextPage) deviceContextPage.reset();
  $("settings").classList.add("hidden");
  refreshSuggestions();
}
function closeSettings() { Layers.close("settings"); }

function showSetList() {
  if (typeof personalUsagePage !== "undefined") personalUsagePage?.reset();
  if (typeof deviceContextPage !== "undefined" && deviceContextPage) deviceContextPage.reset();
  $("setPages").classList.add("hidden");
  $("setList").classList.remove("hidden");
}

function openSetPage(name) {
  globalThis.profileAvatar?.close();
  const page = document.querySelector(`.set-page[data-page="${name}"]`);
  if (!page) { showSetList(); return; }
  // 从日程页换去别的二级页同样是"离开这一页"：先问一句，别让人以为改动还在。
  if (name !== "schedule" && !schedulePage.canLeave()) return;
  if (name !== "personalusage" && typeof personalUsagePage !== "undefined") personalUsagePage?.reset();
  if (typeof deviceContextPage !== "undefined" && deviceContextPage && name !== "devicecontext") deviceContextPage.reset();
  $("setPageTitle").textContent = SET_PAGES[name];
  $("setList").classList.add("hidden");
  $("setPages").classList.remove("hidden");
  document.querySelectorAll(".set-page")
    .forEach((p) => p.classList.toggle("hidden", p !== page));
  Layers.open("setPage", showSetList);
  if (name === "providers") loadProviders();
  if (name === "memory") loadMemories();
  if (name === "persona") syncPersonaChip();
  if (name === "reminders") renderReminders($("paneReminders"));
  if (name === "devicecontext" && typeof deviceContextPage !== "undefined" && deviceContextPage) deviceContextPage.show();
  if (name === "personalusage" && typeof personalUsagePage !== "undefined") personalUsagePage?.show();
  if (name === "schedule") schedulePage.load();
  // 任务面每次进来都重读一遍（v0.35 #133）：卡片状态只在 GET 里，而这一页开着的这几秒
  // 可能正好有一次编排在外面跑完了——不缓存、不猜，进来就问。
  if (name === "tasks") taskCenter.load();
  if (name === "accounts") { syncConnPane(); renderAccounts(); }
  if (name === "searchkeys") loadSearchKeys();
}
function closeSetPage() { Layers.close("setPage"); }

/** 账户页的两处回显。
 *  方案 C 起这里**不再回填任何令牌**——输入框只进不出：它的值只会被 adopt
 *  用掉一次，页面没有任何一处能把当前会话的凭据再读出来（读不出来才叫 httpOnly）。 */
function syncConnPane() {
  $("whoInfo").textContent = state.me
    ? `当前身份：${state.me.username}（${isAdmin() ? "管理员" : "普通用户"}）`
    : "未登录";
}

/** 账户页：这台机器上认识谁。当前那条打一个标记，其余每人一个「删除」。
 *  删除当前这个人会真撤销他的会话；删除别人只是把他从本机名册忘掉（方案 C 的
 *  既成代价，见文件头）。切换 = 预填他的名字去登录，不再是一键静默换人。 */
function renderAccounts() {
  const box = $("accountList");
  box.innerHTML = "";
  const here = (currentEntry() || {}).userId;
  readIdentities().slice()
    .sort((a, b) => (b.addedAt || "").localeCompare(a.addedAt || ""))
    .forEach((x) => {
      const row = document.createElement("div");
      row.className = "set-row" + (x.userId === here ? " set-current" : "");
      const name = document.createElement("span");
      name.className = "set-lbl";
      name.textContent = x.username || x.userId;
      const tag = document.createElement("span");
      tag.className = "set-val";
      tag.textContent = x.userId === here ? "当前" : "";
      row.append(name, tag);
      /* 当前这一行两颗按钮都不给：换人不需要按钮（已经是这个人），
         而"删除"落在自己身上只会把正在用的会话打断——误触的代价不对称。 */
      if (x.userId !== here) {
        const go = document.createElement("button");
        go.className = "set-mini";
        go.textContent = "切换账号";
        go.onclick = () => switchTo(x.userId);
        const del = document.createElement("button");
        del.className = "set-mini set-del";
        del.textContent = "删除账号";
        del.onclick = async () => {
          go.disabled = del.disabled = true;
          if (await dropIdentity(x.userId)) renderAccounts();
          else go.disabled = del.disabled = false;
        };
        row.append(go, del);
      }
      box.append(row);
    });
  $("accountsVal").textContent = readIdentities().length + " 个已登录";
}

/** 设置 → 关于 → 版本行里的「检查更新」胶囊。
 *
 *  三个元素，永远只露一个，差别在【这一档能不能真的办事】：
 *  1) 新壳（capabilities 带 update）→ 露 button，调桥，走的是与长按图标、桌面组件
 *     完全同一条路；
 *  2) 旧壳（v0.14/v0.15 的 capabilities 只有 shell）→ 认不到 update，露那个 a，
 *     href 指向自家代取的 APK 出口——给它一颗调桥的 button 就是死按钮；
 *  3) 浏览器（没有壳）→ 露第三颗 button，点下去弹「网页版无需安装」的瞬态对话框
 *     （showUpdateInfo）：这里没有安装包可换，界面本身永远是从服务器现加载的那一版。
 *
 *  旧壳那个出口是**同源相对路径**（常量见下面 APK_EXIT_PATH）：唯一还有字节的出口
 *  就是服务端替它把这一版 APK 取回来那一条（与官网「安卓版」同一个端点，判据在
 *  core/releases.py::SELF_APK_PATH），拿不到字节时那条路由自己 302 回官网，所以最坏
 *  是慢一次，不是一张 404。v0.34 之前这个出口是 github.com/abonla599/fenver/releases/latest，
 *  而那个账号被停用之后它恒 404：送去一个 404 比不放链接更糟（这条口径的扫描锁见
 *  tests/test_changelog_page.py::test_the_dead_github_hyperlinks_are_gone_from_the_web）。
 *  地址写成相对路径而不是绝对 URL：同源纪律，见 test_frontend_uses_relative_api_paths_only。
 *  点下去不改胶囊的文字：原生那侧已经立刻弹了一条"正在检查更新…"的 Toast，
 *  这里再写一个"正在检查…"就会在对话框关掉之后一直挂着假状态。 */
// 两个去向：旧壳去拿包，浏览器去读日志（在对话框里）。相对路径：换域名、换内网地址、
// 走隧道还是走本机端口，这一颗都不必跟着改（同源纪律那条锁的理由）。
const APK_EXIT_PATH = "/site/android.apk";
const CHANGELOG_PATH = "/changelog";

function renderAboutRows() {
  const btn = $("rowUpdate"), link = $("rowUpdateLink"), web = $("rowUpdateWeb");
  if (!btn || !link || !web) return;
  const caps = SHELL.present ? (SHELL.capabilities() || {}) : {};
  const shellVer = typeof caps.version === "string" && caps.version ? "v" + caps.version : "";
  const native = SHELL.present && !!caps.update;
  // 三档互斥：只有新壳才调桥（它会比对已装的版本）；旧壳去下载页；浏览器弹对话框——
  // 它没有安装包，别递给它一个 APK，也别让它以为这个页面能自己更新。
  const shown = native ? btn : (SHELL.present ? link : web);
  [btn, link, web].forEach((el) => el.classList.toggle("hidden", el !== shown));
  // 那颗 <a> 只露给旧壳（上面的分流保证），所以去向恒为代取端点；浏览器的日志出口
  // 在对话框里（showUpdateInfo），不在这一颗上。
  link.href = APK_EXIT_PATH;

  // 常驻版本行只有一个号：壳报上来的已装版（唯一来源是出包那份 gradle）。
  // 浏览器没有已装版 ⇒ 那句无号说明，而不是猜一个号——服务端构建戳是另一条命名空间的号，
  // 摆在这里会被读成"你装的是这一版"（单号口径的 Web 锁在 tests/test_web_pwa.py）。
  const box = $("versionVal");
  if (box) {
    box.textContent = shellVer || "网页版 · 界面随服务端更新，无需安装";
  }

  /* 桥诊断：只在页面认不到壳的时候露一行。三个值全是从桥那侧来的（外部可控），
     所以只走 textContent，绝不拼进 innerHTML。
     后半句那个 typeof 判的是"两份文件不同批"：service worker 是按单个 URL 网络优先缓存的，
     一次刷新里 app.js 换新的而 shell.js 还是旧的，旧那份没有 diagnostic()——
     那就没有诊断可显示，而不是把整个「关于」页崩掉。 */
  const diag = $("bridgeDiag");
  if (diag) {
    if (SHELL.present || typeof SHELL.diagnostic !== "function") {
      diag.classList.add("hidden");
    } else {
      const d = SHELL.diagnostic();
      diag.textContent = "桥诊断：AssistantShell=" + d.object + " · capabilities() " + d.reply
                       + " 「" + d.text + "」 · 页面 " + d.page;
      diag.classList.remove("hidden");
    }
  }

  btn.onclick = () => { SHELL.checkUpdate(); };
  web.onclick = showUpdateInfo;
}

/** 浏览器档的「检查更新」：瞬态对话框说实话，零请求。
 *  浏览器能不能装包是结构性已知的，去问一次再答「没有」是多余的一跳。
 *  胶囊标签统一写「检查更新」，而那个标签会被读成"这个页面能自己更新"，
 *  所以对话框必须说清：网页版无需安装，界面随服务端更新；想看改了什么去更新日志。
 *  进层栈：返回键 / Esc 与其它层走同一条路收掉它。 */
function showUpdateInfo() {
  if (!$("updateInfoModal").classList.contains("hidden")) return;   // 已在屏上：不往层栈里再压一份
  $("updateInfoLog").href = CHANGELOG_PATH;
  $("updateInfoModal").classList.remove("hidden");
  Layers.open("updateInfo", hideUpdateInfo);
}
function hideUpdateInfo() { $("updateInfoModal").classList.add("hidden"); }
function closeUpdateInfo() { Layers.close("updateInfo"); }

/** 「发现版本更新」底部卡片。
 *
 *  与版本行那颗「检查更新」胶囊是两条独立的路，各自成立：胶囊是**人去问**（点了才查），
 *  这一张是**替他看一眼然后提一句**。删掉任意一张，另一张照常工作。
 *
 *  为什么问的是服务端而不是页面自己 fetch GitHub：前端有一条硬锁不许出现绝对 URL，
 *  而大陆直连 GitHub 时好时坏——让一台机器扛比每台手机各自扛好，那一台机器上还有一致
 *  的快照缓存（今天 30 秒一换，判据在 core/releases.py）。这里因此只关心三件事：
 *  有没有新版、是哪一版、去哪儿下。
 *
 *  三条"不许吵到人"的规矩：
 *  ① 只在壳里出现。浏览器里没有安装包可换，弹一张"请更新"只会让人以为网页能自更新；
 *     而判断"是不是壳"用的是壳报上来的 versionName——老壳（v0.15 及更早）不报版本，
 *     于是它拿不到版本号，也就一句都不提。这不是遗漏：拿着手上的版本号才能回答
 *     "有没有更新"，猜一个号出来弹脸是更坏的选择。
 *  ② 一天最多一次。「稍后」与「立即更新」都写当天日期戳——他已经知道有新版了，
 *     同一天再弹第二次就成了骚扰。戳是"当天"而不是"这一次"：明天他还没更新，
 *     那就该再提一次。
 *  ③ 首屏不等它，失败静默。拉不到就是不提，绝不把"我读不到"演成"你已是最新"。 */
const UPDATE_SHEET_KEY = "updateSheetDay";

// 内存里那份探测结果。null = 这一页还没问过；问过了就复用，☰ 补弹时不再发请求。
let updateSeen = null;
let updateAsking = false;

/** 本机日历上的"今天"。不用 toISOString：那是 UTC，北京时间早上八点之前会写成昨天，
 *  于是"每天最多一次"在早上八点整被白嫖一次——同一天弹两次，恰好是这条节流要防的事。 */
function localDay() {
  const d = new Date();
  const p = (n) => String(n).padStart(2, "0");
  return d.getFullYear() + "-" + p(d.getMonth() + 1) + "-" + p(d.getDate());
}

function updateSheetShownToday() {
  try { return localStorage.getItem(UPDATE_SHEET_KEY) === localDay(); }
  catch (e) { return false; }      // 无痕模式里读就是抛：那就当今天没弹过，宁可多提一次
}

function markUpdateSheetShown() {
  try { localStorage.setItem(UPDATE_SHEET_KEY, localDay()); }
  catch (e) { /* 写不进去只是"今天可能多弹一次"，不值得为它打断更新提示本身 */ }
}

// 旧壳报的安装包版本（唯一来源是打那个 APK 时那份 gradle，源码已随壳退役）。浏览器与不报版本的老壳 → 空串。
function shellVersion() {
  if (!SHELL.present) return "";
  const caps = SHELL.capabilities() || {};
  return typeof caps.version === "string" ? caps.version.trim() : "";
}

function maybeAskUpdate() {
  const have = shellVersion();
  if (!have) return;
  if (updateSeen) { offerUpdate(updateSeen); return; }
  if (updateAsking) return;
  updateAsking = true;
  fetch("/v1/release/latest?have=" + encodeURIComponent(have))
    .then((res) => res.json())
    .then((j) => { updateSeen = j; offerUpdate(j); })
    // 连不上也把它当"问过了"存下来：不然每次开侧栏都替 GitHub 挡一次超时，
    // 而那场超时是用户在等界面回应，不是我们等的。
    .catch((e) => { updateSeen = { ok: false, reason: String(e && e.message || e) }; })
    .finally(() => { updateAsking = false; });
}

/** 只在"确实有更新"时弹。has_update 是三值的（true/false/null），null=不知道，
 *  不知道就不许弹——这是这张卡唯一的责任边界。 */
function offerUpdate(info) {
  if (!info || !info.ok || info.has_update !== true) return;
  if (updateSheetShownToday()) return;
  const sheet = $("updateSheet");
  const btn = $("updateGoBtn"), link = $("updateGoLink"), later = $("updateLaterBtn");
  if (!sheet || !btn || !link || !later) return;

  // 与版本行那颗胶囊完全同一条分流：报得出 update 能力才给 button（调桥，走原生那条
  // 带进度与安装对话框的路），其余一律给 <a>。老壳只报版本号不报能力，这里就得给链接。
  // 这张卡只在壳里弹（maybeAskUpdate 按壳报的版本号放行），所以那颗 <a> 的 markup 默认
  // 去向 /site/android.apk 就是给它的：这一版包体的唯一出口，同源相对路径，
  // 不再指 github.com 的发布页（判据见 renderAboutRows 头上那段）。
  const caps = SHELL.capabilities() || {};
  const native = SHELL.present && !!caps.update;
  const shown = native ? btn : link;
  [btn, link].forEach((el) => el.classList.toggle("hidden", el !== shown));
  later.classList.remove("hidden");

  const box = $("updateVer");
  if (box) {
    const parts = ["新版本 v" + info.latest];
    if (info.have) parts.push("当前 v" + info.have);
    if (info.size) parts.push(Math.round(info.size / 1024) + " KB");
    box.textContent = parts.join(" · ");
  }
  // 先摘掉 .show 再挂回去：同一页里第二次弹（明天那次）也要重放升起动画，
  // 而上一次留下的 .show 会让它变成"突然出现"。中间那次 reflow 是让浏览器真的
  // 把动画当成一次新开始，而不是接着上一轮跑完的状态。
  sheet.classList.remove("show");
  sheet.classList.remove("hidden");
  void sheet.offsetWidth;
  sheet.classList.add("show");
}

/* 纯 DOM 的收尾，**不进层栈**：这张卡是一次提示不是一个界面，所以"被别的层顶掉"不能
   等同于"他已经表过态了"。日期戳只在他自己按了两颗按钮之一（或链接跳走）时写——
   这就是它不登记历史的原因：一进栈，"收起"就多了一条没有用户意图的路，而那条路会顺手
   把"今天不再问"给记上。栈底的返回键因此直接退应用，与设置里那条规矩一致。 */
function hideUpdateSheet() {
  const sheet = $("updateSheet");
  if (sheet) { sheet.classList.add("hidden"); sheet.classList.remove("show"); }
  markUpdateSheetShown();
}

// ☰ 打开侧栏时补弹一次：只复用内存里那份，绝不重复发请求。
function reofferUpdate() {
  if (updateSeen) offerUpdate(updateSeen);
}

/** 一条提醒"到底响过没有"。firedAt 与 missed 是两回事，所以分着说：前者是"通知发出去了"
 *  （人看没看见网页不知道），后者是"到点了但没发出去"。
 *  老壳这两个键压根没有（undefined）→ 一个字都不说。那是"读不到"，不是"没响过"，
 *  把没查过的事说得像查过，比不答更糟——而这一屏的全部意义就是让这句话可信。 */
function fmtFiredHistory(r) {
  const fired = r ? r.firedAt : undefined, lost = r ? r.missed : undefined;
  if (typeof fired !== "number" || typeof lost !== "number") return "";
  const parts = [];
  if (fired) parts.push("上次发出 " + fmtReminderAt(fired));
  if (lost) parts.push(lost + " 次到点没发出");
  return parts.length ? parts.join(" · ") : "到点还没响过";
}

/** 提醒页顶部那一行常驻状态：通知给没给、闹钟排不排得出准点。
 *  三态（1 / 0 / 这个键压根没有）分开画，因为它们是三句不同的话——v0.17 及更早的壳
 *  不报这两个键，把它显示成"没授权"就是朝反方向说谎。
 *  值每次现问（见 shell.js capabilities()），从系统那一页回来时由 visibilitychange 重画。 */
function reminderStatusCard(caps) {
  const card = document.createElement("div");
  card.className = "set-card";
  card.dataset.role = "reminder-status";   // 只重画这一张时靠它认领，不靠"第一个 .set-card"猜
  const rows = [
    ["通知", caps.notifications, "notifications", "已授权", "没授权：到点发不出去"],
    ["闹钟", caps.exactAlarms, "alarms", "能准点", "没给精准闹钟：可能被省电推迟"],
  ];
  let known = 0;
  rows.forEach((pair) => {
    if (pair[1] !== 0 && pair[1] !== 1) return;
    known += 1;
    const row = document.createElement("div");
    row.className = "set-row";
    const lbl = document.createElement("span");
    lbl.className = "set-lbl";
    lbl.textContent = pair[0];
    const val = document.createElement("span");
    val.className = "set-val";
    val.textContent = pair[1] ? pair[3] : pair[4];
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "set-mini";
    btn.textContent = "去设置";
    // 只报"递没递出去"。那一页里改完回来靠 visibilitychange 重画，不在这里当场翻绿——
    // 点一下就说"已授权"是最容易骗到人的一种假状态。
    btn.onclick = () => {
      const r = SHELL.openSettings(pair[2]);
      if (!r.ok) setStatus("打不开系统那一页，请到系统设置里搜「Fenver」", true);
    };
    row.append(lbl, val, btn);
    card.appendChild(row);
  });
  if (!known) {
    const note = document.createElement("p");
    note.className = "pane-note";
    note.textContent = "这个版本的 App 读不到通知和闹钟权限，升级后才有。";
    card.appendChild(note);
  }
  return card;
}

/** 提醒页（设置 → 设备 → 提醒）。
 *  没有桥时这一页只剩一句说明：提醒是壳在手机上排的，网页自己存一份就变成第二个
 *  事实来源，而且那一份永远不会响——按了没反应的表单比没有表单更坏。 */
function renderReminders(host) {
  host.innerHTML = "";
  if (!SHELL.present) {
    const note = document.createElement("p");
    note.className = "pane-note";
    note.textContent = "这里设的提醒只在这台手机的应用里生效。";
    host.appendChild(note);
    return;
  }

  const items = SHELL.listReminders();
  $("remindersVal").textContent = items.length ? items.length + " 条" : "";
  // 状态行排在表单之前、且空列表时也在：它回答的是"为什么不响"，一条提醒都没有的时候
  // 恰恰是最需要它的时刻。
  host.appendChild(reminderStatusCard(SHELL.capabilities()));

  const form = document.createElement("form");
  form.className = "row";
  const title = document.createElement("input");
  title.type = "text";
  title.placeholder = "提醒我什么";
  const at = document.createElement("input");
  at.type = "datetime-local";
  at.setAttribute("aria-label", "提醒时间");
  const repeat = document.createElement("select");
  repeat.setAttribute("aria-label", "重复");
  [["once", "只一次"], ["daily", "每天"], ["weekly", "每周"]].forEach((pair) => {
    const opt = document.createElement("option");
    opt.value = pair[0]; opt.textContent = pair[1];
    repeat.appendChild(opt);
  });
  const add = document.createElement("button");
  add.className = "btn btn-primary";
  add.textContent = "添加";
  form.append(title, at, repeat, add);
  form.onsubmit = (e) => {
    e.preventDefault();
    const text = title.value.trim();
    const when = at.value ? new Date(at.value).getTime() : NaN;
    if (!text) { setStatus("先写上要提醒什么", true); return; }
    if (isNaN(when)) { setStatus("时间还没选好", true); return; }
    // at 交出去的是 epoch 毫秒：本地时区在网页这边算完，壳那边不做任何日历运算。
    const r = SHELL.addReminder({ at: when, title: text, body: "", repeat: repeat.value });
    if (!r.ok) {
      setStatus(r.error === "too_many" ? "这个人已经有 32 条提醒了，先取消几条"
                                       : "没能设这条提醒：" + (r.error || "壳没有应答"), true);
      return;
    }
    setStatus("");
    renderReminders(host);
  };
  host.appendChild(form);

  if (!items.length) {
    const empty = document.createElement("p");
    empty.className = "pane-note";
    empty.textContent = "还没有提醒";
    host.appendChild(empty);
    return;
  }

  const card = document.createElement("div");
  card.className = "set-card";
  items.forEach((r) => {
    const row = document.createElement("div");
    row.className = "set-row";
    const lbl = document.createElement("span");
    lbl.className = "set-lbl";
    lbl.textContent = r.title || "提醒";
    const val = document.createElement("span");
    val.className = "set-val";
    const hist = fmtFiredHistory(r);
    val.textContent = fmtReminderAt(r.at)
      + (r.repeat === "daily" ? " 每天" : r.repeat === "weekly" ? " 每周" : "")
      + (hist ? " · " + hist : "");
    const cancel = document.createElement("button");
    cancel.type = "button";
    cancel.className = "set-mini set-del";
    cancel.textContent = "取消";
    cancel.onclick = () => { SHELL.cancelReminder(r.id); renderReminders(host); };
    row.append(lbl, val, cancel);
    card.appendChild(row);
  });
  host.appendChild(card);
}

/* 从系统那一页（点「去设置」过去的）回到应用时，WebView 不会重新加载页面，那一行还挂着
   旧权限。这里只换状态这一张卡片、不整页重画：整页重画会连带清掉他刚打进表单却没点
   "添加"的那句提醒——为了刷新两个权限字丢掉一条正在写的提醒，是拿一个真问题换一个假问题。
   列表里的"上次发出/几次没发出"不在这里跟：它只在提醒真的到点时变，而那时壳会推一条
   reminder 事件过来，onShellEvent 会整页重画。 */
document.addEventListener("visibilitychange", () => {
  if (document.visibilityState !== "visible" || !SHELL.present) return;
  const page = $("paneReminders");
  const old = page && page.querySelector('[data-role="reminder-status"]');
  if (page && old && !page.classList.contains("hidden")) {
    page.replaceChild(reminderStatusCard(SHELL.capabilities()), old);
  }
});

/** 提醒行上的时间：月/日 时:分。跨年的提醒在本产品里没有意义，不值得占这一行。 */
function fmtReminderAt(ms) {
  const d = new Date(Number(ms));
  if (isNaN(d)) return "";
  const p = (n) => String(n).padStart(2, "0");
  return `${p(d.getMonth() + 1)}/${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}`;
}

/* ---------------- 壳的系统分享入口 ----------------
 * 相册/文件里点"分享 → Fenver"，件先躺在壳的待上传队列里；这里把它读出来、
 * 走**现有**那条 POST /v1/uploads（api.js 的 upload：令牌头、错误解析、附件记录
 * 形状都只对齐一次），拿回附件记录挂进待发送区，然后让壳删掉本地那份。
 */
async function drainShares() {
  if (!SHELL.present) return;
  const scope = captureAttachmentScope();
  if (!scope) return;
  const items = SHELL.pendingShares();
  await uploadAttachmentBatch(items, scope, "分享的文件上传失败：", async meta => {
    const blob = await SHELL.readShare(meta.id);
    if (!blob) throw new Error("已经不在这台手机上了，请重新分享一次");
    return new File([blob], meta.name || "shared", { type: blob.type });
  }, meta => SHELL.consumeShare(meta.id));
}

/** 壳拒收分享的五个固定码 → 一句话。键必须与壳的 SharePolicy.Intake 小写名一一对应
 *  （钉在 backend/tests/test_web_pwa.py）；落在之外的码走 onShellEvent 的兜底句。 */
const SHARE_REFUSAL = {
  too_large: "分享没收下：文件太大，超过附件上限",
  text_too_large: "分享没收下：这段文本太长",
  unsupported_mime: "分享没收下：这种内容助手不收",
  no_stream: "分享没收下：里面没有内容",
  read_failed: "分享没收下：没读到内容，请重新分享一次",
};

/** 壳推来的事件只带 {type,id}：所以这里只决定"该重取什么"，不决定"内容是什么"。 */
function onShellEvent(evt) {
  if (evt.type === "share") { drainShares(); return; }
  // 点了到点的通知：把这一页刷成最新排期（没开着也无所谓，render 是幂等的）
  if (evt.type === "reminder") renderReminders($("paneReminders"));
  /* 桌面组件那两个按钮与长按图标的两条快捷方式（壳的 Task 8）。id 只会是 camera /
     new_chat 这两个固定值——壳那侧 ShellEvents.fromOpenFrom 有白名单，第三种值发不过来；
     而"不直接拉相机"是零依赖逼出来的取舍（FileProvider 在 androidx.core 里）。
     这里刻意不加"先检查登录态"那一层：openCamera 与 newChat 各自会撞上已有的鉴权路径
     （getUserMedia 要相机权限、ensureSession 要令牌），多一层判断就是多一套规则。 */
  if (evt.type === "open") {
    if (evt.id === "camera") openCamera();
    else if (evt.id === "new_chat") newChat();
  }
  /* 分享被壳拒收（壳的 Task 3 加固）：id 是 SharePolicy 那五个固定码之一。
     为什么网页也要说一遍：ShareActivity 是 Theme.NoDisplay，全程没有窗口，而官方
     Toast 文档写明文字 Toast 只在应用处于前台时显示——那条即时反馈在这台手机上
     随时可能被系统掐掉。两条路互不依赖，缺一条还剩一条。
     文案里不写体积数字：上限住在壳的 ShareInbox（10MB / 文本 1MB），这里抄一份
     就成了第二个真相，壳改了数字网页就开始说谎。 */
  if (evt.type === "share_rejected") {
    setStatus(SHARE_REFUSAL[evt.id] || "分享没收下，请重新分享一次", true);
  }
}

/** 切换前必须一次清掉的本机视图。
 *  漏一项就是"界面写着 B、屏幕上画着 A 的对话"——用户据此判断「账号之间记忆共享」，
 *  哪怕服务端从来没共享过。所以这些项列在一处，而不是散在切换路径里各清各的。 */
function resetViewForIdentity() {
  invalidateComposerAuth();
  state.me = null;
  state.messages = [];
  state.sessions = [];
  state.sessionListRequest = null;
  state.pending = [];
  // v0.39.x 驾驶舱两张表（Task 4）：校准锚点与整理 offset 都是"这个人这个会话"的
  // 内存态。换身份不清，上一个人的用量锚点会校准到新会话头上。
  state.contextDropBySession = {};
  state.contextSummaryBySession = {};
  state.compactingBySession = {};
  state.lastUsageBySession = {};
  // 模型卡的记录缓存与卡片本机态同理（Task 9）：那份缓存是全量 PUT 的唯一来源，
  // 换人不清空的话，下一次"保存能力"会把上一个人的 base_url 发到新身份的那扇门里。
  state.providerViewEpoch += 1;
  state.providerRecords = {};
  state.providers = [];
  state.serverDefault = null;
  state.myDefault = null;
  state.presets = {};
  $("sharedProvList").innerHTML = "";
  $("myProvList").innerHTML = "";
  $("presetRow").innerHTML = "";
  $("modelList").innerHTML = "";
  $("modelDetail").innerHTML = "";
  $("modelSel").innerHTML = "";
  $("modelChip").classList.add("hidden");
  $("modelChip").classList.remove("open");
  $("modelChip").setAttribute("aria-expanded", "false");
  $("modelMenu").classList.add("hidden");
  $("modelMenu").classList.remove("card-open");
  state.modelDetailId = "";
  state.modelPinned = "";
  state.modelCardOpen = false;
  state.modelManage = false;
  state.modelDetailError = "";
  state.modelSaved = null;
  // 上限夹下来的那句提示与"预置带来的初始上限"同样是这个人的本机态：换身份不清，
  // B 会看到一句关于 A 的预算的话，新建表单也会把 A 点过的预置上限发到 B 的门里。
  state.budgetClamped = null;
  state.presetMaxContextK = null;
  // Task 13A §1.3 的对称锁：那句"档位不在清单里、已回到默认档"是一次性的本机态，
  // 记着它属于哪张卡。换身份不清，B 就会看到一句关于 A 的偏好的话（与上面
  // budgetClamped 同一个理由，只是它讲的不是预算而是档位）。
  state.thinkingStaleLevel = null;
  // 接力队列同样随身份清掉（Task 5）：队列只在内存、条目是上一个人的原文，
  // 待发的"立即插话"也一起作废——绝不带着旧身份/旧会话的落点去发新轮。
  resetQueuesForIdentity();
  state.pendingDispatch = null;
  renderQueueStrip();
  state.memoryQuery = "";
  state.filter = "";
  $("input").value = "";
  $("memoryList").innerHTML = "";
  $("personaInput").value = "";
  $("memoryQuery").value = "";
  taskCenter.reset();
  feedbackPage.reset();
  schedulePage.reset();
  if (typeof personalUsagePage !== "undefined") personalUsagePage?.reset();
  if (typeof deviceContextPage !== "undefined" && deviceContextPage) deviceContextPage.reset();
  // 刻意不动 lastSessionId：setCurrent 之后 pref.sessionId 读到的就是新那个人自己
  // 记着的那条。把上一个人的指针一起擦掉，切回来就变成"我刚才聊的呢？"（实测）。
  renderMessages();
  renderSessions();
}

/** 换到清单里的另一个人 = 以他的身份再登录一次。
 *  方案 C 下这是唯一诚实的做法：会话 Cookie 只装得下一个人，JS 手里也没有他的
 *  凭据可以静默换——换指针不换会话，就会出现"界面写着 B、Cookie 带着 A"，
 *  那正是本项目为跨用户泄露付过一次账的形状。所以这里只把登录表单预填好，
 *  currentId 等 afterAuth 真登录成功再落。 */
async function switchTo(userId) {
  if (state.switching) return;
  const hit = readIdentities().find((x) => x.userId === userId);
  if (!hit) return;
  state.switching = true;
  try {
    if (state.regeneration) releaseRegeneration(state.regeneration);
    if (state.controller) state.controller.abort();
    state.controller = null;
    state.streaming = false;
    $("messages")?.setAttribute?.("aria-busy", String(state.streaming));
    closeSettings();
    showAuth("login");
    $("authUser").value = hit.username || "";
    setStatus("换到 " + (hit.username || hit.userId) + " 需要再输一次他的密码，本机不存明文");
  } finally {
    state.switching = false;
  }
}

/** 退出这台机器：作废当前这一枚会话，并把这个人从清单里去掉。
 *  只删本机不撤销就是个假动作——Cookie 里那枚在服务端还活着。
 *  退完之后清单里剩下的人也没有一个是"在线"的：会话只装过刚退掉那位。
 *  所以不自动指向别人——currentId 决定偏好写进谁的清单，指到一个没登录的人
 *  身上就是埋雷；只把登录面预填成最新那位的名字，由人自己决定登谁。 */
async function logoutCurrent() {
  const hit = currentEntry();
  if (!hit) { showAuth("login"); return; }
  invalidateComposerAuth();
  if (!await dropIdentity(hit.userId)) { showAuth("login"); return; }
  resetViewForIdentity();
  // 挑"最新一条"与 currentEntry 的兜底同一条规则：清单的插入顺序里可能躺着已被
  // 删除的账号，不排序会预填一个根本不存在的人的名字。
  const rest = readIdentities().slice()
    .sort((a, b) => (b.addedAt || "").localeCompare(a.addedAt || ""));
  if (rest.length) { showAuth("login"); $("authUser").value = rest[0].username || ""; }
  else showAuth("register");
}

function emptyItem(text) {
  const li = document.createElement("li");
  li.className = "empty";
  li.textContent = text;
  return li;
}

// The DOM and mutation intents are bound to the authenticated owner, origin,
// auth generation and a unique submitted-query ticket (including A -> B -> A).
let memoryReadTicket = null;
let memoryMutation = null;
function captureMemoryScope() {
  const owner = state.me?.user_id;
  return owner && owner === pref.userId && !state.composerAuthBlocked && !state.switching
    ? { owner, origin: location.origin, generation: state.composerAuthGeneration || 0 } : null;
}
function currentMemoryScope(scope) {
  const current = captureMemoryScope();
  return !!scope && !!current && scope.owner === current.owner && scope.origin === current.origin &&
    scope.generation === current.generation;
}
function currentMemoryRead(ticket) {
  return memoryReadTicket === ticket && currentMemoryScope(ticket?.scope);
}
function resetMemoryView() {
  memoryReadTicket = null;
  memoryMutation = null;
  state.memoryQuery = "";
  for (const id of ["memoryQuery", "memoryInput"]) { const el = $(id); if (el) el.value = ""; }
  const list = $("memoryList"), count = $("memoryVal");
  if (list) list.innerHTML = "";
  if (count) count.textContent = "";
}
async function mutateMemory(ticket, operation) {
  if (!currentMemoryRead(ticket) || !ticket.ready || memoryMutation) return;
  const scope = ticket.scope, mutation = {};
  memoryMutation = mutation;
  memoryReadTicket = null; // an older completed read cannot regain mutation rights
  $("memoryList").innerHTML = "";
  $("memoryVal").textContent = "";
  const current = () => memoryMutation === mutation && currentMemoryScope(scope);
  try {
    await operation(scope, current);
  } catch (e) {
    if (current()) setStatus(e.message || "记忆操作结果未确认", true);
  } finally {
    if (current()) {
      memoryMutation = null;
      // Reload the current query even after an ambiguous receipt; never assume success.
      loadMemories();
    }
  }
}
async function submitMemoryAdd() {
  const ticket = memoryReadTicket, el = $("memoryInput"), original = el.value;
  const content = original.trim();
  if (!content) return;
  if (!ticket || !ticket.ready || !currentMemoryRead(ticket)) {
    setStatus("请先刷新长期记忆，确认当前账号后再添加", true);
    return;
  }
  await mutateMemory(ticket, async (scope, current) => {
    const ack = await API.addMemory(content, scope.owner);
    if (ack?.status !== "success" || typeof ack.memory_id !== "string" || !ack.memory_id)
      throw new Error("添加结果未确认，请刷新后检查");
    if (current() && el.value === original) el.value = "";
  });
}
async function loadMemories() {
  const scope = captureMemoryScope(), ul = $("memoryList");
  if (!scope) return;
  // Every request has an immutable query and unique ticket; only the newest
  // response may draw rows, update the count, or expose a delete button.
  const query = state.memoryQuery;
  const ticket = { scope, query, ready: false };
  memoryReadTicket = ticket;
  ul.innerHTML = "";
  try {
    const data = query
      ? await API.searchMemory(query, 20, scope.owner)
      : await API.listMemory(50, scope.owner);
    if (!currentMemoryRead(ticket)) return;
    const items = query ? data.results : data.memories;
    if (!Array.isArray(items)) throw new Error("记忆清单结果未确认");
    ticket.ready = true;
    // 搜索结果数不是库存量；只有完整清单允许写入 count。
    if (!query) $("memoryVal").textContent = items.length >= 50 ? "50+ 条" : `${items.length} 条`;
    if (!items.length) {
      ul.appendChild(emptyItem(query ? "没有匹配的记忆" : "还没有记忆"));
      return;
    }
    items.forEach((m) => {
      const li = document.createElement("li");
      const w = document.createElement("span");
      w.className = "w";
      w.textContent = Number(m.weight ?? (m.metadata || {}).weight ?? 1).toFixed(2);
      const txt = document.createElement("span");
      txt.className = "txt";
      txt.textContent = m.content || "";
      const del = document.createElement("button");
      del.textContent = "×";
      del.setAttribute("aria-label", "删除这条记忆");
      del.onclick = async () => {
        if (!currentMemoryRead(ticket)) return;
        const id = m.id || m.memory_id;
        if (typeof id !== "string" || !id) { setStatus("这条记忆没有 id，无法删除", true); return; }
        await mutateMemory(ticket, async (scope, current) => {
          const ack = await API.deleteMemory([id], scope.owner);
          if (ack?.status !== "success" || ![0, 1].includes(ack.deleted_count))
            throw new Error("删除结果未确认，请刷新后检查");
          if (current() && ack.deleted_count === 0)
            setStatus("本次未确认删除任何记录，请刷新后检查", true);
        });
      };
      li.append(w, txt, del);
      ul.appendChild(li);
    });
  } catch (e) {
    if (!currentMemoryRead(ticket)) return;
    ticket.ready = false;
    if (!query) $("memoryVal").textContent = "";
    ul.appendChild(emptyItem(memoryListErrorText(e)));
  }
}

/** "记忆服务不可用"是一句会让人去做错事的话：重启后端治不了没登录。 */
function memoryListErrorText(e) {
  if (e.status === 401) return "没登录或登录已失效，去「设置 → 账户」重新登录";
  if (e.status === 403) return "这个账号读不了记忆，找管理员确认一下权限";
  return "记忆服务不可用：" + e.message;
}

/** 设置一级列表顶上的身份卡。
 *  原先这里是一张 dl 回显（当前模型 / 登录身份 / 温度 · 上下文…）：模型在上一行
 *  就能改、温度根本不生效，回显等于把同一件事说两遍还捎带一个假数字。值现在
 *  只待在各自的行上，这一处只写"我是谁"。
 */
function syncSetIdentity() {
  const name = (state.me || {}).username || "";
  $("setAvatar").textContent = name ? name[0] : "·";
  $("setMe").textContent = name || "未登录";
  $("setRole").textContent = name ? (isAdmin() ? "管理员" : "普通用户") : "";
  $("accountsVal").textContent = readIdentities().length + " 个已登录";
  // 注册那句进度文字属于首层那一层弹层：层收起来之后它没有理由继续挂着，否则切回
  // 上一个人时，账户页底部还写着「已登录为 别人」。
  $("registerHint").textContent = "";
}

/* 角色只显示在设置那一页里：原先顶栏那颗 chip 是同一件事的第二个入口，
   而它写的"无角色"三个字并不告诉人点进去能干什么。 */
function syncPersonaChip() {
  $("personaInput").value = pref.persona(pref.sessionId);
  // 列表上就该看得见这一项有没有内容：点进去才发现"哦我写过"是多余的一步。
  $("personaVal").textContent = $("personaInput").value.trim() ? "已填写" : "";
}

/* 附件菜单是一颗气泡：开合都走栈，别处（拍照那一路）靠它排在栈顶时自动让位。 */
function setAttachMenu(open) {
  if (!open) { Layers.close("attachMenu"); return; }
  $("attachMenu").classList.remove("hidden");
  $("attachBtn").classList.add("open");
  Layers.open("attachMenu", hideAttachMenu);
}

function hideAttachMenu() {
  $("attachMenu").classList.add("hidden");
  $("attachBtn").classList.remove("open");
}

function toggleAttachMenu() {
  setAttachMenu($("attachMenu").classList.contains("hidden"));
}

/* ---------------- 网页内拍照 ----------------
 * 不用 <input capture>：部分安卓浏览器（WebView 外壳）会忽略 capture 与 accept，
 * 弹出自己的"相机/文件"面板，导致点相机还要再选一次。这里直接用 getUserMedia
 * 在页面内取景，完全不经过系统选择器。
 */
const cam = { stream: null, blob: null, scope: null, generation: 0, capture: 0, closing: false };

function stopCameraStream(stream) {
  if (stream) for (const track of stream.getTracks()) track.stop();
}

function cameraCurrent(generation) {
  return !cam.closing && document.visibilityState !== "hidden" &&
    cam.generation === generation && attachmentScopeCurrent(cam.scope);
}

function releaseCameraCapture() {
  // Invalidate synchronously, before history.go() delivers popstate. A
  // permission result or toBlob callback cannot resurrect this camera.
  cam.generation += 1;
  cam.capture += 1;
  cam.scope = null;
  cam.blob = null;
  const stream = cam.stream;
  cam.stream = null;
  stopCameraStream(stream);
  $("camVideo").srcObject = null;
  // Clearing dimensions clears the pixels of an abandoned photo too.
  $("camCanvas").width = 0;
  $("camCanvas").height = 0;
}

async function openCamera() {
  const scope = captureAttachmentScope();
  if (!scope || cam.closing || document.visibilityState === "hidden") return;
  if (cam.scope) {
    if (!cameraCurrent(cam.generation)) closeCamera();
    return;
  }
  cam.scope = scope;
  const generation = ++cam.generation;
  cam.blob = null;
  $("camHint").textContent = "";
  $("camCanvas").classList.add("hidden");
  $("camVideo").classList.remove("hidden");
  $("camShoot").classList.remove("hidden");
  $("camRetake").classList.add("hidden");
  $("camUse").classList.add("hidden");
  $("camUse").disabled = true;
  $("cameraModal").classList.remove("hidden");
  Layers.open("camera", hideCamera);

  if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
    const reason = "这个浏览器打不开相机，换用文件选择";
    $("camHint").textContent = reason;
    setStatus(reason, true);
    closeCamera();
    return;
  }
  try {
    const stream = await navigator.mediaDevices.getUserMedia({
      video: { facingMode: { ideal: "environment" } },
      audio: false,
    });
    if (!cameraCurrent(generation)) {
      stopCameraStream(stream);
      if (cam.generation === generation && cam.scope) closeCamera();
      return;
    }
    cam.stream = stream;
    $("camVideo").srcObject = stream;
    await $("camVideo").play();
    if (cam.generation === generation && !cameraCurrent(generation)) closeCamera();
  } catch (e) {
    if (!cameraCurrent(generation)) return;
    const reason = `无法打开相机（${e.name || e.message}），请使用文件选择器`;
    $("camHint").textContent = reason;
    setStatus(reason, true);
    closeCamera();
  }
}

/* All routes that really hide this layer flow through the history stack.
 * The cancel button releases the device before the asynchronous popstate. */
function hideCamera() {
  releaseCameraCapture();
  cam.closing = false;
  $("cameraModal").classList.add("hidden");
}

function closeCamera() {
  if (cam.closing || $("cameraModal").classList.contains("hidden")) return;
  cam.closing = true;
  releaseCameraCapture();
  Layers.close("camera");
}

function shootPhoto() {
  const generation = cam.generation;
  if (!cameraCurrent(generation)) return;
  const video = $("camVideo");
  const canvas = $("camCanvas");
  if (!video.videoWidth) { $("camHint").textContent = "相机还没准备好，稍等一下再拍"; return; }
  const capture = ++cam.capture;
  cam.blob = null;
  $("camUse").disabled = true;
  try {
    canvas.width = video.videoWidth;
    canvas.height = video.videoHeight;
    canvas.getContext("2d").drawImage(video, 0, 0);
    canvas.toBlob((blob) => {
      if (!cameraCurrent(generation) || cam.capture !== capture) return;
      cam.blob = blob;
      $("camUse").disabled = !blob;
      if (!blob) $("camHint").textContent = "没有拍到内容，请重拍";
    }, "image/jpeg", 0.92);
    canvas.classList.remove("hidden");
    video.classList.add("hidden");
    $("camShoot").classList.add("hidden");
    $("camRetake").classList.remove("hidden");
    $("camUse").classList.remove("hidden");
  } catch (e) {
    $("camHint").textContent = "拍照失败，请重新拍摄";
  }
}

function retake() {
  if (!cameraCurrent(cam.generation)) return;
  cam.capture += 1;
  cam.blob = null;
  $("camUse").disabled = true;
  $("camCanvas").classList.add("hidden");
  $("camVideo").classList.remove("hidden");
  $("camShoot").classList.remove("hidden");
  $("camRetake").classList.add("hidden");
  $("camUse").classList.add("hidden");
}

async function usePhoto() {
  if (!cameraCurrent(cam.generation)) return;
  if (!cam.blob) { $("camHint").textContent = "没有拍到内容"; return; }
  const scope = cam.scope;
  const file = new File([cam.blob], `拍照-${Date.now()}.jpg`, { type: "image/jpeg" });
  closeCamera();
  await uploadAttachmentBatch([file], scope, "拍照上传失败：");
}

// Leaving a page cannot keep a camera permission promise or upload alive.
// On a BFCache return the old, already-released modal still closes via Layers.
window.addEventListener("pagehide", () => retireAttachmentOperations({ close: false }));
window.addEventListener("pageshow", event => {
  if (!event.persisted) return;
  if (!$("cameraModal").classList.contains("hidden") && !cam.scope) {
    cam.closing = false;
    closeCamera();
  }
  updateSendEnabled();
});
document.addEventListener("visibilitychange", () => {
  if (document.visibilityState === "hidden" && (cam.scope || cam.stream)) closeCamera();
});

/* ---------------- 侧栏开合 ---------------- */
// A translated drawer can still receive Tab. Only isolate the chat while
// the drawer overlays it, never beside the persistent desktop navigation.
const sidebarQuery = window.matchMedia?.("(max-width: 860px)");
// Programmatic focus inherits the last keyboard modality in Chromium/WebKit.
// Only move/restore focus for keyboard or assistive-technology activation.
let sidebarKeyboardNavigation = true;
let sidebarPointerOpening = false;
function syncSidebarFocus() {
  if (!sidebarQuery) return;
  const drawer = sidebarQuery.matches;
  const sidebar = $("sidebar");
  const open = sidebar.classList.contains("open");
  sidebar.inert = drawer && !open;
  document.querySelector(".main").inert = drawer && open;
  $("openSidebar").setAttribute("aria-expanded", String(open));
  if (!drawer && open) closeSidebar();
}
function openSidebar(event) {
  sidebarKeyboardNavigation = !sidebarPointerOpening && !(event?.detail > 0);
  sidebarPointerOpening = false;
  $("sidebar").classList.add("open"); $("backdrop").classList.add("show");
  Layers.open("sidebar", hideSidebar);
  syncSidebarFocus();
  if (sidebarKeyboardNavigation) $("closeSidebar").focus({preventScroll: true});
  else if (document.activeElement === $("openSidebar")) $("openSidebar").blur();
  /* 他点名的补弹时机：首屏那一弹可能被登录层盖住（.auth 的 z 更高），也可能他正忙着
     打字直接划走了。拉开侧栏是一个"在看界面"的时刻，此时只要内存里已知有新版就再给一次
     机会——注意是 reoffer 而不是 maybeAsk：这里绝不发请求，☰ 一晚上按十次也不多出一次网络。 */
  reofferUpdate();
}
function hideSidebar() {
  const active = document.activeElement;
  const inSidebar = $("sidebar").contains(active);
  const restore = inSidebar || active === document.body;
  // Tapping the close button or backdrop must not recreate a keyboard ring.
  if (!sidebarKeyboardNavigation && inSidebar) active.blur();
  $("sidebar").classList.remove("open");
  $("backdrop").classList.remove("show");
  syncSidebarFocus();
  if (sidebarKeyboardNavigation && restore && sidebarQuery?.matches)
    $("openSidebar").focus({preventScroll: true});
}
function closeSidebar() { Layers.close("sidebar"); }

// iOS can leave innerHeight at the layout viewport height while the
// keyboard reduces visualViewport. Never resize the layout to a pinch zoom.
function mobileVisualHeight() {
  const vv = window.visualViewport;
  const touchViewport = window.innerWidth <= 860 ||
    !!window.matchMedia?.("(pointer: coarse)")?.matches;
  if (!touchViewport || !vv || Math.abs((vv.scale ?? 1) - 1) > 0.01 ||
      !Number.isFinite(vv.height) || vv.height <= 0) return null;
  return Math.round(vv.height);
}

function autosize(el) {
  el.style.height = "auto";
  el.style.height = Math.min(el.scrollHeight, (mobileVisualHeight() ?? window.innerHeight) * 0.4) + "px";
}

/* ---------------- 按住说话（v0.22，与原生 VoiceUi 同一套交互） ----------------
 * 只接管能力已确认的窄屏触摸。没有浏览器识别引擎时，输入框完全保留
 * 系统原生触摸/聚焦（仍可用键盘自己的听写键），不接管麦克风。
 * 上滑取消，真正松手后才发；Safari 提前结束识别时也要等松手。 */
const VOICE_SR = window.isSecureContext === false ? null : (window.SpeechRecognition || window.webkitSpeechRecognition);
const voice = { armed: false, active: false, cancelling: false, released: false, ended: false,
                text: "", timer: null, rec: null, downX: 0, downY: 0,
                pointerId: null, scope: null };

function voiceShow(cancelling) {
  const mask = $("voiceMask");
  mask.classList.remove("hidden");
  mask.classList.toggle("cancelling", cancelling);
  $("voiceHint").textContent = cancelling ? "松开取消" : "松手发送，上移取消";
}
function voiceHeard(text) {
  const el = $("voiceHeard");
  el.textContent = text;
  el.classList.toggle("hidden", !text);
}
function voiceHide() {
  $("voiceMask").classList.add("hidden");
  $("voiceMask").classList.remove("cancelling");
  voiceHeard("");
}
function voiceClearTimer() {
  if (voice.timer !== null) clearTimeout(voice.timer);
  voice.timer = null;
}
function voiceStopEngine() {
  const rec = voice.rec;
  // Invalidate before abort() (some engines call onend immediately).
  voiceClearTimer();
  voice.armed = voice.active = voice.cancelling = voice.released = voice.ended = false;
  voice.rec = null; voice.scope = null; voice.pointerId = null;
  voice.text = "";
  if (rec) { try { rec.abort(); } catch (e) {} }
  voiceHide();
}
function retireVoiceOperations() {
  if (voice.armed || voice.active) voiceStopEngine();
}
function voiceAccountCurrent(scope) {
  return sameComposerScope(scope) && document.visibilityState !== "hidden";
}
function voiceScopeCurrent(scope) {
  // A recognition may finish while an asynchronous attachment upload or a
  // change of reply target completes. Do not implicitly send a changed draft.
  return voiceAccountCurrent(scope) && !attachmentOperationsBusy() && attachmentDraftReady(scope) &&
    !$("input").value.trim() && scope.reply === replyDraft && state.pending.length === scope.pending.length &&
    state.pending.every((item, i) => item === scope.pending[i]);
}
function voiceFinish(rec, scope) {
  if (voice.rec !== rec || !voice.active || !voice.released || !voice.ended) return;
  const t = voice.text.trim();
  const maySend = !voice.cancelling && voiceScopeCurrent(scope);
  voice.active = voice.armed = voice.cancelling = voice.released = voice.ended = false;
  voice.rec = null; voice.scope = null; voice.pointerId = null; voice.text = "";
  voiceHide();
  if (!maySend) return;
  if (t) send(t); else setStatus("没听到什么，再长按说一次", true);
}

function voiceStart(scope) {
  if (!VOICE_SR || !voiceScopeCurrent(scope)) return false;
  globalThis.FenverReadAloud?.stop();

  let rec;
  try { rec = new VOICE_SR(); }
  catch (e) { setStatus("语音识别没启动成，请使用键盘听写或再试一次", true); return false; }
  voice.active = true; voice.cancelling = false; voice.released = false; voice.ended = false; voice.text = "";
  voice.rec = rec;
  voiceShow(false);
  const current = () => voice.active && voice.rec === rec;
  rec.lang = "zh-CN"; rec.interimResults = true; rec.continuous = false; rec.maxAlternatives = 1;
  rec.onresult = (ev) => {
    if (!current()) return;
    if (!voiceScopeCurrent(scope)) { voiceStopEngine(); return; }
    // resultIndex is only the changed suffix. Read the whole result list so
    // replacement interim results and earlier finalized words are not lost.
    let text = "";
    for (let i = 0; i < ev.results.length; i++) text += ev.results[i][0].transcript;
    voice.text = text;
    voiceHeard(text);
  };
  rec.onerror = (ev) => {
    if (!current()) return;
    const sameScope = voiceScopeCurrent(scope);
    voiceStopEngine();
    if (!sameScope || ev.error === "aborted") return;
    if (ev.error === "not-allowed" || ev.error === "service-not-allowed")
      setStatus("页面要用麦克风，允许后才能识别；也可使用键盘听写", true);
    else if (ev.error !== "no-speech") setStatus("没听清，再长按说一次", true);
  };
  rec.onend = () => {
    if (!current()) return;
    if (!voiceScopeCurrent(scope)) { voiceStopEngine(); return; }
    voice.ended = true;
    voiceFinish(rec, scope);  // 提前 onend 也必须等明确松手，不能自动替人发话。
  };
  try { rec.start(); return true; }
  catch (e) { voiceStopEngine(); setStatus("语音识别没启动成，请使用键盘听写或再试一次", true); return false; }
}

function bindVoiceHold() {
  const input = $("input");
  // 无识别引擎（含非安全上下文）：连 pointerdown 监听都不装，iOS 保留原生聚焦。
  if (!VOICE_SR) return;
  const voiceButton = $("voiceComposeBtn");
  voiceButton?.classList.remove("hidden");
  if (voiceButton) voiceButton.onclick = (e) => { if (!e.detail) input.focus(); };
  // 波纹条：与原生 WaveBars 同一个权重——sin 包络两头低中间高 + 打散抖动；
  // Web Speech 没有音量回调，律动交给 CSS 动画自己呼吸。
  const bars = $("voiceBars");
  for (let i = 0; i < 30; i++) {
    const b = document.createElement("i");
    const env = Math.sin((i / 29) * Math.PI) * 0.7 + 0.3;
    const seed = Math.abs(Math.sin(i * 12.9898) * 43758.5453) % 1;
    b.style.height = Math.round(100 * Math.min(1, env * (0.4 + 0.6 * seed))) + "%";
    b.style.animationDuration = Math.round(560 + seed * 420) + "ms";
    b.style.animationDelay = Math.round(-seed * 800) + "ms";
    bars.appendChild(b);
  }
  // Both the original text hold and genuine microphone affordance share one lease.
  for (const target of [input, voiceButton].filter(Boolean)) {
    target.addEventListener("pointerdown", (e) => {
      if (window.innerWidth > 860 || e.pointerType !== "touch" || !e.isPrimary || e.button > 0) return;
      if (input.value.trim() || voice.armed || voice.active) return;
      const scope = { ...composerScope(), reply: replyDraft, pending: state.pending.slice() };
      if (!voiceScopeCurrent(scope)) return;
      e.preventDefault(); // 有能力的空白触摸才接管，轻点松手同步补原生聚焦。
      voice.armed = true; voice.scope = scope; voice.pointerId = e.pointerId;
      voice.downX = e.clientX; voice.downY = e.clientY;
      const id = e.pointerId;
      voice.timer = setTimeout(() => {
        voice.timer = null;
        if (!voice.armed || voice.pointerId !== id || voice.scope !== scope) return;
        voice.armed = false;
        if (!voiceScopeCurrent(scope)) { voiceStopEngine(); return; }
        if (!voiceStart(scope) && voice.pointerId === id) voice.armed = true;
      }, 260);
      try { target.setPointerCapture(id); } catch (err) {}
    });
    target.addEventListener("pointermove", (e) => {
      if (e.pointerId !== voice.pointerId) return;
      if (voice.armed &&
          (Math.abs(voice.downY - e.clientY) > 12 || Math.abs(voice.downX - e.clientX) > 12)) {
        voiceClearTimer(); voice.armed = false;
      }
      if (voice.active) {
        const cancel = voice.downY - e.clientY > 100;
        if (cancel !== voice.cancelling) { voice.cancelling = cancel; voiceShow(cancel); }
      }
    });
    target.addEventListener("pointerup", (e) => {
      if (e.pointerId !== voice.pointerId) return;
      voiceClearTimer();
      const wasArmed = voice.armed, scope = voice.scope;
      voice.armed = false; voice.pointerId = null; // implicit lostpointercapture must not cancel a completed release
      if (voice.active) {
        if (voice.cancelling || !voiceScopeCurrent(scope)) { voiceStopEngine(); return; }
        voice.released = true;
        if (voice.ended) voiceFinish(voice.rec, scope);
        else { try { voice.rec.stop(); } catch (e) { voiceStopEngine(); } }
      } else {
        voice.scope = null;
        if (wasArmed && voiceAccountCurrent(scope)) input.focus();
      }
    });
    const cancel = (e) => {
      if (e.pointerId === voice.pointerId) voiceStopEngine();
    };
    target.addEventListener("pointercancel", cancel);
    target.addEventListener("lostpointercapture", cancel);
  }
  input.addEventListener("input", () => {
    if (voice.armed || voice.active) voiceStopEngine();
  });
  // Safari 切到相册/系统权限界面、退后台或返回历史页时，不能留下延迟启动的定时器。
  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "hidden") retireVoiceOperations();
  });
  window.addEventListener("pagehide", retireVoiceOperations);
}

/* ---------------- 事件绑定 ---------------- */
function bind() {
  initializePageModules();
  syncSidebarFocus();
  $("messages").addEventListener("keydown", handleTranscriptBoundaryKey);
  sidebarQuery?.addEventListener?.("change", syncSidebarFocus);
  $("openSidebar").addEventListener("pointerdown", () => { sidebarPointerOpening = true; });
  $("openSidebar").addEventListener("pointercancel", () => { sidebarPointerOpening = false; });
  // The user may switch between touch and a hardware keyboard while the drawer
  // is open. Observe the actual input without globally suppressing focus-visible.
  document.addEventListener("pointerdown", () => {
    if ($("sidebar").classList.contains("open")) sidebarKeyboardNavigation = false;
  }, true);
  $("openSidebar").onclick = openSidebar;
  $("closeSidebar").onclick = closeSidebar;
  $("backdrop").onclick = closeSidebar;
  $("newChatBtn").onclick = () => { newChat(); closeSidebar(); };
  $("navProviders").onclick = () => { openSettings("providers"); closeSidebar(); };
  $("navMemory").onclick = () => { openSettings("memory"); closeSidebar(); };
  $("navSchedule").onclick = () => { openSettings("schedule"); closeSidebar(); };
  $("navTask").onclick = () => { openSettings("tasks"); closeSidebar(); };
  // 不传 tab：落在哪一页由 openSettings 按角色决定（管理员=模型服务，其他人=连接）。
  // 收起侧栏是必须的：手机上它是抽屉，不收就是一片遮罩挡在面板前面。
  $("whoRow").onclick = () => { openSettings(); closeSidebar(); };
  const topAvatarButton = $("topAvatarBtn");
  if (topAvatarButton) topAvatarButton.onclick = () => {
    if (state.me?.user_id && state.me.user_id === pref.userId) openSettings(undefined, true);
  };
  $("sessionSearch").oninput = (e) => setSessionContentQuery(e.target.value);
  $("sessionArchiveToggle").onclick = () => {
    if (!currentSessionArchive(state.sessionArchive) || !state.sessionArchive?.ids) return;
    state.sessionArchiveView = !state.sessionArchiveView;
    retireSessionContentSearch(true);
    renderSessions();
    refreshSessionArchive().catch(() => {});
  };

  $("modelSel").onchange = (e) => {
    const picked = state.providers.find((p) => p.id === e.target.value);
    if (picked && !picked.usable) {
      setStatus(isAdmin() ? "这个模型还没配密钥，先去「设置 → 模型服务」补上"
                          : "这个模型还没配密钥，找管理员处理", true);
      e.target.value = pref.provider;
      return;
    }
    pref.provider = e.target.value;
    // 本机立刻生效，服务端那份让"我的默认"跟着人走而不是跟着设备走。
    // 存失败不反悔本次选择：localStorage 仍是这台设备的答案，下次开机再补写。
    API.setMyDefaultProvider(e.target.value).catch(() => {});
    renderModelChip();   // 发送框旁的芯片跟着换，别留旧名字
    setStatus("");
  };
  $("exportBtn").onclick = exportCurrent;

  $("replyCancel").onclick = clearReplyDraft;
  $("historyConflictRecovery")?.addEventListener("click", () => void refreshKnownHistoryConflict());
  $("chatForm").onsubmit = (e) => {
    e.preventDefault();
    const el = $("input");
    const text = el.value;
    if (!requireConfirmedHistory()) return;
    if (replyDraft && state.streaming) { setStatus("当前正在生成，请稍后发送引用回复",true); return; }
    const submitScope = composerScope();
    if (!sameComposerScope(submitScope)) return;
    // Send owns clearing the accepted draft before its first transport await.
    // Its terminal callback never clears newer text (even identical text).
    void send(text);
  };
  $("stopBtn").onclick = stop;

  const input = $("input");
  input.addEventListener("keydown", (e) => {
    if (handleComposerPredictionKey(e)) return;
    if (e.key === "Enter" && !e.shiftKey && !e.isComposing &&
        e.keyCode !== 229 && !composerPredictionComposing && window.innerWidth > 860) {
      e.preventDefault();
      $("chatForm").requestSubmit();
    }
  });
  input.addEventListener("input", () => { autosize(input); updateSendEnabled(); });
  input.addEventListener("input", refreshSuggestions);
  input.addEventListener("compositionstart", () => {
    composerPredictionComposing = true; hideComposerPrediction();
  });
  input.addEventListener("compositionend", () => {
    composerPredictionComposing = false; refreshComposerPrediction();
  });
  // A composing input event is an additional guard for engines with odd IME
  // event order; ordinary input/selection listeners never accept a candidate.
  input.addEventListener("input", e=>{
    if (e.isComposing) { composerPredictionComposing = true; hideComposerPrediction(); }
  },true);
  input.addEventListener("focus", refreshComposerPrediction);
  input.addEventListener("blur", e=>{
    composerPredictionComposing = false;
    if (e.relatedTarget !== $("composerCompletion")) hideComposerPrediction();
  });
  input.addEventListener("select",refreshComposerPrediction);
  input.addEventListener("selectionchange",refreshComposerPrediction);
  input.addEventListener("keyup",refreshComposerPrediction);
  input.addEventListener("click",refreshComposerPrediction);
  document.addEventListener("selectionchange",()=>{
    if (document.activeElement === input) refreshComposerPrediction();
  });
  document.addEventListener("visibilitychange",refreshComposerPrediction);
  window.addEventListener("pagehide", resetComposerPrediction);
  const completion = $("composerCompletion");
  bindComposerPredictionActivation(completion);
  completion.addEventListener("keydown",e=>{
    if (e.key === "Escape") handleComposerPredictionKey(e);
  });
  completion.addEventListener("blur",e=>{
    if (e.relatedTarget !== input) hideComposerPrediction();
  });
  document.addEventListener("pointerdown",e=>{
    if (e.target !== input && !completion.contains(e.target)) hideComposerPrediction();
  });
  document.addEventListener("focusin",e=>{
    if (e.target !== input && e.target !== completion) hideComposerPrediction();
  });
  $("followUpModelEnabled")?.addEventListener("change", e=>changeSuggestionPreference(e.target));
  // 手机宽度上根本没有 Shift+Enter（上面那颗回车键用的就是同一条 860 分界），
  // 提示不该留着（v0.21 双端同契约）。v0.22 起窄屏真的能按住说话——但只有
  // 浏览器带识别引擎才写这句兑现得了的话；桌面端保留 Shift+Enter 提示。
  input.placeholder = window.innerWidth > 860 ? "发消息，Shift + Enter 换行"
    : "问问 Fenver";
  bindVoiceHold();

  $("attachBtn").onclick = (e) => { e.stopPropagation(); toggleAttachMenu(); };
  // 不给它写 setAttachMenu(false)：附件菜单是"让位层"，openCamera 自己会把它连同
  // 那条历史一起换掉。这里再关一次就是同一件事的两个执行者——而且关是异步的
  // （history.go），紧跟着的 pushState 会落错条目，返回键从这一刻起就对不上界面。
  $("pickCamera").onclick = () => openCamera();
  $("pickImage").onclick = () => { setAttachMenu(false); beginAttachmentPick($("imageInput")); };
  $("pickFile").onclick = () => { setAttachMenu(false); beginAttachmentPick($("fileInput")); };
  document.addEventListener("click", (e) => {
    // The picker action already closes the menu. Its synchronous input.click()
    // bubbles outside the menu before the asynchronous history popstate arrives;
    // another close here would request a second back traversal out of the chat.
    if (e.target === $("fileInput") || e.target === $("imageInput")) return;
    const menu = $("attachMenu");
    if (!menu.classList.contains("hidden") && !menu.contains(e.target)) setAttachMenu(false);
  });
  // 模型快切芯片：与附件菜单同款纪律——stopPropagation 防"开完立刻被外面点击关掉"，
  // 点弹单外任意处收起。
  $("modelChip").onclick = (e) => {
    e.stopPropagation();
    setModelMenu($("modelMenu").classList.contains("hidden"));
  };
  $("modelList").addEventListener("keydown", navigateModelRows);
  document.addEventListener("click", closeModelMenuOnOutsideClick);
  // v0.40：上下文环与账本整块退场（用户点名「上下文长度不要了」）。
  // 原来这里挂的是环的开合、面板外的收起、预算滑杆的 oninput 三组监听。
  // 现在没有环也没有面板，三组监听一并删掉——留着它们只会绑到 null 上报错。
  // 预算本身仍在：contextBudgetK 照旧按模型夹逼、outbound 照旧按它截断，
  // 只是用户再也看不见、也调不动那个数字。自动压缩见 ensureContextFits()。
  // v0.40：「轻量整理」「恢复完整发送」两颗按钮随账本一起退场。
  // 它们原本是"手动把最早几条移出发送范围"，现在这件事由 ensureContextFits()
  // 在每次发送前自动做，用户不必再理解"发送范围"这个概念。
  $("imageInput").onchange = (e) => pickFiles(e.target);
  $("fileInput").onchange = (e) => pickFiles(e.target);

  $("camCancel").onclick = closeCamera;
  $("camShoot").onclick = shootPhoto;
  $("camRetake").onclick = retake;
  $("camUse").onclick = usePhoto;

  // 关弹层的三个出口都要过 schedulePage.canLeave()：设置页是唯一的写回机会，
  // 人在日程页改了没存就点 × / 点遮罩 / 按返回，得先问一句（PRD R3-AC-4 的"不静默丢改动"）。
  $("closeSettings").onclick = () => { if (schedulePage.canLeave()) closeSettings(); };
  $("settings").onclick = (e) => { if (e.target === $("settings") && schedulePage.canLeave()) closeSettings(); };
  $("setBack").onclick = () => { if (schedulePage.canLeave()) closeSetPage(); };
  $("rowAccounts").onclick = () => openSetPage("accounts");
  $("rowProviders").onclick = () => openSetPage("providers");
  $("rowPersona").onclick = () => openSetPage("persona");
  $("rowMemory").onclick = () => openSetPage("memory");
  $("rowReminders").onclick = () => openSetPage("reminders");
  if (typeof personalUsagePage !== "undefined" && personalUsagePage) {
    $("rowPersonalUsage").classList.remove("hidden");
    $("rowPersonalUsage").onclick = () => openSetPage("personalusage");
    personalUsagePage.bind();
    document.addEventListener("visibilitychange", () => {
      if (document.visibilityState === "hidden") personalUsagePage.reset();
    });
    window.addEventListener("storage", () => personalUsagePage.reset());
    window.addEventListener("pagehide", () => personalUsagePage.reset());
  }
  if (deviceContextPage) {
    $("rowDeviceContext").classList.remove("hidden");
    $("rowDeviceContext").onclick = () => openSetPage("devicecontext");
    deviceContextPage.bind();
    // No polling. Discard status when backgrounded; enforce expiry on return.
    document.addEventListener("visibilitychange", () => {
      if (document.visibilityState === "hidden") deviceContextPage.pause();
      else deviceContextPage.expireIfDue();
    });
    window.addEventListener("storage", () => deviceContextPage.expireIfDue());
  }
  $("rowSchedule").onclick = () => openSetPage("schedule");
  $("rowFeedback").onclick = () => openSetPage("feedback");
  $("rowSearchKeys").onclick = () => openSetPage("searchkeys");
  feedbackPage.bind();
  schedulePage.bind();
  taskCenter.bind();
  renderAboutRows();
  /* 底部卡片那三颗。「立即更新」与「稍后」都写当天的日期戳：这一版今天不再弹第二次，
     不管他是点了更新还是点了拒绝——他已经知道有新版了，同一天再问是骚扰。
     那颗 <a> 的 click 只负责收尾（链接自己会跳走），不许 return false 去拦它。 */
  $("updateLaterBtn").onclick = hideUpdateSheet;
  $("updateGoBtn").onclick = () => { SHELL.checkUpdate(); hideUpdateSheet(); };
  $("updateGoLink").onclick = hideUpdateSheet;
  /* 浏览器那个「检查更新」对话框的两颗：「知道了」走层栈收起；那颗 <a> 的 click
     也只负责收尾（日志页在新标签自己打开），不许 return false 去拦它。 */
  $("updateInfoOk").onclick = closeUpdateInfo;
  $("updateInfoLog").onclick = closeUpdateInfo;
  // 改密码复用首层那套三步找回：这里再放一份字段就是第二个要各自校验、
  // 各自挡双击、各自跟后端字段名对齐的地方。showAuthView 只在那层可见时换表单，
  // 所以先把层打开，再翻到找回那张。
  $("rowPassword").onclick = () => { closeSettings(); showAuth(); showAuthView("recover"); };
  $("rowLogout").onclick = logoutCurrent;

  $("addProviderBtn").onclick = () => openBlankProviderForm("mine");
  $("addSharedBtn").onclick = () => openBlankProviderForm("admin");
  $("provForm").onsubmit = saveProvider;
  $("provTestBtn").onclick = testProviderDraft;
  $("provCancelBtn").onclick = closeProviderForm;

  // Task 9：设置页那颗「上下文长度」滑杆（#ctxRange）随这一行一起删掉了——
  // 预算的落点是上下文账本与模型卡，两处读写同一份 map，不再有第三份。
  $("memoryAddForm").onsubmit = async (e) => {
    e.preventDefault();
    await submitMemoryAdd();
  };
  $("memorySearchForm").onsubmit = (e) => {
    e.preventDefault();
    state.memoryQuery = $("memoryQuery").value.trim();
    loadMemories();
  };

  $("savePersonaBtn").onclick = () => {
    pref.setPersona(pref.sessionId, $("personaInput").value.trim());
    syncPersonaChip(); closeSettings(); setStatus("角色设定已保存");
  };
  $("clearPersonaBtn").onclick = () => {
    pref.setPersona(pref.sessionId, ""); syncPersonaChip(); setStatus("角色设定已清除");
  };

  $("saveTokenBtn").onclick = async () => {
    const token = $("tokenInput").value.trim();
    if (!token) { setStatus("令牌那一格还是空的", true); return; }
    $("saveTokenBtn").disabled = true;
    try {
      // 手工录入的凭据走 adopt：明文只活过这一次请求头，换回的是 httpOnly Cookie
      // 与服务端报回的真实身份。旧写法拿 "manual" 占位再等 loadWho 补名字，
      // 现在不必——adopt 的响应体就是 /v1/auth/me 同形的答案。
      const me = await API.adopt(token);
      $("tokenInput").value = "";          // 用完就清出输入框，不留第二眼
      addIdentity({ user_id: me.user_id, username: me.username, role: me.role });
      location.reload();   // 令牌换了就是换了人（重跑 boot 会重复绑定事件）
    } catch (e) {
      $("saveTokenBtn").disabled = false;
      setStatus("这枚凭据没被认：" + e.message, true);
    }
  };
  $("openRegister").onclick = () => { closeSettings(); showAuth("register"); };
  $("authEye").onclick = toggleAuthPass;
  $("authForgot").onclick = () => showAuthView("recover");
  // 回去登录走 showAuth 这个收口，不是只把两块表单的 class 换一换：猜错 401 之后
  // 离开这条流程的人，三句找回答案与新密码得跟着清出格子（见 clearAuthCredentials）
  $("rcBack").onclick = () => showAuth("login");
  // 填错答案不该逼人重开整张表单：退回第一步，清掉第二步留下的那两处红字（第一步
  // 没有那些格子，红字跟过来就是指着一屏已隐藏的东西），焦点落回第一步里他最后填过
  // 的那一格——确认密码
  $("regBack").onclick = () => {
    regStep = 1;
    authFail("");
    setUserError("");
    renderRegister();
    $("authPass2").focus();
  };
  $("recoverForm").onsubmit = (e) => { e.preventDefault(); submitRecovery(); };
  $("authSwitch").onclick = () => setAuthMode(authMode === "register" ? "login" : "register");
  // 提交挂在 form 上而不是某个按钮上：两个框里按回车都该等于点主按钮。
  // 第一步/第二步的分流在 submitAuth 与 submitRecovery 的最前面，不在这里。
  $("authForm").onsubmit = (e) => { e.preventDefault(); submitAuth(); };
  /* 首登改密卡（v0.24）：三格没挂 form，任何一格按回车都等于点「改密码」；
     「稍后再改」与返回键、Esc 走的是同一条 Layers.close 的路，不直接 add("hidden")。 */
  $("pwGo").onclick = () => submitPwChange();
  $("pwLater").onclick = () => Layers.close("pw");
  ["pwOld", "pwNew", "pwNew2"].forEach((id) => {
    $(id).addEventListener("keydown", (e) => { if (e.key === "Enter") submitPwChange(); });
  });
  renderRecoveryQuestions();

  /* Esc 与手机的返回键是同一个动作：退掉最上面一层。写成两段（各自判断该关哪个）就是
     两份真相——相机已经改成"关掉那一层时停轨"之后，这里漏掉一层不会报错，只会让
     指示灯一直亮着。顺序、让位、多步回退全在 layers.js 那一处算。 */
  document.addEventListener("pointerdown", (e) => {
    if (openMessageMenu && !openMessageMenu.node.contains(e.target)) closeMessageMenu();
  });
  // Touch/right-click can open actions without moving keyboard focus into them.
  document.addEventListener("focusin", (e) => {
    if (openMessageMenu && !openMessageMenu.node.contains(e.target)) closeMessageMenu();
  });
  document.addEventListener("keydown", (e) => {
    // Record keyboard modality before the single layer-stack Escape dispatch.
    if (e.target === $("openSidebar")) sidebarPointerOpening = false;
    if ($("sidebar").classList.contains("open")) sidebarKeyboardNavigation = true;
    if (e.key !== "Escape") return;
    if (closeMessageMenu(true)) { e.preventDefault(); return; }
    Layers.closeTop();
  });
}

async function exportCurrent() {
  /* 导出不再在本地拼 blob：壳那边的 WebView 收不到 blob 的下载回调，也绝不会给
     下载请求带上 Authorization 头。改成先向服务端换一张一次性票据，再把浏览器/壳
     直接指到那个真实链接上——响应带 Content-Disposition，下载自然发生。 */
  if (!state.messages.some((m) => !m.transient)) { setStatus("当前没有可导出的对话", true); return; }
  const scope = composerScope();
  const current = () => sameComposerRoute(scope) && !state.composerAuthBlocked && !state.switching;
  if (!scope.sid || !current()) { setStatus("当前对话尚未确认，请刷新后重试。", true); return; }
  try {
    const t = await API.exportTicket(scope.sid, scope.owner);
    if (!current()) return;
    // The server's one-time URL is a private receipt. Never navigate to it
    // after an owner/session transition, or accept a different URL shape.
    if (typeof t?.path !== "string" || t.path.length !== 34 ||
        !/^\/v1\/exports\/[A-Za-z0-9_-]{22}$/.test(t.path)) {
      setStatus("导出链接未核对，请重试。", true);
      return;
    }
    location.href = t.path;
  } catch (e) {
    if (current()) setStatus("导出失败：" + e.message, true);
  }
}

/** iOS Safari 的软键盘通常只缩短 visualViewport，不改变 100dvh 的布局高度。 */
function setupKeyboardAware() {
  const vv = window.visualViewport;
  if (!vv) return;
  const raf = window.requestAnimationFrame || function (fn) { return setTimeout(fn, 32); };
  let pending = false, applied = null;
  const apply = () => {
    pending = false;
    const height = mobileVisualHeight();
    if (height === applied) return;
    // 只跟随已经贴底的聊天；读历史时不能因地址栏/键盘的滚动事件拉回底部。
    const host = $("messages");
    const composerInput = $("input");
    const followBottom = document.activeElement === composerInput && host &&
      host.scrollHeight - host.clientHeight - host.scrollTop <= 64;
    applied = height;
    if (height === null) {
      document.documentElement.style.removeProperty("--fv-visual-viewport-height");
      document.body.style.height = "";
    } else {
      const cssHeight = `${height}px`;
      document.documentElement.style.setProperty("--fv-visual-viewport-height", cssHeight);
      document.body.style.height = cssHeight;
    }
    // A multiline draft can already be large before the keyboard opens.
    // Re-cap it even when the viewport changes without an input event.
    if (composerInput && (composerInput.value || composerInput.style.height) &&
        composerInput.scrollHeight > 0) autosize(composerInput);
    if (followBottom && height !== null) scrollBottom();
  };
  const schedule = () => { if (!pending) { pending = true; raf(apply); } };
  vv.addEventListener("resize", schedule);
  vv.addEventListener("scroll", schedule);
  window.addEventListener("resize", schedule); // 旋转/跨越桌面断点
  window.addEventListener("pageshow", schedule); // Safari BFCache 返回
  // 注册/设置/编辑消息也用系统键盘。blur 的补跑读取当时的实际视口，不再用旧定时器
  // 清空高度（快速从一个输入框切到另一个时会突然把 composer 推到键盘下面）。
  const afterFocusChange = () => { schedule(); setTimeout(schedule, 150); };
  document.addEventListener("focusin", afterFocusChange);
  document.addEventListener("focusout", afterFocusChange);
  schedule();
}

/* ---------------- 启动 ---------------- */
/* 读回这一条指针指向的历史。返回 null = 没什么要交代的；只读提示随 rows 返回；返回一个 Error = "这次没读回
   历史"，但**不自己写状态条**，交给 loadServerData 在三路都落定之后统一写。
   理由见那里：并发之后状态条是谁后回来谁抢，自己写就可能被 loadModels 那句
   setStatus("") 擦掉，症状从"空聊天区 + 一句实话"退化成"空聊天区 + 什么都没有"。 */
async function restore() {
  state.composerReady = null;
  const scope = composerScope();
  if (!sameComposerRoute(scope)) return null;
  // Text typed while the initial history request is in flight already
  // belongs to this editor, although sends are not yet authorized.
  if (!state.composerTextRoute) state.composerTextRoute = scope;
  if (!pref.sessionId) { state.messages = []; markComposerReady(scope); return null; }
  try {
    const full = await API.getSession(scope.sid, scope.owner);
    if (!sameComposerRoute(scope)) return null;
    if (full?.session_id !== scope.sid || !Array.isArray(full.messages)) throw Error("会话恢复未确认");
    const rows = full.messages.map(m => ({ ...projectCanonicalWebRow(m), trace: m.trace }));
    state.messages = rows;
    rememberHistoryRevision(scope, rows, full);
    await hydrateImageUrls(rows.flatMap(m => m.attachments || []));
    if (!sameComposerRoute(scope) || state.messages !== rows) return null;
    markComposerReady(scope);
    if (full.historyRevisionRequired && !full.historyRevision) return { historyWarningRows: rows };
  } catch (e) {
    if (!sameComposerRoute(scope)) return null;
    if (e.status === 404) {
      // A removed history cannot donate its visible draft to a replacement.
      composerTextDrafts.delete(composerDraftKey(scope));
      discardAttachmentDraft(scope);
      clearPending();
      pref.sessionId = ""; state.messages = [];
      restoreComposerText(composerScope());
      markComposerReady(composerScope()); return null;
    }
    state.composerReady = null; updateSendEnabled();
    return e;
  }
  return null;
}

/** 服务端数据的四步：注册成功、令牌变更后都要原样重跑一遍，不能只活在 boot 里。
 *
 * 前三步并发、第四步排最后（2026-09-22：用户报"每次重新打开网页版都要等很久才出
 * 对话界面"，分段量下来源站本机 /health p50 7ms，慢的是**趟数 × 每趟的隧道往返**，
 * 单趟 ttfb 300~430ms。旧的写法是 loadModels → loadSessions → restore 一路 await
 * 一路，光这三趟就是 1 秒左右的纯等待）。
 *
 * 并发前逐一查过的先后依赖（结论：三路彼此不相干，只有 ensureSession 真排在后面）：
 * - loadModels()：输入只有 /v1/models 那个响应；写 state.providers / serverDefault /
 *   presets，并在本机存的 pref.provider 已不可用时换成服务端默认；读 state.me
 *   （isAdmin()，零模型时按角色分流提示文案）——那是 loadWho 的产物，loadWho 仍第一。
 * - loadSessions()：写 state.sessions 并重画侧栏；renderSessions() 读 pref.sessionId
 *   只为标"当前这一条"，而 pref.sessionId 来自本机存储，在 loadWho 之前就定了。
 * - restore()：GET 的 id 也来自本机的 pref.sessionId，用不到 loadModels 带回来的
 *   provider——**这是本轮唯一一处"看起来要等 models、其实不用"**：它写进的
 *   state.messages 只被 messageNode() 消费，那里读的是 m.role / m.content 和每条
 *   附件自己的 a.kind / a.url（supports_vision 只出现在模型下拉的文案里，不参与
 *   渲染判断），三路里没有一处把 providers 喂给它。
 * - ensureSession()：两处硬依赖留到最后——判据 `!pref.sessionId && currentProvider()`
 *   里的 currentProvider() 读的是 loadModels 纠正之后的 pref.provider，函数体第一句
 *   `state.sessions.some(...)` 读的是 loadSessions 的结果。并发就并发在这三步。
 *
 * 等的是"全部落定"（Promise.allSettled）而不是"第一个坏消息"（Promise.all）：
 * Promise.all 一有人 reject 就立刻返回，剩下那几路还在跑却再没人等，boot 会拿着
 * 半空的状态渲染完，晚到的 restore() 把 state.messages 填上时已经没人重画了——
 * "会话列表好了、聊天区一直空着、也不报错"就是这么来的。allSettled 让每一路都跑到
 * 自己的终点，再把第一个失败按数组顺序（models → sessions → restore，与旧串行
 * 一致）重新抛给 boot 那个 needsAuth(e) 出口：出口只有一个，几路失败都是它。
 * 已经改写成功的 state 不回滚：谁坏了说谁，其余照旧露出来。 */
async function loadServerData() {
  const scope = composerScope();
  const [models, sessions, history] = await Promise.allSettled([
    loadModels(), loadSessions(), restore(),
  ]);
  if (scope.owner !== pref.userId || scope.origin !== location.origin ||
      scope.owner !== state.me?.user_id || scope.epoch !== messageViewEpoch ||
      scope.authGen !== (state.composerAuthGeneration || 0)) return;
  const lost = history.status === "fulfilled" ? history.value : null;
  if (lost?.historyWarningRows) {
    if (lost.historyWarningRows === state.messages) showHistoryVersionWarning();
  } else if (lost && !needsAuth(lost)) setStatus("会话加载失败：" + lost.message, true);
  const first = [models, sessions, history].find((r) => r.status === "rejected");
  if (first) throw first.reason;
  if (!pref.sessionId && currentProvider() && state.composerReady) await ensureSession(composerScope());
}

/* HTML 允许缓存 30 秒（backend/app/web/web_router.py 的 PAGE_CACHE），于是"旧页面配
   新脚本"有一个窗口，症状是缺元素、点了没反应。判断单独成函数，是为了让它在 node 里
   真跑得起来（tests/test_web_pwa.py 的 _BOOT_JS_HARNESS 同一套路）。
   缺任何一边都不跳：没登录时拿不到服务端那一版，而这次部署之前留下的旧 HTML 压根没有
   window.__ASSETS__——那种情况下瞎跳只会把人反复踢回登录页。 */
function staleBuild(local, server) {
  return Boolean(local) && Boolean(server) && local !== server;
}

/* "现在线上是哪一版"问 sw.js：它是全站唯一一个刻意不缓存的文件，内容里就带着当下的
   水印。排在 boot 最后发，不挡首屏、也不进任何一条等待链。跳过去的那一个地址带上
   ?b=<水印>，等于换一个没人缓存过的 URL，同时给"下一趟还是旧的"留一个止损点。 */
function checkBuild(local, decide) {
  fetch("sw.js?build-check=" + Date.now(), { cache: "no-store" })
    .then((res) => res.ok === false ? "" : res.text())
    .then((text) => {
      const live = (text.match(/const V = "([^"]+)"/) || [])[1];
      const jumped = new URLSearchParams(location.search).get("b");
      if (!live || !local) { if (decide) decide(undefined); return; }
      const jump = () => location.replace(location.pathname + "?b=" + encodeURIComponent(live));
      if (!staleBuild(local, live) || jumped === live) {
        if (decide) decide(null);
        return;
      }
      if (decide) decide(jump);
      else jump();
    })
    .catch(() => { if (decide) decide(undefined); });
}

// 草稿和排队消息可能留在别的会话里，跳转前必须重新看，不能沿用探测时的快照。
function webBuildBusy() {
  return $("input").value || state.pending.length || replyDraft || composerTextDrafts.size ||
    attachmentDrafts.size || attachmentOperationsBusy() || answeredEditDrafts.size || state.answerCopyDraft ||
    $("messages").querySelector(".edit-box") || state.streaming || state.controller ||
    state.currentRunId || state.composerPreparing || state.regeneration || state.pendingDispatch ||
    Object.values(state.queues || {}).some(q => q.items.length || q.sendingId) ||
    state.registering || state.switching || state.editingProvider || state.modelManage ||
    Object.values(state.compactingBySession || {}).some(Boolean) ||
    voice.armed || voice.active || cam.scope || cam.stream || Layers.depth();
}

function watchWebBuild(local) {
  if (SHELL.present || !local) return checkBuild(local);
  let latest = 0, notice, pending = false, timer, navigating = false;
  let lastActivity = -Infinity, activity = 0;
  const touch = () => { lastActivity = Date.now(); activity++; };
  const idle = () => !document.hidden && !webBuildBusy() &&
    !document.activeElement?.matches("input, textarea, select, [contenteditable]") &&
    Date.now() - lastActivity >= 1500;
  const stopTimer = () => { clearTimeout(timer); timer = undefined; };
  function retry(delay = 1000) {
    stopTimer();
    if (!pending || navigating) return;
    timer = setTimeout(() => {
      // Only poll local state while busy. Re-fetch the version once safe, so a
      // superseded or rolled-back release cannot trigger an old pending jump.
      if (idle()) probe();
      else retry();
    }, delay);
  }
  function probe(manual = false) {
    if (navigating || document.hidden) return;
    stopTimer();
    const id = ++latest, requestedActivity = activity;
    checkBuild(local, jump => {
      if (id !== latest || navigating) return;
      if (jump === undefined) { retry(10000); return; }
      if (!jump) {
        pending = false;
        notice?.remove();
        notice = null;
        return;
      }
      pending = true;
      if (idle() || (manual && requestedActivity === activity && !document.hidden && !webBuildBusy())) {
        navigating = true;
        stopTimer();
        return jump();
      }
      if (!notice) {
        notice = document.createElement("button");
        notice.id = "webBuildNotice";
        notice.type = "button";
        notice.className = "btn";
        notice.setAttribute("aria-live", "polite");
        notice.onmousedown = event => event.preventDefault();
        $("chatForm").before(notice);
      }
      notice.textContent = "网页有更新，空闲时自动刷新";
      notice.onclick = () => {
        if (webBuildBusy()) {
          notice.textContent = "请先处理草稿或等待生成结束，空闲时会自动刷新";
          return;
        }
        probe(true);
      };
      retry();
    });
  }
  const resume = () => { if (!document.hidden) probe(); };
  ["pointerdown", "keydown", "input", "scroll", "touchstart"].forEach(event =>
    document.addEventListener(event, touch, { capture: true, passive: true }));
  document.addEventListener("visibilitychange", resume);
  window.addEventListener("online", resume);
  window.addEventListener("pageshow", event => { if (event.persisted) resume(); });
  // An always-open foreground tab also receives updates without user action.
  setInterval(resume, 60000);
  probe();
}
async function boot() {
  // 先确认静态模块齐备：失败时保留原身份与草稿，不进行凭据迁移、API 调用或部分绑定。
  try {
    await ensurePageModules();
    initializePageModules();
  } catch (_) {
    // 原页面已有中性遮罩；不弹登录表单，也不让未接线的聊天按钮冒充可用。
    $("authModal").classList.add("pending");
    $("authModal").classList.remove("hidden");
    $("authPending").textContent = "应用组件未能加载，请联网后刷新或重新打开。无需重新登录。";
    checkBuild(window.__ASSETS__);
    return;
  }
  // 必须排第一：升级（老键/清单里的明文洗成 Cookie）没做完就往下读，等于把
  // 一个还在线的人当陌生人，或者让旧明文多活一个页面生命周期。
  await upgradeIdentitiesToCookie();
  bind();
  window.addEventListener("storage", onComposerStorageChanged);
  setupKeyboardAware();
  // 壳的事件入口只注册这一次。没有桥时这个数组永远没人推，注册本身无害。
  SHELL.onEvent(onShellEvent);
  updateSendEnabled();
  migrateContextPref();
  migrateContextBudget();   // 旧全局 8K 只在这一跳进「用户 + provider」map，之后不再被读作运行时口径
  syncCtxRow();   // 量程/上限先按兜底画一版，loadModels 后 renderModelSelect 会再校准
  $("connInfo").textContent = location.host;   // 这一页生命周期内的常量，不必等人进账户页才写

  /* 第一屏只能是中性层：方案 C 起本机连"有没有凭据"都看不见（httpOnly 的本意），
     "还有效吗"更必须问服务端一趟（走隧道 0.5~2 秒）。原先按有没有令牌分流，存过令牌的人依然
     先看到空聊天外壳加一个空白模型框，等 401 回来才弹层——手机上那个
     「1 → 3 → 2」的闪序就是它。现在不问完不露任何东西。 */
  showAuthPending();
  let unreachable = false;
  try {
    await loadWho();          // 先知道自己是谁：角色决定下面哪些面存在、哪些按钮该收起来
    await loadServerData();
  } catch (e) {
    if (!needsAuth(e)) {
      unreachable = true;
      setStatus("后端连接失败：" + e.message, true);
    }
  }
  // 认不出人才挡屏。连不上（503/断网）时弹一个只会失败的登录框，等于把
  // "服务没起来"伪装成"你没登录"——所以那一路露出外壳和上面那句话。
  if (state.me) hideAuth();          /* 令牌有效，含冷启动先盖了中性层那一路 */
  else if (unreachable) hideAuth();
  else showAuth(currentEntry() ? "login" : "register");   /* 记着人却被拒才换登录面；谁的会话都没有的仍停在注册 */
  refreshSessionArchiveAfterAuthReady();
  renderMessages();
  syncPersonaChip();
  sdSummaryVal();   // 设置列表里「搜索源」那行的角标：本机那半现在就准，服务端那半等进页再刷

  if ("serviceWorker" in navigator) navigator.serviceWorker.register("sw.js", { scope: "./" }).catch(() => {});
  /* 冷启动时壳里可能已经躺着一件"分享 → Fenver"送进来的文件（人在没打开网页时就分享了）。
     排在这一段最后：上传要带令牌，认不出人时传上去只会 401。没有桥它第一句就 return。 */
  if (state.me) drainShares();
  /* 「发现版本更新」排在最后一句：它既不阻塞首屏也不分登录态（端点免鉴权，版本号是壳
     报的，不是令牌的属性）。没有桥时 maybeAskUpdate 第一句就 return，浏览器里连一次
     fetch 都不会发出去。 */
  maybeAskUpdate();
  watchWebBuild(window.__ASSETS__);
  if (typeof startIdleEventPolling === "function") startIdleEventPolling();
}

document.addEventListener("DOMContentLoaded", boot);
