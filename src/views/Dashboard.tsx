import { ArrowRight, BookOpen, Clapperboard, Database, FileStack, GitFork, Image, ListTodo, Sparkles, Users, Video } from 'lucide-react'
import { api } from '../api'
import type { NavProps } from '../App'
import { PageHead, Progress, StatusBadge, useLoader } from '../ui'
import { jobLabel, statusLabel } from '../api'

const PIPELINE = [
  { n: '01', title: '导入小说', desc: '上传 txt / md / pdf，自动分章分块', icon: BookOpen },
  { n: '02', title: '抽取世界观', desc: '人物、地点、时间、事件写入 Neo4j 图与 Qdrant 向量库', icon: GitFork },
  { n: '03', title: '生成剧本分镜', desc: '检索图谱与原文，写出不遗忘前文的连续剧本', icon: FileStack },
  { n: '04', title: '出图 · 视频 · 配音', desc: 'SDXL 分镜图 → Wan2.2 图生视频 → Qwen3-TTS 配音', icon: Clapperboard },
  { n: '05', title: '后期合成', desc: 'FFmpeg 拼接、字幕烧录、SRT 输出', icon: Video },
]

export default function Dashboard({ navigate }: NavProps) {
  const { data, error } = useLoader(() => Promise.all([api.dashboard(), api.health()]), [], 6000)
  const dash = data?.[0]
  const health = data?.[1]
  const stats = dash?.stats || {}

  const cards = [
    { label: '小说书库', value: stats.novels ?? 0, icon: BookOpen, tone: 'amber' },
    { label: '图谱实体', value: stats.entities ?? 0, icon: GitFork, tone: 'teal' },
    { label: '故事事件', value: stats.events ?? 0, icon: Sparkles, tone: 'violet' },
    { label: '短剧项目', value: stats.projects ?? 0, icon: FileStack, tone: 'blue' },
    { label: '分镜镜头', value: stats.shots ?? 0, icon: Clapperboard, tone: 'amber' },
    { label: '已出片镜头', value: stats.videos ?? 0, icon: Video, tone: 'pink' },
  ]

  return (
    <div className="page">
      <PageHead
        title="短剧创作工作台"
        subtitle="一部小说即一个世界网络：图谱记住人物、地点与时间，向量检索找回原文，让每一集剧本都不遗忘前文。"
        actions={
          <>
            <button className="btn" onClick={() => navigate('novels')}>
              <BookOpen size={15} /> 导入小说
            </button>
            <button className="btn btn-primary" onClick={() => navigate('projects')}>
              <Clapperboard size={15} /> 项目与剧本
            </button>
          </>
        }
      />

      {error && <div className="alert alert-error">加载失败：{error}</div>}

      <div className="stat-grid">
        {cards.map((c) => {
          const Icon = c.icon
          return (
            <div key={c.label} className={`stat-card tone-${c.tone}`}>
              <div className="stat-icon">
                <Icon size={18} />
              </div>
              <div>
                <div className="stat-value">{c.value}</div>
                <div className="stat-label">{c.label}</div>
              </div>
            </div>
          )
        })}
      </div>

      <section className="panel">
        <div className="panel-head">
          <div>
            <h2>一条流水线，从小说到成片</h2>
            <p className="muted">关系型数据库存业务数据，Neo4j 存世界关系网，Qdrant 存原文语义索引。</p>
          </div>
        </div>
        <div className="pipeline">
          {PIPELINE.map((s, i) => {
            const Icon = s.icon
            return (
              <div key={s.n} className="pipeline-step">
                <div className="pipeline-num">{s.n}</div>
                <Icon size={18} />
                <div className="pipeline-title">{s.title}</div>
                <div className="pipeline-desc">{s.desc}</div>
                {i < PIPELINE.length - 1 && <ArrowRight size={14} className="pipeline-arrow" />}
              </div>
            )
          })}
        </div>
      </section>

      <div className="two-col">
        <section className="panel">
          <div className="panel-head">
            <h2>最近小说</h2>
            <button className="link-btn" onClick={() => navigate('novels')}>
              查看全部 <ArrowRight size={13} />
            </button>
          </div>
          {dash?.recent_novels?.length ? (
            <div className="list">
              {dash.recent_novels.map((n) => (
                <button key={n.id} className="list-row" onClick={() => navigate('novel', n.id)}>
                  <div className="list-main">
                    <div className="list-title">{n.title}</div>
                    <div className="list-sub">
                      {n.author} · {n.chapter_count} 章 · {n.char_count.toLocaleString()} 字 · {n.entity_count} 实体 / {n.event_count} 事件
                    </div>
                    {n.status === 'processing' && <Progress value={n.progress} small />}
                  </div>
                  <StatusBadge status={n.status} />
                </button>
              ))}
            </div>
          ) : (
            <div className="empty-small">
              还没有小说。<button className="link-btn" onClick={() => navigate('novels')}>导入第一本小说 →</button>
            </div>
          )}
        </section>

        <section className="panel">
          <div className="panel-head">
            <h2>最近项目</h2>
            <button className="link-btn" onClick={() => navigate('projects')}>
              查看全部 <ArrowRight size={13} />
            </button>
          </div>
          {dash?.recent_projects?.length ? (
            <div className="list">
              {dash.recent_projects.map((p) => (
                <button key={p.id} className="list-row" onClick={() => navigate('studio', p.id)}>
                  <div className="list-main">
                    <div className="list-title">{p.title}</div>
                    <div className="list-sub">
                      原著《{p.novel_title}》 · {p.format} · {p.episodes.length}/{p.episodes_planned} 集已出剧本
                    </div>
                  </div>
                  <StatusBadge status={p.status} />
                </button>
              ))}
            </div>
          ) : (
            <div className="empty-small">
              还没有短剧项目。<button className="link-btn" onClick={() => navigate('projects')}>新建项目 →</button>
            </div>
          )}
        </section>
      </div>

      <div className="two-col">
        <section className="panel">
          <div className="panel-head">
            <h2>最近任务</h2>
            <button className="link-btn" onClick={() => navigate('jobs')}>
              任务队列 <ListTodo size={13} />
            </button>
          </div>
          {dash?.recent_jobs?.length ? (
            <div className="list">
              {dash.recent_jobs.slice(0, 5).map((j) => (
                <div key={j.id} className="list-row static">
                  <div className="list-main">
                    <div className="list-title">{jobLabel(j.type)}</div>
                    <div className="list-sub">{statusLabel(j.status)} · {j.message}</div>
                  </div>
                  <StatusBadge status={j.status} />
                </div>
              ))}
            </div>
          ) : (
            <div className="empty-small">暂无后台任务</div>
          )}
        </section>

        <section className="panel">
          <div className="panel-head">
            <h2>本机服务状态</h2>
            <button className="link-btn" onClick={() => navigate('settings')}>
              设置 <ArrowRight size={13} />
            </button>
          </div>
          <div className="service-grid">
            {Object.entries(health?.services || {}).map(([name, s]) => (
              <div key={name} className="service-chip">
                <span className={`dot ${s.ok ? 'dot-ok' : 'dot-bad'}`} />
                <span className="service-name">{name}</span>
                <span className="service-state">{s.ok ? '在线' : '离线'}</span>
              </div>
            ))}
          </div>
          <div className="hint-line">
            <Database size={13} /> Neo4j / Qdrant / Postgres 由 Docker Compose 托管；SDXL / Wan2.2 由本机 ComfyUI 提供；Qwen3-TTS 为独立配音服务。
          </div>
        </section>
      </div>
    </div>
  )
}
