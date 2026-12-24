import { BookOpen, Image as ImageIcon, Layers, Link2, RefreshCw, Sparkles, Wand2 } from 'lucide-react'
import { useMemo, useState } from 'react'
import { api, type AssetLibraryData, type StoryAsset } from '../api'
import { Empty, Modal, PageHead, Spinner, StatusBadge, useToast } from '../ui'

const TYPE_LABEL: Record<string, string> = { character: '角色', location: '场景', prop: '工具' }
const TYPE_TONE: Record<string, string> = { character: '#e8b45a', location: '#5fb3a1', prop: '#e88f8f' }
const STATUS_LABEL: Record<string, string> = { ready: '已生成', pending: '待生成', generating: '生成中', failed: '失败' }

export default function AssetLibrary({
  data,
  reload,
  projectId,
}: {
  data: AssetLibraryData | null
  reload: () => void
  projectId: string
}) {
  const toast = useToast()
  const [filter, setFilter] = useState<'all' | 'character' | 'location' | 'prop'>('all')
  const [preview, setPreview] = useState<StoryAsset | null>(null)
  const [busy, setBusy] = useState(false)

  const items = useMemo(() => {
    const all = data?.items || []
    return filter === 'all' ? all : all.filter((a) => a.type === filter)
  }, [data, filter])

  const sync = async () => {
    setBusy(true)
    try {
      const res = await api.syncAssets(projectId)
      toast(`已从剧本识别素材：角色 ${res.stats.character} / 场景 ${res.stats.location} / 道具 ${res.stats.prop}`, 'success')
      reload()
    } catch (e: any) {
      toast(e?.message || '同步失败', 'error')
    } finally {
      setBusy(false)
    }
  }

  const generateAll = async () => {
    setBusy(true)
    try {
      await api.generateProjectAssets(projectId, { force: false })
      toast('已开始生成全部待生成素材设定图', 'success')
      reload()
    } catch (e: any) {
      toast(e?.message || '启动失败', 'error')
    } finally {
      setBusy(false)
    }
  }

  const generateOne = async (a: StoryAsset) => {
    try {
      await api.generateAsset(a.id, true)
      toast(`已开始生成：${a.name}`, 'success')
      reload()
    } catch (e: any) {
      toast(e?.message || '启动失败', 'error')
    }
  }

  const analyzeTimeline = async () => {
    setBusy(true)
    try {
      const res = await api.analyzeTimeline(projectId)
      toast(`时间线分析完成：识别 ${res.variants} 个年龄/状态变体（${res.assets_analyzed} 个素材）`, 'success')
      reload()
    } catch (e: any) {
      toast(e?.message || '时间线分析失败', 'error')
    } finally {
      setBusy(false)
    }
  }

  const generateTimeline = async () => {
    setBusy(true)
    try {
      await api.generateTimelineVariants(projectId, { force: false })
      toast('已开始生成时间线变体图片（人物年龄 / 场景与工具状态）', 'success')
      reload()
    } catch (e: any) {
      toast(e?.message || '启动失败', 'error')
    } finally {
      setBusy(false)
    }
  }

  const designAllVoices = async () => {
    setBusy(true)
    try {
      await api.designProjectVoices(projectId, { force: false })
      toast('已开始用 Qwen3 声音设计重新生成角色音色和试听样本', 'success')
      reload()
    } catch (e: any) {
      toast(e?.message || '启动失败', 'error')
    } finally {
      setBusy(false)
    }
  }

  const designOneVoice = async (a: StoryAsset) => {
    try {
      await api.designAssetVoice(a.id, true)
      toast(`已开始设计音色：${a.name}`, 'success')
      reload()
    } catch (e: any) {
      toast(e?.message || '启动失败', 'error')
    }
  }

  const novelId = data?.items?.[0]?.novel_id || ''
  const backfillAppearance = async () => {
    if (!novelId) return
    setBusy(true)
    try {
      await api.backfillAppearance(novelId)
      toast('已开始从小说原文提取人物样貌，几秒后素材卡会自动刷新', 'success')
      reload()
    } catch (e: any) {
      toast(e?.message || '启动失败', 'error')
    } finally {
      setBusy(false)
    }
  }

  const linkToStores = async () => {
    setBusy(true)
    try {
      const res = await api.linkAssets(projectId)
      const l = res.link
      if (l.graph === 'error') {
        toast(`已写入普通数据库 ${l.linked_postgres}/${l.assets} 个素材；图数据库写入失败：${l.graph_error || '未知错误'}`, 'error')
      } else {
        toast(`已挂靠 ${l.assets} 个素材：普通数据库 ${l.linked_postgres} 个，Neo4j 图数据库 ${l.graph === 'ok' ? '已写入' : '跳过'}`, 'success')
      }
      reload()
    } catch (e: any) {
      toast(e?.message || '挂靠失败', 'error')
    } finally {
      setBusy(false)
    }
  }

  const stats = data?.stats
  const tabs: { key: typeof filter; label: string; count?: number }[] = [
    { key: 'all', label: '全部', count: stats?.total },
    { key: 'character', label: '角色', count: stats?.character },
    { key: 'location', label: '场景', count: stats?.location },
    { key: 'prop', label: '工具', count: stats?.prop },
  ]

  return (
    <div className="asset-library">
      <div className="asset-toolbar">
        <div className="asset-filter">
          {tabs.map((t) => (
            <button key={t.key} className={`tab-btn ${filter === t.key ? 'active' : ''}`} onClick={() => setFilter(t.key)}>
              {t.label}
              {t.count !== undefined && <span className="tab-count">{t.count}</span>}
            </button>
          ))}
        </div>
        <div className="row-gap">
          <button className="btn btn-sm" onClick={() => void backfillAppearance()} disabled={busy || !novelId} title="重新阅读小说原文，只提取人物外貌描写（不重建实体和剧本）">
            <BookOpen size={14} /> 从小说提取样貌
          </button>
          <button className="btn btn-sm" onClick={() => void linkToStores()} disabled={busy} title="把已生成的素材图片挂到 PostgreSQL 实体记录与 Neo4j 图数据库，后续剧集可直接复用">
            <Link2 size={14} /> 挂靠到数据库
          </button>
          <button className="btn btn-sm" onClick={() => void sync()} disabled={busy}>
            <RefreshCw size={14} /> 从剧本同步素材
          </button>
          <button className="btn btn-sm" onClick={() => void designAllVoices()} disabled={busy} title="按角色文字描述，用 Qwen3 TTS 声音设计生成定制音色和试听样本；后续视频生成会把音色样本作为 @音频 参考输入">
            <Sparkles size={14} /> 设计全部音色
          </button>
          <button className="btn btn-sm" onClick={() => void analyzeTimeline()} disabled={busy} title="按小说/知识图谱时间线判断哪些人物需要年龄阶段、哪些场景和道具需要时间状态；先分析，不出图">
            <Layers size={14} /> 分析时间线
          </button>
          <button className="btn btn-sm" onClick={() => void generateTimeline()} disabled={busy} title="为已分析出的时间线变体生成图片；不会自动重复生成主图">
            <Sparkles size={14} /> 生成时间线变体
          </button>
          <button className="btn btn-sm btn-primary" onClick={() => void generateAll()} disabled={busy}>
            <Sparkles size={14} /> 生成全部待生成素材
          </button>
        </div>
      </div>

      <div className="panel asset-hint">
        <Layers size={15} />
        <span>
          流程：小说原文 → 人物样貌字段 → 角色底模/统一服装各生成一张 2×2 四视图（脸 + 正/侧/背）；场景、道具各生成一张 2×2 多视角总图。参考图从总图裁格复用，不再逐视角重复出图。素材图生成后会自动挂靠到普通数据库（实体 attributes）和 Neo4j 图数据库（Project→Asset→Entity），后面的剧集按实体直接复用，不再重复生成。样貌优先用小说原文，缺失部分按身份补全并明确标注「补全（非原文）」。时间线分析会按知识图谱时间线单独识别：人物只对确实跨年龄的角色生成童年/少年/中年/老年等阶段，场景和工具只对持久状态变化（火灾前后、拆迁前后、新旧/损坏/修复等）生成阶段图；当前主图保留为当前状态，变体不会重复生成主图。
        </span>
      </div>

      {!items.length ? (
        <Empty
          icon={<ImageIcon size={28} />}
          title="还没有素材设定"
          text="先生成剧本，系统会自动从剧本里识别角色、场景和道具；也可以点击「从剧本同步素材」。"
          action={
            <button className="btn btn-primary" onClick={() => void sync()} disabled={busy}>
              <RefreshCw size={15} /> 从剧本同步素材
            </button>
          }
        />
      ) : (
        <div className="asset-grid">
          {items.map((a) => (
            <div key={a.id} className="asset-card">
              <div className="asset-media" onClick={() => a.image_url && setPreview(a)}>
                {a.image_url ? (
                  <img src={a.image_url} alt={a.name} />
                ) : (
                  <div className="asset-placeholder">
                    {a.status === 'generating' ? <Spinner size={20} /> : <ImageIcon size={26} />}
                    <span>{a.status === 'generating' ? '正在生成…' : '等待生成'}</span>
                  </div>
                )}
                <span className="asset-status">
                  <StatusBadge status={STATUS_LABEL[a.status] || a.status} />
                </span>
                <span className="asset-kind">
                  {a.type === 'character' ? '底模' : a.type === 'location' ? '场景设定' : '道具设定'}
                </span>
              </div>
              <div className="asset-body">
                <div className="asset-title-row">
                  <div className="asset-name">{a.name}</div>
                  <span className="asset-type" style={{ background: `${TYPE_TONE[a.type] || TYPE_TONE.prop}22`, color: TYPE_TONE[a.type] || TYPE_TONE.prop }}>
                    {TYPE_LABEL[a.type] || a.type}
                  </span>
                </div>
                <div className="asset-source">{a.description ? '来自知识图谱实体资料' : '来自剧本'}</div>
                {a.type === 'character' && a.appearance && (
                  <div className="asset-look">
                    <div className="look-row">
                      <span className="look-badge novel">小说</span>
                      <span className="look-text">{a.appearance.novel?.summary || '原文未描写外貌'}</span>
                    </div>
                    <div className="look-row">
                      <span className="look-badge inferred">补全</span>
                      <span className="look-text">{a.appearance.inferred?.summary || '—'}</span>
                    </div>
                  </div>
                )}
                {a.type === 'character' && (a.details?.outfit?.sheet || a.details?.outfit?.ref) && (
                  <div className="asset-submedia">
                    <img src={a.details.outfit.sheet || a.details.outfit.ref} alt="统一服装" />
                    <div>
                      <b>统一服装（一张四视图）</b>
                      <span>{a.details.outfit.name || '常服'} · 全片同套</span>
                    </div>
                  </div>
                )}
                {a.type === 'character' && (() => {
                  const v = a.details?.voice
                  if (!v) {
                    return (
                      <div className="asset-voice">
                        <div className="asset-voice-head">
                          <b>固定音色</b>
                          <span>未设计</span>
                        </div>
                        <button className="btn btn-xs btn-primary-ghost" onClick={() => void designOneVoice(a)}>
                          <Sparkles size={12} /> 设计音色
                        </button>
                      </div>
                    )
                  }
                  return (
                    <div className="asset-voice">
                      <div className="asset-voice-head">
                        <b>固定音色</b>
                        <span>
                          {v.display_name || v.voice || '已设计'}
                          {' · '}
                          {v.provider === 'qwen_design' ? 'Qwen3 声音设计' : v.voice}
                        </span>
                      </div>
                      {v.sample_url ? (
                        <>
                          <audio controls preload="none" src={v.sample_url} />
                          <a className="voice-download" href={v.sample_url} download>
                            下载试听音频（上传 @音频 参考用）
                          </a>
                        </>
                      ) : (
                        <div className="muted small">{v.status === 'failed' ? `试听生成失败：${v.error || 'TTS 不可用'}` : '暂无试听样本'}</div>
                      )}
                      <div className="asset-voice-meta">
                        {[v.timbre, v.pace].filter(Boolean).join(' · ')}
                      </div>
                      {v.instruct && <div className="asset-voice-instruct">{v.instruct}</div>}
                      <button className="btn btn-xs" onClick={() => void designOneVoice(a)}>
                        重新设计音色
                      </button>
                    </div>
                  )
                })()}
                {a.type === 'location' && a.details?.structure?.top && (
                  <div className="asset-submedia-grid">
                    <div className="asset-subthumb">
                      <img src={a.details.structure.top} alt="俯视图" />
                      <span>结构俯视图</span>
                    </div>
                    <div className="asset-subthumb">
                      <img src={a.details.structure.three_view} alt="多视角总图" />
                      <span>多视角总图</span>
                    </div>
                  </div>
                )}
                <p className="asset-desc">{a.description || '暂无描述'}</p>
                {Array.isArray(a.details?.timeline?.variants) && a.details.timeline.variants.length > 0 && (
                  <div className="asset-variants">
                    <div className="asset-variants-title">时间线变体 · {a.details.timeline.variants.length}</div>
                    <div className="asset-variant-grid">
                      {a.details.timeline.variants.map((v: any) => (
                        <div className="asset-variant" key={v.key}>
                          {v.image_url ? (
                            <img src={v.image_url} alt={v.label || '时间线变体'} />
                          ) : (
                            <div className="asset-variant-empty">{v.status === 'generating' ? '生成中…' : v.status === 'failed' ? '失败' : '待生成'}</div>
                          )}
                          <b>{v.label || v.key}</b>
                          <span>{v.age_range || v.time_label || '时间阶段'}</span>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
                <div className="asset-foot">
                  <span className="muted small">{a.prompt ? '提示词已生成' : '尚无提示词'}</span>
                  <div className="row-gap">
                    {a.image_url && (
                      <button className="btn btn-xs" onClick={() => setPreview(a)}>
                        查看
                      </button>
                    )}
                    <button className="btn btn-xs btn-primary-ghost" onClick={() => void generateOne(a)}>
                      <Wand2 size={12} /> {a.image_url ? '重新生成' : '生成'}
                    </button>
                  </div>
                </div>
              </div>
            </div>
          ))}
        </div>
      )}

      {preview && (
        <Modal title={`${TYPE_LABEL[preview.type] || preview.type} · ${preview.name}`} onClose={() => setPreview(null)} wide>
          {preview.image_url && (
            <>
              <div className="muted small" style={{ marginBottom: 6 }}>
                {preview.type === 'character'
                  ? '人物底模：一张 2×2 四视图（脸 + 正/侧/背），穿白色贴身底衫/底裤，不含外衣、鞋帽和配饰'
                  : preview.type === 'location'
                    ? '场景设定：一张 2×2 多视角总图（主场景 / 反打 / 外景或细节 / 俯视结构）'
                    : '道具设定：一张 2×2 多视角总图（正 / 侧 / 背 / 材质细节）'}
              </div>
              <img src={preview.image_url} alt={preview.name} className="asset-preview-img" />
            </>
          )}
          {preview.type === 'character' && (preview.details?.outfit?.sheet || preview.details?.outfit?.ref) && (
            <div className="asset-extra">
              <div className="asset-extra-title">统一服装 · 一张四视图（脸 + 正/侧/背）· {preview.details.outfit.name || '常服'}</div>
              <img src={preview.details.outfit.sheet || preview.details.outfit.ref} alt="统一服装" className="asset-preview-img" />
              <div className="muted small">{preview.details.outfit.note || '全片同一角色只用这一套服装'}</div>
            </div>
          )}
          {preview.type === 'character' && preview.details?.voice && (
            <div className="asset-extra">
              <div className="asset-extra-title">固定音色 · 导演提示词使用 @音频 引用</div>
              <div className="asset-voice">
                <div className="asset-voice-head">
                  <b>{preview.details.voice.display_name || preview.details.voice.voice}</b>
                  <span>
                    {preview.details.voice.provider === 'qwen_design'
                      ? 'Qwen3 声音设计'
                      : preview.details.voice.voice}
                    {' · '}{preview.details.voice.timbre || ''}
                  </span>
                </div>
                {preview.details.voice.sample_url ? (
                  <>
                    <audio controls preload="metadata" src={preview.details.voice.sample_url} />
                    <a className="voice-download" href={preview.details.voice.sample_url} download>
                      下载试听音频
                    </a>
                  </>
                ) : (
                  <div className="muted small">{preview.details.voice.error || '暂无试听样本'}</div>
                )}
                {preview.details.voice.instruct && <div>{preview.details.voice.instruct}</div>}
                <button className="btn btn-xs" onClick={() => void designOneVoice(preview)}>
                  重新设计音色
                </button>
              </div>
            </div>
          )}
          {preview.type === 'location' && preview.details?.structure && (
            <div className="asset-extra">
              <div className="asset-extra-title">场景结构（由同一张多视角总图裁出，不额外出图）</div>
              <div className="asset-structure-grid">
                <div>
                  <img src={preview.details.structure.top} alt="场景结构俯视图" />
                  <span>俯视图（平面结构）</span>
                </div>
                <div>
                  <img src={preview.details.structure.three_view} alt="场景多视角总图" />
                  <span>多视角总图</span>
                </div>
              </div>
            </div>
          )}
          {Array.isArray(preview.details?.timeline?.variants) && preview.details.timeline.variants.length > 0 && (
            <div className="asset-extra">
              <div className="asset-extra-title">
                时间线变体（{preview.details.timeline.type === 'character' ? '年龄阶段' : preview.details.timeline.type === 'location' ? '场景时间状态' : '道具时间状态'}）
              </div>
              {preview.details.timeline.reason && <div className="muted small">{preview.details.timeline.reason}</div>}
              <div className="asset-variant-grid">
                {preview.details.timeline.variants.map((v: any) => (
                  <div className="asset-variant" key={v.key}>
                    {v.image_url ? (
                      <img src={v.image_url} alt={v.label || '时间线变体'} />
                    ) : (
                      <div className="asset-variant-empty">{v.status === 'generating' ? '生成中…' : v.status === 'failed' ? '失败' : '待生成'}</div>
                    )}
                    <b>{v.label || v.key}</b>
                    <span>{v.age_range || v.time_label || ''}</span>
                    {v.description && <em>{v.description}</em>}
                  </div>
                ))}
              </div>
            </div>
          )}
          {preview.type === 'character' && preview.appearance && (
            <div className="look-detail">
              <div className="look-detail-block">
                <div className="look-detail-title">小说原文样貌</div>
                {preview.appearance.novel?.summary ? (
                  <div>{preview.appearance.novel.summary}</div>
                ) : (
                  <div className="muted">小说中没有找到这个角色的外貌描写。</div>
                )}
                {(() => {
                  const nv = preview.appearance.novel
                  const rows: [string, string | undefined][] = [
                    ['性别', nv?.gender],
                    ['年龄', nv?.age],
                    ['脸型/五官', nv?.face],
                    ['发型', nv?.hair],
                    ['身材', nv?.build],
                    ['服饰', nv?.clothing],
                    ['特征', (nv?.features || []).join('、')],
                  ]
                  const filled = rows.filter(([, v]) => v && v.trim())
                  if (!filled.length) return null
                  return (
                    <div className="look-grid">
                      {filled.map(([k, v]) => (
                        <div key={k} className="look-field">
                          <span>{k}</span>
                          <b>{v}</b>
                        </div>
                      ))}
                    </div>
                  )
                })()}
                {preview.appearance.novel?.evidence && preview.appearance.novel.evidence.length > 0 && (
                  <blockquote className="look-quote">
                    {preview.appearance.novel.evidence.map((e, i) => (
                      <div key={i}>“{e}”</div>
                    ))}
                  </blockquote>
                )}
              </div>
              {preview.appearance.inferred?.summary && (
                <div className="look-detail-block">
                  <div className="look-detail-title">按身份补全（非小说原文）</div>
                  <div className="muted small">{preview.appearance.inferred.note}</div>
                  <div>{preview.appearance.inferred.summary}</div>
                </div>
              )}
            </div>
          )}
          <p className="prose">{preview.description}</p>
          {preview.prompt && <div className="muted small">提示词：{preview.prompt}</div>}
          {Array.isArray(preview.details?.views) && preview.details.views.length > 0 && (
            <div className="asset-views">
              {preview.details.views.map((u: string, i: number) => (
                <img key={i} src={u} alt={`${preview.name} ${i + 1}`} />
              ))}
            </div>
          )}
        </Modal>
      )}
    </div>
  )
}
