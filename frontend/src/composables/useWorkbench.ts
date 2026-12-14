/** 工作台的状态与动作：列表读取、登记、动作提交、详情（关联单据与回执）加载。 */
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'

import {
  createEntry,
  downloadEntries,
  listEntries,
  loadReceipts,
  loadRelated,
  moduleMeta,
  newRequestKey,
  runAction as applyAction,
} from '@/api/backend-service'
import type { EntryRow, ReceiptRow, RelatedRow } from '@/data/types'

export function useWorkbench(moduleKey: string) {
  const meta = moduleMeta(moduleKey)
  const [rows, setRows] = useState<EntryRow[]>([])
  const [total, setTotal] = useState(0)
  const [errorMessage, setErrorMessage] = useState('')
  const [notice, setNotice] = useState('')
  const [filters, setFilters] = useState<Record<string, string>>({})
  const [operator, setOperator] = useState('')
  const [showCreate, setShowCreate] = useState(false)
  const [creating, setCreating] = useState(false)
  const [createValues, setCreateValues] = useState<Record<string, string>>({})
  const [detailId, setDetailId] = useState<number | null>(null)
  const [related, setRelated] = useState<RelatedRow[]>([])
  const [receipts, setReceipts] = useState<ReceiptRow[]>([])

  const filterFields = useMemo(() => meta.fields.slice(0, 3), [meta])
  const stats = useMemo(() => [
    { label: meta.metrics[0], value: total },
    { label: meta.metrics[1], value: rows.filter((row) => row.status === meta.statuses[1]).length },
    {
      label: meta.metrics[2],
      value: rows.filter((row) => row.status === meta.statuses[meta.statuses.length - 1]).length,
    },
  ], [meta, rows, total])

  const requestNumber = useRef(0)
  const reload = useCallback(async () => {
    const current = ++requestNumber.current
    setErrorMessage('')
    try {
      const payload = await listEntries(meta.key, filters)
      if (current !== requestNumber.current) return
      setRows(payload.items)
      setTotal(payload.total)
    } catch (error) {
      if (current === requestNumber.current) {
        setErrorMessage(error instanceof Error ? error.message : '业务列表读取失败')
      }
    }
  }, [filters, meta.key])

  useEffect(() => {
    void reload()
  }, [reload])

  const loadDetail = useCallback(async (id: number) => {
    setErrorMessage('')
    try {
      const [linked, receiptsOfRow] = await Promise.all([
        loadRelated(meta.key, id),
        loadReceipts(meta.key, id),
      ])
      setDetailId(id)
      setRelated(linked)
      setReceipts(receiptsOfRow)
    } catch (error) {
      setErrorMessage(error instanceof Error ? error.message : '关联单据读取失败')
    }
  }, [meta.key])

  const openCreate = useCallback(() => {
    setCreateValues(Object.fromEntries(meta.fields.map((field) => [field, ''])))
    setErrorMessage('')
    setNotice('')
    setShowCreate(true)
  }, [meta.fields])

  const submitCreate = useCallback(async (event: React.FormEvent) => {
    event.preventDefault()
    setCreating(true)
    setErrorMessage('')
    try {
      const result = await createEntry(
        meta.key, createValues, operator, newRequestKey(`${meta.key}-new`),
      )
      if (!result.ok) throw new Error(result.message)
      setNotice(result.message)
      setShowCreate(false)
      await reload()
    } catch (error) {
      setErrorMessage(error instanceof Error ? error.message : '登记失败')
    } finally {
      setCreating(false)
    }
  }, [createValues, meta.key, operator, reload])

  const runAction = useCallback(async (action: string, row: EntryRow) => {
    setErrorMessage('')
    setNotice('')
    try {
      const result = await applyAction(meta.key, Number(row.id), action, {
        operator,
        expectedVersion: Number(row.version ?? 1),
        requestKey: newRequestKey(`${meta.key}-${row.id}-${action}`),
      })
      if (!result.ok) throw new Error(result.message)
      setNotice(result.message)
      await reload()
      if (detailId === Number(row.id)) await loadDetail(Number(row.id))
    } catch (error) {
      setErrorMessage(error instanceof Error ? error.message : '操作失败')
    }
  }, [detailId, loadDetail, meta.key, operator, reload])

  const exportRows = useCallback(async () => {
    try {
      await downloadEntries(meta.key, filters)
    } catch (error) {
      setErrorMessage(error instanceof Error ? error.message : '导出失败')
    }
  }, [filters, meta.key])

  return {
    meta, rows, total, stats, filterFields, filters, setFilters,
    operator, setOperator, errorMessage, notice,
    showCreate, setShowCreate, creating, createValues, setCreateValues,
    detailId, related, receipts,
    reload, openCreate, submitCreate, runAction, exportRows, loadDetail,
  }
}
