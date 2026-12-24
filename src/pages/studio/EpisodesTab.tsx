import { useState } from 'react'
import {
  ArrowRight,
  Clapperboard,
  Clock3,
  ListTree,
  Pencil,
  Plus,
  Sparkles,
  Trash2,
  Wand2,
} from 'lucide-react'
import type { Episode, EpisodeStatus, Project } from '../../types'
import { episodeStatuses } from '../../lib/options'
import {
  episodeScenes,
  formatDuration,
  nowISO,
  statusTone,
  uid,
} from '../../lib/utils'
import { Badge, Modal } from '../../components/ui'
import { useToast } from '../../components/Toast'

interface EpisodesTabProps {
  project: Project
  activeEpisodeId?: string
  onSelectEpisode: (episodeId: string) => void
  onOpenScript: (episodeId: string) => void
  onOpenAI: () => void
  onUpdateProject: (updater: (project: Project) => Project) => void
}

type Filter = '全部' | EpisodeStatus

export function EpisodesTab({
  project,
  activeEpisodeId,
  onSelectEpisode,
  onOpenScript,
  onOpenAI,
  onUpdateProject,
}: EpisodesTabProps) {
  const [filter, setFilter] = useState<Filter>('全部')
  const [draft, setDraft] = useState<Episode | null>(null)
  const [isNew, setIsNew] = useState(false)
  const [confirmDelete, setConfirmDelete] = useState(false)
  const toast = useToast()

  const visible = project.episodes.filter((episode) => filter === '全部' || episode.status === filter)
  const counts = episodeStatuses.reduce<Record<string, number>>((acc, status) => {
    acc[status] = project.episodes.filter((episode) => episode.status === status).length
    return acc
  }, {})

  const openNew = () => {
    const number = project.episodes.length
      ? Math.max(...project.episodes.map((episode) => episode.number)) + 1
      : 1
    setDraft({
      id: uid('e'),
      number,
      title: '未命名的一集',
      summary: '',
      hook: '',
      cliffhanger: '',
      status: '大纲',
      durationSec: project.episodeDuration,
    })
    setIsNew(true)
    setConfirmDelete(false)
  }

  const openEdit = (episode: Episode) => {
    setDraft(JSON.parse(JSON.stringify(episode)) as Episode)
    setIsNew(false)
    setConfirmDelete(false)
  }

  const patchDraft = (patch: Partial<Episode>) => {
    setDraft((current) => (current ? { ...current, ...patch } : current))
  }

  const save = (event: React.FormEvent) => {
    event.preventDefault()
    if (!draft) return
    const episode: Episode = {
      ...draft,
      title: draft.title.trim() || `第 ${draft.number} 集`,
      durationSec: Math.max(15, Math.min(600, draft.durationSec || project.episodeDuration)),
    }
    onUpdateProject((current) => ({
      ...current,
      episodes: isNew
        ? [...current.episodes, episode]
        : current.episodes.map((item) => (item.id === episode.id ? episode : item)),
      episodesPlanned: Math.max(current.episodesPlanned, (isNew ? current.episodes.length + 1 : current.episodes.length)),
      updatedAt: nowISO(),
      activity: [
        {
          id: uid('a'),
          type: 'outline',
          text: `${isNew ? '新增' : '更新'}第 ${episode.number} 集《${episode.title}》`,
          time: '刚刚',
        },
        ...current.activity,
      ],
    }))
    toast.notify(isNew ? '新剧集已加入' : '剧集已更新', `第 ${episode.number} 集 · ${episode.title}`)
    setDraft(null)
  }

  const remove = () => {
    if (!draft) return
    onUpdateProject((current) => ({
      ...current,
      episodes: current.episodes.filter((item) => item.id !== draft.id),
      scenes: current.scenes.filter((scene) => scene.episodeId !== draft.id),
      shots: current.shots.filter((shot) => shot.episodeId !== draft.id),
      updatedAt: nowISO(),
      activity: [
        {
          id: uid('a'),
          type: 'outline',
          text: `删除了第 ${draft.number} 集《${draft.title}》及本集场景`,
          time: '刚刚',
        },
        ...current.activity,
      ],
    }))
    toast.notify('剧集已删除', `第 ${draft.number} 集 · ${draft.title}`)
    setDraft(null)
    setConfirmDelete(false)
  }

  const changeStatus = (episode: Episode, status: EpisodeStatus) => {
    onUpdateProject((current) => ({
      ...current,
      episodes: current.episodes.map((item) => (item.id === episode.id ? { ...item, status } : item)),
      updatedAt: nowISO(),
      activity: [
        {
          id: uid('a'),
          type: 'outline',
          text: `第 ${episode.number} 集进入「${status}」`,
          time: '刚刚',
        },
        ...current.activity,
      ],
    }))
  }

  return (
    <div className="episodes-tab tab-enter">
      <div className="tab-head">
        <div>
          <span className="eyebrow">EPISODE OUTLINE / 分集大纲</span>
          <h2>每一集，只解决一个问题。</h2>
          <p>用「钩子—推进—反转—卡点」搭好节奏，再进入剧本。</p>
        </div>
        <div className="tab-head-actions">
          <button className="btn btn-ai" onClick={onOpenAI}>
            <Wand2 size={15} />
            AI 续写大纲
          </button>
          <button className="btn btn-primary" onClick={openNew}>
            <Plus size={16} />
            新增一集
          </button>
        </div>
      </div>

      <div className="episode-overview-bar">
        <div className="episode-overview-item">
          <span>规划</span>
          <strong>{project.episodesPlanned} 集</strong>
        </div>
        <div className="episode-overview-item">
          <span>已建大纲</span>
          <strong>{project.episodes.length} 集</strong>
        </div>
        <div className="episode-overview-item">
          <span>已成剧本</span>
          <strong>{project.episodes.filter((episode) => episode.status !== '大纲').length} 集</strong>
        </div>
        <div className="episode-overview-item">
          <span>已进分镜</span>
          <strong>{project.episodes.filter((episode) => episode.status === '分镜' || episode.status === '完成').length} 集</strong>
        </div>
        <div className="episode-overview-progress">
          <div>
            <span>大纲完成度</span>
            <strong>{Math.round((project.episodes.length / Math.max(1, project.episodesPlanned)) * 100)}%</strong>
          </div>
          <div className="bar-track">
            <span style={{ width: `${Math.min(100, (project.episodes.length / Math.max(1, project.episodesPlanned)) * 100)}%` }} />
          </div>
        </div>
      </div>

      <div className="filter-row">
        <div className="filter-tabs">
          {(['全部', ...episodeStatuses] as Filter[]).map((status) => (
            <button
              key={status}
              className={`filter-tab ${filter === status ? 'is-active' : ''}`}
              onClick={() => setFilter(status)}
            >
              {status}
              <span>{status === '全部' ? project.episodes.length : counts[status] ?? 0}</span>
            </button>
          ))}
        </div>
        <span className="filter-count">{visible.length} 集</span>
      </div>

      <div className="episode-list">
        {visible.map((episode) => {
          const scenes = episodeScenes(project, episode.id)
          const shots = project.shots.filter((shot) => shot.episodeId === episode.id)
          return (
            <article
              key={episode.id}
              className={`episode-row ${activeEpisodeId === episode.id ? 'is-active' : ''}`}
            >
              <div className="episode-number-block">
                <span className="episode-number-label">EP.</span>
                <strong>{String(episode.number).padStart(2, '0')}</strong>
                <span className={`episode-status-dot tone-${statusTone(episode.status)}`} />
              </div>
              <div className="episode-body">
                <div className="episode-title-line">
                  <h3>{episode.title}</h3>
                  <Badge tone={statusTone(episode.status)}>{episode.status}</Badge>
                  <span className="episode-runtime"><Clock3 size={12} /> {formatDuration(episode.durationSec)}</span>
                </div>
                <p className="episode-summary">
                  {episode.summary || '这一集还没有梗概。先写下主角在本集做出的关键选择。'}
                </p>
                <div className="episode-hooks">
                  <div className="episode-hook">
                    <span><Sparkles size={12} /> 钩子</span>
                    <p>{episode.hook || '尚未填写开场钩子'}</p>
                  </div>
                  <div className="episode-hook cliff">
                    <span><ArrowRight size={12} /> 卡点</span>
                    <p>{episode.cliffhanger || '尚未填写集尾卡点'}</p>
                  </div>
                </div>
                <div className="episode-row-meta">
                  <span><ListTree size={12} /> {scenes.length} 场</span>
                  <span><Clapperboard size={12} /> {shots.length} 镜头</span>
                  <span>{scenes.reduce((sum, scene) => sum + scene.dialogue.length, 0)} 句台词</span>
                </div>
              </div>
              <div className="episode-actions">
                <select
                  className={`status-select tone-${statusTone(episode.status)}`}
                  value={episode.status}
                  onChange={(event) => changeStatus(episode, event.target.value as EpisodeStatus)}
                  aria-label={`第 ${episode.number} 集状态`}
                >
                  {episodeStatuses.map((status) => <option key={status}>{status}</option>)}
                </select>
                <button
                  className="btn btn-outline btn-sm"
                  onClick={() => {
                    onSelectEpisode(episode.id)
                    onOpenScript(episode.id)
                  }}
                >
                  写剧本
                  <ArrowRight size={13} />
                </button>
                <button className="icon-btn" onClick={() => openEdit(episode)} aria-label={`编辑第 ${episode.number} 集`}>
                  <Pencil size={15} />
                </button>
              </div>
            </article>
          )
        })}

        {!visible.length ? (
          <div className="episode-empty">
            <ListTree size={24} />
            <h3>这个状态下还没有剧集</h3>
            <p>切换筛选，或新增一集大纲。</p>
            <button className="btn btn-primary btn-sm" onClick={openNew}><Plus size={14} />新增一集</button>
          </div>
        ) : null}

        <button className="episode-add-row" onClick={openNew}>
          <span><Plus size={17} /></span>
          <div>
            <strong>新增第 {project.episodes.length + 1} 集</strong>
            <small>先写一句钩子，再补完整梗概</small>
          </div>
        </button>
      </div>

      <Modal
        open={Boolean(draft)}
        onClose={() => setDraft(null)}
        eyebrow={isNew ? 'NEW EPISODE' : `EPISODE ${String(draft?.number ?? 0).padStart(2, '0')}`}
        title={isNew ? `新增第 ${draft?.number} 集` : `编辑第 ${draft?.number} 集`}
        subtitle="先决定这一集结束时，观众必须知道什么。"
        size="lg"
      >
        {draft ? (
          <form className="episode-form" onSubmit={save}>
            <div className="settings-form-grid">
              <label className="field">
                <span className="field-label">本集标题</span>
                <input
                  className="input input-title"
                  value={draft.title}
                  maxLength={20}
                  onChange={(event) => patchDraft({ title: event.target.value })}
                  autoFocus
                />
              </label>
              <div className="settings-form-grid two-inner">
                <label className="field">
                  <span className="field-label">状态</span>
                  <select className="input select" value={draft.status} onChange={(event) => patchDraft({ status: event.target.value as EpisodeStatus })}>
                    {episodeStatuses.map((status) => <option key={status}>{status}</option>)}
                  </select>
                </label>
                <label className="field">
                  <span className="field-label">时长（秒）</span>
                  <input
                    className="input"
                    type="number"
                    min={15}
                    max={600}
                    value={draft.durationSec}
                    onChange={(event) => patchDraft({ durationSec: Number(event.target.value) })}
                  />
                </label>
              </div>
            </div>
            <label className="field">
              <span className="field-label">本集梗概 <em>这一集发生了什么</em></span>
              <textarea
                className="input textarea"
                rows={4}
                value={draft.summary}
                onChange={(event) => patchDraft({ summary: event.target.value })}
                placeholder="主角做了什么选择？付出了什么代价？"
              />
            </label>
            <div className="settings-form-grid">
              <label className="field">
                <span className="field-label"><Sparkles size={13} /> 开场钩子</span>
                <textarea
                  className="input textarea"
                  rows={3}
                  value={draft.hook}
                  onChange={(event) => patchDraft({ hook: event.target.value })}
                  placeholder="前 8 秒观众会看到/听到什么异常？"
                />
              </label>
              <label className="field">
                <span className="field-label"><ArrowRight size={13} /> 集尾卡点</span>
                <textarea
                  className="input textarea"
                  rows={3}
                  value={draft.cliffhanger}
                  onChange={(event) => patchDraft({ cliffhanger: event.target.value })}
                  placeholder="最后一句话或最后一个动作是什么？"
                />
              </label>
            </div>
            <div className="modal-footer">
              <div>
                {!isNew ? (
                  confirmDelete ? (
                    <span className="inline-confirm">
                      删除本集及其场景？
                      <button type="button" className="inline-danger" onClick={remove}>确认删除</button>
                      <button type="button" className="inline-cancel" onClick={() => setConfirmDelete(false)}>取消</button>
                    </span>
                  ) : (
                    <button type="button" className="btn btn-danger-ghost btn-sm" onClick={() => setConfirmDelete(true)}>
                      <Trash2 size={14} />
                      删除本集
                    </button>
                  )
                ) : null}
              </div>
              <div className="modal-actions">
                <button type="button" className="btn btn-ghost" onClick={() => setDraft(null)}>取消</button>
                <button type="submit" className="btn btn-primary">{isNew ? '加入分集' : '保存剧集'}</button>
              </div>
            </div>
          </form>
        ) : null}
      </Modal>
    </div>
  )
}
