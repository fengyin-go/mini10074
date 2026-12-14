"""作业追溯领域服务：生成时把任务的完工箱量、理货合计与差异合计写成摘要，冻结后不再可改。"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService, as_float, reject, text_of
from app.store import store


class TraceService(BaseModuleService):
    MODULE = "trace"
    ENTITY = "追溯记录"
    LIST_FIELDS = ["追溯编号", "任务编号", "舱单编号", "生成时间", "备注"]
    DETAIL_FIELDS = ["追溯摘要", "冻结时间"]
    REQUIRED_FIELDS = ["追溯编号", "任务编号", "舱单编号"]
    NUMERIC_FIELDS: list[str] = []
    STATUS_ORDER = ["待生成", "已生成", "已作废", "已冻结"]
    ACTION_RULES = {"生成追溯": "已生成", "作废追溯": "已作废", "冻结追溯": "已冻结"}
    TRANSITIONS = {"生成追溯": ["待生成"], "作废追溯": ["待生成", "已生成"], "冻结追溯": ["已生成"]}
    NEGATIVE_ACTIONS = ["作废追溯"]
    CLOSED_STATUSES = ["已作废", "已冻结"]
    LINKS = [
        {"label": "追溯任务", "module": "task", "field": "任务编号"},
        {"label": "追溯舱单", "module": "manifest", "field": "舱单编号"},
    ]

    def validate(self, values: dict[str, Any]) -> list[str]:
        errors = super().validate(values)
        if store.find_by(self.MODULE, "追溯编号", str(values.get("追溯编号") or "").strip()):
            errors.append("追溯编号已经登记过")
        if store.find_by("task", "任务编号", str(values.get("任务编号") or "").strip()) is None:
            errors.append("任务编号必须指向已登记的装卸任务")
        if store.find_by("manifest", "舱单编号", str(values.get("舱单编号") or "").strip()) is None:
            errors.append("舱单编号必须指向已登记的舱单")
        return errors

    def summary_of(self, task_code: str) -> str:
        task = store.find_by("task", "任务编号", task_code)
        tallies = store.where("tally", 任务编号=task_code)
        done = as_float(task.get("完工箱量")) if task else 0
        counted = sum(as_float(row.get("理货数量")) for row in tallies)
        gap = sum(as_float(row.get("差异数量")) for row in tallies)
        return f"完工箱量{done:g}，理货合计{counted:g}，差异合计{gap:g}"

    def apply(self, entry, action, operator, values, snapshot) -> None:
        code = text_of(entry, "追溯编号")
        task_code = text_of(entry, "任务编号")
        manifest_code = text_of(entry, "舱单编号")
        task = store.find_by("task", "任务编号", task_code)
        manifest = store.find_by("manifest", "舱单编号", manifest_code)
        if action == "生成追溯":
            if task is None or manifest is None:
                reject(f"追溯记录 {code} 的任务或舱单已经不在台账里")
            if task["status"] != "已完工":
                reject(f"任务 {task_code} 当前是「{task['status']}」，只有已完工的任务才能生成追溯")
            if manifest["status"] != "已核对":
                reject(f"舱单 {manifest_code} 当前是「{manifest['status']}」，没有核对前不能生成追溯")
            if text_of(manifest, "船舶编号") != text_of(task, "船舶编号"):
                reject(
                    f"任务 {task_code} 属于船舶 {text_of(task, '船舶编号')}，"
                    f"舱单 {manifest_code} 属于船舶 {text_of(manifest, '船舶编号')}，两者不是同一条船"
                )
            entry["追溯摘要"] = self.summary_of(task_code)
            entry["生成时间"] = str(values.get("生成时间") or "").strip() or "2026-09-19T09:30"
            entry["冻结时间"] = ""
        elif action == "作废追溯":
            reason = str(values.get("作废原因") or values.get("备注") or "").strip()
            if not reason:
                reject(f"追溯记录 {code} 作废时必须写明原因")
            entry["备注"] = reason
            entry["冻结时间"] = ""
        elif action == "冻结追溯":
            if not text_of(entry, "追溯摘要"):
                reject(f"追溯记录 {code} 还没有追溯摘要，不能冻结")
            entry["冻结时间"] = str(values.get("冻结时间") or "").strip() or "2026-09-19T15:00"

    def after(self, entry, action, operator, snapshot) -> None:
        if action != "冻结追溯":
            return
        task = store.find_by("task", "任务编号", text_of(entry, "任务编号"))
        if task is None:
            return
        task["追溯编号"] = text_of(entry, "追溯编号")
        task["version"] = int(task.get("version", 1)) + 1

    def after_create(self, entry, snapshot) -> None:
        entry.setdefault("追溯摘要", "")
        entry.setdefault("冻结时间", "")

    def related(self, entry) -> list[dict[str, Any]]:
        result: list[dict[str, Any]] = []
        task = store.find_by("task", "任务编号", text_of(entry, "任务编号"))
        if task is not None:
            result.append({
                "module": "task",
                "label": f"追溯任务 {task['任务编号']}",
                "id": task["id"],
                "status": task["status"],
                "summary": f"作业箱量 {task.get('作业箱量')}，完工 {task.get('完工箱量')}",
            })
        manifest = store.find_by("manifest", "舱单编号", text_of(entry, "舱单编号"))
        if manifest is not None:
            result.append({
                "module": "manifest",
                "label": f"追溯舱单 {manifest['舱单编号']}",
                "id": manifest["id"],
                "status": manifest["status"],
                "summary": f"{manifest.get('货物品名')}，{manifest.get('货物重量')} 吨",
            })
        return result
