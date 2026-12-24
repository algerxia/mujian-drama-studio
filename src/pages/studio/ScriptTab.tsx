import { useEffect, useState } from 'react'
import {
  ArrowDown,
  ArrowLeft,
  ArrowRight,
  ArrowUp,
  Check,
  ChevronLeft,
  ChevronRight,
  Clock3,
  Download,
  MapPin,
  Plus,
  Sparkles,
  Trash2,
  Wand2,
} from 'lucide-react'
import type { DialogueLine, Project, Scene } from '../../types'
import {
  episodeScenes,
  formatDuration,
  nextSceneNo,
  nowISO,
  sceneWords,
  uid,
} from '../../lib/utils'
import { downloadFile } from '../../lib/utils'
import { episodeToMarkdown } from '../../lib/export'
import { fileSafeName } from '../../lib/utils'
import { timeOfDayOptions } from '../../lib/options'
import { Badge, EmptyState } from '../../components/ui'
import { useToast } from '../../components/Toast'

interface ScriptTabProps {
  project: Project
  activeEpisodeId?: string
  onSelectEpisode: (episodeId: string) => void
  onUpdateProject: (updater: (project: Project) => Project) => void
  onOpenAI: () => void
}

interface CommitInputProps {
  value: string
  onCommit: (value: string) => void
  placeholder?: string
  multiline?: boolean
  rows?: number
  className?: string
  ariaLabel?: string
  list?: string
}

function CommitInput({
  value,
  onCommit,
  placeholder,
  multiline = false,
  rows = 4,
  className = '',
  ariaLabel,
  list,
}: CommitInputProps) {
  const [draft, setDraft] = useState(value)
  useEffect(() => setDraft(value), [value])

  const commit = () => {
    if (draft !== value) onCommit(draft)
  }

  const common = {
    value: draft,
    onChange: (event: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) =>
      setDraft(event.target.value),
    onBlur: commit,
    placeholder,
    className,
    'aria-label': ariaLabel ?? placeholder,
  }

  if (multiline) {
    return <textarea {...common} rows={rows} />
  }
  return (
    <input
      {...common}
      list={list}
      onKeyDown={(event) => {
        if (event.key === 'Enter') {
          event.currentTarget.blur()
        }
      }}
    />
  )
}

function DialogueEditor({
  line,
  onCommit,
  onDelete,
}: {
  line: DialogueLine
  onCommit: (patch: Partial<DialogueLine>) => void
  onDelete: () => void
}) {
  return (
    <div className="dialogue-editor">
      <div className="dialogue-editor-top">
        <CommitInput
          value={line.character}
          onCommit={(character) => onCommit({ character })}
          placeholder="角色"
          className="dialogue-char-input"
          ariaLabel="台词角色"
          list="character-name-options"
        />
        <CommitInput
          value={line.parenthetical ?? ''}
          onCommit={(parenthetical) => onCommit({ parenthetical })}
          placeholder="表演提示（可选）"
          className="dialogue-paren-input"
          ariaLabel="表演提示"
        />
        <button
          type="button"
          className={`text-btn small${line.kind === 'inner' ? ' active' : ''}`}
          onClick={() => onCommit({ kind: line.kind === 'inner' ? 'spoken' : 'inner' })}
          title="内心OS是画外音，视频里不对口型；真实开口才做口型同步"
        >
          {line.kind === 'inner' ? '内心OS' : '真实开口'}
        </button>
        <button className="icon-btn tiny" onClick={onDelete} aria-label="删除台词">
          <Trash2 size={13} />
        </button>
      </div>
      <CommitInput
        value={line.text}
        onCommit={(text) => onCommit({ text })}
        placeholder="写下这句台词…"
        multiline
        rows={2}
        className="dialogue-text-input"
        ariaLabel="台词内容"
      />
    </div>
  )
}

