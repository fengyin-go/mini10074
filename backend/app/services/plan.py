"""作业计划领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class PlanService(BaseModuleService):
    MODULE = "plan"
    ENTITY = "作业计划"
    OPERATION_TERM = "下达计划"
    ACTION_HOLD = None
    LIST_FIELDS = ["计划编号", "船舶编号", "计划箱量", "计划开始时间", "责任人", "备注"]
    REQUIRED_FIELDS = ["计划编号", "船舶编号", "计划箱量"]
    STATUS_ORDER = ["草稿", "已下达", "执行中", "已完结"]
    ACTION_RULES = {"下达计划": "已下达", "转入执行": "执行中", "完结计划": "已完结"}
    NEGATIVE_ACTIONS = []
