import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import {
  BookOpen,
  CheckCircle2,
  Circle,
  Clapperboard,
  Copy,
  Download,
  FileText,
  Film,
  GripVertical,
  Image as ImageIcon,
  Layers,
  Maximize2,
  Minus,
  Play,
  Plus,
  RotateCcw,
  Video,
  Wand2,
  X,
} from 'lucide-react'
import { api, type Episode, type Scene, type Shot, type VideoGeneration } from '../api'
import { Spinner, useToast } from '../ui'

type CanvasTab = 'script' | 'assets' | 'prompts' | 'storyboard' | 'render' | 'world'

interface Props {
  projectId: string
  ep: Episode
  assetStats?: {
    total: number
    ready: number
    pending: number
    character: number
    location: number
    prop: number
  }
  worldStats?: {
    characters: number
    locations: number
    events: number
    facts: number
  }
  generationLogs?: VideoGeneration[]
  busy?: boolean
  onRefresh: () => void
  onOpenTab: (tab: CanvasTab) => void
}

type NodeKind = 'world' | 'script' | 'assets' | 'prompts' | 'shot' | 'final'

interface NodeRect {
  id: string
  kind: NodeKind
  x: number
  y: number
  w: number
  h: number
  shot?: Shot
  scene?: Scene
}

interface Point {
  x: number
  y: number
}

const SHOT_W = 310
const SHOT_H = 196
const SCRIPT_W = 280
const SCRIPT_H = 142
const ASSETS_W = 280
const ASSETS_H = 164
const WORLD_W = 280
const WORLD_H = 136
const PROMPTS_W = 300
const PROMPTS_H = 168
const FINAL_W = 290
const FINAL_H = 200
const SHOT_X = 760
const SHOT_Y = 28
const SHOT_DX = 350
const SHOT_DY = 224
const FINAL_X = 1490
const FINAL_Y = 228
const CANVAS_W = 1840
const CANVAS_H = 760

function buildPositions(shots: Shot[]): Record<string, Point> {
  const out: Record<string, Point> = {
    world: { x: 20, y: 18 },
    script: { x: 20, y: 198 },
    assets: { x: 20, y: 440 },
    prompts: { x: 400, y: 110 },
    final: { x: FINAL_X, y: FINAL_Y },
  }
  shots.forEach((shot, index) => {
    out[`shot:${shot.id}`] = {
      x: SHOT_X + (index % 2) * SHOT_DX,
      y: SHOT_Y + Math.floor(index / 2) * SHOT_DY,
    }
  })
  return out
}

function lineCount(shot: Shot): number {
  return (shot.dialogue || '').split('\n').filter((line) => line.trim()).length
}

function stageState(url: string | undefined): boolean {
  return !!url
}

function nodeSize(kind: NodeKind): { w: number; h: number } {
  if (kind === 'world') return { w: WORLD_W, h: WORLD_H }
  if (kind === 'script') return { w: SCRIPT_W, h: SCRIPT_H }
  if (kind === 'assets') return { w: ASSETS_W, h: ASSETS_H }
  if (kind === 'prompts') return { w: PROMPTS_W, h: PROMPTS_H }
  if (kind === 'final') return { w: FINAL_W, h: FINAL_H }
  return { w: SHOT_W, h: SHOT_H }
}

function edgePath(from: NodeRect, to: NodeRect): string {
  // 同一列节点（如 世界观 → 剧本）用竖向连线，避免从左右两侧绕一个大圈。
  if (Math.abs(from.x - to.x) < 70) {
    const x1 = from.x + from.w / 2
    const y1 = from.y + from.h
    const x2 = to.x + to.w / 2
    const y2 = to.y
    const dy = Math.max(28, (y2 - y1) * 0.45)
    return `M ${x1} ${y1} C ${x1} ${y1 + dy}, ${x2} ${y2 - dy}, ${x2} ${y2}`
  }
  const x1 = from.x + from.w
  const y1 = from.y + from.h / 2
  const x2 = to.x
  const y2 = to.y + to.h / 2
  const dx = Math.max(66, Math.abs(x2 - x1) * 0.42)
  return `M ${x1} ${y1} C ${x1 + dx} ${y1}, ${x2 - dx} ${y2}, ${x2} ${y2}`
}

