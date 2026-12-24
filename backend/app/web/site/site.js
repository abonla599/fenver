/* 官网交互：目录、互动示意、复制链接。
   零依赖、零外部请求；语法保守写（var / 函数），Android WebView 也能跑。
   主题不在其中：全站只有一套深色，没有切换，也不记偏好。 */
(function () {
  "use strict";

  var root = document.documentElement;
  root.classList.add("js");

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

})();
