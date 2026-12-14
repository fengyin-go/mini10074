"""拖轮调度领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class TugService(BaseModuleService):
    MODULE = "tug"
    ENTITY = "拖轮"
    OPERATION_TERM = "派出拖轮"
    ACTION_HOLD = None
    LIST_FIELDS = ["拖轮编号", "拖轮名称", "功率", "所属公司", "责任人", "备注"]
    REQUIRED_FIELDS = ["拖轮编号", "拖轮名称", "功率"]
    STATUS_ORDER = ["待命", "已派出", "作业中", "已归队"]
    ACTION_RULES = {"派出拖轮": "已派出", "开始作业": "作业中", "确认归队": "已归队"}
    NEGATIVE_ACTIONS = []
