"""泊位台账领域服务：占用要核对岸线与水深，维护和停用都要先腾空挂在这个泊位上的岸桥。"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService, as_float, reject, text_of
from app.services.vessel import required_draft
from app.store import store

# 一个泊位同时最多开两台岸桥，超出就要先停用一台。
MAX_ACTIVE_CRANES = 2


class BerthService(BaseModuleService):
    MODULE = "berth"
    ENTITY = "泊位"
    LIST_FIELDS = ["泊位编号", "泊位名称", "岸线长度", "水深", "负责人", "备注"]
    DETAIL_FIELDS = ["占用船舶", "占用申请"]
    REQUIRED_FIELDS = ["泊位编号", "泊位名称", "岸线长度", "水深"]
    NUMERIC_FIELDS = ["岸线长度", "水深"]
    STATUS_ORDER = ["空闲", "已占用", "维护中", "已停用"]
    ACTION_RULES = {"占用泊位": "已占用", "转入维护": "维护中", "停用泊位": "已停用"}
    TRANSITIONS = {"占用泊位": ["空闲"], "转入维护": ["空闲"], "停用泊位": ["空闲", "维护中"]}
    NEGATIVE_ACTIONS = ["转入维护"]
    CLOSED_STATUSES = ["已停用"]
    LINKS = [
        {"label": "占用船舶", "module": "vessel", "field": "船舶编号"},
        {"label": "占用申请", "module": "apply", "field": "申请单号"},
        {"label": "所属岸桥", "module": "crane", "field": "所属泊位"},
    ]

    def validate(self, values: dict[str, Any]) -> list[str]:
        errors = super().validate(values)
        if as_float(values.get("岸线长度"), -1) <= 0:
            errors.append("岸线长度必须大于 0")
        if as_float(values.get("水深"), -1) <= 0:
            errors.append("水深必须大于 0")
        if store.find_by(self.MODULE, "泊位编号", str(values.get("泊位编号") or "").strip()):
            errors.append("泊位编号已经登记过")
        return errors

    def active_cranes(self, berth_code: str) -> list[dict[str, Any]]:
        return [row for row in store.where("crane", 所属泊位=berth_code)
                if row["status"] == "作业中"]

    def apply(self, entry, action, operator, values, snapshot) -> None:
        code = text_of(entry, "泊位编号")
        if action == "占用泊位":
            vessel_code = str(values.get("船舶编号") or "").strip()
            vessel = store.find_by("vessel", "船舶编号", vessel_code)
            if vessel is None:
                reject(f"占用泊位 {code} 时必须给出已登记的船舶编号")
            if vessel["status"] != "待靠泊":
                reject(f"船舶 {vessel_code} 当前是「{vessel['status']}」，只有待靠泊的船才能占用泊位")
            if as_float(entry.get("岸线长度")) < as_float(vessel.get("船长米")):
                reject(
                    f"泊位 {code} 的岸线长度 {entry.get('岸线长度')} 米容不下"
                    f"船长 {vessel.get('船长米')} 米的船舶 {vessel_code}"
                )
            need = required_draft(text_of(vessel, "船型"))
            if as_float(entry.get("水深")) < need:
                reject(f"泊位 {code} 的水深 {entry.get('水深')} 米低于{text_of(vessel, '船型')}所需的 {need} 米")
            entry["占用船舶"] = vessel_code
            entry["占用申请"] = str(values.get("申请单号") or "").strip()
        elif action == "转入维护":
            if text_of(entry, "占用船舶"):
                reject(f"泊位 {code} 仍被船舶 {entry['占用船舶']} 占用，不能转入维护")
            busy = self.active_cranes(code)
            if busy:
                reject(f"泊位 {code} 还有作业中的岸桥 {busy[0]['岸桥编号']}，先停用岸桥")
        elif action == "停用泊位":
            if text_of(entry, "占用船舶"):
                reject(f"泊位 {code} 仍被船舶 {entry['占用船舶']} 占用，不能停用")
            busy = self.active_cranes(code)
            if busy:
                reject(f"泊位 {code} 还有作业中的岸桥 {busy[0]['岸桥编号']}，先停用岸桥")
            reason = str(values.get("停用原因") or values.get("备注") or "").strip()
            if not reason:
                reject(f"泊位 {code} 停用时必须写明原因")
            entry["备注"] = reason

    def after(self, entry, action, operator, snapshot) -> None:
        if action != "占用泊位":
            return
        vessel = store.find_by("vessel", "船舶编号", text_of(entry, "占用船舶"))
        if vessel is not None:
            vessel["申请泊位"] = text_of(entry, "泊位编号")

    def after_create(self, entry, snapshot) -> None:
        for field in self.DETAIL_FIELDS:
            entry.setdefault(field, "")

    def related(self, entry) -> list[dict[str, Any]]:
        code = text_of(entry, "泊位编号")
        result: list[dict[str, Any]] = []
        vessel = store.find_by("vessel", "船舶编号", text_of(entry, "占用船舶"))
        if vessel is not None:
            result.append({
                "module": "vessel",
                "label": f"占用船舶 {vessel['船舶编号']}",
                "id": vessel["id"],
                "status": vessel["status"],
                "summary": f"{vessel.get('船名')}，船长 {vessel.get('船长米')} 米",
            })
        for row in store.where("crane", 所属泊位=code):
            result.append({
                "module": "crane",
                "label": f"岸桥 {row['岸桥编号']}",
                "id": row["id"],
                "status": row["status"],
                "summary": f"额定起重量 {row.get('额定起重量')} 吨",
            })
        for row in store.where("apply", 申请泊位=code):
            result.append({
                "module": "apply",
                "label": f"靠泊申请 {row['申请单号']}",
                "id": row["id"],
                "status": row["status"],
                "summary": f"申请船舶 {row.get('船舶编号')}",
            })
        return result
