import {
  ArrowLeft,
  Clapperboard,
  Copy,
  Download,
  Film,
  Image as ImageIcon,
  LayoutGrid,
  List,
  Play,
  RefreshCw,
  Save,
  Sparkles,
  Video,
  Wand2,
  Workflow,
} from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import {
  api,
  jobLabel,
  type CinematicPromptGroup,
  type Episode,
  type ReactRunResult,
  type ScriptReviewReport,
  type Shot,
  type StoryboardGridResult,
  type CourseNodeLog,
  type VideoGeneration,
} from '../api'
import type { NavProps } from '../App'
import { Empty, JobProgress, Modal, PageHead, Spinner, StatusBadge, useLoader, useToast } from '../ui'
import AssetLibrary from './AssetLibrary'
import BgmPanel from '../components/BgmPanel'
import ProductionCanvas from './ProductionCanvas'

type StudioTab = 'script' | 'assets' | 'storyboard' | 'prompts' | 'render' | 'world'

function reactStopText(result: ReactRunResult): string {
  if (result.stop_reason === 'score_10') return '达到 10/10，已停止'
  if (result.stop_reason === 'score_9_at_max_iterations') return '第 5 轮到达 9 分，按约定收尾'
  if (result.stop_reason === 'max_iterations') return '达到 5 轮上限'
  return ''
}

function reactActionText(action: string): string {
  if (action === 'generated') return '首轮生成'
  if (action === 'revised') return '按审查意见修订'
  if (action === 'reviewed_existing') return '审查现有剧本'
  return action
}

/** 在不改动原始完整提示词的前提下，把“第X场 · 场景｜镜头N”标到每个时间段前。 */
function annotateCinematicPrompt(group: CinematicPromptGroup, ep: Episode): string {
  const text = group.prompt || ''
  if (!text) return text
  const sceneByShot = new Map<number, { no: number; title: string }>()
  for (const scene of ep.scenes || []) {
    for (const shot of scene.shots || []) {
      sceneByShot.set(shot.no, { no: scene.no, title: scene.title })
    }
  }
  const timeRe = /^[ \t]*(\d+(?:\.\d+)?\s*[-–—~至]\s*\d+(?:\.\d+)?)\s*秒[^\n]*/gm
  const matches = Array.from(text.matchAll(timeRe))
  if (!matches.length) return text
  let out = text.slice(0, matches[0].index || 0)
  matches.forEach((match, index) => {
    const shotNo = group.shot_numbers?.[index]
    const scene = shotNo != null ? sceneByShot.get(shotNo) : undefined
    if (scene) out += `第${scene.no}场 · ${scene.title}｜镜头 ${shotNo}\n`
    const start = match.index || 0
    const end = index + 1 < matches.length ? matches[index + 1].index || text.length : text.length
    out += text.slice(start, end)
  })
  return out.trimEnd()
}

/** 课程模式节点分组：2–5 个连续镜头组成 10–13 秒节点（与后端 course_video.py 一致）。 */
function groupCourseShots(shots: Shot[]): Shot[][] {
  const groups: Shot[][] = []
  let current: Shot[] = []
  let total = 0
  for (const shot of shots) {
    const d = Math.max(1, Number(shot.duration) || 4)
    if (current.length && total + d > 13) {
      groups.push(current)
      current = []
      total = 0
    }
    current.push(shot)
    total += d
    if (total >= 10) {
      groups.push(current)
      current = []
      total = 0
    }
  }
  if (current.length) groups.push(current)
  return groups
}

const GRID_STYLE_OPTIONS = [
  { value: 'cinematic', label: '电影写实 · IMAX 65mm' },
  { value: 'color_concept', label: '彩色概念图' },
  { value: 'bw_sketch', label: '黑白线稿' },
  { value: 'watercolor', label: '水彩手绘' },
  { value: 'dark_epic', label: '暗黑史诗' },
  { value: 'new_chinese', label: '新中式电影' },
]

const OPENING_HOOK_OPTIONS = [
  { value: '', label: '自动（按技能与题材）', description: '不额外指定，按题材、原著和本集计划自动选择。' },
  {
    value: 'world_prologue',
    label: '序章式·世界先立（参考片结构）',
    description: '世界奇观 → 公共事件与利益 → 低位主角 → 前世/身份闪回 → 生存钩子；允许有限画外音和一场闪回。',
  },
  {
    value: 'crisis_flashback',
    label: '危机倒叙·先给后果',
    description: '前 1-2 个镜头先给公开危机、羞辱、事故或背叛的结果，再倒叙原因；结尾抛新问题。',
  },
  {
    value: 'rebirth_awakening',
    label: '重生/穿越睁眼',
    description: '主角先睁眼/醒来，用感官错位和身份落差交代换了身体或时空；允许一句画外音。',
  },
  {
    value: 'public_event',
    label: '公共事件群像',
    description: '仙门收徒、退婚、拍卖、拆迁、选秀、审判等公共事件开场，再从中拎出主角。',
  },
  {
    value: 'mystery_object',
    label: '异象/神秘物件',
    description: '先用陨石、古物、账册、照片、尸体或规则异常抓住观众，再让主角接触并触发后果。',
  },
]

/** 成片下方的逐镜视频模型请求/响应日志：提示词全文 + 请求参数 + 模型响应。 */
function VideoGenerationLog({ generations }: { generations?: VideoGeneration[] }) {
  if (!generations?.length) return null
  return (
    <div className="video-gen-log">
      <div className="vg-head">
        <div>
          <h3>发给视频模型的请求与响应</h3>
          <p>
            成片由逐镜生成后硬切拼接，以下为每个分镜实际发送给视频模型的提示词、请求参数和响应。
            每个镜头只发送<strong>首帧 + 尾帧</strong>两张图。
          </p>
        </div>
        <span className="chip">RunningHub · {generations.length} 镜</span>
      </div>
      {generations.map((g, idx) => {
        const req = g.request && typeof g.request === 'object' ? (g.request as Record<string, any>) : null
        const reqBody = req && req.body && typeof req.body === 'object' ? req.body : null
        const reqView = req
          ? reqBody
            ? {
                ...req,
                body: {
                  ...reqBody,
                  prompt: `（见上方“视频生成提示词”，共 ${g.prompt.length} 字；请求中实际发送了完整 prompt）`,
                },
              }
            : req
          : g.request
        const audioCount = Array.isArray(g.reference_audio_names) ? g.reference_audio_names.length : 0
        return (
          <details className="vg-item" key={`${g.shot_id}-${g.task_id}`} open={idx === 0}>
            <summary>
              <span className="vg-sum-title">镜头 {g.shot_no} · {g.duration || g.shot_duration}s</span>
              <span className="vg-sum-meta">
                {g.model || g.provider} · {g.reference_image_count} 图（首/尾帧） · {audioCount} 条音色
                {g.task_id ? ` · task ${g.task_id}` : ''}
              </span>
            </summary>
            <div className="vg-body">
              <div className="vg-chips">
                <span className="chip">{g.reference_image_count} 张输入图</span>
                <span className="chip">{g.resolution || '—'}</span>
                <span className="chip">{g.duration || g.shot_duration}s</span>
                <span className="chip">audio={reqBody?.audio === true ? 'on' : '—'}</span>
                {g.reference_audio_names?.map((name) => (
                  <span className="chip" key={name}>音色：{name}</span>
                ))}
                <span className="chip">状态：{g.status || '—'}</span>
              </div>
              {g.log_source === 'reconstructed_from_saved_result' && (
                <div className="vg-note">
                  本集 6 镜是先生成后补的日志：请求中的图片 base64 与临时音色 URL 已折叠为占位符，
                  响应按当次任务结果回填，提示词与关键参数为当次保存值；后续新任务会保存原始提交/查询响应。
                </div>
              )}
              <div className="vg-block">
                <div className="vg-label-row">
                  <span className="vg-label">视频生成提示词（完整）</span>
                  <button
                    type="button"
                    className="btn btn-sm"
                    onClick={() => navigator.clipboard?.writeText(g.prompt || '').catch(() => undefined)}
                  >
                    <Copy size={13} /> 复制提示词
                  </button>
                </div>
                <pre className="vg-pre vg-prompt">{g.prompt || '（未保存提示词）'}</pre>
              </div>
              <div className="vg-grid">
                <div className="vg-block">
                  <div className="vg-label">发给视频模型的请求参数</div>
                  <pre className="vg-pre">{JSON.stringify(reqView, null, 2)}</pre>
                </div>
                <div className="vg-block">
                  <div className="vg-label">视频模型响应</div>
                  <pre className="vg-pre">{JSON.stringify(g.response || {}, null, 2)}</pre>
                </div>
              </div>
            </div>
          </details>
        )
      })}
      <p className="vg-caption">
        请求中的 imageUrls 实际以 base64 data URL 发送，日志里折叠为文件名；Authorization 已脱敏。prompt 与参数均为当次发送值。
      </p>
    </div>
  )
}

