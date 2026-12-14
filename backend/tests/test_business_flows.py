"""跨模块业务链路回归：直接驱动领域服务，验证状态机、跨模块写入、回执去重与冲突回滚。

运行：python3 backend/tests/test_business_flows.py
每个断言都核对真实业务结果（状态、字段值、下游记录），不只断言返回码。
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
os.environ.setdefault("WORKBENCH_DB", str(Path(tempfile.mkdtemp()) / "flows.sqlite3"))

from app.services import service_for  # noqa: E402
from app.store import ConflictError, store  # noqa: E402

PASSED: list[str] = []


def check(name: str, condition: bool, detail: str = "") -> None:
    if not condition:
        raise AssertionError(f"{name} 失败：{detail}")
    PASSED.append(name)


def run(module: str, entry_id: int, action: str, **kwargs):
    return service_for(module).run_action(entry_id, action, **kwargs)


def rejected(name: str, module: str, entry_id: int, action: str, **kwargs) -> str:
    """业务规则拒绝有两种返回方式：抛 ConflictError，或返回 (None, 可读原因)。"""
    try:
        entry, message = run(module, entry_id, action, **kwargs)
    except ConflictError as exc:
        PASSED.append(name)
        return str(exc)
    if entry is None:
        PASSED.append(name)
        return message
    raise AssertionError(f"{name} 本应被业务规则拒绝，却通过了")


def create(module: str, values: dict, **kwargs):
    entry, message = service_for(module).create_entry(values, **kwargs)
    if entry is None:
        raise AssertionError(f"{module} 登记失败：{message}")
    return entry


def row_of(module: str, entry_id: int) -> dict:
    """每次都从库里重新读一遍：事务提交后旧引用不会跟着变。"""
    row = store.find(module, entry_id)
    if row is None:
        raise AssertionError(f"{module} 找不到记录 {entry_id}")
    return row


def by_code(module: str, field: str, code: str) -> dict:
    row = store.find_by(module, field, code)
    if row is None:
        raise AssertionError(f"{module} 找不到 {field}={code}")
    return row


# ---------- 一、靠泊申请与泊位锁定 ----------

def flow_berth_application() -> None:
    create("vessel", {"船舶编号": "VESS-0005", "船名": "长航号", "船型": "散货船",
                      "船长米": "170", "代理人": "代理老周", "备注": "回归用船"})
    vessel = store.find_by("vessel", "船舶编号", "VESS-0005")
    berth = store.find_by("berth", "泊位编号", "BERT-0003")
    too_long = create("apply", {"申请单号": "APPL-0006", "船舶编号": "VESS-0001",
                                "申请泊位": "BERT-0003", "计划靠泊时间": "2026-09-22",
                                "申请人": "代理老周", "备注": "岸线不足验证"})
    rejected("岸线不够的申请被拒绝", "apply", too_long["id"], "批准申请",
             operator="调度老钱")
    check("被拒绝的申请不改变泊位状态", berth["status"] == "空闲", berth["status"])
    check("被拒绝的申请不锁定泊位", berth["占用船舶"] == "", berth["占用船舶"])
    rejected("非申请人不能撤销申请", "apply", too_long["id"], "撤销申请", operator="调度老钱")
    run("apply", too_long["id"], "撤销申请", operator="代理老周")
    pending = store.find_by("apply", "申请单号", "APPL-0001")
    rejected("没写拒绝原因不能拒绝申请", "apply", pending["id"], "拒绝申请", operator="调度老钱")
    run("apply", pending["id"], "拒绝申请", operator="调度老钱",
        values={"拒绝原因": "岸线长度不够停靠该船"})

    apply = create("apply", {"申请单号": "APPL-0005", "船舶编号": "VESS-0005",
                             "申请泊位": "BERT-0003", "计划靠泊时间": "2026-09-21",
                             "申请人": "代理老周", "备注": "申请三号泊位"})
    entry, _ = run("apply", apply["id"], "批准申请", operator="调度老钱",
                   request_key="approve-appl-0005")
    locked = by_code("berth", "泊位编号", "BERT-0003")
    check("批准后泊位转为已占用", locked["status"] == "已占用", locked["status"])
    check("批准后泊位写入占用船舶", locked["占用船舶"] == "VESS-0005", locked["占用船舶"])
    check("批准后船舶记下申请泊位", row_of("vessel", vessel["id"])["申请泊位"] == "BERT-0003")
    pilot_code = row_of("apply", apply["id"])["派出的引航单"]
    check("批准后派出一张待安排引航单",
          by_code("pilot", "引航单号", pilot_code)["status"] == "待安排", pilot_code)

    again, message = run("apply", apply["id"], "批准申请", operator="调度老钱",
                         request_key="approve-appl-0005")
    check("同一请求号重复送达只生效一次", again["version"] == entry["version"], message)
    check("重复送达不会多派引航单",
          len([r for r in store.rows("pilot") if r["备注"].endswith("APPL-0005 派出")]) == 1)

    rejected("已批准的申请不能再次批准", "apply", apply["id"], "批准申请", operator="调度老钱")
    rejected("非申请人不能撤销已批准的申请", "apply", apply["id"], "撤销申请", operator="代理老吴")


# ---------- 二、引航、靠泊与计划下达 ----------

def flow_pilot_and_plan() -> None:
    vessel = store.find_by("vessel", "船舶编号", "VESS-0005")
    pilot = next(r for r in store.rows("pilot") if r["备注"].endswith("APPL-0005 派出"))
    rejected("没有引航员不能安排引航", "pilot", pilot["id"], "安排引航", operator="")
    run("pilot", pilot["id"], "安排引航", operator="引航员老陈",
        values={"引航时间": "2026-09-21T07:00"})
    rejected("同一引航员同一时点不能接两张单", "pilot", 1, "安排引航", operator="引航员老陈",
             values={"引航时间": "2026-09-21T07:00"})

    rejected("未靠泊的船不能转入作业", "vessel", vessel["id"], "转入作业", operator="调度老钱")
    run("vessel", vessel["id"], "确认靠泊", operator="调度老钱",
        values={"靠泊时间": "2026-09-21T08:10"})
    check("确认靠泊后船舶记下靠泊泊位",
          row_of("vessel", vessel["id"])["靠泊泊位"] == "BERT-0003")
    rejected("引航未完成不能转入作业", "vessel", vessel["id"], "转入作业", operator="调度老钱")
    run("pilot", pilot["id"], "完成引航", operator="引航员老陈")
    check("完成靠泊引航后船舶记下引航单",
          row_of("vessel", vessel["id"])["引航完成"] == pilot["引航单号"])

    create("manifest", {"舱单编号": "MANI-0006", "船舶编号": "VESS-0005",
                        "货物品名": "散装水泥", "货物重量": "5400",
                        "申报人": "申报员小唐", "备注": "待核对"})
    plan = create("plan", {"计划编号": "PLAN-0005", "船舶编号": "VESS-0005",
                           "计划箱量": "450", "计划开始时间": "2026-09-21",
                           "责任人": "计划员小曹", "备注": "散货两票"})
    rejected("舱单未核对不能下达计划", "plan", plan["id"], "下达计划", operator="计划员小曹")
    manifest = by_code("manifest", "舱单编号", "MANI-0006")
    run("manifest", manifest["id"], "提交申报", operator="申报员小唐")
    rejected("申报人不能自己核对", "manifest", manifest["id"], "完成核对", operator="申报员小唐")
    run("manifest", manifest["id"], "完成核对", operator="复核员老周")
    rejected("没有拆出任务不能转入执行", "plan", plan["id"], "转入执行", operator="计划员小曹")
    run("plan", plan["id"], "下达计划", operator="计划员小曹")
    tasks = store.where("task", 计划编号="PLAN-0005")
    check("计划按箱量上限拆成两张任务", len(tasks) == 2, [t["作业箱量"] for t in tasks])
    check("拆出的任务箱量合计等于计划箱量",
          sum(float(t["作业箱量"]) for t in tasks) == 450.0)
    rejected("重复下达不会二次拆任务", "plan", plan["id"], "下达计划", operator="计划员小曹")
    run("plan", plan["id"], "转入执行", operator="计划员小曹")
    run("vessel", vessel["id"], "转入作业", operator="调度老钱")
    check("转入作业后船舶状态为作业中", row_of("vessel", vessel["id"])["status"] == "作业中")


# ---------- 三、岸桥、任务开工与故障回退 ----------

def flow_crane_and_task() -> None:
    vessel = store.find_by("vessel", "船舶编号", "VESS-0005")
    crane = create("crane", {"岸桥编号": "CRAN-0005", "岸桥型号": "QC-32",
                             "所属泊位": "BERT-0003", "额定起重量": "32",
                             "责任人": "设备员老秦", "备注": "三号泊位新机"})
    rejected("所属泊位在维护不能启用岸桥", "crane", 1, "启用岸桥", operator="设备员老韩")
    run("crane", crane["id"], "启用岸桥", operator="设备员老秦")
    tasks = store.where("task", 计划编号="PLAN-0005")
    first = min(tasks, key=lambda row: row["id"])
    rejected("岸桥与靠泊泊位对不上不能开工", "task", first["id"], "开工",
             operator="班组长老冯", values={"岸桥编号": "CRAN-0001"})
    run("task", first["id"], "开工", operator="班组长老冯", values={"岸桥编号": "CRAN-0005"})
    check("开工后任务挂上岸桥", row_of("task", first["id"])["岸桥编号"] == "CRAN-0005")
    check("开工后任务记下实际开工时间",
          bool(row_of("task", first["id"])["实际开工时间"]))
    second = max(tasks, key=lambda row: row["id"])
    rejected("同一台岸桥不能同时开两张任务", "task", second["id"], "开工",
             operator="班组长老冯", values={"岸桥编号": "CRAN-0005"})

    tally = create("tally", {"理货编号": "TALL-0005", "任务编号": first["任务编号"],
                             "理货数量": "100", "理货人": "理货员小吴",
                             "理货时间": "2026-09-21T12:00", "备注": "首票"})
    over = create("tally", {"理货编号": "TALL-0006", "任务编号": first["任务编号"],
                            "理货数量": "1", "理货人": "理货员小吴",
                            "理货时间": "2026-09-21T13:00", "备注": "超量验证"})
    rejected("理货数量超任务箱量被拒绝", "tally", over["id"], "登记理货",
             operator="理货员小吴", values={"理货数量": "9999"})
    run("tally", tally["id"], "登记理货", operator="理货员小吴")
    run("tally", tally["id"], "标记差异", operator="理货员小吴", values={"差异数量": "4"})
    incident_code = row_of("tally", tally["id"])["关联异常单"]
    check("标记差异派出一张待处理异常单",
          by_code("incident", "异常单号", incident_code)["status"] == "待处理")
    rejected("异常未闭环不能复核理货", "tally", tally["id"], "完成复核", operator="复核员老周")
    incident = by_code("incident", "异常单号", incident_code)
    run("incident", incident["id"], "接手处理", operator="值班经理老赵")
    rejected("上报人不能自己接手", "incident", 2, "接手处理", operator="班组长老冯")
    rejected("没写闭环说明不能闭环", "incident", incident["id"], "闭环异常", operator="值班经理老赵")
    run("incident", incident["id"], "闭环异常", operator="值班经理老赵",
        values={"闭环说明": "已按复磅结果更正"})
    run("tally", tally["id"], "完成复核", operator="复核员老周")
    rejected("理货未全部复核不能完工", "task", first["id"], "完工", operator="班组长老冯")
    run("tally", over["id"], "登记理货", operator="理货员小吴")
    run("tally", over["id"], "完成复核", operator="复核员老周")
    run("task", first["id"], "完工", operator="班组长老冯")
    check("完工后任务写入完工箱量", row_of("task", first["id"])["完工箱量"] == 101.0)
    check("完工后计划已完箱量同步增加",
          by_code("plan", "计划编号", "PLAN-0005")["已完箱量"] == 101.0)

    run("crane", 3, "标记故障", operator="设备员老秦",
        values={"故障原因": "起升电机过热"})
    check("岸桥故障后岸桥状态为故障停机", row_of("crane", 3)["status"] == "故障停机")
    check("岸桥故障把未完工任务退回待开工", row_of("task", 3)["status"] == "待开工")
    check("岸桥故障清空任务上的岸桥编号", row_of("task", 3)["岸桥编号"] == "")
    check("岸桥故障累计改派次数", row_of("task", 3)["改派次数"] == 1)
    check("岸桥故障派出一张岸桥故障异常单",
          any(row["异常类型"] == "岸桥故障" and row["任务编号"] == "TASK-0003"
              for row in store.rows("incident")))
    rejected("挂着开工任务的岸桥不能停用", "crane", 1, "停用岸桥",
             operator="设备员老韩", values={"停用原因": "年度检修"})
    rejected("故障岸桥不能直接启用", "crane", 3, "启用岸桥", operator="设备员老秦")
    rejected("没写原因不能停用岸桥", "crane", 4, "停用岸桥", operator="设备员老秦")


# ---------- 四、费用、离泊与追溯 ----------

def flow_fee_leave_trace() -> None:
    vessel = store.find_by("vessel", "船舶编号", "VESS-0005")
    fee = create("fee", {"结算单号": "FEE-0005", "船舶编号": "VESS-0005",
                         "费用项目": "装卸费", "结算金额": "0", "结算人": "", "备注": "待结算"})
    rejected("金额低于计费下限不能开始结算", "fee", fee["id"], "开始结算",
             operator="结算员小方", values={"结算金额": "100"})
    run("fee", fee["id"], "开始结算", operator="结算员小方", values={"结算金额": "18180"})
    check("开始结算写入计费箱量", row_of("fee", fee["id"])["计费箱量"] == 101.0)
    rejected("没写结算人不能完成结算", "fee", fee["id"], "完成结算", operator="")
    run("fee", fee["id"], "完成结算", operator="结算员小方")
    check("完成结算后船舶累计已结算金额",
          row_of("vessel", vessel["id"])["已结算金额"] == 18180.0)

    leave = create("leave", {"离泊单号": "LEAV-0004", "船舶编号": "VESS-0005",
                             "离泊时间": "2026-09-22T10:00", "确认人": "调度老钱",
                             "备注": "散货卸完"})
    rejected("还有任务没完工不能确认离泊", "leave", leave["id"], "确认离泊", operator="调度老钱")
    pilot = create("pilot", {"引航单号": "PILO-0006", "船舶编号": "VESS-0005",
                             "引航员": "", "引航时间": "2026-09-22T09:00",
                             "备注": "离泊引航", "引航类型": "离泊"})
    run("pilot", pilot["id"], "安排引航", operator="引航员老林")
    run("pilot", pilot["id"], "完成引航", operator="引航员老林")
    rejected("未完结计划不能确认离泊", "leave", leave["id"], "确认离泊", operator="调度老钱")
    second = max(store.where("task", 计划编号="PLAN-0005"), key=lambda row: row["id"])
    run("task", second["id"], "作废任务", operator="班组长老冯",
        values={"作废原因": "舱单变更，剩余箱量取消"})
    plan = by_code("plan", "计划编号", "PLAN-0005")
    run("plan", plan["id"], "完结计划", operator="计划员小曹")
    run("leave", leave["id"], "确认离泊", operator="调度老钱")
    released = by_code("berth", "泊位编号", "BERT-0003")
    check("确认离泊后泊位释放为空闲", released["status"] == "空闲", released["status"])
    check("确认离泊后泊位清空占用船舶", released["占用船舶"] == "")
    audits = store.where("audit", 来源单号="LEAV-0004")
    check("确认离泊留下一条待归档审计记录", len(audits) == 1, audits)
    run("vessel", vessel["id"], "办理离泊", operator="调度老钱")
    check("办理离泊后船舶状态为已离泊", row_of("vessel", vessel["id"])["status"] == "已离泊")

    first = min(store.where("task", 计划编号="PLAN-0005"), key=lambda row: row["id"])
    trace = create("trace", {"追溯编号": "TRAC-0005", "任务编号": first["任务编号"],
                             "舱单编号": "MANI-0006", "生成时间": "", "备注": "离泊留档"})
    run("trace", trace["id"], "生成追溯", operator="档案员小邵")
    summary = row_of("trace", trace["id"])["追溯摘要"]
    check("追溯摘要写出完工箱量与差异合计", "完工箱量101" in summary and "差异合计4" in summary, summary)
    run("trace", trace["id"], "冻结追溯", operator="档案员小邵")
    rejected("冻结后的追溯不能作废", "trace", trace["id"], "作废追溯",
             operator="档案员小邵", values={"作废原因": "误操作"})


# ---------- 五、闸口、堆场、班次与交接 ----------

def flow_gate_yard_shift() -> None:
    before = float(by_code("yard", "堆场编号", "YARD-0001")["已用箱位"])
    gate = create("gate", {"放行编号": "GATE-0005", "车辆车牌": "沪E55555",
                           "进出方向": "进场", "放行时间": "2026-09-21T14:00",
                           "放行人": "", "堆场编号": "YARD-0001", "备注": "回归进场"})
    rejected("已拦截车牌不能放行", "gate",
             create("gate", {"放行编号": "GATE-0006", "车辆车牌": "沪B67890",
                             "进出方向": "出场", "放行时间": "2026-09-21T15:00",
                             "放行人": "", "堆场编号": "YARD-0001",
                             "备注": "拦截车牌复检"})["id"],
             "确认放行", operator="闸口员小马")
    rejected("已满堆场不能放行进场", "gate",
             create("gate", {"放行编号": "GATE-0007", "车辆车牌": "沪F77777",
                             "进出方向": "进场", "放行时间": "2026-09-21T16:00",
                             "放行人": "", "堆场编号": "YARD-0002",
                             "备注": "已满堆场验证"})["id"],
             "确认放行", operator="闸口员小马")
    rejected("堆场不在使用中不能放行", "gate",
             create("gate", {"放行编号": "GATE-0008", "车辆车牌": "沪G88888",
                             "进出方向": "进场", "放行时间": "2026-09-21T17:00",
                             "放行人": "", "堆场编号": "YARD-0004",
                             "备注": "停用堆场验证"})["id"],
             "确认放行", operator="闸口员小马")
    run("gate", gate["id"], "确认放行", operator="闸口员小马")
    check("进场放行后堆场已用箱位加一",
          float(by_code("yard", "堆场编号", "YARD-0001")["已用箱位"]) == before + 1)
    run("gate", gate["id"], "撤销放行", operator="闸口员小马", values={"撤销原因": "车辆改期"})
    check("撤销放行后堆场已用箱位回退",
          float(by_code("yard", "堆场编号", "YARD-0001")["已用箱位"]) == before)
    rejected("没写原因不能撤销放行", "gate", 1, "撤销放行", operator="闸口员小马")

    full = by_code("yard", "堆场编号", "YARD-0002")
    rejected("没到容量不能标记已满", "yard", full["id"], "标记已满", operator="堆场计划员小许")
    check("已满堆场保持已满", by_code("yard", "堆场编号", "YARD-0002")["status"] == "已满")
    idle = by_code("yard", "堆场编号", "YARD-0003")
    run("yard", idle["id"], "启用堆场", operator="堆场计划员小许")
    check("启用后堆场转为使用中", by_code("yard", "堆场编号", "YARD-0003")["status"] == "使用中")

    shift = store.find_by("shift", "交接单号", "SHIF-0001")
    run("shift", shift["id"], "提交交接", operator="调度老钱")
    rejected("非接班人不能确认接班", "shift", shift["id"], "确认接班", operator="调度老钱")
    run("shift", shift["id"], "确认接班", operator="调度老孙")
    check("确认接班后未闭环异常全部转到接班人",
          all(row["处理人"] == "调度老孙" for row in store.rows("incident")
              if row["status"] in ("待处理", "处理中", "已升级")))
    check("确认接班写入转移异常数", row_of("shift", shift["id"])["转移异常数"] >= 1)

    rejected("非作业中任务不能交班", "handover",
             create("handover", {"交接单号": "HAND-0004", "任务编号": "TASK-0002",
                                 "交班班组": "甲班", "接班班组": "乙班",
                                 "交接时间": "2026-09-21T20:00",
                                 "备注": "待开工任务验证"})["id"],
             "提交交接", operator="甲班")
    back = create("handover", {"交接单号": "HAND-0005", "任务编号": "TASK-0001",
                               "交班班组": "甲班", "接班班组": "丙班",
                               "交接时间": "2026-09-21T20:30", "备注": "撤回验证"})
    run("handover", back["id"], "提交交接", operator="甲班")
    rejected("没写原因不能撤回交接", "handover", back["id"], "撤回交接", operator="甲班")
    run("handover", back["id"], "撤回交接", operator="甲班",
        values={"撤回原因": "接班班组临时调整"})
    rejected("交班班组不能自己签收", "handover", 1, "确认签收", operator="甲班")
    run("handover", 1, "确认签收", operator="乙班")
    linked = row_of("handover", 1)["派出的班次交接单"]
    check("签收后派出一张班次交接单",
          by_code("shift", "交接单号", linked)["status"] == "待交接", linked)


# ---------- 六、版本冲突与状态机 ----------

def flow_version_and_state() -> None:
    audit = by_code("audit", "审计编号", "AUDI-0001")
    stale = audit["version"]
    run("audit", audit["id"], "归档记录", operator="档案员小邵")
    entry, message = run("audit", audit["id"], "归档记录", operator="档案员小邵",
                         expected_version=stale)
    check("基于旧版本的提交被拒绝", entry is None and "请刷新后重做" in message, message)
    check("归档后来源单据记下留档记录",
          by_code("leave", "离泊单号", "LEAV-0001")["留档记录"] == "AUDI-0001")
    rejected("归档后的审计记录不能作废", "audit", audit["id"], "作废记录",
             operator="档案员小邵", values={"作废原因": "误操作"})
    rejected("不存在的单据不能动作", "audit", 9999, "归档记录", operator="档案员小邵")


def main() -> int:
    flow_berth_application()
    flow_pilot_and_plan()
    flow_crane_and_task()
    flow_fee_leave_trace()
    flow_gate_yard_shift()
    flow_version_and_state()
    print(f"通过 {len(PASSED)} 项业务断言")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
