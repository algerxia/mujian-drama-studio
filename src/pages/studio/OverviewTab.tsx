import { useEffect, useState } from 'react'
import {
  ArrowRight,
  ArrowUpRight,
  BookOpen,
  Clapperboard,
  Film,
  ListTree,
  PenLine,
  Sparkles,
  Users,
  Wand2,
} from 'lucide-react'
import type { Project, StudioTab } from '../../types'
import {
  episodeScenes,
  formatRelative,
  projectWordCount,
  scriptedEpisodes,
  statusTone,
  storyboardEpisodes,
} from '../../lib/utils'
import { Badge, ProgressRing } from '../../components/ui'

interface OverviewTabProps {
  project: Project
  onOpenTab: (tab: StudioTab) => void
  onOpenScene: (episodeId: string) => void
  onOpenAI: () => void
  onUpdateProject: (updater: (project: Project) => Project) => void
}

const activityIcons = {
  script: PenLine,
  character: Users,
  outline: ListTree,
  shot: Film,
  create: Sparkles,
}

export function OverviewTab({
  project,
  onOpenTab,
  onOpenScene,
  onOpenAI,
  onUpdateProject,
}: OverviewTabProps) {
  const [note, setNote] = useState(project.notes)

  useEffect(() => setNote(project.notes), [project.id, project.notes])

  const bibleFilled = [
    project.bible.theme,
    project.bible.world,
    project.bible.conflict,
    project.bible.audience,
    project.bible.tone,
    project.bible.visualStyle,
    project.synopsis,
    project.logline,
  ].filter(Boolean).length
  const bibleProgress = Math.round((bibleFilled / 8) * 100)
  const characterProgress = Math.min(100, Math.round((project.characters.length / 5) * 100))
  const episodeProgress = Math.min(
    100,
    Math.round((project.episodes.length / Math.max(1, project.episodesPlanned)) * 100),
  )
  const scripted = scriptedEpisodes(project.episodes)
  const scriptProgress = Math.min(100, Math.round((scripted / Math.max(1, project.episodes.length)) * 100))
  const storyboarded = storyboardEpisodes(project.episodes)
  const storyboardProgress = Math.min(
    100,
    Math.round((storyboarded / Math.max(1, project.episodes.length)) * 100),
  )
  const totalWords = projectWordCount(project)
  const firstUnfinished =
    project.episodes.find((episode) => episode.status === '剧本') ??
    project.episodes.find((episode) => episode.status === '大纲') ??
    project.episodes[0]

  const stages: {
    key: string
    title: string
    count: string
    progress: number
    tab: StudioTab
    icon: typeof BookOpen
  }[] = [
    { key: 'bible', title: '故事圣经', count: `${bibleFilled} / 8 项`, progress: bibleProgress, tab: 'bible', icon: BookOpen },
    { key: 'characters', title: '核心人物', count: `${project.characters.length} 人`, progress: characterProgress, tab: 'characters', icon: Users },
    { key: 'episodes', title: '分集大纲', count: `${project.episodes.length} / ${project.episodesPlanned} 集`, progress: episodeProgress, tab: 'episodes', icon: ListTree },
    { key: 'script', title: '剧本初稿', count: `${scripted} 集`, progress: scriptProgress, tab: 'script', icon: PenLine },
    { key: 'storyboard', title: '分镜设计', count: `${storyboarded} 集`, progress: storyboardProgress, tab: 'storyboard', icon: Clapperboard },
  ]

  const saveNote = () => {
    if (note === project.notes) return
    onUpdateProject((current) => ({
      ...current,
      notes: note,
      updatedAt: new Date().toISOString(),
      activity: [
        {
          id: `a-${Date.now()}`,
          type: 'script',
          text: '更新了创作手记',
          time: '刚刚',
        },
        ...current.activity,
      ],
    }))
  }

  return (
    <div className="overview-tab tab-enter">
      <div className="overview-grid">
        <div className="overview-main">
          <section className="studio-panel journey-panel">
            <div className="studio-panel-head">
              <div>
                <span className="eyebrow">PRODUCTION PIPELINE</span>
                <h2>创作旅程</h2>
              </div>
              <span className="panel-note">从故事到镜头，5 个关键阶段</span>
            </div>
            <div className="pipeline">
              {stages.map((stage, index) => {
                const Icon = stage.icon
                const done = stage.progress >= 100
                return (
                  <button key={stage.key} className="pipeline-step" onClick={() => onOpenTab(stage.tab)}>
                    <span className={`pipeline-index ${done ? 'is-done' : ''}`}>
                      {done ? '✓' : `0${index + 1}`}
                    </span>
                    <span className="pipeline-icon"><Icon size={16} /></span>
                    <span className="pipeline-title">{stage.title}</span>
                    <span className="pipeline-count">{stage.count}</span>
                    <span className="pipeline-bar">
                      <span style={{ width: `${Math.max(3, stage.progress)}%` }} />
                    </span>
                    <span className="pipeline-percent">{stage.progress}%</span>
                  </button>
                )
              })}
            </div>
          </section>

          <section className="studio-panel characters-panel">
            <div className="studio-panel-head">
              <div>
                <span className="eyebrow">CAST / 人物</span>
                <h2>走进故事的人</h2>
              </div>
              <button className="text-btn" onClick={() => onOpenTab('characters')}>
                全部角色 <ArrowRight size={14} />
              </button>
            </div>
            <div className="character-strip">
              {project.characters.slice(0, 4).map((character) => (
                <button
                  key={character.id}
                  className="character-mini"
                  onClick={() => onOpenTab('characters')}
                >
                  <span
                    className="character-mini-avatar"
                    style={{
                      background: `radial-gradient(circle at 30% 20%, ${character.color}66, ${character.color}18)`,
                      borderColor: `${character.color}55`,
                    }}
                  >
                    {character.name.slice(0, 1)}
                  </span>
                  <span className="character-mini-copy">
                    <span className="character-mini-name">
                      {character.name}
                      <em>{character.role}</em>
                    </span>
                    <span className="character-mini-quote">「{character.quote}」</span>
                  </span>
                </button>
              ))}
              {!project.characters.length ? (
                <button className="character-add" onClick={() => onOpenTab('characters')}>
                  <Users size={18} />
                  添加第一个角色
                </button>
              ) : null}
            </div>
          </section>

          <section className="studio-panel episodes-panel">
            <div className="studio-panel-head">
              <div>
                <span className="eyebrow">EPISODES / 分集</span>
                <h2>最近的剧集</h2>
              </div>
              <button className="text-btn" onClick={() => onOpenTab('episodes')}>
                全部分集 <ArrowRight size={14} />
              </button>
            </div>
            <div className="episode-mini-list">
              {project.episodes.slice(0, 5).map((episode) => {
                const scenes = episodeScenes(project, episode.id)
                return (
                  <button
                    key={episode.id}
                    className="episode-mini"
                    onClick={() => onOpenScene(episode.id)}
                  >
                    <span className="episode-mini-no">{String(episode.number).padStart(2, '0')}</span>
                    <span className="episode-mini-copy">
                      <strong>{episode.title}</strong>
                      <small>{episode.summary.slice(0, 42)}{episode.summary.length > 42 ? '…' : ''}</small>
                    </span>
                    <span className="episode-mini-scenes">{scenes.length} 场</span>
                    <Badge tone={statusTone(episode.status)}>{episode.status}</Badge>
                    <ArrowUpRight size={14} className="episode-mini-arrow" />
                  </button>
                )
              })}
            </div>
          </section>
        </div>

        <aside className="overview-side">
          <section className="progress-panel">
            <div className="progress-panel-glow" />
            <div className="progress-panel-top">
              <span className="eyebrow">OVERALL PROGRESS</span>
              <span className="progress-status">{project.status}</span>
            </div>
            <div className="progress-main">
              <ProgressRing value={project.progress} size={112} stroke={5} />
              <div>
                <strong>整体完成度</strong>
                <p>按故事、人物、剧集与分镜综合估算</p>
              </div>
            </div>
            <div className="progress-stats">
              <div><strong>{project.scenes.length}</strong><span>已写场次</span></div>
              <div><strong>{project.shots.length}</strong><span>设计镜头</span></div>
              <div><strong>{totalWords.toLocaleString()}</strong><span>剧本字数</span></div>
            </div>
            <button
              className="btn btn-primary progress-cta"
              onClick={() => firstUnfinished && onOpenScene(firstUnfinished.id)}
            >
              继续写第 {firstUnfinished?.number ?? 1} 集
              <ArrowRight size={15} />
            </button>
            <button className="progress-ai" onClick={onOpenAI}>
              <Wand2 size={14} />
              让 AI 看看这一集
            </button>
          </section>

          <section className="studio-panel activity-panel">
            <div className="studio-panel-head compact">
              <div>
                <span className="eyebrow">ACTIVITY</span>
                <h2>创作动态</h2>
              </div>
            </div>
            <div className="activity-list">
              {project.activity.slice(0, 5).map((item) => {
                const Icon = activityIcons[item.type] ?? Sparkles
                return (
                  <div className="activity-item" key={item.id}>
                    <span className="activity-icon"><Icon size={14} /></span>
                    <div>
                      <p>{item.text}</p>
                      <span>{item.time}</span>
                    </div>
                  </div>
                )
              })}
            </div>
            <div className="activity-foot">
              最近更新于 {formatRelative(project.updatedAt)}
            </div>
          </section>

          <section className="studio-panel note-panel">
            <div className="note-head">
              <span className="eyebrow">NOTE / 创作手记</span>
              <span className="note-save">失焦自动保存</span>
            </div>
            <textarea
              className="note-textarea"
              value={note}
              onChange={(event) => setNote(event.target.value)}
              onBlur={saveNote}
              placeholder="记下这一集的表演重点、镜头想法或待解决问题…"
              rows={5}
            />
          </section>
        </aside>
      </div>
    </div>
  )
}
