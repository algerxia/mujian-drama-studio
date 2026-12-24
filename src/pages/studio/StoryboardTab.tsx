import { useState } from 'react'
import {
  Camera,
  Clapperboard,
  Clock3,
  Download,
  Grid2X2,
  List,
  Pencil,
  Plus,
  Trash2,
  Wand2,
} from 'lucide-react'
import type { Project, Shot, ShotStatus } from '../../types'
import {
  cameraAngles,
  cameraMoves,
  shotSizes,
  shotStatuses,
} from '../../lib/options'
import {
  episodeScenes,
  episodeShots,
  formatDuration,
  nextShotNo,
  nowISO,
  shotRuntime,
  statusTone,
  uid,
} from '../../lib/utils'
import { downloadFile } from '../../lib/utils'
import { fileSafeName } from '../../lib/utils'
import { storyboardToCSV } from '../../lib/export'
import { Badge, EmptyState, Modal } from '../../components/ui'
import { useToast } from '../../components/Toast'

interface StoryboardTabProps {
  project: Project
  activeEpisodeId?: string
  onSelectEpisode: (episodeId: string) => void
  onUpdateProject: (updater: (project: Project) => Project) => void
  onOpenAI: () => void
  onOpenScript: (episodeId: string) => void
}

function frameSizeClass(size: string): string {
  if (size === '特写' || size === '大特写') return 'close'
  if (size === '近景') return 'near'
  if (size === '全景' || size === '远景' || size === '大远景') return 'wide'
  return 'medium'
}

