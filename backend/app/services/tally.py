"""理货记录领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class TallyService(BaseModuleService):
    MODULE = "tally"
    ENTITY = "理货记录"
    OPERATION_TERM = "登记理货"
    ACTION_HOLD = None
    LIST_FIELDS = ["理货编号", "任务编号", "理货数量", "理货人", "理货时间", "备注"]
    REQUIRED_FIELDS = ["理货编号", "任务编号", "理货数量"]
    STATUS_ORDER = ["待理货", "已理货", "有差异", "已复核"]
    ACTION_RULES = {"登记理货": "已理货", "标记差异": "有差异", "完成复核": "已复核"}
    NEGATIVE_ACTIONS = []
