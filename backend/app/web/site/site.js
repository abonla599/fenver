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
    ".landing .preview-stage, .landing main > section > .section-head, .landing .feature-grid > li, " +
    ".landing .diff-list > li, .landing .mobile-list > li, .landing .shot-grid > figure, " +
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
