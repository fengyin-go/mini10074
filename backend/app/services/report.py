"""作业报告领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class ReportService(BaseModuleService):
    MODULE = "report"
    ENTITY = "报告"
    OPERATION_TERM = "提交报告"
    ACTION_HOLD = None
    LIST_FIELDS = ["报告编号", "船舶编号", "报告类型", "编制人", "审核人", "备注"]
    REQUIRED_FIELDS = ["报告编号", "船舶编号", "报告类型"]
    STATUS_ORDER = ["草稿", "已提交", "已审核", "已退回"]
    ACTION_RULES = {"提交报告": "已提交", "审核通过": "已审核", "退回报告": "已退回"}
    NEGATIVE_ACTIONS = []
