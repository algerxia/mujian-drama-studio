import { ArrowLeft, BookOpen, Clapperboard, Download, FileText, GitFork, MapPin, RefreshCw, Search, Sparkles, Users, Wand2 } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { api, type Entity, type GraphNode } from '../api'
import type { NavProps } from '../App'
import { Field, Modal, PageHead, Progress, Spinner, StatusBadge, useLoader, useToast } from '../ui'
import GraphView, { TYPE_LABEL } from './GraphView'

type Tab = 'overview' | 'characters' | 'setting' | 'timeline' | 'graph' | 'search' | 'text'

const SETTING_TYPES = ['location', 'time', 'organization', 'item', 'faction', 'other'] as const

const TYPE_COLOR: Record<string, string> = {
  character: '#e8b45a',
  location: '#5fb3a1',
  time: '#a78bfa',
  organization: '#6aa9e9',
  item: '#e88f8f',
  faction: '#d18ae8',
  event: '#f08a4b',
  other: '#8b8f93',
}

function EntityPanel({ novelId, entityId }: { novelId: string; entityId: string }) {
  const { data, loading, error } = useLoader(() => api.entity(novelId, entityId), [novelId, entityId])
  if (loading) return <div className="panel detail-panel"><Spinner /></div>
  if (error) return <div className="panel detail-panel"><div className="alert alert-error">{error}</div></div>
  if (!data) return null
  const e = data.entity as Record<string, any>
  const type = e.type || 'other'
  const first = e.first_chapter ?? e.firstChapter ?? 0
  const aliases: string[] = Array.isArray(e.aliases) ? e.aliases : []
  return (
    <div className="panel detail-panel">
      <div className="detail-head">
        <span className="type-pill" style={{ background: `${TYPE_COLOR[type] || TYPE_COLOR.other}22`, color: TYPE_COLOR[type] || TYPE_COLOR.other }}>
          {TYPE_LABEL[type] || type}
        </span>
        <h3>{e.name}</h3>
      </div>
      {aliases.length > 0 && <div className="detail-aliases">别名：{aliases.join('、')}</div>}
      <p className="detail-desc">{e.description || '暂无描述'}</p>
      {type === 'character' && e.appearance && (
        <div className="look-detail">
          <div className="look-detail-block">
            <div className="look-detail-title">小说原文样貌</div>
            {e.appearance.novel?.summary ? (
              <div>{e.appearance.novel.summary}</div>
            ) : (
              <div className="muted">小说中没有找到这个角色的外貌描写。</div>
            )}
            {Array.isArray(e.appearance.novel?.evidence) && e.appearance.novel.evidence.length > 0 && (
              <blockquote className="look-quote">
                {e.appearance.novel.evidence.map((line: string, i: number) => (
                  <div key={i}>“{line}”</div>
                ))}
              </blockquote>
            )}
          </div>
          {e.appearance.inferred?.summary && (
            <div className="look-detail-block">
              <div className="look-detail-title">按身份补全（非小说原文）</div>
              <div className="muted small">{e.appearance.inferred.note}</div>
              <div>{e.appearance.inferred.summary}</div>
            </div>
          )}
        </div>
      )}
      <div className="detail-meta">
        首次出现：第 {first || '?'} 章 · 重要度 {e.importance || 3}/5
      </div>
      <div className="detail-section-title">关联（{data.connections.length}）</div>
      {data.connections.length ? (
        <div className="conn-list">
          {data.connections.map((c, i) => (
            <div key={i} className="conn-item">
              <span className="conn-rel">{c.relation}</span>
              <span className="conn-name">{c.name}</span>
              {c.satisfaction_tag && Number(c.conflict_weight) >= 4 && (
                <span className={`chip ${Number(c.conflict_weight) >= 7 ? 'chip-hot' : ''}`}>
                  {c.satisfaction_tag}
                  {c.conflict_weight ? ` · ${c.conflict_weight}/10` : ''}
                </span>
              )}
              {c.description && <div className="conn-desc">{c.description}</div>}
            </div>
          ))}
        </div>
      ) : (
        <div className="muted small">暂未抽取出关联。</div>
      )}
    </div>
  )
}

