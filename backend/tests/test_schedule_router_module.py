"""Day-plan HTTP route ownership and shared runtime binding."""
import inspect
from collections import Counter
from types import SimpleNamespace

from app import main
from app.core import schedule, schedule_router
from app.core.authz import current_principal


def test_schedule_routes_mounted_once_with_original_models_and_guards():
    expected = {"GET": "get_schedule", "PUT": "put_schedule"}
    routes = [(method, route) for route in main.app.routes
              if route.path == "/v1/schedule" for method in route.methods]
    assert Counter(method for method, _ in routes) == dict.fromkeys(expected, 1)
    for method, route in routes:
        name = expected[method]
        assert route.endpoint == getattr(main, name)
        assert route.name == name and route.status_code is None
        assert route.endpoint.__module__ == schedule_router.__name__
        assert not inspect.iscoroutinefunction(route.endpoint)
        assert any(dep.call is current_principal for dep in route.dependant.dependencies)
    assert main.ScheduleItem is schedule_router.ScheduleItem
    assert main.ScheduleRequest is schedule_router.ScheduleRequest


def test_day_plan_http_and_tool_service_remain_one_owner_scoped_store(
        client, enforced, isolated_schedule, monkeypatch):
    owner = enforced("日程模块属主")
    other = enforced("日程模块旁人")
    admin = {"Authorization": "Bearer boot-token"}
    uid = client.get("/v1/auth/me", headers=owner).json()["user_id"]
    day = "2026-12-12"
    # Replace the composition-root service binding after router mounting.
    # The wrapper delegates every operation to the original schedule service.
    seen = []

    def plan(user_id, target):
        seen.append(("read", user_id, target))
        return schedule.plan(user_id, target)

    def set_plan(user_id, items, *, day):
        seen.append(("write", user_id, day))
        return schedule.set_plan(user_id, items, day=day)

    monkeypatch.setattr(main, "schedule", SimpleNamespace(
        normalize_day=schedule.normalize_day, days_for=schedule.days_for,
        plan=plan, set_plan=set_plan, ScheduleError=schedule.ScheduleError))
    written = client.put("/v1/schedule", headers=owner, json={
        "day": day, "items": [{"text": "整理模块", "at": "09:00", "done": False}]})
    assert written.status_code == 200 and written.json()["count"] == 1
    assert schedule.plan(uid, day)[0]["text"] == "整理模块"
    schedule.add_item(uid, "工具添加的事项", day=day)
    read = client.get("/v1/schedule", headers=owner, params={"day": day})
    assert read.status_code == 200
    assert [item["text"] for item in read.json()["items"]] == [
        "整理模块", "工具添加的事项"]
    for visitor in (other, admin):
        response = client.get("/v1/schedule", headers=visitor, params={"day": day})
        assert response.status_code == 200
        assert response.json()["items"] == [] and response.json()["days"] == []
    assert seen[0] == ("write", uid, day)
    assert seen[1] == ("read", uid, day)
    assert all(row[1] != uid for row in seen[2:])


def test_schedule_read_and_write_errors_mask_path_from_runtime(
        client, enforced, isolated_schedule, monkeypatch):
    """The extracted routes must retain the former error redaction at real HTTP edges."""
    from app.core.pathmask import PATH_MASK
    owner = enforced("日程错误隐私")
    secret_path = "/home/synthetic-schedule-owner/private.json"

    def invalid_day(*args, **kwargs):
        raise schedule.ScheduleError(f"invalid day at {secret_path}")

    monkeypatch.setattr(schedule, "normalize_day", invalid_day)
    for result in (client.get("/v1/schedule", params={"day": "bad"}, headers=owner),
                   client.put("/v1/schedule", json={"day": "bad", "items": []}, headers=owner)):
        assert result.status_code == 400
        detail = result.json()["detail"]
        assert secret_path not in detail
        assert PATH_MASK in detail
        assert "invalid day" in detail