/** 课程模式：成片下方的节点级请求/响应日志（RunningHub HappyWan / Seedance 2.5 等参考生视频）。 */
function CourseNodeLog({ logs }: { logs?: CourseNodeLog[] }) {
  if (!logs?.length) return null
  const engine = logs[0]?.model || logs[0]?.provider || '视频模型'
  return (
    <div className="video-gen-log course-node-log">
      <div className="vg-head">
        <div>
          <h3>发给视频模型的节点请求与响应</h3>
          <p>
            成片由 {logs.length} 个 {engine} 连续节点生成后按镜头时长切回拼接。以下为每个节点实际发送的
            <strong>分镜组 + 场景/道具参考图</strong>、完整节点提示词、请求参数和响应。
          </p>
        </div>
        <span className="chip">{engine} · {logs.length} 节点</span>
      </div>
      {logs.map((node, idx) => {
        const req = (node.request || {}) as Record<string, any>
        const refLabels = Array.isArray(req.reference_labels) ? req.reference_labels : []
        return (
          <details className="vg-item" key={`node-${node.node_no}`} open={idx === 0}>
            <summary>
              <span className="vg-sum-title">
                节点 {node.node_no} · 镜头 {Array.isArray(node.shot_nos) ? node.shot_nos.join('、') : ''} · {node.duration}s
              </span>
              <span className="vg-sum-meta">
                {node.model || node.provider} · {req.reference_count || refLabels.length} 图（分镜组+资产）
                {req.task_id ? ` · task ${req.task_id}` : node.response?.task_id ? ` · task ${node.response.task_id}` : ''}
              </span>
            </summary>
            <div className="vg-body">
              <div className="vg-chips">
                <span className="chip">{req.reference_count || refLabels.length} 张参考图</span>
                <span className="chip">{req.resolution || '720p'}</span>
                <span className="chip">{node.duration}s</span>
                <span className="chip">{req.ratio || '9:16'}</span>
                <span className="chip">audio={req.generate_audio === false ? 'off' : 'on'}</span>
                <span className="chip">参考生视频</span>
              </div>
              {refLabels.length > 0 && (
                <div className="vg-chips">
                  {refLabels.map((label: string, i: number) => (
                    <span className="chip" key={`${label}-${i}`}>图片{i + 1}：{label}</span>
                  ))}
                </div>
              )}
              <div className="vg-block">
                <div className="vg-label-row">
                  <span className="vg-label">节点视频生成提示词（完整）</span>
                  <button
                    type="button"
                    className="btn btn-sm"
                    onClick={() => navigator.clipboard?.writeText(node.prompt || '').catch(() => undefined)}
                  >
                    <Copy size={13} /> 复制节点提示词
                  </button>
                </div>
                <pre className="vg-pre vg-prompt">{node.prompt || '（未保存提示词）'}</pre>
              </div>
              <div className="vg-grid">
                <div className="vg-block">
                  <div className="vg-label">发给视频模型的请求参数</div>
                  <pre className="vg-pre">{JSON.stringify(node.request || {}, null, 2)}</pre>
                </div>
                <div className="vg-block">
                  <div className="vg-label">视频模型响应</div>
                  <pre className="vg-pre">{JSON.stringify(node.response || {}, null, 2)}</pre>
                </div>
              </div>
            </div>
          </details>
        )
      })}
      <p className="vg-caption">
        请求中的参考图实际以 base64 data URL 发送，日志里展示为“图片 N + 资产标签/分镜组”；Authorization 已脱敏。节点提示词与参数为当次发送值。
      </p>
    </div>
  )
}

function ShotCard({ shot, onChanged }: { shot: Shot; onChanged: () => void }) {
  const toast = useToast()
  const [editing, setEditing] = useState(false)
  const [form, setForm] = useState({ description: shot.description, dialogue: shot.dialogue, image_prompt: shot.image_prompt, video_prompt: shot.video_prompt, duration: shot.duration })
  const [saving, setSaving] = useState(false)
  const [preview, setPreview] = useState(false)
  const [promptOpen, setPromptOpen] = useState(false)

  useEffect(() => {
    setForm({ description: shot.description, dialogue: shot.dialogue, image_prompt: shot.image_prompt, video_prompt: shot.video_prompt, duration: shot.duration })
  }, [shot.id, shot.description, shot.dialogue, shot.image_prompt, shot.video_prompt, shot.duration])

  const save = async () => {
    setSaving(true)
    try {
      await api.patchShot(shot.id, { ...form, duration: Number(form.duration) })
      toast('镜头已更新', 'success')
      setEditing(false)
      onChanged()
    } catch (e: any) {
      toast(e?.message || '保存失败', 'error')
    } finally {
      setSaving(false)
    }
  }

  const act = async (action: 'image' | 'video') => {
    try {
      await api.shotAction(shot.id, action)
      toast(action === 'image' ? '已加入出图队列' : '已加入图生视频队列（音轨随视频生成）', 'success')
    } catch (e: any) {
      toast(e?.message || '启动失败', 'error')
    }
  }

  const copyPrompt = async () => {
    try {
      await navigator.clipboard.writeText(shot.video_prompt || '')
      toast(`镜头 ${shot.no} 提示词已复制`, 'success')
    } catch {
      toast('复制失败，请打开提示词后手动选择', 'error')
    }
  }

  return (
    <div className="shot-card">
      <div className="shot-media" onClick={() => (shot.video_url || shot.image_url) && setPreview(true)}>
        {shot.video_url ? (
          <video src={shot.video_url} muted loop playsInline preload="metadata" />
        ) : shot.image_url ? (
          <img src={shot.image_url} alt={`镜头 ${shot.no}`} />
        ) : (
          <div className="shot-placeholder">
            <ImageIcon size={26} />
            <span>待生成</span>
          </div>
        )}
        <span className="shot-no">#{shot.no}</span>
        <StatusBadge status={shot.status} />
      </div>
      <div className="shot-body">
        <div className="meta-row">
          <span className="chip">{shot.size}</span>
          <span className="chip">{shot.angle}</span>
          <span className="chip">{shot.movement}</span>
          <span className="chip">{shot.duration}s</span>
        </div>
        {editing ? (
          <div className="shot-edit">
            <label className="field">
              <span className="field-label">画面描述</span>
              <textarea className="input textarea" rows={2} value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} />
            </label>
            <label className="field">
              <span className="field-label">台词（角色：台词，可多行）</span>
              <textarea className="input textarea" rows={2} value={form.dialogue} onChange={(e) => setForm({ ...form, dialogue: e.target.value })} />
            </label>
            <label className="field">
              <span className="field-label">出图提示词</span>
              <textarea className="input textarea" rows={3} value={form.image_prompt} onChange={(e) => setForm({ ...form, image_prompt: e.target.value })} />
            </label>
            <label className="field">
              <span className="field-label">逐镜头导演提示词（场景环境 / 镜头设计 / 可见动作 / 台词和语气 / 光影布光）</span>
              <textarea className="input textarea" rows={8} value={form.video_prompt} onChange={(e) => setForm({ ...form, video_prompt: e.target.value })} />
            </label>
            <label className="field">
              <span className="field-label">时长（秒 4–15）</span>
              <input className="input" type="number" step={0.5} value={form.duration} onChange={(e) => setForm({ ...form, duration: Number(e.target.value) })} />
            </label>
            <div className="row-gap">
              <button className="btn btn-sm btn-primary" onClick={() => void save()} disabled={saving}>
                {saving ? <Spinner size={13} /> : <Save size={13} />} 保存
              </button>
              <button className="btn btn-sm" onClick={() => setEditing(false)}>取消</button>
            </div>
          </div>
        ) : (
          <>
            <p className="shot-desc">{shot.description}</p>
            {shot.dialogue && <div className="shot-dialogue">“{shot.dialogue}”</div>}
            {shot.sfx && <div className="muted small">音效：{shot.sfx}</div>}
          </>
        )}
        <div className="shot-actions">
          <button className="btn btn-xs" onClick={() => void act('image')}>
            <ImageIcon size={13} /> 出图
          </button>
          <button className="btn btn-xs" onClick={() => void act('video')} disabled={!shot.image_url}>
            <Video size={13} /> 图生视频
          </button>
          <button className="btn btn-xs" onClick={() => setPromptOpen(true)} disabled={!shot.video_prompt}>
            <Copy size={13} /> 提示词
          </button>
          <button className="btn btn-xs" onClick={() => void copyPrompt()} disabled={!shot.video_prompt}>
            <Copy size={13} /> 复制
          </button>
          <button className="btn btn-xs" onClick={() => setEditing((v) => !v)}>
            <Wand2 size={13} /> {editing ? '关闭编辑' : '编辑'}
          </button>
        </div>
      </div>
      {preview && (
        <Modal title={`镜头 #${shot.no}`} onClose={() => setPreview(false)} wide>
          {shot.video_url ? (
            <video src={shot.video_url} controls autoPlay className="preview-video" />
          ) : (
            <img src={shot.image_url} alt={`镜头 ${shot.no}`} className="preview-image" />
          )}
          <p className="muted small">{shot.description}</p>
        </Modal>
      )}
      {promptOpen && (
        <Modal
          title={`镜头 #${shot.no} · 逐镜头导演提示词`}
          onClose={() => setPromptOpen(false)}
          wide
          footer={
            <>
              <button className="btn" onClick={() => setPromptOpen(false)}>
                关闭
              </button>
              <button className="btn btn-primary" onClick={() => void copyPrompt()}>
                <Copy size={14} /> 复制提示词
              </button>
            </>
          }
        >
          <div className="cinematic-prompt-text">{shot.video_prompt}</div>
        </Modal>
      )}
    </div>
  )
}