export function ScriptTab({
  project,
  activeEpisodeId,
  onSelectEpisode,
  onUpdateProject,
  onOpenAI,
}: ScriptTabProps) {
  const episode =
    project.episodes.find((item) => item.id === activeEpisodeId) ?? project.episodes[0]
  const scenes = episode ? episodeScenes(project, episode.id) : []
  const [selectedSceneId, setSelectedSceneId] = useState<string | null>(scenes[0]?.id ?? null)
  const [confirmDelete, setConfirmDelete] = useState(false)
  const toast = useToast()

  useEffect(() => {
    if (!scenes.length) {
      setSelectedSceneId(null)
      return
    }
    if (!selectedSceneId || !scenes.some((scene) => scene.id === selectedSceneId)) {
      setSelectedSceneId(scenes[0].id)
    }
  }, [scenes, selectedSceneId])

  useEffect(() => {
    setConfirmDelete(false)
  }, [selectedSceneId])

  const selectedScene = scenes.find((scene) => scene.id === selectedSceneId) ?? scenes[0]
  const totalWords = scenes.reduce((sum, scene) => sum + sceneWords(scene), 0)
  const episodeIndex = project.episodes.findIndex((item) => item.id === episode?.id)

  if (!episode) {
    return (
      <div className="tab-enter">
        <EmptyState
          icon={<Sparkles size={24} />}
          title="还没有剧集"
          description="先到分集大纲建一集，再回来写第一场戏。"
        />
      </div>
    )
  }

  const updateScene = (sceneId: string, patch: Partial<Scene>, activity?: string) => {
    onUpdateProject((current) => ({
      ...current,
      scenes: current.scenes.map((scene) =>
        scene.id === sceneId ? { ...scene, ...patch } : scene,
      ),
      updatedAt: nowISO(),
      ...(activity
        ? {
            activity: [
              { id: uid('a'), type: 'script' as const, text: activity, time: '刚刚' },
              ...current.activity,
            ],
          }
        : {}),
    }))
  }

  const addScene = () => {
    const no = nextSceneNo(project, episode.id)
    const newScene: Scene = {
      id: uid('s'),
      episodeId: episode.id,
      no,
      title: '未命名场景',
      interior: '内',
      location: '场景地点',
      timeOfDay: '夜',
      action: '',
      dialogue: [],
      notes: '',
    }
    onUpdateProject((current) => ({
      ...current,
      scenes: [...current.scenes, newScene],
      episodes: current.episodes.map((item) =>
        item.id === episode.id && item.status === '大纲'
          ? { ...item, status: '剧本' as const }
          : item,
      ),
      updatedAt: nowISO(),
      activity: [
        {
          id: uid('a'),
          type: 'script',
          text: `为第 ${episode.number} 集新增第 ${no} 场`,
          time: '刚刚',
        },
        ...current.activity,
      ],
    }))
    setSelectedSceneId(newScene.id)
    toast.notify('新场景已创建', `第 ${episode.number} 集 · 第 ${no} 场`)
  }

  const deleteScene = (sceneId: string) => {
    const scene = scenes.find((item) => item.id === sceneId)
    if (!scene) return
    onUpdateProject((current) => ({
      ...current,
      scenes: current.scenes.filter((item) => item.id !== sceneId),
      shots: current.shots.filter((shot) => shot.sceneId !== sceneId),
      updatedAt: nowISO(),
      activity: [
        {
          id: uid('a'),
          type: 'script',
          text: `删除了第 ${episode.number} 集第 ${scene.no} 场`,
          time: '刚刚',
        },
        ...current.activity,
      ],
    }))
    const remaining = scenes.filter((item) => item.id !== sceneId)
    setSelectedSceneId(remaining[0]?.id ?? null)
    setConfirmDelete(false)
    toast.notify('场景已删除')
  }

  const addDialogue = () => {
    if (!selectedScene) return
    const character = project.characters[0]?.name ?? '角色'
    const line: DialogueLine = { id: uid('l'), character, text: '' }
    updateScene(selectedScene.id, { dialogue: [...selectedScene.dialogue, line] })
  }

  const updateDialogue = (lineId: string, patch: Partial<DialogueLine>) => {
    if (!selectedScene) return
    updateScene(selectedScene.id, {
      dialogue: selectedScene.dialogue.map((line) =>
        line.id === lineId ? { ...line, ...patch } : line,
      ),
    })
  }

  const deleteDialogue = (lineId: string) => {
    if (!selectedScene) return
    updateScene(selectedScene.id, {
      dialogue: selectedScene.dialogue.filter((line) => line.id !== lineId),
    })
  }

  const exportEpisode = () => {
    downloadFile(
      `${fileSafeName(project.title)}-第${episode.number}集.md`,
      episodeToMarkdown(project, episode),
      'text/markdown;charset=utf-8',
    )
    toast.notify('本集剧本已导出', `第 ${episode.number} 集 · ${episode.title}`)
  }

  const goEpisode = (direction: -1 | 1) => {
    const target = project.episodes[episodeIndex + direction]
    if (target) onSelectEpisode(target.id)
  }

  return (
    <div className="script-tab tab-enter">
      <div className="script-toolbar">
        <div className="script-toolbar-left">
          <div className="episode-switcher">
            <button className="icon-btn" onClick={() => goEpisode(-1)} disabled={episodeIndex <= 0} aria-label="上一集">
              <ChevronLeft size={16} />
            </button>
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
            <button
              className="icon-btn"
              onClick={() => goEpisode(1)}
              disabled={episodeIndex >= project.episodes.length - 1}
              aria-label="下一集"
            >
              <ChevronRight size={16} />
            </button>
          </div>
          <Badge tone={episode.status === '完成' ? 'green' : 'amber'}>{episode.status}</Badge>
        </div>
        <div className="script-toolbar-stats">
          <span>{scenes.length} 场</span>
          <span>{totalWords.toLocaleString()} 字</span>
          <span><Clock3 size={12} /> {formatDuration(episode.durationSec)}</span>
          <span className="autosave-note"><Check size={12} /> 自动保存</span>
        </div>
        <div className="script-toolbar-actions">
          <button className="btn btn-ai btn-sm" onClick={onOpenAI}>
            <Wand2 size={14} />
            AI 续写
          </button>
          <button className="btn btn-outline btn-sm" onClick={exportEpisode}>
            <Download size={14} />
            导出本集
          </button>
        </div>
      </div>

      <div className="script-workspace">
        <aside className="script-scenes">
          <div className="script-scenes-head">
            <span className="eyebrow">SCENES / 场景</span>
            <span className="script-scenes-count">{scenes.length}</span>
          </div>
          <div className="scene-nav-list">
            {scenes.map((scene) => (
              <button
                key={scene.id}
                className={`scene-nav-item ${scene.id === selectedScene?.id ? 'is-active' : ''}`}
                onClick={() => setSelectedSceneId(scene.id)}
              >
                <span className="scene-nav-no">{String(scene.no).padStart(2, '0')}</span>
                <span className="scene-nav-copy">
                  <strong>{scene.title}</strong>
                  <small>{scene.interior} · {scene.location}</small>
                </span>
                <span className="scene-nav-words">{sceneWords(scene)}</span>
              </button>
            ))}
          </div>
          <button className="script-add-scene" onClick={addScene}>
            <Plus size={14} />
            新增场景
          </button>
          <div className="script-scenes-foot">
            <div>
              <span>本集钩子</span>
              <p>{episode.hook || '尚未填写'}</p>
            </div>
            <div>
              <span>集尾卡点</span>
              <p>{episode.cliffhanger || '尚未填写'}</p>
            </div>
          </div>
        </aside>

        <main className="script-paper-wrap">
          <div className="script-paper">
            <div className="script-page-top">
              <span className="script-page-brand">幕间 · 剧本稿</span>
              <span className="script-page-draft">DRAFT / {episode.status}</span>
            </div>
            <header className="script-page-head">
              <h1>《{project.title}》</h1>
              <h2>第 {episode.number} 集 · {episode.title}</h2>
              <div className="script-page-meta">
                <span>{project.format}</span>
                <span>{formatDuration(episode.durationSec)}</span>
                <span>{project.genres.join(' / ')}</span>
              </div>
            </header>

            {episode.hook ? (
              <div className="script-page-hook">
                <span>本集钩子</span>
                <p>{episode.hook}</p>
              </div>
            ) : null}

            <div className="script-page-scenes">
              {scenes.map((scene) => (
                <section
                  className={`script-scene ${scene.id === selectedScene?.id ? 'is-selected' : ''}`}
                  key={scene.id}
                  onClick={() => setSelectedSceneId(scene.id)}
                  role="button"
                  tabIndex={0}
                  onKeyDown={(event) => {
                    if (event.key === 'Enter') setSelectedSceneId(scene.id)
                  }}
                >
                  <div className="script-scene-heading">
                    <span className="script-scene-no">{String(scene.no).padStart(2, '0')}</span>
                    <span>{scene.interior}　{scene.location}</span>
                    <span>{scene.timeOfDay}</span>
                  </div>
                  <h3>{scene.title}</h3>
                  {scene.action
                    ? scene.action.split('\n').map((paragraph, index) => (
                        <p className="script-action" key={index}>{paragraph}</p>
                      ))
                    : <p className="script-action script-placeholder">还没有写场景动作。</p>}
                  <div className="script-dialogue">
                    {scene.dialogue.map((line) => (
                      <div className="script-line" key={line.id}>
                        <div className="script-character">
                          {line.character}
                          {line.kind === 'inner' ? <span className="dialogue-kind">内心OS</span> : null}
                          {line.kind === 'voiceover' ? <span className="dialogue-kind">画外音</span> : null}
                        </div>
                        {line.parenthetical ? (
                          <div className="script-parenthetical">（{line.parenthetical}）</div>
                        ) : null}
                        <p className="script-line-text">{line.text || '……'}</p>
                      </div>
                    ))}
                    {!scene.dialogue.length ? (
                      <p className="script-placeholder small">本场还没有对白。选中场景后，在右侧添加。</p>
                    ) : null}
                  </div>
                  {scene.notes ? (
                    <div className="script-scene-note">
                      <span>注</span>
                      <p>{scene.notes}</p>
                    </div>
                  ) : null}
                </section>
              ))}
              {!scenes.length ? (
                <div className="script-empty-paper">
                  <span>SCENE 01</span>
                  <h3>这一集还是一张白纸。</h3>
                  <p>先写第一场戏。你只需要知道：谁进来，想要什么，什么阻止了他。</p>
                  <button className="btn btn-primary" onClick={addScene}>
                    <Plus size={15} />
                    写下第一场
                  </button>
                </div>
              ) : null}
            </div>

            {scenes.length ? (
              <button className="script-paper-add" onClick={addScene}>
                <Plus size={14} />
                在本集末尾新增一场
              </button>
            ) : null}

            <footer className="script-page-foot">
              <span>{project.title} · 第 {episode.number} 集</span>
              <span>{totalWords.toLocaleString()} 字 · {scenes.length} 场</span>
            </footer>
          </div>
        </main>

        <aside className="script-inspector">
          {selectedScene ? (
            <>
              <div className="inspector-head">
                <div>
                  <span className="eyebrow">SCENE EDITOR</span>
                  <h3>场景 {String(selectedScene.no).padStart(2, '0')}</h3>
                </div>
                <div className="inspector-nav">
                  <button
                    className="icon-btn tiny"
                    disabled={scenes[0]?.id === selectedScene.id}
                    onClick={() => {
                      const index = scenes.findIndex((scene) => scene.id === selectedScene.id)
                      if (index > 0) setSelectedSceneId(scenes[index - 1].id)
                    }}
                    aria-label="上一场"
                  >
                    <ArrowUp size={14} />
                  </button>
                  <button
                    className="icon-btn tiny"
                    onClick={() => {
                      const index = scenes.findIndex((scene) => scene.id === selectedScene.id)
                      if (index >= 0 && index < scenes.length - 1) setSelectedSceneId(scenes[index + 1].id)
                    }}
                    disabled={scenes[scenes.length - 1]?.id === selectedScene.id}
                    aria-label="下一场"
                  >
                    <ArrowDown size={14} />
                  </button>
                </div>
              </div>
              <div className="inspector-body">
                <label className="field">
                  <span className="field-label">场景标题</span>
                  <CommitInput
                    value={selectedScene.title}
                    onCommit={(title) => updateScene(selectedScene.id, { title })}
                    placeholder="这一场叫什么"
                    className="input"
                  />
                </label>
                <div className="inspector-row">
                  <div className="field">
                    <span className="field-label">内外景</span>
                    <div className="segmented mini">
                      {(['内', '外'] as const).map((item) => (
                        <button
                          key={item}
                          className={selectedScene.interior === item ? 'is-active' : ''}
                          onClick={() => updateScene(selectedScene.id, { interior: item })}
                        >
                          {item}景
                        </button>
                      ))}
                    </div>
                  </div>
                  <label className="field">
                    <span className="field-label">时间</span>
                    <select
                      className="input select select-compact"
                      value={selectedScene.timeOfDay}
                      onChange={(event) => updateScene(selectedScene.id, { timeOfDay: event.target.value })}
                    >
                      {Array.from(new Set([selectedScene.timeOfDay, ...timeOfDayOptions])).map((item) => (
                        <option key={item}>{item}</option>
                      ))}
                    </select>
                  </label>
                </div>
                <label className="field">
                  <span className="field-label"><MapPin size={12} /> 地点</span>
                  <CommitInput
                    value={selectedScene.location}
                    onCommit={(location) => updateScene(selectedScene.id, { location })}
                    placeholder="场景地点"
                    className="input"
                  />
                </label>
                <label className="field">
                  <span className="field-label">场景动作</span>
                  <CommitInput
                    value={selectedScene.action}
                    onCommit={(action) => updateScene(selectedScene.id, { action })}
                    placeholder="人物在做什么？镜头看到什么？"
                    multiline
                    rows={7}
                    className="input textarea"
                  />
                </label>
                <label className="field">
                  <span className="field-label">导演 / 表演备注</span>
                  <CommitInput
                    value={selectedScene.notes}
                    onCommit={(notes) => updateScene(selectedScene.id, { notes })}
                    placeholder="给导演或演员的提示"
                    multiline
                    rows={3}
                    className="input textarea"
                  />
                </label>

                <div className="inspector-dialogue-head">
                  <div>
                    <span className="field-label">对白</span>
                    <em>{selectedScene.dialogue.length} 句</em>
                  </div>
                  <button className="text-btn small" onClick={addDialogue}>
                    <Plus size={13} />
                    加台词
                  </button>
                </div>
                <datalist id="character-name-options">
                  {project.characters.map((character) => (
                    <option key={character.id} value={character.name} />
                  ))}
                </datalist>
                <div className="dialogue-editor-list">
                  {selectedScene.dialogue.map((line) => (
                    <DialogueEditor
                      key={line.id}
                      line={line}
                      onCommit={(patch) => updateDialogue(line.id, patch)}
                      onDelete={() => deleteDialogue(line.id)}
                    />
                  ))}
                  {!selectedScene.dialogue.length ? (
                    <button className="dialogue-empty" onClick={addDialogue}>
                      <Plus size={14} />
                      添加第一句台词
                    </button>
                  ) : null}
                </div>

                <div className="inspector-danger">
                  {confirmDelete ? (
                    <div className="inline-confirm">
                      删除第 {selectedScene.no} 场？
                      <button className="inline-danger" onClick={() => deleteScene(selectedScene.id)}>确认删除</button>
                      <button className="inline-cancel" onClick={() => setConfirmDelete(false)}>取消</button>
                    </div>
                  ) : (
                    <button className="btn btn-danger-ghost btn-sm" onClick={() => setConfirmDelete(true)}>
                      <Trash2 size={13} />
                      删除本场
                    </button>
                  )}
                </div>
              </div>
            </>
          ) : (
            <div className="inspector-empty">
              <Sparkles size={20} />
              <p>选择一场戏，开始编辑场景、动作与对白。</p>
            </div>
          )}
        </aside>
      </div>
    </div>
  )
}
