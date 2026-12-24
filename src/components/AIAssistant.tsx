import { useEffect, useRef, useState } from 'react'
import {
  ArrowUp,
  Bot,
  Check,
  Film,
  FileText,
  Lightbulb,
  ListTree,
  MessageSquare,
  PenLine,
  Sparkles,
  UserRound,
  Wand2,
  X,
} from 'lucide-react'
import type { AITask, AIResult } from '../lib/ai'
import {
  generateForTask,
  makeGeneratedCharacters,
  makeGeneratedEpisodes,
  makeGeneratedScene,
  makeShotsForScene,
  projectCoLead,
  projectLead,
} from '../lib/ai'
import type { Project } from '../types'
import { nowISO, uid } from '../lib/utils'
import { useToast } from './Toast'
import { MarkdownLite } from './ui'

interface AIAssistantProps {
  open: boolean
  project?: Project
  episodeId?: string
  onClose: () => void
  onUpdateProject: (updater: (project: Project) => Project) => void
}

interface Message {
  id: string
  role: 'assistant' | 'user'
  content?: string
  result?: AIResult
  applied?: boolean
}

const taskMeta: {
  task: AITask
  label: string
  hint: string
  icon: typeof Sparkles
}[] = [
  { task: 'synopsis', label: '完善故事梗概', hint: '提案级三幕结构', icon: FileText },
  { task: 'characters', label: '补充人物小传', hint: '2 个功能型角色', icon: UserRound },
  { task: 'episodes', label: '续写分集大纲', hint: '4 集的钩子与卡点', icon: ListTree },
  { task: 'hook', label: '本集开场钩子', hint: '3 个前 3 秒方案', icon: Lightbulb },
  { task: 'scene', label: '续写一场戏', hint: '对白 + 表演提示', icon: PenLine },
  { task: 'pitch', label: '一句话提案', hint: '针对平台与受众', icon: MessageSquare },
]

