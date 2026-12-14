"""泊位台账领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class BerthService(BaseModuleService):
    MODULE = "berth"
    ENTITY = "泊位"
    OPERATION_TERM = "占用泊位"
    ACTION_HOLD = None
    LIST_FIELDS = ["泊位编号", "泊位名称", "岸线长度", "水深", "负责人", "备注"]
    REQUIRED_FIELDS = ["泊位编号", "泊位名称", "岸线长度"]
    STATUS_ORDER = ["空闲", "已占用", "维护中", "已停用"]
    ACTION_RULES = {"占用泊位": "已占用", "转入维护": "维护中", "停用泊位": "已停用"}
    NEGATIVE_ACTIONS = ["停用泊位"]
