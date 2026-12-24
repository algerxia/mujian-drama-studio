import { BookOpen, Clapperboard, Download, FileText, RefreshCw, Sparkles, Trash2, Upload } from 'lucide-react'
import { useRef, useState } from 'react'
import { api, formatTime, statusLabel, type NovelBrief } from '../api'
import type { NavProps } from '../App'
import { Modal, PageHead, Progress, Spinner, StatusBadge, useLoader, useToast } from '../ui'

export default function NovelLibrary({ navigate }: NavProps) {
  const toast = useToast()
  const { data: novels, reload, error } = useLoader(() => api.novels(), [], 3000)
  const [mode, setMode] = useState<'file' | 'batch' | 'text'>('file')
  const [title, setTitle] = useState('')
  const [author, setAuthor] = useState('')
  const [quick, setQuick] = useState(false)
  const [text, setText] = useState('')
  const [busy, setBusy] = useState(false)
  const [batchFiles, setBatchFiles] = useState<File[]>([])
  const [batchResult, setBatchResult] = useState<Awaited<ReturnType<typeof api.uploadNovelBatch>> | null>(null)
  const [deleteTarget, setDeleteTarget] = useState<NovelBrief | null>(null)
  const [deleting, setDeleting] = useState(false)
  const fileRef = useRef<HTMLInputElement>(null)
  const batchRef = useRef<HTMLInputElement>(null)

  const switchMode = (next: 'file' | 'batch' | 'text') => {
    setMode(next)
    if (fileRef.current) fileRef.current.value = ''
    if (batchRef.current) batchRef.current.value = ''
    setBatchFiles([])
    setBatchResult(null)
  }

  const upload = async () => {
    if (mode === 'batch') {
      const files = batchFiles.length ? batchFiles : Array.from(batchRef.current?.files || [])
      if (!files.length) {
        toast('请先选择至少一个 txt / md / pdf 文件', 'error')
        return
      }
      if (files.length > 50) {
        toast('单次最多批量导入 50 个文件', 'error')
        return
      }
      const form = new FormData()
      for (const file of files) form.append('files', file)
      form.append('author', author)
      form.append('quick', quick ? 'true' : 'false')
      setBusy(true)
      try {
        const res = await api.uploadNovelBatch(form)
        setBatchResult(res)
        const ok = res.imported.length
        const fail = res.failed.length
        toast(`批量导入完成：成功 ${ok} 本${fail ? `，失败 ${fail} 本` : ''}`, fail ? 'info' : 'success')
        setBatchFiles([])
        if (batchRef.current) batchRef.current.value = ''
        await reload()
      } catch (e: any) {
        toast(e?.message || '批量上传失败', 'error')
      } finally {
        setBusy(false)
      }
      return
    }
    if (mode === 'file') {
      const file = fileRef.current?.files?.[0]
      if (!file) {
        toast('请先选择 txt / md / pdf 文件', 'error')
        return
      }
      const form = new FormData()
      form.append('file', file)
      form.append('title', title)
      form.append('author', author)
      form.append('quick', quick ? 'true' : 'false')
      setBusy(true)
      try {
        const res = await api.uploadNovel(form)
        toast('小说已导入，开始抽取世界观', 'success')
        setTitle('')
        setAuthor('')
        if (fileRef.current) fileRef.current.value = ''
        await reload()
        navigate('novel', res.novel.id)
      } catch (e: any) {
        toast(e?.message || '上传失败', 'error')
      } finally {
        setBusy(false)
      }
    } else {
      if (!text.trim()) {
        toast('请粘贴小说文本', 'error')
        return
      }
      setBusy(true)
      try {
        const res = await api.createNovelText({ title: title || '未命名小说', author: author || '佚名', text })
        toast('小说已创建，开始抽取世界观', 'success')
        setText('')
        setTitle('')
        setAuthor('')
        await reload()
        navigate('novel', res.novel.id)
      } catch (e: any) {
        toast(e?.message || '创建失败', 'error')
      } finally {
        setBusy(false)
      }
    }
  }

  const confirmRemove = async () => {
    if (!deleteTarget || deleting) return
    setDeleting(true)
    try {
      await api.deleteNovel(deleteTarget.id)
      toast(`已删除《${deleteTarget.title}》`, 'success')
      setDeleteTarget(null)
      await reload()
    } catch (e: any) {
      toast(e?.message || '删除失败', 'error')
    } finally {
      setDeleting(false)
    }
  }

  const startProject = async (novelId: string) => {
    try {
      const p = await api.createProject({ novel_id: novelId, format: '竖屏', episodes_planned: 3, episode_duration: 120, auto_plan: true })
      navigate('studio', p.id)
    } catch (e: any) {
      toast(e?.message || '创建项目失败', 'error')
    }
  }

  return (
    <div className="page">
      <PageHead
        title="小说书库"
        subtitle="上传或批量导入小说后，系统会为每本小说分章分块、向量化原文，并抽取人物/地点/时间/事件建立独立的世界网络。"
        actions={
          <>
            <button className="btn btn-primary" onClick={() => navigate('novelgen')}>
              <Sparkles size={15} /> 原创小说生成
            </button>
            <button className="btn" onClick={() => void reload()}>
              <RefreshCw size={15} /> 刷新
            </button>
          </>
        }
      />
      {error && <div className="alert alert-error">{error}</div>}

      <section className="panel upload-panel">
        <div className="upload-tabs">
          <button className={`tab-btn ${mode === 'file' ? 'active' : ''}`} onClick={() => switchMode('file')}>
            <Upload size={15} /> 上传文件
          </button>
          <button className={`tab-btn ${mode === 'batch' ? 'active' : ''}`} onClick={() => switchMode('batch')}>
            <Upload size={15} /> 批量导入
          </button>
          <button className={`tab-btn ${mode === 'text' ? 'active' : ''}`} onClick={() => switchMode('text')}>
            <FileText size={15} /> 粘贴文本
          </button>
        </div>
        <div className="upload-body">
          <div className="form-grid two">
            {mode !== 'batch' && (
              <label className="field">
                <span className="field-label">书名</span>
                <input className="input" value={title} onChange={(e) => setTitle(e.target.value)} placeholder="留空则自动识别 / 使用文件名" />
              </label>
            )}
            <label className="field">
              <span className="field-label">{mode === 'batch' ? '作者（应用到本批全部文件）' : '作者'}</span>
              <input className="input" value={author} onChange={(e) => setAuthor(e.target.value)} placeholder="佚名" />
            </label>
          </div>
          {mode === 'file' ? (
            <div className="file-drop">
              <input ref={fileRef} type="file" accept=".txt,.md,.pdf" />
              <label className="check-line">
                <input type="checkbox" checked={quick} onChange={(e) => setQuick(e.target.checked)} />
                <span>快速模式：只抽取前 3 章用于试跑（之后可在小说页「重建世界观」选完整模式）</span>
              </label>
            </div>
          ) : mode === 'batch' ? (
            <div className="file-drop">
              <input
                ref={batchRef}
                type="file"
                accept=".txt,.md,.pdf"
                multiple
                onChange={(e) => setBatchFiles(Array.from(e.target.files || []))}
              />
              <div className="muted small">
                {batchFiles.length
                  ? `已选择 ${batchFiles.length} 个文件：${batchFiles.slice(0, 5).map((f) => f.name).join('、')}${batchFiles.length > 5 ? ' 等' : ''}`
                  : '可一次选择多个 txt / md / pdf 文件；文件名将作为书名，每本小说独立建库并各自进入后台处理。'}
              </div>
              <label className="check-line">
                <input type="checkbox" checked={quick} onChange={(e) => setQuick(e.target.checked)} />
                <span>快速模式：每个文件只抽取前 3 章用于试跑（之后可在小说页「重建世界观」选完整模式）</span>
              </label>
            </div>
          ) : (
            <>
              <textarea
                className="input textarea"
                rows={7}
                value={text}
                onChange={(e) => setText(e.target.value)}
                placeholder="粘贴小说正文（支持多章，系统会按「第X章」自动分章）…"
              />
              <label className="check-line">
                <input type="checkbox" checked={quick} onChange={(e) => setQuick(e.target.checked)} />
                <span>快速模式：只抽取前 3 章用于试跑</span>
              </label>
            </>
          )}
          <div className="upload-actions">
            <span className="muted small">
              {mode === 'batch'
                ? '批量模式：每个文件单独创建独立小说，书名取文件名，作者批量共用；每个文件分别进入后台处理。'
                : '支持 txt / md / pdf；向量模型 bge-m3，带 JSON 容错抽取。导入后自动开始后台处理。'}
            </span>
            <button className="btn btn-primary" onClick={() => void upload()} disabled={busy}>
              {busy ? '处理中…' : mode === 'batch' ? '批量导入并抽取世界观' : '导入并抽取世界观'}
            </button>
          </div>
        </div>
      </section>

      {batchResult && (
        <section className="panel batch-result-panel">
          <div className="panel-head">
            <h2>批量导入结果</h2>
            <span className="muted small">
              共 {batchResult.total} 个文件：成功 {batchResult.imported.length} 本，失败 {batchResult.failed.length} 本
            </span>
          </div>
          {batchResult.imported.length > 0 && (
            <div className="batch-result-list">
              {batchResult.imported.map((x) => (
                <div key={x.novel.id} className="batch-result-row">
                  <span className="muted small">{x.filename}</span>
                  <button className="link-btn" onClick={() => navigate('novel', x.novel.id)}>
                    《{x.novel.title}》
                  </button>
                  <StatusBadge status={x.job.status} />
                </div>
              ))}
            </div>
          )}
          {batchResult.failed.length > 0 && (
            <div className="alert alert-error">
              失败文件：
              <ul>
                {batchResult.failed.map((x, i) => (
                  <li key={`${x.filename}-${i}`}>
                    {x.filename}：{x.error}
                  </li>
                ))}
              </ul>
            </div>
          )}
          <button className="link-btn" onClick={() => navigate('jobs')}>
            查看任务队列 →
          </button>
        </section>
      )}

      {novels && novels.length > 0 ? (
        <div className="novel-grid">
          {novels.map((n) => (
            <div key={n.id} className="panel novel-card">
              <div className="novel-card-head">
                <div className="novel-cover">
                  <BookOpen size={22} />
                </div>
                <div className="novel-title-wrap">
                  <div className="novel-title" onClick={() => navigate('novel', n.id)}>
                    {n.title}
                  </div>
                  <div className="novel-author">{n.author}</div>
                </div>
                <div className="meta-row">
                  {n.is_generated && <span className="chip">原创生成</span>}
                  <StatusBadge status={n.status} />
                </div>
              </div>
              <p className="novel-synopsis">{n.synopsis || '暂无简介'}</p>
              {n.status === 'processing' && (
                <div className="novel-progress">
                  <Progress value={n.progress} small />
                  <span className="muted small">{Math.round(n.progress * 100)}%</span>
                </div>
              )}
              {n.error && n.status !== 'failed' && <div className="warn-text small">{n.error}</div>}
              {n.status === 'failed' && <div className="error-text small">{n.error}</div>}
              <div className="meta-row">
                <span className="chip">{n.chapter_count} 章</span>
                <span className="chip">{n.char_count.toLocaleString()} 字</span>
                <span className="chip">{n.entity_count} 实体</span>
                <span className="chip">{n.event_count} 事件</span>
                <span className="chip">{n.chunk_count} 文本块</span>
              </div>
              <div className="novel-card-foot">
                <span className="muted small">{n.status === 'ready' ? `更新于 ${formatTime(n.updated_at)}` : statusLabel(n.status)}</span>
                <div className="row-gap">
                  <a
                    className="btn btn-sm"
                    href={`/api/novels/${n.id}/download`}
                    download
                    title="下载小说 TXT"
                  >
                    <Download size={14} /> 下载
                  </a>
                  <button className="btn btn-sm" onClick={() => navigate('novel', n.id)}>
                    <BookOpen size={14} /> 世界观
                  </button>
                  <button className="btn btn-sm btn-primary-ghost" onClick={() => void startProject(n.id)}>
                    <Clapperboard size={14} /> 开始改编
                  </button>
                  <button className="icon-btn danger" onClick={() => setDeleteTarget(n)} aria-label="删除小说" title="删除小说">
                    <Trash2 size={15} />
                  </button>
                </div>
              </div>
            </div>
          ))}
        </div>
      ) : (
        <div className="empty-small">还没有小说，先在上方导入一本吧。</div>
      )}

      {deleteTarget && (
        <Modal
          title="删除小说"
          onClose={() => {
            if (!deleting) setDeleteTarget(null)
          }}
          footer={
            <>
              <button className="btn" onClick={() => setDeleteTarget(null)} disabled={deleting}>
                取消
              </button>
              <button className="btn btn-danger" onClick={() => void confirmRemove()} disabled={deleting}>
                {deleting ? <Spinner size={14} /> : <Trash2 size={14} />} 确认删除
              </button>
            </>
          }
        >
          <p>
            确定删除《<b>{deleteTarget.title}</b>》及其世界观与关联项目？
          </p>
          <p className="muted small">
            删除后不可恢复：章节、实体/事件、向量库 collection、图数据库节点以及关联项目/剧本/媒体都会一并清理。
          </p>
          {deleteTarget.status === 'processing' && (
            <div className="alert alert-warn">
              该小说仍在后台处理。删除会先取消后台任务，并可能在任务队列留下一条失败记录；小说本身会立即从书库移除。
            </div>
          )}
        </Modal>
      )}
    </div>
  )
}
