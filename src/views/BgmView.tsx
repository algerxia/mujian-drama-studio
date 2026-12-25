import { Download, Music2, Play, Search } from 'lucide-react'
import { useEffect, useMemo, useRef, useState } from 'react'
import { api, type BgmLibrary, type BgmTrack } from '../api'
import type { NavProps } from '../App'
import { PageHead, Spinner } from '../ui'

const fmt = (sec: number) => `${Math.floor(sec / 60)}:${String(Math.round(sec % 60)).padStart(2, '0')}`

export default function BgmView({ navigate }: NavProps) {
  const [library, setLibrary] = useState<BgmLibrary | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [category, setCategory] = useState('全部')
  const [q, setQ] = useState('')
  const [selected, setSelected] = useState<BgmTrack | null>(null)
  const [playTick, setPlayTick] = useState(0)
  const pendingPlay = useRef(false)
  const audioRef = useRef<HTMLAudioElement | null>(null)

  // 双击曲目：选中并自动从头播放；单击只选中，由底部播放器手动播。
  useEffect(() => {
    if (!playTick || !pendingPlay.current) return
    pendingPlay.current = false
    const el = audioRef.current
    if (!el) return
    try {
      el.currentTime = 0
      void el.play().catch(() => {
        /* 浏览器阻止自动播放时，用户仍可点底部播放器 */
      })
    } catch {
      /* 忽略 */
    }
  }, [playTick])

  useEffect(() => {
    let alive = true
    api.bgm()
      .then((data) => {
        if (!alive) return
        setLibrary(data)
        setSelected(data.tracks[0] || null)
      })
      .catch((e: any) => alive && setError(e?.message || '背景音乐库加载失败'))
      .finally(() => alive && setLoading(false))
    return () => {
      alive = false
    }
  }, [])

  const tracks = useMemo(() => {
    const kw = q.trim().toLowerCase()
    return (library?.tracks || []).filter((t) => {
      if (category !== '全部' && t.category !== category) return false
      if (kw && !`${t.title} ${t.category}`.toLowerCase().includes(kw)) return false
      return true
    })
  }, [library, category, q])

  return (
    <div className="page bgm-page">
      <PageHead
        title="背景音乐"
        subtitle={library ? `${library.count || library.tracks.length} 首短剧 BGM · ${library.categories.length} 个情绪分类 · 本地试听库` : '短剧背景音乐库'}
        actions={
          <button className="btn" onClick={() => navigate('projects')}>
            <Music2 size={15} /> 去项目里选曲
          </button>
        }
      />

      {loading && (
        <div className="empty-small">
          <Spinner /> 加载背景音乐库…
        </div>
      )}
      {error && <div className="alert alert-error">{error}</div>}

      {library && (
        <>
          <div className="panel bgm-hero">
            <div>
              <h2>
                <Music2 size={18} /> 短剧背景音乐库
              </h2>
              <p className="muted small">
                按高燃逆袭 / 压迫暗黑 / 国风古风 / 伤感宿命 / 动感律动 / 轻松搞笑分类；<strong>单击选中，双击曲目直接播放</strong>，也可用底部播放器试听。
                实际选曲入口在「项目 → 成片制作 → 短剧背景音乐库」，保存后合成成片时按音量混入。
              </p>
            </div>
            <div className="row-gap">
              <span className="chip">{library.count || library.tracks.length} 首</span>
              <span className="chip">{library.categories.length} 类</span>
            </div>
          </div>

          {library.source?.note && (
            <div className="bgm-source">
              来源：Bilibili {library.source.bvid} · {library.source.owner}。{library.source.note}
            </div>
          )}

          <div className="panel bgm-browser">
            <div className="bgm-browser-bar">
              <div className="bgm-cats">
                <button
                  type="button"
                  className={`tab-btn ${category === '全部' ? 'active' : ''}`}
                  onClick={() => setCategory('全部')}
                >
                  全部 <span className="tab-count">{library.tracks.length}</span>
                </button>
                {library.categories.map((c) => (
                  <button
                    key={c}
                    type="button"
                    className={`tab-btn ${category === c ? 'active' : ''}`}
                    onClick={() => setCategory(c)}
                  >
                    {c}
                    <span className="tab-count">{library.tracks.filter((t) => t.category === c).length}</span>
                  </button>
                ))}
              </div>
              <label className="bgm-search">
                <Search size={14} />
                <input
                  className="input input-sm"
                  value={q}
                  onChange={(e) => setQ(e.target.value)}
                  placeholder="搜索曲名 / 分类"
                />
              </label>
            </div>

            <div className="bgm-list">
              {tracks.map((t) => (
                <button
                  key={t.id}
                  type="button"
                  className={`bgm-row ${selected?.id === t.id ? 'active' : ''}`}
                  onClick={() => {
                    pendingPlay.current = false
                    setSelected(t)
                  }}
                  onDoubleClick={(e) => {
                    e.preventDefault()
                    pendingPlay.current = true
                    setSelected(t)
                    setPlayTick((n) => n + 1)
                  }}
                  title="单击选中，双击播放"
                >
                  <span className="bgm-row-play">
                    {selected?.id === t.id ? <Play size={14} fill="currentColor" /> : <Music2 size={14} />}
                  </span>
                  <span className="bgm-row-main">
                    <strong>{t.title}</strong>
                    <small>{t.category} · {fmt(t.duration)} · {t.id}</small>
                  </span>
                  <a
                    className="icon-btn"
                    href={t.url}
                    download
                    onClick={(e) => e.stopPropagation()}
                    onDoubleClick={(e) => e.stopPropagation()}
                    aria-label={`下载 ${t.title}`}
                    title="下载音频"
                  >
                    <Download size={14} />
                  </a>
                </button>
              ))}
              {!tracks.length && <div className="empty-small">没有匹配的曲目。</div>}
            </div>
          </div>

          {selected && (
            <div className="panel bgm-player-fixed">
              <div className="bgm-player-info">
                <Music2 size={16} />
                <div>
                  <strong>{selected.title}</strong>
                  <div className="muted small">{selected.category} · {fmt(selected.duration)} · {selected.id}</div>
                </div>
              </div>
              <audio key={selected.id} ref={audioRef} controls preload="none" src={selected.url} />
              <a className="btn btn-sm" href={selected.url} download>
                <Download size={14} /> 下载
              </a>
            </div>
          )}
        </>
      )}
    </div>
  )
}
