"""费用结算领域服务：开始结算按已完工任务的完工箱量重算计费箱量与金额下限。"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService, as_float, reject, text_of
from app.store import store

# 每个费用项目对应的计费口径：按箱量的每箱单价，以及按船长的每米单价。
RATE_BY_ITEM = {
    "装卸费": {"per_box": 180.0, "per_meter": 0.0},
    "靠泊费": {"per_box": 0.0, "per_meter": 120.0},
    "岸桥使用费": {"per_box": 60.0, "per_meter": 0.0},
    "引航费": {"per_box": 0.0, "per_meter": 40.0},
}


class FeeService(BaseModuleService):
    MODULE = "fee"
    ENTITY = "结算单"
    LIST_FIELDS = ["结算单号", "船舶编号", "费用项目", "结算金额", "结算人", "备注"]
    DETAIL_FIELDS = ["计费箱量", "完成时间", "作废原因"]
    REQUIRED_FIELDS = ["结算单号", "船舶编号", "费用项目"]
    NUMERIC_FIELDS = ["结算金额"]
    STATUS_ORDER = ["待结算", "结算中", "已结算", "已作废"]
    ACTION_RULES = {"开始结算": "结算中", "完成结算": "已结算", "作废结算": "已作废"}
    TRANSITIONS = {"开始结算": ["待结算"], "完成结算": ["结算中"], "作废结算": ["待结算", "结算中"]}
    NEGATIVE_ACTIONS = ["作废结算"]
    CLOSED_STATUSES = ["已结算", "已作废"]
    LINKS = [
        {"label": "结算船舶", "module": "vessel", "field": "船舶编号"},
        {"label": "计费依据任务", "module": "task", "field": "船舶编号"},
    ]

    def validate(self, values: dict[str, Any]) -> list[str]:
        errors = super().validate(values)
        if store.find_by(self.MODULE, "结算单号", str(values.get("结算单号") or "").strip()):
            errors.append("结算单号已经登记过")
        if store.find_by("vessel", "船舶编号", str(values.get("船舶编号") or "").strip()) is None:
            errors.append("船舶编号必须指向已登记的船舶")
        if str(values.get("费用项目") or "").strip() not in RATE_BY_ITEM:
            errors.append("费用项目必须是装卸费、靠泊费、岸桥使用费或引航费之一")
        return errors

    def billable_boxes(self, vessel_code: str) -> float:
        return sum(as_float(row.get("完工箱量")) for row in store.where("task", 船舶编号=vessel_code)
                   if row["status"] == "已完工")

    def minimum_amount(self, item: str, vessel: dict[str, Any], boxes: float) -> float:
        rate = RATE_BY_ITEM[item]
        return boxes * rate["per_box"] + as_float(vessel.get("船长米")) * rate["per_meter"]

    def apply(self, entry, action, operator, values, snapshot) -> None:
        code = text_of(entry, "结算单号")
        vessel_code = text_of(entry, "船舶编号")
        vessel = store.find_by("vessel", "船舶编号", vessel_code)
        if vessel is None:
            reject(f"结算单 {code} 的船舶 {vessel_code} 不在台账里")
        if action == "开始结算":
            if vessel["status"] not in ("作业中", "已离泊"):
                reject(f"船舶 {vessel_code} 当前是「{vessel['status']}」，不能开始结算")
            item = text_of(entry, "费用项目")
            boxes = self.billable_boxes(vessel_code)
            floor = self.minimum_amount(item, vessel, boxes)
            amount = as_float(values.get("结算金额") or entry.get("结算金额"))
            if amount < floor:
                reject(
                    f"结算单 {code} 的{item}按完工箱量 {boxes}、船长 {vessel.get('船长米')} 米"
                    f"至少应收 {floor} 元，填写的 {amount} 元低于这个下限"
                )
            entry["计费箱量"] = boxes
            entry["结算金额"] = amount
            entry["作废原因"] = ""
        elif action == "完成结算":
            if not operator:
                reject(f"结算单 {code} 完成结算时必须写明结算人")
            if as_float(entry.get("结算金额")) <= 0:
                reject(f"结算单 {code} 的结算金额必须大于 0 才能完成")
            entry["结算人"] = operator
            entry["完成时间"] = str(values.get("完成时间") or "").strip() or "2026-09-19T11:00"
        elif action == "作废结算":
            reason = str(values.get("作废原因") or "").strip()
            if not reason:
                reject(f"结算单 {code} 作废时必须写明原因")
            entry["作废原因"] = reason

    def after(self, entry, action, operator, snapshot) -> None:
        if action != "完成结算":
            return
        vessel = store.find_by("vessel", "船舶编号", text_of(entry, "船舶编号"))
        if vessel is None:
            return
        settled = [row for row in store.where("fee", 船舶编号=text_of(entry, "船舶编号"))
                   if row["status"] == "已结算"]
        vessel["已结算金额"] = sum(as_float(row.get("结算金额")) for row in settled)

    def after_create(self, entry, snapshot) -> None:
        entry.setdefault("计费箱量", 0)
        entry.setdefault("完成时间", "")
        entry.setdefault("作废原因", "")

    def related(self, entry) -> list[dict[str, Any]]:
        result: list[dict[str, Any]] = []
        vessel = store.find_by("vessel", "船舶编号", text_of(entry, "船舶编号"))
        if vessel is not None:
            result.append({
                "module": "vessel",
                "label": f"结算船舶 {vessel['船舶编号']}",
                "id": vessel["id"],
                "status": vessel["status"],
                "summary": f"{vessel.get('船名')}，船长 {vessel.get('船长米')} 米",
            })
        for row in store.where("task", 船舶编号=text_of(entry, "船舶编号")):
            result.append({
                "module": "task",
                "label": f"计费依据任务 {row['任务编号']}",
                "id": row["id"],
                "status": row["status"],
                "summary": f"完工箱量 {row.get('完工箱量')}",
            })
        return result
