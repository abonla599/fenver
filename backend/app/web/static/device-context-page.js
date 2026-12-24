"use strict";

/* The server owns a short-lived, read-only snapshot, not a live device link.
 * Keep metadata in this view only. No polling, raw screen access, or persisted history. */
function createDeviceContextPage({
  $, API, ownerId, confirmRevoke = (message) => window.confirm(message),
  now = () => performance.now(),
  schedule = (fn, delay) => setTimeout(fn, delay), cancel = (id) => clearTimeout(id),
}) {
  let epoch = 0;
  let open = false;
  let viewOwner = "";
  let reading = false;
  let revokeReady = false;
  let expiresAt = null;
  let expiry = null;
  // A sent revocation may be executing even after the user leaves this view.
  // Do not silently resend it or enable a second click for the same owner.
  const revoking = new Set();

  const scope = () => ({ owner: ownerId(), epoch });
  const current = (lease) => open && !!lease.owner && lease.owner === viewOwner
    && lease.owner === ownerId() && lease.epoch === epoch;

  function cancelExpiry() {
    if (expiry !== null) cancel(expiry);
    expiry = null;
    expiresAt = null;
  }

  function updateControls() {
    const owner = ownerId();
    const busy = !open || !owner || owner !== viewOwner || revoking.has(owner);
    $("deviceContextRefresh").disabled = busy || reading;
    $("deviceContextRevoke").disabled = busy || reading || !revokeReady;
  }

  function paint(status, age = "暂无可用记录", range = "当前授权状态未知") {
    $("deviceContextState").textContent = status;
    $("deviceContextAge").textContent = age;
    $("deviceContextScope").textContent = range;
    updateControls();
  }

  function expireIfDue() {
    // An identity change in another tab can change local preference ownership.
    // Clear the display when this tab learns that the lease is no longer valid.
    if (open && viewOwner !== ownerId()) { reset(); return; }
    if (!open || expiresAt === null || now() < expiresAt) return;
    cancelExpiry();
    revokeReady = false;
    paint("上次查询的快照有效期已到，请刷新确认当前状态");
  }

  function pause() {
    if (!open) return;
    // On a background tab even the browser monotonic clock may be suspended.
    // Do not preserve a positive status across that uncertainty.
    epoch += 1;
    reading = false;
    revokeReady = false;
    cancelExpiry();
    paint("页面已离开，请刷新确认当前状态");
  }

  function reset() {
    epoch += 1;
    open = false;
    viewOwner = "";
    reading = false;
    revokeReady = false;
    cancelExpiry();
    paint("尚未查询");
  }

  function errorText(error, action) {
    if (error && (error.status === 404 || error.status === 405)) {
      return action === "refresh" ? "当前服务版本不支持状态查询" : "当前服务版本不支持撤销";
    }
    if (error && error.status === 401) return "登录已失效，请重新登录后再操作";
    if (error && error.status === 403) return "当前请求未获授权";
    if (error && error.status === 409) return "账号身份无法确认，请重新登录后刷新";
    return action === "refresh" ? "暂时无法确认快照状态，请刷新重试"
      : "未能确认撤销结果。请刷新核实；不要认为共享已停止";
  }

  function validMetadata(data) {
    const fields = ["enabled", "active", "snapshot_count", "last_received_age_seconds", "expires_in_seconds"];
    if (!data || typeof data !== "object" || Array.isArray(data)
        || Object.keys(data).length !== fields.length || !fields.every(key => Object.prototype.hasOwnProperty.call(data, key))
        || typeof data.enabled !== "boolean" || typeof data.active !== "boolean"
        || !Number.isInteger(data.snapshot_count) || data.snapshot_count < 0 || data.snapshot_count > 16) return false;
    if (!data.active) {
      return data.snapshot_count === 0 && data.last_received_age_seconds === null
        && data.expires_in_seconds === null;
    }
    return data.enabled && data.snapshot_count > 0
      && Number.isInteger(data.last_received_age_seconds) && data.last_received_age_seconds >= 0 && data.last_received_age_seconds <= 299
      && Number.isInteger(data.expires_in_seconds) && data.expires_in_seconds > 0 && data.expires_in_seconds <= 300;
  }

  function paintMetadata(data, lease, requestStart) {
    if (!validMetadata(data)) {
      paint("无法确认状态：服务返回了无法识别的信息");
      return;
    }
    // The new status endpoint establishes support for the guarded contract.
    // A legacy server that lacks GET may still implement an unguarded DELETE:
    // never offer that as a fallback.
    // Only a fresh, still-active snapshot supports a revoke attempt.
    // Missing, inactive, malformed and expired metadata cannot enable DELETE.
    if (!data.enabled) {
      paint("服务端设备感知功能未开启");
      return;
    }
    if (!data.active) {
      paint("当前没有可用快照");
      return;
    }
    // The response age and remaining lifetime are server-clock values. Subtract
    // the whole request duration and one second (the server rounds remaining
    // lifetime up). Never extend the expiry locally.
    const received = now();
    const elapsed = Math.max(0, received - requestStart);
    const remaining = data.expires_in_seconds * 1000 - elapsed - 1000;
    if (remaining <= 0) {
      paint("上次查询的快照有效期已到，请刷新确认当前状态");
      return;
    }
    const age = data.last_received_age_seconds;
    revokeReady = true;
    paint(`上次查询：服务端有 ${data.snapshot_count} 份可用快照（并非实时连接）`,
      `查询时最近一份约 ${age} 秒前接收，剩余约 ${Math.max(1, Math.floor(remaining / 1000))} 秒有效`,
      "服务端快照范围：已提交的只读节点树（网页仅显示状态）。当前手机权限未知");
    expiresAt = received + remaining;
    expiry = schedule(() => {
      if (!current(lease)) return;
      cancelExpiry();
      revokeReady = false;
      paint("上次查询的快照有效期已到，请刷新确认当前状态");
    }, Math.ceil(remaining));
  }

  async function refresh() {
    const lease = scope();
    if (!current(lease) || reading || revoking.has(lease.owner)) return;
    reading = true;
    revokeReady = false;
    cancelExpiry();
    paint("正在查询服务端状态…");
    const started = now();
    try {
      const data = await API.deviceContextStatus(lease.owner);
      if (!current(lease)) return;
      paintMetadata(data, lease, started);
    } catch (error) {
      if (current(lease)) paint(errorText(error, "refresh"));
    } finally {
      if (current(lease)) {
        reading = false;
        updateControls();
      }
    }
  }

  function show() {
    reset();
    open = true;
    viewOwner = ownerId();
    if (!viewOwner) {
      paint("请先登录，再查询此账号的设备快照");
      return;
    }
    if (revoking.has(ownerId())) {
      paint("此账号已有撤销请求尚未确认，完成后请刷新");
      return;
    }
    paint("尚未查询，请手动刷新状态");
  }

  async function revoke() {
    expireIfDue();
    const lease = scope();
    if (!current(lease) || reading || !revokeReady || revoking.has(lease.owner)) return;
    if (!confirmRevoke("撤销当前账号服务端暂存的全部设备快照？这不会关闭手机的系统权限或阻止后续主动共享。")) return;
    expireIfDue();
    if (!current(lease) || reading || !revokeReady || revoking.has(lease.owner)) return;
    revokeReady = false; // refresh explicitly before any further revoke, even after a lost response
    revoking.add(lease.owner);
    cancelExpiry();
    paint("正在请求服务器撤销…");
    try {
      const receipt = await API.revokeDeviceContext(lease.owner);
      if (!current(lease)) return;
      if (!receipt || typeof receipt !== "object" || Array.isArray(receipt)
          || Object.keys(receipt).length !== 2 || !Object.prototype.hasOwnProperty.call(receipt, "ok") || !Object.prototype.hasOwnProperty.call(receipt, "revoked")
          || receipt.ok !== true || !Number.isInteger(receipt.revoked) || receipt.revoked < 0 || receipt.revoked > 16) {
        paint("未能确认撤销结果。请刷新核实；不要认为共享已停止");
        return;
      }
      paint(`服务器已确认撤销 ${receipt.revoked} 份快照。请刷新确认当前状态`);
    } catch (error) {
      if (current(lease)) paint(errorText(error, "revoke"));
    } finally {
      revoking.delete(lease.owner);
      // Reopening after a switch may wait on the same user's earlier DELETE.
      // Only unlock controls; never publish the old receipt into the new view.
      if (open && lease.owner === ownerId()) updateControls();
    }
  }

  function bind() {
    $("deviceContextRefresh").onclick = refresh;
    $("deviceContextRevoke").onclick = revoke;
  }

  return { bind, show, reset, pause, expireIfDue };
}
createDeviceContextPage.pageModuleVersion = 1;
