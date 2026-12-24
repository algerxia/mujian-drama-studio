import { RefreshCw, Save, Server, ShieldCheck } from 'lucide-react'
import { useEffect, useState } from 'react'
import { api } from '../api'
import type { NavProps } from '../App'
import { Field, PageHead, Spinner, useLoader, useToast } from '../ui'

const FIELDS: { key: string; label: string; hint?: string }[] = [
  { key: 'llm_model', label: '本地 LLM（Ollama）', hint: '已下载：qwen3:4b。用于小说解析、实体抽取、向量检索等后台任务；剧本/分镜优先用下面的方舟写作模型。' },
  { key: 'llm_base_url', label: 'Ollama 地址', hint: 'Docker 内后端默认通过 host.docker.internal:11434 访问宿主机 Ollama。' },
  { key: 'script_llm_provider', label: '剧本/分镜文本引擎', hint: 'mobook = Mobook OpenAI 兼容网关（当前默认）；ark = 火山方舟；ollama = 本地 llm_model。未配置对应 Key 时回退 Ollama。' },
  { key: 'script_llm_model', label: '剧本/分镜/小说模型', hint: '当前默认 deepseek-v4-flash（Mobook，多模态输入；文本写作强于本地 qwen3:4b）。该模型同时用于剧本、分镜、技能审查、原创小说、导演提示词，以及本地抽取失败时的兜底。' },
  { key: 'story_skills_enabled', label: '注入创作技能', hint: 'true（默认）= 剧本阶段注入《故事》与短剧编剧分享的 23 项技能，分镜阶段注入 10 项镜头/情绪技能；false = 关闭。技能库可在「创作技能」页查看。' },
  { key: 'embedding_model', label: '向量模型', hint: '默认 bge-m3（1024 维，已通过 Ollama 下载）。' },
  { key: 'comfyui_url', label: 'ComfyUI 地址', hint: '宿主机 ComfyUI 默认 http://127.0.0.1:8188。' },
  { key: 'image_provider', label: '出图引擎', hint: 'midjourney = DeepWhite Midjourney（需后端环境变量 DEEPWHITE_API_KEY）；ark = 火山方舟 Seedream（需 ARK_API_KEY）；comfyui = 本机 SDXL/RealVisXL。' },
  { key: 'midjourney_version', label: 'Midjourney 版本', hint: '默认 6.1（写实稳定，支持垫图）；可选 7 / 8.1 / 8.2 等，按 DeepWhite 支持的版本填写。' },
  { key: 'midjourney_speed', label: 'Midjourney 速度', hint: 'relax（最省）/ fast（默认，较快）/ turbo（v8 系列支持）。当前默认 fast。' },
  { key: 'seedream_model', label: 'Seedream 模型', hint: '默认最便宜的 doubao-seedream-5-0-flash-260915（约 0.12 元/张）；也可切 5.5 / 5.0 pro 追求质量。' },
  { key: 'image_ckpt', label: 'SDXL 写实模型文件（仅 comfyui 时）', hint: '默认 RealVisXL_V4.0.safetensors（写实向）；可在 ComfyUI/models/checkpoints 下切换。' },
  { key: 'video_provider', label: '视频引擎', hint: 'runninghub = HappyWan Standard 参考生视频（推荐，支持多关键帧合并）；seedance = 方舟 Seedance；jimeng = 火山视觉即梦；wan = 本机 Wan2.2。' },
  { key: 'runninghub_resolution', label: 'RunningHub 分辨率', hint: '480p（约 $0.05/秒，默认）/ 720p / 1080p。' },
  { key: 'video_multi_shot', label: '多镜头合并（RunningHub）', hint: 'true = 把连续多个分镜作为多张关键帧放进同一次生成任务（单次最多 45 秒，默认）；false = 逐镜生成。' },
  { key: 'video_audio', label: '视频音轨', hint: 'true = 声音随视频生成（对白/环境声/动作声，默认）；不再做 TTS 配音。' },
  { key: 'seedance_model', label: 'Seedance 模型', hint: '默认 doubao-seedance-2-0-mini-260615（约 0.23 元/秒 @480p）；人物一致性更好可选 doubao-seedance-2-5-flash-261115（720p 约 0.99 元/秒）。' },
  { key: 'seedance_resolution', label: 'Seedance 分辨率', hint: '默认 480p（mini 约 0.23 元/秒）；720p 更清晰更贵（mini 约 0.50 元/秒）。' },
  { key: 'jimeng_req_key', label: '即梦 req_key（仅 jimeng 时）', hint: '默认 jimeng_i2v_first_tail_v30（720P 图生视频·首尾帧）。' },
  { key: 'jimeng_tail_mode', label: '即梦尾帧模式（仅 jimeng 时）', hint: 'generate = 用图片模型生成该镜头的结尾画面；same = 首尾都用同一张分镜图。' },
  { key: 'video_unet', label: 'Wan2.2 扩散模型（仅 wan 时）', hint: 'ComfyUI/models/diffusion_models 下的 wan2.2_ti2v_5B_fp16.safetensors。' },
  { key: 'video_clip', label: 'Wan2.2 文本编码器（仅 wan 时）', hint: 'umt5_xxl_fp8_e4m3fn_scaled.safetensors。' },
  { key: 'video_vae', label: 'Wan2.2 VAE（仅 wan 时）', hint: 'wan2.2_vae.safetensors。' },
  { key: 'video_size', label: '视频画幅档位', hint: 'full（720×1280，默认）/ medium（576×1024）/ small（480×832，更快）。' },
  { key: 'video_steps', label: '视频采样步数', hint: '默认 20；调低到 12–15 可提速，但动作与画质会下降。' },
  { key: 'video_cfg', label: '视频 CFG', hint: '默认 5.0。' },
  { key: 'default_style', label: '默认画面风格', hint: '新建项目时带入的视觉风格提示。' },
]

