"""靠泊申请领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class ApplyService(BaseModuleService):
    MODULE = "apply"
    ENTITY = "靠泊申请"
    OPERATION_TERM = "批准申请"
    ACTION_HOLD = None
    LIST_FIELDS = ["申请单号", "船舶编号", "申请泊位", "计划靠泊时间", "申请人", "备注"]
    REQUIRED_FIELDS = ["申请单号", "船舶编号", "申请泊位"]
    STATUS_ORDER = ["待审核", "已批准", "已拒绝", "已撤销"]
    ACTION_RULES = {"批准申请": "已批准", "拒绝申请": "已拒绝", "撤销申请": "已撤销"}
    NEGATIVE_ACTIONS = ["拒绝申请", "撤销申请"]
