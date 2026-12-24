import { Clapperboard, FilePlus2, Plus, Sparkles, Trash2 } from 'lucide-react'
import { useEffect, useState } from 'react'
import { api, formatTime, type AutoPlanResponse } from '../api'
import type { NavProps } from '../App'
import { Empty, Field, Modal, PageHead, Spinner, StatusBadge, useLoader, useToast } from '../ui'

export default function ProjectsView({ navigate }: NavProps) {
  const toast = useToast()
  const { data, reload, error } = useLoader(() => Promise.all([api.projects(), api.novels()]), [], 5000)
  const projects = data?.[0] || []
  const novels = data?.[1] || []
  const [open, setOpen] = useState(false)
  const [form, setForm] = useState({
    novel_id: '',
    title: '',
    style: '',
    format: '竖屏',
    episodes_planned: 3,
    episode_duration: 120,
  })
  const [creating, setCreating] = useState(false)
  const [autoPlanEnabled, setAutoPlanEnabled] = useState(true)
  const [autoPlan, setAutoPlan] = useState<AutoPlanResponse | null>(null)
  const [planning, setPlanning] = useState(false)
  const [planError, setPlanError] = useState('')
  const [deleteTarget, setDeleteTarget] = useState<{ id: string; title: string } | null>(null)
  const [deleting, setDeleting] = useState(false)

  const loadAutoPlan = async (novelId: string) => {
    setPlanning(true)
    setPlanError('')
    setAutoPlan(null)
    try {
      const plan = await api.autoPlan(novelId)
      setAutoPlan(plan)
      setForm((prev) => ({
        ...prev,
        episodes_planned: Math.max(1, plan.episodes.length),
        episode_duration: Math.max(40, Math.round(plan.meta.average_duration_sec || 50)),
      }))
    } catch (e: any) {
      setPlanError(e?.message || '自动分集失败')
    } finally {
      setPlanning(false)
    }
  }

  useEffect(() => {
    if (!open) return
    if (!autoPlanEnabled) {
      setAutoPlan(null)
      setPlanError('')
      return
    }
    if (!form.novel_id) {
      setAutoPlan(null)
      setPlanError('')
      return
    }
    void loadAutoPlan(form.novel_id)
    // 只由打开弹窗、自动模式或小说切换触发；计划结果本身不参与依赖。
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, autoPlanEnabled, form.novel_id])

  const create = async () => {
    if (!form.novel_id) {
      toast('请选择一部小说', 'error')
      return
    }
    if (autoPlanEnabled && !autoPlan) {
      toast('自动分集还没完成，请稍候；或取消“自动切分集数”后手动设集数', 'error')
      return
    }
    setCreating(true)
    try {
      const p = await api.createProject({
        novel_id: form.novel_id,
        title: form.title,
        style: form.style,
        format: form.format,
        episodes_planned: Number(form.episodes_planned),
        episode_duration: Number(form.episode_duration),
        auto_plan: autoPlanEnabled,
      })
      toast('项目已创建，进入制作台', 'success')
      setOpen(false)
      navigate('studio', p.id)
    } catch (e: any) {
      toast(e?.message || '创建失败', 'error')
    } finally {
      setCreating(false)
    }
  }

  const confirmRemove = async () => {
    if (!deleteTarget || deleting) return
    setDeleting(true)
    try {
      await api.deleteProject(deleteTarget.id)
      toast(`项目「${deleteTarget.title}」已删除`, 'success')
      setDeleteTarget(null)
      await reload()
    } catch (e: any) {
      toast(e?.message || '删除失败', 'error')
    } finally {
      setDeleting(false)
    }
  }

  return (
    <div className="page">
      <PageHead
        title="项目与剧本"
        subtitle="每部小说可改编成一个或多个短剧项目，每个项目独立设置风格、画幅、集数与单集时长。"
        actions={
          <button className="btn btn-primary" onClick={() => setOpen(true)}>
            <Plus size={15} /> 新建项目
          </button>
        }
      />
      {error && <div className="alert alert-error">{error}</div>}
      {!projects.length ? (
        <Empty
          icon={<Clapperboard size={28} />}
          title="还没有短剧项目"
          text="先从小说书库导入一本小说，抽取世界观后即可创建短剧项目。"
          action={
            <button className="btn btn-primary" onClick={() => navigate('novels')}>
              去导入小说
            </button>
          }
        />
      ) : (
        <div className="project-grid">
          {projects.map((p) => (
            <div key={p.id} className="panel project-card">
              <div className="project-card-top">
                <div>
                  <div className="project-title" onClick={() => navigate('studio', p.id)}>
                    {p.title}
                  </div>
                  <div className="project-sub">原著《{p.novel_title}》</div>
                </div>
                <StatusBadge status={p.status} />
              </div>
              <p className="project-synopsis">{p.synopsis || '暂无简介'}</p>
              <div className="meta-row">
                <span className="chip">{p.format} {p.aspect_ratio}</span>
                <span className="chip">
                  {p.episodes.length}/{p.episodes_planned} 集已出剧本
                </span>
                {p.episode_plan?.length ? (
                  <span className="chip chip-hot">自动切分 {p.episode_plan.length} 集 · 40–60s</span>
                ) : (
                  <span className="chip">单集约 {p.episode_duration}s</span>
                )}
              </div>
              <div className="project-style">风格：{p.style}</div>
              <div className="project-card-foot">
                <span className="muted small">更新于 {formatTime(p.updated_at)}</span>
                <div className="row-gap">
                  <button className="btn btn-sm" onClick={() => navigate('studio', p.id)}>
                    <Clapperboard size={14} /> 进入制作台
                  </button>
                  <button className="icon-btn danger" onClick={() => setDeleteTarget({ id: p.id, title: p.title })} aria-label="删除项目" title="删除项目">
                    <Trash2 size={15} />
                  </button>
                </div>
              </div>
            </div>
          ))}
        </div>
      )}

      {open && (
        <Modal
          title="新建短剧项目"
          onClose={() => setOpen(false)}
          wide
          footer={
            <>
              <button className="btn" onClick={() => setOpen(false)}>
                取消
              </button>
              <button className="btn btn-primary" onClick={() => void create()} disabled={creating}>
                {creating ? '创建中…' : '创建并进入制作台'}
              </button>
            </>
          }
        >
          <label className="check-line">
            <input
              type="checkbox"
              checked={autoPlanEnabled}
              onChange={(e) => setAutoPlanEnabled(e.target.checked)}
            />
            <span>
              <Sparkles size={13} /> 自动切分集数：按知识图谱高冲突节点压缩，每集 40–60 秒、时长不固定；不按字数均摊。
            </span>
          </label>
          <div className="form-grid">
            <Field label="选择原著小说" hint="一个项目只改编一本小说；多本融合请先生成原创小说再选它">
              <select className="input" value={form.novel_id} onChange={(e) => setForm({ ...form, novel_id: e.target.value })}>
                <option value="">请选择…</option>
                {novels.map((n) => (
                  <option key={n.id} value={n.id}>
                    {n.title}（{n.chapter_count} 章 · {n.entity_count} 实体）
                  </option>
                ))}
              </select>
            </Field>
            <Field label="项目名称" hint="留空则使用小说名">
              <input className="input" value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} placeholder="例如：长夜有灯·竖屏短剧" />
            </Field>
            <Field label="画幅">
              <div className="segmented">
                {['竖屏', '横屏'].map((f) => (
                  <button
                    key={f}
                    type="button"
                    className={`segmented-btn ${form.format === f ? 'active' : ''}`}
                    onClick={() => setForm({ ...form, format: f })}
                  >
                    {f}（{f === '竖屏' ? '9:16' : '16:9'}）
                  </button>
                ))}
              </div>
            </Field>
            <Field label="画面风格" hint="用于出图和分镜提示词">
              <input
                className="input"
                value={form.style}
                onChange={(e) => setForm({ ...form, style: e.target.value })}
                placeholder="电影感写实短剧，自然光，胶片质感"
              />
            </Field>
            <div className="form-row">
              <Field label="计划集数" hint={autoPlanEnabled ? '自动切分结果；取消勾选可手动设置' : '手动设置'}>
                <input
                  className="input"
                  type="number"
                  min={1}
                  max={200}
                  value={form.episodes_planned}
                  disabled={autoPlanEnabled}
                  onChange={(e) => setForm({ ...form, episodes_planned: Number(e.target.value) })}
                />
              </Field>
              <Field
                label="单集时长（秒）"
                hint={autoPlanEnabled ? '自动分集为 40–60 秒可变时长，不固定' : '竖屏短剧常用 90–180 秒；1–3 分钟一集约 8–15 个分镜'}
              >
                <input
                  className="input"
                  type="number"
                  min={15}
                  max={300}
                  step={15}
                  value={form.episode_duration}
                  disabled={autoPlanEnabled}
                  onChange={(e) => setForm({ ...form, episode_duration: Number(e.target.value) })}
                />
              </Field>
            </div>
          </div>
          {autoPlanEnabled && (
            <div className="plan-preview">
              {planning ? (
                <div className="hint-line">
                  <Spinner size={14} /> 正在按知识图谱高冲突节点切分…
                </div>
              ) : planError ? (
                <div className="alert alert-error">{planError}</div>
              ) : autoPlan ? (
                <>
                  <div className="plan-summary">
                    <Sparkles size={14} />
                    <span>
                      预计 <b>{autoPlan.episodes.length}</b> 集 · 每集 {autoPlan.meta.target_min_sec}–{autoPlan.meta.target_max_sec}s（不固定） · 覆盖{' '}
                      {autoPlan.meta.selected_chapters}/{autoPlan.meta.total_chapters} 章 · 从 {autoPlan.meta.total_events} 个图谱事件中保留{' '}
                      {autoPlan.meta.selected_beats} 个高冲突节拍（每章最多 {autoPlan.meta.max_beats_per_chapter} 个）
                    </span>
                    <button
                      type="button"
                      className="link-btn"
                      onClick={() => form.novel_id && void loadAutoPlan(form.novel_id)}
                    >
                      重新切分
                    </button>
                  </div>
                  <div className="plan-episodes">
                    {autoPlan.episodes.map((ep) => (
                      <div key={ep.number} className="plan-episode">
                        <span className="plan-episode-no">第 {ep.number} 集</span>
                        <span className="chip chip-hot">{ep.duration_sec}s</span>
                        <span className="plan-episode-chapters">第 {ep.chapters.join('、')} 章</span>
                        <span className="plan-episode-tags">
                          {ep.beats.map((b) => b.satisfaction_tag).filter((v, i, a) => a.indexOf(v) === i).join(' / ')}
                        </span>
                      </div>
                    ))}
                  </div>
                  <div className="muted small">
                    共 {autoPlan.episodes.length} 集。未覆盖章节和未选事件视为低冲突/日常铺垫，不占分集容量；每集时长随高冲突节拍数量与强度在 40–60 秒内浮动。
                  </div>
                </>
              ) : (
                <div className="hint-line">选择原著后，系统会自动计算 40–60 秒的分集方案。</div>
              )}
            </div>
          )}
          <div className="hint-line">
            一个项目只使用一本小说。要把书库里的多本书融合成一个新故事，请先到
            <button
              type="button"
              className="link-btn"
              onClick={() => {
                setOpen(false)
                navigate('novelgen')
              }}
            >
              小说生成器
            </button>
            生成一本原创融合小说，再回来选择它。
          </div>
          <div className="hint-line">
            <FilePlus2 size={13} /> 创建后在工作台点击「生成剧本」，系统会自动检索图谱与原文生成剧本和分镜。
          </div>
        </Modal>
      )}

      {deleteTarget && (
        <Modal
          title="删除短剧项目"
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
            确定删除项目「<b>{deleteTarget.title}</b>」及其剧本、分镜与媒体文件？
          </p>
          <p className="muted small">删除后不可恢复；项目素材、分集、场景/分镜、媒体记录以及 MinIO 中的项目媒体都会一并清理。</p>
        </Modal>
      )}
    </div>
  )
}
