"""异常上报领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class IncidentService(BaseModuleService):
    MODULE = "incident"
    ENTITY = "异常单"
    OPERATION_TERM = "接手处理"
    ACTION_HOLD = None
    LIST_FIELDS = ["异常单号", "任务编号", "异常类型", "影响范围", "上报人", "备注"]
    REQUIRED_FIELDS = ["异常单号", "任务编号", "异常类型"]
    STATUS_ORDER = ["待处理", "处理中", "已闭环", "已升级"]
    ACTION_RULES = {"接手处理": "处理中", "闭环异常": "已闭环", "升级异常": "已升级"}
    NEGATIVE_ACTIONS = []
