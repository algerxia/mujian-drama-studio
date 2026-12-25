import { ListTodo, RefreshCw, RotateCcw, Square } from 'lucide-react'
import { useState } from 'react'
import { api, formatTime, jobLabel, statusLabel } from '../api'
import type { NavProps } from '../App'
import { Empty, PageHead, Progress, StatusBadge, useLoader, useToast } from '../ui'

export default function JobsView({ navigate }: NavProps) {
  const toast = useToast()
  const { data: jobs, reload, error } = useLoader(() => api.jobs({ limit: 80 }), [], 2500)
  const [busyId, setBusyId] = useState('')

  const resume = async (jobId: string) => {
    setBusyId(jobId)
    try {
      const next = await api.resumeJob(jobId)
      toast(`已继续执行，新任务 ${next.id.slice(0, 10)}…`, 'success')
      void reload()
    } catch (e: any) {
      toast(e?.message || '继续执行失败', 'error')
    } finally {
      setBusyId('')
    }
  }

  const stop = async (jobId: string) => {
    if (!window.confirm('停止这个任务？停止后可在任务卡片上点「继续执行」从断点恢复。')) return
    setBusyId(jobId)
    try {
      await api.cancelJob(jobId)
      toast('任务已被人为中断，可点击「继续执行」恢复', 'success')
      void reload()
    } catch (e: any) {
      toast(e?.message || '停止失败', 'error')
    } finally {
      setBusyId('')
    }
  }

  return (
    <div className="page">
      <PageHead
        title="任务队列"
        subtitle="小说导入、剧本生成、出图、视频、配音、后期合成都在后台运行，可离开页面稍后回来查看。"
        actions={
          <button className="btn" onClick={() => void reload()}>
            <RefreshCw size={15} /> 刷新
          </button>
        }
      />
      {error && <div className="alert alert-error">{error}</div>}
      {!jobs?.length ? (
        <Empty icon={<ListTodo size={28} />} title="暂无任务" text="导入小说或生成剧本后，任务会出现在这里。" />
      ) : (
        <div className="job-list">
          {jobs.map((j) => (
            <div key={j.id} className="panel job-card">
              <div className="job-card-head">
                <div>
                  <div className="job-card-title">{jobLabel(j.type)}</div>
                  <div className="job-card-sub">{formatTime(j.created_at)} · {j.id}</div>
                </div>
                <StatusBadge status={j.status} />
              </div>
              <div className="job-card-msg">{j.error || j.message || statusLabel(j.status)}</div>
              {!['succeeded', 'failed', 'cancelled', 'interrupted'].includes(j.status) && <Progress value={j.progress} />}
              <div className="job-card-actions">
                {(j.status === 'queued' || j.status === 'running') && (
                  <button
                    className="btn btn-sm"
                    onClick={() => void stop(j.id)}
                    disabled={busyId === j.id}
                  >
                    <Square size={13} /> 停止
                  </button>
                )}
                {(j.status === 'failed' || j.status === 'cancelled' || j.status === 'interrupted') && !j.resumed_by && j.resumable !== false && (
                  <button
                    className="btn btn-sm btn-primary"
                    onClick={() => void resume(j.id)}
                    disabled={busyId === j.id}
                  >
                    <RotateCcw size={13} /> {busyId === j.id ? '继续中…' : '继续执行'}
                  </button>
                )}
                {j.resumed_by && <span className="chip chip-ok">已继续执行 → {j.resumed_by.slice(0, 10)}…</span>}
                {j.parent_job_id && <span className="chip">续自 {j.parent_job_id.slice(0, 10)}…</span>}
                {(j.novel_id || (j.result?.novel_id as string | undefined)) && (
                  <button
                    className="btn btn-sm"
                    onClick={() => navigate('novel', (j.novel_id || (j.result?.novel_id as string)) as string)}
                  >
                    查看小说
                  </button>
                )}
                {j.project_id && (
                  <button className="btn btn-sm" onClick={() => navigate('studio', j.project_id)}>
                    打开制作台
                  </button>
                )}
              </div>
              {(Object.keys(j.result || {}).length > 0 || j.error) && (
                <details className="job-details">
                  <summary>查看详情</summary>
                  <pre>{JSON.stringify(j.error ? { error: j.error } : j.result, null, 2)}</pre>
                </details>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
