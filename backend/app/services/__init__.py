"""领域服务注册表：通用资源路由按模块 key 分派到独立业务服务。"""
from __future__ import annotations

from app.services.base import BaseModuleService
from app.services.vessel import VesselService
from app.services.berth import BerthService
from app.services.apply import ApplyService
from app.services.crane import CraneService
from app.services.task import TaskService
from app.services.manifest import ManifestService
from app.services.tally import TallyService
from app.services.handover import HandoverService
from app.services.leave import LeaveService
from app.services.tug import TugService
from app.services.pilot import PilotService
from app.services.yard import YardService
from app.services.gate import GateService
from app.services.incident import IncidentService
from app.services.shift import ShiftService
from app.services.report import ReportService
from app.services.audit import AuditService
from app.services.fee import FeeService
from app.services.plan import PlanService
from app.services.trace import TraceService

SERVICES: dict[str, BaseModuleService] = {
    "vessel": VesselService(),
    "berth": BerthService(),
    "apply": ApplyService(),
    "crane": CraneService(),
    "task": TaskService(),
    "manifest": ManifestService(),
    "tally": TallyService(),
    "handover": HandoverService(),
    "leave": LeaveService(),
    "tug": TugService(),
    "pilot": PilotService(),
    "yard": YardService(),
    "gate": GateService(),
    "incident": IncidentService(),
    "shift": ShiftService(),
    "report": ReportService(),
    "audit": AuditService(),
    "fee": FeeService(),
    "plan": PlanService(),
    "trace": TraceService(),
}


def service_for(module: str) -> BaseModuleService | None:
    return SERVICES.get(module)
