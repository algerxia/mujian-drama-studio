import {
  BookOpen,
  ChevronRight,
  Clapperboard,
  LayoutGrid,
  Plus,
  Settings2,
  Sparkles,
  X,
} from 'lucide-react'
import type { Project, UserProfile } from '../types'

export type NavPage = 'projects' | 'templates' | 'guide' | 'settings'

interface SidebarProps {
  page: NavPage | 'studio'
  projects: Project[]
  profile: UserProfile
  activeProjectId?: string
  mobileOpen: boolean
  saved: boolean
  onCloseMobile: () => void
  onNavigate: (page: NavPage) => void
  onOpenProject: (projectId: string) => void
  onCreate: () => void
}

const navItems: { page: NavPage; label: string; icon: typeof LayoutGrid }[] = [
  { page: 'projects', label: '创作工作台', icon: LayoutGrid },
  { page: 'templates', label: '灵感模板', icon: Sparkles },
  { page: 'guide', label: '创作手册', icon: BookOpen },
]

export function Sidebar({
  page,
  projects,
  profile,
  activeProjectId,
  mobileOpen,
  saved,
  onCloseMobile,
  onNavigate,
  onOpenProject,
  onCreate,
}: SidebarProps) {
  const active = projects.filter((project) => project.status !== '已完成').slice(0, 4)

  return (
    <>
      <div
        className={`sidebar-scrim ${mobileOpen ? 'is-visible' : ''}`}
        onClick={onCloseMobile}
      />
      <aside className={`sidebar ${mobileOpen ? 'is-open' : ''}`}>
        <div className="sidebar-top">
          <button className="brand" onClick={() => onNavigate('projects')}>
            <span className="brand-mark">
              <span className="brand-mark-inner">幕</span>
            </span>
            <span className="brand-copy">
              <strong>幕间</strong>
              <small>MUJIAN STUDIO</small>
            </span>
          </button>
          <button className="icon-btn sidebar-close" onClick={onCloseMobile} aria-label="关闭导航">
            <X size={18} />
          </button>
        </div>

        <button className="sidebar-create" onClick={onCreate}>
          <span className="sidebar-create-icon">
            <Plus size={16} />
          </span>
          <span>
            <strong>新建短剧</strong>
            <small>从一句话开始</small>
          </span>
          <kbd>N</kbd>
        </button>

        <nav className="sidebar-nav" aria-label="主导航">
          <span className="sidebar-label">工作空间</span>
          {navItems.map((item) => {
            const Icon = item.icon
            return (
              <button
                key={item.page}
                className={`nav-item ${page === item.page ? 'is-active' : ''}`}
                onClick={() => onNavigate(item.page)}
              >
                <Icon size={17} strokeWidth={1.8} />
                <span>{item.label}</span>
                {page === item.page ? <span className="nav-active-dot" /> : null}
              </button>
            )
          })}
        </nav>

        <div className="sidebar-projects">
          <div className="sidebar-section-head">
            <span className="sidebar-label">正在创作</span>
            <span className="sidebar-count">{active.length}</span>
          </div>
          <div className="sidebar-project-list">
            {active.map((project) => (
              <button
                key={project.id}
                className={`sidebar-project ${activeProjectId === project.id ? 'is-active' : ''}`}
                onClick={() => onOpenProject(project.id)}
              >
                <span className={`project-dot cover-${project.cover}`} />
                <span className="sidebar-project-copy">
                  <strong>{project.title}</strong>
                  <small>{project.progress}% · {project.episodes.length} 集</small>
                </span>
                <ChevronRight size={13} className="sidebar-project-arrow" />
              </button>
            ))}
            {!active.length ? (
              <button className="sidebar-empty" onClick={onCreate}>
                <Clapperboard size={16} />
                <span>创建第一部短剧</span>
              </button>
            ) : null}
          </div>
        </div>

        <div className="sidebar-bottom">
          <div className="storage-card">
            <span className={`storage-dot ${saved ? 'is-saved' : 'is-dirty'}`} />
            <div>
              <strong>{saved ? '本地已保存' : '有未保存修改'}</strong>
              <small>数据仅保存在此浏览器</small>
            </div>
          </div>
          <button className="profile-card" onClick={() => onNavigate('settings')}>
            <span className="avatar">{profile.name.slice(0, 1)}</span>
            <span className="profile-copy">
              <strong>{profile.name}</strong>
              <small>{profile.role}</small>
            </span>
            <Settings2 size={16} className="profile-settings" />
          </button>
        </div>
      </aside>
    </>
  )
}