export default function SettingsView({ navigate }: NavProps) {
  const toast = useToast()
  const { data, reload, error } = useLoader(() => Promise.all([api.settings(), api.health()]), [], 15000)
  const [form, setForm] = useState<Record<string, any>>({})
  const [saving, setSaving] = useState(false)
  const [audit, setAudit] = useState<any>(null)
  const [auditing, setAuditing] = useState(false)

  useEffect(() => {
    if (data?.[1]?.runtime) setForm({ ...data[1].runtime })
  }, [data])

  const save = async () => {
    setSaving(true)
    try {
      const payload: Record<string, unknown> = {}
      for (const f of FIELDS) payload[f.key] = form[f.key]
      await api.saveSettings(payload)
      toast('设置已保存', 'success')
      await reload()
    } catch (e: any) {
      toast(e?.message || '保存失败', 'error')
    } finally {
      setSaving(false)
    }
  }

  const services = data?.[1]?.services || {}

  const runAudit = async () => {
    setAuditing(true)
    try {
      setAudit(await api.isolationAudit())
    } catch (e: any) {
      toast(e?.message || '隔离检查失败', 'error')
    } finally {
      setAuditing(false)
    }
  }

  return (
    <div className="page">
      <PageHead
        title="系统设置"
        subtitle="配置本地模型服务地址与生成参数；保存后新任务立即生效。"
        actions={
          <>
            <button className="btn" onClick={() => void reload()}>
              <RefreshCw size={15} /> 刷新状态
            </button>
            <button className="btn btn-primary" onClick={() => void save()} disabled={saving}>
              {saving ? <Spinner size={14} /> : <Save size={15} />} 保存设置
            </button>
          </>
        }
      />
      {error && <div className="alert alert-error">{error}</div>}

      <div className="two-col align-start">
        <section className="panel">
          <div className="panel-head">
            <h2>模型与服务</h2>
          </div>
          <div className="form-grid">
            {FIELDS.map((f) => (
              <Field key={f.key} label={f.label} hint={f.hint}>
                <input
                  className="input"
                  value={form[f.key] ?? ''}
                  onChange={(e) => setForm((prev) => ({ ...prev, [f.key]: e.target.value }))}
                />
              </Field>
            ))}
          </div>
        </section>

        <div className="col-stack">
          <section className="panel">
            <div className="panel-head">
              <h2>
                <Server size={16} /> 服务健康
              </h2>
            </div>
            <div className="health-list">
              {Object.entries(services).map(([name, s]: [string, any]) => (
                <div key={name} className="health-row">
                  <span className={`dot ${s.ok ? 'dot-ok' : 'dot-bad'}`} />
                  <div className="health-main">
                    <div className="health-name">{name}</div>
                    <div className="health-detail">
                      {s.ok ? s.url || s.uri || s.bin || s.model || '正常' : s.error || s.url || '未连接'}
                    </div>
                    {name === 'ollama' && Array.isArray(s.models) && s.models.length > 0 && (
                      <div className="chip-row">
                        {s.models.map((m: string) => (
                          <span key={m} className="chip">
                            {m}
                          </span>
                        ))}
                      </div>
                    )}
                  </div>
                </div>
              ))}
            </div>
          </section>

          <section className="panel">
            <div className="panel-head">
              <h2>
                <ShieldCheck size={16} /> 数据隔离检查
              </h2>
              <button className="btn btn-sm" onClick={() => void runAudit()} disabled={auditing}>
                {auditing ? <Spinner size={14} /> : '运行检查'}
              </button>
            </div>
            <p className="muted small">
              Qdrant：每本小说一个独立 collection；Neo4j：每本小说独立 novelId 命名空间；PostgreSQL：小说/项目/分集/分镜/素材逐级校验归属。检查结果也会显示是否有旧库数据残留或跨剧本引用。
            </p>
            {audit && (
              <div className={`alert ${audit.ok ? 'alert-info' : 'alert-error'}`}>
                <b>{audit.summary}</b>
                {Array.isArray(audit.issues) && audit.issues.length > 0 && (
                  <ul>
                    {audit.issues.map((x: string, i: number) => (
                      <li key={i}>{x}</li>
                    ))}
                  </ul>
                )}
                {Array.isArray(audit.qdrant?.libraries) && (
                  <div className="chip-row">
                    {audit.qdrant.libraries.map((lib: any) => (
                      <span key={lib.novel_id} className="chip">
                        {lib.title} · {lib.vector_points} 个向量点
                      </span>
                    ))}
                  </div>
                )}
              </div>
            )}
          </section>

          <section className="panel">
            <div className="panel-head">
              <h2>启动说明</h2>
            </div>
            <ol className="steps">
              <li>数据库/API：<code>docker compose up -d</code>（Postgres / Neo4j / Qdrant / MinIO / API）；<code>.env</code> 中配置 <code>ARK_API_KEY</code> 与 <code>RUNNINGHUB_API_KEY</code>。</li>
              <li>剧本/分镜：默认使用 Mobook 网关 <code>deepseek-v4-flash</code>（多模态模型）；本地 Ollama 仍用于向量检索和默认世界观抽取，抽取失败时可由 Mobook 兜底。</li>
              <li>图片：<code>image_provider=midjourney</code> 时通过 DeepWhite 调用 Midjourney（异步 imagine，自动取 U1 原图，需 <code>DEEPWHITE_API_KEY</code>）；<code>ark</code> 用 Seedream；<code>comfyui</code> 用本机 SDXL/RealVisXL。</li>
              <li>视频：默认 <code>runninghub</code>（HappyWan Standard 参考生视频 480p）；声音随视频生成，不再需要 TTS。备选 Seedance / 即梦 / 本机 Wan。</li>
              <li>ComfyUI（备选视频/出图）：<code>miniconda\python.exe main.py --port 8188</code>。</li>
              <li>Ollama：确认 <code>qwen3:4b</code> 与 <code>bge-m3</code> 已拉取。</li>
              <li>对象存储：<code>docker compose</code> 自带 MinIO（控制台 <code>http://127.0.0.1:19001</code>），媒体任务完成后自动同步到 <code>drama-media</code> 桶。</li>
              <li>前端访问：<code>http://localhost:8088</code>。</li>
            </ol>
            <button className="link-btn" onClick={() => navigate('jobs')}>
              查看任务队列 →
            </button>
          </section>
        </div>
      </div>
    </div>
  )
}
