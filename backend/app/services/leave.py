"""离泊确认领域服务：确认前逐项核对作业记录、结算与引航，确认后释放泊位并留下审计记录。"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService, reject, text_of
from app.store import store

# 离泊前必须全部满足的作业记录状态。
TASK_CLOSED = ("已完工", "已作废")


class LeaveService(BaseModuleService):
    MODULE = "leave"
    ENTITY = "离泊单"
    LIST_FIELDS = ["离泊单号", "船舶编号", "离泊时间", "确认人", "备注"]
    DETAIL_FIELDS = ["放行泊位", "撤回原因"]
    REQUIRED_FIELDS = ["离泊单号", "船舶编号", "离泊时间", "确认人"]
    NUMERIC_FIELDS: list[str] = []
    STATUS_ORDER = ["待确认", "已确认", "已撤回"]
    ACTION_RULES = {"确认离泊": "已确认", "撤回离泊": "已撤回"}
    TRANSITIONS = {"确认离泊": ["待确认"], "撤回离泊": ["待确认"]}
    NEGATIVE_ACTIONS = ["撤回离泊"]
    CLOSED_STATUSES = ["已确认"]
    LINKS = [
        {"label": "离泊船舶", "module": "vessel", "field": "船舶编号"},
        {"label": "释放的泊位", "module": "berth", "field": "泊位编号"},
        {"label": "离泊依据审计", "module": "audit", "field": "来源单号"},
    ]

    def validate(self, values: dict[str, Any]) -> list[str]:
        errors = super().validate(values)
        if store.find_by(self.MODULE, "离泊单号", str(values.get("离泊单号") or "").strip()):
            errors.append("离泊单号已经登记过")
        if store.find_by("vessel", "船舶编号", str(values.get("船舶编号") or "").strip()) is None:
            errors.append("船舶编号必须指向已登记的船舶")
        return errors

    def blockers(self, vessel_code: str) -> list[str]:
        """列出这条船还不能离泊的原因；空列表表示可以确认离泊。"""
        reasons: list[str] = []
        tasks = store.where("task", 船舶编号=vessel_code)
        unfinished = [row for row in tasks if row["status"] not in TASK_CLOSED]
        if unfinished:
            reasons.append(f"装卸任务 {unfinished[0]['任务编号']} 还是「{unfinished[0]['status']}」")
        task_codes = [text_of(row, "任务编号") for row in tasks]
        unreviewed = [row for code in task_codes for row in store.where("tally", 任务编号=code)
                      if row["status"] != "已复核"]
        if unreviewed:
            reasons.append(f"理货记录 {unreviewed[0]['理货编号']} 停在「{unreviewed[0]['status']}」")
        open_incidents = [row for code in task_codes for row in store.where("incident", 任务编号=code)
                          if row["status"] in ("待处理", "处理中", "已升级")]
        if open_incidents:
            reasons.append(f"异常单 {open_incidents[0]['异常单号']} 还没有闭环")
        unsettled = [row for row in store.where("fee", 船舶编号=vessel_code)
                     if row["status"] not in ("已结算", "已作废")]
        if unsettled:
            reasons.append(f"结算单 {unsettled[0]['结算单号']} 还是「{unsettled[0]['status']}」")
        pilots = [row for row in store.where("pilot", 船舶编号=vessel_code)
                  if row["status"] == "已完成" and text_of(row, "引航类型") == "离泊"]
        if not pilots:
            reasons.append("还没有完成的离泊引航")
        return reasons

    def apply(self, entry, action, operator, values, snapshot) -> None:
        code = text_of(entry, "离泊单号")
        vessel_code = text_of(entry, "船舶编号")
        vessel = store.find_by("vessel", "船舶编号", vessel_code)
        if vessel is None:
            reject(f"离泊单 {code} 的船舶 {vessel_code} 不在台账里")
        if action == "确认离泊":
            if vessel["status"] != "作业中":
                reject(f"船舶 {vessel_code} 当前是「{vessel['status']}」，只有作业中的船才能确认离泊")
            reasons = self.blockers(vessel_code)
            if reasons:
                reject(f"离泊单 {code} 还不能确认：{'；'.join(reasons)}")
            entry["放行泊位"] = text_of(vessel, "靠泊泊位")
        elif action == "撤回离泊":
            reason = str(values.get("撤回原因") or "").strip()
            if not reason:
                reject(f"离泊单 {code} 撤回时必须写明原因")
            entry["撤回原因"] = reason

    def after(self, entry, action, operator, snapshot) -> None:
        if action != "确认离泊":
            return
        code = text_of(entry, "离泊单号")
        berth = store.find_by("berth", "泊位编号", text_of(entry, "放行泊位"))
        if berth is not None:
            berth["status"] = "空闲"
            berth["pending"] = True
            berth["abnormal"] = False
            berth["占用船舶"] = ""
            berth["占用申请"] = ""
            berth["version"] = int(berth.get("version", 1)) + 1
        store.append("audit", {
            "status": "待归档",
            "pending": True,
            "abnormal": False,
            "version": 1,
            "审计编号": f"AUDI-{store.next_id('audit'):04d}",
            "操作对象": "离泊确认",
            "操作类型": "确认离泊",
            "操作人": operator or text_of(entry, "确认人"),
            "操作时间": text_of(entry, "离泊时间")[:10],
            "备注": f"离泊单 {code} 确认时释放泊位 {text_of(entry, '放行泊位')}",
            "归档人": "",
            "来源单号": code,
        })

    def after_create(self, entry, snapshot) -> None:
        entry.setdefault("放行泊位", "")
        entry.setdefault("撤回原因", "")

    def related(self, entry) -> list[dict[str, Any]]:
        result: list[dict[str, Any]] = []
        vessel = store.find_by("vessel", "船舶编号", text_of(entry, "船舶编号"))
        if vessel is not None:
            result.append({
                "module": "vessel",
                "label": f"离泊船舶 {vessel['船舶编号']}",
                "id": vessel["id"],
                "status": vessel["status"],
                "summary": f"{vessel.get('船名')}，靠泊 {vessel.get('靠泊泊位') or '已释放'}",
            })
        for row in store.where("audit", 来源单号=text_of(entry, "离泊单号")):
            result.append({
                "module": "audit",
                "label": f"审计记录 {row['审计编号']}",
                "id": row["id"],
                "status": row["status"],
                "summary": f"{row.get('操作类型')}，{row.get('操作时间')}",
            })
        return result
