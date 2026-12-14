"""离泊确认领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class LeaveService(BaseModuleService):
    MODULE = "leave"
    ENTITY = "离泊单"
    OPERATION_TERM = "确认离泊"
    ACTION_HOLD = None
    LIST_FIELDS = ["离泊单号", "船舶编号", "离泊时间", "确认人", "备注"]
    REQUIRED_FIELDS = ["离泊单号", "船舶编号", "离泊时间"]
    STATUS_ORDER = ["待确认", "已确认", "已撤回"]
    ACTION_RULES = {"确认离泊": "已确认", "撤回离泊": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回离泊"]
