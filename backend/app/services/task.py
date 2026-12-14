"""装卸任务领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class TaskService(BaseModuleService):
    MODULE = "task"
    ENTITY = "装卸任务"
    OPERATION_TERM = "开工"
    ACTION_HOLD = None
    LIST_FIELDS = ["任务编号", "船舶编号", "岸桥编号", "作业箱量", "负责人", "备注"]
    REQUIRED_FIELDS = ["任务编号", "船舶编号", "岸桥编号"]
    STATUS_ORDER = ["待开工", "作业中", "已完工", "已作废"]
    ACTION_RULES = {"开工": "作业中", "完工": "已完工", "作废任务": "已作废"}
    NEGATIVE_ACTIONS = ["作废任务"]
