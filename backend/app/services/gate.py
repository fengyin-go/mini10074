"""闸口放行领域服务：放行会增减堆场已用箱位并可能把堆场推到已满，撤销会按原方向回退。"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService, as_float, reject, text_of
from app.store import store

DIRECTIONS = ("进场", "出场")


class GateService(BaseModuleService):
    MODULE = "gate"
    ENTITY = "闸口记录"
    LIST_FIELDS = ["放行编号", "车辆车牌", "进出方向", "放行时间", "放行人", "堆场编号", "备注"]
    DETAIL_FIELDS = ["拦截原因"]
    REQUIRED_FIELDS = ["放行编号", "车辆车牌", "进出方向", "放行时间", "堆场编号"]
    NUMERIC_FIELDS: list[str] = []
    STATUS_ORDER = ["待放行", "已放行", "已拦截", "已撤销"]
    ACTION_RULES = {"确认放行": "已放行", "拦截车辆": "已拦截", "撤销放行": "已撤销"}
    TRANSITIONS = {"确认放行": ["待放行"], "拦截车辆": ["待放行"], "撤销放行": ["已放行"]}
    NEGATIVE_ACTIONS = ["拦截车辆", "撤销放行"]
    CLOSED_STATUSES = ["已撤销"]
    LINKS = [
        {"label": "进出堆场", "module": "yard", "field": "堆场编号"},
    ]

    def validate(self, values: dict[str, Any]) -> list[str]:
        errors = super().validate(values)
        if str(values.get("进出方向") or "").strip() not in DIRECTIONS:
            errors.append("进出方向必须是进场或出场")
        if store.find_by(self.MODULE, "放行编号", str(values.get("放行编号") or "").strip()):
            errors.append("放行编号已经登记过")
        if store.find_by("yard", "堆场编号", str(values.get("堆场编号") or "").strip()) is None:
            errors.append("堆场编号必须指向已登记的堆场")
        return errors

    def apply(self, entry, action, operator, values, snapshot) -> None:
        code = text_of(entry, "放行编号")
        plate = text_of(entry, "车辆车牌")
        yard_code = text_of(entry, "堆场编号")
        direction = text_of(entry, "进出方向")
        yard = store.find_by("yard", "堆场编号", yard_code)
        if yard is None:
            reject(f"闸口记录 {code} 的堆场 {yard_code} 不在台账里")
        if action == "确认放行":
            blocked = [row for row in store.where("gate", 车辆车牌=plate)
                       if row["status"] == "已拦截"]
            if blocked:
                reject(
                    f"车牌 {plate} 还有未撤销的拦截记录 {blocked[0]['放行编号']}，"
                    f"拦截原因：{text_of(blocked[0], '拦截原因')}"
                )
            if yard["status"] != "使用中":
                reject(f"堆场 {yard_code} 当前是「{yard['status']}」，只有使用中的堆场才能放行")
            used = as_float(yard.get("已用箱位"))
            capacity = as_float(yard.get("容量箱位"))
            if direction == "进场" and used >= capacity:
                reject(f"堆场 {yard_code} 的 {capacity} 个箱位已全部占用，不能再放行进场")
            if direction == "出场" and used <= 0:
                reject(f"堆场 {yard_code} 已经没有在场的箱位，不能放行出场")
            entry["放行人"] = operator or text_of(entry, "放行人")
            entry["拦截原因"] = ""
        elif action == "拦截车辆":
            reason = str(values.get("拦截原因") or "").strip()
            if not reason:
                reject(f"闸口记录 {code} 拦截车辆时必须写明原因")
            entry["拦截原因"] = reason
        elif action == "撤销放行":
            reason = str(values.get("撤销原因") or values.get("备注") or "").strip()
            if not reason:
                reject(f"闸口记录 {code} 撤销时必须写明原因")
            entry["备注"] = reason

    def after(self, entry, action, operator, snapshot) -> None:
        yard = store.find_by("yard", "堆场编号", text_of(entry, "堆场编号"))
        if yard is None:
            return
        delta = 1 if text_of(entry, "进出方向") == "进场" else -1
        if action == "撤销放行":
            delta = -delta
        elif action != "确认放行":
            return
        used = max(0.0, as_float(yard.get("已用箱位")) + delta)
        capacity = as_float(yard.get("容量箱位"))
        yard["已用箱位"] = used
        yard["最近放行单"] = text_of(entry, "放行编号")
        yard["version"] = int(yard.get("version", 1)) + 1
        if used >= capacity and yard["status"] == "使用中":
            yard["status"] = "已满"
            yard["abnormal"] = True
            yard["备注"] = f"{text_of(yard, '备注')}；放行单{text_of(entry, '放行编号')}后箱位占满"
        elif used < capacity and yard["status"] == "已满":
            yard["status"] = "使用中"
            yard["abnormal"] = False

    def after_create(self, entry, snapshot) -> None:
        entry.setdefault("堆场编号", "")
        entry.setdefault("拦截原因", "")

    def related(self, entry) -> list[dict[str, Any]]:
        yard = store.find_by("yard", "堆场编号", text_of(entry, "堆场编号"))
        if yard is None:
            return []
        return [{
            "module": "yard",
            "label": f"堆场 {yard['堆场编号']}",
            "id": yard["id"],
            "status": yard["status"],
            "summary": f"已用 {yard.get('已用箱位')} / 容量 {yard.get('容量箱位')}",
        }]