export function StoryboardTab({
  project,
  activeEpisodeId,
  onSelectEpisode,
  onUpdateProject,
  onOpenAI,
  onOpenScript,
}: StoryboardTabProps) {
  const episode =
    project.episodes.find((item) => item.id === activeEpisodeId) ?? project.episodes[0]
  const shots = episode ? episodeShots(project, episode.id) : []
  const scenes = episode ? episodeScenes(project, episode.id) : []
  const [view, setView] = useState<'board' | 'table'>('board')
  const [filter, setFilter] = useState<'全部' | ShotStatus>('全部')
  const [draft, setDraft] = useState<Shot | null>(null)
  const [isNew, setIsNew] = useState(false)
  const [confirmDelete, setConfirmDelete] = useState(false)
  const toast = useToast()

  if (!episode) {
    return (
      <div className="tab-enter">
        <EmptyState icon={<Clapperboard size={24} />} title="还没有剧集" description="先建立分集大纲，再开始设计镜头。" />
      </div>
    )
  }

  const filtered = shots.filter((shot) => filter === '全部' || shot.status === filter)
  const runtime = shotRuntime(shots)
  const average = shots.length ? Math.round(runtime / shots.length) : 0
  const confirmed = shots.filter((shot) => shot.status !== '待分镜').length
  const sceneName = (sceneId: string) =>
    scenes.find((scene) => scene.id === sceneId)?.title ?? '未关联场景'

  const openNew = () => {
    if (!scenes.length) {
      toast.info('先写一场戏', '分镜需要挂在具体场景下。')
      return
    }
    setDraft({
      id: uid('sh'),
      episodeId: episode.id,
      sceneId: scenes[0].id,
      no: nextShotNo(project, episode.id),
      size: '中景',
      angle: '平视',
      movement: '固定',
      duration: 4,
      description: '',
      dialogue: '',
      sfx: '',
      status: '待分镜',
    })
    setIsNew(true)
    setConfirmDelete(false)
  }

  const openEdit = (shot: Shot) => {
    setDraft(JSON.parse(JSON.stringify(shot)) as Shot)
    setIsNew(false)
    setConfirmDelete(false)
  }

  const patchDraft = (patch: Partial<Shot>) => {
    setDraft((current) => (current ? { ...current, ...patch } : current))
  }

  const save = (event: React.FormEvent) => {
    event.preventDefault()
    if (!draft) return
    const shot: Shot = {
      ...draft,
      description: draft.description.trim() || '待补充画面描述',
      duration: Math.max(1, Math.min(120, Number(draft.duration) || 4)),
    }
    onUpdateProject((current) => ({
      ...current,
      shots: isNew
        ? [...current.shots, shot]
        : current.shots.map((item) => (item.id === shot.id ? shot : item)),
      episodes: current.episodes.map((item) =>
        item.id === episode.id && item.status === '剧本'
          ? { ...item, status: '分镜' as const }
          : item,
      ),
      updatedAt: nowISO(),
      activity: [
        {
          id: uid('a'),
          type: 'shot',
          text: `${isNew ? '新增' : '更新'}第 ${episode.number} 集镜头 ${shot.no}`,
          time: '刚刚',
        },
        ...current.activity,
      ],
    }))
    toast.notify(isNew ? '镜头已加入分镜板' : '镜头已更新', `SH-${String(shot.no).padStart(2, '0')}`)
    setDraft(null)
  }

  const remove = () => {
    if (!draft) return
    onUpdateProject((current) => ({
      ...current,
      shots: current.shots.filter((shot) => shot.id !== draft.id),
      updatedAt: nowISO(),
      activity: [
        {
          id: uid('a'),
          type: 'shot',
          text: `删除了第 ${episode.number} 集镜头 ${draft.no}`,
          time: '刚刚',
        },
        ...current.activity,
      ],
    }))
    toast.notify('镜头已删除')
    setDraft(null)
    setConfirmDelete(false)
  }

  const changeStatus = (shot: Shot, status: ShotStatus) => {
    onUpdateProject((current) => ({
      ...current,
      shots: current.shots.map((item) => (item.id === shot.id ? { ...item, status } : item)),
      updatedAt: nowISO(),
    }))
  }

  const exportCSV = () => {
    downloadFile(
      `${fileSafeName(project.title)}-第${episode.number}集-分镜.csv`,
      `\ufeff${storyboardToCSV(project, episode)}`,
      'text/csv;charset=utf-8',
    )
    toast.notify('分镜表已导出', 'CSV 已开始下载')
  }

  return (
    <div className="storyboard-tab tab-enter">
      <div className="tab-head storyboard-head">
        <div>
          <span className="eyebrow">STORYBOARD / 分镜设计</span>
          <h2>先让镜头说话。</h2>
          <p>景别、角度、运镜与时长，决定观众在这一秒看见什么。</p>
        </div>
        <div className="tab-head-actions">
          <button className="btn btn-ai" onClick={onOpenAI}>
            <Wand2 size={15} />
            AI 构思镜头
          </button>
          <button className="btn btn-primary" onClick={openNew}>
            <Plus size={16} />
            新增镜头
          </button>
        </div>
      </div>

      <div className="storyboard-stats">
        <div className="storyboard-episode">
          <span className="eyebrow">CURRENT EPISODE</span>
          <select
            value={episode.id}
            onChange={(event) => onSelectEpisode(event.target.value)}
            aria-label="选择剧集"
          >
            {project.episodes.map((item) => (
              <option key={item.id} value={item.id}>
                第 {item.number} 集 · {item.title}
              </option>
            ))}
          </select>
          <span className="storyboard-scene-count">{scenes.length} 场 · {shots.length} 镜</span>
        </div>
        <div className="storyboard-stat">
          <span>镜头总数</span>
          <strong>{shots.length}</strong>
        </div>
        <div className="storyboard-stat">
          <span>预计时长</span>
          <strong>{formatDuration(runtime)}</strong>
        </div>
        <div className="storyboard-stat">
          <span>平均镜长</span>
          <strong>{average}s</strong>
        </div>
        <div className="storyboard-stat progress-stat">
          <span>已确认</span>
          <strong>{confirmed} / {shots.length}</strong>
          <div className="bar-track"><span style={{ width: `${shots.length ? (confirmed / shots.length) * 100 : 0}%` }} /></div>
        </div>
      </div>

      <div className="storyboard-tools">
        <div className="filter-tabs">
          {(['全部', ...shotStatuses] as const).map((status) => (
            <button
              key={status}
              className={`filter-tab ${filter === status ? 'is-active' : ''}`}
              onClick={() => setFilter(status)}
            >
              {status}
              <span>{status === '全部' ? shots.length : shots.filter((shot) => shot.status === status).length}</span>
            </button>
          ))}
        </div>
        <div className="view-tools">
          <div className="view-toggle">
            <button className={view === 'board' ? 'is-active' : ''} onClick={() => setView('board')} title="分镜板">
              <Grid2X2 size={15} />
            </button>
            <button className={view === 'table' ? 'is-active' : ''} onClick={() => setView('table')} title="表格">
              <List size={15} />
            </button>
          </div>
          <button className="btn btn-outline btn-sm" onClick={exportCSV} disabled={!shots.length}>
            <Download size={14} />
            导出 CSV
          </button>
        </div>
      </div>

      {view === 'board' ? (
        <div className={`shot-board ${project.format === '横屏' ? 'is-landscape' : ''}`}>
          {filtered.map((shot, index) => (
            <article className="shot-card" key={shot.id}>
              <button
                className={`shot-frame frame-tone-${(shot.no % 5) + 1} ${project.format === '横屏' ? 'landscape' : ''}`}
                onClick={() => openEdit(shot)}
                aria-label={`编辑镜头 ${shot.no}`}
              >
                <span className="frame-grid" />
                <span className="frame-corner tl" />
                <span className="frame-corner tr" />
                <span className="frame-corner bl" />
                <span className="frame-corner br" />
                <span className="frame-index">SH-{String(shot.no).padStart(2, '0')}</span>
                <span className="frame-size">{shot.size}</span>
                <span className={`frame-subject ${frameSizeClass(shot.size)}`} />
                {shot.no % 3 === 0 ? <span className="frame-second" /> : null}
                {['全景', '远景', '大远景'].includes(shot.size) ? <span className="frame-horizon" /> : null}
                <span className="frame-caption">{shot.description}</span>
                <span className="frame-play"><Camera size={14} /></span>
              </button>
              <div className="shot-card-body">
                <div className="shot-card-top">
                  <strong>SH-{String(shot.no).padStart(2, '0')}</strong>
                  <Badge tone={statusTone(shot.status)}>{shot.status}</Badge>
                </div>
                <p className="shot-description">{shot.description}</p>
                <div className="shot-specs">
                  <span>{shot.angle}</span>
                  <span>{shot.movement}</span>
                  <span><Clock3 size={11} /> {shot.duration}s</span>
                </div>
                {shot.dialogue ? <p className="shot-dialogue">「{shot.dialogue}」</p> : null}
                <div className="shot-card-foot">
                  <span className="shot-scene">{sceneName(shot.sceneId)}</span>
                  <select
                    className={`status-select mini tone-${statusTone(shot.status)}`}
                    value={shot.status}
                    onChange={(event) => changeStatus(shot, event.target.value as ShotStatus)}
                    aria-label={`镜头 ${shot.no} 状态`}
                  >
                    {shotStatuses.map((status) => <option key={status}>{status}</option>)}
                  </select>
                </div>
              </div>
            </article>
          ))}

          {!filtered.length ? (
            <div className="shot-empty">
              <Clapperboard size={25} />
              <h3>{shots.length ? '这个状态下还没有镜头' : '镜头板还是空的'}</h3>
              <p>{shots.length ? '切换筛选查看其他镜头。' : '从第一颗镜头开始，把这一集拆成可拍摄的单元。'}</p>
              {!shots.length ? (
                <div className="shot-empty-actions">
                  <button className="btn btn-outline btn-sm" onClick={() => onOpenScript(episode.id)}>先写剧本</button>
                  {scenes.length ? <button className="btn btn-primary btn-sm" onClick={openNew}><Plus size={14} />新增镜头</button> : null}
                </div>
              ) : null}
            </div>
          ) : (
            <button className="shot-add-card" onClick={openNew}>
              <span><Plus size={19} /></span>
              <strong>继续拆镜头</strong>
              <small>下一镜 · SH-{String(nextShotNo(project, episode.id)).padStart(2, '0')}</small>
            </button>
          )}
        </div>
      ) : (
        <div className="shot-table-wrap">
          <table className="shot-table">
            <thead>
              <tr>
                <th>镜号</th>
                <th>场景</th>
                <th>景别 / 运镜</th>
                <th>时长</th>
                <th>画面描述</th>
                <th>台词</th>
                <th>状态</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {filtered.map((shot) => (
                <tr key={shot.id} onClick={() => openEdit(shot)}>
                  <td className="mono">SH-{String(shot.no).padStart(2, '0')}</td>
                  <td>{sceneName(shot.sceneId)}</td>
                  <td>{shot.size} · {shot.angle} · {shot.movement}</td>
                  <td className="mono">{shot.duration}s</td>
                  <td className="table-description">{shot.description}</td>
                  <td className="table-dialogue">{shot.dialogue || '—'}</td>
                  <td><Badge tone={statusTone(shot.status)}>{shot.status}</Badge></td>
                  <td><button className="icon-btn tiny" aria-label="编辑镜头"><Pencil size={13} /></button></td>
                </tr>
              ))}
            </tbody>
          </table>
          {!filtered.length ? (
            <div className="table-empty">
              <Clapperboard size={22} />
              <p>没有符合筛选条件的镜头。</p>
            </div>
          ) : null}
        </div>
      )}

      <Modal
        open={Boolean(draft)}
        onClose={() => setDraft(null)}
        eyebrow={isNew ? 'NEW SHOT' : `SHOT ${String(draft?.no ?? 0).padStart(2, '0')}`}
        title={isNew ? '设计一颗新镜头' : `编辑镜头 SH-${String(draft?.no ?? 0).padStart(2, '0')}`}
        subtitle="想清楚观众该先看见什么，再决定景别与运镜。"
        size="lg"
      >
        {draft ? (
          <form className="shot-form" onSubmit={save}>
            <div className="settings-form-grid">
              <label className="field">
                <span className="field-label">所属场景</span>
                <select className="input select" value={draft.sceneId} onChange={(event) => patchDraft({ sceneId: event.target.value })}>
                  {scenes.map((scene) => (
                    <option key={scene.id} value={scene.id}>第 {scene.no} 场 · {scene.title}</option>
                  ))}
                </select>
              </label>
              <label className="field">
                <span className="field-label">状态</span>
                <select className="input select" value={draft.status} onChange={(event) => patchDraft({ status: event.target.value as ShotStatus })}>
                  {shotStatuses.map((status) => <option key={status}>{status}</option>)}
                </select>
              </label>
            </div>
            <div className="settings-form-grid three">
              <label className="field">
                <span className="field-label">景别</span>
                <select className="input select" value={draft.size} onChange={(event) => patchDraft({ size: event.target.value })}>
                  {shotSizes.map((size) => <option key={size}>{size}</option>)}
                </select>
              </label>
              <label className="field">
                <span className="field-label">角度</span>
                <select className="input select" value={draft.angle} onChange={(event) => patchDraft({ angle: event.target.value })}>
                  {cameraAngles.map((angle) => <option key={angle}>{angle}</option>)}
                </select>
              </label>
              <label className="field">
                <span className="field-label">运镜</span>
                <select className="input select" value={draft.movement} onChange={(event) => patchDraft({ movement: event.target.value })}>
                  {cameraMoves.map((move) => <option key={move}>{move}</option>)}
                </select>
              </label>
            </div>
            <div className="settings-form-grid">
              <label className="field">
                <span className="field-label">时长（秒）</span>
                <input
                  className="input"
                  type="number"
                  min={1}
                  max={120}
                  value={draft.duration}
                  onChange={(event) => patchDraft({ duration: Number(event.target.value) })}
                />
              </label>
              <div className="shot-form-hint">
                <span>预计累计</span>
                <strong>{formatDuration(shotRuntime(shots.filter((shot) => shot.id !== draft.id)) + draft.duration)}</strong>
                <small>含本镜的整集镜头时长</small>
              </div>
            </div>
            <label className="field">
              <span className="field-label">画面描述</span>
              <textarea
                className="input textarea"
                rows={4}
                value={draft.description}
                onChange={(event) => patchDraft({ description: event.target.value })}
                placeholder="画面里有什么？人物在画面的哪个位置？光从哪里来？"
                autoFocus
              />
            </label>
            <div className="settings-form-grid">
              <label className="field">
                <span className="field-label">台词 / 旁白</span>
                <textarea className="input textarea" rows={3} value={draft.dialogue} onChange={(event) => patchDraft({ dialogue: event.target.value })} placeholder="这一镜里听见什么" />
              </label>
              <label className="field">
                <span className="field-label">音效 / 音乐</span>
                <textarea className="input textarea" rows={3} value={draft.sfx} onChange={(event) => patchDraft({ sfx: event.target.value })} placeholder="雨声、心跳、突然的静音…" />
              </label>
            </div>
            <div className="modal-footer">
              <div>
                {!isNew ? (
                  confirmDelete ? (
                    <span className="inline-confirm">
                      删除这颗镜头？
                      <button type="button" className="inline-danger" onClick={remove}>确认删除</button>
                      <button type="button" className="inline-cancel" onClick={() => setConfirmDelete(false)}>取消</button>
                    </span>
                  ) : (
                    <button type="button" className="btn btn-danger-ghost btn-sm" onClick={() => setConfirmDelete(true)}>
                      <Trash2 size={14} />
                      删除镜头
                    </button>
                  )
                ) : null}
              </div>
              <div className="modal-actions">
                <button type="button" className="btn btn-ghost" onClick={() => setDraft(null)}>取消</button>
                <button type="submit" className="btn btn-primary">{isNew ? '加入分镜板' : '保存镜头'}</button>
              </div>
            </div>
          </form>
        ) : null}
      </Modal>
    </div>
  )
}
