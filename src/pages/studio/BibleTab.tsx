import { useEffect, useState } from 'react'
import {
  Compass,
  Globe2,
  Heart,
  Plus,
  Quote,
  Sparkles,
  Target,
  Trash2,
  Users,
  Wand2,
  X,
} from 'lucide-react'
import type { Project, StoryBible } from '../../types'
import { nowISO } from '../../lib/utils'
import { countWords } from '../../lib/utils'

interface BibleTabProps {
  project: Project
  onUpdateProject: (updater: (project: Project) => Project) => void
  onOpenAI: () => void
}

interface EditableFieldProps {
  value: string
  onCommit: (value: string) => void
  placeholder: string
  multiline?: boolean
  className?: string
  minRows?: number
}

function EditableField({
  value,
  onCommit,
  placeholder,
  multiline = true,
  className = '',
  minRows = 4,
}: EditableFieldProps) {
  const [draft, setDraft] = useState(value)
  useEffect(() => setDraft(value), [value])

  const commit = () => {
    if (draft !== value) onCommit(draft)
  }

  if (!multiline) {
    return (
      <input
        className={`bible-input ${className}`}
        value={draft}
        onChange={(event) => setDraft(event.target.value)}
        onBlur={commit}
        placeholder={placeholder}
      />
    )
  }

  return (
    <textarea
      className={`bible-input bible-textarea ${className}`}
      value={draft}
      rows={minRows}
      onChange={(event) => setDraft(event.target.value)}
      onBlur={commit}
      placeholder={placeholder}
    />
  )
}

const fieldMeta: {
  key: keyof Pick<StoryBible, 'world' | 'conflict' | 'audience' | 'tone' | 'visualStyle'>
  title: string
  hint: string
  icon: typeof Globe2
  wide?: boolean
  rows?: number
}[] = [
  { key: 'world', title: '世界与时代', hint: '时间、地点、规则，以及故事里最独特的空气。', icon: Globe2, wide: true, rows: 5 },
  { key: 'conflict', title: '核心冲突', hint: '谁要什么，谁挡在中间，为什么不能退。', icon: Target, wide: true, rows: 4 },
  { key: 'audience', title: '目标观众', hint: '他们为什么会在第 3 秒停下来。', icon: Users, rows: 3 },
  { key: 'tone', title: '情感基调', hint: '观众应该带走怎样的情绪余震。', icon: Heart, rows: 3 },
  { key: 'visualStyle', title: '视觉风格', hint: '光线、色彩、构图与镜头语言。', icon: Compass, wide: true, rows: 4 },
]

