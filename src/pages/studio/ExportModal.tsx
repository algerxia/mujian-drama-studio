import { useState } from 'react'
import { Check, Clipboard, Copy, Download, FileJson, FileText, Table2 } from 'lucide-react'
import type { Episode, Project } from '../../types'
import {
  downloadName,
  episodeToMarkdown,
  projectToJSON,
  projectToMarkdown,
  storyboardToCSV,
} from '../../lib/export'
import { fileSafeName } from '../../lib/utils'
import { downloadFile } from '../../lib/utils'
import { Modal } from '../../components/ui'
import { useToast } from '../../components/Toast'

interface ExportModalProps {
  open: boolean
  project: Project
  episode: Episode | undefined
  onClose: () => void
}

export function ExportModal({ open, project, episode, onClose }: ExportModalProps) {
  const [copied, setCopied] = useState(false)
  const toast = useToast()

  const options = [
    {
      id: 'markdown',
      title: '完整项目文档',
      description: '故事圣经、人物小传、全部剧集与分镜备注，Markdown 格式。',
      meta: `${project.episodes.length} 集 · 可导入飞书 / Notion`,
      icon: FileText,
      action: () => {
        downloadFile(
          downloadName(project, '完整剧本', 'md'),
          projectToMarkdown(project),
          'text/markdown;charset=utf-8',
        )
        toast.notify('完整项目已导出', 'Markdown 文档已开始下载')
      },
    },
    {
      id: 'episode',
      title: `第 ${episode?.number ?? 1} 集剧本`,
      description: '只导出当前选中剧集的场景、动作与对白，适合发给导演或演员。',
      meta: episode?.title ?? '暂无剧集',
      icon: FileText,
      action: () => {
        if (!episode) return
        downloadFile(
          `${fileSafeName(project.title)}-第${episode.number}集.md`,
          episodeToMarkdown(project, episode),
          'text/markdown;charset=utf-8',
        )
        toast.notify(`第 ${episode.number} 集已导出`)
      },
    },
    {
      id: 'csv',
      title: '分镜表 CSV',
      description: '镜号、景别、运镜、时长、画面描述与台词，可直接导入表格。',
      meta: `${project.shots.filter((shot) => shot.episodeId === episode?.id).length} 个镜头`,
      icon: Table2,
      action: () => {
        if (!episode) return
        downloadFile(
          `${fileSafeName(project.title)}-第${episode.number}集-分镜.csv`,
          `\ufeff${storyboardToCSV(project, episode)}`,
          'text/csv;charset=utf-8',
        )
        toast.notify('分镜表已导出', 'CSV 文件已开始下载')
      },
    },
    {
      id: 'json',
      title: '项目 JSON 备份',
      description: '包含全部结构化数据，用于备份、迁移或接入其他制作流程。',
      meta: '可再次导入幕间',
      icon: FileJson,
      action: () => {
        downloadFile(
          downloadName(project, '项目备份', 'json'),
          projectToJSON(project),
          'application/json;charset=utf-8',
        )
        toast.notify('项目 JSON 已导出')
      },
    },
  ]

  const copyLogline = async () => {
    try {
      await navigator.clipboard.writeText(project.logline)
      setCopied(true)
      window.setTimeout(() => setCopied(false), 1800)
      toast.notify('一句话梗概已复制')
    } catch {
      toast.info('复制失败', '浏览器未授予剪贴板权限')
    }
  }

  return (
    <Modal
      open={open}
      onClose={onClose}
      eyebrow="EXPORT / 导出与交付"
      title="把故事带出幕间"
      subtitle="导出当前项目或本集内容。所有文件都在本地生成，不会上传。"
      size="lg"
    >
      <div className="export-logline">
        <span>一句话梗概</span>
        <p>{project.logline}</p>
        <button className="btn btn-ghost btn-sm" onClick={copyLogline}>
          {copied ? <Check size={14} /> : <Copy size={14} />}
          {copied ? '已复制' : '复制'}
        </button>
      </div>
      <div className="export-grid">
        {options.map((option) => {
          const Icon = option.icon
          return (
            <button key={option.id} className="export-card" onClick={option.action}>
              <span className="export-icon"><Icon size={18} /></span>
              <span className="export-copy">
                <strong>{option.title}</strong>
                <p>{option.description}</p>
                <small>{option.meta}</small>
              </span>
              <span className="export-download">
                <Download size={16} />
              </span>
            </button>
          )
        })}
      </div>
      <div className="export-footnote">
        <Clipboard size={14} />
        <span>交付给拍摄团队时，建议同时导出「完整项目文档」与「分镜表 CSV」。</span>
      </div>
    </Modal>
  )
}
