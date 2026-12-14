"""岸桥台账领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class CraneService(BaseModuleService):
    MODULE = "crane"
    ENTITY = "岸桥"
    OPERATION_TERM = "启用岸桥"
    ACTION_HOLD = None
    LIST_FIELDS = ["岸桥编号", "岸桥型号", "所属泊位", "额定起重量", "责任人", "备注"]
    REQUIRED_FIELDS = ["岸桥编号", "岸桥型号", "所属泊位"]
    STATUS_ORDER = ["待启用", "作业中", "故障停机", "已停用"]
    ACTION_RULES = {"启用岸桥": "作业中", "标记故障": "故障停机", "停用岸桥": "已停用"}
    NEGATIVE_ACTIONS = ["停用岸桥"]
