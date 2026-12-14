"""船舶登记领域服务：确认靠泊要凭已批准申请占住的泊位，转入作业要先完成引航并下达计划。"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService, as_float, reject, text_of
from app.store import store

# 不同船型对水深的最低要求；靠泊申请批准与泊位占用都按这张表核对。
DRAFT_BY_TYPE = {"集装箱船": 11.0, "散货船": 10.0, "滚装船": 8.0, "油品船": 12.0}


def required_draft(vessel_type: str) -> float:
    return DRAFT_BY_TYPE.get(vessel_type, 9.0)


class VesselService(BaseModuleService):
    MODULE = "vessel"
    ENTITY = "船舶"
    LIST_FIELDS = ["船舶编号", "船名", "船型", "船长米", "代理人", "备注"]
    DETAIL_FIELDS = ["靠泊泊位", "靠泊时间", "引航完成", "当前计划", "离泊确认单"]
    REQUIRED_FIELDS = ["船舶编号", "船名", "船型", "船长米"]
    NUMERIC_FIELDS = ["船长米"]
    STATUS_ORDER = ["待靠泊", "靠泊中", "作业中", "已离泊"]
    ACTION_RULES = {"确认靠泊": "靠泊中", "转入作业": "作业中", "办理离泊": "已离泊"}
    TRANSITIONS = {"确认靠泊": ["待靠泊"], "转入作业": ["靠泊中"], "办理离泊": ["作业中"]}
    NEGATIVE_ACTIONS: list[str] = []
    CLOSED_STATUSES = ["已离泊"]
    LINKS = [
        {"label": "靠泊泊位", "module": "berth", "field": "泊位编号"},
        {"label": "靠泊申请", "module": "apply", "field": "船舶编号"},
        {"label": "装卸任务", "module": "task", "field": "船舶编号"},
    ]

    def validate(self, values: dict[str, Any]) -> list[str]:
        errors = super().validate(values)
        length = as_float(values.get("船长米"), -1)
        if length <= 0:
            errors.append("船长米必须大于 0")
        elif length > 400:
            errors.append("船长米超出码头可停靠的最大船长 400 米")
        if str(values.get("船型") or "").strip() not in DRAFT_BY_TYPE:
            errors.append("船型必须是集装箱船、散货船、滚装船或油品船之一")
        if store.find_by(self.MODULE, "船舶编号", str(values.get("船舶编号") or "").strip()):
            errors.append("船舶编号已经登记过")
        return errors

    def apply(self, entry, action, operator, values, snapshot) -> None:
        code = text_of(entry, "船舶编号")
        if action == "确认靠泊":
            approved = [row for row in store.where("apply", 船舶编号=code)
                        if row["status"] == "已批准"]
            if not approved:
                reject(f"船舶 {code} 还没有已批准的靠泊申请，不能确认靠泊")
            berth_code = text_of(approved[0], "申请泊位")
            berth = store.find_by("berth", "泊位编号", berth_code)
            if berth is None or berth["status"] != "已占用" or text_of(berth, "占用船舶") != code:
                reject(f"泊位 {berth_code} 没有为船舶 {code} 保留，不能确认靠泊")
            if as_float(berth.get("岸线长度")) < as_float(entry.get("船长米")):
                reject(f"泊位 {berth_code} 的岸线长度容不下船长 {entry.get('船长米')} 米的船舶")
            entry["靠泊泊位"] = berth_code
            entry["靠泊时间"] = (
                str(values.get("靠泊时间") or "").strip()
                or text_of(approved[0], "计划靠泊时间")
            )
        elif action == "转入作业":
            pilots = [row for row in store.where("pilot", 船舶编号=code)
                      if row["status"] == "已完成" and text_of(row, "引航类型") == "靠泊"]
            if not pilots:
                reject(f"船舶 {code} 的靠泊引航还没有完成，不能转入作业")
            plans = [row for row in store.where("plan", 船舶编号=code)
                     if row["status"] in ("已下达", "执行中")]
            if not plans:
                reject(f"船舶 {code} 还没有已下达的作业计划，不能转入作业")
            entry["引航完成"] = text_of(pilots[0], "引航单号")
            entry["当前计划"] = text_of(plans[0], "计划编号")
        elif action == "办理离泊":
            leaves = [row for row in store.where("leave", 船舶编号=code)
                      if row["status"] == "已确认"]
            if not leaves:
                reject(f"船舶 {code} 还没有已确认的离泊单，不能办理离泊")
            berth = store.find_by("berth", "泊位编号", text_of(entry, "靠泊泊位"))
            if berth is not None and text_of(berth, "占用船舶") == code:
                reject(f"泊位 {berth['泊位编号']} 仍为船舶 {code} 保留，离泊单确认时没有释放泊位")
            entry["离泊确认单"] = text_of(leaves[0], "离泊单号")

    def after(self, entry, action, operator, snapshot) -> None:
        if action != "办理离泊":
            return
        store.append("audit", {
            "status": "待归档",
            "pending": True,
            "abnormal": False,
            "version": 1,
            "审计编号": f"AUDI-{store.next_id('audit'):04d}",
            "操作对象": "船舶登记",
            "操作类型": "办理离泊",
            "操作人": operator or text_of(entry, "代理人"),
            "操作时间": text_of(entry, "靠泊时间")[:10] or "2026-09-20",
            "备注": f"船舶 {text_of(entry, '船舶编号')} 离泊留档",
            "归档人": "",
            "来源单号": text_of(entry, "离泊确认单"),
        })

    def after_create(self, entry, snapshot) -> None:
        for field in self.DETAIL_FIELDS:
            entry.setdefault(field, "")

    def related(self, entry) -> list[dict[str, Any]]:
        code = text_of(entry, "船舶编号")
        result: list[dict[str, Any]] = []
        berth = store.find_by("berth", "泊位编号", text_of(entry, "靠泊泊位"))
        if berth is not None:
            result.append({
                "module": "berth",
                "label": f"泊位 {berth['泊位编号']}",
                "id": berth["id"],
                "status": berth["status"],
                "summary": f"岸线 {berth.get('岸线长度')} 米，水深 {berth.get('水深')} 米",
            })
        for row in store.where("apply", 船舶编号=code):
            result.append({
                "module": "apply",
                "label": f"靠泊申请 {row['申请单号']}",
                "id": row["id"],
                "status": row["status"],
                "summary": f"申请泊位 {row.get('申请泊位')}",
            })
        for row in store.where("task", 船舶编号=code):
            result.append({
                "module": "task",
                "label": f"装卸任务 {row['任务编号']}",
                "id": row["id"],
                "status": row["status"],
                "summary": f"作业箱量 {row.get('作业箱量')}",
            })
        return result
