"""作业计划领域服务：下达前该船舱单必须全部核对，下达时按箱量拆成装卸任务。"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService, as_float, reject, text_of
from app.store import store

# 单张装卸任务最多承接的箱量，超出就继续拆下一张。
MAX_BOXES_PER_TASK = 300


class PlanService(BaseModuleService):
    MODULE = "plan"
    ENTITY = "作业计划"
    LIST_FIELDS = ["计划编号", "船舶编号", "计划箱量", "计划开始时间", "责任人", "备注"]
    DETAIL_FIELDS = ["已完箱量", "拆分任务数"]
    REQUIRED_FIELDS = ["计划编号", "船舶编号", "计划箱量", "计划开始时间", "责任人"]
    NUMERIC_FIELDS = ["计划箱量", "已完箱量"]
    STATUS_ORDER = ["草稿", "已下达", "执行中", "已完结"]
    ACTION_RULES = {"下达计划": "已下达", "转入执行": "执行中", "完结计划": "已完结"}
    TRANSITIONS = {"下达计划": ["草稿"], "转入执行": ["已下达"], "完结计划": ["执行中"]}
    NEGATIVE_ACTIONS: list[str] = []
    CLOSED_STATUSES = ["已完结"]
    LINKS = [
        {"label": "计划船舶", "module": "vessel", "field": "船舶编号"},
        {"label": "拆出的装卸任务", "module": "task", "field": "计划编号"},
        {"label": "核对依据舱单", "module": "manifest", "field": "船舶编号"},
    ]

    def validate(self, values: dict[str, Any]) -> list[str]:
        errors = super().validate(values)
        if as_float(values.get("计划箱量"), -1) <= 0:
            errors.append("计划箱量必须大于 0")
        if store.find_by(self.MODULE, "计划编号", str(values.get("计划编号") or "").strip()):
            errors.append("计划编号已经登记过")
        if store.find_by("vessel", "船舶编号", str(values.get("船舶编号") or "").strip()) is None:
            errors.append("船舶编号必须指向已登记的船舶")
        return errors

    def plan_tasks(self, plan_code: str) -> list[dict[str, Any]]:
        return store.where("task", 计划编号=plan_code)

    def apply(self, entry, action, operator, values, snapshot) -> None:
        code = text_of(entry, "计划编号")
        vessel_code = text_of(entry, "船舶编号")
        if action == "下达计划":
            outstanding = [row for row in store.where("manifest", 船舶编号=vessel_code)
                           if row["status"] != "已核对"]
            if outstanding:
                reject(
                    f"船舶 {vessel_code} 的舱单 {outstanding[0]['舱单编号']} 还是"
                    f"「{outstanding[0]['status']}」，全部核对后才能下达计划 {code}"
                )
            if as_float(entry.get("计划箱量")) <= 0:
                reject(f"计划 {code} 的计划箱量必须大于 0")
            if self.plan_tasks(code):
                reject(f"计划 {code} 已经拆出任务，不能重复下达")
        elif action == "转入执行":
            if not self.plan_tasks(code):
                reject(f"计划 {code} 还没有拆出任何装卸任务，不能转入执行")
            if not text_of(entry, "拆分任务数"):
                reject(f"计划 {code} 缺少拆分任务数，不能转入执行")
        elif action == "完结计划":
            open_tasks = [row for row in self.plan_tasks(code)
                          if row["status"] not in ("已完工", "已作废")]
            if open_tasks:
                reject(f"计划 {code} 还有装卸任务 {open_tasks[0]['任务编号']} 停在「{open_tasks[0]['status']}」")
            entry["已完箱量"] = sum(as_float(row.get("完工箱量")) for row in self.plan_tasks(code)
                                   if row["status"] == "已完工")

    def after(self, entry, action, operator, snapshot) -> None:
        if action != "下达计划":
            return
        code = text_of(entry, "计划编号")
        total = as_float(entry.get("计划箱量"))
        created = 0
        while total > 0:
            chunk = min(MAX_BOXES_PER_TASK, total)
            total -= chunk
            created += 1
            store.append("task", {
                "status": "待开工",
                "pending": True,
                "abnormal": False,
                "version": 1,
                "任务编号": f"TASK-{store.next_id('task'):04d}",
                "船舶编号": text_of(entry, "船舶编号"),
                "岸桥编号": "",
                "作业箱量": chunk,
                "负责人": text_of(entry, "责任人"),
                "备注": f"由计划 {code} 拆出第 {created} 张",
                "计划编号": code,
                "实际开工时间": "",
                "完工箱量": 0,
                "改派次数": 0,
            })
        entry["拆分任务数"] = created
        vessel = store.find_by("vessel", "船舶编号", text_of(entry, "船舶编号"))
        if vessel is not None:
            vessel["当前计划"] = code

    def after_create(self, entry, snapshot) -> None:
        entry.setdefault("已完箱量", 0)
        entry.setdefault("拆分任务数", 0)

    def related(self, entry) -> list[dict[str, Any]]:
        result: list[dict[str, Any]] = []
        vessel = store.find_by("vessel", "船舶编号", text_of(entry, "船舶编号"))
        if vessel is not None:
            result.append({
                "module": "vessel",
                "label": f"计划船舶 {vessel['船舶编号']}",
                "id": vessel["id"],
                "status": vessel["status"],
                "summary": f"{vessel.get('船名')}，靠泊 {vessel.get('靠泊泊位') or '未靠泊'}",
            })
        for row in self.plan_tasks(text_of(entry, "计划编号")):
            result.append({
                "module": "task",
                "label": f"装卸任务 {row['任务编号']}",
                "id": row["id"],
                "status": row["status"],
                "summary": f"作业箱量 {row.get('作业箱量')}，完工 {row.get('完工箱量')}",
            })
        for row in store.where("manifest", 船舶编号=text_of(entry, "船舶编号")):
            result.append({
                "module": "manifest",
                "label": f"核对依据舱单 {row['舱单编号']}",
                "id": row["id"],
                "status": row["status"],
                "summary": f"{row.get('货物品名')}，{row.get('货物重量')} 吨",
            })
        return result
