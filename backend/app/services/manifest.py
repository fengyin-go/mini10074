"""货物舱单领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class ManifestService(BaseModuleService):
    MODULE = "manifest"
    ENTITY = "舱单"
    OPERATION_TERM = "提交申报"
    ACTION_HOLD = None
    LIST_FIELDS = ["舱单编号", "船舶编号", "货物品名", "货物重量", "申报人", "备注"]
    REQUIRED_FIELDS = ["舱单编号", "船舶编号", "货物品名"]
    STATUS_ORDER = ["待申报", "已申报", "已核对", "已退回"]
    ACTION_RULES = {"提交申报": "已申报", "完成核对": "已核对", "退回舱单": "已退回"}
    NEGATIVE_ACTIONS = []
