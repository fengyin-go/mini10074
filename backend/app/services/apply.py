"""靠泊申请领域服务：批准时同时锁泊位并派一张靠泊引航单，撤销只允许申请人本人撤回未审核的单。"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService, as_float, reject, text_of
from app.services.vessel import required_draft
from app.store import store


class ApplyService(BaseModuleService):
    MODULE = "apply"
    ENTITY = "靠泊申请"
    LIST_FIELDS = ["申请单号", "船舶编号", "申请泊位", "计划靠泊时间", "申请人", "备注"]
    DETAIL_FIELDS = ["批准时间", "拒绝原因", "锁定泊位", "派出的引航单"]
    REQUIRED_FIELDS = ["申请单号", "船舶编号", "申请泊位", "计划靠泊时间", "申请人"]
    NUMERIC_FIELDS: list[str] = []
    STATUS_ORDER = ["待审核", "已批准", "已拒绝", "已撤销"]
    ACTION_RULES = {"批准申请": "已批准", "拒绝申请": "已拒绝", "撤销申请": "已撤销"}
    TRANSITIONS = {"批准申请": ["待审核"], "拒绝申请": ["待审核"], "撤销申请": ["待审核"]}
    NEGATIVE_ACTIONS = ["拒绝申请", "撤销申请"]
    CLOSED_STATUSES = ["已拒绝", "已撤销"]
    LINKS = [
        {"label": "申请船舶", "module": "vessel", "field": "船舶编号"},
        {"label": "申请泊位", "module": "berth", "field": "泊位编号"},
        {"label": "派出的引航单", "module": "pilot", "field": "引航单号"},
    ]

    def validate(self, values: dict[str, Any]) -> list[str]:
        errors = super().validate(values)
        if store.find_by(self.MODULE, "申请单号", str(values.get("申请单号") or "").strip()):
            errors.append("申请单号已经登记过")
        if store.find_by("vessel", "船舶编号", str(values.get("船舶编号") or "").strip()) is None:
            errors.append("船舶编号必须指向已登记的船舶")
        if store.find_by("berth", "泊位编号", str(values.get("申请泊位") or "").strip()) is None:
            errors.append("申请泊位必须指向已登记的泊位")
        return errors

    def apply(self, entry, action, operator, values, snapshot) -> None:
        code = text_of(entry, "申请单号")
        vessel_code = text_of(entry, "船舶编号")
        berth_code = text_of(entry, "申请泊位")
        vessel = store.find_by("vessel", "船舶编号", vessel_code)
        berth = store.find_by("berth", "泊位编号", berth_code)
        if action == "批准申请":
            if vessel is None or berth is None:
                reject(f"申请单 {code} 的船舶或泊位已经不在台账里，不能批准")
            if vessel["status"] != "待靠泊":
                reject(f"船舶 {vessel_code} 当前是「{vessel['status']}」，只有待靠泊的船才能批准靠泊")
            if berth["status"] != "空闲":
                reject(f"泊位 {berth_code} 当前是「{berth['status']}」，不能批准到该泊位")
            if as_float(berth.get("岸线长度")) < as_float(vessel.get("船长米")):
                reject(
                    f"泊位 {berth_code} 的岸线长度 {berth.get('岸线长度')} 米容不下"
                    f"船长 {vessel.get('船长米')} 米的船舶 {vessel_code}"
                )
            need = required_draft(text_of(vessel, "船型"))
            if as_float(berth.get("水深")) < need:
                reject(f"泊位 {berth_code} 的水深 {berth.get('水深')} 米低于{text_of(vessel, '船型')}所需的 {need} 米")
            rivals = [row for row in store.where("apply", 申请泊位=berth_code)
                      if row["status"] in ("待审核", "已批准") and row["id"] != entry["id"]]
            if rivals:
                reject(f"泊位 {berth_code} 已经有申请单 {rivals[0]['申请单号']} 在占位，不能同时批准两张")
            entry["批准时间"] = str(values.get("批准时间") or "").strip() or text_of(entry, "计划靠泊时间")
        elif action == "拒绝申请":
            reason = str(values.get("拒绝原因") or "").strip()
            if not reason:
                reject(f"申请单 {code} 拒绝时必须写明原因")
            entry["拒绝原因"] = reason
        elif action == "撤销申请":
            applicant = text_of(entry, "申请人")
            if operator and operator != applicant:
                reject(f"申请单 {code} 由 {applicant} 提交，只有申请人本人能撤销")
            entry["拒绝原因"] = str(values.get("撤销原因") or "申请人主动撤销").strip()

    def after(self, entry, action, operator, snapshot) -> None:
        code = text_of(entry, "申请单号")
        berth_code = text_of(entry, "申请泊位")
        vessel_code = text_of(entry, "船舶编号")
        if action == "批准申请":
            berth = store.find_by("berth", "泊位编号", berth_code)
            berth["status"] = "已占用"
            berth["pending"] = True
            berth["占用船舶"] = vessel_code
            berth["占用申请"] = code
            vessel = store.find_by("vessel", "船舶编号", vessel_code)
            vessel["申请泊位"] = berth_code
            pilot = store.append("pilot", {
                "status": "待安排",
                "pending": True,
                "abnormal": False,
                "version": 1,
                "引航单号": f"PILO-{store.next_id('pilot'):04d}",
                "船舶编号": vessel_code,
                "引航员": "",
                "引航时间": text_of(entry, "计划靠泊时间"),
                "备注": f"由申请单 {code} 派出",
                "引航类型": "靠泊",
                "完成时间": "",
            })
            entry["锁定泊位"] = berth_code
            entry["派出的引航单"] = text_of(pilot, "引航单号")
        elif action == "拒绝申请":
            entry["锁定泊位"] = ""
            entry["派出的引航单"] = ""

    def after_create(self, entry, snapshot) -> None:
        for field in self.DETAIL_FIELDS:
            entry.setdefault(field, "")

    def related(self, entry) -> list[dict[str, Any]]:
        result: list[dict[str, Any]] = []
        vessel = store.find_by("vessel", "船舶编号", text_of(entry, "船舶编号"))
        if vessel is not None:
            result.append({
                "module": "vessel",
                "label": f"申请船舶 {vessel['船舶编号']}",
                "id": vessel["id"],
                "status": vessel["status"],
                "summary": f"{vessel.get('船名')}，船长 {vessel.get('船长米')} 米",
            })
        berth = store.find_by("berth", "泊位编号", text_of(entry, "申请泊位"))
        if berth is not None:
            result.append({
                "module": "berth",
                "label": f"申请泊位 {berth['泊位编号']}",
                "id": berth["id"],
                "status": berth["status"],
                "summary": f"岸线 {berth.get('岸线长度')} 米，水深 {berth.get('水深')} 米",
            })
        for row in store.where("pilot", 船舶编号=text_of(entry, "船舶编号")):
            result.append({
                "module": "pilot",
                "label": f"引航单 {row['引航单号']}",
                "id": row["id"],
                "status": row["status"],
                "summary": f"{row.get('引航类型')}，{row.get('引航时间')}",
            })
        return result
