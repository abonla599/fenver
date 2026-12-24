/* 官网交互：目录、滚动渐显、导航高亮、阅读进度、复制链接、回到顶部。
   零依赖、零外部请求；语法保守写（var / 函数），Android WebView 也能跑。
   主题不在其中：全站只有一套深色，没有切换，也不记偏好。 */
(function () {
  "use strict";

  var root = document.documentElement;
  root.classList.add("js");

  var motionPreference = window.matchMedia &&
    window.matchMedia("(prefers-reduced-motion: reduce)");
  var reduceMotion = !!(motionPreference && motionPreference.matches);

  var raf = window.requestAnimationFrame || function (fn) { return setTimeout(fn, 16); };
  var cancel = window.cancelAnimationFrame || clearTimeout;

  /* ---------- 目录 ---------- */
  var menuBtn = document.getElementById("menuBtn");
  var nav = document.getElementById("navlinks");
  function setMenu(open) {
    if (!menuBtn || !nav) return;
    nav.classList.toggle("is-open", open);
    menuBtn.setAttribute("aria-expanded", open ? "true" : "false");
  }
  if (menuBtn && nav) {
    menuBtn.addEventListener("click", function () {
      setMenu(!nav.classList.contains("is-open"));
    });
    nav.addEventListener("click", function (ev) {
      if (ev.target && ev.target.closest("a")) setMenu(false);
    });
    document.addEventListener("keydown", function (ev) {
      if (ev.key === "Escape" && nav.classList.contains("is-open")) {
        setMenu(false);
        menuBtn.focus();
      }
    });
    window.addEventListener("resize", function () {
      if (window.innerWidth > 900) setMenu(false);
    }, { passive: true });
  }

  /* ---------- 一次性进入动效 ---------- */
  // Content stays fully visible by default, even if the observer fails.
  // Animate small independent groups, not an entire tall section or its layout.
  var motionTargets = [].slice.call(document.querySelectorAll(
    ".landing .demo-panel, .landing main > section > .section-head, .landing .feature-grid > li, " +
    ".landing .diff-list > li, .landing .mobile-list > li, " +
    ".landing .steps > li, .landing .boundary-list > li, .landing .source-grid, " +
    ".landing .faq-list > details, .landing .start-panel"
  ));
  var motionObserver = null;
  var motionCompleted = [];
  function stopMotion() {
    root.classList.remove("motion-ready");
    if (motionObserver) motionObserver.disconnect();
    motionTargets.forEach(function (el) {
      el.classList.remove("motion-enter", "motion-order-1", "motion-order-2", "motion-order-3");
    });
  }
  if (!reduceMotion && "IntersectionObserver" in window) {
    root.classList.add("motion-ready");
    if (motionTargets.length) {
      try {
        motionObserver = new IntersectionObserver(function (entries) {
          var order = 0;
          entries.forEach(function (en) {
            if (!en.isIntersecting || motionCompleted.indexOf(en.target) !== -1) return;
            // Unobserve before any animation; a later reverse scroll must not replay it.
            motionCompleted.push(en.target);
            motionObserver.unobserve(en.target);
            if (reduceMotion || !root.classList.contains("motion-ready") ||
                en.target.contains(document.activeElement)) return;
            en.target.classList.add("motion-enter");
            if (order > 0) en.target.classList.add("motion-order-" + Math.min(order, 3));
            order++;
          });
        }, { rootMargin: "0px 0px -4% 0px", threshold: 0.01 });
        motionTargets.forEach(function (el) {
          // Elements already visible on load stay put. Only later entries get a reveal.
          if (el.getBoundingClientRect().top >= window.innerHeight)
            motionObserver.observe(el);
        });
      } catch (_) {
        // No hidden state, timers or polyfill needed: unsupported observers are static.
        stopMotion();
      }
    }
  }
  if (motionPreference) {
    var updateMotionPreference = function (ev) {
      reduceMotion = !!ev.matches;
      // Disable active transitions immediately. Turning motion back on needn't replay
      // old entry animations; it takes effect the next time a page is opened.
      if (reduceMotion) stopMotion();
    };
    if (motionPreference.addEventListener) motionPreference.addEventListener("change", updateMotionPreference);
    else if (motionPreference.addListener) motionPreference.addListener(updateMotionPreference);
  }
  window.addEventListener("pageshow", function (ev) {
    if (ev.persisted) stopMotion();
  });

  /* ---------- 官网互动示意：全部在当前页面，无发送、存储或服务端操作 ---------- */
  var demoHome = document.getElementById("demoHome");
  var demoProfile = document.getElementById("demoProfile");
  var demoAvatar = document.getElementById("demoAvatar");
  var demoProfileClose = document.getElementById("demoProfileClose");
  var deckToggle = document.getElementById("demoDeckToggle");
  var deckList = document.getElementById("demoDeckList");
  var demoSuggestions = document.getElementById("demoSuggestions");
  var demoInput = document.getElementById("demoInput");
  var demoClear = document.getElementById("demoClear");
  var demoStatus = document.getElementById("demoStatus");
  if (demoHome && demoProfile && demoAvatar && demoProfileClose && deckToggle &&
      deckList && demoSuggestions && demoInput && demoClear && demoStatus) {
    function announce(message) { demoStatus.textContent = message; }
    function setDeckExpanded(expanded) {
      demoHome.setAttribute("data-expanded", expanded ? "true" : "false");
      deckToggle.setAttribute("aria-expanded", expanded ? "true" : "false");
      deckList.hidden = !expanded;
      demoSuggestions.hidden = expanded;
      deckToggle.querySelector(".demo-deck-label").textContent = expanded ? "收起推荐 ⌃" : "展开推荐 ⌄";
    }
    function showProfile(open) {
      demoHome.hidden = open;
      demoProfile.hidden = !open;
      if (open) {
        demoProfileClose.focus();
        announce("已打开个人中心示意");
      } else {
        demoAvatar.focus();
        announce("已返回新对话示意");
      }
    }
    deckToggle.addEventListener("click", function () {
      var next = deckToggle.getAttribute("aria-expanded") !== "true";
      setDeckExpanded(next);
      announce(next ? "已展开推荐" : "已收起推荐");
    });
    demoAvatar.addEventListener("click", function () { showProfile(true); });
    demoProfileClose.addEventListener("click", function () { showProfile(false); });
    demoProfile.addEventListener("keydown", function (ev) {
      if (ev.key === "Escape") { ev.preventDefault(); showProfile(false); }
    });
    [].slice.call(demoHome.querySelectorAll("[data-demo-topic]")).forEach(function (button) {
      button.addEventListener("click", function () {
        // A card's body selects a topic; it does not replace the user's draft.
        demoInput.placeholder = "围绕此内容展开对话";
        setDeckExpanded(false);
        demoInput.focus();
        announce("已选择主题，现有输入未改动");
      });
    });
    [].slice.call(demoHome.querySelectorAll("[data-demo-prompt]")).forEach(function (button) {
      button.addEventListener("click", function () {
        demoInput.value = button.getAttribute("data-demo-prompt") || "";
        demoInput.placeholder = "问问 Fenver";
        if (!deckList.hidden) setDeckExpanded(false);
        demoInput.focus();
        announce("已填入演示输入框，未发送");
      });
    });
    demoInput.addEventListener("keydown", function (ev) {
      if (ev.key === "Enter") { ev.preventDefault(); announce("本地演示不会发送消息"); }
    });
    demoClear.addEventListener("click", function () {
      demoInput.value = "";
      demoInput.placeholder = "问问 Fenver";
      demoInput.focus();
      announce("已清空演示输入");
    });
  }
  var motionToggle = document.getElementById("motionToggle");
  var productIntro = document.getElementById("productIntro");
  if (motionToggle && productIntro && !reduceMotion && root.classList.contains("motion-ready")) {
    motionToggle.hidden = false;
    motionToggle.addEventListener("click", function () {
      var paused = productIntro.classList.toggle("ambient-paused");
      motionToggle.setAttribute("aria-pressed", paused ? "true" : "false");
      motionToggle.textContent = paused ? "恢复背景动效" : "暂停背景动效";
    });
    if (motionPreference && motionPreference.addEventListener) {
      motionPreference.addEventListener("change", function (ev) { if (ev.matches) motionToggle.hidden = true; });
    }
  }

  /* ---------- 导航高亮 ---------- */
  var links = [].slice.call(document.querySelectorAll(".navlinks a"));
  if (links.length && "IntersectionObserver" in window) {
    var byId = {};
    links.forEach(function (a) {
      var href = a.getAttribute("href") || "";
      if (href.charAt(0) !== "#") return;
      var id = href.slice(1);
      var sec = document.getElementById(id);
      if (sec) byId[id] = a;
    });
    var navIo = new IntersectionObserver(function (entries) {
      entries.forEach(function (en) {
        if (!en.isIntersecting) return;
        links.forEach(function (a) { a.removeAttribute("aria-current"); });
        var a = byId[en.target.id];
        if (a) a.setAttribute("aria-current", "true");
      });
    }, { rootMargin: "-45% 0px -50% 0px" });
    Object.keys(byId).forEach(function (id) { navIo.observe(document.getElementById(id)); });
  }

  /* ---------- 复制链接 ---------- */
  var copyBtn = document.getElementById("copyBtn");
  var hint = document.getElementById("copyHint");
  if (copyBtn) {
    copyBtn.addEventListener("click", function () {
      var url = location.href;
      function done(ok) {
        if (!hint) return;
        hint.textContent = ok ? "已复制，发给朋友就能打开。" : "复制没成，长按地址栏手动复制。";
      }
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(url).then(function () { done(true); }, function () { done(false); });
      } else {
        done(false);
      }
    });
  }

  /* ---------- 吸顶、进度、回到顶部 ---------- */
  var topbar = document.querySelector(".topbar");
  var topBtn = document.getElementById("topBtn");
  var progressBar = document.getElementById("progressBar");
  if (topbar || topBtn || progressBar) {
    var frame = 0;
    var paint = function () {
      frame = 0;
      var box = document.documentElement;
      var y = window.pageYOffset || box.scrollTop || 0;
      if (topbar) topbar.classList.toggle("is-stuck", y > 8);
      if (topBtn) topBtn.hidden = y < 600;
      if (progressBar) {
        var max = box.scrollHeight - window.innerHeight;
        var ratio = max > 0 ? Math.min(1, Math.max(0, y / max)) : 0;
        progressBar.style.transform = "scaleX(" + ratio.toFixed(4) + ")";
      }
    };
    var onScroll = function () { if (!frame) frame = raf(paint); };
    paint();
    window.addEventListener("scroll", onScroll, { passive: true });
    window.addEventListener("resize", onScroll, { passive: true });
    window.addEventListener("pagehide", function () { if (frame) { cancel(frame); frame = 0; } });
    if (topBtn) {
      topBtn.addEventListener("click", function () {
        window.scrollTo({ top: 0, behavior: reduceMotion ? "auto" : "smooth" });
      });
    }
  }
})();
