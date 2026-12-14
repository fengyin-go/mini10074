"""异常上报领域服务：接手要抢在别人之前，升级会把异常单挂到指定班次的交接单上。"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService, reject, text_of
from app.store import store

# 异常升级后允许挂接的班次名称。
KNOWN_SHIFTS = ("夜班", "早班", "中班")


class IncidentService(BaseModuleService):
    MODULE = "incident"
    ENTITY = "异常单"
    LIST_FIELDS = ["异常单号", "任务编号", "异常类型", "影响范围", "上报人", "备注"]
    DETAIL_FIELDS = ["处理人", "升级班次", "闭环说明"]
    REQUIRED_FIELDS = ["异常单号", "任务编号", "异常类型", "影响范围", "上报人"]
    NUMERIC_FIELDS: list[str] = []
    STATUS_ORDER = ["待处理", "处理中", "已闭环", "已升级"]
    ACTION_RULES = {"接手处理": "处理中", "闭环异常": "已闭环", "升级异常": "已升级"}
    TRANSITIONS = {"接手处理": ["待处理", "已升级"], "闭环异常": ["处理中"], "升级异常": ["待处理", "处理中"]}
    NEGATIVE_ACTIONS = ["升级异常"]
    CLOSED_STATUSES = ["已闭环"]
    LINKS = [
        {"label": "关联装卸任务", "module": "task", "field": "任务编号"},
        {"label": "升级挂接的班次交接单", "module": "shift", "field": "班次名称"},
        {"label": "闭环留档", "module": "audit", "field": "来源单号"},
    ]

    def validate(self, values: dict[str, Any]) -> list[str]:
        errors = super().validate(values)
        if store.find_by(self.MODULE, "异常单号", str(values.get("异常单号") or "").strip()):
            errors.append("异常单号已经登记过")
        if store.find_by("task", "任务编号", str(values.get("任务编号") or "").strip()) is None:
            errors.append("任务编号必须指向已登记的装卸任务")
        return errors

    def apply(self, entry, action, operator, values, snapshot) -> None:
        code = text_of(entry, "异常单号")
        if action == "接手处理":
            if not operator:
                reject(f"异常单 {code} 接手处理时必须写明处理人")
            current = text_of(entry, "处理人")
            if current and current != operator:
                reject(f"异常单 {code} 已由 {current} 接手，{operator} 不能重复接手")
            if operator == text_of(entry, "上报人"):
                reject(f"异常单 {code} 的上报人与处理人不能是同一个人")
            entry["处理人"] = operator
        elif action == "闭环异常":
            note = str(values.get("闭环说明") or "").strip()
            if not note:
                reject(f"异常单 {code} 闭环时必须写明闭环说明")
            if not text_of(entry, "处理人"):
                reject(f"异常单 {code} 还没有人接手，不能直接闭环")
            entry["闭环说明"] = note
        elif action == "升级异常":
            shift_name = str(values.get("升级班次") or "").strip()
            if shift_name not in KNOWN_SHIFTS:
                reject(f"异常单 {code} 升级时必须指定夜班、早班或中班之一")
            if text_of(entry, "升级班次"):
                reject(f"异常单 {code} 已经升级到{text_of(entry, '升级班次')}，不能重复升级")
            entry["升级班次"] = shift_name

    def after(self, entry, action, operator, snapshot) -> None:
        code = text_of(entry, "异常单号")
        if action == "闭环异常":
            store.append("audit", {
                "status": "待归档",
                "pending": True,
                "abnormal": False,
                "version": 1,
                "审计编号": f"AUDI-{store.next_id('audit'):04d}",
                "操作对象": "异常上报",
                "操作类型": "闭环异常",
                "操作人": operator or text_of(entry, "处理人"),
                "操作时间": "2026-09-18",
                "备注": text_of(entry, "闭环说明"),
                "归档人": "",
                "来源单号": code,
            })
        elif action == "升级异常":
            shift_name = text_of(entry, "升级班次")
            store.append("shift", {
                "status": "待交接",
                "pending": True,
                "abnormal": True,
                "version": 1,
                "交接单号": f"SHIF-{store.next_id('shift'):04d}",
                "班次名称": shift_name,
                "交班人": text_of(entry, "处理人") or text_of(entry, "上报人"),
                "接班人": "",
                "遗留事项": f"{code}未闭环",
                "备注": f"由异常单 {code} 升级生成",
                "确认时间": "",
                "转移异常数": 0,
            })

    def after_create(self, entry, snapshot) -> None:
        entry.setdefault("处理人", "")
        entry.setdefault("升级班次", "")
        entry.setdefault("闭环说明", "")

    def related(self, entry) -> list[dict[str, Any]]:
        result: list[dict[str, Any]] = []
        task = store.find_by("task", "任务编号", text_of(entry, "任务编号"))
        if task is not None:
            result.append({
                "module": "task",
                "label": f"关联任务 {task['任务编号']}",
                "id": task["id"],
                "status": task["status"],
                "summary": f"作业箱量 {task.get('作业箱量')}，完工 {task.get('完工箱量')}",
            })
        for row in store.where("shift", 遗留事项=text_of(entry, "异常单号") + "未闭环"):
            result.append({
                "module": "shift",
                "label": f"班次交接单 {row['交接单号']}",
                "id": row["id"],
                "status": row["status"],
                "summary": f"{row.get('班次名称')}，遗留 {row.get('遗留事项')}",
            })
        return result
