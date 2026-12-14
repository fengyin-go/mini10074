# 港口泊位作业协同台

码头围绕靠泊申请安排岸桥与装卸作业，船舶离泊要凭确认过的作业记录交接。

界面使用 React + Vite + TypeScript，服务使用 FastAPI（Python）。
两边各自独立启动，前端 dev server 已关掉自动打开页面，启动后按终端打印的地址手工打开。

## 目录结构

```text
.
├── frontend/                 React + Vite + TypeScript 前端
│   ├── src/views/WorkbenchView.tsx   全部模块共享工作台（纯展示）
│   ├── src/composables/useWorkbench.ts  工作台状态与动作
│   ├── src/data/modules.ts              20 个业务模块配置
│   ├── src/api/              统一请求封装
│   └── vite.config.ts        dev server 配置（open: false）
├── backend/                  FastAPI（Python） 后端
│   ├── app/routers/resource.py  通用查询/导出/登记/动作/关联/回执接口
│   ├── app/services/<key>.py    每个模块独立领域逻辑
│   ├── app/services/base.py     共享服务骨架
│   ├── app/store.py          跨模块写事务、回执去重与冲突回滚
│   └── tests/test_business_flows.py  跨模块业务链路回归
├── .gitignore
└── docker-compose.yml
```

## 启动

### 后端

```bash
cd backend
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
./run.sh
```

健康检查：`curl http://127.0.0.1:8110/api/health`

### 前端

```bash
cd frontend
npm ci
npm run dev
```

前端默认监听 `http://127.0.0.1:5283/`，dev server 不会自动打开浏览器，
需要自己访问。`/api` 由 vite 代理到后端 `http://127.0.0.1:8110`。

## 业务模块

| 模块 | 目录 | 业务对象 | 主要字段 |
| --- | --- | --- | --- |
| 船舶登记 | `vessel` | 船舶 | 船舶编号、船名、船型 |
| 泊位台账 | `berth` | 泊位 | 泊位编号、泊位名称、岸线长度 |
| 靠泊申请 | `apply` | 靠泊申请 | 申请单号、船舶编号、申请泊位 |
| 岸桥台账 | `crane` | 岸桥 | 岸桥编号、岸桥型号、所属泊位 |
| 装卸任务 | `task` | 装卸任务 | 任务编号、船舶编号、岸桥编号 |
| 货物舱单 | `manifest` | 舱单 | 舱单编号、船舶编号、货物品名 |
| 理货记录 | `tally` | 理货记录 | 理货编号、任务编号、理货数量 |
| 作业交接 | `handover` | 作业交接单 | 交接单号、任务编号、交班班组 |
| 离泊确认 | `leave` | 离泊单 | 离泊单号、船舶编号、离泊时间 |
| 拖轮调度 | `tug` | 拖轮 | 拖轮编号、拖轮名称、功率 |
| 引航安排 | `pilot` | 引航单 | 引航单号、船舶编号、引航员 |
| 堆场台账 | `yard` | 堆场 | 堆场编号、堆场名称、容量箱位 |
| 闸口放行 | `gate` | 闸口记录 | 放行编号、车辆车牌、进出方向 |
| 异常上报 | `incident` | 异常单 | 异常单号、任务编号、异常类型 |
| 班次交接 | `shift` | 班次交接单 | 交接单号、班次名称、交班人 |
| 作业报告 | `report` | 报告 | 报告编号、船舶编号、报告类型 |
| 审计记录 | `audit` | 审计记录 | 审计编号、操作对象、操作类型 |
| 费用结算 | `fee` | 结算单 | 结算单号、船舶编号、费用项目 |
| 作业计划 | `plan` | 作业计划 | 计划编号、船舶编号、计划箱量 |
| 作业追溯 | `trace` | 追溯记录 | 追溯编号、任务编号、舱单编号 |

## 约定

- 全部模块共享 `frontend/src/views/WorkbenchView.tsx` 和一套资源路由。
- 各模块的校验和状态流转位于对应的服务文件中。
- 列表接口统一返回 `{ items, total, page, size }`，动作接口统一返回 `{ ok, message, entry, version }`。
- 状态流转只允许在 `app/services` 里改，路由层不做业务判断。
- 一次写事务会锁定全部模块的记录，跨模块读写在事务里完成；任何一条前置条件不满足都会整批回滚。
- 动作提交带 `request_key` 时按「模块 + 单据 + 动作 + 请求号」去重，重复送达只生效一次并返回原回执。
- 动作提交带 `expected_version` 时，单据已被他人更新会直接拒绝，不会覆盖后一次的结果。
- 每条单据都能查到关联单据（`/api/{module}/{id}/related`）与操作回执（`/api/{module}/{id}/receipts`）。

## 回归

```bash
python3 backend/tests/test_business_flows.py
```

这条回归直接驱动领域服务，核对跨模块写入、状态机、冲突回滚与回执去重的真实业务结果。
