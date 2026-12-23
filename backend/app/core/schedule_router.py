"""Owner-scoped day-plan HTTP boundary.

The composition root provides the existing schedule implementation. This
module registers only the two HTTP endpoints and their request models; it does
not own a second schedule store, clock, identity policy or validation rules.
"""
from types import ModuleType
from typing import Callable, List, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.core import schedule
from app.core.authz import CurrentPrincipal, Principal
from app.core.pathmask import hide_paths


class ScheduleItem(BaseModel):
    text: str
    at: Optional[str] = None            # 24 小时的 HH:MM，或干脆不填
    done: bool = False


class ScheduleRequest(BaseModel):
    day: Optional[str] = None           # 空 = 服务端本地日期的今天
    # 与 schedule.set_plan 的落盘上限同一个数：模型层先拒，存储层仍是最后一道闸
    # （工具那条路不经过这个模型）。
    items: List[ScheduleItem] = Field(default_factory=list,
                                      max_length=schedule.MAX_ITEMS_PER_DAY)


class ScheduleRoutes:
    def __init__(self, get_schedule: Callable[[], ModuleType]):
        self._get_schedule = get_schedule
        self.router = APIRouter()
        self.router.add_api_route("/v1/schedule", self.get_schedule, methods=["GET"])
        self.router.add_api_route("/v1/schedule", self.put_schedule, methods=["PUT"])

    # 归属人一律从凭据里取得，客户端没有传 user_id 的入口。
    def get_schedule(self, day: Optional[str] = None, principal: Principal = CurrentPrincipal):
        """这一天的清单，外加这个人有过安排的那些天（给日期选择器用）。

        坏日期回 400，不回"一份空清单"：后者与"那天确实没安排"长得一模一样，界面会把
        一句问错了的话渲染成一句真话。
        """
        schedule = self._get_schedule()
        try:
            target = schedule.normalize_day(day)
            return {"day": target,
                    "items": schedule.plan(principal.user_id, target),
                    "days": schedule.days_for(principal.user_id)}
        except schedule.ScheduleError as e:
            raise HTTPException(status_code=400, detail=hide_paths(str(e)))


    def put_schedule(self, req: ScheduleRequest, principal: Principal = CurrentPrincipal):
        """整天一次替换（幂等）。为什么不是逐条增删，写在 schedule.set_plan 的注释里。"""
        schedule = self._get_schedule()
        try:
            target = schedule.normalize_day(req.day)
            rows = schedule.set_plan(principal.user_id,
                                     [item.model_dump() for item in req.items], day=target)
        except schedule.ScheduleError as e:
            raise HTTPException(status_code=400, detail=hide_paths(str(e)))
        return {"day": target, "items": rows, "count": len(rows)}
