"""引航安排领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class PilotService(BaseModuleService):
    MODULE = "pilot"
    ENTITY = "引航单"
    OPERATION_TERM = "安排引航"
    ACTION_HOLD = None
    LIST_FIELDS = ["引航单号", "船舶编号", "引航员", "引航时间", "备注"]
    REQUIRED_FIELDS = ["引航单号", "船舶编号", "引航员"]
    STATUS_ORDER = ["待安排", "已安排", "已完成", "已取消"]
    ACTION_RULES = {"安排引航": "已安排", "完成引航": "已完成", "取消引航": "已取消"}
    NEGATIVE_ACTIONS = []
