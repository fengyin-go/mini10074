"""作业报告领域服务：提交要求该船已有装卸任务，审核人不能与编制人相同，审核通过会留下审计记录。"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService, reject, text_of
from app.store import store


class ReportService(BaseModuleService):
    MODULE = "report"
    ENTITY = "报告"
    LIST_FIELDS = ["报告编号", "船舶编号", "报告类型", "编制人", "审核人", "备注"]
    DETAIL_FIELDS = ["提交时间", "退回原因"]
    REQUIRED_FIELDS = ["报告编号", "船舶编号", "报告类型", "编制人"]
    NUMERIC_FIELDS: list[str] = []
    STATUS_ORDER = ["草稿", "已提交", "已审核", "已退回"]
    ACTION_RULES = {"提交报告": "已提交", "审核通过": "已审核", "退回报告": "已退回"}
    TRANSITIONS = {"提交报告": ["草稿", "已退回"], "审核通过": ["已提交"], "退回报告": ["已提交"]}
    NEGATIVE_ACTIONS = ["退回报告"]
    CLOSED_STATUSES = ["已审核"]
    LINKS = [
        {"label": "报告船舶", "module": "vessel", "field": "船舶编号"},
        {"label": "审核留档", "module": "audit", "field": "来源单号"},
    ]

    def validate(self, values: dict[str, Any]) -> list[str]:
        errors = super().validate(values)
        if store.find_by(self.MODULE, "报告编号", str(values.get("报告编号") or "").strip()):
            errors.append("报告编号已经登记过")
        if store.find_by("vessel", "船舶编号", str(values.get("船舶编号") or "").strip()) is None:
            errors.append("船舶编号必须指向已登记的船舶")
        return errors

    def apply(self, entry, action, operator, values, snapshot) -> None:
        code = text_of(entry, "报告编号")
        vessel_code = text_of(entry, "船舶编号")
        vessel = store.find_by("vessel", "船舶编号", vessel_code)
        if vessel is None:
            reject(f"报告 {code} 的船舶 {vessel_code} 不在台账里")
        if action == "提交报告":
            tasks = store.where("task", 船舶编号=vessel_code)
            if not tasks:
                reject(f"船舶 {vessel_code} 还没有任何装卸任务，不能提交作业报告 {code}")
            if vessel["status"] == "待靠泊":
                reject(f"船舶 {vessel_code} 还没有靠泊，不能提交作业报告 {code}")
            entry["提交时间"] = str(values.get("提交时间") or "").strip() or "2026-09-18T18:00"
            entry["退回原因"] = ""
        elif action == "审核通过":
            if not operator:
                reject(f"报告 {code} 审核通过时必须写明审核人")
            if operator == text_of(entry, "编制人"):
                reject(f"报告 {code} 的编制人与审核人不能是同一个人")
            entry["审核人"] = operator
            entry["退回原因"] = ""
        elif action == "退回报告":
            reason = str(values.get("退回原因") or "").strip()
            if not reason:
                reject(f"报告 {code} 退回时必须写明退回原因")
            entry["退回原因"] = reason
            entry["审核人"] = ""

    def after(self, entry, action, operator, snapshot) -> None:
        if action != "审核通过":
            return
        code = text_of(entry, "报告编号")
        store.append("audit", {
            "status": "待归档",
            "pending": True,
            "abnormal": False,
            "version": 1,
            "审计编号": f"AUDI-{store.next_id('audit'):04d}",
            "操作对象": "作业报告",
            "操作类型": "审核通过",
            "操作人": operator or text_of(entry, "审核人"),
            "操作时间": text_of(entry, "提交时间")[:10] or "2026-09-18",
            "备注": f"报告 {code} 审核通过",
            "归档人": "",
            "来源单号": code,
        })

    def after_create(self, entry, snapshot) -> None:
        entry.setdefault("提交时间", "")
        entry.setdefault("退回原因", "")

    def related(self, entry) -> list[dict[str, Any]]:
        result: list[dict[str, Any]] = []
        vessel = store.find_by("vessel", "船舶编号", text_of(entry, "船舶编号"))
        if vessel is not None:
            result.append({
                "module": "vessel",
                "label": f"报告船舶 {vessel['船舶编号']}",
                "id": vessel["id"],
                "status": vessel["status"],
                "summary": f"{vessel.get('船名')}，靠泊 {vessel.get('靠泊泊位') or '已释放'}",
            })
        for row in store.where("audit", 来源单号=text_of(entry, "报告编号")):
            result.append({
                "module": "audit",
                "label": f"审计记录 {row['审计编号']}",
                "id": row["id"],
                "status": row["status"],
                "summary": f"{row.get('操作类型')}，{row.get('操作时间')}",
            })
        return result
