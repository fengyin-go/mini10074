import { NavLink, Route, Routes } from 'react-router-dom'

import Overview from './views/Overview'
import WorkbenchRoute from './views/WorkbenchRoute'

const navItems = [{ label: "运营概览", path: "/" }, { label: "船舶登记", path: "/vessel" }, { label: "泊位台账", path: "/berth" }, { label: "靠泊申请", path: "/apply" }, { label: "岸桥台账", path: "/crane" }, { label: "装卸任务", path: "/task" }, { label: "货物舱单", path: "/manifest" }, { label: "理货记录", path: "/tally" }, { label: "作业交接", path: "/handover" }, { label: "离泊确认", path: "/leave" }, { label: "拖轮调度", path: "/tug" }, { label: "引航安排", path: "/pilot" }, { label: "堆场台账", path: "/yard" }, { label: "闸口放行", path: "/gate" }, { label: "异常上报", path: "/incident" }, { label: "班次交接", path: "/shift" }, { label: "作业报告", path: "/report" }, { label: "审计记录", path: "/audit" }, { label: "费用结算", path: "/fee" }, { label: "作业计划", path: "/plan" }, { label: "作业追溯", path: "/trace" }]

export default function App() {

  return (
    <div className="app-shell">
      <aside className="app-side">
        <h1 className="app-title">港口泊位作业协同台</h1>
        <nav className="nav-list">
          {navItems.map((item) => (
            <NavLink end key={item.path} to={item.path} className="nav-item">
              {item.label}
            </NavLink>
          ))}
        </nav>
      </aside>
      <main className="app-main">
        <header className="app-head">
          <span className="head-desc">码头围绕靠泊申请安排岸桥与装卸作业，船舶离泊要凭确认过的作业记录交接。</span>
        </header>
        <Routes>
          <Route path="/" element={<Overview />} />
          <Route path="/:moduleKey" element={<WorkbenchRoute />} />
        </Routes>
      </main>
    </div>
  )
}
