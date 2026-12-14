"""班次交接领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class ShiftService(BaseModuleService):
    MODULE = "shift"
    ENTITY = "班次交接单"
    OPERATION_TERM = "提交交接"
    ACTION_HOLD = None
    LIST_FIELDS = ["交接单号", "班次名称", "交班人", "接班人", "遗留事项", "备注"]
    REQUIRED_FIELDS = ["交接单号", "班次名称", "交班人"]
    STATUS_ORDER = ["待交接", "已交接", "已确认", "已撤回"]
    ACTION_RULES = {"提交交接": "已交接", "确认接班": "已确认", "撤回交接": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回交接"]
