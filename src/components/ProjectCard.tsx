import { ArrowUpRight, Film } from 'lucide-react'
import type { Project } from '../types'
import { formatRelative, statusTone } from '../lib/utils'
import { CoverArt } from './CoverArt'
import { Badge } from './ui'

export function ProjectCard({
  project,
  onOpen,
  index = 0,
}: {
  project: Project
  onOpen: () => void
  index?: number
}) {
  return (
    <article className="project-card" style={{ animationDelay: `${index * 70}ms` }}>
      <button className="project-card-cover" onClick={onOpen} aria-label={`打开项目 ${project.title}`}>
        <CoverArt
          theme={project.cover}
          title={project.title}
          subtitle={project.subtitle}
          eyebrow={project.genres.join(' · ')}
        >
          <div className="project-card-badges">
            <Badge tone={statusTone(project.status)}>{project.status}</Badge>
            <span className="project-format">{project.format}</span>
          </div>
          <span className="project-card-arrow">
            <ArrowUpRight size={18} />
          </span>
        </CoverArt>
      </button>
      <div className="project-card-meta">
        <div className="project-card-line">
          <span className="project-card-genres">{project.genres.join(' / ')}</span>
          <span className="project-card-updated">更新于 {formatRelative(project.updatedAt)}</span>
        </div>
        <div className="project-card-stats">
          <span>
            <Film size={13} />
            {project.episodes.length} / {project.episodesPlanned} 集
          </span>
          <span>{project.episodes[0]?.durationSec ?? project.episodeDuration}s / 集</span>
          <span className="project-card-percent">{project.progress}%</span>
        </div>
        <div className="project-progress-track" aria-label={`完成度 ${project.progress}%`}>
          <span style={{ width: `${project.progress}%` }} />
        </div>
      </div>
    </article>
  )
}