function StageThumb({
  label,
  url,
  ready,
  video,
  poster,
  onClick,
}: {
  label: string
  url?: string
  ready: boolean
  video?: boolean
  poster?: string
  onClick?: () => void
}) {
  return (
    <button
      type="button"
      className={`cn-stage ${ready ? 'ready' : 'pending'}`}
      onClick={(e) => {
        if (onClick) {
          e.stopPropagation()
          onClick()
        }
      }}
      title={ready ? `查看${label}` : `${label}待生成`}
    >
      <span className="cn-stage-media">
        {ready && url ? (
          video ? (
            <video src={url} muted playsInline preload="metadata" poster={poster} />
          ) : (
            <img src={url} alt={label} loading="lazy" />
          )
        ) : (
          <span className="cn-stage-empty">
            {video ? <Video size={16} /> : <ImageIcon size={16} />}
          </span>
        )}
        {video && ready && (
          <span className="cn-stage-play">
            <Play size={11} fill="currentColor" />
          </span>
        )}
      </span>
      <span className="cn-stage-label">
        {ready ? <CheckCircle2 size={11} /> : <Circle size={11} />}
        {label}
      </span>
    </button>
  )
}

export default function ProductionCanvas({
  projectId,
  ep,
  assetStats,
  worldStats,
  generationLogs,
  busy,
  onRefresh,
  onOpenTab,
}: Props) {
  const toast = useToast()
  const viewportRef = useRef<HTMLDivElement>(null)
  const [view, setView] = useState({ x: 0, y: 0, k: 0.72 })
  const [selected, setSelected] = useState<string | null>(null)
  const [acting, setActing] = useState<string | null>(null)
  const panRef = useRef<{ sx: number; sy: number; ox: number; oy: number } | null>(null)
  const nodeDragRef = useRef<{ id: string; sx: number; sy: number; ox: number; oy: number } | null>(null)

  const shots = useMemo(
    () => (ep.scenes || []).flatMap((scene) => (scene.shots || []).map((shot) => ({ shot, scene }))),
    [ep.scenes],
  )
  const promptGroups = ep.cinematic_prompts || []
  const promptShotCount = promptGroups.reduce(
    (n, group) => n + (Array.isArray(group.shot_numbers) ? group.shot_numbers.length : 0),
    0,
  )
  const layoutKey = useMemo(() => `${ep.id}:${shots.map((item) => item.shot.id).join('|')}`, [ep.id, shots])
  const basePositions = useMemo(() => buildPositions(shots.map((item) => item.shot)), [layoutKey]) // eslint-disable-line react-hooks/exhaustive-deps
  const [positions, setPositions] = useState<Record<string, Point>>(basePositions)

  useEffect(() => {
    setPositions(basePositions)
    setSelected(null)
  }, [layoutKey, basePositions])

  const nodes = useMemo<NodeRect[]>(() => {
    const list: NodeRect[] = [
      { id: 'world', kind: 'world', x: positions.world?.x ?? 20, y: positions.world?.y ?? 18, ...nodeSize('world') },
      { id: 'script', kind: 'script', x: positions.script?.x ?? 20, y: positions.script?.y ?? 198, ...nodeSize('script') },
      { id: 'assets', kind: 'assets', x: positions.assets?.x ?? 20, y: positions.assets?.y ?? 440, ...nodeSize('assets') },
      { id: 'prompts', kind: 'prompts', x: positions.prompts?.x ?? 400, y: positions.prompts?.y ?? 110, ...nodeSize('prompts') },
      { id: 'final', kind: 'final', x: positions.final?.x ?? FINAL_X, y: positions.final?.y ?? FINAL_Y, ...nodeSize('final') },
    ]
    shots.forEach(({ shot, scene }) => {
      const p = positions[`shot:${shot.id}`]
      if (!p) return
      list.push({ id: `shot:${shot.id}`, kind: 'shot', x: p.x, y: p.y, ...nodeSize('shot'), shot, scene })
    })
    return list
  }, [positions, shots])

  const nodeById = useMemo(() => new Map(nodes.map((node) => [node.id, node])), [nodes])
  const selectedNode = selected ? nodeById.get(selected) : undefined
  const selectedShot = selectedNode?.shot
  const selectedGeneration = selectedShot
    ? (generationLogs || []).find((item) => item.shot_id === selectedShot.id)
    : undefined

  const edges = useMemo(() => {
    const out: { key: string; d: string; done: boolean; kind: string }[] = []
    const world = nodeById.get('world')
    const script = nodeById.get('script')
    const assets = nodeById.get('assets')
    const prompts = nodeById.get('prompts')
    const final = nodeById.get('final')
    if (world && script) {
      out.push({ key: 'world-script', d: edgePath(world, script), done: ep.scenes.length > 0, kind: 'world' })
    }
    if (script && prompts) {
      out.push({ key: 'script-prompts', d: edgePath(script, prompts), done: promptGroups.length > 0, kind: 'script' })
    }
    if (script && assets) {
      out.push({ key: 'script-assets', d: edgePath(script, assets), done: (assetStats?.total || 0) > 0, kind: 'assets' })
    }
    shots.forEach(({ shot }) => {
      const target = nodeById.get(`shot:${shot.id}`)
      if (!target) return
      if (prompts) {
        out.push({
          key: `prompts-${shot.id}`,
          d: edgePath(prompts, target),
          done: stageState(shot.image_url) && promptGroups.length > 0,
          kind: 'prompts',
        })
      }
      if (assets) {
        out.push({ key: `assets-${shot.id}`, d: edgePath(assets, target), done: stageState(shot.image_url), kind: 'assets' })
      }
      if (final) {
        out.push({ key: `video-${shot.id}`, d: edgePath(target, final), done: stageState(shot.video_url) && !!ep.final_url, kind: 'video' })
      }
    })
    return out
  }, [nodeById, shots, ep.final_url, ep.scenes.length, promptGroups.length, assetStats?.total])

  const fitView = useCallback(() => {
    const el = viewportRef.current
    if (!el) return
    const minX = 20
    const minY = 0
    const maxX = 1800
    const maxY = 690
    const contentW = maxX - minX
    const contentH = maxY - minY
    const k = Math.min((el.clientWidth - 32) / contentW, (el.clientHeight - 32) / contentH, 1.05)
    const nextK = Math.max(0.42, k)
    setView({
      k: nextK,
      x: (el.clientWidth - contentW * nextK) / 2 - minX * nextK,
      y: (el.clientHeight - contentH * nextK) / 2 - minY * nextK,
    })
  }, [])

  useEffect(() => {
    const id = requestAnimationFrame(() => fitView())
    return () => cancelAnimationFrame(id)
  }, [layoutKey, fitView])

  useEffect(() => {
    const el = viewportRef.current
    if (!el) return
    const onWheel = (e: WheelEvent) => {
      if ((e.target as Element | null)?.closest?.('.canvas-inspector, .canvas-toolbar')) return
      e.preventDefault()
      const rect = el.getBoundingClientRect()
      const sx = e.clientX - rect.left
      const sy = e.clientY - rect.top
      setView((v) => {
        const nextK = Math.min(2.2, Math.max(0.32, v.k * (e.deltaY < 0 ? 1.08 : 0.92)))
        return {
          k: nextK,
          x: sx - (sx - v.x) * (nextK / v.k),
          y: sy - (sy - v.y) * (nextK / v.k),
        }
      })
    }
    el.addEventListener('wheel', onWheel, { passive: false })
    return () => el.removeEventListener('wheel', onWheel)
  }, [])

  const zoomBy = (factor: number) => {
    const el = viewportRef.current
    if (!el) return
    const sx = el.clientWidth / 2
    const sy = el.clientHeight / 2
    setView((v) => {
      const nextK = Math.min(2.2, Math.max(0.32, v.k * factor))
      return {
        k: nextK,
        x: sx - (sx - v.x) * (nextK / v.k),
        y: sy - (sy - v.y) * (nextK / v.k),
      }
    })
  }

  const resetLayout = () => {
    setPositions(basePositions)
    requestAnimationFrame(() => fitView())
  }

  const onViewportPointerDown = (e: React.PointerEvent<HTMLDivElement>) => {
    const target = e.target as Element | null
    if (target?.closest?.('.canvas-node, .canvas-inspector, .canvas-toolbar, button, a, input, pre')) return
    panRef.current = { sx: e.clientX, sy: e.clientY, ox: view.x, oy: view.y }
    e.currentTarget.setPointerCapture(e.pointerId)
  }

  const onViewportPointerMove = (e: React.PointerEvent<HTMLDivElement>) => {
    const pan = panRef.current
    if (!pan) return
    setView((v) => ({ ...v, x: pan.ox + (e.clientX - pan.sx), y: pan.oy + (e.clientY - pan.sy) }))
  }

  const endPan = () => {
    panRef.current = null
  }

  const onNodeHeaderDown = (e: React.PointerEvent<HTMLDivElement>, node: NodeRect) => {
    if (e.button !== 0) return
    e.stopPropagation()
    setSelected(node.id)
    const p = positions[node.id]
    if (!p) return
    nodeDragRef.current = { id: node.id, sx: e.clientX, sy: e.clientY, ox: p.x, oy: p.y }
    e.currentTarget.setPointerCapture(e.pointerId)
  }

  const onNodeHeaderMove = (e: React.PointerEvent<HTMLDivElement>) => {
    const drag = nodeDragRef.current
    if (!drag) return
    e.stopPropagation()
    setPositions((prev) => ({
      ...prev,
      [drag.id]: {
        x: drag.ox + (e.clientX - drag.sx) / view.k,
        y: drag.oy + (e.clientY - drag.sy) / view.k,
      },
    }))
  }

  const endNodeDrag = () => {
    nodeDragRef.current = null
  }

  const runShotAction = async (shot: Shot, action: 'first' | 'end' | 'video') => {
    if (busy) return
    setActing(`${shot.id}:${action}`)
    try {
      if (action === 'first') {
        await api.shotAction(shot.id, 'image')
        toast(`镜头 ${shot.no} 已加入首帧生成队列`, 'success')
      } else if (action === 'end') {
        await api.shotEndFrame(shot.id)
        toast(`镜头 ${shot.no} 已加入尾帧生成队列`, 'success')
      } else {
        await api.shotAction(shot.id, 'video')
        toast(`镜头 ${shot.no} 已加入视频生成队列（首帧+尾帧）`, 'success')
      }
      onRefresh()
    } catch (e: any) {
      toast(e?.message || '启动失败', 'error')
    } finally {
      setActing(null)
    }
  }

  const assemble = async () => {
    if (busy) return
    setActing('assemble')
    try {
      await api.assemble(projectId, ep.number)
      toast('已加入后期合成队列', 'success')
      onRefresh()
    } catch (e: any) {
      toast(e?.message || '合成启动失败', 'error')
    } finally {
      setActing(null)
    }
  }

  const copyText = async (text: string, label: string) => {
    try {
      await navigator.clipboard.writeText(text || '')
      toast(`${label}已复制`, 'success')
    } catch {
      toast('复制失败，请手动选择文本', 'error')
    }
  }

  const stats = assetStats || { total: 0, ready: 0, pending: 0, character: 0, location: 0, prop: 0 }
  const totalLines = shots.reduce((n, item) => n + lineCount(item.shot), 0)
  const shotDone = (shot: Shot) => [shot.image_url, shot.end_image_url, shot.video_url].filter(Boolean).length
  const finalReady = !!ep.final_url

  const renderStage = (node: NodeRect) => {
    if (node.kind === 'shot' && node.shot) {
      return (
        <div className="cn-stage-row">
          <StageThumb label="首帧" url={node.shot.image_url} ready={!!node.shot.image_url} />
          <StageThumb label="尾帧" url={node.shot.end_image_url} ready={!!node.shot.end_image_url} />
          <StageThumb
            label="视频"
            url={node.shot.video_url}
            ready={!!node.shot.video_url}
            video
            poster={node.shot.image_url}
          />
        </div>
      )
    }
    if (node.kind === 'world') {
      const ws = worldStats || { characters: 0, locations: 0, events: 0, facts: 0 }
      return (
        <div className="cn-asset-body">
          <div className="cn-asset-stats">
            <div><b>{ws.characters}</b><span>人物</span></div>
            <div><b>{ws.locations}</b><span>地点</span></div>
            <div><b>{ws.events}</b><span>事件</span></div>
          </div>
          <div className="cn-asset-progress">
            <span>知识图谱 · {ws.facts} 条关系事实</span>
          </div>
        </div>
      )
    }
    if (node.kind === 'script') {
      return (
        <div className="cn-source-body">
          <strong>{ep.title || '本集剧本'}</strong>
          <p>{ep.scenes.length} 场 · {shots.length} 镜 · {totalLines} 句台词</p>
          <div className="cn-mini-chips">
            <span>场次 {ep.scenes.length}</span>
            <span>镜头 {shots.length}</span>
            {ep.cinematic_review?.overall_score != null && (
              <span>提示词 {ep.cinematic_review.overall_score}/10</span>
            )}
          </div>
        </div>
      )
    }
    if (node.kind === 'prompts') {
      return (
        <div className="cn-source-body">
          <strong>{promptGroups.length} 场 · {promptShotCount} 镜</strong>
          <p>导演级镜头提示词 · 五段式正文与首尾帧构图</p>
          <div className="cn-mini-chips">
            <span>完整提示词 {promptGroups.length} 组</span>
            {ep.cinematic_review?.overall_score != null && (
              <span>审查 {ep.cinematic_review.overall_score}/10</span>
            )}
            {!promptGroups.length && <span>待生成</span>}
          </div>
        </div>
      )
    }
    if (node.kind === 'assets') {
      return (
        <div className="cn-asset-body">
          <div className="cn-asset-stats">
            <div><b>{stats.character}</b><span>角色</span></div>
            <div><b>{stats.location}</b><span>场景</span></div>
            <div><b>{stats.prop}</b><span>道具</span></div>
          </div>
          <div className="cn-asset-progress">
            <span>{stats.ready}/{stats.total} 已生成</span>
            <span className="cn-progress-track"><i style={{ width: `${stats.total ? Math.round((stats.ready / stats.total) * 100) : 0}%` }} /></span>
          </div>
        </div>
      )
    }
    return (
      <div className="cn-final-body">
        {ep.final_url ? (
          <video src={ep.final_url} muted playsInline preload="metadata" poster={shots[0]?.shot.image_url} />
        ) : (
          <span className="cn-final-empty"><Film size={20} /><span>尚未合成成片</span></span>
        )}
        <div className="cn-mini-chips">
          <span>{String(ep.final_meta?.duration ?? '—')}s</span>
          <span>{String(ep.final_meta?.shots ?? shots.length)} 镜</span>
          {ep.final_meta?.subtitles_burned ? <span>字幕已烧录</span> : null}
        </div>
      </div>
    )
  }

  const renderNode = (node: NodeRect) => {
    const isSelected = selected === node.id
    if (node.kind === 'shot' && node.shot) {
      const done = shotDone(node.shot)
      return (
        <div
          key={node.id}
          className={`canvas-node canvas-node-shot ${isSelected ? 'selected' : ''} ${done === 3 ? 'complete' : ''}`}
          style={{ left: node.x, top: node.y, width: node.w, height: node.h }}
          onClick={() => setSelected(node.id)}
        >
          <div
            className="cn-head"
            onPointerDown={(e) => onNodeHeaderDown(e, node)}
            onPointerMove={onNodeHeaderMove}
            onPointerUp={endNodeDrag}
            onPointerCancel={endNodeDrag}
          >
            <GripVertical size={13} className="cn-grip" />
            <span className="cn-title">镜头 {String(node.shot.no).padStart(2, '0')}</span>
            <span className="cn-sub">{node.shot.duration}s</span>
            <span className={`cn-count ${done === 3 ? 'ok' : ''}`}>{done}/3</span>
          </div>
          {renderStage(node)}
          <div className="cn-foot">
            <span>{node.scene ? `${node.scene.no} · ${node.scene.location}` : '未归属场景'}</span>
            <span>{lineCount(node.shot)} 句</span>
          </div>
        </div>
      )
    }
    return (
      <div
        key={node.id}
        className={`canvas-node canvas-node-${node.kind} ${isSelected ? 'selected' : ''}`}
        style={{ left: node.x, top: node.y, width: node.w, height: node.h }}
        onClick={() => setSelected(node.id)}
      >
        <div
          className="cn-head"
          onPointerDown={(e) => onNodeHeaderDown(e, node)}
          onPointerMove={onNodeHeaderMove}
          onPointerUp={endNodeDrag}
          onPointerCancel={endNodeDrag}
        >
          <GripVertical size={13} className="cn-grip" />
          {node.kind === 'world' && <BookOpen size={14} />}
          {node.kind === 'script' && <FileText size={14} />}
          {node.kind === 'assets' && <Layers size={14} />}
          {node.kind === 'prompts' && <Wand2 size={14} />}
          {node.kind === 'final' && <Film size={14} />}
          <span className="cn-title">
            {node.kind === 'world'
              ? '世界观速查'
              : node.kind === 'script'
                ? `第 ${ep.number} 集 · 剧本`
                : node.kind === 'assets'
                  ? '素材库'
                  : node.kind === 'prompts'
                    ? '导演提示词'
                    : '成片'}
          </span>
          {node.kind === 'final' && <span className={`cn-count ${finalReady ? 'ok' : ''}`}>{finalReady ? '已合成' : '待合成'}</span>}
          {node.kind === 'assets' && <span className={`cn-count ${stats.pending === 0 && stats.total > 0 ? 'ok' : ''}`}>{stats.ready}/{stats.total}</span>}
          {node.kind === 'prompts' && <span className={`cn-count ${promptGroups.length ? 'ok' : ''}`}>{promptGroups.length} 组</span>}
          {node.kind === 'script' && <span className={`cn-count ${shots.length ? 'ok' : ''}`}>{shots.length} 镜</span>}
          {node.kind === 'world' && (
            <span className={`cn-count ${(worldStats?.events || 0) > 0 ? 'ok' : ''}`}>{worldStats?.events || 0} 事件</span>
          )}
        </div>
        {renderStage(node)}
      </div>
    )
  }

  const inspector = selectedNode ? (
    <aside className="canvas-inspector" onClick={(e) => e.stopPropagation()}>
      <div className="ci-head">
        <div>
          <div className="ci-eyebrow">
            {selectedNode.kind === 'shot'
              ? `分镜节点 · 镜头 ${selectedNode.shot?.no}`
              : selectedNode.kind === 'script'
                ? '源节点 · 本集剧本'
                : selectedNode.kind === 'world'
                  ? '源节点 · 世界观图谱'
                  : selectedNode.kind === 'assets'
                    ? '源节点 · 素材库'
                    : selectedNode.kind === 'prompts'
                      ? '中间节点 · 导演提示词'
                      : '产物节点 · 成片'}
          </div>
          <h3>
            {selectedNode.kind === 'world'
              ? '世界观速查'
              : selectedNode.kind === 'script'
                ? ep.title || '第 1 集'
                : selectedNode.kind === 'assets'
                  ? '素材库'
                  : selectedNode.kind === 'prompts'
                    ? '导演提示词'
                    : selectedNode.kind === 'final'
                      ? '整集成片'
                      : `镜头 ${selectedNode.shot?.no}`}
          </h3>
        </div>
        <button type="button" className="icon-btn" onClick={() => setSelected(null)} aria-label="关闭节点详情">
          <X size={16} />
        </button>
      </div>

      {selectedNode.kind === 'shot' && selectedShot && (
        <>
          <div className="ci-stage-grid">
            <StageThumb label="首帧" url={selectedShot.image_url} ready={!!selectedShot.image_url} />
            <StageThumb label="尾帧" url={selectedShot.end_image_url} ready={!!selectedShot.end_image_url} />
            <StageThumb label="视频" url={selectedShot.video_url} ready={!!selectedShot.video_url} video poster={selectedShot.image_url} />
          </div>
          {selectedShot.video_url && (
            <video src={selectedShot.video_url} controls className="ci-video" poster={selectedShot.image_url} />
          )}
          <div className="ci-actions">
            <button
              type="button"
              className="btn btn-sm"
              disabled={busy || !!acting}
              onClick={() => void runShotAction(selectedShot, 'first')}
            >
              {acting === `${selectedShot.id}:first` ? <Spinner size={13} /> : <ImageIcon size={14} />}
              {selectedShot.image_url ? '重做首帧' : '生成首帧'}
            </button>
            <button
              type="button"
              className="btn btn-sm"
              disabled={busy || !!acting}
              onClick={() => void runShotAction(selectedShot, 'end')}
            >
              {acting === `${selectedShot.id}:end` ? <Spinner size={13} /> : <Wand2 size={14} />}
              {selectedShot.end_image_url ? '重做尾帧' : '生成尾帧'}
            </button>
            <button
              type="button"
              className="btn btn-sm btn-primary"
              disabled={busy || !!acting}
              onClick={() => void runShotAction(selectedShot, 'video')}
            >
              {acting === `${selectedShot.id}:video` ? <Spinner size={13} /> : <Video size={14} />}
              {selectedShot.video_url ? '重做视频' : '生成视频'}
            </button>
          </div>
          <div className="ci-kv">
            <span>场景</span>
            <b>{selectedNode.scene ? `第 ${selectedNode.scene.no} 场 · ${selectedNode.scene.title}（${selectedNode.scene.location}）` : '—'}</b>
            <span>时长</span>
            <b>{selectedShot.duration}s</b>
            <span>镜头</span>
            <b>{selectedShot.size} / {selectedShot.angle} / {selectedShot.movement}</b>
            <span>台词</span>
            <b>{lineCount(selectedShot)} 句</b>
            {selectedGeneration && (
              <>
                <span>视频请求</span>
                <b>
                  {selectedGeneration.reference_image_count} 图（首/尾帧）· {selectedGeneration.reference_audio_names?.length || 0} 音色
                  {selectedGeneration.task_id ? ` · task ${selectedGeneration.task_id}` : ''}
                </b>
              </>
            )}
          </div>
          <div className="ci-section">
            <div className="ci-label">本镜台词</div>
            <pre className="ci-pre">{selectedShot.dialogue || '（无台词）'}</pre>
          </div>
          <div className="ci-section">
            <div className="ci-label-row">
              <span className="ci-label">视频生成提示词</span>
              <button type="button" className="btn btn-xs" onClick={() => void copyText(selectedShot.video_prompt || '', `镜头 ${selectedShot.no} 提示词`)}>
                <Copy size={12} /> 复制
              </button>
            </div>
            <pre className="ci-pre ci-prompt">{selectedShot.video_prompt || '（还没有导演提示词）'}</pre>
          </div>
          <div className="ci-footer-actions">
            <button type="button" className="link-btn" onClick={() => onOpenTab('storyboard')}>
              去分镜页编辑 →
            </button>
            <button type="button" className="link-btn" onClick={() => onOpenTab('prompts')}>
              去导演提示词页 →
            </button>
          </div>
        </>
      )}

      {selectedNode.kind === 'script' && (
        <>
          <div className="ci-section">
            <div className="ci-label">本集梗概</div>
            <p className="ci-p">{ep.summary || '暂无梗概'}</p>
          </div>
          <div className="ci-section">
            <div className="ci-label">开场钩子</div>
            <p className="ci-p">{ep.hook || '暂无'}</p>
          </div>
          <div className="ci-section">
            <div className="ci-label">集尾悬念</div>
            <p className="ci-p">{ep.cliffhanger || '暂无'}</p>
          </div>
          <div className="ci-kv">
            <span>场次</span>
            <b>{ep.scenes.length}</b>
            <span>镜头</span>
            <b>{shots.length}</b>
            <span>台词</span>
            <b>{totalLines} 句</b>
          </div>
          <div className="ci-footer-actions">
            <button type="button" className="link-btn" onClick={() => onOpenTab('script')}>
              去剧本页 →
            </button>
          </div>
        </>
      )}

      {selectedNode.kind === 'world' && (
        <>
          <div className="ci-asset-grid">
            <div><b>{worldStats?.characters || 0}</b><span>人物</span></div>
            <div><b>{worldStats?.locations || 0}</b><span>地点</span></div>
            <div><b>{worldStats?.events || 0}</b><span>事件</span></div>
            <div><b>{worldStats?.facts || 0}</b><span>关系事实</span></div>
          </div>
          <p className="ci-p">
            这些人物、地点和事件来自原著知识图谱，是剧本、导演提示词和素材库的世界观来源。完整关系网、人物小传与事件时间线在「世界观速查」页。
          </p>
          <div className="ci-footer-actions">
            <button type="button" className="link-btn" onClick={() => onOpenTab('world')}>
              去世界观速查 →
            </button>
          </div>
        </>
      )}

      {selectedNode.kind === 'prompts' && (
        <>
          <div className="ci-kv">
            <span>提示词组</span>
            <b>{promptGroups.length} 组</b>
            <span>覆盖镜头</span>
            <b>{promptShotCount} 镜</b>
            <span>导演审查</span>
            <b>
              {ep.cinematic_review
                ? `${ep.cinematic_review.overall_score ?? '?'}/10（${ep.cinematic_review.pass ? '通过' : '未通过'}）`
                : '尚未审查'}
            </b>
          </div>
          {ep.cinematic_review?.priority_fix && (
            <div className="ci-section">
              <div className="ci-label">优先修改</div>
              <p className="ci-p">{ep.cinematic_review.priority_fix}</p>
            </div>
          )}
          <div className="ci-section">
            <div className="ci-label">分场提示词</div>
            <div className="ci-list">
              {promptGroups.map((group) => (
                <div className="ci-list-item" key={group.no}>
                  <strong>{group.title || `第 ${group.no} 场`}</strong>
                  <span>
                    分镜 {group.shot_numbers?.join('、') || '—'}
                    {group.start_sec || group.end_sec ? ` · ${group.start_sec}–${group.end_sec}s` : ''}
                  </span>
                </div>
              ))}
              {!promptGroups.length && <div className="empty-small">还没有导演提示词，去「导演提示词」页生成。</div>}
            </div>
          </div>
          <div className="ci-footer-actions">
            <button type="button" className="link-btn" onClick={() => onOpenTab('prompts')}>
              去导演提示词页 →
            </button>
          </div>
        </>
      )}

      {selectedNode.kind === 'assets' && (
        <>
          <div className="ci-asset-grid">
            <div><b>{stats.character}</b><span>角色</span></div>
            <div><b>{stats.location}</b><span>场景</span></div>
            <div><b>{stats.prop}</b><span>道具</span></div>
            <div><b>{stats.ready}</b><span>已生成</span></div>
          </div>
          <p className="ci-p">
            共 {stats.total} 个素材，{stats.pending} 个待生成。角色、场景、道具设定图是首帧生成的参考；视频模型每镜只接收首帧+尾帧两张图。
          </p>
          <div className="ci-footer-actions">
            <button type="button" className="link-btn" onClick={() => onOpenTab('assets')}>
              去素材库 →
            </button>
          </div>
        </>
      )}

      {selectedNode.kind === 'final' && (
        <>
          {ep.final_url && <video src={ep.final_url} controls className="ci-video" poster={shots[0]?.shot.image_url} />}
          <div className="ci-kv">
            <span>成片时长</span>
            <b>{String(ep.final_meta?.duration ?? '—')}s</b>
            <span>镜头数</span>
            <b>{String(ep.final_meta?.shots ?? shots.length)}</b>
            <span>字幕</span>
            <b>{ep.final_meta?.subtitles_burned ? '已烧录' : '未烧录'}</b>
            <span>视频请求</span>
            <b>{generationLogs?.length || 0} 镜 · 每镜 2 张首尾帧</b>
          </div>
          <div className="ci-actions">
            <button type="button" className="btn btn-sm btn-primary" disabled={busy || !!acting} onClick={() => void assemble()}>
              {acting === 'assemble' ? <Spinner size={13} /> : <Clapperboard size={14} />}
              重新合成
            </button>
            {ep.final_url && (
              <a className="btn btn-sm" href={ep.final_url} download>
                <Download size={14} /> 下载 MP4
              </a>
            )}
          </div>
          <p className="ci-p">
            成片由 {shots.length} 个分镜视频硬切拼接；切换到「分步模式」可在成片下方查看每一镜发给视频模型的提示词、请求参数和响应。
          </p>
        </>
      )}
    </aside>
  ) : null

  return (
    <div className="canvas-shell">
      <div className="canvas-topbar">
        <div className="canvas-legend">
          <span><i className="leg-dot done" /> 已完成</span>
          <span><i className="leg-dot pending" /> 待生成</span>
          <span><i className="leg-dot active" /> 当前选中</span>
        </div>
        <div className="canvas-toolbar">
          <button type="button" className="icon-btn" onClick={() => zoomBy(0.86)} title="缩小"><Minus size={15} /></button>
          <span className="canvas-zoom">{Math.round(view.k * 100)}%</span>
          <button type="button" className="icon-btn" onClick={() => zoomBy(1.16)} title="放大"><Plus size={15} /></button>
          <button type="button" className="btn btn-sm" onClick={fitView}><Maximize2 size={13} /> 适应画布</button>
          <button type="button" className="btn btn-sm" onClick={resetLayout}><RotateCcw size={13} /> 重置布局</button>
        </div>
      </div>
      <div
        ref={viewportRef}
        className="canvas-viewport"
        onPointerDown={onViewportPointerDown}
        onPointerMove={onViewportPointerMove}
        onPointerUp={endPan}
        onPointerCancel={endPan}
        onPointerLeave={(e) => {
          if (e.buttons === 0) endPan()
        }}
      >
        <div className="canvas-hint">拖动空白平移 · 滚轮缩放 · 拖动节点标题移动 · 点击节点查看/操作</div>
        <div
          className="canvas-content"
          style={{ transform: `translate(${view.x}px, ${view.y}px) scale(${view.k})` }}
        >
          <svg className="canvas-edges" width={CANVAS_W} height={CANVAS_H} aria-hidden="true">
            <defs>
              <marker id="canvas-arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
                <path d="M 0 0 L 10 5 L 0 10 z" className="canvas-arrow-head" />
              </marker>
              <marker id="canvas-arrow-done" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
                <path d="M 0 0 L 10 5 L 0 10 z" className="canvas-arrow-head done" />
              </marker>
            </defs>
            {edges.map((edge) => (
              <path
                key={edge.key}
                d={edge.d}
                className={`canvas-edge ${edge.kind} ${edge.done ? 'done' : ''}`}
                markerEnd={edge.done ? 'url(#canvas-arrow-done)' : 'url(#canvas-arrow)'}
              />
            ))}
          </svg>
          <div className="canvas-group-label" style={{ left: SHOT_X, top: 0 }}>分镜与镜头</div>
          <div className="canvas-group-label" style={{ left: FINAL_X, top: 200 }}>成片制作</div>
          {nodes.map(renderNode)}
        </div>
        {inspector}
        {!shots.length && (
          <div className="canvas-empty">
            <ImageIcon size={22} />
            <strong>还没有分镜节点</strong>
            <span>先到「剧本」页生成剧本和分镜，再回到画布查看首帧、尾帧、视频和成片。</span>
            <button type="button" className="btn btn-sm" onClick={() => onOpenTab('script')}>去剧本页</button>
          </div>
        )}
      </div>
    </div>
  )
}
