"""闸口放行领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class GateService(BaseModuleService):
    MODULE = "gate"
    ENTITY = "闸口记录"
    OPERATION_TERM = "确认放行"
    ACTION_HOLD = None
    LIST_FIELDS = ["放行编号", "车辆车牌", "进出方向", "放行时间", "放行人", "备注"]
    REQUIRED_FIELDS = ["放行编号", "车辆车牌", "进出方向"]
    STATUS_ORDER = ["待放行", "已放行", "已拦截", "已撤销"]
    ACTION_RULES = {"确认放行": "已放行", "拦截车辆": "已拦截", "撤销放行": "已撤销"}
    NEGATIVE_ACTIONS = ["撤销放行"]
