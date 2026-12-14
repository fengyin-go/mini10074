import { useWorkbench } from '@/composables/useWorkbench'

export default function WorkbenchView({ moduleKey }: { moduleKey: string }) {
  const {
    meta, rows, total, stats, filterFields, filters, setFilters,
    operator, setOperator, errorMessage, notice,
    showCreate, setShowCreate, creating, createValues, setCreateValues,
    detailId, related, receipts,
    reload, openCreate, submitCreate, runAction, exportRows, loadDetail,
  } = useWorkbench(moduleKey)

  return (
    <section className="page" data-module={meta.key}>
      <header className="page-head">
        <div>
          <h2>{meta.name}</h2>
          <p className="page-desc">{meta.desc}</p>
        </div>
        <div className="page-actions">
          <label className="filter-item">
            <span>经办人</span>
            <input
              data-testid="operator"
              value={operator}
              placeholder="提交动作的经办人"
              onChange={(event) => setOperator(event.target.value)}
            />
          </label>
          <button className="btn primary" data-testid="open-create" type="button" onClick={openCreate}>
            登记{meta.entity}
          </button>
          <button className="btn" data-testid="export" type="button" onClick={() => void exportRows()}>
            导出{meta.name}清单
          </button>
        </div>
      </header>

      <div className="stat-row">
        {stats.map((item) => (
          <article key={item.label} className="stat-card">
            <span className="stat-label">{item.label}</span>
            <strong className="stat-value">{item.value}</strong>
          </article>
        ))}
      </div>

      <form className="filter-bar" onSubmit={(event) => { event.preventDefault(); void reload() }}>
        {filterFields.map((field) => (
          <label key={field} className="filter-item">
            <span>{field}</span>
            <input
              data-testid={`filter-${field}`}
              value={filters[field] ?? ''}
              placeholder={`按${field}检索`}
              onChange={(event) => setFilters({ ...filters, [field]: event.target.value })}
            />
          </label>
        ))}
        <button className="btn" data-testid="query" type="submit">查询</button>
        <button
          className="btn ghost"
          data-testid="reset"
          type="button"
          onClick={() => setFilters({})}
        >
          重置条件
        </button>
      </form>

      <div className="table-scroll"><table className="data-table">
        <thead>
          <tr>
            {meta.fields.map((column) => <th key={column}>{column}</th>)}
            <th>当前状态</th>
            <th>版本</th>
            <th>可执行动作</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={String(row.id)} data-testid={`row-${row.id}`} data-status={String(row.status)}>
              {meta.fields.map((column) => <td key={column}>{row[column] ?? '—'}</td>)}
              <td>{row.status}</td>
              <td>第 {row.version ?? 1} 版</td>
              <td className="row-actions">
                {meta.actions.map((action) => (
                  <button
                    key={action}
                    className="link"
                    type="button"
                    data-testid={`action-${row.id}-${action}`}
                    onClick={() => void runAction(action, row)}
                  >
                    {action}
                  </button>
                ))}
                <button
                  className="link"
                  type="button"
                  data-testid={`detail-${row.id}`}
                  onClick={() => void loadDetail(Number(row.id))}
                >
                  查看关联
                </button>
              </td>
            </tr>
          ))}
          {!rows.length && (
            <tr>
              <td className="empty-state" colSpan={meta.fields.length + 3}>
                暂无{meta.name}数据，可先登记{meta.entity}
              </td>
            </tr>
          )}
        </tbody>
      </table></div>

      {detailId !== null && (
        <section className="detail-panel" data-testid="detail-panel">
          <h3>{meta.entity} {detailId} 的关联单据与操作回执</h3>
          <div className="detail-columns">
            <div>
              <h4>关联单据</h4>
              <ul data-testid="related-list">
                {related.map((item) => (
                  <li key={`${item.module}-${item.id}`}>
                    {item.label}（{item.status}）{item.summary}
                  </li>
                ))}
                {!related.length && <li className="empty-state">暂无关联单据</li>}
              </ul>
            </div>
            <div>
              <h4>操作回执</h4>
              <ul data-testid="receipt-list">
                {receipts.map((item) => (
                  <li key={item.key}>
                    {item.action} · {item.operator || '未署名'} · {item.created_at}
                  </li>
                ))}
                {!receipts.length && <li className="empty-state">暂无操作回执</li>}
              </ul>
            </div>
          </div>
        </section>
      )}

      {showCreate && (
        <div className="modal-backdrop" data-testid="create-modal">
          <form className="modal" onSubmit={(event) => void submitCreate(event)}>
            <h3>登记{meta.entity}</h3>
            {meta.fields.map((field) => (
              <label key={field} className="create-field">
                <span>{field}</span>
                <input
                  data-testid={`create-${field}`}
                  value={createValues[field] ?? ''}
                  onChange={(event) => setCreateValues({ ...createValues, [field]: event.target.value })}
                  required={meta.fields.slice(0, 3).includes(field)}
                />
              </label>
            ))}
            <div className="page-actions">
              <button className="btn" type="button" onClick={() => setShowCreate(false)}>取消</button>
              <button className="btn primary" data-testid="submit-create" type="submit" disabled={creating}>
                {creating ? '提交中…' : '确认登记'}
              </button>
            </div>
          </form>
        </div>
      )}

      <footer className="page-foot">
        <span>共 {total} 条{meta.name}记录</span>
        {notice && <span className="notice-text" data-testid="notice">{notice}</span>}
        {errorMessage && <span className="error-text" data-testid="error">{errorMessage}</span>}
      </footer>
    </section>
  )
}
