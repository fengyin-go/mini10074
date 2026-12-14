"""理货记录领域服务：登记不能超过任务箱量，标记差异会派出一张异常单，复核要求异常先闭环。"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService, as_float, reject, text_of
from app.store import store


class TallyService(BaseModuleService):
    MODULE = "tally"
    ENTITY = "理货记录"
    LIST_FIELDS = ["理货编号", "任务编号", "理货数量", "理货人", "理货时间", "备注"]
    DETAIL_FIELDS = ["差异数量", "关联异常单", "复核人"]
    REQUIRED_FIELDS = ["理货编号", "任务编号", "理货数量", "理货人", "理货时间"]
    NUMERIC_FIELDS = ["理货数量"]
    STATUS_ORDER = ["待理货", "已理货", "有差异", "已复核"]
    ACTION_RULES = {"登记理货": "已理货", "标记差异": "有差异", "完成复核": "已复核"}
    TRANSITIONS = {"登记理货": ["待理货"], "标记差异": ["已理货"], "完成复核": ["已理货", "有差异"]}
    NEGATIVE_ACTIONS = ["标记差异"]
    CLOSED_STATUSES = ["已复核"]
    LINKS = [
        {"label": "所属装卸任务", "module": "task", "field": "任务编号"},
        {"label": "差异关联异常单", "module": "incident", "field": "异常单号"},
    ]

    def validate(self, values: dict[str, Any]) -> list[str]:
        errors = super().validate(values)
        if as_float(values.get("理货数量"), -1) <= 0:
            errors.append("理货数量必须大于 0")
        if store.find_by(self.MODULE, "理货编号", str(values.get("理货编号") or "").strip()):
            errors.append("理货编号已经登记过")
        if store.find_by("task", "任务编号", str(values.get("任务编号") or "").strip()) is None:
            errors.append("任务编号必须指向已登记的装卸任务")
        return errors

    def apply(self, entry, action, operator, values, snapshot) -> None:
        code = text_of(entry, "理货编号")
        task_code = text_of(entry, "任务编号")
        task = store.find_by("task", "任务编号", task_code)
        if task is None:
            reject(f"理货记录 {code} 的任务 {task_code} 不在台账里")
        if action == "登记理货":
            if task["status"] != "作业中":
                reject(f"任务 {task_code} 当前是「{task['status']}」，只有作业中的任务才能登记理货")
            amount = as_float(values.get("理货数量") or entry.get("理货数量"))
            if amount <= 0:
                reject(f"理货记录 {code} 的理货数量必须大于 0")
            already = sum(as_float(row.get("理货数量")) for row in store.where("tally", 任务编号=task_code)
                          if row["id"] != entry["id"])
            planned = as_float(task.get("作业箱量"))
            if already + amount > planned:
                reject(
                    f"任务 {task_code} 的作业箱量是 {planned}，已理货 {already}，"
                    f"本次再记 {amount} 会超出任务箱量"
                )
            entry["理货数量"] = amount
            entry["理货人"] = operator or text_of(entry, "理货人")
        elif action == "标记差异":
            gap = as_float(values.get("差异数量"))
            if gap <= 0:
                reject(f"理货记录 {code} 标记差异时必须给出大于 0 的差异数量")
            if gap > as_float(entry.get("理货数量")):
                reject(f"理货记录 {code} 的差异数量 {gap} 不能超过理货数量 {entry.get('理货数量')}")
            entry["差异数量"] = gap
        elif action == "完成复核":
            if not operator:
                reject(f"理货记录 {code} 完成复核时必须写明复核人")
            if operator == text_of(entry, "理货人"):
                reject(f"理货记录 {code} 的理货人与复核人不能是同一个人")
            linked = text_of(entry, "关联异常单")
            if linked:
                incident = store.find_by("incident", "异常单号", linked)
                if incident is None:
                    reject(f"理货记录 {code} 关联的异常单 {linked} 不在台账里")
                if incident["status"] != "已闭环":
                    reject(f"异常单 {linked} 当前是「{incident['status']}」，没有闭环前不能复核理货记录 {code}")
            entry["复核人"] = operator

    def after(self, entry, action, operator, snapshot) -> None:
        if action != "标记差异":
            return
        code = text_of(entry, "理货编号")
        incident = store.append("incident", {
            "status": "待处理",
            "pending": True,
            "abnormal": True,
            "version": 1,
            "异常单号": f"INCI-{store.next_id('incident'):04d}",
            "任务编号": text_of(entry, "任务编号"),
            "异常类型": "理货差异",
            "影响范围": f"{entry.get('差异数量')}个箱位",
            "上报人": operator or text_of(entry, "理货人"),
            "备注": f"由理货记录 {code} 标记差异",
            "处理人": "",
            "升级班次": "",
            "闭环说明": "",
        })
        entry["关联异常单"] = text_of(incident, "异常单号")

    def after_create(self, entry, snapshot) -> None:
        entry.setdefault("差异数量", 0)
        entry.setdefault("关联异常单", "")
        entry.setdefault("复核人", "")

    def related(self, entry) -> list[dict[str, Any]]:
        result: list[dict[str, Any]] = []
        task = store.find_by("task", "任务编号", text_of(entry, "任务编号"))
        if task is not None:
            result.append({
                "module": "task",
                "label": f"装卸任务 {task['任务编号']}",
                "id": task["id"],
                "status": task["status"],
                "summary": f"作业箱量 {task.get('作业箱量')}，岸桥 {task.get('岸桥编号') or '未指定'}",
            })
        incident = store.find_by("incident", "异常单号", text_of(entry, "关联异常单"))
        if incident is not None:
            result.append({
                "module": "incident",
                "label": f"异常单 {incident['异常单号']}",
                "id": incident["id"],
                "status": incident["status"],
                "summary": f"{incident.get('异常类型')}，{incident.get('影响范围')}",
            })
        return result
