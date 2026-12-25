import { BookOpen, RefreshCw, RotateCcw, Sparkles } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import type { Job } from '../api'
import { api } from '../api'
import type { NavProps } from '../App'
import { PageHead, Progress, StatusBadge, useLoader, useToast } from '../ui'

type GeneratedResult = {
  novel_id?: string
  title?: string
  char_count?: number
  chapter_count?: number
  target_chars?: number
  originality?: {
    ngram_overlap_ratio?: number
    banned_name_hit_count?: number
    overlap_examples?: string[]
  }
  ingest?: { warning?: string; entities?: number; events?: number; facts?: number }
}

export default function NovelGenerator({ navigate }: NavProps) {
  const toast = useToast()
  const novelsL = useLoader(() => api.novels(), [], 8000)
  const skillsL = useLoader(() => api.novelSkills(), [])
  const [selected, setSelected] = useState<string[]>([])
  const [targetChars, setTargetChars] = useState(100000)
  const [title, setTitle] = useState('')
  const [author, setAuthor] = useState('幕间原创')
  const [genre, setGenre] = useState('')
  const [premise, setPremise] = useState('')
  const [extraPrompt, setExtraPrompt] = useState('')
  const [autoAnalyze, setAutoAnalyze] = useState(false)
  const [starting, setStarting] = useState(false)
  const [resuming, setResuming] = useState(false)
  const [job, setJob] = useState<Job | null>(null)

  const novels = novelsL.data || []
  const skillCount = Number((skillsL.data as { skill_count?: number } | null)?.skill_count || 0)

  useEffect(() => {
    if (!novelsL.data || selected.length) return
    const usable = novelsL.data.filter((n) => n.status !== 'processing')
    const preferred = usable.filter((n) => !n.is_generated)
    const initial = (preferred.length ? preferred : usable).slice(0, 5)
    if (initial.length) setSelected(initial.map((n) => n.id))
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [novelsL.data])

  useEffect(() => {
    if (!job || job.status === 'succeeded' || job.status === 'failed' || job.status === 'cancelled') return
    let stopped = false
    let timer: ReturnType<typeof setTimeout>
    const poll = async () => {
      try {
        const j = await api.job(job.id)
        if (stopped) return
        setJob(j)
        if (j.status === 'succeeded') {
          toast('原创小说生成完成', 'success')
          void novelsL.reload()
        } else if (j.status === 'failed') {
          toast(`生成失败：${j.error || '未知错误'}`, 'error')
        } else if (j.status === 'cancelled') {
          toast('生成已被人为中断，可点击继续执行从已完成章节恢复', 'error')
        } else {
          timer = setTimeout(poll, 2500)
        }
      } catch {
        if (!stopped) timer = setTimeout(poll, 4000)
      }
    }
    timer = setTimeout(poll, 1000)
    return () => {
      stopped = true
      clearTimeout(timer)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [job?.id, job?.status])

  useEffect(() => {
    // 刷新页面后恢复最近一次原创小说任务
    api
      .jobs({ limit: 20 })
      .then((jobs) => {
        const activeJob = jobs.find(
          (j) =>
            j.type === 'generate_novel' &&
            (j.status === 'queued' || j.status === 'running' || j.status === 'failed' || j.status === 'cancelled') &&
            !j.resumed_by,
        )
        if (activeJob) setJob(activeJob)
      })
      .catch(() => {})
  }, [])

  const estimateChapters = useMemo(() => Math.max(6, Math.ceil(targetChars / 2500)), [targetChars])
  const result: GeneratedResult | null = job?.status === 'succeeded' ? (job.result as GeneratedResult) : null
  const active = job && (job.status === 'queued' || job.status === 'running')

  const toggleSource = (id: string) => {
    setSelected((prev) => {
      if (prev.includes(id)) return prev.filter((x) => x !== id)
      if (prev.length >= 5) {
        toast('最多参考 5 本来源小说', 'error')
        return prev
      }
      return [...prev, id]
    })
  }

  const start = async () => {
    if (!selected.length) {
      toast('请至少选择一本来源小说', 'error')
      return
    }
    setStarting(true)
    try {
      const started = await api.generateNovel({
        source_novel_ids: selected,
        target_chars: targetChars,
        title,
        author,
        genre,
        premise,
        extra_prompt: extraPrompt,
        auto_analyze: autoAnalyze,
      })
      setJob(started)
      toast('原创小说生成已开始，后台运行中', 'success')
    } catch (e: any) {
      toast(e?.message || '启动失败', 'error')
    } finally {
      setStarting(false)
    }
  }

  const resume = async () => {
    if (!job || resuming) return
    setResuming(true)
    try {
      const next = await api.resumeJob(job.id)
      setJob(next)
      setStarting(false)
      toast('已继续执行：从已完成章节断点继续写作', 'success')
    } catch (e: any) {
      toast(e?.message || '继续执行失败', 'error')
    } finally {
      setResuming(false)
    }
  }

  return (
    <div className="page">
      <PageHead
        title="小说生成器"
        subtitle="把一本或多本参考小说的抽象结构重新融合成一部新的原创长篇；默认目标 10 万字。"
        actions={
          <button className="btn" onClick={() => void novelsL.reload()}>
            <RefreshCw size={15} /> 刷新书库
          </button>
        }
      />
      {(novelsL.error || skillsL.error) && <div className="alert alert-error">{novelsL.error || skillsL.error}</div>}

      <div className="two-col align-start generator-grid">
        <section className="panel">
          <div className="panel-head">
            <h2>
              <BookOpen size={18} /> 选择来源小说
            </h2>
            <span className="muted small">可多选，最多 5 本</span>
          </div>
          {!novels.length ? (
            <div className="empty-small">
              书库还没有小说。先到「小说书库」导入至少一本参考小说。
              <button className="btn btn-sm" onClick={() => navigate('novels')}>
                去导入
              </button>
            </div>
          ) : (
            <div className="source-list">
              {novels.map((n) => (
                <label key={n.id} className="check-line source-item">
                  <input type="checkbox" checked={selected.includes(n.id)} onChange={() => toggleSource(n.id)} />
                  <span>
                    <b>{n.title}</b>
                    <span className="muted small"> · {n.author} · {n.chapter_count} 章 · {n.char_count.toLocaleString()} 字</span>
                    {n.is_generated && <span className="chip">原创生成</span>}
                  </span>
                </label>
              ))}
            </div>
          )}
          <div className="generator-actions">
            <button className="btn btn-sm" onClick={() => navigate('novels')}>
              <BookOpen size={14} /> 导入更多来源小说
            </button>
          </div>
          <div className="hint-line">
            <Sparkles size={13} /> 采用《小说写作：叙事技巧指南（第十版）》内化的 {skillCount || 21} 项长篇写作技能指导结构、人物、场景、视角和修改。
          </div>
          <div className="alert alert-warn generator-warning">
            原创化融合：只提取类型、节奏、结构功能、人物原型、冲突模式和母题；不复用来源书名、人名、地名、组织名、物品名、原句、标志性场景和结局。生成后会做来源专名命中与长片段重合检查，但不能替代出版/商用前的版权审核。
          </div>
        </section>

        <section className="panel">
          <div className="panel-head">
            <h2>生成设置</h2>
          </div>
          <div className="form-grid">
            <label className="field">
              <span className="field-label">目标字数（非空白字符）</span>
              <input
                className="input"
                type="number"
                min={1}
                step={10000}
                value={targetChars}
                onChange={(e) => setTargetChars(Number(e.target.value) || 100000)}
              />
              <span className="muted small">
                默认 100,000 字，<strong>不设字数上限</strong>；字数越大，预计章数越多（当前约 {estimateChapters} 章，每章目标约 {Math.round((targetChars / estimateChapters) * 1.2).toLocaleString()} 字），生成耗时和模型消耗也会相应增加。
              </span>
            </label>
            <label className="field">
              <span className="field-label">书名（留空自动原创）</span>
              <input className="input" value={title} onChange={(e) => setTitle(e.target.value)} placeholder="例如：雪落旧药堂" />
            </label>
            <label className="field">
              <span className="field-label">作者署名</span>
              <input className="input" value={author} onChange={(e) => setAuthor(e.target.value)} />
            </label>
            <label className="field">
              <span className="field-label">类型 / 题材方向（可选）</span>
              <input className="input" value={genre} onChange={(e) => setGenre(e.target.value)} placeholder="例如：民国悬疑、家族复仇、双线探案" />
            </label>
            <label className="field">
              <span className="field-label">核心前提 / 必须保留的创意（可选）</span>
              <textarea className="input textarea" rows={3} value={premise} onChange={(e) => setPremise(e.target.value)} placeholder="例如：女主回到旧城查父案，与宿敌被迫合作；结局揭开旧案与她的身世" />
            </label>
            <label className="field">
              <span className="field-label">额外要求（可选）</span>
              <textarea className="input textarea" rows={3} value={extraPrompt} onChange={(e) => setExtraPrompt(e.target.value)} placeholder="例如：双女主视角、慢热悬疑、每章结尾留钩子、避免感情线狗血" />
            </label>
            <label className="check-line">
              <input type="checkbox" checked={autoAnalyze} onChange={(e) => setAutoAnalyze(e.target.checked)} />
              <span>
                生成后自动构建完整世界观
                <span className="muted small">（实体/事件/知识图谱抽取；耗时会明显增加；不勾选也会做向量化索引）</span>
              </span>
            </label>
          </div>
          <div className="generator-actions">
            <button className="btn btn-primary" onClick={() => void start()} disabled={starting || active || !selected.length}>
              {starting || active ? '生成中…' : '开始生成原创小说'}
            </button>
            <span className="muted small">长任务；可离开页面，完成后再回来或到任务队列查看。</span>
          </div>
        </section>
      </div>

      {active && (
        <section className="panel">
          <div className="panel-head">
            <h2>
              <StatusBadge status={job!.status} /> 生成进度
            </h2>
          </div>
          <Progress value={job!.progress} />
          <div className="hint-line">{job!.message || '等待生成'}</div>
          <div className="muted small">
            目标 {targetChars.toLocaleString()} 字；完成 40 章左右的长篇可能需要较长等待。可离开页面，任务不会中断。
          </div>
        </section>
      )}

      {(job?.status === 'failed' || job?.status === 'cancelled') && (
        <div className="alert alert-error">
          <div>
            {job.status === 'cancelled' ? '生成已被人为中断' : '生成失败'}
            ：{job.error || '未知错误'}。
            {job.type === 'generate_novel'
              ? '继续执行会从已完成的章节断点恢复，不必从头再写。'
              : '可在任务队列查看详情。'}
          </div>
          <div className="row-gap" style={{ marginTop: 8 }}>
            <button className="btn btn-sm btn-primary" onClick={() => void resume()} disabled={resuming}>
              <RotateCcw size={14} /> {resuming ? '正在继续…' : '继续执行'}
            </button>
            <button className="btn btn-sm" onClick={() => navigate('jobs')}>
              去任务队列查看
            </button>
          </div>
        </div>
      )}

      {result?.novel_id && (
        <section className="panel generator-result">
          <div className="panel-head">
            <h2>
              <Sparkles size={18} /> 新书已生成：《{result.title}》
            </h2>
          </div>
          <div className="meta-row">
            <span className="chip">{result.chapter_count || 0} 章</span>
            <span className="chip">{(result.char_count || 0).toLocaleString()} 字</span>
            <span className="chip">目标 {(result.target_chars || 0).toLocaleString()} 字</span>
            {result.originality && (
              <span className="chip">
                来源长片段重合率 {Math.round((result.originality.ngram_overlap_ratio || 0) * 10000) / 100}%
              </span>
            )}
          </div>
          {result.char_count != null && result.target_chars != null && result.char_count < result.target_chars && (
            <div className="alert alert-warn">实际字数低于目标，建议在小说页检查内容或重新生成。</div>
          )}
          {result.ingest?.warning && <div className="alert alert-warn">{result.ingest.warning}</div>}
          <div className="generator-actions">
            <button className="btn btn-primary" onClick={() => navigate('novel', result.novel_id)}>
              打开新小说
            </button>
            <button className="btn" onClick={() => navigate('novels')}>
              去小说书库
            </button>
          </div>
        </section>
      )}
    </div>
  )
}
