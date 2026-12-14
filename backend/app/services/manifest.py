"""货物舱单领域服务：核对通过前同一艘船的作业计划不能下达，退回要写明退回原因。"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService, as_float, reject, text_of
from app.store import store

# 单票舱单允许申报的最大重量（吨），超出要拆票申报。
MAX_MANIFEST_WEIGHT = 20000.0


class ManifestService(BaseModuleService):
    MODULE = "manifest"
    ENTITY = "舱单"
    LIST_FIELDS = ["舱单编号", "船舶编号", "货物品名", "货物重量", "申报人", "备注"]
    DETAIL_FIELDS = ["核对人", "退回原因"]
    REQUIRED_FIELDS = ["舱单编号", "船舶编号", "货物品名", "货物重量", "申报人"]
    NUMERIC_FIELDS = ["货物重量"]
    STATUS_ORDER = ["待申报", "已申报", "已核对", "已退回"]
    ACTION_RULES = {"提交申报": "已申报", "完成核对": "已核对", "退回舱单": "已退回"}
    TRANSITIONS = {"提交申报": ["待申报", "已退回"], "完成核对": ["已申报"], "退回舱单": ["已申报"]}
    NEGATIVE_ACTIONS = ["退回舱单"]
    CLOSED_STATUSES = ["已核对"]
    LINKS = [
        {"label": "申报船舶", "module": "vessel", "field": "船舶编号"},
        {"label": "引用该舱单的追溯", "module": "trace", "field": "舱单编号"},
    ]

    def validate(self, values: dict[str, Any]) -> list[str]:
        errors = super().validate(values)
        weight = as_float(values.get("货物重量"), -1)
        if weight <= 0:
            errors.append("货物重量必须大于 0")
        elif weight > MAX_MANIFEST_WEIGHT:
            errors.append(f"单票货物重量不能超过 {MAX_MANIFEST_WEIGHT} 吨，请拆票申报")
        if store.find_by(self.MODULE, "舱单编号", str(values.get("舱单编号") or "").strip()):
            errors.append("舱单编号已经登记过")
        if store.find_by("vessel", "船舶编号", str(values.get("船舶编号") or "").strip()) is None:
            errors.append("船舶编号必须指向已登记的船舶")
        return errors

    def vessel_manifests(self, vessel_code: str) -> list[dict[str, Any]]:
        return store.where("manifest", 船舶编号=vessel_code)

    def apply(self, entry, action, operator, values, snapshot) -> None:
        code = text_of(entry, "舱单编号")
        vessel_code = text_of(entry, "船舶编号")
        vessel = store.find_by("vessel", "船舶编号", vessel_code)
        if vessel is None:
            reject(f"舱单 {code} 的船舶 {vessel_code} 不在台账里")
        if action == "提交申报":
            if vessel["status"] == "已离泊":
                reject(f"船舶 {vessel_code} 已经离泊，不能再补报舱单 {code}")
            if not operator and not text_of(entry, "申报人"):
                reject(f"舱单 {code} 提交申报时必须写明申报人")
            entry["退回原因"] = ""
        elif action == "完成核对":
            if not operator:
                reject(f"舱单 {code} 完成核对时必须写明核对人")
            if operator == text_of(entry, "申报人"):
                reject(f"舱单 {code} 的申报人与核对人不能是同一个人")
            entry["核对人"] = operator
            entry["退回原因"] = ""
        elif action == "退回舱单":
            reason = str(values.get("退回原因") or "").strip()
            if not reason:
                reject(f"舱单 {code} 退回时必须写明退回原因")
            entry["退回原因"] = reason
            entry["核对人"] = ""

    def after(self, entry, action, operator, snapshot) -> None:
        if action != "完成核对":
            return
        vessel = store.find_by("vessel", "船舶编号", text_of(entry, "船舶编号"))
        if vessel is None:
            return
        outstanding = [row for row in self.vessel_manifests(text_of(entry, "船舶编号"))
                       if row["status"] in ("待申报", "已申报", "已退回")]
        vessel["舱单待核对"] = len(outstanding)

    def after_create(self, entry, snapshot) -> None:
        entry.setdefault("核对人", "")
        entry.setdefault("退回原因", "")

    def related(self, entry) -> list[dict[str, Any]]:
        result: list[dict[str, Any]] = []
        vessel = store.find_by("vessel", "船舶编号", text_of(entry, "船舶编号"))
        if vessel is not None:
            result.append({
                "module": "vessel",
                "label": f"申报船舶 {vessel['船舶编号']}",
                "id": vessel["id"],
                "status": vessel["status"],
                "summary": f"{vessel.get('船名')}，{vessel.get('船型')}",
            })
        for row in store.where("trace", 舱单编号=text_of(entry, "舱单编号")):
            result.append({
                "module": "trace",
                "label": f"追溯记录 {row['追溯编号']}",
                "id": row["id"],
                "status": row["status"],
                "summary": row.get("追溯摘要") or "尚未生成摘要",
            })
        return result
