import { useMemo, useState } from 'react'
import {
  ArrowRight,
  ArrowUpRight,
  BookOpen,
  Clapperboard,
  Film,
  LayoutTemplate,
  Plus,
  Sparkles,
  TrendingUp,
  Users,
  Wand2,
} from 'lucide-react'
import type { Project, StudioTab, UserProfile } from '../types'
import { formatNumber, formatRelative, projectWordCount } from '../lib/utils'
import { CoverArt } from '../components/CoverArt'
import { ProjectCard } from '../components/ProjectCard'
import { Badge, ProgressRing } from '../components/ui'

interface DashboardProps {
  projects: Project[]
  profile: UserProfile
  onCreate: () => void
  onOpenTemplates: () => void
  onOpenGuide: () => void
  onOpenProject: (projectId: string, tab?: StudioTab) => void
  onOpenProjectAI: (projectId: string) => void
}

function greeting(): string {
  const hour = new Date().getHours()
  if (hour < 5) return '夜深了'
  if (hour < 11) return '早上好'
  if (hour < 14) return '中午好'
  if (hour < 18) return '下午好'
  return '晚上好'
}

export function Dashboard({
  projects,
  profile,
  onCreate,
  onOpenTemplates,
  onOpenGuide,
  onOpenProject,
  onOpenProjectAI,
}: DashboardProps) {
  const [showAll, setShowAll] = useState(false)

  const sorted = useMemo(
    () => [...projects].sort((a, b) => new Date(b.updatedAt).getTime() - new Date(a.updatedAt).getTime()),
    [projects],
  )
  const featured = sorted[0]
  const activeProjects = projects.filter((project) => project.status !== '已完成')
  const totalWords = projects.reduce((sum, project) => sum + projectWordCount(project), 0)
  const totalShots = projects.reduce((sum, project) => sum + project.shots.length, 0)
  const totalCharacters = projects.reduce((sum, project) => sum + project.characters.length, 0)
  const storyboarded = projects.reduce(
    (sum, project) =>
      sum + project.episodes.filter((episode) => episode.status === '分镜' || episode.status === '完成').length,
    0,
  )
  const visible = showAll ? sorted : sorted.slice(0, 3)
  const focusProject = sorted.find((project) => project.status !== '已完成') ?? sorted[0]
  const focusEpisode =
    focusProject?.episodes.find((episode) => episode.status === '剧本') ??
    focusProject?.episodes.find((episode) => episode.status === '大纲') ??
    focusProject?.episodes[0]
  const today = new Intl.DateTimeFormat('zh-CN', {
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    weekday: 'long',
  }).format(new Date())

  const wordMax = Math.max(...projects.map((project) => projectWordCount(project)), 1)
  const suggestions = [
    {
      title: focusEpisode ? `把第 ${focusEpisode.number} 集写进剧本` : '为项目写第一场戏',
      meta: focusProject ? `${focusProject.title} · ${focusEpisode?.title ?? '开场'}` : '选择一部项目开始',
      tag: '接下来',
      icon: Clapperboard,
      projectId: focusProject?.id,
      tab: 'script' as StudioTab,
    },
    {
      title: '检查人物关系是否有张力',
      meta: focusProject ? `${focusProject.title} · ${focusProject.characters.length} 个核心角色` : '建立角色库',
      tag: '人物',
      icon: Users,
      projectId: focusProject?.id,
      tab: 'characters' as StudioTab,
    },
    {
      title: '用 AI 给下一集加一个钩子',
      meta: focusProject ? `${focusProject.title} · 第 ${focusEpisode?.number ?? 1} 集` : '打开 AI 编剧间',
      tag: 'AI',
      icon: Wand2,
      projectId: focusProject?.id,
      tab: 'episodes' as StudioTab,
    },
  ]

  return (
    <div className="dashboard page-enter">
      <section className="dash-hero">
        <div className="hero-main">
          <div className="hero-watermark">幕</div>
          <div className="hero-topline">
            <span className="eyebrow">MUJIAN / CREATIVE DESK</span>
            <span className="hero-date">{today}</span>
          </div>
          <p className="hero-greeting">{greeting()}，{profile.name}。</p>
          <h1>
            把三分钟的悬念，
            <br />
            <em>做成一场长夜。</em>
          </h1>
          <p className="hero-sub">
            从一句话灵感，到人物、剧本与分镜。让每一分钟都有钩子，让每一次停不下来都成为设计。
          </p>
          <div className="hero-actions">
            <button className="btn btn-primary btn-lg" onClick={onCreate}>
              <Plus size={17} />
              开始一个新故事
            </button>
            <button className="btn btn-outline btn-lg" onClick={onOpenTemplates}>
              <LayoutTemplate size={16} />
              从模板开始
            </button>
          </div>
          <div className="hero-stats">
            <div>
              <strong>{activeProjects.length}</strong>
              <span>进行中项目</span>
            </div>
            <div>
              <strong>{formatNumber(totalWords)}</strong>
              <span>累计剧本字数</span>
            </div>
            <div>
              <strong>{storyboarded}</strong>
              <span>集已进分镜</span>
            </div>
            <div>
              <strong>{totalCharacters}</strong>
              <span>角色在册</span>
            </div>
          </div>
        </div>

        {featured ? (
          <button className="hero-spotlight" onClick={() => onOpenProject(featured.id)}>
            <CoverArt
              theme={featured.cover}
              showText={false}
              variant="backdrop"
              className="spotlight-art"
            />
            <span className="spotlight-shade" />
            <span className="spotlight-top">
              <span className="spotlight-label"><span className="live-dot" /> 本周焦点</span>
              <span className="spotlight-index">NO. {String(featured.episodes.length).padStart(2, '0')}</span>
            </span>
            <span className="spotlight-bottom">
              <span className="spotlight-genre">{featured.genres.join(' · ')}</span>
              <strong>{featured.title}</strong>
              <span className="spotlight-sub">{featured.subtitle}</span>
              <span className="spotlight-meta">
                <span>{featured.format}</span>
                <span>{featured.episodesPlanned} 集</span>
                <span>{featured.episodeDuration}s / 集</span>
              </span>
              <span className="spotlight-progress">
                <span className="spotlight-progress-label">
                  <span>整体进度</span>
                  <span>{featured.progress}%</span>
                </span>
                <span className="spotlight-progress-track">
                  <span style={{ width: `${featured.progress}%` }} />
                </span>
              </span>
              <span className="spotlight-open">
                继续创作
                <ArrowUpRight size={15} />
              </span>
            </span>
          </button>
        ) : (
          <button className="hero-spotlight spotlight-empty" onClick={onCreate}>
            <Sparkles size={28} />
            <strong>你的第一部短剧</strong>
            <span>从一句话开始，建立完整故事世界</span>
          </button>
        )}
      </section>

      <section className="section-block">
        <div className="section-head">
          <div>
            <span className="eyebrow">YOUR SLATE / 项目片场</span>
            <h2>正在创作</h2>
          </div>
          <div className="section-head-actions">
            <span className="section-count">{projects.length} 部作品 · {formatRelative(featured?.updatedAt ?? new Date().toISOString())}更新</span>
            {projects.length > 3 ? (
              <button className="text-btn" onClick={() => setShowAll((current) => !current)}>
                {showAll ? '收起' : `查看全部 ${projects.length} 部`}
                <ArrowRight size={14} />
              </button>
            ) : null}
          </div>
        </div>

        <div className="project-grid">
          {visible.map((project, index) => (
            <ProjectCard
              key={project.id}
              project={project}
              index={index}
              onOpen={() => onOpenProject(project.id)}
            />
          ))}
          <button className="new-project-card" onClick={onCreate}>
            <span className="new-project-icon"><Plus size={20} /></span>
            <strong>新故事</strong>
            <span>从一句话，建一座片场</span>
            <span className="new-project-meta">
              <Sparkles size={12} />
              AI 自动生成初始设定
            </span>
          </button>
        </div>
      </section>

      <section className="dash-lower">
        <div className="panel next-steps-panel">
          <div className="panel-head">
            <div>
              <span className="eyebrow">NEXT SCENE / 下一步</span>
              <h2>现在，拍什么？</h2>
            </div>
            <span className="panel-head-note">基于创作进度推荐</span>
          </div>
          <div className="next-list">
            {suggestions.map((item, index) => {
              const Icon = item.icon
              return (
                <button
                  className="next-item"
                  key={item.title}
                  onClick={() => {
                    if (item.tab === 'episodes' && item.projectId) {
                      onOpenProjectAI(item.projectId)
                    } else if (item.projectId) {
                      onOpenProject(item.projectId, item.tab)
                    } else {
                      onCreate()
                    }
                  }}
                >
                  <span className="next-index">0{index + 1}</span>
                  <span className="next-icon"><Icon size={17} /></span>
                  <span className="next-copy">
                    <strong>{item.title}</strong>
                    <small>{item.meta}</small>
                  </span>
                  <Badge tone={item.tag === 'AI' ? 'violet' : 'neutral'}>{item.tag}</Badge>
                  <ArrowUpRight size={16} className="next-arrow" />
                </button>
              )
            })}
          </div>
          <button className="guide-strip" onClick={onOpenGuide}>
            <span className="guide-strip-icon"><BookOpen size={17} /></span>
            <span>
              <strong>短剧第一集，前 8 秒决定生死</strong>
              <small>阅读创作手册 · 4 个可复用的开场模型</small>
            </span>
            <ArrowRight size={15} />
          </button>
        </div>

        <div className="panel insight-panel">
          <div className="panel-head">
            <div>
              <span className="eyebrow">STORY WEIGHT / 体量</span>
              <h2>故事重量</h2>
            </div>
            <span className="insight-total">{formatNumber(totalWords)}<small> 字</small></span>
          </div>
          <div className="weight-list">
            {projects.slice(0, 4).map((project) => {
              const words = projectWordCount(project)
              return (
                <button
                  key={project.id}
                  className="weight-row"
                  onClick={() => onOpenProject(project.id, 'script')}
                >
                  <span className={`weight-dot cover-${project.cover}`} />
                  <span className="weight-name">{project.title}</span>
                  <span className="weight-bar">
                    <span style={{ width: `${Math.max(6, (words / wordMax) * 100)}%` }} />
                  </span>
                  <span className="weight-value">{formatNumber(words)}</span>
                </button>
              )
            })}
          </div>
          <div className="insight-grid">
            <div className="insight-metric">
              <ProgressRing value={Math.round((storyboarded / Math.max(1, projects.reduce((sum, p) => sum + p.episodes.length, 0))) * 100)} size={58} />
              <div>
                <strong>分镜覆盖率</strong>
                <span>{storyboarded} 集 / {projects.reduce((sum, p) => sum + p.episodes.length, 0)} 集</span>
              </div>
            </div>
            <div className="insight-metric">
              <span className="metric-icon"><Film size={17} /></span>
              <div>
                <strong>{totalShots} 个镜头</strong>
                <span>已进入镜头设计</span>
              </div>
            </div>
          </div>
          <div className="insight-footnote">
            <TrendingUp size={14} />
            <span>本周建议：优先补齐《{focusProject?.title ?? '新项目'}》第 {focusEpisode?.number ?? 1} 集分镜</span>
          </div>
        </div>
      </section>

      <footer className="dashboard-footer">
        <span>幕间 · 短剧创作平台</span>
        <span>所有故事都从一个「如果」开始。</span>
        <span className="footer-version">STUDIO v1.0 / LOCAL</span>
      </footer>
    </div>
  )
}
