"""作业交接领域服务：签收由接班班组完成，签收后把未闭环异常汇总成一张班次交接单。"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService, reject, text_of
from app.store import store


class HandoverService(BaseModuleService):
    MODULE = "handover"
    ENTITY = "作业交接单"
    LIST_FIELDS = ["交接单号", "任务编号", "交班班组", "接班班组", "交接时间", "备注"]
    DETAIL_FIELDS = ["签收时间", "撤回原因", "派出的班次交接单"]
    REQUIRED_FIELDS = ["交接单号", "任务编号", "交班班组", "接班班组", "交接时间"]
    NUMERIC_FIELDS: list[str] = []
    STATUS_ORDER = ["待交接", "已交接", "已签收", "已撤回"]
    ACTION_RULES = {"提交交接": "已交接", "确认签收": "已签收", "撤回交接": "已撤回"}
    TRANSITIONS = {"提交交接": ["待交接", "已撤回"], "确认签收": ["已交接"], "撤回交接": ["已交接"]}
    NEGATIVE_ACTIONS = ["撤回交接"]
    CLOSED_STATUSES = ["已签收", "已撤回"]
    LINKS = [
        {"label": "交接任务", "module": "task", "field": "任务编号"},
        {"label": "派出的班次交接单", "module": "shift", "field": "交接单号"},
    ]

    def validate(self, values: dict[str, Any]) -> list[str]:
        errors = super().validate(values)
        if store.find_by(self.MODULE, "交接单号", str(values.get("交接单号") or "").strip()):
            errors.append("交接单号已经登记过")
        if store.find_by("task", "任务编号", str(values.get("任务编号") or "").strip()) is None:
            errors.append("任务编号必须指向已登记的装卸任务")
        if str(values.get("交班班组") or "").strip() == str(values.get("接班班组") or "").strip():
            errors.append("交班班组与接班班组不能是同一个班组")
        return errors

    def apply(self, entry, action, operator, values, snapshot) -> None:
        code = text_of(entry, "交接单号")
        task_code = text_of(entry, "任务编号")
        task = store.find_by("task", "任务编号", task_code)
        if action == "提交交接":
            if task is None:
                reject(f"交接单 {code} 的任务 {task_code} 不在台账里")
            if task["status"] != "作业中":
                reject(f"任务 {task_code} 当前是「{task['status']}」，只有作业中的任务才能交班")
            if text_of(entry, "交班班组") == text_of(entry, "接班班组"):
                reject(f"交接单 {code} 的交班班组与接班班组不能相同")
            entry["撤回原因"] = ""
        elif action == "确认签收":
            if not operator:
                reject(f"交接单 {code} 确认签收时必须写明签收人")
            if operator == text_of(entry, "交班班组"):
                reject(f"交接单 {code} 由{text_of(entry, '交班班组')}交班，签收必须由接班班组完成")
            entry["签收时间"] = str(values.get("签收时间") or "").strip() or text_of(entry, "交接时间")
        elif action == "撤回交接":
            reason = str(values.get("撤回原因") or "").strip()
            if not reason:
                reject(f"交接单 {code} 撤回时必须写明原因")
            entry["撤回原因"] = reason
            entry["签收时间"] = ""

    def after(self, entry, action, operator, snapshot) -> None:
        if action != "确认签收":
            return
        task_code = text_of(entry, "任务编号")
        open_incidents = [row for row in store.where("incident", 任务编号=task_code)
                          if row["status"] in ("待处理", "处理中", "已升级")]
        leftover = "、".join(text_of(row, "异常单号") for row in open_incidents) or "无"
        shift = store.append("shift", {
            "status": "待交接",
            "pending": True,
            "abnormal": bool(open_incidents),
            "version": 1,
            "交接单号": f"SHIF-{store.next_id('shift'):04d}",
            "班次名称": text_of(entry, "接班班组"),
            "交班人": text_of(entry, "交班班组"),
            "接班人": operator,
            "遗留事项": leftover,
            "备注": f"由作业交接单 {text_of(entry, '交接单号')} 签收生成",
            "确认时间": "",
            "转移异常数": 0,
        })
        entry["派出的班次交接单"] = text_of(shift, "交接单号")

    def after_create(self, entry, snapshot) -> None:
        entry.setdefault("签收时间", "")
        entry.setdefault("撤回原因", "")
        entry.setdefault("派出的班次交接单", "")

    def related(self, entry) -> list[dict[str, Any]]:
        result: list[dict[str, Any]] = []
        task = store.find_by("task", "任务编号", text_of(entry, "任务编号"))
        if task is not None:
            result.append({
                "module": "task",
                "label": f"交接任务 {task['任务编号']}",
                "id": task["id"],
                "status": task["status"],
                "summary": f"作业箱量 {task.get('作业箱量')}，完工 {task.get('完工箱量')}",
            })
        for row in store.where("shift", 交接单号=text_of(entry, "派出的班次交接单")):
            result.append({
                "module": "shift",
                "label": f"班次交接单 {row['交接单号']}",
                "id": row["id"],
                "status": row["status"],
                "summary": f"遗留事项 {row.get('遗留事项')}",
            })
        return result
