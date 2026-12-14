"""引航安排领域服务：同一引航员同一时点只能接一张引航单，完成后回写船舶的引航结论。"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService, reject, text_of
from app.store import store

# 引航单的两类用途，决定完成时船舶应当处于哪个阶段。
PILOT_TYPES = ("靠泊", "离泊")
VESSEL_STAGE = {"靠泊": ("待靠泊", "靠泊中"), "离泊": ("作业中",)}


class PilotService(BaseModuleService):
    MODULE = "pilot"
    ENTITY = "引航单"
    LIST_FIELDS = ["引航单号", "船舶编号", "引航员", "引航时间", "备注"]
    DETAIL_FIELDS = ["引航类型", "完成时间"]
    REQUIRED_FIELDS = ["引航单号", "船舶编号", "引航时间"]
    NUMERIC_FIELDS: list[str] = []
    STATUS_ORDER = ["待安排", "已安排", "已完成", "已取消"]
    ACTION_RULES = {"安排引航": "已安排", "完成引航": "已完成", "取消引航": "已取消"}
    TRANSITIONS = {"安排引航": ["待安排"], "完成引航": ["已安排"], "取消引航": ["待安排", "已安排"]}
    NEGATIVE_ACTIONS = ["取消引航"]
    CLOSED_STATUSES = ["已完成", "已取消"]
    LINKS = [
        {"label": "引航船舶", "module": "vessel", "field": "船舶编号"},
    ]

    def validate(self, values: dict[str, Any]) -> list[str]:
        errors = super().validate(values)
        if store.find_by(self.MODULE, "引航单号", str(values.get("引航单号") or "").strip()):
            errors.append("引航单号已经登记过")
        if store.find_by("vessel", "船舶编号", str(values.get("船舶编号") or "").strip()) is None:
            errors.append("船舶编号必须指向已登记的船舶")
        kind = str(values.get("引航类型") or "靠泊").strip()
        if kind not in PILOT_TYPES:
            errors.append("引航类型必须是靠泊或离泊")
        return errors

    def normalize(self, values: dict[str, Any]) -> dict[str, Any]:
        """引航类型不在列表列里，登记时也要原样带进单据。"""
        record = super().normalize(values)
        record["引航类型"] = str(values.get("引航类型") or "靠泊").strip()
        return record

    def apply(self, entry, action, operator, values, snapshot) -> None:
        code = text_of(entry, "引航单号")
        vessel_code = text_of(entry, "船舶编号")
        vessel = store.find_by("vessel", "船舶编号", vessel_code)
        if vessel is None:
            reject(f"引航单 {code} 的船舶 {vessel_code} 不在台账里")
        kind = text_of(entry, "引航类型") or "靠泊"
        if action == "安排引航":
            pilot_name = operator or text_of(entry, "引航员")
            if not pilot_name:
                reject(f"引航单 {code} 安排时必须写明引航员")
            clash = [row for row in store.where("pilot", 引航员=pilot_name)
                     if row["status"] == "已安排"
                     and text_of(row, "引航时间") == text_of(entry, "引航时间")
                     and row["id"] != entry["id"]]
            if clash:
                reject(
                    f"引航员 {pilot_name} 在 {text_of(entry, '引航时间')} 已经接了"
                    f"引航单 {clash[0]['引航单号']}，不能同时安排两张"
                )
            entry["引航员"] = pilot_name
            entry["引航类型"] = kind
        elif action == "完成引航":
            if not text_of(entry, "引航员"):
                reject(f"引航单 {code} 还没有安排引航员，不能完成")
            stages = VESSEL_STAGE.get(kind, ())
            if vessel["status"] not in stages:
                reject(
                    f"引航单 {code} 是{kind}引航，船舶 {vessel_code} 当前是「{vessel['status']}」，"
                    f"只有{'、'.join(stages)}时才能完成{kind}引航"
                )
            entry["完成时间"] = str(values.get("完成时间") or "").strip() or text_of(entry, "引航时间")
        elif action == "取消引航":
            reason = str(values.get("取消原因") or values.get("备注") or "").strip()
            if not reason:
                reject(f"引航单 {code} 取消时必须写明原因")
            entry["备注"] = reason

    def after(self, entry, action, operator, snapshot) -> None:
        if action != "完成引航":
            return
        vessel = store.find_by("vessel", "船舶编号", text_of(entry, "船舶编号"))
        if vessel is None:
            return
        if text_of(entry, "引航类型") == "靠泊":
            vessel["引航完成"] = text_of(entry, "引航单号")
        else:
            vessel["离泊引航单"] = text_of(entry, "引航单号")

    def after_create(self, entry, snapshot) -> None:
        entry.setdefault("引航类型", "靠泊")
        entry.setdefault("完成时间", "")

    def related(self, entry) -> list[dict[str, Any]]:
        vessel = store.find_by("vessel", "船舶编号", text_of(entry, "船舶编号"))
        if vessel is None:
            return []
        return [{
            "module": "vessel",
            "label": f"引航船舶 {vessel['船舶编号']}",
            "id": vessel["id"],
            "status": vessel["status"],
            "summary": f"{vessel.get('船名')}，靠泊 {vessel.get('靠泊泊位') or '未靠泊'}",
        }]
