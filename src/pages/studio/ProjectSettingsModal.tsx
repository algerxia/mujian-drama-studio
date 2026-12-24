import { useEffect, useState } from 'react'
import { Check, Save } from 'lucide-react'
import type { CoverTheme, Format, Project, ProjectStatus } from '../../types'
import { coverArtThemes, projectStatuses } from '../../lib/options'
import { nowISO, uid } from '../../lib/utils'
import { Modal } from '../../components/ui'
import { useToast } from '../../components/Toast'

interface ProjectSettingsModalProps {
  open: boolean
  project: Project
  onClose: () => void
  onSave: (project: Project) => void
}

export function ProjectSettingsModal({
  open,
  project,
  onClose,
  onSave,
}: ProjectSettingsModalProps) {
  const [title, setTitle] = useState(project.title)
  const [subtitle, setSubtitle] = useState(project.subtitle)
  const [logline, setLogline] = useState(project.logline)
  const [status, setStatus] = useState<ProjectStatus>(project.status)
  const [format, setFormat] = useState<Format>(project.format)
  const [episodesPlanned, setEpisodesPlanned] = useState(project.episodesPlanned)
  const [episodeDuration, setEpisodeDuration] = useState(project.episodeDuration)
  const [cover, setCover] = useState<CoverTheme>(project.cover)
  const toast = useToast()

  useEffect(() => {
    if (!open) return
    setTitle(project.title)
    setSubtitle(project.subtitle)
    setLogline(project.logline)
    setStatus(project.status)
    setFormat(project.format)
    setEpisodesPlanned(project.episodesPlanned)
    setEpisodeDuration(project.episodeDuration)
    setCover(project.cover)
  }, [open, project])

  const submit = (event: React.FormEvent) => {
    event.preventDefault()
    onSave({
      ...project,
      title: title.trim() || project.title,
      subtitle: subtitle.trim(),
      logline: logline.trim(),
      status,
      format,
      episodesPlanned: Math.max(episodesPlanned, project.episodes.length),
      episodeDuration,
      cover,
      updatedAt: nowISO(),
      activity: [
        {
          id: uid('a'),
          type: 'create',
          text: '更新了项目基本信息',
          time: '刚刚',
        },
        ...project.activity,
      ],
    })
    toast.notify('项目设置已保存')
    onClose()
  }

  return (
    <Modal
      open={open}
      onClose={onClose}
      title="项目设置"
      eyebrow="PROJECT SETTINGS"
      subtitle="调整项目的基本信息、规格与封面色调。"
      size="lg"
    >
      <form className="project-settings-form" onSubmit={submit}>
        <div className="settings-form-grid">
          <label className="field">
            <span className="field-label">项目标题</span>
            <input
              className="input input-title"
              value={title}
              maxLength={24}
              onChange={(event) => setTitle(event.target.value)}
            />
          </label>
          <label className="field">
            <span className="field-label">副标题 / 类型说明</span>
            <input
              className="input"
              value={subtitle}
              maxLength={32}
              onChange={(event) => setSubtitle(event.target.value)}
            />
          </label>
        </div>
        <label className="field">
          <span className="field-label">一句话梗概</span>
          <textarea
            className="input textarea"
            rows={3}
            value={logline}
            maxLength={180}
            onChange={(event) => setLogline(event.target.value)}
          />
        </label>
        <div className="settings-form-grid three">
          <label className="field">
            <span className="field-label">项目状态</span>
            <select
              className="input select"
              value={status}
              onChange={(event) => setStatus(event.target.value as ProjectStatus)}
            >
              {projectStatuses.map((item) => (
                <option key={item}>{item}</option>
              ))}
            </select>
          </label>
          <div className="field">
            <span className="field-label">画幅</span>
            <div className="segmented compact">
              {(['竖屏', '横屏'] as Format[]).map((item) => (
                <button
                  type="button"
                  key={item}
                  className={format === item ? 'is-active' : ''}
                  onClick={() => setFormat(item)}
                >
                  {item}
                  <small>{item === '竖屏' ? '9:16' : '16:9'}</small>
                </button>
              ))}
            </div>
          </div>
          <label className="field">
            <span className="field-label">单集时长</span>
            <select
              className="input select"
              value={episodeDuration}
              onChange={(event) => setEpisodeDuration(Number(event.target.value))}
            >
              {[60, 90, 120, 150, 180].map((item) => (
                <option key={item} value={item}>{item} 秒</option>
              ))}
            </select>
          </label>
        </div>
        <div className="settings-form-grid">
          <label className="field">
            <span className="field-label">规划集数</span>
            <input
              className="input"
              type="number"
              min={Math.max(1, project.episodes.length)}
              max={100}
              value={episodesPlanned}
              onChange={(event) => setEpisodesPlanned(Number(event.target.value))}
            />
          </label>
          <div className="field">
            <span className="field-label">封面色调</span>
            <div className="cover-swatches">
              {coverArtThemes.map((theme) => (
                <button
                  type="button"
                  key={theme.id}
                  title={theme.label}
                  aria-label={theme.label}
                  className={`cover-swatch cover-${theme.id} ${cover === theme.id ? 'is-selected' : ''}`}
                  onClick={() => setCover(theme.id)}
                >
                  {cover === theme.id ? <Check size={13} /> : null}
                </button>
              ))}
            </div>
          </div>
        </div>
        <div className="modal-footer">
          <span className="form-hint">已有 {project.episodes.length} 集，规划集数不能小于现有集数。</span>
          <div className="modal-actions">
            <button type="button" className="btn btn-ghost" onClick={onClose}>取消</button>
            <button type="submit" className="btn btn-primary">
              <Save size={15} />
              保存设置
            </button>
          </div>
        </div>
      </form>
    </Modal>
  )
}