export default function NovelDetail({ novelId, navigate }: { novelId: string } & NavProps) {
  const toast = useToast()
  const [tab, setTab] = useState<Tab>('overview')
  const [selectedEntityId, setSelectedEntityId] = useState('')
  const [selectedNode, setSelectedNode] = useState<GraphNode | null>(null)
  const [modal, setModal] = useState(false)
  const [quick, setQuick] = useState(false)
  const [chapterLimit, setChapterLimit] = useState('')
  const [searchQ, setSearchQ] = useState('')
  const [searching, setSearching] = useState(false)
  const [searchRes, setSearchRes] = useState<{ query: string; results: { chapter_index: number; chapter_title: string; text: string; score: number }[]; warning: string } | null>(null)
  const [chapterIndex, setChapterIndex] = useState(1)
  const [chapterContent, setChapterContent] = useState<{ title: string; content: string } | null>(null)

  const novelL = useLoader(() => api.novel(novelId), [novelId], 3000)
  const worldL = useLoader(() => api.world(novelId), [novelId], 5000)
  const graphL = useLoader(() => api.graph(novelId), [novelId], 9000)
  const jobsL = useLoader(() => api.jobs({ novel_id: novelId, limit: 3 }), [novelId], 2500)

  const novel = novelL.data
  const world = worldL.data
  const activeJob = jobsL.data?.find((j) => j.status === 'queued' || j.status === 'running')

  useEffect(() => {
    if (tab !== 'text' || !novel) return
    let alive = true
    api.chapter(novelId, chapterIndex)
      .then((c) => alive && setChapterContent({ title: c.title, content: c.content }))
      .catch((e) => toast(e?.message || '读取章节失败', 'error'))
    return () => {
      alive = false
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [tab, chapterIndex, novelId, novel?.id])

  const startIngest = async () => {
    try {
      const limit = chapterLimit.trim() ? Number(chapterLimit) : null
      await api.ingestNovel(novelId, { quick, chapter_limit: limit })
      toast('已开始抽取世界观', 'success')
      setModal(false)
      await novelL.reload()
    } catch (e: any) {
      toast(e?.message || '启动失败', 'error')
    }
  }

  const createProject = async () => {
    try {
      const p = await api.createProject({ novel_id: novelId, format: '竖屏', episodes_planned: 3, episode_duration: 120, auto_plan: true })
      navigate('studio', p.id)
    } catch (e: any) {
      toast(e?.message || '创建项目失败', 'error')
    }
  }

  const doSearch = async () => {
    if (!searchQ.trim()) return
    setSearching(true)
    try {
      const res = await api.search(novelId, searchQ.trim())
      setSearchRes(res)
    } catch (e: any) {
      toast(e?.message || '检索失败', 'error')
    } finally {
      setSearching(false)
    }
  }

  const grouped = world?.grouped || {}
  const characters = grouped.character || []
  const settingEntities = useMemo(() => SETTING_TYPES.filter((t) => (grouped[t] || []).length > 0), [grouped])

  const tabs: { key: Tab; label: string; count?: number }[] = [
    { key: 'overview', label: '概览' },
    { key: 'characters', label: '人物', count: characters.length },
    { key: 'setting', label: '设定', count: world?.entities.filter((e) => e.type !== 'character').length },
    { key: 'timeline', label: '事件时间线', count: world?.events.length },
    { key: 'graph', label: '关系图谱', count: graphL.data?.nodes.length },
    { key: 'search', label: '知识检索' },
    { key: 'text', label: '原文' },
  ]

  return (
    <div className="page">
      <div className="back-row">
        <button className="link-btn" onClick={() => navigate('novels')}>
          <ArrowLeft size={14} /> 返回书库
        </button>
      </div>
      <PageHead
        title={novel?.title || '小说详情'}
        subtitle={novel ? `${novel.author} · ${novel.chapter_count} 章 · ${novel.char_count.toLocaleString()} 字` : undefined}
        actions={
          <>
            <a
              className="btn"
              href={`/api/novels/${novelId}/download`}
              download
              title="下载小说 TXT（含标题、简介和全部章节）"
            >
              <Download size={15} /> 下载小说
            </a>
            <button className="btn" onClick={() => setModal(true)}>
              <RefreshCw size={15} /> 重建世界观
            </button>
            <button className="btn btn-primary" onClick={() => void createProject()}>
              <Clapperboard size={15} /> 开始改编
            </button>
          </>
        }
      />
      {novel?.status === 'failed' && <div className="alert alert-error">处理失败：{novel.error}</div>}
      {novel && novel.status !== 'ready' && novel.status !== 'failed' && (
        <div className="alert alert-info">
          正在构建世界观（向量化 + 知识抽取）… <Progress value={novel.progress} small />
        </div>
      )}
      {novel?.error && novel.status === 'ready' && <div className="alert alert-warn">{novel.error}</div>}
      {activeJob && (
        <div className="alert alert-info">
          <StatusBadge status={activeJob.status} /> {activeJob.message}
          <Progress value={activeJob.progress} small />
        </div>
      )}

      <div className="tabs">
        {tabs.map((t) => (
          <button key={t.key} className={`tab-btn ${tab === t.key ? 'active' : ''}`} onClick={() => setTab(t.key)}>
            {t.label}
            {t.count !== undefined && <span className="tab-count">{t.count}</span>}
          </button>
        ))}
      </div>

      {tab === 'overview' && (
        <div className="tab-body">
          <section className="panel">
            <h2>故事梗概</h2>
            <p className="prose">{novel?.synopsis || '暂无简介'}</p>
          </section>
          <div className="stat-grid compact">
            {[
              ['人物', characters.length, Users],
              ['地点', (grouped.location || []).length, MapPin],
              ['事件', world?.events.length || 0, Sparkles],
              ['关系/事实', world?.facts.length || 0, GitFork],
            ].map(([label, value, Icon]: any) => (
              <div key={label} className="stat-card tone-amber">
                <div className="stat-icon"><Icon size={17} /></div>
                <div>
                  <div className="stat-value">{value}</div>
                  <div className="stat-label">{label}</div>
                </div>
              </div>
            ))}
          </div>
          <section className="panel">
            <div className="panel-head">
              <h2>章节列表</h2>
              <button className="link-btn" onClick={() => setTab('text')}>
                阅读原文 →
              </button>
            </div>
            <div className="chapter-list">
              {(novel?.chapters || []).map((c) => (
                <button
                  key={c.id}
                  className="chapter-row"
                  onClick={() => {
                    setChapterIndex(c.index)
                    setTab('text')
                  }}
                >
                  <span className="chapter-no">第 {c.index} 章</span>
                  <span className="chapter-title">{c.title}</span>
                  <span className="muted small">{c.char_count} 字</span>
                </button>
              ))}
            </div>
          </section>
        </div>
      )}

      {tab === 'characters' && (
        <div className="entity-layout">
          <div className="entity-list">
            {!characters.length ? (
              <div className="empty-small">还没有人物。{novel?.status === 'ready' ? '点击右上角「重建世界观」抽取。' : '请等待世界观抽取完成。'}</div>
            ) : (
              characters.map((e: Entity) => (
                <button key={e.id} className={`entity-card ${selectedEntityId === e.id ? 'active' : ''}`} onClick={() => setSelectedEntityId(e.id)}>
                  <div className="entity-card-head">
                    <span className="entity-avatar">{e.name.slice(0, 1)}</span>
                    <div>
                      <div className="entity-name">{e.name}</div>
                      <div className="entity-sub">
                        首次出现 第 {e.first_chapter} 章 · 重要度 {'★'.repeat(Math.max(1, e.importance))}
                      </div>
                    </div>
                  </div>
                  {e.aliases?.length > 0 && <div className="entity-aliases">别名：{e.aliases.join('、')}</div>}
                  <div className="entity-desc">{e.description || '暂无描述'}</div>
                </button>
              ))
            )}
          </div>
          <div className="entity-side">
            {selectedEntityId ? (
              <EntityPanel novelId={novelId} entityId={selectedEntityId} />
            ) : (
              <div className="panel placeholder-panel">选择左侧人物查看详情与关联（家人、恋人、敌对、上下级等）。</div>
            )}
          </div>
        </div>
      )}

      {tab === 'setting' && (
        <div className="entity-layout">
          <div className="entity-list">
            {!settingEntities.length ? (
              <div className="empty-small">暂无地点、时间、组织、物品等设定。</div>
            ) : (
              settingEntities.map((type) => (
                <div key={type} className="setting-group">
                  <div className="setting-group-title">{TYPE_LABEL[type] || type}</div>
                  {grouped[type].map((e: Entity) => (
                    <button key={e.id} className={`entity-card compact ${selectedEntityId === e.id ? 'active' : ''}`} onClick={() => setSelectedEntityId(e.id)}>
                      <div className="entity-card-head">
                        <span className="type-pill" style={{ background: `${TYPE_COLOR[type]}22`, color: TYPE_COLOR[type] }}>
                          {TYPE_LABEL[type] || type}
                        </span>
                        <div className="entity-name">{e.name}</div>
                      </div>
                      <div className="entity-desc">{e.description || '暂无描述'}</div>
                    </button>
                  ))}
                </div>
              ))
            )}
          </div>
          <div className="entity-side">
            {selectedEntityId ? (
              <EntityPanel novelId={novelId} entityId={selectedEntityId} />
            ) : (
              <div className="panel placeholder-panel">选择左侧设定项查看描述与关联的事件、人物。</div>
            )}
          </div>
        </div>
      )}

      {tab === 'timeline' && (
        <div className="tab-body">
          {!world?.events?.length ? (
            <div className="empty-small">还没有事件。世界观抽取完成后会按章节顺序生成事件时间线。</div>
          ) : (
            <div className="timeline">
              {world.events.map((ev) => (
                <div key={ev.id} className="timeline-item">
                  <div className="timeline-dot" />
                  <div className={`panel timeline-card ${Number(ev.conflict_weight) >= 7 ? 'is-hot' : ''}`}>
                    <div className="timeline-head">
                      <span className="chip">第 {ev.chapter_index} 章</span>
                      <h3>{ev.title}</h3>
                      {ev.satisfaction_tag && (
                        <span className={`chip ${Number(ev.conflict_weight) >= 7 ? 'chip-hot' : ''}`}>
                          爽点：{ev.satisfaction_tag}
                        </span>
                      )}
                    </div>
                    <p>{ev.summary}</p>
                    <div className="meta-row">
                      {ev.conflict_weight && <span className="chip">冲突权重 {ev.conflict_weight}/10</span>}
                      {ev.location && <span className="chip">地点：{ev.location}</span>}
                      {ev.time_label && <span className="chip">时间：{ev.time_label}</span>}
                      {ev.participants?.length > 0 && <span className="chip">人物：{ev.participants.join('、')}</span>}
                    </div>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {tab === 'graph' && (
        <div className="graph-layout">
          <div className="panel graph-panel">
            <GraphView
              data={graphL.data || { nodes: [], edges: [] }}
              selectedId={selectedNode?.id}
              onSelect={(n) => setSelectedNode(n)}
              height={600}
            />
          </div>
          <div className="graph-side">
            {selectedNode ? (
              selectedNode.type === 'event' ? (
                <div className="panel detail-panel">
                  <div className="detail-head">
                    <span className="type-pill" style={{ background: `${TYPE_COLOR.event}22`, color: TYPE_COLOR.event }}>事件</span>
                    <h3>{selectedNode.name}</h3>
                  </div>
                  <p className="detail-desc">{selectedNode.description || '暂无描述'}</p>
                  <div className="meta-row">
                    <span className="chip">第 {selectedNode.chapter_index} 章</span>
                    {selectedNode.satisfaction_tag && (
                      <span className={`chip ${Number(selectedNode.conflict_weight) >= 7 ? 'chip-hot' : ''}`}>
                        爽点：{selectedNode.satisfaction_tag}
                      </span>
                    )}
                    {selectedNode.conflict_weight && (
                      <span className="chip">冲突权重 {selectedNode.conflict_weight}/10</span>
                    )}
                    {selectedNode.location && <span className="chip">地点：{selectedNode.location}</span>}
                    {selectedNode.time_label && <span className="chip">时间：{selectedNode.time_label}</span>}
                  </div>
                </div>
              ) : (
                <EntityPanel novelId={novelId} entityId={selectedNode.id} />
              )
            ) : (
              <div className="panel placeholder-panel">
                这是这本书的“世界网络”：人物、地点、时间与事件相互连接。点击任意节点查看描述与关联关系。
              </div>
            )}
          </div>
        </div>
      )}

      {tab === 'search' && (
        <div className="tab-body">
          <div className="search-row">
            <input
              className="input"
              value={searchQ}
              onChange={(e) => setSearchQ(e.target.value)}
              onKeyDown={(e) => e.key === 'Enter' && void doSearch()}
              placeholder="语义检索原文，例如：主角为什么黑化？他第一次见到她是什么时候？"
            />
            <button className="btn btn-primary" onClick={() => void doSearch()} disabled={searching}>
              {searching ? <Spinner size={14} /> : <Search size={15} />} 搜索
            </button>
          </div>
          {searchRes?.warning && <div className="alert alert-warn">{searchRes.warning}</div>}
          {searchRes && (
            <div className="search-results">
              {searchRes.results.length === 0 ? (
                <div className="empty-small">暂无结果。确认向量库与 bge-m3 已就绪，可先重建世界观以完成向量化。</div>
              ) : (
                searchRes.results.map((r, i) => (
                  <div key={i} className="panel search-result">
                    <div className="search-result-head">
                      <span className="chip">第 {r.chapter_index} 章 · {r.chapter_title}</span>
                      <span className="muted small">相似度 {r.score.toFixed(3)}</span>
                    </div>
                    <p>{r.text}</p>
                  </div>
                ))
              )}
            </div>
          )}
        </div>
      )}

      {tab === 'text' && (
        <div className="tab-body">
          <div className="panel">
            <div className="panel-head">
              <h2>{chapterContent?.title || '原文'}</h2>
              <select
                className="input select-sm"
                value={chapterIndex}
                onChange={(e) => setChapterIndex(Number(e.target.value))}
              >
                {(novel?.chapters || []).map((c) => (
                  <option key={c.id} value={c.index}>
                    第 {c.index} 章 {c.title}
                  </option>
                ))}
              </select>
            </div>
            <pre className="chapter-text">{chapterContent?.content || '加载中…'}</pre>
          </div>
        </div>
      )}

      {modal && (
        <Modal
          title="重建世界观"
          onClose={() => setModal(false)}
          footer={
            <>
              <button className="btn" onClick={() => setModal(false)}>取消</button>
              <button className="btn btn-primary" onClick={() => void startIngest()}>开始抽取</button>
            </>
          }
        >
          <div className="form-grid">
            <label className="check-line">
              <input type="checkbox" checked={quick} onChange={(e) => setQuick(e.target.checked)} />
              <span>快速模式：只抽取前 3 章（试跑用；完整抽取会处理所有章节，长文本耗时较长）</span>
            </label>
            <Field label="只抽取前 N 章（留空 = 全部）">
              <input className="input" type="number" min={1} value={chapterLimit} onChange={(e) => setChapterLimit(e.target.value)} />
            </Field>
            <div className="hint-line">
              <FileText size={13} /> 重建会清空本书原有图谱实体与事件，并根据原文重新抽取；向量索引也会重新写入。
            </div>
          </div>
        </Modal>
      )}
    </div>
  )
}
