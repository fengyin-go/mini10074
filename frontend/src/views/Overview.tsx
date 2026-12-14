import { useEffect, useState } from 'react'

import { fetchJson } from '@/api/client'

type Overview = {
  cards: { label: string; value: number }[]
  modules: { name: string; created: number; pending: number; abnormal: number }[]
}


export default function Overview() {
  const [cards, setCards] = useState<Overview['cards']>([])
  const [moduleRows, setModuleRows] = useState<Overview['modules']>([])

  const [state, setState] = useState('loading')
  const [attempt, setAttempt] = useState(0)
  useEffect(() => {
    let active = true
    setState('loading')
    fetchJson<Overview>('/api/overview')
      .then((payload) => {
        if (!active) return
        setState('ready')
        setCards(payload.cards)
        setModuleRows(payload.modules)
      })
      .catch(() => { if (active) setState('error') })
    return () => { active = false }
  }, [attempt])

  return (
    <section className="page">
      <header className="page-head">
        <div>
          <h2>运营概览</h2>
          <p className="page-desc">汇总各业务模块的关键指标，先看总量再看异常。</p>
        </div>
      </header>
      {state === 'error' && <p role="alert">概览暂时无法读取。 <button className="btn" onClick={() => setAttempt(attempt + 1)}>重试</button></p>}
      {state === 'loading' && <p role="status">正在读取概览…</p>}
      {state === 'ready' && <><div className="stat-row">
        {cards.map((card) => (
          <article key={card.label} className="stat-card">
            <span className="stat-label">{card.label}</span>
            <strong className="stat-value">{card.value}</strong>
          </article>
        ))}
      </div>
      <div className="table-scroll"><table className="data-table">
        <thead>
          <tr><th>业务模块</th><th>记录总数</th><th>待处理</th><th>异常量</th></tr>
        </thead>
        <tbody>
          {moduleRows.map((row) => (
            <tr key={row.name}>
              <td>{row.name}</td>
              <td>{row.created}</td>
              <td>{row.pending}</td>
              <td>{row.abnormal}</td>
            </tr>
          ))}
        </tbody>
      </table></div></>}
    </section>
  )
}
