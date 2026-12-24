import {
  ArrowLeft,
  Bot,
  Menu,
  Plus,
  Save,
  Search,
} from 'lucide-react'
import type { Project, StudioTab, UserProfile } from '../types'

interface TopbarProps {
  page: 'projects' | 'templates' | 'guide' | 'settings' | 'studio'
  project?: Project
  tab?: StudioTab
  profile: UserProfile
  saved: boolean
  autoSave: boolean
  onToggleMobile: () => void
  onOpenSearch: () => void
  onOpenAI: () => void
  onOpenCreate: () => void
  onBack: () => void
  onSave: () => void
}

const pageLabels: Record<string, string> = {
  projects: '创作工作台',
  templates: '灵感模板',
  guide: '创作手册',
  settings: '偏好设置',
}

const tabLabels: Record<StudioTab, string> = {
  overview: '项目总览',
  bible: '故事圣经',
  characters: '角色图鉴',
  episodes: '分集大纲',
  script: '剧本',
  storyboard: '分镜',
}

export function Topbar({
  page,
  project,
  tab,
  profile,
  saved,
  autoSave,
  onToggleMobile,
  onOpenSearch,
  onOpenAI,
  onOpenCreate,
  onBack,
  onSave,
}: TopbarProps) {
  return (
    <header className="topbar">
      <div className="topbar-left">
        <button className="icon-btn mobile-menu" onClick={onToggleMobile} aria-label="打开导航">
          <Menu size={19} />
        </button>
        {page === 'studio' && project ? (
          <div className="breadcrumb-studio">
            <button className="icon-btn back-btn" onClick={onBack} aria-label="返回项目">
              <ArrowLeft size={17} />
            </button>
            <div className="topbar-project">
              <span className="topbar-project-title">{project.title}</span>
              <span className="crumb-sep">/</span>
              <span className="topbar-project-tab">{tab ? tabLabels[tab] : '项目总览'}</span>
            </div>
          </div>
        ) : (
          <div className="topbar-page">
            <span className="topbar-page-kicker">MUJIAN /</span>
            <span className="topbar-page-name">{pageLabels[page]}</span>
          </div>
        )}
      </div>

      <div className="topbar-actions">
        <button className="search-trigger" onClick={onOpenSearch}>
          <Search size={15} />
          <span>搜索项目、角色…</span>
          <kbd>⌘ K</kbd>
        </button>

        {page === 'studio' && !saved && !autoSave ? (
          <button className="btn btn-ghost btn-sm save-btn" onClick={onSave}>
            <Save size={15} />
            保存
          </button>
        ) : null}

        {page === 'studio' ? (
          <button className="btn btn-ai btn-sm" onClick={onOpenAI}>
            <span className="ai-spark">
              <Bot size={15} />
            </span>
            AI 编剧
          </button>
        ) : null}

        {page === 'projects' || page === 'templates' ? (
          <button className="btn btn-primary btn-sm topbar-new" onClick={onOpenCreate}>
            <Plus size={15} />
            新建项目
          </button>
        ) : null}

        <button className="topbar-avatar" title={profile.name}>
          {profile.name.slice(0, 1)}
          <span className={`status-dot ${saved ? 'online' : 'dirty'}`} />
        </button>
      </div>
    </header>
  )
}
