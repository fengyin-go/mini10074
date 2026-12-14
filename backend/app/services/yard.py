"""堆场台账领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class YardService(BaseModuleService):
    MODULE = "yard"
    ENTITY = "堆场"
    OPERATION_TERM = "启用堆场"
    ACTION_HOLD = None
    LIST_FIELDS = ["堆场编号", "堆场名称", "容量箱位", "已用箱位", "责任人", "备注"]
    REQUIRED_FIELDS = ["堆场编号", "堆场名称", "容量箱位"]
    STATUS_ORDER = ["待启用", "使用中", "已满", "已停用"]
    ACTION_RULES = {"启用堆场": "使用中", "标记已满": "已满", "停用堆场": "已停用"}
    NEGATIVE_ACTIONS = ["停用堆场"]
