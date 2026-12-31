/* 任务中心只持有本页状态。账号和默认模型在操作发生时读取，
 * 已发出的请求仍由出发时的身份代号和请求编号约束。 */
"use strict";

function createTaskCenter({ $, API, NetMinder, needsAuth, ownerId, providerId, sessionScope, sessionCurrent }) {

  function initialTaskState(epoch = 0) {
    return {
      tasks: [],
      taskDetail: null,
      taskOpenId: "",
      taskPending: new Set(),
      taskOffset: 0,
      taskTotal: 0,
      taskWaitingTotal: 0,
      taskDraft: null,         // 仅在本页保留提交编号，断网重试沿用
      taskCreating: false,
      taskRefreshTimer: null,
      taskListRecoveryDelay: 0,
      taskListRecoveryMessage: "",
      taskDetailRecovery: null,
      taskListRead: null,
      taskDetailRead: null,
      taskEpoch: epoch,
      taskFollowupSelection: Symbol("task choice"),
      taskFollowupDraft: null,
      taskFollowupBusy: null,
      taskFollowupIntents: new Map(),
    };
  }

  const state = initialTaskState();
  let bound = false;

  /** 任务页此刻是不是真的开着（#151）：设置层与二级页都不 hidden 才算。 */
  function tasksPageOpen() {
    const page = document.querySelector('.set-page[data-page="tasks"]');
    return !!page && !$("settings").classList.contains("hidden")
      && !$("setPages").classList.contains("hidden") && !page.classList.contains("hidden");
  }

  /* ---------------- v0.35 任务面：「需要你输入」卡片 ----------------
   * 状态只从一个地方来：GET /v1/tasks/{id}。SSE 帧在这一页一个字都不读，最多算"去读一次"
   * 的提示——stream_runs 的缓冲随进程没，只有"读"才让「服务重启后这张卡片还在」成为用户
   * 自己验得了的事（他关掉页面再回来，按同一个 id 问一次就看见它）。
   *
   * 后台任务受理后即返回编号。历史任务仍走原有的同步回答接口。
   * 只有任务中心在前台且有活动任务时才刷新，写请求永远不自动重发。
   *
   * 下面几个 task* 函数是纯的（不读 $、不读 API、不读 state），沿用 accumulateTrace /
   * reminderStatusCard 的规矩：渲染判据要能在 node 里真跑一遍才算数。
   */
  const TASK_CARD_TITLE = "需要你输入";
  const TASK_WRITE_UNKNOWN_TEXT = "操作结果尚未确认。请刷新任务状态，核对后再决定是否重试。";
  const TASK_WAITING_TEXT = "等你回复";
  const TASK_EXECUTING_TEXT = "执行中";
  // 非属主与不存在的 id 在服务端是同一句 404（那是归属探测的闸）。这句话要说的是"读不到"，
  // 不是"断网"——说成断网，人就守着一颗刷新键反复敲一条永远不会有的记录。
  const TASK_GONE_TEXT = "这条任务打不开，可能已经不在了，或者本来就不属于你。";
  const TASK_STATUS_TEXT = {
    pending: "排队中", running: "执行中", waiting_user: "需要你输入",
    completed: "办完了", failed: "没办成", cancelled: "已停止",
  };

  function taskStatusText(status) {
    const key = String(status || "");
    return TASK_STATUS_TEXT[key] || key;
  }

  /** 进度只在游标真的给了两个数时才说。缺任何一个就当没说：猜出来的"第 1 / 0 步"比空白更坏。 */
  function taskProgressLine(detail) {
    const cursor = (detail && detail.resume_cursor) || {};
    const progressNumber = value => typeof value === "number" ? value
      : typeof value === "string" && /^[0-9]{1,16}$/.test(value) ? Number(value) : NaN;
    const idx = progressNumber(cursor.subtask_index);
    const total = progressNumber(cursor.subtask_total);
    if (!Number.isSafeInteger(idx) || !Number.isSafeInteger(total) || idx < 0 || idx >= total) return "";
    return "第 " + (idx + 1) + " / " + total + " 步";
  }

  /** 时限那一句的唯一出处：只看 waiting_expires_at 这一个已有键，不引入客户端自己的状态。
   *  默认窗口是 0，后端把 0（以及读不懂的坏值）归成"永不做废"，于是 waiting_expires_at
   *  就是 None——这一格无可数之物，既不说数字也不说"无限"，只说人该做什么。非正的剩余
   *  同理：窗口坏没坏这一页判不了，而服务端还在等，就不该替它说"时限已过"。
   *  正数剩余一律向上取整到秒：不足 1 秒说「1 秒内回复」，只有真到点才说「等你回复」。
   *  后者是"没有时限"的那句话，拿它说一个正在走的倒计时，人会以为不用急。 */
  function taskWaitingLine(detail, nowMs) {
    const raw = detail && detail.waiting_expires_at;
    if (!raw) return TASK_WAITING_TEXT;
    const at = Date.parse(String(raw));
    if (!Number.isFinite(at)) return TASK_WAITING_TEXT;
    const left = Math.ceil((at - (nowMs === undefined ? Date.now() : nowMs)) / 1000);
    if (left <= 0) return TASK_WAITING_TEXT;
    if (left < 60) return left + " 秒内回复";
    return Math.ceil(left / 60) + " 分钟内回复";
  }

  /** 卡片上那句"这一条在干什么"。busy 是提交在途这件事的界面表达，不是任务的状态——
   *  任务自己那一刻说什么，等这次读回来算它自己的。 */
  function taskStatusLine(detail, busy) {
    if (!detail) return "";
    if (busy) return TASK_EXECUTING_TEXT;
    const label = taskStatusText(detail.status);
    // 超时作废与用户自己取消在 status 上是同一个词，服务端用 end_reason 分开这两件事。
    if (String(detail.status || "") === "cancelled"
        && String(detail.end_reason || "") === "cancelled_by_timeout") {
      return label + " · 等回复等得太久";
    }
    return label;
  }

  /** 整张卡片要画的东西，一次算完。detail 为空（没选中 / 读不到）时 visible=false，
   *  于是画出来的是一个不占位的空壳——这一页本来就没有可回答的东西。 */
  function taskCardView(detail, opts) {
    const o = opts || {};
    const view = { visible: false, title: "", question: "", progress: "",
                   waiting: "", canAnswer: false, state: "", busy: !!o.busy };
    view.state = taskStatusLine(detail, o.busy);
    if (!detail) return view;
    if (String(detail.status || "") !== "waiting_user") return view;
    const cursor = detail.resume_cursor || {};
    if (detail.approval) return view;
    view.visible = true;
    view.title = TASK_CARD_TITLE;
    view.question = String(cursor.question || "");
    view.progress = taskProgressLine(detail);
    view.waiting = taskWaitingLine(detail, o.now);
    // can_resume 是布尔字段、不是状态字面量（服务端 A1 的不变式：它 ⟺ waiting_user）。
    // 这里照读它，因为"这一态"与"这一步真能接住一句话"是两件事，游标种类认不认得只有
    // 服务端判得准——读侧不许替它猜一个能按的键。
    view.canAnswer = detail.can_resume === true && !o.busy;
    return view;
  }

  /** 把卡片画进这一页。骨架在 index.html 的 #paneTasks 里，字符串一个都不从服务端进 HTML。 */
  function paintTaskCard(node, view) {
    const card = node && node.querySelector ? node.querySelector(".msg-task") : null;
    if (!card || !view) return;
    card.classList.toggle("hidden", !view.visible);
    const put = (sel, text) => {
      const el = card.querySelector(sel);
      if (el) el.textContent = text || "";
    };
    put(".task-card-head", view.title);
    put(".task-question", view.question);
    put(".task-progress", view.progress);
    put(".task-waiting", view.waiting);
    // 状态句是这一页唯一说"它此刻在干什么"的地方。骨架里它带着 hidden（style.css 又是
    // display:none），所以有句子就必须在这里摘掉——只写 textContent 等于没写。
    const stateEl = card.querySelector(".task-state");
    if (stateEl) {
      stateEl.textContent = view.state || "";
      stateEl.classList.toggle("hidden", !view.state);
    }
    // 表单跟着卡片在不在场：提交在途时只置忙（控件由提交那一侧禁用），不许收起——
    // 收起后人就看不见自己在等什么，还以为刚才那一下没反应。
    const form = card.querySelector(".task-answer");
    if (form) form.classList.toggle("hidden", !view.visible);
    card.classList.toggle("busy", !!view.busy);
  }

  function setTaskError(text) {
    const el = $("taskError");
    if (!el) return;
    el.textContent = text || "";
    el.classList.toggle("hidden", !text);
  }

  // 管理员在个人任务页也只能回复自己的任务。全量记录仍可在管理页只读查看。
  function taskBelongsToMe(row) {
    const owner = ownerId();
    return !!owner && !!row && row.user_id === owner && !!row.task_id;
  }

  function renderTaskList() {
    const box = $("taskList");
    if (!box) return;
    box.innerHTML = "";
    const list = Array.isArray(state.tasks) ? state.tasks : [];
    const count = state.taskWaitingTotal ?? list.filter(row => row.status === "waiting_user").length;
    const offset = state.taskOffset || 0;
    const total = state.taskTotal ?? list.length;
    $("taskTotal").textContent = total ? (offset + 1) + "–" + (offset + list.length) + " / " + total : "";
    $("taskPager").classList.toggle("hidden", total <= API.taskPageSize && !offset);
    $("taskPrev").disabled = offset === 0;
    $("taskNext").disabled = offset + list.length >= total;
    const badge = $("taskWaitingCount");
    if (badge) badge.textContent = count ? count + " 条待回复" : "";
    const empty = $("taskEmpty");
    if (empty) {
      empty.classList.toggle("hidden", list.length > 0);
      empty.textContent = $("taskFilter").value || offset ? "这里暂时没有符合条件的任务。"
        : "还没有任务。写下目标，交给助手分步处理。";
    }
    list.forEach((row) => {
      const id = String(row.task_id || "");
      const li = document.createElement("li");
      li.className = "task-item";
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "task-pick";
      btn.classList.toggle("on", !!id && id === state.taskOpenId);
      const goal = document.createElement("span");
      goal.className = "task-goal";
      goal.textContent = String(row.goal || "（没写目标）");
      const meta = document.createElement("span");
      meta.className = "task-meta-line";
      // 列表端的进度是服务端拼好的 "已完成/总数"，照原样带出来；这一页不自己算步数。
      const label = row.interrupted_by_restart ? "已中断"
        : row.awaiting_approval ? "等待授权" : row.stop_requested ? "正在停止" : taskStatusText(row.status);
      meta.textContent = [label, row.progress === "0/0" ? "" : String(row.progress || "")]
        .filter(Boolean).join(" · ");
      btn.appendChild(goal);
      btn.appendChild(meta);
      btn.onclick = () => { openTaskDetail(id); };
      li.appendChild(btn);
      box.appendChild(li);
    });
  }

  /** Completion and delivery are two different server facts. Old or
   * unlinked details, and malformed receipts, add no inferred delivery state. */
  function taskPublicationView(detail) {
    const blank = { line: "", pending: false };
    const p = detail?.result_publication, sid = detail?.steering?.session_id;
    if (detail?.status !== "completed" || detail.background !== true ||
        detail.interrupted_by_restart === true || detail.stop_requested === true || detail.cancelled === true ||
        typeof detail.final_answer !== "string" || !detail.final_answer.trim() ||
        typeof sid !== "string" || !sid.trim() || sid.length > 128 ||
        !p || !Object.prototype.hasOwnProperty.call(p, "message_ref")) return blank;
    if (p.status === "published") {
      return typeof p.message_ref === "string" &&
        /^[a-f0-9]{8}-[a-f0-9]{4}-5[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}$/.test(p.message_ref)
        ? { line: "结果已写入相关聊天。", pending: false } : blank;
    }
    if (p.message_ref !== null) return blank;
    switch (p.status) {
      case "pending": return { line: "结果待写入相关聊天，可先在这里查看。", pending: true };
      case "session_missing": return { line: "相关聊天已不可用，结果保留在此。", pending: false };
      case "conflict": return { line: "聊天送达未确认，结果保留在此。", pending: false };
      case "too_large": return { line: "结果太长，未写入聊天，可在这里查看。", pending: false };
      case "capacity": return { line: "聊天记录已达上限，结果保留在此。", pending: false };
      case "not_ready": return { line: "结果未确认写入聊天。", pending: false };
      default: return blank;
    }
  }

  function paintTaskInfo(detail) {
    $("taskInfo").classList.toggle("hidden", !detail);
    const d = detail || {};
    const active = d.status === "running" && !d.interrupted_by_restart;
    const busy = state.taskPending.has(d.task_id);
    const steps = Array.isArray(d.subtasks) ? d.subtasks : [];
    const results = Array.isArray(d.step_results) ? d.step_results : Array.isArray(d.results) ? d.results : [];
    // A missing or contradictory cursor is not evidence of zero or all steps done.
    const rawDone = d.current_subtask;
    const parsedDone = typeof rawDone === "number" ? rawDone
      : typeof rawDone === "string" && /^[0-9]{1,16}$/.test(rawDone) ? Number(rawDone) : NaN;
    const done = Number.isSafeInteger(parsedDone) && parsedDone >= 0 && parsedDone <= steps.length
      ? parsedDone : -1;
    const phases = { plan: "正在规划", summary: "正在汇总", answer: "正在处理回答" };
    const approval = d.background && d.status === "waiting_user" && d.approval;
    const label = d.interrupted_by_restart ? "服务重启，任务已中断"
      : approval ? (approval.pending ? "等待授权" : "授权已失效")
      : d.stop_requested ? "当前步骤结束后停止"
      : active && phases[d.phase] || taskStatusLine(detail, false);
    $("taskTitle").textContent = String(d.goal || "");
    $("taskSummary").textContent = label + (steps.length ? (done < 0
      ? " · 步骤进度尚未确认" : " · 已完成 " + done + " / " + steps.length + " 步") : "");
    $("taskOutcome").textContent = String(d.final_answer || "");
    const publication = $("taskPublication"), publicationLine = taskPublicationView(detail).line;
    if (publication) {
      if (publication.textContent !== publicationLine) publication.textContent = publicationLine;
      publication.classList.toggle("hidden", !publicationLine);
    }
    const uncertain = (d.interrupted_by_restart || d.status === "failed") && !d.checkpoint_id
      && (d.phase === "tool" || d.phase === "answer");
    $("taskIssue").textContent = [d.error,
      uncertain ? "工具可能已经执行，请先核对结果，避免重复操作。" : "",
      d.checkpoint_id ? "继续时只重试未完成的部分，可能产生新的模型用量。" : ""]
      .filter(Boolean).join("\n");
    const u = d.task_usage;
    $("taskCost").textContent = u && u.calls
      ? u.calls + " 次模型调用 · " + (u.unknown_usage ? "已知 " : "") + u.total_tokens
        + " token · " + (u.unknown_usage ? "部分用量未知" : u.credits == null
          ? "积分未知" : "约 " + u.credits + " 积分") : "";
    const box = $("taskSteps");
    // 同一条任务刷新时保留展开的结果，切换任务时清空。
    const expanded = new Set(box.taskId === d.task_id && box.querySelectorAll
      ? Array.from(box.querySelectorAll("details")).filter(el => el.open).map(el => el.stepIndex) : []);
    box.taskId = d.task_id;
    box.innerHTML = "";
    steps.forEach((step, i) => {
      const item = document.createElement("li");
      const current = i === done && (active || d.status === "waiting_user");
      item.className = i < done ? "done" : current ? "current" : "";
      const title = (done < 0 ? "步骤状态未确认" : i < done ? "已完成" : current ? label : "未完成") + " · " + step;
      if ((i < done || done < 0) && typeof results[i] === "string" && results[i]) {
        const part = document.createElement("details");
        part.stepIndex = i;
        part.open = expanded.has(i);
        const summary = document.createElement("summary");
        summary.textContent = title;
        part.appendChild(summary);
        const result = document.createElement("p");
        result.textContent = String(results[i]);
        part.appendChild(result);
        item.appendChild(part);
      } else item.textContent = title;
      box.appendChild(item);
    });
    const stop = d.status === "waiting_user" || d.interrupted_by_restart || d.status === "pending"
      || (active && d.background && d.phase !== "summary" && d.phase !== "answer");
    const canDecide = approval && approval.pending === true && d.waiting_since && approval.plan_summary;
    $("taskApproval").classList.toggle("hidden", !approval);
    $("taskApprovalPlan").textContent = approval ? String(approval.plan_summary || "") : "";
    $("taskApprovalTime").textContent = !approval ? "" : canDecide
      ? "仅授权这一次操作，截止 " + new Date(approval.expires_at * 1000).toLocaleTimeString()
      : "此次授权已失效，不会自动执行。请停止任务后重新发起。";
    $("taskAllow").disabled = $("taskReject").disabled = busy || !canDecide;
    $("taskResume").classList.toggle("hidden", !d.checkpoint_id);
    $("taskResume").disabled = busy || !d.checkpoint_id;
    $("taskStop").classList.toggle("hidden", !stop || !!d.stop_requested);
    $("taskStop").disabled = busy || !stop || !!d.stop_requested;
  }

  function paintTasks() {
    paintTaskInfo(state.taskDetail);
    const view = taskCardView(state.taskDetail, { busy: state.taskPending.has(state.taskOpenId) });
    paintTaskCard($("paneTasks"), view);
    $("taskAnswerBtn").disabled = !view.canAnswer;
    $("taskAnswerInput").disabled = !view.canAnswer;
    if (typeof paintTaskFollowup === "function") paintTaskFollowup();
  }

  /* The server accepts only a persisted, exact user message reference. This
   * preview does not start an ordinary paid chat or invent a new message. */
  function followupUuid(value) {
    return typeof value === "string" && /^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$/.test(value);
  }

  function followupTarget(detail, accepting = true) {
    const owner = ownerId();
    const s = detail?.steering;
    if (!owner || detail?.user_id !== owner || detail.background !== true ||
        !followupUuid(detail.task_id) || !followupUuid(s?.session_id) ||
        !followupUuid(s?.attempt_id) || typeof s?.provider_id !== "string" ||
        !s.provider_id.trim() || s.provider_id.length > 128 ||
        (accepting && (detail.status !== "running" || detail.stop_requested !== false ||
          detail.interrupted_by_restart || s.accepts_input !== true))) return null;
    return { owner, origin: location.origin, id: detail.task_id, session: s.session_id,
      provider: s.provider_id, attempt: s.attempt_id };
  }

  function sameFollowupTarget(a, b) {
    return !!a && !!b && ["owner","origin","id","session","provider","attempt"].every(k => a[k] === b[k]);
  }

  function followupLease(target) {
    return { target, epoch: state.taskEpoch, selection: state.taskFollowupSelection };
  }

  function followupOwnerCurrent(lease) {
    return lease.epoch === state.taskEpoch && lease.target.owner === ownerId() &&
      lease.target.origin === location.origin;
  }

  function followupCurrent(lease) {
    return followupOwnerCurrent(lease) && tasksPageOpen() &&
      lease.selection === state.taskFollowupSelection && lease.target.id === state.taskOpenId &&
      sameFollowupTarget(lease.target, followupTarget(state.taskDetail, false));
  }

  function followupReceipt(receipt, intent) {
    return receipt && receipt.request_id === intent.request_id &&
      receipt.message_ref === intent.message_ref &&
      (receipt.status === "recorded" || receipt.status === "included") &&
      typeof receipt.replayed === "boolean" ? receipt.status : null;
  }

  function followupReadback(detail, target, intent) {
    if (!sameFollowupTarget(target, followupTarget(detail, false))) return null;
    const rows = detail.steering.followups;
    if (!Array.isArray(rows)) return null;
    const exact = rows.filter(row => row && row.message_ref === intent.message_ref);
    return exact.length === 1 ? followupReceipt(exact[0], intent) : null;
  }

  function followupCandidates(session, target, detail) {
    if (session?.session_id !== target.session || !Array.isArray(session.messages) ||
        !sameFollowupTarget(target, followupTarget(detail, false)) ||
        !Array.isArray(detail.steering.followups)) return [];
    const refs = new Map();
    for (const row of session.messages) {
      if (row && typeof row.message_ref === "string") refs.set(row.message_ref, (refs.get(row.message_ref) || 0) + 1);
    }
    const used = new Set(detail.steering.followups.map(row => row?.message_ref));
    // Exclude old rows without server provenance, assistants, attachment-only
    // content and duplicates. The exact scoped server checks still decide.
    return session.messages.filter(row => row && row.role === "user" &&
      followupUuid(row.message_ref) && refs.get(row.message_ref) === 1 && !used.has(row.message_ref) &&
      row.source_provider_id === target.provider && !row.attachments?.length && typeof row.content === "string" &&
      !!row.content.trim() && [...row.content].length <= 4000)
      .map(row => ({ ref: row.message_ref, text: row.content }));
  }

  function followupKey(target, ref) {
    return JSON.stringify([target.origin,target.owner,target.id,target.session,target.provider,target.attempt,ref]);
  }

  function followupNotice(text) {
    $("taskFollowupNotice").textContent = text || "";
  }

  function resetFollowupSelection() {
    state.taskFollowupSelection = Symbol("task choice");
    state.taskFollowupDraft = null;
    $("taskFollowupSelect").innerHTML = ""; // remove old message text on identity/task transition
    $("taskFollowupSelect").value = "";
    $("taskFollowupPreview").textContent = "";
    followupNotice("");
  }

  function paintTaskFollowup() {
    const card = $("taskFollowup");
    if (!card) return; // Old cached markup never enables a new write path.
    const target = followupTarget(state.taskDetail, false);
    const accepting = followupTarget(state.taskDetail);
    let prior = null;
    if (target) {
      for (const entry of state.taskFollowupIntents.values()) {
        if (!sameFollowupTarget(entry.target, target)) continue;
        const confirmed = followupReadback(state.taskDetail, target, entry.body);
        if (confirmed) entry.state = confirmed;
        // 重开详情时优先提醒未确认的提交，否则显示最近一次补充的回执。
        if (prior?.state !== "unknown") prior = entry;
      }
    }
    const draft = state.taskFollowupDraft;
    const same = !!draft && sameFollowupTarget(draft.lease.target, target) && followupCurrent(draft.lease);
    const attempt = same && draft.selected && state.taskFollowupIntents.get(followupKey(target, draft.selected.ref));
    const uncertain = attempt?.state === "unknown";
    card.classList.toggle("hidden", !target || (!accepting && !uncertain && !attempt && !prior));
    $("taskFollowupLoad").disabled = !accepting || !!state.taskFollowupBusy;
    $("taskFollowupChoice").classList.toggle("hidden", !same || !draft.rows.length);
    $("taskFollowupSelect").disabled = !!state.taskFollowupBusy;
    $("taskFollowupSend").classList.toggle("hidden", !same || !draft.rows.length || !accepting || uncertain || !!attempt);
    $("taskFollowupSend").disabled = !draft?.selected || !!state.taskFollowupBusy || !!attempt || !accepting;
    $("taskFollowupCheck").classList.toggle("hidden", !uncertain);
    $("taskFollowupCheck").disabled = !!state.taskFollowupBusy;
    if (same && draft.selected) {
      $("taskFollowupPreview").textContent = draft.selected.text;
      if (attempt?.state === "recorded" || attempt?.state === "included") {
        followupNotice(attempt.state === "recorded" ? "已记录补充；尚未确认任务读取。"
          : "已纳入一次模型输入；不代表已执行或批准操作。");
      } else if (uncertain) followupNotice("提交结果尚未确认。只核对，不重复发送。");
    } else if (!same) {
      $("taskFollowupPreview").textContent = "";
      if (!state.taskFollowupBusy && prior) followupNotice(prior.state === "unknown"
        ? "有一次补充结果未确认；请刷新任务状态核对。不要重复发送。"
        : prior.state === "included" ? "已纳入一次模型输入；不代表已执行或批准操作。"
          : "已记录补充；尚未确认任务读取。");
    }
  }

  async function loadTaskFollowupChoices() {
    const target = followupTarget(state.taskDetail);
    if (!target || target.id !== state.taskOpenId || state.taskFollowupBusy || !tasksPageOpen()) return;
    resetFollowupSelection();
    const lease = followupLease(target);
    const gate = state.taskFollowupBusy = Symbol();
    followupNotice("正在读取关联对话…");
    paintTaskFollowup();
    try {
      const detail = await API.getFollowupTask(target.id, target.owner);
      if (!followupCurrent(lease)) return;
      if (!sameFollowupTarget(target, followupTarget(detail))) {
        followupNotice("任务已变更或不再接受补充。"); return;
      }
      const session = await API.getSession(target.session, target.owner);
      if (!followupCurrent(lease)) return;
      const rows = followupCandidates(session, target, detail);
      const chooser = $("taskFollowupSelect");
      chooser.innerHTML = "";
      const hint = document.createElement("option");
      hint.value = ""; hint.textContent = "请选择消息"; chooser.appendChild(hint);
      rows.forEach((row, index) => {
        const option = document.createElement("option");
        option.value = row.ref;
        option.textContent = (index + 1) + ". " + [...row.text].slice(0, 100).join("") +
          ([...row.text].length > 100 ? "…" : "");
        chooser.appendChild(option);
      });
      chooser.value = "";
      state.taskFollowupDraft = { lease, rows, selected: null };
      followupNotice(rows.length ? "只补充所选消息，不会重发对话或停止任务。" : "没有可补充的已发送消息。");
    } catch (_) {
      if (followupCurrent(lease)) followupNotice("未能核对关联对话；没有发送补充。");
    } finally {
      if (followupOwnerCurrent(lease) && state.taskFollowupBusy === gate) {
        state.taskFollowupBusy = null;
        paintTaskFollowup();
      }
    }
  }

  function chooseTaskFollowup() {
    const draft = state.taskFollowupDraft;
    if (!draft || !followupCurrent(draft.lease) || state.taskFollowupBusy) return;
    draft.selected = draft.rows.find(row => row.ref === $("taskFollowupSelect").value) || null;
    followupNotice(draft.selected ? "确认补充此消息；任务仍继续执行。" : "");
    $("taskFollowupPreview").textContent = draft.selected?.text || "";
    paintTaskFollowup();
  }

  async function submitTaskFollowup(checkOnly = false) {
    const draft = state.taskFollowupDraft;
    if (!draft?.selected || !followupCurrent(draft.lease) || state.taskFollowupBusy) return;
    const { lease, selected } = draft;
    const target = lease.target, key = followupKey(target, selected.ref);
    const previous = state.taskFollowupIntents.get(key);
    if (checkOnly ? previous?.state !== "unknown" : !!previous) return;
    const gate = state.taskFollowupBusy = Symbol();
    const body = checkOnly ? previous.body : {
      request_id: taskRequestId(), session_id: target.session, expected_user_id: target.owner,
      expected_provider_id: target.provider, expected_attempt_id: target.attempt,
      message_ref: selected.ref, association: "explicit",
    };
    let attempted = checkOnly;
    followupNotice(checkOnly ? "正在核对…" : "正在核对任务和消息…");
    paintTaskFollowup();
    try {
      const detail = await API.getFollowupTask(target.id, target.owner);
      if (!followupCurrent(lease)) return;
      if (checkOnly) {
        const status = followupReadback(detail, target, body);
        if (status) state.taskFollowupIntents.set(key,{ body,target,state:status });
        return;
      }
      if (!sameFollowupTarget(target, followupTarget(detail))) {
        followupNotice("任务已变更或不再接受补充；没有发送。"); return;
      }
      const session = await API.getSession(target.session,target.owner);
      if (!followupCurrent(lease)) return;
      const exact = followupCandidates(session,target,detail)
        .find(row => row.ref === selected.ref && row.text === selected.text);
      if (!exact || !sameFollowupTarget(target,followupTarget(state.taskDetail))) {
        followupNotice("所选消息或任务已变更；没有发送。"); return;
      }
      attempted = true;
      // Reserve before awaiting transport. No automatic POST retry even if
      // an error occurs or the account changes while the server is writing.
      state.taskFollowupIntents.set(key,{body,target,state:"unknown"});
      let result = null;
      try { result = await API.addTaskFollowup(target.id,target.owner,body); }
      catch (_) { /* uncertain until one read-only canonical readback */ }
      if (!followupOwnerCurrent(lease)) return;
      const confirmed = followupReceipt(result,body);
      if (confirmed) { state.taskFollowupIntents.set(key,{body,target,state:confirmed}); return; }
      if (!followupCurrent(lease)) return;
      const canonical = await API.getFollowupTask(target.id,target.owner);
      if (!followupCurrent(lease)) return;
      const recovered = followupReadback(canonical,target,body);
      if (recovered) state.taskFollowupIntents.set(key,{body,target,state:recovered});
    } catch (_) {
      if (followupCurrent(lease) && !attempted) followupNotice("核对失败；没有发送补充。");
    } finally {
      if (followupOwnerCurrent(lease) && state.taskFollowupBusy === gate) {
        state.taskFollowupBusy = null;
        paintTaskFollowup();
      }
    }
  }

  function captureTaskLinkage() {
    const check = $("taskLinkSession");
    if (!check?.checked) return { ok: true, scope: null };
    const scope = typeof sessionScope === "function" ? sessionScope() : null;
    if (!scope || scope.owner !== ownerId() || !followupUuid(scope.sid) ||
        typeof sessionCurrent !== "function" || !sessionCurrent(scope)) {
      setTaskError("当前对话未确认。请返回对话确认，或取消关联后再执行。");
      return { ok: false, scope: null };
    }
    return { ok: true, scope };
  }

  async function openTaskDetail(taskId, quiet = false) {
    const id = String(taskId || "");
    // 换身份会把 taskEpoch +1。这个函数自己也要从头记一次、落地前再比一次：await 可以被
    // 任何一次 reset 插进来，而"上一层的收尾比过了"不代表这一枪回来时页面还是同一个人的。
    // 对不上就整段丢掉：不写 state、不画 DOM、不动错误条与输入框。
    const epoch = state.taskEpoch;
    const read = state.taskDetailRead = Symbol();
    const readOwner = ownerId();
    const previous = state.taskDetail;
    const wasPendingDelivery = taskBelongsToMe(previous) && taskPublicationView(previous).pending;
    // Only this exact read may reuse its owner-bound retry token; keep the
    // decision local to the lifecycle boundary rather than an outer helper.
    const savedRetry = state.taskDetailRecovery;
    const priorRetry = savedRetry && savedRetry.owner === readOwner &&
      savedRetry.id === state.taskOpenId ? savedRetry : null;
    if (!quiet || state.taskOpenId !== id) {
      if (wasPendingDelivery || priorRetry) clearTimeout(state.taskRefreshTimer);
      state.taskDetailRecovery = null;
    }
    const retry = quiet && priorRetry?.id === id ? priorRetry : null;
    const input = $("taskAnswerInput");
    if (state.taskOpenId !== id) {
      input.value = "";
    }
    if ((state.taskOpenId !== id || !quiet) && typeof resetFollowupSelection === "function" && $("taskFollowup"))
      resetFollowupSelection();
    state.taskOpenId = id;
    if (!quiet || !id || !previous || previous.task_id !== id) {
      state.taskDetail = null;
      if (!retry) setTaskError("");
      paintTasks();
    }
    renderTaskList();
    if (!id) return;
    try {
      const detail = await API.getTask(id);
      if (epoch !== state.taskEpoch || read !== state.taskDetailRead) return;
      if (!taskBelongsToMe(detail) || detail.task_id !== id) {
        throw Object.assign(new Error(TASK_GONE_TEXT), { status: 404 });
      }
      // 同一任务也可能已经走到下一道问题。只有原来的停点才保留未发出的草稿。
      if (!previous || previous.task_id !== id || !taskCardView(detail).canAnswer
          || previous.waiting_since !== detail.waiting_since
          || JSON.stringify(previous.resume_cursor) !== JSON.stringify(detail.resume_cursor)) {
        input.value = "";
      }
      state.taskDetail = detail;
      if (retry && $("taskError")?.textContent === retry.message) setTaskError("");
      state.taskDetailRecovery = null;
    } catch (e) {
      if (epoch !== state.taskEpoch || read !== state.taskDetailRead) return;
      state.taskDetail = null;
      input.value = "";
      if (quiet && (e instanceof TypeError || [502, 503, 504].includes(e?.status)) &&
          readOwner && readOwner === ownerId() &&
          (retry || (wasPendingDelivery && previous.task_id === id)) &&
          document.visibilityState === "visible" && tasksPageOpen()) {
        const delay = Math.min(60000, Math.max(10000, (retry?.delay || 0) * 2));
        const message = "上次结果待写入相关聊天，暂时无法确认最新状态，将自动重试。";
        state.taskDetailRecovery = { owner: readOwner, id, delay, message };
        setTaskError(message);
        NetMinder.note(e);
        paintTasks();
        return;
      }
      state.taskDetailRecovery = null;
      setTaskError(taskErrorLine(e));
      // 404 是服务端好好回的一句话，不是"请求根本没出设备"，不该弹断网卡片；
      // 401 由 needsAuth 落登录页，也不该在这里再说一句读不到。
      if (!(e && e.status === 404) && !needsAuth(e)) NetMinder.note(e);
    }
    paintTasks();
    if (!quiet && state.taskDetail && (wasPendingDelivery || taskPublicationView(state.taskDetail).pending))
      watchTasks();
  }

  /** 错误怎么说法：404 有自己那句话（归属的事），其余照服务端给的原因说，
   *  连不上（fetch 抛 TypeError）说成连不上。把前一种当网络故障重试是这一页最贵的错。 */
  function taskErrorLine(e, writing = false) {
    if (!e) return "";
    if (writing && (!Number.isInteger(e.status) || e.status >= 500)) return TASK_WRITE_UNKNOWN_TEXT;
    if (e.status === 404) return TASK_GONE_TEXT;
    if (e instanceof TypeError) return "连不上服务端，任务状态还没读到。";
    if (e.status === 401) return "";
    return String(e.message || "任务状态没读到。");
  }

  function watchTasks(minimumDelay = 0) {
    // These guards are evaluated again inside the timer, not captured as
    // permission to read from whichever account is current when it fires.
    const retry = () => {
      const r = state.taskDetailRecovery;
      return r && r.owner === ownerId() && r.id === state.taskOpenId ? r : null;
    };
    const pendingDeliveryRead = () => {
      const selected = state.taskDetail;
      return !!retry() || (taskBelongsToMe(selected) &&
        selected.task_id === state.taskOpenId && taskPublicationView(selected).pending);
    };
    clearTimeout(state.taskRefreshTimer);
    const visible = state.taskDetail ? state.tasks.concat(state.taskDetail) : state.tasks;
    const running = visible.some(t => !t.interrupted_by_restart
      && (t.status === "running" || t.status === "pending"));
    const waiting = visible.some(t => t.status === "waiting_user");
    const pendingDelivery = pendingDeliveryRead();
    if ((!running && !waiting && !pendingDelivery)
        || document.visibilityState !== "visible" || !tasksPageOpen()) return;
    const epoch = state.taskEpoch, selection = state.taskDetailRead;
    const deliveryOnly = !running && !waiting;
    state.taskRefreshTimer = setTimeout(() => {
      if (epoch !== state.taskEpoch || document.visibilityState !== "visible" || !tasksPageOpen()) return;
      if (deliveryOnly && (selection !== state.taskDetailRead || !pendingDeliveryRead())) return;
      if (state.taskPending.size || state.taskCreating) watchTasks();
      else loadTasks(false, true);
    }, Math.max(minimumDelay, retry()?.delay || 0, running ? 3000 : 10000));
  }

  async function loadTasks(listOnly = false, quiet = false) {
    // Re-read the token at every post-await use. It is not a task detail
    // object or an actionable receipt and cannot follow a new selection.
    const pendingDetailRetry = () => {
      const r = state.taskDetailRecovery;
      return r && r.owner === ownerId() && r.id === state.taskOpenId ? r : null;
    };
    const pendingDeliveryRead = () => {
      const selected = state.taskDetail;
      return !!pendingDetailRetry() || (taskBelongsToMe(selected) &&
        selected.task_id === state.taskOpenId && taskPublicationView(selected).pending);
    };
    if (!listOnly && !quiet && typeof resetFollowupSelection === "function" && $("taskFollowup"))
      resetFollowupSelection();
    clearTimeout(state.taskRefreshTimer);
    const epoch = state.taskEpoch;
    const read = state.taskListRead = Symbol();
    const selection = state.taskDetailRead;
    try {
      const out = await API.listTasks({ offset: state.taskOffset || 0, status: $("taskFilter").value });
      if (epoch !== state.taskEpoch || read !== state.taskListRead) return;
      // Clear only this read's recovery notice; never erase a write error or
      // a newer selection's notice when an old request eventually succeeds.
      if (selection === state.taskDetailRead && state.taskListRecoveryMessage &&
          $("taskError")?.textContent === state.taskListRecoveryMessage) setTaskError("");
      state.taskListRecoveryMessage = "";
      state.taskListRecoveryDelay = 0;
      const rows = (out && Array.isArray(out.tasks)) ? out.tasks.filter(taskBelongsToMe) : [];
      state.taskTotal = Number.isInteger(out.total) ? out.total : rows.length;
      state.taskWaitingTotal = Number.isInteger(out.waiting_total)
        ? out.waiting_total : rows.filter(t => t.status === "waiting_user").length;
      state.tasks = rows.filter(t => t.status === "waiting_user")
        .concat(rows.filter(t => t.status !== "waiting_user"));
    } catch (e) {
      if (epoch !== state.taskEpoch || read !== state.taskListRead
          || selection !== state.taskDetailRead || listOnly) return;
      // A transient LIST failure used to cancel the last pending-delivery
      // timer forever. Keep the owner-bound read, even if the detail is absent.
      if (quiet && (e instanceof TypeError || [502, 503, 504].includes(e?.status)) &&
          pendingDeliveryRead() &&
          document.visibilityState === "visible" && tasksPageOpen()) {
        state.taskListRecoveryDelay = Math.min(60000, Math.max(10000, state.taskListRecoveryDelay * 2));
        state.taskListRecoveryMessage = "暂时无法刷新任务（保留上次状态），将自动重试。";
        setTaskError(state.taskListRecoveryMessage);
        NetMinder.note(e);
        watchTasks(state.taskListRecoveryDelay);
        return;
      }
      state.taskListRecoveryDelay = 0;
      state.taskListRecoveryMessage = "";
      state.taskDetailRecovery = null;
      setTaskError(taskErrorLine(e));
      if (!(e && e.status === 404) && !needsAuth(e)) NetMinder.note(e);
      return;
    }
    // 刷新期间用户已点过别的任务，或提交后只需更新列表时，不动正在看的问题。
    if (listOnly || selection !== state.taskDetailRead) {
      renderTaskList();
      watchTasks();
      return;
    }
    if (!quiet) setTaskError("");
    // 待回复的任务会移到首屏，已经选中的任务可能因此落在下一页。轮询只刷新它，
    // 不替用户换选择。手动刷新也不要在读取同一条记录时先销毁已展开的步骤。
    const chosen = state.tasks.find(t => t.task_id === state.taskOpenId)
      || (quiet && state.taskDetail)
      || (quiet && pendingDetailRetry() && { task_id: pendingDetailRetry().id }) || state.tasks[0];
    await openTaskDetail(chosen && chosen.task_id, true);
    if (epoch === state.taskEpoch && read === state.taskListRead) {
      // The selected task can disappear after moving off this page. Do not retry its 404,
      // but keep watching other listed active tasks; the next read can select a surviving row.
      if (state.taskDetail || pendingDetailRetry() || (quiet && !state.tasks.some(t => t.task_id === state.taskOpenId))) {
        watchTasks();
      }
    }
  }

  async function submitTaskAnswer() {
    const detail = state.taskDetail;
    const id = state.taskOpenId;
    if (!taskBelongsToMe(detail) || detail.task_id !== id || state.taskPending.has(id)
        || !taskCardView(detail).canAnswer) return;
    const input = $("taskAnswerInput");
    const text = String((input && input.value) || "").trim();
    if (!text) return;
    // 这一枪可能跨过一次换人：收尾要写回"出发时那一个页面"。记下代号，换身份把它 +1，
    // 回来对不上就整段丢掉——否则旧请求的错误/任务 id 会落进新那个人的界面。
    const epoch = state.taskEpoch;
    // 同一枚断点只许一个答案接走（服务端 _claim_execution 的闸），所以这一格在途时按键：
    // 双击送出的是两枪，后到的那一枪只会拿到一句"没接住"，白等一次长阻塞。
    state.taskPending.add(id);
    input.value = "";
    setTaskError("");
    paintTasks();
    let failure = "";
    try {
      const result = detail.background
        ? await API.resumeTask(id, { user_answer: text, expected_waiting_since: detail.waiting_since })
        : await API.answerTask(String(detail.goal || ""), id, text, detail.waiting_since);
      if (result && result.accepted === false) {
        failure = result.reason === "breakpoint_taken"
          ? "任务已更新，刚才的回答未采用。请查看最新状态。"
          : String(result.message || "这次回答未采用，请查看最新状态。");
      }
    } catch (e) {
      if (epoch === state.taskEpoch && state.taskOpenId === id) {
        failure = taskErrorLine(e, true);
        if (!(e && e.status === 404) && !needsAuth(e)) NetMinder.note(e);
      }
    } finally {
      if (epoch === state.taskEpoch) {
        state.taskPending.delete(id);
        // 即使连接中断，服务端也可能已推进。只重读当前卡片，不能把人拉回旧任务。
        if (state.taskOpenId === id) {
          const refresh = openTaskDetail(id);
          const read = state.taskDetailRead;
          await refresh;
          if (epoch === state.taskEpoch && read === state.taskDetailRead && failure
              && (state.taskDetail || failure === TASK_WRITE_UNKNOWN_TEXT)) setTaskError(failure);
        }
        if (epoch === state.taskEpoch) await loadTasks(true);
      }
    }
  }

  function taskRequestId() {
    if (crypto.randomUUID) return crypto.randomUUID();
    // 局域网 HTTP 也能使用 getRandomValues，重试同一请求时复用这枚编号。
    const bytes = crypto.getRandomValues(new Uint8Array(16));
    bytes[6] = (bytes[6] & 15) | 64;
    bytes[8] = (bytes[8] & 63) | 128;
    const hex = Array.from(bytes, n => n.toString(16).padStart(2, "0")).join("");
    return [hex.slice(0, 8), hex.slice(8, 12), hex.slice(12, 16), hex.slice(16, 20), hex.slice(20)].join("-");
  }

  async function startBackgroundTask() {
    const input = $("taskGoal");
    const goal = input.value.trim();
    const owner = ownerId();
    if (!goal || !owner || state.taskCreating) return;
    const link = typeof captureTaskLinkage === "function" ? captureTaskLinkage() : { ok: true, scope: null };
    if (!link.ok) return;
    const sessionId = link.scope?.sid;
    if (state.taskDraft?.goal === goal && state.taskDraft.sessionId !== sessionId) {
      setTaskError("上次提交尚未确认；请先核对原任务，不要重复创建。"); return;
    }
    const epoch = state.taskEpoch;
    const selection = state.taskDetailRead;
    state.taskCreating = true;
    input.disabled = $("taskStart").disabled = true;
    setTaskError("");
    try {
      if (!state.taskDraft || state.taskDraft.goal !== goal) {
        state.taskDraft = { goal, id: taskRequestId(), provider: providerId(),
          ...(sessionId ? { sessionId } : {}) };
      }
      const result = await API.startTask(goal, state.taskDraft.id, state.taskDraft.provider, owner,
        ...(sessionId ? [sessionId] : []));
      if (epoch !== state.taskEpoch) return;
      // A successful HTTP status without a task id is not a receipt. Keep the same
      // request id and goal so a manual retry cannot accidentally create a second job.
      if (!result || typeof result.task_id !== "string" || !result.task_id.trim()) {
        throw new Error(TASK_WRITE_UNKNOWN_TEXT);
      }
      input.value = "";
      if (typeof captureTaskLinkage === "function" && $("taskLinkSession")) $("taskLinkSession").checked = false;
      state.taskDraft = null;
      if (selection === state.taskDetailRead) {
        $("taskFilter").value = "";
        state.taskOffset = 0;
        await openTaskDetail(result.task_id);
      }
      if (epoch === state.taskEpoch) await loadTasks(true);
    } catch (e) {
      if (epoch !== state.taskEpoch) return;
      if (!needsAuth(e)) setTaskError(e.status === 405 || e.status === 404
        ? "当前服务端尚不支持后台任务，请先更新服务端。"
        : e.status ? taskErrorLine(e, true) : "尚未收到受理结果。可刷新列表，或保持原目标再提交一次。");
    } finally {
      if (epoch === state.taskEpoch) {
        state.taskCreating = false;
        input.disabled = $("taskStart").disabled = false;
      }
    }
  }

  async function changeBackgroundTask(action) {
    const d = state.taskDetail;
    const id = state.taskOpenId;
    const stop = action === "stop";
    const decision = action === "allow" || action === "reject";
    if (!taskBelongsToMe(d) || d.task_id !== id || state.taskPending.has(id)) return;
    if (stop ? $("taskStop").disabled : decision ? $("taskAllow").disabled
        : action !== "resume" || !d.checkpoint_id) return;
    if (action === "allow" && !confirm("仅允许本次操作？\n" + d.approval.plan_summary)) return;
    if (stop && !confirm("确定停止这条任务？已完成的步骤会保留，正在执行的步骤可能仍会完成。")) return;
    const epoch = state.taskEpoch;
    state.taskPending.add(id);
    setTaskError("");
    paintTasks();
    let failure = "";
    try {
      if (stop) await API.stopTask(id);
      else if (decision) await API.resumeTask(id, {
        expected_waiting_since: d.waiting_since, approval_decision: action
      });
      else await API.resumeTask(id, { checkpoint_id: d.checkpoint_id });
    } catch (e) {
      if (epoch === state.taskEpoch && !needsAuth(e)) failure = taskErrorLine(e, true);
    } finally {
      if (epoch === state.taskEpoch) {
        state.taskPending.delete(id);
        if (state.taskOpenId === id) {
          const refresh = openTaskDetail(id);
          const read = state.taskDetailRead;
          await refresh;
          if (epoch === state.taskEpoch && read === state.taskDetailRead && failure
              && (state.taskDetail || failure === TASK_WRITE_UNKNOWN_TEXT)) setTaskError(failure);
        }
        if (epoch === state.taskEpoch) await loadTasks(true);
      }
    }
  }

  function changeTaskPage(offset) {
    state.taskOffset = Math.max(0, offset);
    state.tasks = [];
    state.taskTotal = 0;
    openTaskDetail("");
    loadTasks();
  }

  function resetTasks() {
    // 先作废旧账号的所有回调，再清除问题、输入、审批按钮和未确认提交编号。
    clearTimeout(state.taskRefreshTimer);
    Object.assign(state, initialTaskState(state.taskEpoch + 1));
    $("taskGoal").value = $("taskFilter").value = "";
    $("taskStart").disabled = $("taskGoal").disabled = false;
    paintTaskInfo(null);
    $("taskAnswerInput").value = "";
    $("taskAnswerInput").disabled = false;
    $("taskAnswerBtn").disabled = false;
    if (typeof resetFollowupSelection === "function" && $("taskFollowup")) {
      resetFollowupSelection();
      paintTaskFollowup();
      $("taskLinkSession").checked = false;
    }
    setTaskError("");
    renderTaskList();
    paintTaskCard($("paneTasks"), taskCardView(null));
  }

  function bindTasks() {
    if (bound) return;
    bound = true;
    // 刷新只读。后台任务的提交与续跑先返回受理结果，后续进度仍由 GET 推进。
    $("taskRefresh").onclick = () => loadTasks();
    $("taskCreate").onsubmit = (e) => { e.preventDefault(); startBackgroundTask(); };
    $("taskResume").onclick = () => changeBackgroundTask("resume");
    $("taskStop").onclick = () => changeBackgroundTask("stop");
    $("taskAllow").onclick = () => changeBackgroundTask("allow");
    $("taskReject").onclick = () => changeBackgroundTask("reject");
    $("taskPrev").onclick = () => changeTaskPage(state.taskOffset - API.taskPageSize);
    $("taskNext").onclick = () => changeTaskPage(state.taskOffset + API.taskPageSize);
    $("taskFilter").onchange = () => changeTaskPage(0);
    document.addEventListener("visibilitychange", () => {
      clearTimeout(state.taskRefreshTimer);
      if (document.visibilityState === "visible" && tasksPageOpen()) loadTasks(false, true);
    });
    $("taskAnswerForm").onsubmit = (e) => { e.preventDefault(); submitTaskAnswer(); };
    if ($("taskFollowup")) {
      $("taskFollowupLoad").onclick = () => loadTaskFollowupChoices();
      $("taskFollowupSelect").onchange = chooseTaskFollowup;
      $("taskFollowupSend").onclick = () => submitTaskFollowup();
      $("taskFollowupCheck").onclick = () => submitTaskFollowup(true);
    }
  }

  return Object.freeze({
    bind: bindTasks,
    reset: resetTasks,
    load: loadTasks,
    isOpen: tasksPageOpen,
  });
}

// 与 app.js 的工厂装配契约同时升级；防止旧缓存把不同接口的脚本混用。
createTaskCenter.pageModuleVersion = 1;
