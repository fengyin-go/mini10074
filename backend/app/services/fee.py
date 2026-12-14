"""费用结算领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class FeeService(BaseModuleService):
    MODULE = "fee"
    ENTITY = "结算单"
    OPERATION_TERM = "开始结算"
    ACTION_HOLD = None
    LIST_FIELDS = ["结算单号", "船舶编号", "费用项目", "结算金额", "结算人", "备注"]
    REQUIRED_FIELDS = ["结算单号", "船舶编号", "费用项目"]
    STATUS_ORDER = ["待结算", "结算中", "已结算", "已作废"]
    ACTION_RULES = {"开始结算": "结算中", "完成结算": "已结算", "作废结算": "已作废"}
    NEGATIVE_ACTIONS = ["作废结算"]
