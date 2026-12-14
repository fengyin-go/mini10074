"""船舶登记领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class VesselService(BaseModuleService):
    MODULE = "vessel"
    ENTITY = "船舶"
    OPERATION_TERM = "确认靠泊"
    ACTION_HOLD = None
    LIST_FIELDS = ["船舶编号", "船名", "船型", "船长米", "代理人", "备注"]
    REQUIRED_FIELDS = ["船舶编号", "船名", "船型"]
    STATUS_ORDER = ["待靠泊", "靠泊中", "作业中", "已离泊"]
    ACTION_RULES = {"确认靠泊": "靠泊中", "转入作业": "作业中", "办理离泊": "已离泊"}
    NEGATIVE_ACTIONS = []