export default function Studio({ projectId, navigate }: { projectId: string } & NavProps) {
  const toast = useToast()
  const [tab, setTab] = useState<StudioTab>('script')
  const [renderView, setRenderView] = useState<'steps' | 'canvas'>(() => {
    try {
      return localStorage.getItem('drama.renderView') === 'canvas' ? 'canvas' : 'steps'
    } catch {
      return 'steps'
    }
  })
  const [selectedEp, setSelectedEp] = useState(1)
  const [scriptModal, setScriptModal] = useState(false)
  const [extraPrompt, setExtraPrompt] = useState('')
  const [openingHook, setOpeningHook] = useState('')
  const [extraLoading, setExtraLoading] = useState(false)
  const [extraFromReview, setExtraFromReview] = useState(false)
  const extraTouchedRef = useRef(false)
  const extraRequestRef = useRef(0)
  const [epInput, setEpInput] = useState(1)
  const [opts, setOpts] = useState({ withVideos: true, force: false, videoLimit: '' })
  const [starting, setStarting] = useState(false)
  const [reviewing, setReviewing] = useState(false)
  const [review, setReview] = useState<ScriptReviewReport | null>(null)
  const [cinematicReview, setCinematicReview] = useState<ScriptReviewReport | null>(null)
  const [cinematicReviewing, setCinematicReviewing] = useState(false)
  const [reactMode, setReactMode] = useState(true)
  const [reactInfo, setReactInfo] = useState<ReactRunResult | null>(null)
  const [renderMode, setRenderMode] = useState<'frames' | 'course'>(() => {
    try {
      return localStorage.getItem('drama.renderMode') === 'course' ? 'course' : 'frames'
    } catch {
      return 'frames'
    }
  })
  const [courseForce, setCourseForce] = useState(false)
  const [gridView, setGridView] = useState<'9' | '25'>('9')
  const [gridStyle, setGridStyle] = useState('cinematic')
  const [gridBusy, setGridBusy] = useState<'9' | '25' | ''>('')
  const [gridError, setGridError] = useState('')
  const [gridResult, setGridResult] = useState<StoryboardGridResult | null>(null)
  const seenJobs = useRef<Record<string, string>>({})

  useEffect(() => {
    try {
      localStorage.setItem('drama.renderView', renderView)
      localStorage.setItem('drama.renderMode', renderMode)
    } catch {
      /* localStorage 不可用时只保留当前状态 */
    }
  }, [renderView, renderMode])

  const projectL = useLoader(() => api.project(projectId), [projectId], 2500)
  const jobsL = useLoader(() => api.jobs({ project_id: projectId, limit: 20 }), [projectId], 2000)
  const novelId = projectL.data?.novel_id || ''
  const worldL = useLoader(() => (novelId ? api.world(novelId) : Promise.resolve(null)), [novelId], 10000)
  const assetsL = useLoader(() => api.assets(projectId), [projectId], 4000)

  const project = projectL.data
  const activeJob = jobsL.data?.find((j) => j.status === 'queued' || j.status === 'running')

  useEffect(() => {
    if (!project) return
    const exists = project.episodes.some((e) => e.number === selectedEp)
    if (!exists && project.episodes.length > 0 && selectedEp === 1) {
      setSelectedEp(project.episodes[0].number)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [project?.id])

  useEffect(() => {
    if (!jobsL.data) return
    for (const j of jobsL.data) {
      const prev = seenJobs.current[j.id]
      if (prev && prev !== j.status && (j.status === 'succeeded' || j.status === 'failed')) {
        toast(
          `${jobLabel(j.type)}${j.status === 'succeeded' ? '完成' : '失败：' + (j.error || '')}`,
          j.status === 'succeeded' ? 'success' : 'error',
        )
        if (j.type === 'script_react' && j.status === 'succeeded') {
          const result = j.result as unknown as ReactRunResult
          if (result && Array.isArray(result.iterations)) {
            setSelectedEp(Number((j.payload as Record<string, unknown>)?.episode_number || selectedEp))
            setReactInfo(result)
            setReview(result.final_review || result.iterations[result.iterations.length - 1]?.review || null)
          }
        }
        if (j.type === 'cinematic_prompts' && j.status === 'succeeded') {
          const result = j.result as unknown as {
            cinematic_review?: ScriptReviewReport
            review_error?: string
          }
          if (result?.cinematic_review) {
            setSelectedEp(Number((j.payload as Record<string, unknown>)?.episode_number || selectedEp))
            setCinematicReview(result.cinematic_review)
          } else if (result?.review_error) {
            toast(`导演提示词已重写，但自动复审失败：${result.review_error}`, 'error')
          }
        }
        void projectL.reload()
      }
      seenJobs.current[j.id] = j.status
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [jobsL.data])

  const fillExtraPrompt = async (num: number, hook = '') => {
    const requestId = ++extraRequestRef.current
    extraTouchedRef.current = false
    setExtraLoading(true)
    try {
      const result = await api.scriptExtra(projectId, num, hook)
      if (requestId === extraRequestRef.current && !extraTouchedRef.current) {
        setExtraPrompt(result.extra_prompt || '')
      }
    } catch (e: any) {
      if (requestId === extraRequestRef.current) {
        toast(e?.message || '技能综合额外要求失败', 'error')
      }
    } finally {
      if (requestId === extraRequestRef.current) {
        setExtraLoading(false)
      }
    }
  }

  const openScriptModal = (num: number) => {
    setEpInput(num)
    setExtraPrompt('')
    setOpeningHook('')
    setExtraFromReview(false)
    setReactMode(true)
    extraTouchedRef.current = false
    setScriptModal(true)
  }

  useEffect(() => {
    if (!scriptModal || extraFromReview) return
    void fillExtraPrompt(Number(epInput), Number(epInput) === 1 ? openingHook : '')
    // 只有打开弹窗、切换集数或切换开场钩子时重新综合；用户手动编辑的内容不被覆盖。
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [scriptModal, epInput, extraFromReview, openingHook])

  if (projectL.loading && !project) {
    return (
      <div className="page">
        <div className="empty-small"><Spinner /> 加载项目…</div>
      </div>
    )
  }
  if (projectL.error) {
    return (
      <div className="page">
        <div className="alert alert-error">加载失败：{projectL.error}</div>
      </div>
    )
  }
  if (!project) return null

  const ep: Episode | undefined = project.episodes.find((e) => e.number === selectedEp)
  // 完整提示词必须以 cinematic_prompts[].prompt 为准：里面含全局风格头、
  // @图/@音频参考、所有时间段正文，不能用 shot.video_prompt 或拆分后的段落替换掉。
  const promptGroups: CinematicPromptGroup[] = ep?.cinematic_prompts || []
  const promptShotCount = promptGroups.reduce(
    (n, group) => n + (Array.isArray(group.shot_numbers) ? group.shot_numbers.length : 0),
    0,
  )
  const allPromptText = promptGroups
    .map((group) => group.prompt || (group.shots || []).map((shot) => `镜头 ${shot.no}\n${shot.prompt}`).join('\n\n'))
    .join('\n\n')
  const maxNum = Math.max(project.episodes_planned || 1, ...project.episodes.map((e) => e.number), 1)
  const episodeNumbers = Array.from({ length: maxNum }, (_, i) => i + 1)
  const gridData =
    (gridResult && String(gridResult.panels) === gridView ? gridResult : null) ||
    ep?.storyboard_grids?.[gridView] ||
    null
  const courseShots = (ep?.scenes || []).flatMap((scene) => scene.shots || [])
  const courseGroups = groupCourseShots(courseShots)
  const coursePlan = courseGroups.map((group, idx) => ({
    no: idx + 1,
    shotNos: group.map((shot) => shot.no),
    duration: group.reduce((sum, shot) => sum + (Number(shot.duration) || 4), 0),
    frames: group.filter((shot) => !!shot.image_url).length,
  }))
  const courseAllDone =
    coursePlan.length > 0 &&
    coursePlan.every((node) => ep?.course_nodes?.find((item) => item.no === node.no)?.status === 'done')
  const courseEngineLabel = ep?.course_engine?.label || 'RunningHub HappyWan Standard'
  const courseEngineShort = ep?.course_engine?.short || 'HappyWan Standard'
  const courseEngineRes = ep?.course_engine?.resolution || '480p'
  const courseEngineProvider = ep?.course_engine?.provider || 'runninghub'

  const runReview = async () => {
    if (!ep) return
    setReviewing(true)
    setReactInfo(null)
    try {
      const result = await api.reviewScript(projectId, ep.number)
      setReview(result.review)
    } catch (e: any) {
      toast(e?.message || '技能审查失败', 'error')
    } finally {
      setReviewing(false)
    }
  }

  const rewriteFromReview = () => {
    if (!review) return
    const issues = (review.issues || [])
      .map((i, idx) => `${idx + 1}. [${i.severity || '中'}] ${i.problem} 改法：${i.fix}`)
      .join('\n')
    const previousScript = (ep?.scenes || [])
      .map((sc) => {
        const dialogue = (sc.dialogue || [])
          .map((d) => `${d.character}：${d.text}`)
          .join('；')
        const shots = (sc.shots || [])
          .map((sh) => `镜头${sh.no}（${sh.duration}s）：${sh.description}${sh.dialogue ? `｜${sh.dialogue}` : ''}`)
          .join('\n')
        return `第${sc.no}场《${sc.title}》\n动作：${sc.action}\n台词：${dialogue || '无'}\n${shots}`
      })
      .join('\n\n')
    const extra = [
      '根据上一版剧本的审查意见修订本集。保留审查中做得好的地方，逐项修复以下问题；优先修复高严重度问题。不要换个故事重写，尽量保留原有场景和人物关系。',
      review.priority_fix ? `优先修改：${review.priority_fix}` : '',
      '【上一版剧本】',
      previousScript,
      '【审查意见】',
      issues,
      '修订时不要把审查意见原文写进台词或旁白；要落实成新的动作、反应、选择和短台词。',
    ]
      .filter(Boolean)
      .join('\n')
    setReview(null)
    setReactInfo(null)
    setEpInput(selectedEp)
    setOpeningHook('')
    setExtraPrompt(extra)
    setExtraFromReview(true)
    setReactMode(false)
    extraTouchedRef.current = true
    setScriptModal(true)
  }

  const startReactDebug = async () => {
    if (!ep || !review) return
    try {
      const job = await api.scriptReact(projectId, {
        episode_number: ep.number,
        start_from_existing: true,
        max_iterations: 5,
        initial_review: review,
      })
      toast('ReAct 自动调试已开始（最多 5 轮，目标 10/10）', 'success')
      setReactInfo(null)
      setReview(null)
      void jobsL.reload()
      return job
    } catch (e: any) {
      toast(e?.message || '启动 ReAct 调优失败', 'error')
    }
  }

  const startCinematicPrompts = async () => {
    if (!ep) return
    try {
      await api.cinematicPrompts(projectId, ep.number)
      toast('导演级镜头提示词生成已开始', 'success')
      void jobsL.reload()
    } catch (e: any) {
      toast(e?.message || '启动失败', 'error')
    }
  }

  const runCinematicReview = async () => {
    if (!ep) return
    setCinematicReviewing(true)
    try {
      const result = await api.reviewCinematic(projectId, ep.number)
      setCinematicReview(result.review)
      toast(
        `导演提示词审查完成：${result.review.overall_score}/10 ${result.review.pass ? '通过' : '需要修改'}`,
        result.review.pass ? 'success' : 'error',
      )
    } catch (e: any) {
      toast(e?.message || '导演提示词审查失败', 'error')
    } finally {
      setCinematicReviewing(false)
    }
  }

  const reviseCinematicFromReview = async () => {
    if (!ep) return
    try {
      await api.cinematicPrompts(projectId, ep.number, { revise: true })
      setCinematicReview(null)
      toast('已按审查意见重写导演提示词（仅重写文本，不生成视频）', 'success')
      void jobsL.reload()
    } catch (e: any) {
      toast(e?.message || '启动修订失败', 'error')
    }
  }

  const copyPrompt = async (text: string, label: string) => {
    try {
      await navigator.clipboard.writeText(text)
      toast(`${label}已复制`, 'success')
    } catch {
      toast('复制失败，请手动选择文本复制', 'error')
    }
  }

  const runGrid = async (panels: 9 | 25) => {
    if (!ep || gridBusy) return
    setGridView(String(panels) as '9' | '25')
    setGridBusy(String(panels) as '9' | '25')
    setGridError('')
    try {
      const result = await api.storyboardGrid(projectId, ep.number, { panels, style: gridStyle })
      setGridResult(result)
      toast(`${panels}宫格分镜表英文提示词已生成`, 'success')
      void projectL.reload()
    } catch (e: any) {
      setGridError(e?.message || '生成失败')
      toast(e?.message || '分镜表提示词生成失败', 'error')
    } finally {
      setGridBusy('')
    }
  }

  const startScript = async () => {
    setStarting(true)
    try {
      const hook = Number(epInput) === 1 && !extraFromReview ? openingHook : ''
      if (reactMode) {
        await api.scriptReact(projectId, {
          episode_number: Number(epInput),
          extra_prompt: extraPrompt,
          opening_hook: hook,
          start_from_existing: false,
          max_iterations: 5,
        })
        toast(`第 ${epInput} 集 ReAct 生成已开始（每轮后技能审查，最多 5 轮）`, 'success')
      } else {
        await api.startScript(projectId, {
          episode_number: Number(epInput),
          extra_prompt: extraPrompt,
          opening_hook: hook,
        })
        toast(`第 ${epInput} 集剧本生成已开始`, 'success')
      }
      setScriptModal(false)
      setSelectedEp(Number(epInput))
      void jobsL.reload()
    } catch (e: any) {
      toast(e?.message || '启动失败', 'error')
    } finally {
      setStarting(false)
    }
  }

  const startRender = async () => {
    if (!ep) return
    try {
      await api.startRender(projectId, ep.number, {
        with_videos: opts.withVideos,
        force: opts.force,
        video_limit: opts.videoLimit.trim() ? Number(opts.videoLimit) : null,
      })
      toast('整集制作已开始，后台运行中', 'success')
      void jobsL.reload()
    } catch (e: any) {
      toast(e?.message || '启动失败', 'error')
    }
  }

  const startVideos = async () => {
    if (!ep) return
    try {
      await api.episodeVideos(projectId, ep.number, {
        force: opts.force,
        video_limit: opts.videoLimit.trim() ? Number(opts.videoLimit) : null,
      })
      toast('整集视频生成已开始（RunningHub 模式会把连续多个分镜合并进同一次生成）', 'success')
      void jobsL.reload()
    } catch (e: any) {
      toast(e?.message || '启动失败', 'error')
    }
  }

  const startAssemble = async () => {
    if (!ep) return
    try {
      await api.assemble(projectId, ep.number)
      toast('后期合成已开始', 'success')
      void jobsL.reload()
    } catch (e: any) {
      toast(e?.message || '启动失败', 'error')
    }
  }

  const startCourseVideos = async () => {
    if (!ep) return
    try {
      await api.courseVideos(projectId, ep.number, { force: courseForce })
      toast(
        courseForce
          ? '课程节点视频已开始（重做全部节点）'
          : '课程节点视频已开始（只生成未完成节点，已完成节点保留）',
        'success',
      )
      void jobsL.reload()
    } catch (e: any) {
      toast(e?.message || '课程节点视频启动失败', 'error')
    }
  }

  const world = worldL.data
  const chars = world?.grouped?.character || []
  const locations = world?.grouped?.location || []
  const lastRenderJob = jobsL.data?.find((j) => j.type === 'render_episode' && j.status === 'succeeded' && j.result?.episode_id === ep?.id)
  const warnings: string[] = Array.isArray(lastRenderJob?.result?.warnings) ? (lastRenderJob!.result.warnings as string[]) : []

  return (
    <div className="page">
      <div className="back-row">
        <button className="link-btn" onClick={() => navigate('projects')}>
          <ArrowLeft size={14} /> 返回项目
        </button>
      </div>
      <PageHead
        title={project.title}
        subtitle={`原著《${project.novel_title}》 · ${project.format} ${project.aspect_ratio} · 单集约 ${project.episode_duration}s · 风格：${project.style}`}
        actions={
          <>
            <StatusBadge status={project.status} />
            <button className="btn" onClick={() => void projectL.reload()}>
              <RefreshCw size={15} /> 刷新
            </button>
          </>
        }
      />

      {activeJob && (
        <div className="panel active-job-panel">
          <div className="active-job-head">
            <Spinner size={15} />
            <strong>{jobLabel(activeJob.type)}</strong>
            <span className="muted small">后台运行中，可离开页面稍后回来查看</span>
          </div>
          <JobProgress job={activeJob} />
        </div>
      )}

      <div className="episode-bar">
        <div className="episode-pills">
          {episodeNumbers.map((n) => {
            const has = project.episodes.some((e) => e.number === n)
            const isDone = project.episodes.find((e) => e.number === n)?.status === '完成'
            return (
              <button key={n} className={`ep-pill ${selectedEp === n ? 'active' : ''} ${has ? '' : 'empty'}`} onClick={() => setSelectedEp(n)}>
                第 {n} 集
                {isDone ? <span className="ep-dot done" /> : has ? <span className="ep-dot" /> : null}
              </button>
            )
          })}
        </div>
        <div className="row-gap">
          {ep && (
            <button className="btn btn-sm" onClick={() => void runReview()} disabled={reviewing}>
              {reviewing ? <Spinner size={14} /> : <Wand2 size={14} />} 技能审查
            </button>
          )}
          <button className="btn btn-sm btn-primary" onClick={() => openScriptModal(selectedEp)}>
            <Sparkles size={14} /> {ep ? `重新生成第 ${selectedEp} 集剧本` : `生成第 ${selectedEp} 集剧本`}
          </button>
        </div>
      </div>

      {!ep ? (
        <Empty
          icon={<Clapperboard size={28} />}
          title={`第 ${selectedEp} 集还没有剧本`}
          text="点击「生成剧本」，系统会先检索世界观图谱与原文片段，再生成剧本和分镜。"
          action={
            <button className="btn btn-primary" onClick={() => openScriptModal(selectedEp)}>
              <Sparkles size={15} /> 生成第 {selectedEp} 集剧本
            </button>
          }
        />
      ) : (
        <>
          <div className="studio-view-bar">
            <div className="render-mode-seg" role="tablist" aria-label="工作台视图">
              <button
                type="button"
                role="tab"
                aria-selected={renderView === 'steps'}
                className={renderView === 'steps' ? 'active' : ''}
                onClick={() => setRenderView('steps')}
              >
                <List size={14} /> 分步模式
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={renderView === 'canvas'}
                className={renderView === 'canvas' ? 'active' : ''}
                onClick={() => setRenderView('canvas')}
              >
                <Workflow size={14} /> 画布模式
              </button>
            </div>
            <span className="render-mode-tip">
              {renderView === 'canvas'
                ? '整集生产画布：世界观 → 剧本 → 导演提示词 → 分镜与镜头（首尾帧/视频）→ 成片；素材库作为参考源接入分镜。'
                : '分步模式：按剧本、素材、导演提示词、分镜与镜头、成片制作、世界观速查逐页操作。'}
            </span>
          </div>
          {renderView === 'canvas' ? (
            <ProductionCanvas
              projectId={projectId}
              ep={ep}
              assetStats={assetsL.data?.stats}
              worldStats={{
                characters: chars.length,
                locations: locations.length,
                events: world?.events?.length || 0,
                facts: world?.facts?.length || 0,
              }}
              generationLogs={ep.video_generations}
              busy={!!activeJob}
              onRefresh={() => void projectL.reload()}
              onOpenTab={(next) => {
                setRenderView('steps')
                setTab(next)
              }}
            />
          ) : (
            <>
          <div className="tabs">
            <button className={`tab-btn ${tab === 'script' ? 'active' : ''}`} onClick={() => setTab('script')}>
              剧本
            </button>
            <button className={`tab-btn ${tab === 'assets' ? 'active' : ''}`} onClick={() => setTab('assets')}>
              素材库 <span className="tab-count">{assetsL.data?.stats?.total ?? 0}</span>
            </button>
            <button className={`tab-btn ${tab === 'prompts' ? 'active' : ''}`} onClick={() => setTab('prompts')}>
              导演提示词 <span className="tab-count">{promptShotCount}</span>
            </button>
            <button className={`tab-btn ${tab === 'storyboard' ? 'active' : ''}`} onClick={() => setTab('storyboard')}>
              分镜与镜头 <span className="tab-count">{ep.shots_count}</span>
            </button>
            <button className={`tab-btn ${tab === 'render' ? 'active' : ''}`} onClick={() => setTab('render')}>
              成片制作
            </button>
            <button className={`tab-btn ${tab === 'world' ? 'active' : ''}`} onClick={() => setTab('world')}>
              世界观速查
            </button>
          </div>

          {tab === 'script' && (
            <div className="tab-body">
              {assetsL.data && assetsL.data.stats.total > 0 && (
                <div className="panel asset-script-hint">
                  <div>
                    <strong>已从剧本识别素材：</strong>角色 {assetsL.data.stats.character} · 场景 {assetsL.data.stats.location} · 道具 {assetsL.data.stats.prop}（已生成设定卡 {assetsL.data.stats.ready}/{assetsL.data.stats.total}）
                  </div>
                  <button className="btn btn-sm btn-primary-ghost" onClick={() => setTab('assets')}>
                    去素材库生成设定图 →
                  </button>
                </div>
              )}
              <div className="panel episode-summary">
                <div className="episode-summary-head">
                  <div>
                    <div className="eyebrow">第 {ep.number} 集</div>
                    <h2>{ep.title}</h2>
                  </div>
                  <StatusBadge status={ep.status} />
                </div>
                {ep.summary && <p className="prose">{ep.summary}</p>}
                <div className="meta-row">
                  {ep.hook && <span className="chip">开头钩子：{ep.hook}</span>}
                  {ep.cliffhanger && <span className="chip">结尾钩子：{ep.cliffhanger}</span>}
                  <span className="chip">目标时长 {ep.duration_sec}s</span>
                </div>
              </div>
              {ep.scenes.map((scene) => (
                <div key={scene.id} className="panel scene-card">
                  <div className="scene-head">
                    <span className="scene-no">第 {scene.no} 场</span>
                    <span className="chip">{scene.interior}景 · {scene.location}</span>
                    <span className="chip">{scene.time_of_day}</span>
                    <strong>{scene.title}</strong>
                  </div>
                  {scene.action && <p className="prose">{scene.action}</p>}
                  <div className="dialogue-list">
                    {(scene.dialogue || []).map((d, i) => (
                      <div key={d.id || i} className="dialogue-line">
                        <span className="dialogue-char">
                          {d.character}
                          {d.kind === 'inner' ? <span className="dialogue-kind">内心OS</span> : null}
                          {d.kind === 'voiceover' ? <span className="dialogue-kind">画外音</span> : null}
                        </span>
                        {d.parenthetical && <span className="dialogue-paren">（{d.parenthetical}）</span>}
                        <span className="dialogue-text">{d.text}</span>
                      </div>
                    ))}
                  </div>
                  {scene.notes && <div className="muted small">备注：{scene.notes}</div>}
                  <div className="muted small">共 {scene.shots.length} 个镜头</div>
                </div>
              ))}
            </div>
          )}

          {tab === 'assets' && (
            <div className="tab-body">
              <AssetLibrary data={assetsL.data} reload={() => void assetsL.reload()} projectId={projectId} />
            </div>
          )}

          {tab === 'storyboard' && (
            <div className="tab-body">
              <div className="row-gap" style={{ marginBottom: 12 }}>
                <button
                  className="btn btn-sm"
                  onClick={() => void startCinematicPrompts()}
                  disabled={!!activeJob}
                >
                  <Wand2 size={14} /> {ep.cinematic_prompts?.length ? '重新生成逐镜头详细提示词' : '生成逐镜头详细提示词'}
                </button>
                <span className="muted small">
                  按每个镜头生成五段式导演提示词，并回写到镜头卡片；卡片上可查看、复制。
                </span>
              </div>

              <div className="panel storyboard-grid-panel">
                <div className="panel-head">
                  <h2>
                    <LayoutGrid size={17} /> 九宫格 / 25宫格分镜表提示词
                  </h2>
                  <div className="row-gap">
                    <select
                      className="input input-sm"
                      value={gridStyle}
                      onChange={(e) => setGridStyle(e.target.value)}
                      disabled={!!gridBusy}
                    >
                      {GRID_STYLE_OPTIONS.map((item) => (
                        <option key={item.value} value={item.value}>{item.label}</option>
                      ))}
                    </select>
                    <button
                      type="button"
                      className={`btn btn-sm ${gridView === '9' ? 'btn-primary' : ''}`}
                      onClick={() => void runGrid(9)}
                      disabled={!!gridBusy}
                    >
                      {gridBusy === '9' ? <Spinner size={13} /> : <Sparkles size={14} />} 生成九宫格提示词
                    </button>
                    <button
                      type="button"
                      className={`btn btn-sm ${gridView === '25' ? 'btn-primary' : ''}`}
                      onClick={() => void runGrid(25)}
                      disabled={!!gridBusy}
                    >
                      {gridBusy === '25' ? <Spinner size={13} /> : <Sparkles size={14} />} 生成25宫格提示词
                    </button>
                  </div>
                </div>
                <p className="muted small">
                  按本集剧本拆成 9 / 25 个连续视觉节拍，生成可直接投喂 <strong>Nano Banana</strong> 的 3x3 / 5x5 分镜表英文提示词；
                  当前平台只生成提示词，不直接调用 Nano Banana。复制到支持 9宫格/25宫格 的图像模型即可出分镜表。
                </p>
                {gridError && <div className="alert alert-error">{gridError}</div>}
                {gridData ? (
                  <div className="grid-result">
                    <div className="row-gap grid-result-head">
                      <strong>{gridData.panels === 9 ? '3x3 九宫格' : '5x5 25宫格'} · {gridData.style_label}</strong>
                      <span className="muted small">{gridData.beats.length} 个连续节拍</span>
                      <button type="button" className="btn btn-sm" onClick={() => void copyPrompt(gridData.prompt, '分镜表英文提示词')}>
                        <Copy size={13} /> 复制英文提示词
                      </button>
                    </div>
                    <pre className="grid-prompt">{gridData.prompt}</pre>
                    <details className="grid-beats">
                      <summary>查看拆出的 {gridData.beats.length} 个节拍</summary>
                      <ol>
                        {gridData.beats.map((beat) => (
                          <li key={beat.no}>
                            <strong>{beat.camera || '镜头'}</strong>：{beat.action}
                          </li>
                        ))}
                      </ol>
                    </details>
                  </div>
                ) : (
                  <div className="empty-small">还没有生成 {gridView === '9' ? '九宫格' : '25宫格'} 提示词；选择风格后点击上方按钮。</div>
                )}
              </div>

              {ep.scenes.map((scene) => (
                <section key={scene.id} className="storyboard-scene">
                  <div className="storyboard-scene-head">
                    <span className="scene-no">第 {scene.no} 场</span>
                    <strong>{scene.title}</strong>
                    <span className="muted small">{scene.interior}景 · {scene.location} · {scene.time_of_day}</span>
                  </div>
                  <div className="shot-grid">
                    {scene.shots.map((shot) => (
                      <ShotCard key={shot.id} shot={shot} onChanged={() => void projectL.reload()} />
                    ))}
                  </div>
                </section>
              ))}
              {ep.scenes.every((s) => s.shots.length === 0) && <div className="empty-small">这套分镜还没有镜头，可重新生成剧本。</div>}
            </div>
          )}

          {tab === 'prompts' && (
            <div className="tab-body">
              <div className="panel">
                <div className="panel-head">
                  <h2>
                    <Wand2 size={17} /> 导演级镜头提示词
                  </h2>
                  <div className="row-gap">
                    {ep.cinematic_review && (
                      <button className="btn btn-sm" onClick={() => setCinematicReview(ep.cinematic_review || null)}>
                        查看上次审查
                      </button>
                    )}
                    <button
                      className="btn btn-sm"
                      onClick={() => void runCinematicReview()}
                      disabled={!!activeJob || cinematicReviewing || !ep.cinematic_prompts?.length}
                    >
                      {cinematicReviewing ? <Spinner size={13} /> : <Sparkles size={14} />} 审查导演提示词
                    </button>
                    <button
                      className="btn btn-sm btn-primary"
                      onClick={() => void startCinematicPrompts()}
                      disabled={!!activeJob}
                    >
                      {ep.cinematic_prompts?.length ? '重新生成提示词' : '生成导演级提示词'}
                    </button>
                  </div>
                </div>
                <p className="muted small">
                  按场次分组生成，场次内按镜头序号排列；每个时间段的正文包含场景环境、镜头设计、可见动作、台词和语气/环境声、光影布光。人物/场景/道具用 @图 N 引用；已设计固定音色的角色还会使用独立的 @音频 N 音色引用，台词段同时写明固定音色、语气和语速。生成后还会把每个时间段的详细内容回写到对应分镜的「逐镜头导演提示词」。
                </p>
                {!!(ep.cinematic_prompts?.length) && (
                  <button
                    className="link-btn"
                    onClick={() =>
                      void copyPrompt(allPromptText, '全部导演提示词')
                    }
                  >
                    复制全部提示词 →
                  </button>
                )}
              </div>
              {!(ep.cinematic_prompts?.length) ? (
                <div className="empty-small">
                  还没有导演级镜头提示词。点击右上方按钮，按当前剧本、分镜和素材库生成多图参考视频提示词。
                </div>
              ) : (
                promptGroups.map((group) => (
                  <section className="panel cinematic-prompt-card" key={group.no}>
                    <div className="panel-head">
                      <h3>
                        {group.title}{' '}
                        <span className="muted small">
                          （{group.start_sec || group.end_sec ? `本集 ${group.start_sec}–${group.end_sec} 秒；` : ''}
                          分镜 {group.shot_numbers.join('、')}）
                        </span>
                      </h3>
                      {group.prompt && (
                        <button className="btn btn-sm" onClick={() => void copyPrompt(group.prompt, group.title)}>
                          复制完整提示词
                        </button>
                      )}
                    </div>
                    {group.references?.length > 0 && (
                      <div className="prompt-refs">
                        {group.references.map((ref) => (
                          <div className="prompt-ref" key={ref.label}>
                            {ref.type === 'audio' && ref.audio_url ? (
                              <audio controls preload="none" src={ref.audio_url} />
                            ) : (
                              ref.image_url && <img src={ref.image_url} alt={ref.name} />
                            )}
                            <span>
                              {ref.label} · {ref.name}{ref.type === 'audio' ? '音色' : ''}
                            </span>
                            {ref.type === 'audio' && ref.audio_url && (
                              <a className="link-btn" href={ref.audio_url} download>
                                下载
                              </a>
                            )}
                          </div>
                        ))}
                      </div>
                    )}
                    <div className="muted small">
                      完整提示词（保留全局风格头、@图/@音频引用与全部时间段；每个时间段前已标注场次/镜头序号）
                    </div>
                    <pre className="cinematic-prompt-text">{annotateCinematicPrompt(group, ep)}</pre>
                    {Array.isArray(group.shots) && group.shots.length > 0 && (
                      <details className="cinematic-full-prompt">
                        <summary>按镜头拆分查看（仅辅助，不替代上面的完整提示词）</summary>
                        <div className="cinematic-shot-list">
                          {group.shots.map((shotPrompt) => (
                            <div className="cinematic-shot-block" key={`${group.no}-${shotPrompt.no}`}>
                              <div className="cinematic-shot-head">
                                <strong>镜头 {shotPrompt.no}</strong>
                                <span className="muted small">{shotPrompt.duration_sec}s</span>
                                {!!shotPrompt.prompt && (
                                  <button
                                    className="btn btn-xs"
                                    onClick={() => void copyPrompt(shotPrompt.prompt, `镜头 ${shotPrompt.no}`)}
                                  >
                                    复制镜头
                                  </button>
                                )}
                              </div>
                              {shotPrompt.prompt ? (
                                <pre className="cinematic-prompt-text">{shotPrompt.prompt}</pre>
                              ) : (
                                <div className="empty-small">该镜头没有切出提示词段落。</div>
                              )}
                            </div>
                          ))}
                        </div>
                      </details>
                    )}
                  </section>
                ))
              )}
            </div>
          )}

          {tab === 'render' && (
            <div className="tab-body">
              <div className="render-mode-bar">
                <div className="render-mode-seg" role="tablist" aria-label="视频生成模式">
                  <button
                    type="button"
                    role="tab"
                    aria-selected={renderMode === 'frames'}
                    className={renderMode === 'frames' ? 'active' : ''}
                    onClick={() => setRenderMode('frames')}
                  >
                    逐镜首尾帧模式
                  </button>
                  <button
                    type="button"
                    role="tab"
                    aria-selected={renderMode === 'course'}
                    className={renderMode === 'course' ? 'active' : ''}
                    onClick={() => setRenderMode('course')}
                  >
                    课程节点模式 · {courseEngineShort}
                  </button>
                </div>
                <span className="render-mode-tip">
                  {renderMode === 'course'
                    ? `课程路线：分镜组 → 10–13 秒视频节点（2–5 镜/节点）→ ${courseEngineLabel} 参考生视频 → 切回逐镜合成；与现有首尾帧链路并存。`
                    : '现有路线：每镜生成首帧+尾帧 → RunningHub 逐镜视频 → 硬切拼接；成片下方保留逐镜请求日志。'}
                </span>
              </div>
              {renderMode === 'frames' ? (
                <>
              <div className="panel render-panel">
                <div className="panel-head">
                  <h2>
                    <Film size={17} /> 第 {ep.number} 集成片制作
                  </h2>
                  <StatusBadge status={ep.status} />
                </div>
                <div className="render-options">
                  <label className="check-line">
                    <input type="checkbox" checked={opts.withVideos} onChange={(e) => setOpts({ ...opts, withVideos: e.target.checked })} />
                    <span>生成 AI 视频（使用当前视频引擎；音轨随视频生成，不做 TTS；关闭则用图片 + 动效合成）</span>
                  </label>
                  <label className="check-line">
                    <input type="checkbox" checked={opts.force} onChange={(e) => setOpts({ ...opts, force: e.target.checked })} />
                    <span>强制重新生成已有图片/视频</span>
                  </label>
                  <label className="check-line">
                    <span>只生成前 N 个镜头的视频（留空 = 全部）</span>
                    <input className="input input-sm" type="number" min={1} value={opts.videoLimit} onChange={(e) => setOpts({ ...opts, videoLimit: e.target.value })} />
                  </label>
                </div>
                <div className="row-gap">
                  <button className="btn btn-primary" onClick={() => void startRender()} disabled={!!activeJob}>
                    <Play size={15} /> 一键制作整集（出图 → 视频 → 合成）
                  </button>
                  <button className="btn" onClick={() => void startVideos()} disabled={!!activeJob}>
                    <Video size={15} /> 仅生成整集视频（逐镜首尾帧）
                  </button>
                  <button className="btn" onClick={() => void startAssemble()} disabled={!!activeJob}>
                    <Clapperboard size={15} /> 仅后期合成（用现有素材）
                  </button>
                </div>
                <div className="hint-line">流程：分镜首帧 + 尾帧 → 逐镜生成 AI 视频（每个分镜单独发送首帧、尾帧两张图；对白/环境声随视频生成）→ FFmpeg 硬切拼接 + 字幕。成片不再使用 TTS 配音；素材库的 TTS 只做角色固定音色试听。</div>
                {ep.cinematic_prompts?.length ? (
                  <div className="alert alert-warn">
                    <strong>视频生成成本提醒：</strong>{' '}
                    {ep.cinematic_review
                      ? `最近一次导演提示词审查：${ep.cinematic_review.overall_score ?? '?'}/10（${ep.cinematic_review.pass ? '通过' : '未通过'}）。开始视频生成前请确认审查问题已处理。`
                      : '还没有审查过导演提示词。建议先到「导演提示词」页点「审查导演提示词」，把视频/镜头技能问题在成本较低的文本阶段修好。'}
                    <button className="link-btn" onClick={() => setTab('prompts')}>
                      去导演提示词页 →
                    </button>
                  </div>
                ) : null}
              </div>
                </>
              ) : (
                <div className="panel course-panel">
                  <div className="panel-head">
                    <h2>
                      <Video size={17} /> 课程模式 · 分镜组 + 视频节点（{courseEngineLabel} {courseEngineRes}）
                    </h2>
                    <span className="chip">{courseEngineLabel} · {courseEngineRes} · 原生音频</span>
                  </div>
                  <p className="muted small">
                    按课程工作流：把 2–5 个连续镜头拼成一个 <strong>10–13 秒视频节点</strong>，用镜头首帧自动拼成宽屏
                    <strong>分镜组</strong>作为顺序参考；每个节点带上本场角色/场景/道具设定卡，交给
                    <strong>{courseEngineLabel} 参考生视频</strong>，生成后按镜头时长切回逐镜素材，再走现有后期合成。
                  </p>
                  <div className="alert alert-warn">
                    <strong>成本提醒：</strong> {courseEngineLabel} 是参考生视频，按生成秒数计费；
                    {courseEngineProvider === 'runninghub'
                      ? 'RunningHub API 480p 参考价约 ¥0.38/秒（本集约 ¥17.5，不含失败重试；会员/活动价另计）。'
                      : 'Seedance 2.5 Flash 720p 参考价约 ¥0.99/秒（本集约 ¥45.5，不含失败重试）。'}
                    本集会生成 {coursePlan.length} 个节点（共 {coursePlan.reduce((n, p) => n + p.duration, 0).toFixed(0)} 秒）。
                    大段生成请预留时间；请确认素材和提示词后再点击生成。
                    当前版复用已有角色/场景/道具设定卡；课程三视图资产后续可另开。
                    {courseEngineProvider === 'seedance'
                      ? 'Seedance 2.5 flash 对“疑似真人”的角色设定卡审核严格，课程模式只用分镜组首帧承载人物、场景/道具资产作参考。'
                      : '人物由分镜组首帧承载，场景/道具资产作参考；RunningHub 支持后续把角色设定卡也加入参考图。'}
                  </div>
                  <div className="course-plan">
                    {coursePlan.map((node) => {
                      const done = ep.course_nodes?.find((n) => n.no === node.no)
                      return (
                        <div key={node.no} className={`course-node ${done?.status === 'done' ? 'done' : done?.status === 'failed' ? 'failed' : ''}`}>
                          <div className="course-node-head">
                            <strong>节点 {node.no}</strong>
                            <span className="chip">镜头 {node.shotNos.join('、')}</span>
                            <span className="chip">{node.duration.toFixed(0)} 秒</span>
                            <span className="chip">首帧 {node.frames}/{node.shotNos.length}</span>
                            {done?.status === 'done' && <span className="chip chip-ok">已生成</span>}
                            {done?.status === 'failed' && <span className="chip chip-off">失败</span>}
                          </div>
                          <div className="muted small">
                            {done?.status === 'done'
                              ? `分镜组 → ${courseEngineLabel} ${done.duration}s 节点已生成，切回 ${node.shotNos.length} 个逐镜片段${done.elapsed_sec ? `（${done.elapsed_sec}s）` : ''}。`
                              : done?.status === 'failed'
                                ? `生成失败：${done.error || '未知错误'}`
                                : `将生成 1 张宽屏分镜组 + 1 段 ${node.duration.toFixed(0)} 秒连续节点视频，按 0:00 起逐镜时间码切回。`}
                          </div>
                        </div>
                      )
                    })}
                    {!coursePlan.length && <div className="empty-small">还没有分镜，请先生成剧本和镜头。</div>}
                  </div>
                  <div className="row-gap course-actions">
                    <button
                      type="button"
                      className="btn btn-primary"
                      onClick={() => void startCourseVideos()}
                      disabled={
                        !!activeJob ||
                        !coursePlan.length ||
                        coursePlan.some((n) => n.frames < n.shotNos.length) ||
                        (courseAllDone && !courseForce)
                      }
                    >
                      {activeJob?.type === 'generate_course_videos' ? <Spinner size={14} /> : <Sparkles size={14} />}
                      {courseAllDone ? '重做全部课程节点' : `生成剩余课程节点（${courseEngineShort}）`}
                    </button>
                    <label className="check-line course-force">
                      <input
                        type="checkbox"
                        checked={courseForce}
                        onChange={(e) => setCourseForce(e.target.checked)}
                        disabled={!!activeJob}
                      />
                      <span>重做已完成的节点</span>
                    </label>
                    <button
                      type="button"
                      className="btn"
                      onClick={() => void startAssemble()}
                      disabled={!!activeJob || !courseAllDone}
                      title={courseAllDone ? '节点全部完成后合成成片' : '请先完成全部课程节点，避免新旧链路镜头混剪'}
                    >
                      <Clapperboard size={15} /> 仅后期合成（全部节点完成后）
                    </button>
                  </div>
                  <div className="hint-line">
                    生成完成后，节点视频已切回每个镜头的视频；点击「仅后期合成」即可烧字幕、拼接成片并查看成片与逐镜请求日志。
                    分镜组、节点视频和每镜请求参数会保存在媒体素材与任务结果中。
                  </div>
                </div>
              )}

              <BgmPanel projectId={projectId} episode={ep} onSaved={() => void projectL.reload()} />

              {warnings.length > 0 && (
                <div className="alert alert-warn">
                  <strong>本次制作提示：</strong>
                  <ul>
                    {warnings.map((w, i) => (
                      <li key={i}>{w}</li>
                    ))}
                  </ul>
                </div>
              )}

              {ep.final_url ? (
                <div className="panel final-panel">
                  <div className="panel-head">
                    <h2>
                      <Video size={17} /> 成片
                    </h2>
                    <div className="row-gap">
                      <a className="btn btn-sm" href={ep.final_url} download>
                        <Download size={14} /> 下载 MP4
                      </a>
                      {ep.subtitle_url && (
                        <a className="btn btn-sm" href={ep.subtitle_url} download>
                          <Download size={14} /> 下载 SRT
                        </a>
                      )}
                    </div>
                  </div>
                  <div className="final-video-wrap">
                    <video src={ep.final_url} controls className="final-video" />
                  </div>
                  <div className="meta-row">
                    <span className="chip">时长 {String(ep.final_meta?.duration ?? '—')}s</span>
                    <span className="chip">镜头 {String(ep.final_meta?.shots ?? ep.shots_count)}</span>
                    <span className="chip">{ep.final_meta?.subtitles_burned ? '字幕已烧录' : '字幕未烧录'}</span>
                  </div>
                  {renderMode === 'course' ? (
                    <CourseNodeLog logs={ep.course_node_logs} />
                  ) : (
                    <VideoGenerationLog generations={ep.video_generations} />
                  )}
                </div>
              ) : (
                <div className="empty-small">还没有成片，点击「一键制作整集」开始制作（首次运行 Wan2.2 需要加载模型，耗时较长）。</div>
              )}
            </div>
          )}

          {tab === 'world' && (
            <div className="tab-body">
              <div className="panel">
                <div className="panel-head">
                  <h2>人物速查（来自知识图谱）</h2>
                  <span className="muted small">{chars.length} 位人物</span>
                </div>
                <div className="world-chars">
                  {chars.map((c) => (
                    <div key={c.id} className="world-char">
                      <div className="world-char-name">{c.name}</div>
                      <div className="world-char-desc">{c.description || '暂无描述'}</div>
                    </div>
                  ))}
                  {!chars.length && <div className="empty-small">尚未抽取人物。</div>}
                </div>
              </div>
              <div className="panel">
                <div className="panel-head">
                  <h2>地点与事件时间线</h2>
                </div>
                <div className="meta-row" style={{ marginBottom: 12 }}>
                  {locations.map((l) => (
                    <span key={l.id} className="chip">
                      {l.name}
                    </span>
                  ))}
                </div>
                <div className="mini-timeline">
                  {(world?.events || []).map((ev) => (
                    <div key={ev.id} className="mini-timeline-item">
                      <span className="chip">第 {ev.chapter_index} 章</span>
                      <strong>{ev.title}</strong>
                      <span className="muted small">{ev.summary}</span>
                    </div>
                  ))}
                  {!world?.events?.length && <div className="empty-small">尚未抽取事件。</div>}
                </div>
              </div>
            </div>
          )}
            </>
          )}
        </>
      )}

      {cinematicReview && (
        <Modal
          title={`第 ${selectedEp} 集 · 导演提示词审查`}
          onClose={() => setCinematicReview(null)}
          wide
          footer={
            <>
              <button className="btn" onClick={() => setCinematicReview(null)}>
                关闭
              </button>
              <button
                className="btn btn-primary"
                onClick={() => void reviseCinematicFromReview()}
                disabled={!!activeJob}
                title="只重写导演提示词文本，不生成视频；使用本轮审查问题作为修订依据"
              >
                <Wand2 size={14} /> 按审查意见重写导演提示词
              </button>
            </>
          }
        >
          <div className="review-summary">
            <span className={`chip ${cinematicReview.pass ? 'chip-ok' : 'chip-off'}`}>
              {cinematicReview.pass ? '通过' : '建议修改'}
            </span>
            <strong>评分 {cinematicReview.overall_score}/10</strong>
          </div>
          <div className="hint-line">
            视频生成成本高，这是生成前的导演提示词审查；先按问题修改提示词，再生成视频，避免反复重生成。
          </div>
          {cinematicReview.priority_fix && (
            <div className="alert alert-error">优先修改：{cinematicReview.priority_fix}</div>
          )}
          {!!cinematicReview.strengths?.length && (
            <div className="review-block">
              <h4>做得好的</h4>
              <ul>
                {cinematicReview.strengths.map((s, i) => (
                  <li key={i}>{s}</li>
                ))}
              </ul>
            </div>
          )}
          {cinematicReview.issues?.length ? (
            <div className="review-block">
              <h4>需要修改</h4>
              <div className="review-issues">
                {cinematicReview.issues.map((issue, i) => (
                  <div key={i} className="review-issue">
                    <div className="review-issue-head">
                      <span className={`chip ${issue.severity === '高' ? 'chip-off' : ''}`}>
                        {issue.severity || '中'}
                      </span>
                      <span className="chip">{issue.skill}</span>
                      {issue.scene_no && <span className="muted small">第 {issue.scene_no} 场</span>}
                      {issue.shot_no != null && <span className="muted small">镜头 {issue.shot_no}</span>}
                    </div>
                    <p>{issue.problem}</p>
                    <p className="review-fix">改法：{issue.fix}</p>
                  </div>
                ))}
              </div>
            </div>
          ) : (
            <p className="muted">视频技能清单没有发现需要直接修改的问题。</p>
          )}
          {cinematicReview.reviewer_note && <div className="hint-line">{cinematicReview.reviewer_note}</div>}
        </Modal>
      )}

      {review && (
        <Modal
          title={`第 ${selectedEp} 集 · 技能审查${reactInfo ? ' · ReAct' : ''}`}
          onClose={() => setReview(null)}
          wide
          footer={
            <>
              <button className="btn" onClick={() => setReview(null)}>
                关闭
              </button>
              <button className="btn" onClick={rewriteFromReview}>
                <Wand2 size={14} /> 按审查意见重写…
              </button>
              <button
                className="btn btn-primary"
                onClick={() => void startReactDebug()}
                disabled={!!activeJob}
              >
                <Wand2 size={14} /> ReAct 自动调试到 10 分（最多 5 轮）
              </button>
            </>
          }
        >
          <div className="review-summary">
            <span className={`chip ${review.pass ? 'chip-ok' : 'chip-off'}`}>{review.pass ? '通过' : '建议修改'}</span>
            <strong>评分 {review.overall_score}/10</strong>
          </div>
          {reactInfo && (
            <div className="review-block react-history">
              <h4>ReAct 迭代记录</h4>
              <div className="hint-line">
                共 {reactInfo.iterations_count}/{reactInfo.max_iterations} 轮，最终 {reactInfo.final_score}/10 · {reactStopText(reactInfo)}
              </div>
              <ol>
                {reactInfo.iterations.map((it) => (
                  <li key={it.iteration}>
                    第 {it.iteration} 轮 · {reactActionText(it.action)} · {it.score}/10
                    {it.priority_fix ? ` · ${it.priority_fix}` : ''}
                  </li>
                ))}
              </ol>
            </div>
          )}
          {review.priority_fix && <div className="alert alert-error">优先修改：{review.priority_fix}</div>}
          {!!review.strengths?.length && (
            <div className="review-block">
              <h4>做得好的</h4>
              <ul>
                {review.strengths.map((s, i) => (
                  <li key={i}>{s}</li>
                ))}
              </ul>
            </div>
          )}
          {review.issues?.length ? (
            <div className="review-block">
              <h4>需要修改</h4>
              <div className="review-issues">
                {review.issues.map((issue, i) => (
                  <div key={i} className="review-issue">
                    <div className="review-issue-head">
                      <span className={`chip ${issue.severity === '高' ? 'chip-off' : ''}`}>{issue.severity || '中'}</span>
                      <span className="chip">{issue.skill}</span>
                      {issue.scene_no && <span className="muted small">第 {issue.scene_no} 场</span>}
                      {issue.shot_no != null && <span className="muted small">镜头 {issue.shot_no}</span>}
                    </div>
                    <p>{issue.problem}</p>
                    <p className="review-fix">改法：{issue.fix}</p>
                  </div>
                ))}
              </div>
            </div>
          ) : (
            <p className="muted">技能清单没有发现需要直接修改的问题。</p>
          )}
          {review.reviewer_note && <div className="hint-line">{review.reviewer_note}</div>}
        </Modal>
      )}

      {scriptModal && (
        <Modal
          title={ep ? `重新生成第 ${epInput} 集剧本` : `生成第 ${epInput} 集剧本`}
          onClose={() => setScriptModal(false)}
          footer={
            <>
              <button className="btn" onClick={() => setScriptModal(false)}>取消</button>
              <button className="btn btn-primary" onClick={() => void startScript()} disabled={starting}>
                {starting ? <Spinner size={14} /> : <Sparkles size={15} />} {reactMode ? '开始 ReAct 生成' : '开始生成'}
              </button>
            </>
          }
        >
          <div className="form-grid">
            <label className="field">
              <span className="field-label">集数</span>
              <input className="input" type="number" min={1} value={epInput} onChange={(e) => setEpInput(Number(e.target.value))} />
            </label>
            {Number(epInput) === 1 && !extraFromReview && (
              <label className="field">
                <span className="field-label">开场钩子方式（仅第 1 集可选）</span>
                <select className="input" value={openingHook} onChange={(e) => setOpeningHook(e.target.value)}>
                  {OPENING_HOOK_OPTIONS.map((option) => (
                    <option key={option.value} value={option.value}>
                      {option.label}
                    </option>
                  ))}
                </select>
                <span className="muted small">
                  {OPENING_HOOK_OPTIONS.find((option) => option.value === openingHook)?.description}
                </span>
              </label>
            )}
            <label className="field">
              <span className="field-label">额外要求（由创作技能自动综合，可编辑）</span>
              <textarea
                className="input textarea"
                rows={7}
                value={extraPrompt}
                onChange={(e) => {
                  extraTouchedRef.current = true
                  setExtraPrompt(e.target.value)
                }}
                placeholder={extraLoading ? '正在用创作技能综合本集要求…' : '例如：本集聚焦男女主雨夜重逢，结尾留反转钩子；台词更犀利一些'}
              />
            </label>
            <div className="hint-line">
              {extraLoading ? (
                <>
                  <Spinner size={14} /> 正在结合创作技能、本集自动分集计划和前情自动综合…
                </>
              ) : (
                <>
                  <Wand2 size={13} /> 由「创作技能」自动综合；可直接修改，或
                  <button
                    type="button"
                    className="link-btn"
                    onClick={() => void fillExtraPrompt(Number(epInput), Number(epInput) === 1 ? openingHook : '')}
                  >
                    重新综合
                  </button>
                </>
              )}
            </div>
            <div className="hint-line">
              <Wand2 size={13} /> 生成时会自动参考：人物/地点/时间知识图谱、事件时间线、前几集梗概、向量检索到的原文片段。
            </div>
            <div className="hint-line">
              <Sparkles size={13} /> 剧本与分镜会按设置注入《故事》创作技能（控制性理念、价值转折、鸿沟、危机/高潮、潜台词等）；可在「创作技能」页查看完整规则。
            </div>
            <label className="check-line" style={{ gridColumn: '1 / -1' }}>
              <input type="checkbox" checked={reactMode} onChange={(e) => setReactMode(e.target.checked)} />
              <span>
                ReAct 迭代：生成 → 技能审查 → 按审查问题自动修订；最多 5 轮；达到 10 分立即停止，第 5 轮 9 分也按约定收尾
              </span>
            </label>
          </div>
        </Modal>
      )}
    </div>
  )
}
