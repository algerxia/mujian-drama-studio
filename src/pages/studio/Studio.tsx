import { useEffect, useState } from 'react'
import {
  BookOpen,
  Clapperboard,
  Download,
  LayoutDashboard,
  ListTree,
  PenLine,
  Settings2,
  Users,
} from 'lucide-react'
import type { Project, ProjectStatus, StudioTab } from '../../types'
import { projectStatuses } from '../../lib/options'
import { formatRelative, nowISO, projectWordCount, statusTone, uid } from '../../lib/utils'
import { CoverArt } from '../../components/CoverArt'
import { Badge } from '../../components/ui'
import { useToast } from '../../components/Toast'
import { OverviewTab } from './OverviewTab'
import { BibleTab } from './BibleTab'
import { CharactersTab } from './CharactersTab'
import { EpisodesTab } from './EpisodesTab'
import { ScriptTab } from './ScriptTab'
import { StoryboardTab } from './StoryboardTab'
import { ProjectSettingsModal } from './ProjectSettingsModal'
import { ExportModal } from './ExportModal'

interface StudioProps {
  project: Project
  tab: StudioTab
  activeEpisodeId?: string
  onTabChange: (tab: StudioTab) => void
  onSelectEpisode: (episodeId: string) => void
  onUpdateProject: (updater: (project: Project) => Project) => void
  onOpenAI: () => void
}

const tabs: { id: StudioTab; label: string; icon: typeof LayoutDashboard }[] = [
  { id: 'overview', label: '项目总览', icon: LayoutDashboard },
  { id: 'bible', label: '故事圣经', icon: BookOpen },
  { id: 'characters', label: '角色图鉴', icon: Users },
  { id: 'episodes', label: '分集大纲', icon: ListTree },
  { id: 'script', label: '剧本', icon: PenLine },
  { id: 'storyboard', label: '分镜', icon: Clapperboard },
]

