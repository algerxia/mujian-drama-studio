import { useEffect, useMemo, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import {
  ArrowUpRight,
  BookOpen,
  Clapperboard,
  CornerDownLeft,
  LayoutGrid,
  Search,
  Settings2,
  Sparkles,
  Users,
  X,
} from 'lucide-react'
import type { Project } from '../types'

type ResultKind = 'project' | 'character' | 'page'

interface SearchResult {
  id: string
  kind: ResultKind
  label: string
  meta: string
  projectId?: string
  page?: 'projects' | 'templates' | 'guide' | 'settings'
  icon: React.ReactNode
}

interface GlobalSearchProps {
  open: boolean
  projects: Project[]
  onClose: () => void
  onOpenProject: (projectId: string, characterName?: string) => void
  onNavigate: (page: 'projects' | 'templates' | 'guide' | 'settings') => void
}

export function GlobalSearch({
  open,
  projects,
  onClose,
  onOpenProject,
  onNavigate,
}: GlobalSearchProps) {
  const [query, setQuery] = useState('')
  const [cursor, setCursor] = useState(0)
  const inputRef = useRef<HTMLInputElement>(null)

  useEffect(() => {
    if (open) {
      setQuery('')
      setCursor(0)
      window.setTimeout(() => inputRef.current?.focus(), 30)
    }
  }, [open])

  useEffect(() => {
    if (!open) return
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') onClose()
    }
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [open, onClose])

  const results = useMemo<SearchResult[]>(() => {
    const q = query.trim().toLowerCase()
    const pages: SearchResult[] = [
      { id: 'page-projects', kind: 'page', label: '创作工作台', meta: '查看所有项目', page: 'projects', icon: <LayoutGrid size={16} /> },
      { id: 'page-templates', kind: 'page', label: '灵感模板', meta: '从成熟故事结构开始', page: 'templates', icon: <Sparkles size={16} /> },
      { id: 'page-guide', kind: 'page', label: '创作手册', meta: '短剧写作方法与节奏', page: 'guide', icon: <BookOpen size={16} /> },
      { id: 'page-settings', kind: 'page', label: '偏好设置', meta: '账户、数据与外观', page: 'settings', icon: <Settings2 size={16} /> },
    ]
    const projectResults: SearchResult[] = projects.map((project) => ({
      id: `project-${project.id}`,
      kind: 'project',
      label: project.title,
      meta: `${project.genres.join(' · ')} · ${project.episodes.length} 集`,
      projectId: project.id,
      icon: <Clapperboard size={16} />,
    }))
    const characterResults: SearchResult[] = projects.flatMap((project) =>
      project.characters.map((character) => ({
        id: `character-${project.id}-${character.id}`,
        kind: 'character' as const,
        label: character.name,
        meta: `${project.title} · ${character.role}`,
        projectId: project.id,
        icon: <Users size={16} />,
      })),
    )
    const all = [...pages, ...projectResults, ...characterResults]
    if (!q) return [...projectResults.slice(0, 4), ...pages.slice(0, 3)]
    return all
      .filter((item) => `${item.label}${item.meta}`.toLowerCase().includes(q))
      .slice(0, 12)
  }, [projects, query])

  useEffect(() => {
    setCursor((current) => Math.min(current, Math.max(0, results.length - 1)))
  }, [results.length])

  if (!open) return null

  const choose = (result: SearchResult) => {
    if (result.kind === 'page' && result.page) onNavigate(result.page)
    if (result.projectId) onOpenProject(result.projectId, result.kind === 'character' ? result.label : undefined)
    onClose()
  }

  const onKeyDown = (event: React.KeyboardEvent) => {
    if (event.key === 'ArrowDown') {
      event.preventDefault()
      setCursor((current) => (current + 1) % Math.max(1, results.length))
    }
    if (event.key === 'ArrowUp') {
      event.preventDefault()
      setCursor((current) => (current - 1 + Math.max(1, results.length)) % Math.max(1, results.length))
    }
    if (event.key === 'Enter' && results[cursor]) {
      event.preventDefault()
      choose(results[cursor])
    }
  }

  return createPortal(
    <div className="command-backdrop" onMouseDown={onClose}>
      <div
        className="command-panel"
        onMouseDown={(event) => event.stopPropagation()}
        role="dialog"
        aria-modal="true"
        aria-label="全局搜索"
      >
        <div className="command-input-row">
          <Search size={18} />
          <input
            ref={inputRef}
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            onKeyDown={onKeyDown}
            placeholder="搜索项目、角色、页面…"
            aria-label="搜索"
          />
          {query ? (
            <button className="command-clear" onClick={() => setQuery('')} aria-label="清空">
              <X size={14} />
            </button>
          ) : (
            <kbd>ESC</kbd>
          )}
        </div>
        <div className="command-results">
          {results.length ? (
            results.map((result, index) => (
              <button
                key={result.id}
                className={`command-item ${index === cursor ? 'is-active' : ''}`}
                onMouseEnter={() => setCursor(index)}
                onClick={() => choose(result)}
              >
                <span className="command-item-icon">{result.icon}</span>
                <span className="command-item-copy">
                  <strong>{result.label}</strong>
                  <small>{result.meta}</small>
                </span>
                <span className="command-kind">
                  {result.kind === 'project' ? '项目' : result.kind === 'character' ? '角色' : '页面'}
                </span>
                {index === cursor ? <CornerDownLeft size={13} className="command-enter" /> : <ArrowUpRight size={13} className="command-enter" />}
              </button>
            ))
          ) : (
            <div className="command-empty">
              <Search size={22} />
              <p>没有找到「{query}」</p>
              <small>试试项目名、角色名，或「模板」</small>
            </div>
          )}
        </div>
        <div className="command-footer">
          <span><kbd>↑</kbd><kbd>↓</kbd> 选择</span>
          <span><kbd>↵</kbd> 打开</span>
          <span><kbd>esc</kbd> 关闭</span>
          <span className="command-brand">幕间 · 全局搜索</span>
        </div>
      </div>
    </div>,
    document.body,
  )
}
