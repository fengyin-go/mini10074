"""审计记录领域服务：归档要能按来源单号回查原单，作废只允许在归档之前。"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService, reject, text_of
from app.store import store

# 审计来源单号可能落在哪些模块的哪个编号字段上。
SOURCE_LOOKUP = (
    ("leave", "离泊单号"),
    ("report", "报告编号"),
    ("incident", "异常单号"),
    ("gate", "放行编号"),
    ("vessel", "船舶编号"),
    ("fee", "结算单号"),
)


class AuditService(BaseModuleService):
    MODULE = "audit"
    ENTITY = "审计记录"
    LIST_FIELDS = ["审计编号", "操作对象", "操作类型", "操作人", "操作时间", "备注"]
    DETAIL_FIELDS = ["归档人", "来源单号"]
    REQUIRED_FIELDS = ["审计编号", "操作对象", "操作类型", "操作人", "操作时间", "来源单号"]
    NUMERIC_FIELDS: list[str] = []
    STATUS_ORDER = ["待归档", "已归档", "已作废"]
    ACTION_RULES = {"归档记录": "已归档", "作废记录": "已作废"}
    TRANSITIONS = {"归档记录": ["待归档"], "作废记录": ["待归档"]}
    NEGATIVE_ACTIONS = ["作废记录"]
    CLOSED_STATUSES = ["已归档", "已作废"]
    LINKS = [
        {"label": "来源单据", "module": "leave", "field": "离泊单号"},
    ]

    def validate(self, values: dict[str, Any]) -> list[str]:
        errors = super().validate(values)
        if store.find_by(self.MODULE, "审计编号", str(values.get("审计编号") or "").strip()):
            errors.append("审计编号已经登记过")
        if self.source_entry(str(values.get("来源单号") or "").strip()) is None:
            errors.append("来源单号必须指向一张已经存在的业务单据")
        return errors

    def source_entry(self, source_code: str) -> dict[str, Any] | None:
        if not source_code:
            return None
        for module, field in SOURCE_LOOKUP:
            row = store.find_by(module, field, source_code)
            if row is not None:
                return {"module": module, "field": field, "row": row}
        return None

    def apply(self, entry, action, operator, values, snapshot) -> None:
        code = text_of(entry, "审计编号")
        source_code = text_of(entry, "来源单号")
        source = self.source_entry(source_code)
        if source is None:
            reject(f"审计记录 {code} 的来源单号 {source_code or '空'} 找不到对应的业务单据")
        if action == "归档记录":
            if not operator:
                reject(f"审计记录 {code} 归档时必须写明归档人")
            entry["归档人"] = operator
        elif action == "作废记录":
            reason = str(values.get("作废原因") or values.get("备注") or "").strip()
            if not reason:
                reject(f"审计记录 {code} 作废时必须写明原因")
            entry["备注"] = reason
            entry["归档人"] = ""

    def after(self, entry, action, operator, snapshot) -> None:
        if action != "归档记录":
            return
        source = self.source_entry(text_of(entry, "来源单号"))
        if source is None:
            return
        row = source["row"]
        row["留档记录"] = text_of(entry, "审计编号")
        row["version"] = int(row.get("version", 1)) + 1

    def after_create(self, entry, snapshot) -> None:
        entry.setdefault("归档人", "")
        entry.setdefault("来源单号", "")

    def related(self, entry) -> list[dict[str, Any]]:
        source = self.source_entry(text_of(entry, "来源单号"))
        if source is None:
            return []
        row = source["row"]
        return [{
            "module": source["module"],
            "label": f"来源单据 {text_of(entry, '来源单号')}",
            "id": row["id"],
            "status": row["status"],
            "summary": f"{text_of(entry, '操作对象')}，{text_of(entry, '操作类型')}",
        }]
