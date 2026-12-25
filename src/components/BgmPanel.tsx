import { Music2, Save, Trash2 } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { api, type BgmLibrary, type Episode } from '../api'
import { useToast } from '../ui'

/**
 * 成片背景音乐：从本地短剧 BGM 库选曲、试听、保存到当前集。
 * 保存后点「仅后期合成 / 一键制作」时，assemble_episode 会把 BGM 按音量混入成片。
 */
export default function BgmPanel({
  projectId,
  episode,
  onSaved,
}: {
  projectId: string
  episode: Episode
  onSaved: () => void
}) {
  const toast = useToast()
  const [library, setLibrary] = useState<BgmLibrary | null>(null)
  const [error, setError] = useState('')
  const [category, setCategory] = useState('全部')
  const [trackId, setTrackId] = useState(episode.bgm_track_id || '')
  const [volume, setVolume] = useState(Number(episode.bgm_volume ?? 0.18))
  const [saving, setSaving] = useState(false)

  useEffect(() => {
    let alive = true
    api.bgm()
      .then((data) => {
        if (alive) setLibrary(data)
      })
      .catch((e: any) => {
        if (alive) setError(e?.message || '背景音乐库加载失败')
      })
    return () => {
      alive = false
    }
  }, [])

  useEffect(() => {
    setTrackId(episode.bgm_track_id || '')
    setVolume(Number(episode.bgm_volume ?? 0.18))
    if (episode.bgm_track_id && library) {
      const t = library.tracks.find((x) => x.id === episode.bgm_track_id)
      if (t) setCategory(t.category || '全部')
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [episode.id, episode.bgm_track_id, episode.bgm_volume, library])

  const tracks = useMemo(
    () => (library?.tracks || []).filter((t) => category === '全部' || t.category === category),
    [library, category],
  )
  const selected = useMemo(
    () => (library?.tracks || []).find((t) => t.id === trackId) || null,
    [library, trackId],
  )
  const applied = episode.bgm_track_id && episode.bgm_track_id === trackId
  const fmt = (sec: number) => `${Math.floor(sec / 60)}:${String(Math.round(sec % 60)).padStart(2, '0')}`

  const changeCategory = (next: string) => {
    setCategory(next)
    const list = (library?.tracks || []).filter((t) => next === '全部' || t.category === next)
    if (trackId && !list.some((t) => t.id === trackId)) setTrackId(list[0]?.id || '')
  }

  const save = async (clear = false) => {
    if (!clear && !trackId) {
      toast('请先选择一首背景音乐', 'error')
      return
    }
    setSaving(true)
    try {
      await api.setEpisodeBgm(projectId, episode.number, {
        track_id: clear ? null : trackId,
        volume,
      })
      toast(clear ? '已清除背景音乐' : '背景音乐已保存；点「仅后期合成 / 一键制作」后混入成片', 'success')
      onSaved()
    } catch (e: any) {
      toast(e?.message || '保存背景音乐失败', 'error')
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="panel bgm-panel">
      <div className="panel-head">
        <h2>
          <Music2 size={17} /> 短剧背景音乐库
        </h2>
        <div className="row-gap">
          {episode.bgm_track_id && <span className="chip chip-ok">当前已选：{episode.bgm_track?.title || episode.bgm_track_id}</span>}
          <span className="chip">{library?.count || library?.tracks.length || 0} 首 · {library?.categories?.length || 0} 类</span>
        </div>
      </div>
      <p className="muted small">
        按「高燃逆袭 / 压迫暗黑 / 国风古风 / 伤感宿命 / 动感律动 / 轻松搞笑」分类选曲，可试听。
        保存后会在「仅后期合成 / 一键制作」时按音量混入成片；视频生成本身仍不带配乐。
      </p>
      {error && <div className="alert alert-error">{error}</div>}
      {library?.source?.note && (
        <div className="bgm-source">
          来源：Bilibili {library.source.bvid} · {library.source.owner}。{library.source.note}
        </div>
      )}
      <div className="bgm-controls">
        <label className="field">
          <span className="field-label">分类</span>
          <select className="input" value={category} onChange={(e) => changeCategory(e.target.value)}>
            <option value="全部">全部（{library?.tracks.length || 0}）</option>
            {(library?.categories || []).map((c) => (
              <option key={c} value={c}>{c}</option>
            ))}
          </select>
        </label>
        <label className="field bgm-track-field">
          <span className="field-label">曲目</span>
          <select
            className="input"
            value={trackId}
            onChange={(e) => {
              setTrackId(e.target.value)
              const t = (library?.tracks || []).find((x) => x.id === e.target.value)
              if (t && t.category) setCategory(t.category)
            }}
          >
            {!tracks.length && <option value="">该分类暂无曲目</option>}
            {tracks.map((t) => (
              <option key={t.id} value={t.id}>
                {t.title}（{fmt(t.duration)}）
              </option>
            ))}
          </select>
        </label>
        <div className="bgm-volume-field">
          <span className="field-label">混音音量 <b>{Math.round(volume * 100)}%</b></span>
          <input
            type="range"
            min={0}
            max={0.6}
            step={0.01}
            value={volume}
            onChange={(e) => setVolume(Number(e.target.value))}
            aria-label="背景音乐音量"
          />
          <span className="muted small">建议 12%–22%；对白密集时宁低勿高，避免盖住人声。</span>
        </div>
      </div>
      {selected && (
        <div className="bgm-preview">
          <div className="bgm-preview-meta">
            <strong>{selected.title}</strong>
            <span className="muted small">{selected.category} · {fmt(selected.duration)} · {selected.id}</span>
          </div>
          <audio key={selected.id} controls preload="none" src={selected.url} />
        </div>
      )}
      <div className="row-gap bgm-actions">
        <button type="button" className="btn btn-primary" onClick={() => void save(false)} disabled={saving || !trackId}>
          <Save size={14} /> {saving ? '保存中…' : applied ? '保存背景音乐' : '应用背景音乐'}
        </button>
        <button type="button" className="btn" onClick={() => void save(true)} disabled={saving || !episode.bgm_track_id}>
          <Trash2 size={14} /> 清除本集 BGM
        </button>
        <span className="muted small">
          {episode.bgm_track_id
            ? '已保存；若尚未合成，请点「仅后期合成」让 BGM 生效。'
            : '未选择 BGM；成片保持只有对白与环境声。'}
        </span>
      </div>
    </div>
  )
}
