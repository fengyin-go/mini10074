"""拖轮调度领域服务：派出要按船舶吃水核对拖轮功率，同一条船同一时间只接一艘拖轮。"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService, as_float, reject, text_of
from app.services.vessel import required_draft
from app.store import store

# 每米吃水需要的拖轮功率（千瓦），用来判断一艘拖轮够不够用。
POWER_PER_DRAFT_METER = 320.0


class TugService(BaseModuleService):
    MODULE = "tug"
    ENTITY = "拖轮"
    LIST_FIELDS = ["拖轮编号", "拖轮名称", "功率", "所属公司", "责任人", "备注"]
    DETAIL_FIELDS = ["服务船舶", "派出时间", "归队时间"]
    REQUIRED_FIELDS = ["拖轮编号", "拖轮名称", "功率", "所属公司", "责任人"]
    NUMERIC_FIELDS = ["功率"]
    STATUS_ORDER = ["待命", "已派出", "作业中", "已归队"]
    ACTION_RULES = {"派出拖轮": "已派出", "开始作业": "作业中", "确认归队": "已归队"}
    TRANSITIONS = {"派出拖轮": ["待命", "已归队"], "开始作业": ["已派出"], "确认归队": ["作业中"]}
    NEGATIVE_ACTIONS: list[str] = []
    CLOSED_STATUSES = ["已归队"]
    LINKS = [
        {"label": "服务船舶", "module": "vessel", "field": "船舶编号"},
    ]

    def validate(self, values: dict[str, Any]) -> list[str]:
        errors = super().validate(values)
        if as_float(values.get("功率"), -1) <= 0:
            errors.append("功率必须大于 0")
        if store.find_by(self.MODULE, "拖轮编号", str(values.get("拖轮编号") or "").strip()):
            errors.append("拖轮编号已经登记过")
        return errors

    def apply(self, entry, action, operator, values, snapshot) -> None:
        code = text_of(entry, "拖轮编号")
        if action == "派出拖轮":
            vessel_code = str(values.get("服务船舶") or "").strip()
            vessel = store.find_by("vessel", "船舶编号", vessel_code)
            if vessel is None:
                reject(f"拖轮 {code} 派出时必须指定已登记的船舶编号")
            if vessel["status"] not in ("待靠泊", "靠泊中", "作业中"):
                reject(f"船舶 {vessel_code} 当前是「{vessel['status']}」，不需要拖轮协助")
            need = required_draft(text_of(vessel, "船型")) * POWER_PER_DRAFT_METER
            if as_float(entry.get("功率")) < need:
                reject(
                    f"拖轮 {code} 的功率 {entry.get('功率')} 千瓦低于"
                    f"{text_of(vessel, '船型')}所需的 {need} 千瓦"
                )
            busy = [row for row in store.rows("tug")
                    if text_of(row, "服务船舶") == vessel_code
                    and row["status"] in ("已派出", "作业中")]
            if busy:
                reject(f"船舶 {vessel_code} 已经有拖轮 {busy[0]['拖轮编号']} 在服务，不能重复派出")
            entry["服务船舶"] = vessel_code
            entry["派出时间"] = str(values.get("派出时间") or "").strip() or "2026-09-17T06:00"
            entry["归队时间"] = ""
        elif action == "开始作业":
            if not text_of(entry, "服务船舶"):
                reject(f"拖轮 {code} 还没有服务船舶，不能开始作业")
        elif action == "确认归队":
            if not operator:
                reject(f"拖轮 {code} 确认归队时必须写明归队确认人")
            entry["归队时间"] = str(values.get("归队时间") or "").strip() or "2026-09-17T09:30"

    def after(self, entry, action, operator, snapshot) -> None:
        if action != "确认归队":
            return
        vessel_code = text_of(entry, "服务船舶")
        vessel = store.find_by("vessel", "船舶编号", vessel_code)
        if vessel is not None:
            vessel["最近拖轮"] = text_of(entry, "拖轮编号")
        entry["服务船舶"] = ""

    def after_create(self, entry, snapshot) -> None:
        entry.setdefault("服务船舶", "")
        entry.setdefault("派出时间", "")
        entry.setdefault("归队时间", "")

    def related(self, entry) -> list[dict[str, Any]]:
        vessel = store.find_by("vessel", "船舶编号", text_of(entry, "服务船舶"))
        if vessel is None:
            return []
        return [{
            "module": "vessel",
            "label": f"服务船舶 {vessel['船舶编号']}",
            "id": vessel["id"],
            "status": vessel["status"],
            "summary": f"{vessel.get('船名')}，{vessel.get('船型')}",
        }]
