import { ListTodo, RefreshCw } from 'lucide-react'
import { api, formatTime, jobLabel, statusLabel } from '../api'
import type { NavProps } from '../App'
import { Empty, PageHead, Progress, StatusBadge, useLoader } from '../ui'

export default function JobsView({ navigate }: NavProps) {
  const { data: jobs, reload, error } = useLoader(() => api.jobs({ limit: 80 }), [], 2500)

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
              {j.status !== 'succeeded' && j.status !== 'failed' && <Progress value={j.progress} />}
              <div className="job-card-actions">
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
