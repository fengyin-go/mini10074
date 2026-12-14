"""岸桥台账领域服务：标记故障会把挂在这台岸桥上的开工任务退回待开工，并派出一张异常单。"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService, as_float, reject, text_of
from app.store import store

# 一个泊位同时最多开两台岸桥。
MAX_ACTIVE_CRANES = 2


class CraneService(BaseModuleService):
    MODULE = "crane"
    ENTITY = "岸桥"
    LIST_FIELDS = ["岸桥编号", "岸桥型号", "所属泊位", "额定起重量", "责任人", "备注"]
    DETAIL_FIELDS = ["故障原因", "退回任务数"]
    REQUIRED_FIELDS = ["岸桥编号", "岸桥型号", "所属泊位", "额定起重量"]
    NUMERIC_FIELDS = ["额定起重量"]
    STATUS_ORDER = ["待启用", "作业中", "故障停机", "已停用"]
    ACTION_RULES = {"启用岸桥": "作业中", "标记故障": "故障停机", "停用岸桥": "已停用"}
    TRANSITIONS = {"启用岸桥": ["待启用"], "标记故障": ["作业中"], "停用岸桥": ["待启用", "故障停机"]}
    NEGATIVE_ACTIONS = ["标记故障"]
    CLOSED_STATUSES = ["已停用"]
    LINKS = [
        {"label": "所属泊位", "module": "berth", "field": "泊位编号"},
        {"label": "挂靠的装卸任务", "module": "task", "field": "岸桥编号"},
    ]

    def validate(self, values: dict[str, Any]) -> list[str]:
        errors = super().validate(values)
        if as_float(values.get("额定起重量"), -1) <= 0:
            errors.append("额定起重量必须大于 0")
        if store.find_by(self.MODULE, "岸桥编号", str(values.get("岸桥编号") or "").strip()):
            errors.append("岸桥编号已经登记过")
        if store.find_by("berth", "泊位编号", str(values.get("所属泊位") or "").strip()) is None:
            errors.append("所属泊位必须指向已登记的泊位")
        return errors

    def running_tasks(self, crane_code: str) -> list[dict[str, Any]]:
        return [row for row in store.where("task", 岸桥编号=crane_code)
                if row["status"] == "作业中"]

    def apply(self, entry, action, operator, values, snapshot) -> None:
        code = text_of(entry, "岸桥编号")
        berth_code = text_of(entry, "所属泊位")
        berth = store.find_by("berth", "泊位编号", berth_code)
        if action == "启用岸桥":
            if berth is None:
                reject(f"岸桥 {code} 的所属泊位 {berth_code} 不在台账里")
            if berth["status"] in ("维护中", "已停用"):
                reject(f"泊位 {berth_code} 当前是「{berth['status']}」，不能启用岸桥 {code}")
            busy = [row for row in store.where("crane", 所属泊位=berth_code)
                    if row["status"] == "作业中"]
            if len(busy) >= MAX_ACTIVE_CRANES:
                reject(f"泊位 {berth_code} 已经有 {len(busy)} 台岸桥在作业，不能再启用 {code}")
            entry["故障原因"] = ""
        elif action == "标记故障":
            reason = str(values.get("故障原因") or "").strip()
            if not reason:
                reject(f"岸桥 {code} 标记故障时必须写明故障原因")
            entry["故障原因"] = reason
        elif action == "停用岸桥":
            busy = self.running_tasks(code)
            if busy:
                reject(f"岸桥 {code} 还挂着作业中的任务 {busy[0]['任务编号']}，先完工或改派")
            reason = str(values.get("停用原因") or values.get("备注") or "").strip()
            if not reason:
                reject(f"岸桥 {code} 停用时必须写明原因")
            entry["备注"] = reason

    def after(self, entry, action, operator, snapshot) -> None:
        if action != "标记故障":
            return
        code = text_of(entry, "岸桥编号")
        returned = self.running_tasks(code)
        for task in returned:
            task["status"] = "待开工"
            task["pending"] = True
            task["abnormal"] = True
            task["岸桥编号"] = ""
            task["实际开工时间"] = ""
            task["改派次数"] = int(task.get("改派次数", 0)) + 1
            task["备注"] = f"{text_of(task, '备注')}；岸桥{code}故障待改派"
            task["version"] = int(task.get("version", 1)) + 1
        entry["退回任务数"] = len(returned)
        if returned:
            first = returned[0]
            store.append("incident", {
                "status": "待处理",
                "pending": True,
                "abnormal": True,
                "version": 1,
                "异常单号": f"INCI-{store.next_id('incident'):04d}",
                "任务编号": text_of(first, "任务编号"),
                "异常类型": "岸桥故障",
                "影响范围": f"{len(returned)}张装卸任务",
                "上报人": operator or text_of(entry, "责任人"),
                "备注": f"岸桥{code}：{text_of(entry, '故障原因')}",
                "处理人": "",
                "升级班次": "",
                "闭环说明": "",
            })

    def after_create(self, entry, snapshot) -> None:
        for field in self.DETAIL_FIELDS:
            entry.setdefault(field, "" if field == "故障原因" else 0)

    def related(self, entry) -> list[dict[str, Any]]:
        result: list[dict[str, Any]] = []
        berth = store.find_by("berth", "泊位编号", text_of(entry, "所属泊位"))
        if berth is not None:
            result.append({
                "module": "berth",
                "label": f"所属泊位 {berth['泊位编号']}",
                "id": berth["id"],
                "status": berth["status"],
                "summary": f"{berth.get('泊位名称')}，岸线 {berth.get('岸线长度')} 米",
            })
        for row in store.where("task", 岸桥编号=text_of(entry, "岸桥编号")):
            result.append({
                "module": "task",
                "label": f"装卸任务 {row['任务编号']}",
                "id": row["id"],
                "status": row["status"],
                "summary": f"作业箱量 {row.get('作业箱量')}",
            })
        return result
