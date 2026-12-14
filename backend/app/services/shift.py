"""班次交接领域服务：接班人确认时把未闭环异常单的处理人整体转到自己名下。"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService, reject, text_of
from app.store import store

OPEN_INCIDENTS = ("待处理", "处理中", "已升级")


class ShiftService(BaseModuleService):
    MODULE = "shift"
    ENTITY = "班次交接单"
    LIST_FIELDS = ["交接单号", "班次名称", "交班人", "接班人", "遗留事项", "备注"]
    DETAIL_FIELDS = ["确认时间", "转移异常数"]
    REQUIRED_FIELDS = ["交接单号", "班次名称", "交班人", "接班人", "遗留事项"]
    NUMERIC_FIELDS = ["转移异常数"]
    STATUS_ORDER = ["待交接", "已交接", "已确认", "已撤回"]
    ACTION_RULES = {"提交交接": "已交接", "确认接班": "已确认", "撤回交接": "已撤回"}
    TRANSITIONS = {"提交交接": ["待交接", "已撤回"], "确认接班": ["已交接"], "撤回交接": ["已交接"]}
    NEGATIVE_ACTIONS = ["撤回交接"]
    CLOSED_STATUSES = ["已确认", "已撤回"]
    LINKS = [
        {"label": "遗留事项涉及的异常单", "module": "incident", "field": "异常单号"},
    ]

    def validate(self, values: dict[str, Any]) -> list[str]:
        errors = super().validate(values)
        if store.find_by(self.MODULE, "交接单号", str(values.get("交接单号") or "").strip()):
            errors.append("交接单号已经登记过")
        if str(values.get("交班人") or "").strip() == str(values.get("接班人") or "").strip():
            errors.append("交班人与接班人不能是同一个人")
        return errors

    def open_incidents(self) -> list[dict[str, Any]]:
        return [row for row in store.rows("incident") if row["status"] in OPEN_INCIDENTS]

    def apply(self, entry, action, operator, values, snapshot) -> None:
        code = text_of(entry, "交接单号")
        if action == "提交交接":
            if text_of(entry, "交班人") == text_of(entry, "接班人"):
                reject(f"班次交接单 {code} 的交班人与接班人不能是同一个人")
            leftover = text_of(entry, "遗留事项")
            if not leftover:
                reject(f"班次交接单 {code} 提交时必须写明遗留事项，没有遗留就写「无」")
            for token in leftover.split("、"):
                token = token.replace("未闭环", "").strip()
                if not token or token == "无":
                    continue
                if store.find_by("incident", "异常单号", token) is None:
                    reject(f"班次交接单 {code} 的遗留事项引用了不存在的异常单 {token}")
        elif action == "确认接班":
            if not operator:
                reject(f"班次交接单 {code} 确认接班时必须写明确认人")
            if operator != text_of(entry, "接班人"):
                reject(
                    f"班次交接单 {code} 的接班人是 {text_of(entry, '接班人')}，"
                    f"{operator} 不能替别人确认接班"
                )
            entry["确认时间"] = str(values.get("确认时间") or "").strip() or "2026-09-18T08:00"
        elif action == "撤回交接":
            reason = str(values.get("撤回原因") or values.get("备注") or "").strip()
            if not reason:
                reject(f"班次交接单 {code} 撤回时必须写明原因")
            entry["备注"] = reason
            entry["确认时间"] = ""

    def after(self, entry, action, operator, snapshot) -> None:
        if action != "确认接班":
            return
        moved = 0
        for incident in self.open_incidents():
            incident["处理人"] = operator
            incident["version"] = int(incident.get("version", 1)) + 1
            moved += 1
        entry["转移异常数"] = moved

    def after_create(self, entry, snapshot) -> None:
        entry.setdefault("确认时间", "")
        entry.setdefault("转移异常数", 0)

    def related(self, entry) -> list[dict[str, Any]]:
        result: list[dict[str, Any]] = []
        for token in text_of(entry, "遗留事项").split("、"):
            token = token.replace("未闭环", "").strip()
            if not token or token == "无":
                continue
            incident = store.find_by("incident", "异常单号", token)
            if incident is None:
                continue
            result.append({
                "module": "incident",
                "label": f"遗留异常单 {incident['异常单号']}",
                "id": incident["id"],
                "status": incident["status"],
                "summary": f"{incident.get('异常类型')}，处理人 {incident.get('处理人') or '待接手'}",
            })
        return result
