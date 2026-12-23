"use strict";

function createFeedbackPage({ $, API }) {
  /* ---------------- 意见反馈（v0.27）----------------
   * 应用内的一页，提交直达 /v1/user-feedback → 管理员收集页。这一版起反馈不再跳
   * 仓库 issue，所以这里没有任何外链，也没有把仓库地址读进 JS：正文/邮箱/截图都在
   * 本机内存里攒着，点提交才组装。图片沿用「先传后附」——每张先 upload() 换成
   * upload id，再连正文一起 POST；服务端分配独立编号 FB-0000NN。 */
  const FB_TEXT_MAX = 300;   // 与后端 user_feedback_storage.TEXT_MAX 同值，别各写各的
  const FB_IMG_MAX = 4;
  let fbDraft = { images: [], submitting: false };   // images: [{ file, url }]，url 是缩略图的 objectURL

  function fbSetStatus(text, isErr) {
    const el = $("fbStatus");
    el.textContent = text || "";
    el.classList.toggle("err", !!isErr);
  }

  function fbRefreshCounters() {
    $("fbTextCount").textContent = `${$("fbText").value.length}/${FB_TEXT_MAX}`;
    $("fbImgCount").textContent = `${fbDraft.images.length}/${FB_IMG_MAX}`;
    $("fbSubmitBtn").disabled = fbDraft.submitting || $("fbText").value.trim().length === 0;
  }

  function fbRenderThumbs() {
    const box = $("fbThumbs");
    box.textContent = "";
    fbDraft.images.forEach((item, idx) => {
      const cell = document.createElement("div");
      cell.className = "fb-thumb";
      const img = document.createElement("img");
      img.src = item.url;
      img.alt = item.file.name;
      const rm = document.createElement("button");
      rm.className = "fb-thumb-del";
      rm.type = "button";
      rm.setAttribute("aria-label", "移除这张截图");
      rm.textContent = "×";
      rm.disabled = fbDraft.submitting;
      rm.onclick = () => fbRemoveImage(idx);
      cell.appendChild(img);
      cell.appendChild(rm);
      box.appendChild(cell);
    });
    $("fbImageInput").disabled = fbDraft.submitting || fbDraft.images.length >= FB_IMG_MAX;
  }

  function fbRemoveImage(idx) {
    if (fbDraft.submitting) return;
    const [gone] = fbDraft.images.splice(idx, 1);
    if (gone) URL.revokeObjectURL(gone.url);
    fbRenderThumbs();
    fbRefreshCounters();
  }

  function fbPickImages(e) {
    if (fbDraft.submitting) return;
    const picked = Array.from(e.target.files || []);
    for (const f of picked) {
      if (fbDraft.images.length >= FB_IMG_MAX) break;
      if (!f.type.startsWith("image/")) continue;
      fbDraft.images.push({ file: f, url: URL.createObjectURL(f) });
    }
    e.target.value = "";   // 允许再选同一张：不清空的话 onchange 不触发
    fbRenderThumbs();
    fbRefreshCounters();
    if (picked.length && fbDraft.images.length >= FB_IMG_MAX) {
      fbSetStatus(`最多 ${FB_IMG_MAX} 张截图`, true);
    } else {
      fbSetStatus("");
    }
  }

  function fbClearDraft() {
    fbDraft.images.forEach((it) => URL.revokeObjectURL(it.url));
    // 新草稿就是新的身份边界。旧上传返回时不能继续发下一张或清掉当前表单。
    fbDraft = { images: [], submitting: false };
    $("fbText").disabled = $("fbEmail").disabled = false;
    fbSetStatus("");
    $("fbText").value = "";
    $("fbEmail").value = "";
    $("fbImageInput").value = "";
    fbRenderThumbs();
    fbRefreshCounters();
  }

  async function fbSubmit() {
    const draft = fbDraft;
    if (draft.submitting) return;
    const text = $("fbText").value.trim();
    if (!text) { fbSetStatus("请先写点什么", true); return; }
    const email = $("fbEmail").value.trim();
    draft.submitting = true;
    $("fbText").disabled = $("fbEmail").disabled = true;
    fbRenderThumbs();
    fbRefreshCounters();
    fbSetStatus("提交中…");
    try {
      const ids = [];
      for (const it of draft.images) {
        const up = await API.upload(it.file);
        if (draft !== fbDraft) return;
        ids.push(up.id);
      }
      const res = await API.submitUserFeedback(text, email, ids);
      if (draft !== fbDraft) return;
      fbClearDraft();
      fbSetStatus(`已收到，反馈编号 ${res.id}，谢谢！`);
    } catch (err) {
      if (draft !== fbDraft) return;
      draft.submitting = false;
      $("fbText").disabled = $("fbEmail").disabled = false;
      fbRenderThumbs();
      fbRefreshCounters();
      fbSetStatus(`提交失败：${err && err.message ? err.message : err}`, true);
    }
  }

  function bind() {
    $("fbText").addEventListener("input", fbRefreshCounters);
    $("fbImageInput").addEventListener("change", fbPickImages);
    $("fbSubmitBtn").onclick = fbSubmit;
    fbRefreshCounters();
  }

  return Object.freeze({ bind, reset: fbClearDraft });
}

// 与 app.js 的工厂装配契约同时升级；防止旧缓存把不同接口的脚本混用。
createFeedbackPage.pageModuleVersion = 1;
