import { useCallback, useEffect, useState } from 'react'
import {
  BookOpen,
  Clapperboard,
  FileStack,
  Film,
  Layers,
  LayoutDashboard,
  ListTodo,
  Music2,
  Settings,
  Sparkles,
  Wifi,
  WifiOff,
} from 'lucide-react'
import { api, type Health } from './api'
import { ToastProvider } from './ui'
import Dashboard from './views/Dashboard'
import NovelLibrary from './views/NovelLibrary'
import NovelDetail from './views/NovelDetail'
import ProjectsView from './views/ProjectsView'
import Studio from './views/Studio'
import JobsView from './views/JobsView'
import SettingsView from './views/SettingsView'
import SkillsView from './views/SkillsView'
import NovelGenerator from './views/NovelGenerator'
import BgmView from './views/BgmView'

export type RouteName = 'dashboard' | 'novels' | 'novel' | 'novelgen' | 'projects' | 'studio' | 'jobs' | 'settings' | 'skills' | 'bgm'
export interface NavProps {
  navigate: (name: RouteName, id?: string) => void
}

function parseRoute(): { name: RouteName; id?: string } {
  const raw = window.location.hash.replace(/^#\/?/, '')
  if (!raw) return { name: 'dashboard' }
  const [name, id] = raw.split('/')
  const allowed: RouteName[] = ['dashboard', 'novels', 'novel', 'novelgen', 'projects', 'studio', 'jobs', 'settings', 'skills', 'bgm']
  return { name: (allowed.includes(name as RouteName) ? name : 'dashboard') as RouteName, id }
}

const NAV_ITEMS: { name: RouteName; label: string; icon: any; hint: string }[] = [
  { name: 'dashboard', label: '工作台', icon: LayoutDashboard, hint: '全局概览' },
  { name: 'novels', label: '小说书库', icon: BookOpen, hint: '导入小说 · 世界观' },
  { name: 'novelgen', label: '小说生成器', icon: BookOpen, hint: '多本融合 · 原创长篇' },
  { name: 'projects', label: '项目与剧本', icon: FileStack, hint: '短剧项目' },
  { name: 'bgm', label: '背景音乐', icon: Music2, hint: '短剧 BGM 试听库' },
  { name: 'skills', label: '创作技能', icon: Sparkles, hint: '《故事》方法 · 创作规则' },
  { name: 'jobs', label: '任务队列', icon: ListTodo, hint: '后台任务' },
]

function Shell() {
  const [route, setRoute] = useState(parseRoute())
  const [health, setHealth] = useState<Health | null>(null)

  useEffect(() => {
    const onHash = () => setRoute(parseRoute())
    window.addEventListener('hashchange', onHash)
    return () => window.removeEventListener('hashchange', onHash)
  }, [])

  useEffect(() => {
    let alive = true
    const load = () => api.health().then((h) => alive && setHealth(h)).catch(() => {})
    void load()
    const t = setInterval(load, 20000)
    return () => {
      alive = false
      clearInterval(t)
    }
  }, [])

  const navigate = useCallback((name: RouteName, id?: string) => {
    const target = `#/${name}${id ? `/${id}` : ''}`
    if (window.location.hash === target) setRoute({ name, id })
    else window.location.hash = target
    window.scrollTo({ top: 0 })
  }, [])

  const navName = route.name === 'novel' ? 'novels' : route.name === 'studio' ? 'projects' : route.name
  const okCount = health ? Object.values(health.services).filter((s) => s.ok).length : 0
  const totalCount = health ? Object.values(health.services).length : 0
  const imageEngine =
    String(health?.runtime?.image_provider || 'ark').toLowerCase() === 'midjourney'
      ? 'Midjourney'
      : String(health?.runtime?.image_provider || 'ark').toLowerCase() === 'comfyui'
        ? 'SDXL'
        : 'Seedream'

  const titles: Record<RouteName, string> = {
    dashboard: '工作台',
    novels: '小说书库',
    novel: '小说世界观',
    novelgen: '小说生成器',
    projects: '项目与剧本',
    studio: '短剧制作工作台',
    jobs: '任务队列',
    settings: '系统设置',
    skills: '创作技能',
    bgm: '背景音乐',
  }

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand" onClick={() => navigate('dashboard')}>
          <div className="brand-mark">
            <Film size={20} />
          </div>
          <div>
            <div className="brand-name">幕间</div>
            <div className="brand-sub">开源短剧创作平台</div>
          </div>
        </div>

        <div className="nav-group-label">创作</div>
        <nav className="nav">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon
            const active = navName === item.name
            return (
              <button key={item.name} className={`nav-item ${active ? 'active' : ''}`} onClick={() => navigate(item.name)}>
                <Icon size={17} />
                <span className="nav-label">{item.label}</span>
                <span className="nav-hint">{item.hint}</span>
              </button>
            )
          })}
        </nav>

        <div className="nav-group-label">系统</div>
        <nav className="nav">
          <button className={`nav-item ${route.name === 'settings' ? 'active' : ''}`} onClick={() => navigate('settings')}>
            <Settings size={17} />
            <span className="nav-label">系统设置</span>
            <span className="nav-hint">模型与服务</span>
          </button>
        </nav>

        <button className="stack-status" onClick={() => navigate('settings')}>
          {health ? (
            health.services.postgres?.ok && health.services.neo4j?.ok && health.services.qdrant?.ok ? (
              <Wifi size={14} className="ok" />
            ) : (
              <WifiOff size={14} className="warn" />
            )
          ) : (
            <Wifi size={14} className="muted" />
          )}
          <div>
            <div className="stack-status-title">
              {health ? `服务在线 ${okCount}/${totalCount}` : '正在检测服务…'}
            </div>
            <div className="stack-status-sub">Postgres · Neo4j · Qdrant</div>
          </div>
        </button>

        <div className="sidebar-foot">
          <Sparkles size={13} />
          <span>小说 → 世界观图谱 → 剧本 → 成片</span>
        </div>
      </aside>

      <div className="main">
        <header className="topbar">
          <div className="topbar-title">
            <Layers size={16} />
            <span>{titles[route.name]}</span>
          </div>
          <div className="topbar-right">
            <span className="topbar-pill">
              <Clapperboard size={13} /> 本地开源 · {imageEngine} + RunningHub · 视频原生音轨
            </span>
          </div>
        </header>
        <main className="content">
          {route.name === 'dashboard' && <Dashboard navigate={navigate} />}
          {route.name === 'novels' && <NovelLibrary navigate={navigate} />}
          {route.name === 'novel' && route.id && <NovelDetail novelId={route.id} navigate={navigate} />}
          {route.name === 'novelgen' && <NovelGenerator navigate={navigate} />}
          {route.name === 'projects' && <ProjectsView navigate={navigate} />}
          {route.name === 'studio' && route.id && <Studio projectId={route.id} navigate={navigate} />}
          {route.name === 'jobs' && <JobsView navigate={navigate} />}
          {route.name === 'settings' && <SettingsView navigate={navigate} />}
          {route.name === 'skills' && <SkillsView navigate={navigate} />}
          {route.name === 'bgm' && <BgmView navigate={navigate} />}
        </main>
      </div>
    </div>
  )
}

export default function App() {
  return (
    <ToastProvider>
      <Shell />
    </ToastProvider>
  )
}
