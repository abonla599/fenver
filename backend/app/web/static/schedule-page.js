"use strict";

function createSchedulePage({ $, API, needsAuth, ownerId }) {
  /* ---------------- 日程（v0.23 R3 · T2.6 + T2.8） ----------------
   * 一天一份清单：GET 拿回服务端那一份，编辑改的是本地草稿，点「保存」才整天 PUT
   * （幂等，重放同一份结果相同）。状态只住内存，不落 localStorage：日程的真身在
   * 服务端，本地留一份副本就得对账，而对账一定会错（两端同时改、跨天、换账号）。
   *
   * 三条口径是照着验收条件写的，别当成可有可无的实现细节：
   *   · 「今天」永远是服务端 GET 回来的那个 day，不是设备日期（R3-AC-3）——
   *     手机把系统时间改了，也不该让它问出别人的一天；
   *   · 400 时错误条里是服务端 detail 原文，并且**不**渲染空态（R3-AC-2）——
   *     "日期要写成 YYYY-MM-DD" 渲染成"这天还没有安排"，是把一句问错了的话
   *     说成一句真话；
   *   · 客户端一条内容校验都不做：空文本、坏时间、超过 40 条，都由服务端回它
   *     自己那句话，界面负责原样念出来。少一份第二实现，就少一处会漂的地方。
   */
  function initialScheduleState() {
    return {
      today: "",          // 服务端今天（不传 day 那次 GET 回到的 day）
      day: "",            // 当前看的那一天
      items: [],          // 本地草稿 [{text, at, done}]
      pristine: "[]",     // 上一次与服务端一致的快照，dirty 判据就是它与草稿的差
      days: [],           // 有过安排的那些天 → 日期条上的星紫点
      loading: false,
      saving: false,
      error: "",          // 服务端 detail 原文；非空即错误态
      editing: -1,        // 原地编辑的行号，-1 = 没有
      isNew: false,       // 正在编辑的这行是本次新加的（取消时要收掉）
      viewYear: 0,        // 月历看的是哪一年 / 哪一月（0 = 还没锚上）
      viewMonth: 0,       // 月从 0 起，与 Date.getMonth 同口径
    };
  }

  const sched = initialScheduleState();
  let schedOwner = "";
  let schedEpoch = 0, schedRead = 0;
  let activeEditor = null;
  let bound = false;

  function scheduleLease() { return {owner:schedOwner, epoch:schedEpoch}; }
  function currentSchedule(lease) {
    return !!lease.owner && lease.owner === ownerId() && lease.owner === schedOwner && lease.epoch === schedEpoch;
  }

  function resetSchedule() {
    const owner = ownerId();
    if (owner && owner === schedOwner && activeEditor) activeEditor();
    const keep = !!owner && owner === schedOwner && schedSnapshot() !== sched.pristine;
    schedEpoch++; schedRead++; activeEditor = null;
    if (keep) {
      sched.loading = false; sched.saving = false; sched.editing = -1; sched.isNew = false;
    } else {
      Object.assign(sched, initialScheduleState());
    }
    schedOwner = owner; schedCalDrawn = "";
    renderSchedule();
  }

  function scheduleIsOpen() {
    const pane = $("paneSchedule");
    return !!pane && !pane.classList.contains("hidden")
      && !$("settings").classList.contains("hidden") && !$("setPages").classList.contains("hidden");
  }

  const SCHED_WEEK = ["周日", "周一", "周二", "周三", "周四", "周五", "周六"];
  /* 月历表头那七个字：从上面那张星期表派生（周日起头 → 周一起头，去掉「周」前缀）。
     刻意不另立第二张表——两端各写一份"一二三四五六日"就是双端同构最典型的分家点。 */
  const SCHED_WEEK_HEAD = SCHED_WEEK.slice(1).concat(SCHED_WEEK[0]).map((w) => w.slice(1));

  /** "YYYY-MM-DD" → 本地零点的 Date。刻意不用 new Date(iso)：那个按 UTC 解析，
   *  东八区看前一天会整体差一天，日期条会错位。 */
  function schedParse(iso) {
    const p = String(iso || "").split("-");
    return new Date(Number(p[0]), Number(p[1]) - 1, Number(p[2]));
  }

  function schedIso(d) {
    const m = String(d.getMonth() + 1), day = String(d.getDate());
    return `${d.getFullYear()}-${m.length < 2 ? "0" + m : m}-${day.length < 2 ? "0" + day : day}`;
  }

  function schedShift(iso, delta) {
    const d = schedParse(iso);
    return schedIso(new Date(d.getFullYear(), d.getMonth(), d.getDate() + delta));
  }

  function schedWeek(iso) { return SCHED_WEEK[schedParse(iso).getDay()]; }

  function schedFullDate(iso) {
    const d = schedParse(iso);
    return `${d.getFullYear()}年${d.getMonth() + 1}月${d.getDate()}日`;
  }

  /** 顶栏那截日期副标：今天多带一个「· 今天」，其余只报日期。 */
  function schedDayLabel(iso, today) {
    return schedFullDate(iso) + (iso === today ? " · 今天" : "");
  }

  /* ---------- 月历算式（2026-09-27 产品评审：横向 8 格周条 → 整月月历） ----------
   * 周条那两个问题：翻到十月初时它在条上根本排不进来；一眼看不见"这个月哪几天有安排"。
   * 月历一次解决两条，代价是多出"看的是哪一年哪一月"这份状态——所以下面三个算式
   * （标题、格子、翻月）都收在纯函数里，两端各自真跑同一张判据表。
   */

  /** 「2026年9月」：月不补零，与 schedFullDate 同一个口径。month 从 0 起。 */
  function schedMonthTitle(year, month) {
    return `${year}年${month + 1}月`;
  }

  /** 某一天落在哪个月：[年, 月(0 起)]。坏日期给 [0, 0]，调用方按"还没锚上"处理。 */
  function schedMonthOf(iso) {
    const d = schedParse(iso);
    return isNaN(d.getTime()) ? [0, 0] : [d.getFullYear(), d.getMonth()];
  }

  /** 翻月：年月一起进位，跨年、翻回年初都不特判。返回新的 [年, 月]。 */
  function schedShiftMonth(year, month, delta) {
    const at = year * 12 + month + delta;
    return [Math.floor(at / 12), ((at % 12) + 12) % 12];
  }

  /**
   * 那个月摊在"周一起头"的格子里长什么样：本月之外的格子是空串（占位，不画格子）。
   * 行数按整月实际占几周给（4~6 周），不硬凑 42 格——空着第六行比挂七个空格子好看，
   * 也更少一处"这一格是上月的 30 号还是本月的 30 号"的歧义。
   */
  function schedMonthCells(year, month) {
    const first = new Date(year, month, 1);
    if (isNaN(first.getTime())) return [];
    const out = [];
    for (let i = (first.getDay() + 6) % 7; i > 0; i--) out.push("");
    const days = new Date(year, month + 1, 0).getDate();
    let cur = schedIso(first);
    for (let d = 0; d < days; d++) { out.push(cur); cur = schedShift(cur, 1); }
    while (out.length % 7) out.push("");
    return out;
  }

  /** 那一格说给读屏器听的一整句：光秃秃一个数字在月历里谁也不知道是哪天。 */
  function schedCellLabel(iso, has) {
    return schedFullDate(iso) + " " + schedWeek(iso) + (has ? "，有安排" : "");
  }

  /** 早于今天？ISO 串定宽零补齐，按字典序比就是按日期比，不需要换算时间戳。 */
  function schedIsPast(iso, today) {
    return !!iso && !!today && iso < today;
  }

  /** 组头两件事：看的是今天就叫「今日安排」，看别日就报那一天的日期；后面挂计数。 */
  function schedGroupText(iso, today) {
    return iso === today ? "今日安排" : `${schedFullDate(iso)}安排`;
  }

  function schedCountText(items) {
    return `${items.length} 项 · 已完成 ${items.filter((it) => it.done).length}`;
  }

  function schedSnapshot() {
    return JSON.stringify(sched.items.map((it) => ({ text: it.text, at: it.at, done: !!it.done })));
  }

  async function loadSchedule(day) {
    const owner = ownerId();
    if (!owner) return;
    if (schedOwner !== owner) resetSchedule();
    if (sched.saving) return;
    if (activeEditor) activeEditor();
    const dirty = schedSnapshot() !== sched.pristine;
    // 草稿优先：还在同一天上且手上有未保存改动，就不要拿服务端那份把人写的盖掉。
    // 浏览器返回键绕过二次确认时（层栈那一路没法挡），这条保证草稿还在原地。
    if (sched.day && (!day || day === sched.day) && dirty) {
      renderSchedule();
      return;
    }
    // 换一天看 = 手上这份草稿会被那一天的服务端清单盖掉。离开这一页要问（schedCanLeave），
    // 换天丢的是同一样东西，没理由不问；原生那一份在 ScheduleUi 里问同一句话。
    if (day && sched.day && day !== sched.day && dirty
        && !confirm("有未保存的修改：换到别的日子就不会保存它们。确定切换？")) {
      renderSchedule();
      return;
    }
    const lease = scheduleLease(), read = ++schedRead;
    sched.loading = true; sched.error = ""; sched.editing = -1;
    activeEditor = null;
    renderSchedule();
    try {
      const data = await API.getSchedule(day);
      if (!currentSchedule(lease) || read !== schedRead) return;
      // 只有"没指定哪天"那一次才允许改写锚点：点了别的日子不能把今天挪走。
      if (!day) sched.today = data.day;
      sched.day = data.day;
      // 月历跟着看的那一天走：从别处（或跨月那天）进来，格子就该摊在那一天所在的月份上。
      const [vy, vm] = schedMonthOf(sched.day);
      if (vy) { sched.viewYear = vy; sched.viewMonth = vm; }
      sched.items = (data.items || []).map((it) => ({
        text: it.text || "", at: it.at || "", done: !!it.done,
      }));
      sched.days = data.days || [];
      sched.pristine = schedSnapshot();
    } catch (e) {
      if (!currentSchedule(lease) || read !== schedRead || needsAuth(e)) return;
      sched.error = e.message || String(e);   // 服务端 detail 原文，不加自己的解释
      sched.items = [];
      sched.day = day || sched.day;
    } finally {
      if (currentSchedule(lease) && read === schedRead) {
        sched.loading = false;
        renderSchedule();
      }
    }
  }

  /** 月历里的一格。空串 = 本月之外的占位（不是按钮，也就点不到）。
   *  今天以前的日子直接 disabled：日程是"往后的事"，把已经过去的一天点开编辑，
   *  只会让人以为还能改出什么来（2026-09-27 评审第 1 条）。
   */
  function schedCell(iso) {
    const lease = scheduleLease();
    if (!iso) {
      const pad = document.createElement("span");
      pad.className = "calpad";
      return pad;
    }
    const b = document.createElement("button");
    const cls = ["calcell"];
    const has = sched.days.includes(iso);
    const past = schedIsPast(iso, sched.today);
    if (has) cls.push("has");
    if (iso === sched.day) cls.push("sel");
    if (iso === sched.today) cls.push("today");
    if (past) cls.push("off");
    b.className = cls.join(" ");
    b.type = "button";
    b.disabled = past;
    const n = document.createElement("span");
    n.className = "n";
    n.textContent = String(schedParse(iso).getDate());
    const tick = document.createElement("span");
    tick.className = "tick";
    b.append(n, tick);
    b.setAttribute("aria-label", schedCellLabel(iso, has));
    b.setAttribute("aria-pressed", iso === sched.day ? "true" : "false");
    b.onclick = () => { if (currentSchedule(lease) && !sched.saving && iso !== sched.day) loadSchedule(iso); };
    return b;
  }

  /** 月历那一片的内容什么时候必须重画：只有这几样变了才重画。
   *  「有未保存修改」时点别的日子——blur 先收编辑行并 renderSchedule()，
   *  若这里无条件 innerHTML="" 重建，人正按着的那一格就在 mousedown 与 mouseup 之间
   *  被换掉，click 事件落空：表现就是"点 28 还停在 27，再点一次才过去"
   *  （2026-09-27 实测）。签名判据把这一步省掉，点按就落在原来的格子上。
   */
  function schedCalSignature() {
    return [sched.viewYear, sched.viewMonth, sched.today, sched.day, sched.days.join(",")].join("|");
  }

  let schedCalDrawn = "";

  function renderCal(grid) {
    const key = schedCalSignature();
    if (key === schedCalDrawn) return;
    schedCalDrawn = key;
    grid.innerHTML = "";
    if (!sched.today) return;
    schedMonthCells(sched.viewYear, sched.viewMonth)
      .forEach((iso) => grid.appendChild(schedCell(iso)));
  }

  /** 能翻到的最早月份 = 今天所在那个月（更早的月里没有一格可选，翻过去是空转）。
   *  返回年*12+月这个"月序号"；还没拿到服务端锚点时返回 -1，整排钮禁用。
   */
  function schedMonthFloor() {
    if (!sched.today) return -1;
    const m = schedMonthOf(sched.today);
    return m[0] * 12 + m[1];
  }

  /** 翻月（delta 以月为单位，±12 就是翻年）。落在今天所在月之前的一律不去。 */
  function schedMoveMonth(delta) {
    if (sched.saving) return;
    if (activeEditor) activeEditor();
    const floor = schedMonthFloor();
    if (floor < 0) return;
    const m = schedShiftMonth(sched.viewYear, sched.viewMonth, delta);
    if (m[0] * 12 + m[1] < floor) return;
    sched.viewYear = m[0];
    sched.viewMonth = m[1];
    renderSchedule();
  }

  /** 月历抬头：标题 + 四颗翻月/翻年钮的可用态。只改文本与 disabled，不重建节点——
   *  重建会把键盘焦点甩回 body，而这一排钮常常要连着按好几下。
   */
  function syncCalHead() {
    const at = sched.viewYear * 12 + sched.viewMonth;
    const floor = schedMonthFloor();
    const on = floor >= 0;
    $("calTitle").textContent = on ? schedMonthTitle(sched.viewYear, sched.viewMonth) : "";
    $("calPrevYear").disabled = !on || at - 12 < floor;
    $("calPrevMonth").disabled = !on || at <= floor;
    $("calNextMonth").disabled = !on;
    $("calNextYear").disabled = !on;
  }

  function schedRow(item, i) {
    const lease = scheduleLease();
    const editable = () => currentSchedule(lease) && !sched.loading && !sched.saving && sched.items[i] === item;
    const row = document.createElement("div");
    row.className = "item" + (item.done ? " done" : "");
    if (sched.editing === i) {
      const txt = document.createElement("input");
      txt.className = "edit-box";
      txt.value = item.text;
      txt.placeholder = "要做什么";
      txt.setAttribute("aria-label", "事项内容");
      const at = document.createElement("input");
      at.type = "time";   // 2026-09-28 评审第 3 条：时间不靠手输，手机弹系统滚轮、桌面弹原生面板
      at.className = "edit-box time-edit";
      at.value = item.at;
      at.setAttribute("aria-label", "时间（24 小时 HH:MM，可留空）");
      // Enter 收这一行、Esc 取消 —— 与聊天页 .edit-box 同一套键盘契约。
      const commit = () => {
        if (!editable() || sched.editing !== i || activeEditor !== commit) return;
        // 空文本按"取消"收：服务端 clean_text 会回一句「事项不能是空的」并 400 掉整天，
        // 而错误条按 R3-AC-2 会盖掉整张清单——留一行注定存不下去的东西不如根本没加过。
        const text = txt.value.trim();
        if (!text) { cancel(); return; }
        activeEditor = null;
        item.text = text; item.at = at.value.trim();
        sched.editing = -1; sched.isNew = false;
        renderSchedule();
        $("schedSaveBtn").focus();
      };
      const cancel = () => {
        if (!editable() || sched.editing !== i || activeEditor !== commit) return;
        activeEditor = null;
        if (sched.isNew) sched.items.splice(i, 1);
        sched.editing = -1; sched.isNew = false;
        renderSchedule();
      };
      activeEditor = commit;
      txt.onkeydown = at.onkeydown = (e) => {
        if (e.key === "Enter") { e.preventDefault(); commit(); }
        else if (e.key === "Escape") { e.preventDefault(); cancel(); }
      };
      txt.onblur = at.onblur = () => {
        // 焦点还在编辑框之间挪动时不收；真走开了才收（点保存也算走开，保存前先收）。
        setTimeout(() => {
          if (activeEditor === commit && editable() && sched.editing === i && document.activeElement !== txt && document.activeElement !== at) commit();
        }, 0);
      };
      row.append(txt, at);
      return row;
    }
    const chk = document.createElement("button");
    chk.className = "chk";
    chk.type = "button";
    chk.textContent = "✓";
    chk.setAttribute("aria-label", item.done ? "标记为未完成" : "标记为已完成");
    chk.setAttribute("aria-pressed", item.done ? "true" : "false");
    const finishOtherEdit = () => {
      if (!editable()) return -1;
      if (activeEditor) activeEditor();
      return sched.items.indexOf(item);
    };
    chk.onclick = () => { if (finishOtherEdit() < 0) return; item.done = !item.done; renderSchedule(); };
    const txt = document.createElement("span");
    txt.className = "txt";
    txt.textContent = item.text;
    const at = document.createElement("span");
    at.className = "at" + (item.at ? "" : " none");
    at.textContent = item.at || "—";
    const op = document.createElement("span");
    op.className = "op";
    const edit = document.createElement("button");
    edit.type = "button";
    edit.textContent = "✎";
    edit.setAttribute("aria-label", "编辑这一条");
    edit.onclick = () => { const at = finishOtherEdit(); if (at < 0) return; sched.editing = at; sched.isNew = false; renderSchedule(); };
    const del = document.createElement("button");
    del.type = "button";
    del.className = "del";
    del.textContent = "🗑";
    del.setAttribute("aria-label", "删除这一条");
    // 不做删除确认：保存才是唯一写回点，整天 PUT 的语义下这一步随时可以反悔
    //（不保存就走 = 什么都没发生），弹一层确认反而让人以为已经删了。
    del.onclick = () => { const at = finishOtherEdit(); if (at < 0) return; sched.items.splice(at, 1); if (sched.editing >= sched.items.length) sched.editing = -1; renderSchedule(); };
    op.append(edit, del);
    row.append(chk, txt, at, op);
    return row;
  }

  function renderSchedule() {
    const pane = $("paneSchedule");
    if (!pane) return;
    const calbar = $("schedCalBar"), calgrid = $("schedCalGrid"), items = $("schedItems");
    const err = $("schedError"), empty = $("schedEmpty"), group = $("schedGroup");
    const foot = $("schedDirty"), add = $("schedAdd"), save = $("schedSaveBtn");

    $("schedDayLabel").textContent = sched.day ? schedDayLabel(sched.day, sched.today) : "";
    $("scheduleVal").textContent = sched.today ? `${sched.days.length} 天有安排` : "";

    calbar.classList.toggle("busy", sched.loading || sched.saving);
    renderCal(calgrid);
    syncCalHead();

    // 错误态与空态严格互斥：有 detail 就只给错误条，清单区整块收起。
    // 加载中**不再**整块收起：保留上一天的内容置灰（.busy 禁点），新数据回来整体替换。
    // 空态同理要留着——上一天也是空的时候，藏掉它就是"先闪一帧空白再出这句话"
    //（2026-09-28 真机反馈：换天空白闪；只有首屏连锚点都没有时才允许留白）。
    const hasErr = !!sched.error;
    err.classList.toggle("hidden", !hasErr);
    err.textContent = hasErr ? "⚠ " + sched.error : "";
    group.classList.toggle("hidden", hasErr || !sched.items.length);
    items.classList.toggle("hidden", hasErr);
    items.classList.toggle("busy", sched.loading || sched.saving);
    empty.classList.toggle("hidden", hasErr || !!sched.items.length || (sched.loading && !sched.day));
    empty.classList.toggle("busy", sched.loading || sched.saving);
    add.classList.toggle("hidden", hasErr);
    add.disabled = sched.loading || sched.saving || !sched.day;
    activeEditor = null;
    items.innerHTML = "";
    if (!hasErr) sched.items.forEach((it, i) => items.appendChild(schedRow(it, i)));

    $("schedGroup").firstChild.nodeValue = schedGroupText(sched.day || sched.today, sched.today);
    $("schedCount").textContent = schedCountText(sched.items);

    const dirty = schedSnapshot() !== sched.pristine;
    foot.textContent = dirty ? "● 有未保存修改 · 保存将整日替换" : "尚无修改";
    foot.classList.toggle("on", dirty);
    save.disabled = !dirty || sched.saving || sched.loading || !sched.day;
    save.textContent = sched.saving ? "保存中…" : "保存";
  }

  async function saveSchedule() {
    const lease = scheduleLease();
    if (!currentSchedule(lease) || sched.saving || sched.loading || !sched.day) return;
    if (activeEditor) activeEditor();
    if (schedSnapshot() === sched.pristine) return;
    // pristine 只代表"服务端确认过的那一份"：这里绝不提前换成草稿。
    // 提前定住会让失败的这一趟看起来像成功——人以为存上了，其实改动还在手里。
    // 空文本行在发出去之前滤掉：blur 收行通常先于点击保存，但"还开着编辑行直接按
    // 保存"这条路不能赌时序——服务端 clean_text 会因一行空文本 400 掉整天，错误条
    // 又按 R3-AC-2 盖掉清单，人刚写的字看起来就"没了"（2026-09-28 评审第 1 条，原生端同一口径）。
    const payload = sched.items.filter((it) => it.text.trim())
      .map((it) => ({ text: it.text, at: it.at, done: !!it.done }));
    sched.saving = true; renderSchedule();
    try {
      const data = await API.putSchedule(sched.day, payload);
      if (!currentSchedule(lease)) return;
      sched.items = (data.items || []).map((it) => ({
        text: it.text || "", at: it.at || "", done: !!it.done,
      }));
      sched.day = data.day || sched.day;
      sched.error = "";
      // PUT 的响应没有 days：这一天的有无由 count 说了算，别的天不靠猜。
      if ((data.count || sched.items.length) > 0 && !sched.days.includes(sched.day)) {
        sched.days = [...sched.days, sched.day].sort();
      } else if (!sched.items.length) {
        sched.days = sched.days.filter((d) => d !== sched.day);
      }
      sched.pristine = schedSnapshot();
    } catch (e) {
      if (!currentSchedule(lease) || needsAuth(e)) return;
      sched.error = e.message || String(e);    // 失败保留 dirty，可以改了再存
    } finally {
      if (currentSchedule(lease)) {
        sched.saving = false;
        renderSchedule();
        if (!sched.error && schedSnapshot() === sched.pristine) flashSaved();
      }
    }
  }

  /** 「已保存」淡入淡出 1.5s 就消失：常驻一行绿字会让人以为还有个没保存的东西。 */
  function flashSaved() {
    const foot = $("schedDirty");
    if (!foot) return;
    const note = document.createElement("span");
    note.className = "saved-note";
    note.textContent = "已保存";
    foot.textContent = "";
    foot.appendChild(note);
    const lease = scheduleLease(), read = schedRead;
    setTimeout(() => { if (currentSchedule(lease) && read === schedRead && !activeEditor) renderSchedule(); }, 1600);
  }

  /** 离开日程页时的未保存提醒。不在这一页、或没有改动，一律放行。 */
  function schedCanLeave() {
    if (activeEditor) activeEditor();
    const pane = $("paneSchedule");
    const onSchedule = pane && !pane.classList.contains("hidden");
    if (!onSchedule || schedSnapshot() === sched.pristine) return true;
    return confirm("有未保存的修改，离开就不会保存。确定离开？");
  }

  function bindSchedule() {
    if (bound) return;
    bound = true;
    // 「添加一项」= 追加一条空事项并立刻进编辑态。空文本不进 PUT 也能被服务端拦住，
    // 但那样错误条会盖掉整张清单，不如让这一行先被写满（Esc 就撤掉，等于没加）。
    $("schedAdd").onclick = () => {
      if (!currentSchedule(scheduleLease()) || sched.loading || sched.saving || !sched.day) return;
      if (activeEditor) activeEditor();
      sched.items.push({ text: "", at: "", done: false });
      sched.editing = sched.items.length - 1;
      sched.isNew = true;
      renderSchedule();
      const last = $("schedItems").lastElementChild;
      if (last) { const box = last.querySelector(".edit-box"); if (box) box.focus(); }
    };
    $("schedSaveBtn").onclick = () => saveSchedule();
    /* 月历：翻月 ±1、翻年 ±12；抬头那四个字与四颗钮的可用态由 syncCalHead 在每次渲染时改。
       表头那一行不写死在 HTML 里——星期表只有 SCHED_WEEK 一张，两处各写一遍就是双端分家。 */
    $("calPrevYear").onclick = () => schedMoveMonth(-12);
    $("calPrevMonth").onclick = () => schedMoveMonth(-1);
    $("calNextMonth").onclick = () => schedMoveMonth(1);
    $("calNextYear").onclick = () => schedMoveMonth(12);
    const calWeeks = $("schedCalWeeks");
    calWeeks.textContent = "";
    SCHED_WEEK_HEAD.forEach((w) => {
      const s = document.createElement("span");
      s.textContent = w;
      calWeeks.appendChild(s);
    });
  }

  return Object.freeze({ bind: bindSchedule, reset: resetSchedule, load: loadSchedule, isOpen: scheduleIsOpen, canLeave: schedCanLeave });
}

