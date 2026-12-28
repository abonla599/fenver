// IDs, labels and colors follow AvatarPreset. Only local artwork enters the SVG.
globalThis.profileAvatar = (() => {
  const presets = new Map([
    ["sprout", ["嫩芽", "#24483D", "#C2F2D9", "M23 38V27Q10 27 9 13Q23 13 25 24Q26 10 40 9Q39 24 27 26V38Z"]],
    ["moon", ["月亮", "#343B69", "#F0E7CE", "M24 8A16 16 0 1 0 40 28A14 14 0 0 1 24 8"]],
    ["cloud", ["云朵", "#255563", "#D6F2F5", "M14 34A8 8 0 0 1 14 18A11 11 0 0 1 35 21A7 7 0 0 1 34 34Z"]],
    ["mountain", ["山峰", "#36496B", "#DDEAFF", "M5 35L20 10L28 24L33 17L44 35Z"]],
    ["sun", ["太阳", "#794639", "#FFE0C6", "M24 5L28 12L37 11L36 20L43 24L36 28L37 37L28 36L24 43L20 36L11 37L12 28L5 24L12 20L11 11L20 12Z"]],
    ["star", ["星星", "#54416B", "#F1E3FF", "M24 6L30 18L43 20L33 29L36 42L24 35L12 42L15 29L5 20L18 18Z"]],
    ["whale", ["鲸鱼", "#25566C", "#D7F3FF", "M6 26Q8 11 23 19Q36 26 36 20Q30 18 31 12Q37 12 38 17Q40 12 45 14Q45 19 40 21Q36 39 18 36Q9 35 6 26M13 25a2 2 0 1 0 4 0a2 2 0 1 0 -4 0"]],
    ["rabbit", ["兔子", "#704650", "#FFE1E6", "M15 21C4 1 20 1 22 18H26C28 1 44 1 33 21C48 45 0 45 15 21M16 28a2 2 0 1 0 4 0a2 2 0 1 0 -4 0M28 28a2 2 0 1 0 4 0a2 2 0 1 0 -4 0"]],
  ]);
  const el = id => document.getElementById(id);
  const trigger = el("setAvatar"), sidebar = el("userAvatar"), panel = el("avatarPicker");
  const top = el("topAvatar"), topButton = el("topAvatarBtn");
  const save = el("avatarSave"), note = el("avatarNote"), options = el("avatarOptions");
  let active, choice;

  function icon(id) {
    const [, bg, fg, path] = presets.get(id);
    // The existing, same-document icon sprite declares the standard SVG namespace.
    const svg = document.createElementNS(document.querySelector("svg").namespaceURI, "svg");
    svg.setAttribute("viewBox", "0 0 48 48");
    svg.setAttribute("aria-hidden", "true");
    svg.dataset.preset = id;
    svg.innerHTML = `<circle cx="24" cy="24" r="24" fill="${bg}"/><path fill="${fg}" fill-rule="evenodd" d="${path}"/>`;
    return svg;
  }

  function lockControls(busy) {
    el("avatarCancel").disabled = busy;
    for (const button of options.children) button.disabled = busy;
  }
  function close() {
    panel.classList.add("hidden");
    trigger.setAttribute("aria-expanded", "false");
    note.textContent = "";
    lockControls(false);
    choice = null;
    save.disabled = true;
    for (const button of options.children) button.setAttribute("aria-pressed", "false");
  }
  function reset() {
    close();
    trigger.disabled = true;
    sidebar.textContent = trigger.textContent = "·";
    if (top) top.textContent = "·";
    if (topButton) { topButton.disabled = true; topButton.setAttribute("aria-label", "打开账户"); }
    active?.controller.abort();
    if (active?.url) URL.revokeObjectURL(active.url);
    active = null;
  }
  function current(scope) {
    return scope && active === scope && scope.origin === location.origin &&
      scope.owner === state.me?.user_id && scope.owner === pref.userId &&
      scope.generation === state.composerAuthGeneration;
  }
  function currentImage(scope, profile) {
    return current(scope) && scope.profile === profile && scope.imageProfile === profile;
  }
  async function request(scope, path = "", preset, imageProfile) {
    const allowed = () => imageProfile ? currentImage(scope, imageProfile) : current(scope);
    if (!allowed()) throw Error();
    const headers = {"X-Fenver-Expected-Owner": scope.owner};
    if (preset) Object.assign(headers, {"Content-Type": "application/json", "X-CSRF": "1"});
    const res = await fetch("/v1/auth/avatar" + path, {
      method: preset ? "PUT" : "GET", headers, signal: scope.controller.signal,
      body: preset ? JSON.stringify({preset_id: preset}) : undefined,
      credentials: "same-origin", mode: "same-origin", cache: "no-store", redirect: "error",
    });
    if (!allowed()) throw Error();
    if ([401, 403, 409].includes(res.status)) reset();
    if (!res.ok || res.headers.get("X-Fenver-Avatar-Owner") !== scope.owner) throw Error();
    return res;
  }
  function display(scope, profile, image) {
    if (!current(scope)) return;
    for (const target of [trigger, sidebar, top].filter(Boolean)) target.replaceChildren(image ? image.cloneNode() : icon(profile.preset_id));
    if (!image && scope.url) URL.revokeObjectURL(scope.url);
    if (!image) scope.url = null;
    scope.profile = profile;
    trigger.disabled = profile.editable !== true;
  }
  async function load(owner, generation) {
    const fallback = sidebar.textContent;
    reset();
    if (!/^[!-~]{1,256}$/.test(owner || "") || owner !== pref.userId) return;
    sidebar.textContent = trigger.textContent = fallback;
    if (top) top.textContent = fallback;
    if (topButton) {
      topButton.disabled = false;
      topButton.setAttribute("aria-label", "打开账户：" + (state.me?.username || fallback));
    }
    const scope = active = {origin: location.origin, owner, generation, controller: new AbortController()};
    let pendingUrl = null;
    try {
      const profile = await (await request(scope)).json();
      if (!current(scope) || !presets.has(profile.preset_id)) return;
      if (profile.custom === false) return display(scope, profile);
      if (profile.custom !== true || !/^r-[a-f0-9]{32}$/.test(profile.revision)) return;
      // The verified descriptor determines editability independently of the
      // photo download. Keep the neutral text avatar until bytes are decoded.
      scope.profile = scope.imageProfile = profile;
      trigger.disabled = profile.editable !== true;
      const res = await request(scope, "/image?revision=" + profile.revision, undefined, profile);
      if (res.headers.get("X-Fenver-Avatar-Revision") !== profile.revision) return;
      const blob = await res.blob();
      if (!currentImage(scope, profile) || blob.type !== "image/png" || blob.size > 1100 * 1024) return;
      const image = new Image();
      image.alt = "";
      image.src = pendingUrl = URL.createObjectURL(blob);
      await image.decode();
      if (!currentImage(scope, profile)) return;
      display(scope, profile, image);
      scope.url = pendingUrl;
      pendingUrl = null;
    } catch {
      // No automatic writes or substitution of a preset for an unavailable photo.
    } finally {
      // Only a currently published photo belongs to the account mount.
      if (pendingUrl) URL.revokeObjectURL(pendingUrl);
    }
  }

  function select(id) {
    choice = id;
    for (const button of options.children) button.setAttribute("aria-pressed", String(button.value === id));
    save.disabled = !id || (!active.profile.custom && id === active.profile.preset_id);
  }
  function populate() {
    if (options.children.length) return;
    for (const [id, [label]] of presets) {
      const button = document.createElement("button");
      button.type = "button";
      button.value = id;
      button.setAttribute("aria-label", label);
      button.append(icon(id));
      button.onclick = () => { if (current(active) && !active.busy) select(id); };
      options.append(button);
    }
  }
  trigger.onclick = () => {
    if (!current(active) || active.busy) return;
    if (!panel.classList.contains("hidden")) return close();
    populate();
    panel.classList.remove("hidden");
    trigger.setAttribute("aria-expanded", "true");
    if (active.profile.custom) note.textContent = "保存后将替换当前照片";
    select(active.profile.custom ? null : active.profile.preset_id);
    (options.querySelector('[aria-pressed="true"]') || options.firstChild).focus();
  };
  el("avatarCancel").onclick = () => { close(); trigger.focus(); };
  save.onclick = async () => {
    const scope = active, id = choice;
    if (!current(scope) || scope.busy || save.disabled || !presets.has(id)) return;
    scope.busy = save.disabled = true;
    // Once a user explicitly replaces the photo, its pending old image read
    // cannot paint stale pixels or reset the newer editor on a late reply.
    scope.imageProfile = null;
    lockControls(true);
    note.textContent = "正在保存…";
    try {
      const result = await (await request(scope, "", id)).json();
      if (!current(scope)) return;
      if (result.preset_id !== id || result.custom !== false || !/^r-[a-f0-9]{32}$/.test(result.revision)) throw Error();
      display(scope, result);
      const focused = panel.contains(document.activeElement);
      close();
      if (focused) trigger.focus();
    } catch {
      if (current(scope) && choice) {
        note.textContent = "未能确认保存，请重试";
        lockControls(false);
        save.disabled = false;
      }
    } finally {
      scope.busy = false;
    }
  };
  return {load, reset, close};
})();
