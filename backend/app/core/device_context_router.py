"""Explicit, owner-only read-only device capture, metadata and revocation."""
import json

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import ValidationError

from app.core import device_context
from app.core.authz import CurrentPrincipal, Principal

router = APIRouter(tags=["设备上下文"])


def _reply(body, status=200):
    return JSONResponse(status_code=status, content=body,
                        headers={"Cache-Control": "no-store"})


def _refused(reason, status):
    return _reply(device_context.ingest_response_shape(False, reason), status)


def _same_expected_owner(request: Request, principal: Principal) -> bool:
    values = request.headers.getlist("x-fenver-expected-owner")
    return not values or values == [principal.user_id]


def _owner_changed():
    return _refused("登录身份已变更，请刷新后重试。", 409)


def _unique_json_object(pairs):
    """Do not accept ambiguous consent or duplicate nested privacy flags."""
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON field")
        result[key] = value
    return result


def _reject_json_constant(_):
    raise ValueError("non-finite JSON constant")


@router.post("/v1/device/context/provider-binding")
async def post_provider_binding(request: Request, principal: Principal = CurrentPrincipal):
    """Current exact model route receipt; no screen data or credentials."""
    if request.headers.getlist("x-fenver-expected-owner") != [principal.user_id]:
        return _owner_changed()
    data = bytearray()
    async for chunk in request.stream():
        if len(data) + len(chunk) > device_context.MAX_BINDING_BYTES:
            return _refused("模型服务绑定格式无效", 413)
        data.extend(chunk)
    try:
        decoded = json.loads(data.decode("utf-8"), object_pairs_hook=_unique_json_object,
                             parse_constant=_reject_json_constant)
        payload = device_context.ProviderBindingRequest.model_validate(decoded)
    except (ValidationError, ValueError, RecursionError):
        return _refused("模型服务绑定格式无效", 422)
    ref = device_context.provider_binding_ref(principal.user_id, payload.provider, payload.model)
    if ref is None:
        return _refused("模型服务绑定不可用", 403)
    return _reply({"binding_ref": ref})


@router.post("/v1/device/context")
async def post_device_context(request: Request, principal: Principal = CurrentPrincipal):
    """Bound raw wire bytes before parsing; validation errors never echo input."""
    if not _same_expected_owner(request, principal):
        return _owner_changed()
    data = bytearray()
    async for chunk in request.stream():
        if len(data) + len(chunk) > device_context.MAX_PAYLOAD_BYTES:
            return _refused("单次负载超过上限", 413)
        data.extend(chunk)
    try:
        decoded = json.loads(data.decode("utf-8"), object_pairs_hook=_unique_json_object,
                             parse_constant=_reject_json_constant)
        payload = device_context.DeviceContextPayload.model_validate(decoded)
    except (ValidationError, ValueError, RecursionError):
        return _refused("设备上下文格式无效", 422)
    if any(value is not None for value in (payload.provider, payload.model, payload.binding_ref)):
        if request.headers.getlist("x-fenver-expected-owner") != [principal.user_id]:
            return _owner_changed()
    result = device_context.context_store.ingest(payload, principal.user_id)
    return _reply(device_context.ingest_response_shape(
        result.ok, result.reason, result.context_ref), result.status)


@router.get("/v1/device/context")
def get_device_context(request: Request, principal: Principal = CurrentPrincipal):
    """Only metadata about this owner's live grants; not transport/online state."""
    if not _same_expected_owner(request, principal):
        return _owner_changed()
    return _reply(device_context.context_store.status(principal.user_id))


@router.delete("/v1/device/context")
def delete_device_context(request: Request, device_id: str | None = None,
                          principal: Principal = CurrentPrincipal):
    """Revoke this owner's exact opaque ID or all own grants.

    New callers send X-Fenver-Device-Id, not a URL query. The legacy query
    remains compatible but a generic HTTP access log may record that opaque
    ID. A duplicate or mixed selector must never degrade into revoke-all.
    """
    if not _same_expected_owner(request, principal):
        return _owner_changed()
    header_ids = request.headers.getlist("x-fenver-device-id")
    query_ids = request.query_params.getlist("device_id")
    if len(header_ids) > 1 or len(query_ids) > 1 or (header_ids and query_ids):
        return _refused("设备标识选择不明确", 422)
    selected = header_ids[0] if header_ids else device_id
    if selected is not None and not device_context._valid_device_id(selected):
        return _refused("设备标识格式无效", 422)
    return _reply({"ok": True, "revoked": device_context.context_store.revoke(
        principal.user_id, selected)})
