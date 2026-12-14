"""堆场台账领域服务：已用箱位达到容量才能标记已满，清空箱位才能停用。"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService, as_float, reject, text_of
from app.store import store


class YardService(BaseModuleService):
    MODULE = "yard"
    ENTITY = "堆场"
    LIST_FIELDS = ["堆场编号", "堆场名称", "容量箱位", "已用箱位", "责任人", "备注"]
    DETAIL_FIELDS = ["关联任务", "最近放行单"]
    REQUIRED_FIELDS = ["堆场编号", "堆场名称", "容量箱位", "责任人"]
    NUMERIC_FIELDS = ["容量箱位", "已用箱位"]
    STATUS_ORDER = ["待启用", "使用中", "已满", "已停用"]
    ACTION_RULES = {"启用堆场": "使用中", "标记已满": "已满", "停用堆场": "已停用"}
    TRANSITIONS = {"启用堆场": ["待启用", "已满"], "标记已满": ["使用中"], "停用堆场": ["使用中", "已满"]}
    NEGATIVE_ACTIONS = ["标记已满", "停用堆场"]
    CLOSED_STATUSES = ["已停用"]
    LINKS = [
        {"label": "关联装卸任务", "module": "task", "field": "任务编号"},
        {"label": "进出该堆场的闸口记录", "module": "gate", "field": "堆场编号"},
    ]

    def validate(self, values: dict[str, Any]) -> list[str]:
        errors = super().validate(values)
        capacity = as_float(values.get("容量箱位"), -1)
        if capacity <= 0:
            errors.append("容量箱位必须大于 0")
        if as_float(values.get("已用箱位"), 0) > capacity:
            errors.append("已用箱位不能超过容量箱位")
        if store.find_by(self.MODULE, "堆场编号", str(values.get("堆场编号") or "").strip()):
            errors.append("堆场编号已经登记过")
        return errors

    def apply(self, entry, action, operator, values, snapshot) -> None:
        code = text_of(entry, "堆场编号")
        used = as_float(entry.get("已用箱位"))
        capacity = as_float(entry.get("容量箱位"))
        if action == "启用堆场":
            if capacity <= 0:
                reject(f"堆场 {code} 的容量箱位必须大于 0 才能启用")
            if used > capacity:
                reject(f"堆场 {code} 的已用箱位 {used} 已经超过容量 {capacity}，先核对台账")
        elif action == "标记已满":
            if used < capacity:
                reject(
                    f"堆场 {code} 的已用箱位 {used} 还没到容量 {capacity}，"
                    "不能标记已满"
                )
            reason = str(values.get("标记原因") or values.get("备注") or "").strip()
            if not reason:
                reject(f"堆场 {code} 标记已满时必须写明原因")
            entry["备注"] = reason
        elif action == "停用堆场":
            if used > 0:
                reject(f"堆场 {code} 还有 {used} 个箱位被占用，清空后才能停用")
            reason = str(values.get("停用原因") or values.get("备注") or "").strip()
            if not reason:
                reject(f"堆场 {code} 停用时必须写明原因")
            entry["备注"] = reason

    def after(self, entry, action, operator, snapshot) -> None:
        if action != "启用堆场":
            return
        for row in store.where("gate", 堆场编号=text_of(entry, "堆场编号")):
            if row["status"] == "待放行":
                row["备注"] = f"{text_of(row, '备注')}；堆场{text_of(entry, '堆场编号')}已启用"

    def after_create(self, entry, snapshot) -> None:
        entry.setdefault("关联任务", "")
        entry.setdefault("最近放行单", "")

    def related(self, entry) -> list[dict[str, Any]]:
        result: list[dict[str, Any]] = []
        task = store.find_by("task", "任务编号", text_of(entry, "关联任务"))
        if task is not None:
            result.append({
                "module": "task",
                "label": f"关联任务 {task['任务编号']}",
                "id": task["id"],
                "status": task["status"],
                "summary": f"作业箱量 {task.get('作业箱量')}",
            })
        for row in store.where("gate", 堆场编号=text_of(entry, "堆场编号")):
            result.append({
                "module": "gate",
                "label": f"闸口记录 {row['放行编号']}",
                "id": row["id"],
                "status": row["status"],
                "summary": f"{row.get('车辆车牌')}，{row.get('进出方向')}",
            })
        return result