export function BibleTab({ project, onUpdateProject, onOpenAI }: BibleTabProps) {
  const [newSellingPoint, setNewSellingPoint] = useState('')
  const [newKeyword, setNewKeyword] = useState('')

  const updateBible = (patch: Partial<StoryBible>) => {
    onUpdateProject((current) => ({
      ...current,
      bible: { ...current.bible, ...patch },
      updatedAt: nowISO(),
    }))
  }

  const fields = [
    project.bible.theme,
    project.bible.world,
    project.bible.conflict,
    project.bible.audience,
    project.bible.tone,
    project.bible.visualStyle,
    project.synopsis,
    project.logline,
  ]
  const completion = Math.round((fields.filter(Boolean).length / fields.length) * 100)

  const addSellingPoint = () => {
    const value = newSellingPoint.trim()
    if (!value || project.bible.sellingPoints.includes(value)) return
    updateBible({ sellingPoints: [...project.bible.sellingPoints, value] })
    setNewSellingPoint('')
  }

  const addKeyword = () => {
    const value = newKeyword.trim().replace(/^#/, '')
    if (!value || project.bible.keywords.includes(value)) return
    updateBible({ keywords: [...project.bible.keywords, value] })
    setNewKeyword('')
  }

  return (
    <div className="bible-tab tab-enter">
      <div className="bible-top">
        <div>
          <span className="eyebrow">STORY BIBLE / 故事圣经</span>
          <h2>这部剧，到底在讲什么？</h2>
          <p>故事圣经不是简介，是你在每一次修改时用来对齐的坐标。所有内容失焦即保存。</p>
        </div>
        <div className="bible-completion">
          <div className="bible-completion-row">
            <span>完成度</span>
            <strong>{completion}%</strong>
          </div>
          <div className="bible-completion-bar"><span style={{ width: `${completion}%` }} /></div>
          <button className="btn btn-ai btn-sm" onClick={onOpenAI}>
            <Wand2 size={14} />
            AI 帮我补全
          </button>
        </div>
      </div>

      <section className="bible-logline-card">
        <div className="bible-logline-label">
          <span><Quote size={14} /> 一句话梗概</span>
          <em>{countWords(project.logline)} 字</em>
        </div>
        <EditableField
          value={project.logline}
          onCommit={(value) =>
            onUpdateProject((current) => ({ ...current, logline: value, updatedAt: nowISO() }))
          }
          placeholder="用一句话说出主角、困境与钩子。"
          className="logline-input"
          minRows={2}
        />
        <div className="bible-theme-line">
          <span className="theme-label"><Sparkles size={13} /> 核心命题</span>
          <EditableField
            value={project.bible.theme}
            onCommit={(value) => updateBible({ theme: value })}
            placeholder="一个没有标准答案的问题。"
            className="theme-input"
            multiline={false}
          />
        </div>
      </section>

      <div className="bible-grid">
        {fieldMeta.map((field) => {
          const Icon = field.icon
          return (
            <section className={`bible-card ${field.wide ? 'is-wide' : ''}`} key={field.key}>
              <div className="bible-card-head">
                <span className="bible-card-icon"><Icon size={15} /></span>
                <div>
                  <h3>{field.title}</h3>
                  <p>{field.hint}</p>
                </div>
              </div>
              <EditableField
                value={project.bible[field.key]}
                onCommit={(value) => updateBible({ [field.key]: value })}
                placeholder={`填写${field.title}…`}
                minRows={field.rows}
              />
            </section>
          )
        })}
      </div>

      <div className="bible-lists">
        <section className="bible-card selling-card">
          <div className="bible-card-head">
            <span className="bible-card-icon"><Sparkles size={15} /></span>
            <div>
              <h3>核心卖点</h3>
              <p>一句话能说清、观众能记住的追剧理由。</p>
            </div>
          </div>
          <div className="selling-list">
            {project.bible.sellingPoints.map((point, index) => (
              <div className="selling-item" key={point}>
                <span className="selling-no">0{index + 1}</span>
                <span>{point}</span>
                <button
                  onClick={() =>
                    updateBible({
                      sellingPoints: project.bible.sellingPoints.filter((item) => item !== point),
                    })
                  }
                  aria-label={`删除卖点 ${point}`}
                >
                  <Trash2 size={13} />
                </button>
              </div>
            ))}
          </div>
          <div className="inline-add">
            <input
              value={newSellingPoint}
              onChange={(event) => setNewSellingPoint(event.target.value)}
              onKeyDown={(event) => {
                if (event.key === 'Enter') {
                  event.preventDefault()
                  addSellingPoint()
                }
              }}
              placeholder="添加一个卖点，按回车确认"
              maxLength={24}
            />
            <button onClick={addSellingPoint}><Plus size={14} /></button>
          </div>
        </section>

        <section className="bible-card keyword-card">
          <div className="bible-card-head">
            <span className="bible-card-icon"><Target size={15} /></span>
            <div>
              <h3>关键词</h3>
              <p>用于检索、投流素材与团队沟通。</p>
            </div>
          </div>
          <div className="keyword-cloud">
            {project.bible.keywords.map((keyword) => (
              <span className="keyword-pill" key={keyword}>
                #{keyword}
                <button
                  onClick={() =>
                    updateBible({
                      keywords: project.bible.keywords.filter((item) => item !== keyword),
                    })
                  }
                  aria-label={`删除关键词 ${keyword}`}
                >
                  <X size={11} />
                </button>
              </span>
            ))}
          </div>
          <div className="inline-add">
            <input
              value={newKeyword}
              onChange={(event) => setNewKeyword(event.target.value)}
              onKeyDown={(event) => {
                if (event.key === 'Enter') {
                  event.preventDefault()
                  addKeyword()
                }
              }}
              placeholder="添加关键词"
              maxLength={12}
            />
            <button onClick={addKeyword}><Plus size={14} /></button>
          </div>
        </section>
      </div>

      <section className="synopsis-section">
        <div className="synopsis-head">
          <div>
            <span className="eyebrow">SYNOPSIS / 故事梗概</span>
            <h3>给制片人看的版本</h3>
            <p>交代主角、欲望、阻力、转折与结局。建议 300–600 字。</p>
          </div>
          <span className="synopsis-count">{countWords(project.synopsis)} 字</span>
        </div>
        <EditableField
          value={project.synopsis}
          onCommit={(value) =>
            onUpdateProject((current) => ({ ...current, synopsis: value, updatedAt: nowISO() }))
          }
          placeholder="从故事的第一刻开始写，让读的人想继续往下看。"
          className="synopsis-input"
          minRows={8}
        />
      </section>
    </div>
  )
}
