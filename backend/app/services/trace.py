"""作业追溯领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class TraceService(BaseModuleService):
    MODULE = "trace"
    ENTITY = "追溯记录"
    OPERATION_TERM = "生成追溯"
    ACTION_HOLD = None
    LIST_FIELDS = ["追溯编号", "任务编号", "舱单编号", "生成时间", "备注"]
    REQUIRED_FIELDS = ["追溯编号", "任务编号", "舱单编号"]
    STATUS_ORDER = ["待生成", "已生成", "已作废", "已冻结"]
    ACTION_RULES = {"生成追溯": "已生成", "作废追溯": "已作废", "冻结追溯": "已冻结"}
    NEGATIVE_ACTIONS = ["作废追溯"]
