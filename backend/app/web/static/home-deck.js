/* Local new-chat templates from Android HomeRecommendationCatalog.kt.
   The exact catalog and rotation are checked in the cross-platform contract.
   No account history, storage, API, or model prediction is used here. */
(function (target) {
  "use strict";
  const CATALOG = [
    ["plan-deadline", "为临近的截止日期倒排计划", "按截止时间和可用时段分配工作，留出检查与缓冲时间。", "制定时间表", "我有一个临近的截止日期。先问我交付物、截止时间、当前进度和可用时段，再倒排成可执行的时间表，预留检查和缓冲时间。", "PLAN"],
    ["plan-interview", "准备一场面试", "根据岗位梳理经历、准备练习题，并安排一次模拟面试。", "开始面试准备", "我准备参加面试。先了解岗位描述和面试日期，再帮我整理与岗位相关的经历、可能的面试题和练习计划。不要替我编造经历。", "PLAN"],
    ["plan-move", "安排搬家前的准备", "把打包、物品清点和交接分成几个阶段，避免临时遗漏。", "列搬家清单", "请问我搬家日期、物品情况、是否需要搬运服务和交接要求，帮我做分阶段的打包与交接清单；标出需要我自己联系或确认的事项。", "PLAN"],
    ["plan-exam", "为下一次考试做准备", "按考点和薄弱项排复习节奏，留出练习和回顾的时间。", "安排复习计划", "我想为下一次考试做准备。请先问我考试范围、日期、目前掌握程度和每天可用时间，安排复习、练习、错题回顾的节奏。", "PLAN"],
    ["plan-appointment", "为一次预约做好准备", "根据预约信息列出到访前需要确认的材料、路线和时间。", "整理预约准备", "我会提供预约通知和地点。请根据我给的信息列出要带的材料、需提前确认的问题和到访前的时间安排，不要推测预约已经确认。", "PLAN"],
    ["plan-event-day", "安排一场活动当天的流程", "把设备、人员分工和关键时间点整理为一份执行表。", "制作活动流程表", "请先问我活动类型、日期、场地、参与人数和现有分工，再帮我制定当天的流程表、设备清单及突发情况预案。", "PLAN"],
    ["plan-workweek", "把未来一周的工作排开", "为必须完成的工作预留专注时段，标出可能冲突的时间。", "规划本周安排", "请让我列出未来一周的任务、固定安排和截止时间，帮我规划工作时段、缓冲时间和可推迟的事项，指出时间冲突。", "PLAN"],
    ["plan-mealprep", "安排一周备餐与采购", "根据用餐人数和空闲时间，把采购和备餐安排到合适的时段。", "制定备餐安排", "请问我用餐人数、饮食偏好、现有食材、预算和备餐时间，再安排一周菜单、采购清单与备餐流程。", "PLAN"],
    ["document-notes", "把会议记录变成行动清单", "从材料中区分已决定的事项、负责人、期限和留待确认的问题。", "整理会议记录", "我会提供会议记录。请提取已确认的决定、行动事项、负责人和期限，缺失的信息标为待确认，并把结果整理成清单。", "DOCUMENT"],
    ["document-quotes", "核对几份报价单", "统一规格和费用口径，列出差异、不明确的条款和追问。", "对比报价", "我会提供几份报价，请按规格、数量、单价、额外费用、交付条件逐项对照。缺失项标记为未知，并列出需要向商家确认的问题。", "DOCUMENT"],
    ["document-reading", "提炼一篇长文章的要点", "保留论据和出处，区分作者的结论与尚未证实的推测。", "梳理文章", "我会提供文章原文。请概括核心论点、支持证据和局限，标出相应段落，清楚区分文章声称的事实与作者观点。", "DOCUMENT"],
    ["document-manual", "把产品说明书变成操作指南", "整理初次使用的步骤、注意事项和常见问题。", "整理使用步骤", "我会提供产品说明资料。请按初次使用、日常操作、维护三个环节整理清晰步骤，保留原文中的警告，不补写未知的操作。", "DOCUMENT"],
    ["document-versions", "比对两份文档的修改", "找出新增、删除和含义发生变化的内容。", "核对文档版本", "我会提供旧版和新版文档。请分条整理新增、删除、措辞变化及可能影响含义的部分，引用原文位置并单列疑似遗漏。", "DOCUMENT"],
    ["document-feedback", "归纳一批用户反馈", "按问题聚类，区分具体故障、使用障碍和建议。", "整理反馈主题", "我会提供反馈内容。请按主题归类，标出实际故障、体验问题、建议及出现次数，保留代表性例子，不猜测用户未表达的需求。", "DOCUMENT"],
    ["document-table", "检查表格中的异常数据", "根据字段含义检查缺项、重复、不一致和可疑数值。", "检查表格", "我会提供需要核对的表格及字段含义。请在可见数据中检查缺失、重复、格式和不一致，列出具体行和原因，不自动修改原始数据。", "DOCUMENT"],
    ["document-notebook", "整理零散的项目笔记", "将记录归为事实、决策、待办和待补充信息。", "归档项目笔记", "我会提供零散项目笔记。请按事实、已定决策、未完成任务和待确认信息组织，不把未确认想法当作已经决定。", "DOCUMENT"],
    ["project-bug", "定位一个反复出现的故障", "先固定复现条件，再逐步缩小问题范围，记录检查结果。", "建立排查步骤", "我遇到一个反复出现的故障。请先问我设备或环境、复现步骤、异常表现和尝试过的办法，再整理一个逐步排查方案。", "PROJECT"],
    ["project-release", "为新版本准备验收", "围绕功能、回归和发布条件建立一份可核对的验收表。", "列出版本验收项", "我准备发布一个新版本。请问我变更范围、目标平台、重点功能及发布条件，列出验收与回归测试清单，区分已验证和待验证。", "PROJECT"],
    ["project-backlog", "清理项目里的遗留任务", "基于目标、影响和依赖顺序梳理未完成事项。", "梳理项目待办", "我会提供项目目标和遗留事项。请按影响、风险、依赖和预计工作量排序，建议下一批任务及其验收标准；不要假设能访问我的项目仓库。", "PROJECT"],
    ["project-portfolio", "整理作品集的结构", "选出有代表性的作品，补齐背景、过程和成果说明。", "设计作品集提纲", "我想整理作品集。先问我目标受众、作品清单和希望展示的能力，帮我设计结构、筛选标准及每个作品的说明提纲。", "PROJECT"],
    ["project-mvp", "为一个产品想法划定首版范围", "聚焦真正要解决的问题，区分必需功能和后续扩展。", "定义首版范围", "我有一个产品想法。请先问我目标用户、具体场景、资源限制和成功标准，再区分首版必需功能、暂缓项与验证方式。", "PROJECT"],
    ["project-learning", "把一个学习目标变成小项目", "确定可展示的成果和循序渐进的里程碑。", "规划实践项目", "请先问我想学习的技能、现有水平和时间，设计一个可亲手完成的实践项目，并给出分步里程碑、验收方式和学习资源方向。", "PROJECT"],
    ["project-site", "验收一个网站的主要页面", "从任务流程、移动端布局、易用性和错误状态检查遗漏。", "制定网站验收表", "我会说明网站的页面与功能，或提供界面截图。请按用户流程、移动端布局、加载及错误状态、基本可访问性整理验收清单。", "PROJECT"],
    ["project-content", "建立一套内容发布流程", "把选题、制作、审核和复盘拆成稳定的执行步骤。", "搭建内容流程", "请先问我内容类型、平台、频率、人员和审核要求，再制定从选题到发布后复盘的流程、检查表和可复用模板。", "PROJECT"],
    ["communication-followup", "跟进一件还没有答复的事", "说明背景和希望得到的反馈，起草简洁、不催促过度的消息。", "起草跟进消息", "我会提供之前的沟通背景、发送时间和期望得到的答复。请起草一条简洁礼貌的跟进消息，明确下一步请求，不发送。", "COMMUNICATION"],
    ["communication-meeting", "协调几个人的开会时间", "根据提供的空闲时段找交集，并准备几个候选时间。", "整理候选时段", "我会提供参会者的可用时段、时区和会议长度。请计算共同空闲时间并起草邀约消息，标明需要对方确认的时间，不代为发送邀请。", "COMMUNICATION"],
    ["communication-status", "给团队写一份项目进展更新", "用简明的方式交代成果、阻塞和接下来需要的协助。", "起草进展更新", "请先问我项目进度、已完成的事项、阻塞和下一步计划，帮我写一份适合发给团队的简洁进展更新，不编造进展。", "COMMUNICATION"],
    ["communication-handover", "准备一次工作交接", "把关键资料、未完成任务和需要联系的人说明白。", "写交接说明", "我会提供工作事项和交接对象。请按当前状态、资料位置、下一步负责人、时限及风险整理一份交接说明，未知项列为待补充。", "COMMUNICATION"],
    ["communication-feedback", "准备一次难开口的沟通", "将具体事实、影响和希望改变的行为整理成清楚的表达。", "拟定沟通提纲", "我会说明一件难以开口的事、双方关系和我的目标。请帮我整理基于事实的沟通提纲，兼顾界限与尊重，避免指责和猜测动机。", "COMMUNICATION"],
    ["communication-agenda", "为讨论会准备议程", "把需要决策的问题、背景材料和每项讨论时间列出来。", "起草会议议程", "我会提供会议主题、参会人员、时长和需要做出的决定。请制定简明议程，列出会前材料、讨论顺序及会后记录项。", "COMMUNICATION"],
    ["communication-request", "写一份清晰的协作请求", "让接收者理解为什么需要协助、具体交付物和时间要求。", "起草协作请求", "请先问我希望谁协助、背景、交付要求、时间和可提供的信息，然后写一条便于对方判断和回应的请求，不自动发送。", "COMMUNICATION"],
    ["communication-service", "准备向客服反映一个问题", "整理订单或设备信息、故障过程和希望采取的处理方式。", "整理反馈材料", "我会提供问题经过和相关订单或设备信息。请帮我梳理时间线、可核实证据、具体诉求和待补充内容，并起草客服反馈，不代为提交。", "COMMUNICATION"],
    ["decision-options", "对几个方案做取舍", "建立统一的评价标准，把收益、代价和不确定性摆在一起。", "制作决策对照表", "我会提供正在比较的方案和目标。请先确认我的必要条件和权重，然后逐项对比优势、代价、不确定性与可逆性，说明推荐依据。", "DECISION"],
    ["decision-laptop", "选择适合自己使用的电脑", "根据真实工作负载和预算，区分必需配置与可选升级。", "确定选购标准", "请先问我实际用途、软件、预算、便携需求和已经考虑的机型，再建立电脑选购标准；未提供的价格与规格请标注待核实。", "DECISION"],
    ["decision-tools", "比较两款工作软件是否值得换", "从现有工作流程、迁移难度和长期维护需求作比较。", "评估软件选择", "请先问我当前软件、候选软件、关键功能、数据格式和工作流程，再比较迁移成本、核心功能与风险，不假设尚未查证的产品能力。", "DECISION"],
    ["decision-subscription", "盘点哪些订阅还值得保留", "对照实际使用频率、费用和替代方案，找出值得检查的项目。", "整理订阅比较", "我会提供目前的订阅、价格、使用频率、续费日期和需求。请帮我作保留或重新评估的比较表，不代我取消或续订。", "DECISION"],
    ["decision-route", "比较几种出行方式", "综合考虑时间、费用、换乘和行李，整理各方案的取舍。", "比较出行方案", "先问我出发地、目的地、时间限制、预算和行李情况。根据我提供的几种出行方案列出时间和费用取舍，实时班次与价格标记需核实。", "DECISION"],
    ["decision-event-venue", "筛选几个活动场地", "按人数、交通、设施、预算和确认事项对比候选地点。", "制作场地比较表", "我会提供活动要求及候选场地的信息。请按容量、交通、设施、费用与待确认条件对比，列出优先候选和需要实地或电话核实的问题。", "DECISION"],
    ["decision-course", "选择适合当前阶段的课程", "结合目标、基础、投入时间和课程要求筛选选择。", "比较课程", "请先问我学习目标、当前水平、时间和预算。我会提供候选课程及大纲，请比较适配度、时间要求和实践成果，指出未知条件。", "DECISION"],
    ["decision-repair", "判断旧设备维修还是更换", "整理故障、维修报价、使用需求和可能的停用时间。", "比较维修与更换", "我会说明设备故障、现有维修报价、使用年限和替换选择。请对比预计费用、使用体验、停用时间以及不确定的风险，不提供未经确认的诊断。", "DECISION"],
    ["admin-job", "建立求职申请追踪表", "按公司和岗位整理申请信息，区分最新状态和待回复事项。", "制作申请追踪表", "我会提供求职申请记录或邮件内容。请按公司、岗位、申请日期、最新状态、需要我回复的请求、等待的回复及下一步行动制作追踪表。", "ADMIN"],
    ["admin-reimbursement", "整理一批待报销的凭证", "把金额、日期、用途和缺失凭证统一成待核对的清单。", "制作报销清单", "我会提供待报销票据和报销要求。请汇总日期、用途、金额、凭证情况和缺失项，列明需要我核对的项目，不自动提交。", "ADMIN"],
    ["admin-renewal", "整理未来需要续期的事项", "根据已有信息记录到期日、提前准备的材料和确认事项。", "整理续期清单", "我会列出需要续期的项目和已知日期。请整理清单并建议准备时间，标明规则、费用或材料中尚未核实的内容。", "ADMIN"],
    ["admin-registration", "准备活动或课程报名材料", "从报名要求提取截止时间、所需材料和待确认的条件。", "制作报名检查表", "我会提供报名通知。请逐条整理时间、所需材料、参与条件、提交方式和待确认问题，明确不完整的信息，不代我提交报名。", "ADMIN"],
    ["admin-receipts", "为杂乱的采购记录做归档", "按物品、数量、金额和购买时间整理，方便日后查找。", "整理采购记录", "我会提供采购记录与票据内容。请按类别、物品、购买时间、数量、金额、售后信息做归档，标出重复或缺失信息。", "ADMIN"],
    ["admin-travel", "核对下一次出行的准备事项", "根据行程与已有预订信息，区分需要携带、确认和准备的事项。", "建立出行清单", "我会提供行程和预订信息。请按日期列出出行准备、必要物品、需要提前确认的时间与地点，不假设预订成功。", "ADMIN"],
    ["admin-delivery", "整理几笔等待到货的订单", "根据现有订单记录列出当前状态、预计时间和需要跟进的事项。", "制作订单跟进表", "我会提供订单和物流记录。请按订单、商品、记录中的物流状态、预计到货时间及待确认事项制作跟进表。不要猜测实时物流状态。", "ADMIN"],
    ["admin-archive", "整理一套重要资料的索引", "按用途、版本和存放位置组织资料，便于后续维护。", "建立资料索引", "我会列出需要整理的资料及已有路径。请建立按用途、日期、版本和存放位置分类的索引，并单列重复和需要确认的资料。", "ADMIN"]
  ];
  const kinds = ["PLAN", "DOCUMENT", "PROJECT", "COMMUNICATION", "DECISION", "ADMIN"];
  const iconPaths = {
    PLAN: "M5.4 4h13.2l2.6 2.6V18a2.6 2.6 0 0 1-2.6 2.6H5.4A2.6 2.6 0 0 1 2.8 18V6.6A2.6 2.6 0 0 1 5.4 4ZM8 2.2v3.2M16 2.2v3.2M6 10.4h12M6 14h12M6 17.6h8",
    DOCUMENT: "M6.4 2.6h7.4l3.8 3.8v15H6.4ZM13.8 2.9v3.5h3.5M9 12.4h6M9 16.2h5l1.9-1.9",
    PROJECT: "M20.6 12a8.6 8.6 0 1 1-17.2 0 8.6 8.6 0 1 1 17.2 0M7.9 12.3l2.8 2.8 5.5-5.8",
    COMMUNICATION: "M5 5.8h13.6l2.6 2.6V16a2.2 2.2 0 0 1-2.2 2.2H5a2.2 2.2 0 0 1-2.2-2.2V8.4A2.2 2.2 0 0 1 5 5.8ZM3.6 7l8.4 5.8L20.4 7",
    DECISION: "M4.67 9.33a7.8 7.8 0 0 1 14.66 0M19.33 14.67a7.8 7.8 0 0 1-14.66 0M12 10a2 2 0 1 0 0 4 2 2 0 1 0 0-4",
    ADMIN: "M20.4 12a8.4 8.4 0 1 1-16.8 0 8.4 8.4 0 1 1 16.8 0M15.85 15.25a4.6 4.6 0 1 1 .4-6.5",
    CHEVRON: "M6.6 9.8 12 15l5.4-5.2",
  };
  const mod = (value, divisor) => ((value % divisor) + divisor) % divisor;
  function recommendations(hour, weekday, dayOfYear, epoch) {
    const bank = mod(epoch, 2) === 0 ? ["PLAN", "DOCUMENT", "COMMUNICATION"] : ["PROJECT", "DECISION", "ADMIN"];
    const visit = Math.floor(epoch / 2);
    const day = Math.max(1, Math.min(366, dayOfYear));
    const order = mod(visit + day + Math.max(1, Math.min(7, weekday)) + Math.floor(Math.max(0, Math.min(23, hour)) / 6), bank.length);
    return bank.map((_, step) => {
      const kind = bank[(order + step) % bank.length];
      const group = CATALOG.filter(row => row[5] === kind);
      return group[mod(visit + day + kinds.indexOf(kind) * 3, group.length)];
    });
  }
  function calendar(date) {
    const weekday = date.getDay() + 1;
    const day = 1 + Math.round((Date.UTC(date.getFullYear(), date.getMonth(), date.getDate()) - Date.UTC(date.getFullYear(), 0, 1)) / 86400000);
    return {hour: date.getHours(), weekday, day};
  }
  let last = null;
  function viewState(scope, date) {
    const key = JSON.stringify([scope.origin, scope.owner, scope.sid, scope.authGen, scope.epoch]);
    if (!last || last.key !== key) {
      const c = calendar(date);
      last = { key, expanded: false, weekday: c.weekday, rows: recommendations(c.hour, c.weekday, c.day, scope.epoch) };
    }
    return last;
  }
  let unbind = null;
  function reset() {
    unbind?.();
    unbind = last = null;
  }
  function icon(doc, kind) {
    // The same-document sprite supplies the SVG namespace, not an external URL.
    const ns = doc.querySelector?.("svg")?.namespaceURI;
    if (!ns) {
      const fallback = doc.createElement("span");
      fallback.setAttribute("aria-hidden", "true");
      return fallback;
    }
    const svg = doc.createElementNS(ns, "svg");
    const path = doc.createElementNS(ns, "path");
    svg.setAttribute("viewBox", "0 0 24 24");
    svg.setAttribute("aria-hidden", "true");
    svg.setAttribute("focusable", "false");
    path.setAttribute("fill", "none");
    path.setAttribute("stroke", "currentColor");
    path.setAttribute("stroke-width", "1.8");
    path.setAttribute("stroke-linecap", "round");
    path.setAttribute("stroke-linejoin", "round");
    path.setAttribute("d", iconPaths[kind]);
    svg.append(path);
    return svg;
  }
  function node(doc, name, clazz, text) {
    const el = doc.createElement(name);
    if (clazz) el.className = clazz;
    if (text !== undefined) el.textContent = text;
    return el;
  }
  function mount(root, heading, greeting, host, scope, canUse, onChoose, date = new Date()) {
    if (!root || !heading || !greeting || !host || !root.ownerDocument?.createElementNS ||
        !root.classList || !Number.isInteger(scope?.epoch)) return false;
    const doc = root.ownerDocument;
    const main = host.parentElement;
    if (!main?.classList) return false;
    unbind?.();
    const win = doc.defaultView;
    const desktopQuery = win?.matchMedia?.("(min-width: 1024px) and (hover: hover) and (pointer: fine)");
    let desktop = !!desktopQuery?.matches;
    const lease = viewState(scope, date);
    const rows = lease.rows;
    const current = () => last === lease && root.isConnected && canUse();
    root.classList.add("native-home-deck");
    greeting.textContent = "星期" + ["日","一","二","三","四","五","六"][lease.weekday - 1] + "愉快";
    const lead = node(doc, "div", "home-deck-heading");
    lead.append(greeting, heading);
    const toggle = node(doc, "button", "home-deck-collapse");
    toggle.type = "button";
    toggle.setAttribute("aria-label", "收起推荐");
    toggle.setAttribute("aria-controls", "homeRecommendationDeck");
    toggle.append(icon(doc, "CHEVRON"));
    lead.append(toggle);
    const deck = node(doc, "div", "home-deck-cards");
    deck.id = "homeRecommendationDeck";
    const cards = [];
    const previews = node(doc, "div", "home-deck-previews");
    // app.js owns browser Back and Escape. Like the attachment menu, a
    // mobile preview yields its history entry to the next sheet or drawer.
    const layers = typeof Layers === "undefined" ? null : Layers;
    const layer = "homePreview";
    let pinned = null, visible = null;
    function renderCopy({description, action, trigger}, i, focused) {
      const row = rows[i];
      description.textContent = row[focused ? 4 : 2];
      action.textContent = desktop || focused ? "填入建议" : row[3];
      action.setAttribute("aria-label", desktop || focused ? "填入建议，" + row[1] : row[3] + "，填入输入框");
      trigger.setAttribute("aria-label", (focused ? "退出预览，" : "预览建议，") + row[1]);
    }
    function preview(selected) {
      visible = selected;
      cards.forEach(({card, text, trigger}, i) => {
        if (!desktop) renderCopy(cards[i], i, i === selected);
        text.setAttribute("aria-hidden", String(!desktop || i !== selected));
        card.classList.toggle("previewing", i === selected);
        trigger.setAttribute("aria-pressed", String(i === pinned));
      });
    }
    function dismiss(restore) {
      const previous = pinned;
      pinned = null;
      if (restore && previous !== null) cards[previous].trigger.focus({preventScroll:true});
      preview(null);
    }
    function closeMobile() {
      if (desktop || pinned === null) return;
      if (layers?.top() === layer) layers.close(layer);
      else dismiss(false);
    }
    rows.forEach((row, index) => {
      const card = node(doc, "article", "home-deck-card");
      card.dataset.cardId = row[0];
      card.dataset.depth = String(index);
      const detail = node(doc, "div", "home-deck-detail");
      const description = node(doc, "p", "home-deck-description", row[2]);
      const line = node(doc, "div", "home-deck-title");
      line.append(icon(doc, row[5]), node(doc,"h3", "", row[1]));
      const action = node(doc, "button", "home-deck-action", row[3]);
      action.type = "button";
      const trigger = node(doc, "button", "home-deck-preview");
      trigger.type = "button";
      trigger.setAttribute("aria-label", "预览建议，" + row[1]);
      const text = node(doc, "p", "home-deck-prompt", row[4]);
      text.id = "homePrompt" + index;
      trigger.setAttribute("aria-describedby", text.id);
      previews.append(text);
      trigger.onclick = () => {
        if (motion || !current() || (!desktop && !lease.expanded)) return;
        if (!desktop) {
          if (pinned === index) return closeMobile();
          notice.textContent = "";
          layers?.open(layer, () => {
            if (!desktop) dismiss(current() && deck.contains(doc.activeElement));
          });
        }
        trigger.focus({preventScroll:true});
        pinned = pinned === index ? null : index;
        preview(pinned);
      };
      function reveal() {
        if (desktop && pinned === null && current()) preview(index);
      }
      function leave(event) {
        if (!desktop || card.contains(event.relatedTarget)) return;
        // A locked preview survives pointer movement, but keyboard navigation
        // must always describe the card now in focus.
        if (event.type === "focusout" && event.relatedTarget && pinned === index) pinned = null;
        if (pinned === null && visible === index) preview(null);
      }
      card.addEventListener("mouseenter", reveal);
      card.addEventListener("focusin", reveal);
      card.addEventListener("mouseleave", leave);
      card.addEventListener("focusout", leave);
      detail.append(trigger, line, description, action);
      card.append(detail);
      action.onclick = () => {
        if (motion || !current() || (!desktop && !lease.expanded)) return;
        if (desktop) dismiss(false);
        if (onChoose(row[4])) {
          notice.textContent = "";
          if (!desktop && root.isConnected && last === lease) change(false, false);
        } else notice.textContent = "请先处理当前输入或附件，再选择推荐";
      };
      cards.push({card, detail, action, trigger, text, description});
      deck.append(card);
    });
    const compact = node(doc, "button", "home-deck-compact");
    compact.type = "button";
    compact.setAttribute("aria-controls", deck.id);
    compact.setAttribute("aria-label", "展开推荐：" + rows[0][1]);
    const copy = node(doc,"div","home-deck-summary");
    copy.append(node(doc,"span","home-deck-summary-title",rows[0][1]), node(doc,"span","home-deck-summary-description",rows[0][2]));
    compact.append(icon(doc, rows[0][5]), copy, icon(doc, "CHEVRON"));
    deck.append(compact);
    const notice = node(doc,"p","home-deck-notice","");
    notice.setAttribute("role","status");
    root.append(lead, deck, previews, notice);

    // Desktop visibility is independent of the saved touch expansion state.
    function paint(expanded = desktop || lease.expanded) {
      root.dataset.desktop = String(desktop);
      previews.hidden = !desktop;
      root.dataset.expanded = String(expanded);
      main.classList.toggle("native-home-expanded", !desktop && expanded);
      compact.hidden = expanded;
      compact.setAttribute("aria-expanded", String(expanded));
      toggle.hidden = desktop || !expanded;
      toggle.setAttribute("aria-expanded", String(expanded));
      cards.forEach(({card, detail, trigger}, i) => {
        trigger.hidden = !expanded;
        renderCopy(cards[i], i, !desktop && i === pinned);
        detail.hidden = !expanded;
        card.setAttribute("aria-hidden", String(!expanded));
      });
    }
    // Keep the committed target separate from the visible position so a second
    // drag can interrupt a settle without restarting at either endpoint.
    const prompts = main.querySelector?.("#suggestions");
    const reduced = win?.matchMedia?.("(prefers-reduced-motion: reduce)");
    const editing = () => main.querySelector?.(".composer :focus");
    const clamp = n => Math.max(0, Math.min(1, n));
    let motion = null, start = null, frame = 0, suppressClick = false;

    function prepare() {
      if (motion || !win?.requestAnimationFrame || reduced?.matches || editing() ||
          host.scrollTop > 2 || !win.getComputedStyle(root).getPropertyValue("--home-motion")) return;
      // Measure both endpoints once. The expanded grid stays laid out throughout
      // the gesture. Clip the opaque surfaces instead of scaling their text.
      paint(false);
      const top = lead.getBoundingClientRect().top;
      const stack = cards.map(({card}) => card.getBoundingClientRect());
      const promptWidth = prompts?.getBoundingClientRect().width;
      paint(true);
      if (promptWidth) prompts.style.setProperty("--home-prompts-width", promptWidth + "px");
      root.dataset.moving = "";
      compact.hidden = false;
      compact.inert = toggle.inert = true;
      cards.forEach(({detail}) => { detail.inert = true; });
      motion = {
        p: Number(lease.expanded),
        lift: top - lead.getBoundingClientRect().top,
        layers: cards.map(({card}, i) => {
          const box = card.getBoundingClientRect();
          return { y: stack[i].top - box.top, crop: box.height - stack[i].height,
                   width: stack[i].width / box.width, height: stack[i].height / box.height };
        })
      };
      draw();
    }

    function draw() {
      const {p, lift, layers} = motion;
      const rest = 1 - p;
      lead.style.transform = `translateY(${lift * rest}px)`;
      prompts?.style.setProperty("--home-prompts-alpha", clamp(1 - p * 2));
      toggle.style.opacity = clamp((p - .6) / .4);
      compact.style.transform = `translateY(${layers[0].y * rest}px)`;
      compact.style.opacity = clamp(1 - p / .4);
      cards.forEach(({card, detail, action}, i) => {
        const {y, crop, width, height} = layers[i];
        // Only the rounded background scales. Text stays at its natural size.
        const sx = 1 - (1 - width) * rest, sy = 1 - (1 - height) * rest;
        card.style.transform = `translateY(${y * rest}px)`;
        card.style.setProperty("--surface-scale", `scale(${sx}, ${sy})`);
        card.style.setProperty("--surface-radius", `${20 / sx}px / ${20 / sy}px`);
        detail.style.clipPath = `inset(0 0 ${crop * rest}px round 20px)`;
        const reveal = i === 0 ? .16 : .7 + .04 * i;
        detail.style.opacity = clamp((p - reveal) / (.94 - reveal));
        action.style.opacity = clamp((p - .82) / .18);
      });
    }

    function finish(focus) {
      if (frame) win.cancelAnimationFrame(frame);
      frame = 0;
      start = null;
      if (motion) {
        motion = null;
        delete root.dataset.moving;
        compact.inert = toggle.inert = false;
        if (root.isConnected) {
          prompts?.style.removeProperty("--home-prompts-alpha");
          prompts?.style.removeProperty("--home-prompts-width");
        }
        lead.style.transform = toggle.style.opacity = compact.style.transform = compact.style.opacity = "";
        cards.forEach(({card, detail, action}) => {
          card.style.removeProperty("--surface-scale");
          card.style.removeProperty("--surface-radius");
          card.style.transform = detail.style.clipPath = detail.style.opacity = action.style.opacity = "";
          detail.inert = false;
        });
      }
      if (!root.isConnected || last !== lease) return;
      paint();
      if (!current()) return;
      if (!lease.expanded) host.scrollTop = 0;
      if (focus) (lease.expanded ? toggle : compact).focus({preventScroll:true});
    }

    function tick(now) {
      frame = 0;
      if (!current() || editing() || reduced?.matches) return finish(false);
      if (motion.settle) {
        const {from, time, duration, focus} = motion.settle;
        const t = clamp((now - time) / duration);
        if (t === 1) return finish(focus);
        motion.p = from + (Number(lease.expanded) - from) * (1 - (1 - t) ** 3);
        frame = win.requestAnimationFrame(tick);
      }
      draw();
    }

    function change(expanded, focus) {
      if (!expanded) closeMobile();
      if (expanded !== lease.expanded) {
        notice.textContent = "";
        prepare();
        lease.expanded = expanded;
      }
      start = null;
      if (!motion || motion.p === Number(expanded)) return finish(focus);
      const from = motion.p;
      motion.settle = {from, focus, time:win.performance.now(), duration:150 + 240 * Math.abs(Number(expanded) - from)};
      if (!frame) frame = win.requestAnimationFrame(tick);
    }
    compact.onclick = () => { if (!motion && current()) change(true, true); };
    toggle.onclick = () => { if (!motion && current()) change(false, true); };

    // Touch Events allow native vertical scrolling until a top-edge pull is
    // claimed. Pointer capture is only needed for mouse/pen outside the deck.
    function begin(event, point, id) {
      suppressClick = false;
      if (desktop || start || !current()) return;
      // Track even native scrolls and horizontal swipes for click rejection.
      const passive = editing() || host.scrollTop > 2 ||
          event.target?.closest?.(".home-deck-action, .home-deck-collapse") ||
          (!lease.expanded && host.scrollHeight > host.clientHeight + 2);
      start = {id, passive, x:point.clientX, y:point.clientY, expanded:lease.expanded, peak:0};
    }
    function cancel() {
      if (start?.claimed) change(start.expanded, false);
      start = null;
    }
    function track(event, point, end) {
      if (!start) return;
      if (!point || !current() || start.expanded !== lease.expanded ||
          (!start.claimed && win?.getSelection()?.isCollapsed === false)) return cancel();
      const dx = Math.abs(point.clientX - start.x);
      const travel = (point.clientY - start.y) * (start.expanded ? 1 : -1);
      if (!start.claimed) {
        if (Math.max(dx, Math.abs(travel)) < 8) {
          if (end) cancel();
          return;
        }
        suppressClick = true;
        if (start.passive || editing() || travel <= dx * 1.5 || host.scrollTop > 2 || (!end && !event.cancelable)) return cancel();
        start.claimed = true;
        if (!end && event.pointerId != null && root.setPointerCapture) {
          try { root.setPointerCapture(event.pointerId); }
          catch { return cancel(); } // Pointer already left the document.
        }
        prepare();
        if (motion) {
          motion.settle = null;
          start.from = motion.p;
        }
      }
      if (event.cancelable) event.preventDefault();
      start.peak = Math.max(start.peak, travel);
      if (motion) {
        motion.p = clamp(start.from + (start.y - point.clientY) / 220);
        if (!frame) frame = win.requestAnimationFrame(tick);
      }
      if (end) {
        const withdrew = start.peak - travel >= 20 && travel < 50;
        const commit = travel >= 42 && travel > dx * 1.5 && !withdrew && host.scrollTop <= 2;
        change(commit ? !start.expanded : start.expanded, false);
      }
    }
    root.addEventListener("click", event => {
      if (suppressClick && event.detail) {
        event.preventDefault();
        event.stopImmediatePropagation();
      }
    }, true);
    root.addEventListener("touchstart", event => {
      if (event.touches.length !== 1) { suppressClick = true; return cancel(); }
      const t = event.touches[0];
      begin(event, t, t.identifier);
    }, {passive:true});
    root.addEventListener("touchmove", event => {
      if (event.touches.length !== 1) { suppressClick = true; return cancel(); }
      if (event.touches[0].identifier === start?.id) track(event, event.touches[0], false);
    }, {passive:false});
    root.addEventListener("touchcancel", () => { suppressClick = true; cancel(); }, {passive:true});
    root.addEventListener("touchend", event => {
      if (event.touches.length) return cancel();
      track(event, Array.from(event.changedTouches).find(t => t.identifier === start?.id), true);
    });
    root.addEventListener("pointerdown", event => {
      if (event.pointerType !== "touch" && event.isPrimary && event.button === 0)
        begin(event, event, event.pointerId);
    });
    for (const type of ["pointermove", "pointerup", "pointercancel", "lostpointercapture", "pointerleave"]) {
      root.addEventListener(type, event => {
        if (event.pointerType === "touch" || event.pointerId !== start?.id) return;
        if (type === "pointermove" || type === "pointerup") track(event, event, type === "pointerup");
        else cancel();
      });
    }
    function switchLayout() {
      if (!root.isConnected || last !== lease) return;
      const focused = root.contains(doc.activeElement);
      closeMobile();
      desktop = desktopQuery.matches;
      suppressClick = false;
      dismiss(false);
      finish(false);
      if (focused && !root.contains(doc.activeElement))
        (desktop ? cards[0].trigger : lease.expanded ? toggle : compact).focus({preventScroll:true});
    }
    function outside(event) {
      if (pinned === null || !root.isConnected) return;
      if (!desktop) {
        if (!event.target.closest?.(".home-deck-card, .home-deck-collapse")) closeMobile();
        return;
      }
      if (deck.contains(event.target)) return;
      dismiss(root.contains(event.target) || event.target === host);
    }
    function escape(event) {
      if (desktop && visible !== null && event.key === "Escape" && root.isConnected &&
          (root.contains(event.target) || event.target === doc.body)) {
        event.preventDefault();
        event.stopPropagation();
        dismiss(true);
      }
    }
    doc.addEventListener?.("keydown", escape, true);
    desktopQuery?.addEventListener?.("change", switchLayout);
    doc.addEventListener?.("click", outside);
    unbind = () => {
      closeMobile();
      desktopQuery?.removeEventListener?.("change", switchLayout);
      doc.removeEventListener?.("click", outside);
      doc.removeEventListener?.("keydown", escape, true);
    };
    dismiss(false);
    main.classList.add("native-home-active");
    paint();
    return true;
  }
  const api = { mount, reset, recommendations, calendar };
  target.FenverHomeDeck = api;
})(globalThis);