export function Studio({
  project,
  tab,
  activeEpisodeId,
  onTabChange,
  onSelectEpisode,
  onUpdateProject,
  onOpenAI,
}: StudioProps) {
  const [settingsOpen, setSettingsOpen] = useState(false)
  const [exportOpen, setExportOpen] = useState(false)
  const toast = useToast()
  const activeEpisode =
    project.episodes.find((episode) => episode.id === activeEpisodeId) ?? project.episodes[0]
  const words = projectWordCount(project)

  useEffect(() => {
    window.scrollTo({ top: 0, behavior: 'smooth' })
  }, [tab, project.id])

  const updateStatus = (status: ProjectStatus) => {
    onUpdateProject((current) => ({
      ...current,
      status,
      updatedAt: nowISO(),
      activity: [
        {
          id: uid('a'),
          type: 'create',
          text: `项目状态更新为「${status}」`,
          time: '刚刚',
        },
        ...current.activity,
      ],
    }))
    toast.notify('项目状态已更新', status)
  }

  const openScript = (episodeId: string) => {
    onSelectEpisode(episodeId)
    onTabChange('script')
  }

  return (
    <div className="studio-page page-enter">
      <section className="studio-header">
        <div className="studio-cover">
          <CoverArt
            theme={project.cover}
            variant="thumb"
            showText={false}
            className="studio-cover-art"
          />
          <span className="studio-cover-index">EP {String(project.episodes.length).padStart(2, '0')}</span>
        </div>
        <div className="studio-header-main">
          <div className="studio-title-meta">
            <span className="eyebrow">{project.genres.join(' · ')} / {project.format}</span>
            <div className="studio-title-actions">
              <div className={`status-quick-select tone-${statusTone(project.status)}`}>
                <select
                  value={project.status}
                  onChange={(event) => updateStatus(event.target.value as ProjectStatus)}
                  aria-label="项目状态"
                >
                  {projectStatuses.map((status) => <option key={status}>{status}</option>)}
                </select>
              </div>
              <button className="btn btn-ghost btn-sm" onClick={() => setSettingsOpen(true)}>
                <Settings2 size={14} />
                项目设置
              </button>
              <button className="btn btn-outline btn-sm" onClick={() => setExportOpen(true)}>
                <Download size={14} />
                导出
              </button>
            </div>
          </div>
          <h1>{project.title}</h1>
          <p className="studio-subtitle">{project.subtitle}</p>
          <p className="studio-logline">{project.logline}</p>
          <div className="studio-meta-row">
            <Badge tone={statusTone(project.status)}>{project.status}</Badge>
            <span>{project.episodesPlanned} 集规划</span>
            <span>{project.episodeDuration}s / 集</span>
            <span>{project.scenes.length} 场戏</span>
            <span>{project.shots.length} 个镜头</span>
            <span>{words.toLocaleString()} 字</span>
            <span className="studio-meta-updated">更新于 {formatRelative(project.updatedAt)}</span>
          </div>
        </div>
        <div className="studio-progress-block">
          <div className="studio-progress-top">
            <span>整体完成度</span>
            <strong>{project.progress}<small>%</small></strong>
          </div>
          <div className="studio-progress-track">
            <span style={{ width: `${project.progress}%` }} />
          </div>
          <div className="studio-progress-row">
            <span>剧本</span>
            <strong>{project.episodes.filter((episode) => episode.status !== '大纲').length} / {project.episodes.length} 集</strong>
          </div>
          <div className="studio-progress-row">
            <span>分镜</span>
            <strong>{project.episodes.filter((episode) => episode.status === '分镜' || episode.status === '完成').length} / {project.episodes.length} 集</strong>
          </div>
          <button className="btn btn-primary btn-sm studio-progress-cta" onClick={onOpenAI}>
            让 AI 检查项目
          </button>
        </div>
      </section>

      <nav className="studio-tabs" aria-label="项目工作区">
        {tabs.map((item) => {
          const Icon = item.icon
          const count =
            item.id === 'characters'
              ? project.characters.length
              : item.id === 'episodes'
                ? project.episodes.length
                : item.id === 'script'
                  ? project.scenes.length
                  : item.id === 'storyboard'
                    ? project.shots.length
                    : null
          return (
            <button
              key={item.id}
              className={`studio-tab ${tab === item.id ? 'is-active' : ''}`}
              onClick={() => onTabChange(item.id)}
            >
              <Icon size={16} />
              <span>{item.label}</span>
              {count !== null ? <em>{count}</em> : null}
            </button>
          )
        })}
      </nav>

      <div className="studio-content">
        {tab === 'overview' ? (
          <OverviewTab
            project={project}
            onOpenTab={onTabChange}
            onOpenScene={openScript}
            onOpenAI={onOpenAI}
            onUpdateProject={onUpdateProject}
          />
        ) : null}
        {tab === 'bible' ? (
          <BibleTab project={project} onUpdateProject={onUpdateProject} onOpenAI={onOpenAI} />
        ) : null}
        {tab === 'characters' ? (
          <CharactersTab project={project} onUpdateProject={onUpdateProject} />
        ) : null}
        {tab === 'episodes' ? (
          <EpisodesTab
            project={project}
            activeEpisodeId={activeEpisode?.id}
            onSelectEpisode={onSelectEpisode}
            onOpenScript={openScript}
            onOpenAI={onOpenAI}
            onUpdateProject={onUpdateProject}
          />
        ) : null}
        {tab === 'script' ? (
          <ScriptTab
            project={project}
            activeEpisodeId={activeEpisode?.id}
            onSelectEpisode={onSelectEpisode}
            onUpdateProject={onUpdateProject}
            onOpenAI={onOpenAI}
          />
        ) : null}
        {tab === 'storyboard' ? (
          <StoryboardTab
            project={project}
            activeEpisodeId={activeEpisode?.id}
            onSelectEpisode={onSelectEpisode}
            onUpdateProject={onUpdateProject}
            onOpenAI={onOpenAI}
            onOpenScript={openScript}
          />
        ) : null}
      </div>

      <ProjectSettingsModal
        open={settingsOpen}
        project={project}
        onClose={() => setSettingsOpen(false)}
        onSave={(updated) => onUpdateProject(() => updated)}
      />
      <ExportModal
        open={exportOpen}
        project={project}
        episode={activeEpisode}
        onClose={() => setExportOpen(false)}
      />
    </div>
  )
}