export function AIAssistant({
  open,
  project,
  episodeId,
  onClose,
  onUpdateProject,
}: AIAssistantProps) {
  const [messages, setMessages] = useState<Message[]>([])
  const [input, setInput] = useState('')
  const [busy, setBusy] = useState(false)
  const [busyLabel, setBusyLabel] = useState('正在读剧本…')
  const scrollRef = useRef<HTMLDivElement>(null)
  const timerRef = useRef<number | null>(null)
  const toast = useToast()

  const episode =
    project?.episodes.find((item) => item.id === episodeId) ?? project?.episodes[0]

  useEffect(() => {
    if (!project) return
    if (timerRef.current) {
      window.clearTimeout(timerRef.current)
      timerRef.current = null
    }
    setMessages([
      {
        id: 'welcome',
        role: 'assistant',
        content: `你好。我已读完《${project.title}》的人物、故事圣经和 ${project.episodes.length} 集大纲。\n\n现在最值得补强的是**第一集的留存钩子**和**主角的行动动机**。你可以直接点下面的能力，或者告诉我你卡在哪一场戏。`,
      },
    ])
    setInput('')
    setBusy(false)
  }, [project?.id])

  useEffect(() => {
    if (!open) return
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') onClose()
    }
    document.addEventListener('keydown', onKey)
    const previous = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    return () => {
      document.removeEventListener('keydown', onKey)
      document.body.style.overflow = previous
      if (timerRef.current) window.clearTimeout(timerRef.current)
    }
  }, [open, onClose])

  useEffect(() => {
    scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight, behavior: 'smooth' })
  }, [messages, busy])

  if (!open) return null

  const schedule = (action: () => void, delay = 760) => {
    setBusy(true)
    const labels = ['正在拆解人物动机…', '正在检索故事伏笔…', '正在校准短剧节奏…', '正在生成备选方向…']
    setBusyLabel(labels[Math.floor(Math.random() * labels.length)])
    timerRef.current = window.setTimeout(() => {
      action()
      setBusy(false)
      timerRef.current = null
    }, delay)
  }

  const runTask = (task: AITask) => {
    if (!project || busy) return
    const meta = taskMeta.find((item) => item.task === task)
    const userMessage: Message = {
      id: uid('m'),
      role: 'user',
      content: `帮我${meta?.label ?? '写一点东西'}。`,
    }
    setMessages((current) => [...current, userMessage])
    schedule(() => {
      const result = generateForTask(project, task, episode?.id)
      setMessages((current) => [
        ...current,
        { id: uid('m'), role: 'assistant', result },
      ])
    })
  }

  const send = () => {
    if (!project || !input.trim() || busy) return
    const text = input.trim()
    const userMessage: Message = { id: uid('m'), role: 'user', content: text }
    setMessages((current) => [...current, userMessage])
    setInput('')
    schedule(() => {
      const lead = projectLead(project)?.name ?? '主角'
      const coLead = projectCoLead(project)?.name ?? '对手'
      const response = [
        `我把这句话放进了《${project.title}》的语境里。`,
        '',
        `**我听到的核心是**：${text}`,
        '',
        `如果把它落到第 ${episode?.number ?? 1} 集，可以先做三件事：`,
        '',
        `1. 让${lead}在这句话出现之前，先做一个与台词相反的动作。观众会先记住矛盾，再记住信息。`,
        `2. 把${coLead}的反应延迟 2 秒。短剧里，沉默比解释更有钩子。`,
        '3. 在场景最后留一个物件特写，作为下一集的记忆点。',
        '',
        `> 想直接写进项目，可以用下方「续写一场戏」或「本集开场钩子」，我会按你现在的设定生成。`,
      ].join('\n')
      setMessages((current) => [
        ...current,
        { id: uid('m'), role: 'assistant', content: response },
      ])
    })
  }

  const applyResult = (message: Message) => {
    if (!project || !message.result || message.applied) return
    const result = message.result
    const episodeForApply =
      project.episodes.find((item) => item.id === episode?.id) ?? project.episodes[0]

    onUpdateProject((currentProject) => {
      let next = { ...currentProject }
      let activityText = ''

      if (result.task === 'synopsis') {
        const clean = result.content
          .split('\n')
          .filter((line) => !line.startsWith('**《') && !line.startsWith('>'))
          .join('\n')
          .replace(/\*\*/g, '')
          .replace(/^#+\s*/gm, '')
          .trim()
        next.synopsis = clean || currentProject.synopsis
        activityText = '用 AI 重写了故事梗概'
      }

      if (result.task === 'characters') {
        const generated = makeGeneratedCharacters(currentProject).filter(
          (character) => !currentProject.characters.some((item) => item.name === character.name),
        )
        next.characters = [...currentProject.characters, ...generated]
        activityText = '从 AI 建议中加入 2 个新角色'
      }

      if (result.task === 'episodes') {
        const generated = makeGeneratedEpisodes(currentProject)
        next.episodes = [...currentProject.episodes, ...generated]
        next.episodesPlanned = Math.max(
          currentProject.episodesPlanned,
          currentProject.episodes.length + generated.length,
        )
        activityText = `从 AI 建议中追加第 ${generated[0]?.number}–${generated[generated.length - 1]?.number} 集`
      }

      if (result.task === 'hook' && episodeForApply) {
        const lead = projectLead(currentProject)?.name ?? '主角'
        const coLead = projectCoLead(currentProject)?.name ?? '对手'
        next.episodes = currentProject.episodes.map((item) =>
          item.id === episodeForApply.id
            ? {
                ...item,
                hook: `${lead}在完全不该出现的地方，看见了自己的名字。`,
                cliffhanger: `${coLead}走过来，平静地把那个名字擦掉：你看错了。`,
              }
            : item,
        )
        activityText = `为第 ${episodeForApply.number} 集采用了 AI 钩子`
      }

      if (result.task === 'scene' && episodeForApply) {
        const generatedScene = makeGeneratedScene(currentProject, episodeForApply.id)
        const generatedShots = makeShotsForScene(currentProject, generatedScene)
        next.scenes = [...currentProject.scenes, generatedScene]
        next.shots = [...currentProject.shots, ...generatedShots]
        next.episodes = currentProject.episodes.map((item) =>
          item.id === episodeForApply.id && item.status === '大纲'
            ? { ...item, status: '剧本' as const }
            : item,
        )
        activityText = `为第 ${episodeForApply.number} 集写入一场 AI 新戏`
      }

      if (result.task === 'pitch') {
        const line = result.content
          .split('\n')
          .find((item) => item.trim().startsWith('1. '))
        if (line) {
          next.logline = line.replace(/^1\.\s*/, '').replace(/\*\*/g, '').trim()
          activityText = '用 AI 版本更新了一句话梗概'
        }
      }

      next = {
        ...next,
        progress: Math.min(99, (currentProject.progress ?? 0) + 2),
        updatedAt: nowISO(),
        activity: [
          {
            id: uid('a'),
            type: result.task === 'characters' ? 'character' : result.task === 'scene' ? 'script' : 'outline',
            text: activityText || `应用了 AI 建议：${result.title}`,
            time: '刚刚',
          },
          ...currentProject.activity,
        ],
      }
      return next
    })

    setMessages((current) =>
      current.map((item) => (item.id === message.id ? { ...item, applied: true } : item)),
    )
    toast.notify('已写入项目', result.applyLabel)
  }

  return (
    <div className="ai-overlay" onMouseDown={onClose}>
      <aside className="ai-drawer" onMouseDown={(event) => event.stopPropagation()}>
        <header className="ai-head">
          <div className="ai-title">
            <span className="ai-avatar"><Bot size={19} /></span>
            <div>
              <div className="ai-title-line">
                <h2>AI 编剧间</h2>
                <span className="ai-beta">BETA</span>
              </div>
              <p><span className="ai-live-dot" /> 本地灵感引擎 · 已载入项目上下文</p>
            </div>
          </div>
          <button className="icon-btn" onClick={onClose} aria-label="关闭 AI 编剧">
            <X size={18} />
          </button>
        </header>

        {project ? (
          <div className="ai-context">
            <span className={`project-dot cover-${project.cover}`} />
            <span className="ai-context-title">{project.title}</span>
            <span className="ai-context-sep">/</span>
            <span>{episode ? `第 ${episode.number} 集 · ${episode.title}` : '全剧'}</span>
            <span className="ai-context-format">{project.format}</span>
          </div>
        ) : null}

        <div className="ai-scroll" ref={scrollRef}>
          <div className="ai-intro-card">
            <Sparkles size={16} />
            <div>
              <strong>从「大概不错」到「能拍出来」</strong>
              <p>我会基于当前人物、伏笔与分集节奏给方案。所有内容都需要你确认后才写入。</p>
            </div>
          </div>

          {messages.map((message, index) => (
            <div key={message.id} className={`ai-message ai-message-${message.role}`}>
              {message.role === 'assistant' ? (
                <span className="ai-message-avatar"><Bot size={14} /></span>
              ) : null}
              <div className="ai-bubble-wrap">
                <div className="ai-message-meta">
                  <span>{message.role === 'assistant' ? '幕间 AI' : '你'}</span>
                  <span>{index === 0 ? '刚刚' : '现在'}</span>
                </div>
                <div className="ai-bubble">
                  {message.result ? (
                    <>
                      <div className="ai-result-head">
                        <span className="ai-result-icon"><Wand2 size={13} /></span>
                        <strong>{message.result.title}</strong>
                      </div>
                      <MarkdownLite text={message.result.content} />
                      <button
                        className={`ai-apply ${message.applied ? 'is-applied' : ''}`}
                        disabled={message.applied}
                        onClick={() => applyResult(message)}
                      >
                        {message.applied ? <Check size={14} /> : <ArrowUp size={14} />}
                        {message.applied ? '已写入项目' : message.result.applyLabel}
                      </button>
                    </>
                  ) : message.role === 'assistant' ? (
                    <MarkdownLite text={message.content ?? ''} />
                  ) : (
                    <p className="ai-plain">{message.content}</p>
                  )}
                </div>
              </div>
            </div>
          ))}

          {busy ? (
            <div className="ai-message ai-message-assistant">
              <span className="ai-message-avatar"><Bot size={14} /></span>
              <div className="ai-bubble ai-typing">
                <span className="typing-dots"><i /><i /><i /></span>
                <span>{busyLabel}</span>
              </div>
            </div>
          ) : null}

          <div className="ai-quick-section">
            <span className="ai-quick-title">你可以让我</span>
            <div className="ai-quick-grid">
              {taskMeta.map((item) => {
                const Icon = item.icon
                return (
                  <button
                    key={item.task}
                    className="ai-quick-card"
                    disabled={busy}
                    onClick={() => runTask(item.task)}
                  >
                    <span className="ai-quick-icon"><Icon size={15} /></span>
                    <span>
                      <strong>{item.label}</strong>
                      <small>{item.hint}</small>
                    </span>
                  </button>
                )
              })}
            </div>
          </div>
        </div>

        <footer className="ai-composer">
          <div className="ai-input-wrap">
            <textarea
              value={input}
              onChange={(event) => setInput(event.target.value)}
              onKeyDown={(event) => {
                if (event.key === 'Enter' && !event.shiftKey) {
                  event.preventDefault()
                  send()
                }
              }}
              placeholder="告诉我你卡在哪里，或粘贴一段想改的戏…"
              rows={2}
              disabled={!project}
            />
            <button className="ai-send" disabled={!input.trim() || busy} onClick={send} aria-label="发送">
              <ArrowUp size={16} />
            </button>
          </div>
          <div className="ai-composer-foot">
            <span><Film size={12} /> 结合全剧上下文生成</span>
            <span>内容由本地演示引擎生成，请审核后使用</span>
          </div>
        </footer>
      </aside>
    </div>
  )
}