createSchedulePage.pageModuleVersion = 1;

/* Server-authored chat plan cards. No assistant text is parsed for an action.
 * This is deliberately separate from the existing calendar and its drafts. */
function createScheduledChatCards({ API, scopeCurrent, make = tag => document.createElement(tag) }) {
  const uuid4 = v => typeof v === "string" && /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/.test(v);
  const uuid5 = v => typeof v === "string" && /^[0-9a-f]{8}-[0-9a-f]{4}-5[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/.test(v);
  const ref = v => typeof v === "string" && /^[A-Za-z0-9_-]{1,128}$/.test(v);
  const text = (v, n) => typeof v === "string" && v.trim() && v.length <= n;
  const date = v => typeof v === "string" && /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,9})?(Z|[+-]\d{2}:\d{2})$/.test(v)
    && Number.isFinite(Date.parse(v));
  const recurrences = { once:"单次", periodic:"固定间隔", daily:"每天", weekdays:"工作日", weekly:"每周", monthly:"每月" };
  const states = { active:"已开启", paused:"已暂停", completed:"已完成", failed:"失败", cancelled:"已取消" };
  const validSpec = p => p && ["reminder","search_monitor"].includes(p.kind)
    && text(p.title,80) && text(p.text,800) && date(p.due_at)
    && Object.prototype.hasOwnProperty.call(recurrences,p.recurrence)
    && typeof p.timezone === "string" && /^[A-Za-z][A-Za-z0-9_+.-]*(?:\/[A-Za-z0-9_+.-]+)*$/.test(p.timezone)
    && p.timezone.length <= 80 && !p.timezone.includes("..") && typeof p.notification_enabled === "boolean"
    && Number.isInteger(p.max_runs) && p.max_runs >= 1 && p.max_runs <= 30
    && (p.recurrence === "periodic" ? Number.isInteger(p.interval_minutes) && p.interval_minutes >= 5 && p.interval_minutes <= 10080 : p.interval_minutes == null)
    && (p.kind === "reminder"
      ? p.query == null && p.match_text == null && p.source == null && (p.recurrence !== "once" || p.max_runs === 1)
      : text(p.query,160) && text(p.match_text,80) && ["bocha","tavily"].includes(p.source)
        && p.recurrence !== "once" && p.max_runs >= 3 && (p.interval_minutes == null || p.interval_minutes >= 60)
        && Number.isInteger(p.daily_search_cap) && p.daily_search_cap >= 0
        && Number.isInteger(p.global_daily_search_cap) && p.global_daily_search_cap >= 0);
  const specFields = ["kind","title","text","due_at","recurrence","timezone","notification_enabled",
    "interval_minutes","max_runs","query","match_text","source","daily_search_cap","global_daily_search_cap"];
  const signature = p => JSON.stringify(specFields.map(k => p[k] ?? null));
  const validProposal = (p,sid) => validSpec(p) && uuid4(p.proposal_id) && p.session_id === sid
    && ref(p.assistant_message_id) && date(p.expires_at) && ["pending","confirmed","rejected","expired"].includes(p.status)
    && (p.status === "confirmed" ? uuid5(p.automation_id) : p.automation_id == null);
  const validDetail = (a,sid,id) => validSpec(a) && uuid5(a.automation_id) && a.automation_id === id
    && a.session_id === sid && Object.prototype.hasOwnProperty.call(states,a.status)
    && (a.next_run_at == null || date(a.next_run_at));
  const ordinary = m => m && m.role === "assistant" && !m.transient && !m.ref_unverified && !m.reply_pending
    && !m.task_result_id && !m.automation_id && !m.automation_event_id && ref(m.message_id) && ref(m.message_ref)
    && date(m.created_at);
  const notice = m => m && m.role === "assistant" && !m.transient && !m.ref_unverified && !m.task_result_id
    && uuid5(m.automation_id) && uuid5(m.automation_event_id) && m.automation_id !== m.automation_event_id
    && ref(m.message_ref) && m.message_id === m.message_ref && date(m.created_at);
  const unique = (rows,key,value) => rows.filter(r => r && r[key] === value).length === 1;
  const receiptMatches = (a,m) => notice(m) && a.automation_id === m.automation_id &&
    a.confirmation_delivery?.status === "published" && a.confirmation_delivery.message_ref === m.message_ref;
  const attempts = new Set();
  let generation = 0, activeRead = null, activeView = null;

  const sameRoute = (a,b) => !!a && !!b &&
    ["origin","owner","sid","epoch","authGen"].every(k=>a[k]===b[k]);
  const rowStamp = m => JSON.stringify([m.role,m.message_ref,m.message_id,m.created_at,
    m.task_result_id,m.automation_id,m.automation_event_id]);
  const proposalStamp = p => JSON.stringify([signature(p),p.assistant_message_id,p.expires_at,
    p.status,p.automation_id ?? null]);
  const detailStamp = a => JSON.stringify([signature(a),a.status,a.next_run_at ?? null,
    a.confirmation_delivery?.status,a.confirmation_delivery?.message_ref]);
  const viewCurrent = v => activeView === v && v.inner.isConnected && scopeCurrent(v.scope,v.rows);
  function retireEntry(entry) {
    entry.live = false;
    entry.card?.remove();
  }
  function clearCards(view) {
    for (const entry of view.cards.values()) retireEntry(entry);
    view.cards.clear();
  }
  function reset() {
    generation++;
    activeRead?.abort(); activeRead = null;
    if (activeView) clearCards(activeView);
    activeView = null;
  }
  function cardCurrent(view,entry) {
    const m = entry.message;
    return entry.live && viewCurrent(view) && entry.row.isConnected &&
      view.rows[entry.index] === m &&
      view.inner.querySelector('.msg[data-index="'+entry.index+'"]') === entry.row &&
      rowStamp(m) === entry.anchor &&
      (ordinary(m) || notice(m)) && unique(view.rows,"message_ref",m.message_ref) &&
      unique(view.rows,"message_id",m.message_id);
  }

  function el(tag, css, value) {
    const node = make(tag);
    if (css) node.className = css;
    if (value !== undefined) node.textContent = value;
    return node;
  }
  function button(label, fn, primary = false) {
    const b = el("button", primary ? "approval-allow" : "approval-reject", label);
    b.type = "button"; b.onclick = fn;
    return b;
  }
  function planTime(value, timeZone) {
    // Use the server instant, including its offset during repeated local hours.
    try {
      const format = new Intl.DateTimeFormat("en-GB", {
        timeZone, year:"numeric", month:"2-digit", day:"2-digit", hourCycle:"h23",
        hour:"2-digit", minute:"2-digit", second:"2-digit", timeZoneName:"longOffset"
      });
      const parts = Object.fromEntries(format.formatToParts(new Date(value)).map(p => [p.type,p.value]));
      const fraction = value.match(/\.\d+/)?.[0] || "";
      return `${parts.year}-${parts.month}-${parts.day} ${parts.hour}:${parts.minute}:${parts.second}${fraction} ${parts.timeZoneName}（${timeZone}）`;
    } catch {
      return value + "（原始时间，计划时区：" + timeZone + "）";
    }
  }
  function specSummary(p) {
    let out = [p.text, "首轮：" + planTime(p.due_at,p.timezone),
      "重复：" + recurrences[p.recurrence] + (p.interval_minutes ? " · " + p.interval_minutes + " 分钟" : ""),
      "最多运行 " + p.max_runs + " 次", p.notification_enabled ? "结果通知：开启" : "结果通知：关闭"];
    if (p.kind === "search_monitor") out = out.concat(["搜索来源：" + p.source, "搜索内容：" + p.query,
      "匹配条件：" + p.match_text, "会在后台调用搜索服务，可能占用额度。",
      "每日搜索上限（账号 / 全局）：" + p.daily_search_cap + " / " + p.global_daily_search_cap]);
    return out;
  }
  function addSummary(box,p) { for (const line of specSummary(p)) box.appendChild(el("div","approval-summary",line)); }
  function appendCard(row,title) {
    const card = el("section","msg-approval scheduled-chat-card");
    card.setAttribute("aria-label","定时计划");
    card.appendChild(el("div","approval-head",title)); row.appendChild(card);
    return card;
  }
  function clear(card) { card.textContent = ""; }
  async function detail(card, scope, aid, row, current, expectedNotice = null) {
    if (!current()) return;
    const content = el("div","approval-summary","正在核对计划详情…"); card.appendChild(content);
    try {
      const a = await API.automationChatDetail(aid,scope.owner);
      if (!current() || !content.isConnected) return;
      if (!validDetail(a,scope.sid,aid) || (expectedNotice && !receiptMatches(a,expectedNotice))) throw Error("invalid detail");
      clear(card);
      card.appendChild(el("div","approval-head",a.title + " · " + states[a.status]));
      addSummary(card,a);
      card.appendChild(el("div","approval-summary",a.next_run_at ? "下次运行：" + planTime(a.next_run_at,a.timezone) : "无下次运行时间"));
      const delivery = a.confirmation_delivery?.status;
      card.appendChild(el("div","approval-summary",delivery === "published" ? "确认消息已写入相关聊天"
        : "确认消息尚未核对为已送达"));
      const actions = el("div","approval-actions");
      actions.appendChild(button("返回相关聊天",() => {
        if (!current()) return;
        clear(card);
        card.appendChild(el("div","approval-head",a.title + " · " + states[a.status]));
        const backActions = el("div","approval-actions");
        backActions.appendChild(button("查看定时任务",() => {
          if (!current() || !card.isConnected) return;
          clear(backActions); void detail(card,scope,aid,row,current,expectedNotice);
        }));
        card.appendChild(backActions);
        row.scrollIntoView?.({block:"center"});
      }));
      card.appendChild(actions);
    } catch (_) {
      if (current() && content.isConnected) content.textContent = "计划详情未能核对，请重新打开会话。";
    }
  }
  function proposalCard(row, p, scope, current, verifiedReceipt) {
    const card = appendCard(row,(p.kind === "reminder" ? "提醒" : "搜索监控") + " · " + p.title);
    addSummary(card,p);
    const status = el("div","approval-summary",{
      pending:"等待你确认",confirmed:"已确认创建",rejected:"已拒绝",expired:"已过期"
    }[p.status]);
    card.appendChild(status);
    const actions = el("div","approval-actions"); card.appendChild(actions);
    const detailButton = id => actions.appendChild(button("查看定时任务", () => {
      if (!current() || !card.isConnected) return;
      actions.textContent = ""; void detail(card,scope,id,row,current);
    }));
    if (p.status === "confirmed") {detailButton(p.automation_id);return card;}
    if (p.status !== "pending") return card;
    const key = JSON.stringify([scope.origin,scope.owner,scope.sid,p.proposal_id]);
    let decided = false;
    const choose = async decision => {
      if (decided || !current() || !card.isConnected || attempts.has(key)) return;
      attempts.add(key); allow.disabled = reject.disabled = true;
      status.textContent = "正在核对…";
      try {
        const fresh = await API.automationChatProposals(scope.sid,scope.owner);
        if (!current() || !card.isConnected) return;
        const list = fresh?.proposals;
        const again = Array.isArray(list) && unique(list,"proposal_id",p.proposal_id)
          ? list.find(r => r?.proposal_id === p.proposal_id) : null;
        if (!validProposal(again,scope.sid) || again.status !== "pending" ||
            again.assistant_message_id !== p.assistant_message_id || again.expires_at !== p.expires_at ||
            signature(again) !== signature(p)) throw Error("changed proposal");
        if (!current() || !card.isConnected) return;
        // No retries, no provider send. The exact server proposal is an
        // idempotency key; its durable confirmation receipt determines success.
        const receipt = await API.automationChatConfirm(p.proposal_id,scope.sid,scope.owner,decision);
        if (!current() || !card.isConnected) return;
        const allowed = decision === "allow";
        if (!receipt || receipt.proposal_id !== p.proposal_id || typeof receipt.replayed !== "boolean" ||
            receipt.status !== (allowed ? "confirmed" : "rejected") ||
            (allowed ? !uuid5(receipt.automation_id) : receipt.automation_id != null)) throw Error("unknown receipt");
        decided = true;
        verifiedReceipt(receipt);
        status.textContent = allowed ? "已确认创建，送达状态见任务详情" : "已拒绝";
        actions.textContent = "";
        if (allowed) detailButton(receipt.automation_id);
      } catch (_) {
        if (current() && card.isConnected) {
          decided = true;
          status.textContent = "确认结果未核对，请重新打开会话查看；没有自动重试。";
          actions.textContent = "";
        }
      } finally { attempts.delete(key); }
    };
    const reject = button("拒绝",() => {void choose("reject");});
    const allow = button("确认创建",() => {void choose("allow");},true);
    allow.disabled = reject.disabled = attempts.has(key);
    actions.appendChild(reject); actions.appendChild(allow);
    return card;
  }

  function noticeCard(row,m,scope,current) {
    const card = appendCard(row,"定时计划");
    const actions = el("div","approval-actions");card.appendChild(actions);
    actions.appendChild(button("查看定时任务",() => {
      if (!current() || !card.isConnected) return;
      actions.textContent = "";void detail(card,scope,m.automation_id,row,current,m);
    }));
    return card;
  }

  async function refresh(inner, scope, rows) {
    activeRead?.abort(); activeRead = null;
    if (!scope?.owner || !ref(scope.sid) || !inner.isConnected || !scopeCurrent(scope,rows)) {
      reset(); return;
    }
    // Idle reconciliation appends canonical rows to the same inner and
    // keeps old message objects/DOM. Retain their scoped live card instead
    // of leaving a dead button and adding another copy on every poll.
    const retained = activeView && activeView.inner === inner && sameRoute(activeView.scope,scope) &&
      activeView.rows.length <= rows.length && activeView.rows.every((m,i)=>rows[i]===m);
    if (!retained) {
      reset();
      activeView = { inner,scope,rows,cards:new Map() };
    } else { activeView.scope=scope; activeView.rows=rows; }
    const read = ++generation, view = activeView;
    const current = () => read === generation && viewCurrent(view);
    const candidates = rows.map((m,i)=>({m,i})).filter(({m}) => (ordinary(m)||notice(m)) &&
      unique(rows,"message_ref",m.message_ref) && unique(rows,"message_id",m.message_id));
    if (!candidates.length) { clearCards(view); return; }
    const ctrl = new AbortController(); activeRead = ctrl;
    try {
      const [props, automations] = await Promise.all([
        candidates.some(({m})=>ordinary(m)) ? API.automationChatProposals(scope.sid,scope.owner,ctrl.signal) : null,
        candidates.some(({m})=>notice(m)) ? API.automationChatList(scope.sid,scope.owner,ctrl.signal) : null
      ]);
      if (!current()) return;
      const found = Array.isArray(props?.proposals) ? props.proposals : [];
      const list = Array.isArray(automations?.automations) ? automations.automations : [];
      const seen = new Set();
      function upsert(key,stamp,row,m,i,render,pending=false) {
        seen.add(key);
        const old = view.cards.get(key), anchor = rowStamp(m);
        const reusable = old && old.anchor === anchor && old.row === row &&
          old.card.isConnected && cardCurrent(view,old);
        // A list read may have begun before an exact durable confirmation
        // arrived. Never reopen that same authorization from its old pending
        // snapshot; a contradictory changed pending spec is not actionable.
        if (pending && old?.verifiedFrom) {
          if (reusable && old.verifiedFrom === stamp) return;
          retireEntry(old); return;
        }
        if (reusable && old.stamp === stamp) return;
        if (old) retireEntry(old);
        const entry = {live:true,stamp,anchor,row,message:m,index:i,card:null};
        const cardLease = () => cardCurrent(view,entry);
        view.cards.set(key,entry);
        entry.card = render(cardLease,entry);
      }
      for (const {m,i} of candidates) {
        const row = inner.querySelector('.msg[data-index="'+i+'"]');
        if (!row || !row.isConnected || !current()) continue;
        if (ordinary(m)) {
          for (const p of found) {
            if (validProposal(p,scope.sid) && p.assistant_message_id === m.message_id &&
                unique(found,"proposal_id",p.proposal_id)) {
              const key = JSON.stringify(["proposal",m.message_ref,p.proposal_id]);
              upsert(key,proposalStamp(p),row,m,i,(lease,entry)=>proposalCard(row,p,scope,lease,receipt=>{
                // The exact receipt was validated by choose. Preserve its
                // live card/detail when the success notice arrives later.
                entry.verifiedFrom=entry.stamp;
                entry.stamp=proposalStamp({...p,status:receipt.status,automation_id:receipt.automation_id});
              }),p.status==="pending");
            }
          }
        } else if (notice(m) && unique(list,"automation_id",m.automation_id)) {
          const a = list.find(a=>a?.automation_id === m.automation_id);
          if (!validDetail(a,scope.sid,m.automation_id) || !receiptMatches(a,m)) continue;
          const key = JSON.stringify(["notice",m.message_ref,a.automation_id]);
          upsert(key,detailStamp(a),row,m,i,lease=>noticeCard(row,m,scope,lease));
        }
      }
      for (const [key,entry] of view.cards) {
        if (!seen.has(key)) { retireEntry(entry); view.cards.delete(key); }
      }
    } catch (_) {
      // No apparently usable authorization remains after a failed read.
      if (current()) clearCards(view);
    } finally { if (activeRead === ctrl) activeRead = null; }
  }
  return Object.freeze({ refresh, reset });
}
