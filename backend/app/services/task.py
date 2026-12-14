"""装卸任务领域服务：开工要岸桥与船舶靠泊泊位对得上，完工要理货全部复核且异常全部闭环。"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService, as_float, reject, text_of
from app.store import store


class TaskService(BaseModuleService):
    MODULE = "task"
    ENTITY = "装卸任务"
    LIST_FIELDS = ["任务编号", "船舶编号", "岸桥编号", "作业箱量", "负责人", "备注"]
    DETAIL_FIELDS = ["计划编号", "实际开工时间", "完工箱量", "改派次数"]
    REQUIRED_FIELDS = ["任务编号", "船舶编号", "作业箱量", "负责人"]
    NUMERIC_FIELDS = ["作业箱量"]
    STATUS_ORDER = ["待开工", "作业中", "已完工", "已作废"]
    ACTION_RULES = {"开工": "作业中", "完工": "已完工", "作废任务": "已作废"}
    TRANSITIONS = {"开工": ["待开工"], "完工": ["作业中"], "作废任务": ["待开工"]}
    NEGATIVE_ACTIONS = ["作废任务"]
    CLOSED_STATUSES = ["已完工", "已作废"]
    LINKS = [
        {"label": "作业船舶", "module": "vessel", "field": "船舶编号"},
        {"label": "作业岸桥", "module": "crane", "field": "岸桥编号"},
        {"label": "来源作业计划", "module": "plan", "field": "计划编号"},
        {"label": "任务理货记录", "module": "tally", "field": "任务编号"},
    ]

    def validate(self, values: dict[str, Any]) -> list[str]:
        errors = super().validate(values)
        if as_float(values.get("作业箱量"), -1) <= 0:
            errors.append("作业箱量必须大于 0")
        if store.find_by(self.MODULE, "任务编号", str(values.get("任务编号") or "").strip()):
            errors.append("任务编号已经登记过")
        if store.find_by("vessel", "船舶编号", str(values.get("船舶编号") or "").strip()) is None:
            errors.append("船舶编号必须指向已登记的船舶")
        return errors

    def tallies_of(self, task_code: str) -> list[dict[str, Any]]:
        return store.where("tally", 任务编号=task_code)

    def open_incidents(self, task_code: str) -> list[dict[str, Any]]:
        return [row for row in store.where("incident", 任务编号=task_code)
                if row["status"] in ("待处理", "处理中", "已升级")]

    def apply(self, entry, action, operator, values, snapshot) -> None:
        code = text_of(entry, "任务编号")
        vessel_code = text_of(entry, "船舶编号")
        crane_code = str(values.get("岸桥编号") or entry.get("岸桥编号") or "").strip()
        vessel = store.find_by("vessel", "船舶编号", vessel_code)
        if action == "开工":
            if vessel is None:
                reject(f"任务 {code} 的船舶 {vessel_code} 不在台账里")
            if vessel["status"] != "作业中":
                reject(f"船舶 {vessel_code} 当前是「{vessel['status']}」，只有作业中的船才能开工")
            crane = store.find_by("crane", "岸桥编号", crane_code)
            if crane is None:
                reject(f"任务 {code} 开工时必须指定一台已登记的岸桥")
            if crane["status"] != "作业中":
                reject(f"岸桥 {crane_code} 当前是「{crane['status']}」，不能排入作业任务")
            if text_of(crane, "所属泊位") != text_of(vessel, "靠泊泊位"):
                reject(
                    f"岸桥 {crane_code} 属于泊位 {text_of(crane, '所属泊位')}，"
                    f"与船舶 {vessel_code} 靠泊的 {text_of(vessel, '靠泊泊位')} 不是同一个泊位"
                )
            busy = [row for row in store.where("task", 岸桥编号=crane_code)
                    if row["status"] == "作业中" and row["id"] != entry["id"]]
            if busy:
                reject(f"岸桥 {crane_code} 已经在跑任务 {busy[0]['任务编号']}，同一台岸桥不能同时开两张任务")
            entry["岸桥编号"] = crane_code
            entry["实际开工时间"] = str(values.get("开工时间") or "").strip() or text_of(entry, "计划开始时间") or "2026-09-17T08:00"
        elif action == "完工":
            tallies = self.tallies_of(code)
            if not tallies:
                reject(f"任务 {code} 还没有理货记录，不能完工")
            pending = [row for row in tallies if row["status"] != "已复核"]
            if pending:
                reject(
                    f"任务 {code} 还有理货记录 {pending[0]['理货编号']} 停在「{pending[0]['status']}」，"
                    "理货没有全部复核前不能完工"
                )
            incidents = self.open_incidents(code)
            if incidents:
                reject(f"任务 {code} 还有异常单 {incidents[0]['异常单号']} 没有闭环，不能完工")
            entry["完工箱量"] = sum(as_float(row.get("理货数量")) for row in tallies)
            entry["完工时间"] = str(values.get("完工时间") or "").strip() or "2026-09-18T18:00"
        elif action == "作废任务":
            reason = str(values.get("作废原因") or "").strip()
            if not reason:
                reject(f"任务 {code} 作废时必须写明原因")
            if self.tallies_of(code):
                reject(f"任务 {code} 已经产生理货记录，不能作废，只能按差异走异常单")
            entry["备注"] = reason
            entry["岸桥编号"] = ""

    def after(self, entry, action, operator, snapshot) -> None:
        if action != "完工":
            return
        plan_code = text_of(entry, "计划编号")
        plan = store.find_by("plan", "计划编号", plan_code)
        if plan is None:
            return
        done = sum(as_float(row.get("完工箱量")) for row in store.where("task", 计划编号=plan_code)
                   if row["status"] == "已完工")
        plan["已完箱量"] = done
        plan["version"] = int(plan.get("version", 1)) + 1

    def after_create(self, entry, snapshot) -> None:
        entry.setdefault("计划编号", "")
        entry.setdefault("实际开工时间", "")
        entry.setdefault("完工箱量", 0)
        entry.setdefault("改派次数", 0)

    def related(self, entry) -> list[dict[str, Any]]:
        result: list[dict[str, Any]] = []
        vessel = store.find_by("vessel", "船舶编号", text_of(entry, "船舶编号"))
        if vessel is not None:
            result.append({
                "module": "vessel",
                "label": f"作业船舶 {vessel['船舶编号']}",
                "id": vessel["id"],
                "status": vessel["status"],
                "summary": f"{vessel.get('船名')}，靠泊 {vessel.get('靠泊泊位')}",
            })
        crane = store.find_by("crane", "岸桥编号", text_of(entry, "岸桥编号"))
        if crane is not None:
            result.append({
                "module": "crane",
                "label": f"作业岸桥 {crane['岸桥编号']}",
                "id": crane["id"],
                "status": crane["status"],
                "summary": f"{crane.get('岸桥型号')}，额定 {crane.get('额定起重量')} 吨",
            })
        for row in self.tallies_of(text_of(entry, "任务编号")):
            result.append({
                "module": "tally",
                "label": f"理货记录 {row['理货编号']}",
                "id": row["id"],
                "status": row["status"],
                "summary": f"理货数量 {row.get('理货数量')}，差异 {row.get('差异数量')}",
            })
        for row in store.where("incident", 任务编号=text_of(entry, "任务编号")):
            result.append({
                "module": "incident",
                "label": f"异常单 {row['异常单号']}",
                "id": row["id"],
                "status": row["status"],
                "summary": f"{row.get('异常类型')}，{row.get('影响范围')}",
            })
        return result
