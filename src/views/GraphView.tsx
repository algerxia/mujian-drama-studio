import {
  forceCenter,
  forceCollide,
  forceLink,
  forceManyBody,
  forceSimulation,
  forceX,
  forceY,
  type SimulationLinkDatum,
  type SimulationNodeDatum,
} from 'd3-force'
import { Maximize2, Minus, Plus, Tag } from 'lucide-react'
import { useEffect, useMemo, useRef, useState, type PointerEvent as ReactPointerEvent } from 'react'
import type { GraphData, GraphNode } from '../api'

const COLORS: Record<string, string> = {
  character: '#e8b45a',
  location: '#5fb3a1',
  time: '#a78bfa',
  organization: '#6aa9e9',
  item: '#e88f8f',
  faction: '#d18ae8',
  event: '#f08a4b',
  other: '#8b8f93',
}

export const TYPE_LABEL: Record<string, string> = {
  character: '人物',
  location: '地点',
  time: '时间',
  organization: '组织',
  item: '物品',
  faction: '阵营',
  event: '事件',
  other: '其他',
}

const MAX_NODES = 500
const TYPE_ANCHOR: Record<string, [number, number]> = {
  character: [0.5, 0.43],
  location: [0.22, 0.5],
  time: [0.5, 0.18],
  organization: [0.79, 0.3],
  item: [0.8, 0.71],
  faction: [0.21, 0.76],
  event: [0.5, 0.81],
  other: [0.5, 0.5],
}

interface LayoutNode extends GraphNode, SimulationNodeDatum {
  r: number
  degree: number
  anchorX: number
  anchorY: number
}

interface SimLink extends SimulationLinkDatum<LayoutNode> {
  type: string
  description: string
}

interface Layout {
  nodes: LayoutNode[]
  edges: GraphData['edges']
  byId: Map<string, LayoutNode>
  totalNodes: number
}

interface View {
  x: number
  y: number
  k: number
}

function fitTransform(nodes: LayoutNode[], width: number, height: number): View {
  if (!nodes.length) return { x: 0, y: 0, k: 1 }
  let minX = Infinity
  let maxX = -Infinity
  let minY = Infinity
  let maxY = -Infinity
  for (const n of nodes) {
    const x = n.x ?? 0
    const y = n.y ?? 0
    minX = Math.min(minX, x - n.r)
    maxX = Math.max(maxX, x + n.r)
    minY = Math.min(minY, y - n.r)
    maxY = Math.max(maxY, y + n.r)
  }
  const bw = Math.max(1, maxX - minX + 70)
  const bh = Math.max(1, maxY - minY + 70)
  const k = Math.max(0.32, Math.min(1.35, Math.min(width / bw, height / bh)))
  const cx = (minX + maxX) / 2
  const cy = (minY + maxY) / 2
  return { x: width / 2 - cx * k, y: height / 2 - cy * k, k }
}

function curveFor(a: LayoutNode, b: LayoutNode, index: number) {
  const ax = a.x ?? 0
  const ay = a.y ?? 0
  const bx = b.x ?? 0
  const by = b.y ?? 0
  const dx = bx - ax
  const dy = by - ay
  const dist = Math.hypot(dx, dy) || 1
  const sign = index % 2 === 0 ? 1 : -1
  const bend = Math.min(26, dist * 0.14) * sign
  const cx = (ax + bx) / 2 - (dy / dist) * bend
  const cy = (ay + by) / 2 + (dx / dist) * bend
  // 曲线终点缩到节点边缘，让箭头不被节点盖住
  const edx = bx - cx
  const edy = by - cy
  const elen = Math.hypot(edx, edy) || 1
  const ex = bx - (edx / elen) * (b.r + 6)
  const ey = by - (edy / elen) * (b.r + 6)
  return {
    d: `M ${ax} ${ay} Q ${cx} ${cy} ${ex} ${ey}`,
    labelX: 0.25 * ax + 0.5 * cx + 0.25 * bx,
    labelY: 0.25 * ay + 0.5 * cy + 0.25 * by - 5,
  }
}

interface GraphViewProps {
  data: GraphData
  selectedId?: string
  onSelect: (node: GraphNode) => void
  height?: number
}

export default function GraphView({ data, selectedId, onSelect, height = 600 }: GraphViewProps) {
  const [view, setView] = useState<View>({ x: 0, y: 0, k: 1 })
  const [hoverId, setHoverId] = useState('')
  const [showAllLabels, setShowAllLabels] = useState(false)
  const [panning, setPanning] = useState(false)
  const [draggingNode, setDraggingNode] = useState('')
  const [degreeLimit, setDegreeLimit] = useState<number | 'all'>(1)
  const [boxWidth, setBoxWidth] = useState(780)
  const [, setDragTick] = useState(0)
  const canvasRef = useRef<HTMLDivElement>(null)
  const svgRef = useRef<SVGSVGElement>(null)
  const panRef = useRef<{ x: number; y: number; viewX: number; viewY: number } | null>(null)
  const dragNodeRef = useRef<{
    id: string
    pointerId: number
    offsetX: number
    offsetY: number
    el: SVGGElement
  } | null>(null)

  useEffect(() => {
    const el = canvasRef.current
    if (!el) return
    const measure = () => setBoxWidth(Math.max(320, Math.round(el.clientWidth)))
    measure()
    const ro = new ResizeObserver(measure)
    ro.observe(el)
    return () => ro.disconnect()
  }, [])

  const prepared = useMemo(() => {
    const totalNodes = data.nodes.length
    let nodes = [...data.nodes]
    if (nodes.length > MAX_NODES) {
      nodes = nodes
        .sort((a, b) => (Number(b.importance) || 3) - (Number(a.importance) || 3))
        .slice(0, MAX_NODES)
    }
    const ids = new Set(nodes.map((node) => node.id))
    return {
      nodes,
      edges: data.edges.filter((edge) => ids.has(edge.source) && ids.has(edge.target)),
      totalNodes,
    }
  }, [data])

  const layoutKey = useMemo(
    () =>
      [
        boxWidth,
        height,
        prepared.nodes.map((n) => n.id).sort().join('|'),
        prepared.edges.map((e) => `${e.source}>${e.target}:${e.type}`).sort().join('|'),
      ].join('::'),
    [prepared, boxWidth, height],
  )

  const layout: Layout = useMemo(() => {
    if (!prepared.nodes.length) {
      return { nodes: [], edges: [], byId: new Map(), totalNodes: prepared.totalNodes }
    }
    const degree = new Map<string, number>()
    for (const e of prepared.edges) {
      degree.set(e.source, (degree.get(e.source) || 0) + 1)
      degree.set(e.target, (degree.get(e.target) || 0) + 1)
    }
    const nodes: LayoutNode[] = prepared.nodes.map((node) => {
      const deg = degree.get(node.id) || 0
      const importance = Math.max(1, Math.min(5, Number(node.importance) || 3))
      const anchor = TYPE_ANCHOR[node.type] || TYPE_ANCHOR.other
      return {
        ...node,
        degree: deg,
        r: 4.5 + importance * 1.1 + Math.min(6.5, Math.sqrt(deg) * 2.1),
        anchorX: anchor[0] * boxWidth,
        anchorY: anchor[1] * height,
      }
    })
    const byId = new Map(nodes.map((node) => [node.id, node]))
    const links: SimLink[] = prepared.edges.map((edge) => ({
      source: edge.source,
      target: edge.target,
      type: edge.type,
      description: edge.description,
    }))
    const sim = forceSimulation<LayoutNode>(nodes)
      .force(
        'link',
        forceLink<LayoutNode, SimLink>(links)
          .id((d) => d.id)
          .distance(52)
          .strength(0.32),
      )
      .force(
        'charge',
        forceManyBody<LayoutNode>()
          .strength((d) => -78 - Math.min(90, (d.degree || 0) * 22))
          .distanceMax(480),
      )
      .force('collide', forceCollide<LayoutNode>().radius((d) => d.r + 7).strength(0.92).iterations(2))
      .force('x', forceX<LayoutNode>((d) => d.anchorX).strength(0.075))
      .force('y', forceY<LayoutNode>((d) => d.anchorY).strength(0.085))
      .force('center', forceCenter(boxWidth / 2, height / 2))
      .stop()
    for (let i = 0; i < 320; i++) sim.tick()
    return { nodes, edges: prepared.edges, byId, totalNodes: prepared.totalNodes }
  }, [layoutKey, boxWidth, height, prepared])

  // 数据/尺寸变化时适配视口；同一批节点轮询刷新不会重置用户的缩放
  useEffect(() => {
    setView(fitTransform(layout.nodes, boxWidth, height))
  }, [layout, boxWidth, height])

  // 滚轮缩放（绑定原生事件，阻止页面跟着滚动）
  useEffect(() => {
    const el = canvasRef.current
    if (!el) return
    const onWheel = (event: WheelEvent) => {
      event.preventDefault()
      const rect = el.getBoundingClientRect()
      const px = event.clientX - rect.left
      const py = event.clientY - rect.top
      const factor = event.deltaY < 0 ? 1.12 : 0.9
      setView((current) => {
        const k = Math.max(0.35, Math.min(3.2, current.k * factor))
        const ratio = k / current.k
        return {
          k,
          x: px - (px - current.x) * ratio,
          y: py - (py - current.y) * ratio,
        }
      })
    }
    el.addEventListener('wheel', onWheel, { passive: false })
    return () => el.removeEventListener('wheel', onWheel)
  }, [])

  // 点击空白处拖动平移
  const startPan = (event: ReactPointerEvent<SVGSVGElement>) => {
    if ((event.target as Element).closest('.graph-node')) return
    event.currentTarget.setPointerCapture(event.pointerId)
    panRef.current = { x: event.clientX, y: event.clientY, viewX: view.x, viewY: view.y }
    setPanning(true)
  }
  const movePan = (event: ReactPointerEvent<SVGSVGElement>) => {
    const p = panRef.current
    if (!p) return
    setView((current) => ({ ...current, x: p.viewX + event.clientX - p.x, y: p.viewY + event.clientY - p.y }))
  }
  const endPan = (event: ReactPointerEvent<SVGSVGElement>) => {
    if (!panRef.current) return
    panRef.current = null
    setPanning(false)
    try {
      event.currentTarget.releasePointerCapture(event.pointerId)
    } catch {
      // 指针已释放时忽略
    }
  }

  const clientToGraph = (clientX: number, clientY: number) => {
    const svg = svgRef.current
    if (!svg) return null
    const rect = svg.getBoundingClientRect()
    const svgX = (clientX - rect.left) * (boxWidth / Math.max(1, rect.width))
    const svgY = (clientY - rect.top) * (height / Math.max(1, rect.height))
    return {
      x: (svgX - view.x) / Math.max(0.01, view.k),
      y: (svgY - view.y) / Math.max(0.01, view.k),
    }
  }

  const startNodeDrag = (event: ReactPointerEvent<SVGGElement>, node: LayoutNode) => {
    if (event.button !== 0) return
    event.stopPropagation()
    const point = clientToGraph(event.clientX, event.clientY)
    if (!point) return
    const el = event.currentTarget
    try {
      el.setPointerCapture(event.pointerId)
    } catch {
      // 某些浏览器不支持时仍可拖动
    }
    dragNodeRef.current = {
      id: node.id,
      pointerId: event.pointerId,
      offsetX: point.x - (node.x ?? 0),
      offsetY: point.y - (node.y ?? 0),
      el,
    }
    setDraggingNode(node.id)
  }

  const moveNodeDrag = (event: ReactPointerEvent<SVGGElement>) => {
    const drag = dragNodeRef.current
    if (!drag || drag.pointerId !== event.pointerId) return
    event.stopPropagation()
    const point = clientToGraph(event.clientX, event.clientY)
    if (!point) return
    const node = layout.byId.get(drag.id)
    if (!node) return
    node.x = point.x - drag.offsetX
    node.y = point.y - drag.offsetY
    setDragTick((tick) => tick + 1)
  }

  const endNodeDrag = (event: ReactPointerEvent<SVGGElement>) => {
    const drag = dragNodeRef.current
    if (!drag || drag.pointerId !== event.pointerId) return
    try {
      drag.el.releasePointerCapture(event.pointerId)
    } catch {
      // 指针已释放时忽略
    }
    dragNodeRef.current = null
    setDraggingNode('')
  }

  const selectedRoot = selectedId ? layout.byId.get(selectedId) : undefined
  const focusId = (selectedRoot ? selectedId || '' : '') || hoverId || ''
  const adjacency = useMemo(() => {
    const map = new Map<string, string[]>()
    for (const node of layout.nodes) map.set(node.id, [])
    for (const edge of layout.edges) {
      map.get(edge.source)?.push(edge.target)
      map.get(edge.target)?.push(edge.source)
    }
    return map
  }, [layout.edges, layout.nodes])

  // 选中节点后按 BFS 计算 1–5 度关系；悬停时也可以预览
  const distances = useMemo(() => {
    const map = new Map<string, number>()
    if (!focusId) return map
    map.set(focusId, 0)
    const queue = [focusId]
    for (let index = 0; index < queue.length; index++) {
      const current = queue[index]
      const distance = map.get(current) ?? 0
      if (distance >= 5) continue
      for (const next of adjacency.get(current) || []) {
        if (map.has(next)) continue
        map.set(next, distance + 1)
        queue.push(next)
      }
    }
    return map
  }, [focusId, adjacency])

  const degreeCounts = useMemo(() => {
    const counts: Record<number, number> = { 1: 0, 2: 0, 3: 0, 4: 0, 5: 0 }
    for (const distance of distances.values()) {
      if (distance >= 1 && distance <= 5) counts[distance] += 1
    }
    return counts
  }, [distances])

  const focusSet = useMemo(() => {
    if (!focusId) return new Set<string>()
    if (degreeLimit === 'all') return new Set(layout.nodes.map((node) => node.id))
    return new Set(Array.from(distances.entries()).filter(([, d]) => d <= degreeLimit).map(([id]) => id))
  }, [focusId, distances, degreeLimit, layout.nodes])

  const isEdgeActive = (edge: GraphData['edges'][number]) => {
    if (!focusId) return false
    if (degreeLimit === 'all') return edge.source === focusId || edge.target === focusId
    if (!focusSet.has(edge.source) || !focusSet.has(edge.target)) return false
    const sourceDistance = distances.get(edge.source) ?? 99
    const targetDistance = distances.get(edge.target) ?? 99
    return Math.min(sourceDistance, targetDistance) < degreeLimit
  }

  const importantIds = useMemo(() => {
    const ranked = [...layout.nodes].sort(
      (a, b) => ((b.importance || 3) * 2 + b.degree) - ((a.importance || 3) * 2 + a.degree),
    )
    const picked = new Set<string>()
    const perType = new Set<string>()
    for (const node of ranked) {
      if (!perType.has(node.type)) {
        perType.add(node.type)
        picked.add(node.id)
      }
    }
    for (const node of ranked) {
      if (picked.size >= perType.size + 3) break
      picked.add(node.id)
    }
    return picked
  }, [layout.nodes])

  const types = useMemo(() => {
    const counts = new Map<string, number>()
    for (const n of layout.nodes) counts.set(n.type, (counts.get(n.type) || 0) + 1)
    return Array.from(counts.entries()).sort((a, b) => b[1] - a[1])
  }, [layout.nodes])

  const stars = useMemo(
    () =>
      Array.from({ length: 72 }, (_, i) => ({
        x: ((i * 131 + 41) % 997) / 997,
        y: ((i * 193 + 17) % 991) / 991,
        r: 0.5 + ((i * 7) % 10) / 8,
        o: 0.16 + ((i * 13) % 10) / 26,
        delay: `${(i % 7) * 0.47}s`,
      })),
    [],
  )

  const showNodeLabel = (node: LayoutNode) =>
    node.id === focusId ||
    showAllLabels ||
    node.id === selectedId ||
    node.id === hoverId ||
    (view.k >= 1.05 && importantIds.has(node.id))

  const fit = () => setView(fitTransform(layout.nodes, boxWidth, height))
  const zoomAtCenter = (factor: number) => {
    setView((current) => {
      const k = Math.max(0.35, Math.min(3.2, current.k * factor))
      const ratio = k / current.k
      return {
        k,
        x: boxWidth / 2 - (boxWidth / 2 - current.x) * ratio,
        y: height / 2 - (height / 2 - current.y) * ratio,
      }
    })
  }

  return (
    <div className="graph-wrap">
      <div className="graph-legend">
        {types.map(([type, count]) => (
          <span key={type} className="legend-item">
            <span
              className="legend-dot"
              style={{
                background: COLORS[type] || COLORS.other,
                boxShadow: `0 0 9px ${COLORS[type] || COLORS.other}`,
              }}
            />
            {TYPE_LABEL[type] || type}
            <span className="legend-count">{count}</span>
          </span>
        ))}
        <span className="graph-count">
          节点 {layout.nodes.length}
          {layout.totalNodes > layout.nodes.length ? `/${layout.totalNodes}` : ''} · 连线 {layout.edges.length}
        </span>
        <span className="graph-zoom">
          <button className="btn btn-xs" onClick={() => zoomAtCenter(0.82)} aria-label="缩小" title="缩小">
            <Minus size={12} />
          </button>
          <button className="btn btn-xs" onClick={() => zoomAtCenter(1.22)} aria-label="放大" title="放大">
            <Plus size={12} />
          </button>
          <button className="btn btn-xs" onClick={fit} aria-label="适应屏幕" title="适应屏幕">
            <Maximize2 size={12} />
          </button>
          <button
            className={`btn btn-xs ${showAllLabels ? 'btn-primary-ghost' : ''}`}
            onClick={() => setShowAllLabels((v) => !v)}
            aria-label="切换全部标签"
            title="切换全部标签"
          >
            <Tag size={12} /> 标签
          </button>
        </span>
      </div>
      <div className="graph-hint">拖动节点移动 · 拖动空白平移 · 滚轮缩放 · 悬停看节点 · 连线越亮冲突权重越高</div>
      <div className="graph-degree-bar">
        {selectedRoot ? (
          <>
            <span className="degree-root" title={selectedRoot.name}>
              查询：<b>{selectedRoot.name}</b>
            </span>
            {[1, 2, 3, 4, 5].map((level) => (
              <button
                key={level}
                className={`degree-btn ${degreeLimit === level ? 'active' : ''}`}
                onClick={() => setDegreeLimit(level)}
                title={`高亮距离不超过 ${level} 度的节点`}
                aria-pressed={degreeLimit === level}
              >
                {level}度 <span>{degreeCounts[level] || 0}</span>
              </button>
            ))}
            <button
              className={`degree-btn ${degreeLimit === 'all' ? 'active' : ''}`}
              onClick={() => setDegreeLimit('all')}
              title="显示全部节点"
              aria-pressed={degreeLimit === 'all'}
            >
              全图 <span>{layout.nodes.length}</span>
            </button>
          </>
        ) : (
          <span className="muted small">点击节点后查询 1–5 度关联；悬停可预览，数字为该层节点数</span>
        )}
      </div>
      <div
        ref={canvasRef}
        className={`graph-canvas ${panning ? 'is-panning' : ''}`}
        style={{ height }}
      >
        {!layout.nodes.length ? (
          <div className="empty-small">暂无图谱数据，请先在上方「重建世界观」抽取人物与事件。</div>
        ) : (
          <svg
            ref={svgRef}
            viewBox={`0 0 ${boxWidth} ${height}`}
            style={{ width: '100%', height: '100%' }}
            role="img"
            aria-label="小说世界观关系图谱"
            onPointerDown={startPan}
            onPointerMove={movePan}
            onPointerUp={endPan}
            onPointerCancel={endPan}
          >
            <defs>
              <radialGradient id="graph-orb-shine" cx="34%" cy="26%" r="75%">
                <stop offset="0%" stopColor="#ffffff" stopOpacity="0.56" />
                <stop offset="42%" stopColor="#ffffff" stopOpacity="0.07" />
                <stop offset="100%" stopColor="#ffffff" stopOpacity="0" />
              </radialGradient>
              <marker id="graph-arrow" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="5" markerHeight="5" orient="auto">
                <path d="M 0 1 L 9 5 L 0 9 z" fill="#5b6470" />
              </marker>
              <marker id="graph-arrow-active" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="6" markerHeight="6" orient="auto">
                <path d="M 0 1 L 9 5 L 0 9 z" fill="#f2c16d" />
              </marker>
            </defs>

            {/* 星空层保持固定，平移缩放时产生纵深感 */}
            <g className="graph-stars" aria-hidden="true">
              {stars.map((star, i) => (
                <circle
                  key={i}
                  cx={star.x * boxWidth}
                  cy={star.y * height}
                  r={star.r}
                  fill={i % 5 === 0 ? '#f2c16d' : '#d7dfe8'}
                  opacity={star.o}
                  className="graph-star"
                  style={{ animationDelay: star.delay }}
                />
              ))}
            </g>

            <g transform={`translate(${view.x} ${view.y}) scale(${view.k})`}>
              {layout.edges.map((edge, index) => {
                const source = layout.byId.get(edge.source)
                const target = layout.byId.get(edge.target)
                if (!source || !target) return null
                const active = isEdgeActive(edge)
                const weight = Number(edge.conflict_weight) || 0
                const tag = edge.satisfaction_tag || ''
                const weightClass = weight >= 7 ? 'hot' : weight >= 4 ? 'warm' : 'quiet'
                const geometry = curveFor(source, target, index)
                return (
                  <g key={`${edge.source}-${edge.target}-${index}`}>
                    <path
                      d={geometry.d}
                      className={`graph-edge ${weightClass} ${active ? 'active' : ''}`}
                      markerEnd={active ? 'url(#graph-arrow-active)' : 'url(#graph-arrow)'}
                    >
                      <title>
                        {`${edge.type}${tag ? ` · 爽点：${tag}` : ''}${weight ? ` · 权重 ${weight}/10` : ''}${edge.description ? `\n${edge.description}` : ''}`}
                      </title>
                    </path>
                    {active && tag && (showAllLabels || weight >= 7) && (
                      <text x={geometry.labelX} y={geometry.labelY} className="edge-label" textAnchor="middle">
                        {tag} · {weight}
                      </text>
                    )}
                  </g>
                )
              })}

              {layout.nodes.map((node) => {
                const x = node.x ?? 0
                const y = node.y ?? 0
                const color = COLORS[node.type] || COLORS.other
                const selected = node.id === selectedId
                const active = node.id === focusId
                const inFocus = !focusId || focusSet.has(node.id)
                return (
                  <g
                    key={node.id}
                    transform={`translate(${x} ${y})`}
                    data-node-id={node.id}
                    data-node-name={node.name}
                    className={`graph-node ${draggingNode === node.id ? 'is-dragging' : ''}`}
                    style={{ opacity: inFocus ? 1 : 0.32 }}
                    onClick={() => onSelect(node)}
                    onMouseEnter={() => setHoverId(node.id)}
                    onMouseLeave={() => {
                      if (draggingNode !== node.id) setHoverId('')
                    }}
                    onPointerDown={(event) => startNodeDrag(event, node)}
                    onPointerMove={moveNodeDrag}
                    onPointerUp={endNodeDrag}
                    onPointerCancel={endNodeDrag}
                  >
                    {(selected || active) && (
                      <>
                        <circle r={node.r + 8} className="graph-node-pulse" stroke={color} />
                        <circle r={node.r + 5} className="graph-node-ring" stroke={color} />
                      </>
                    )}
                    <circle r={node.r * 1.9} fill={color} opacity={active ? 0.28 : 0.11} className="graph-node-halo" />
                    <circle r={node.r} fill={color} className="graph-node-core" />
                    <circle r={node.r} fill="url(#graph-orb-shine)" pointerEvents="none" />
                    <title>{`${TYPE_LABEL[node.type] || node.type} · ${node.name}${node.description ? `\n${node.description}` : ''}`}</title>
                  </g>
                )
              })}

              <g className="graph-labels" pointerEvents="none">
                {layout.nodes.map((node) =>
                  showNodeLabel(node) ? (
                    <text
                      key={node.id}
                      x={node.x ?? 0}
                      y={(node.y ?? 0) + node.r + 13}
                      className="node-label"
                      textAnchor="middle"
                    >
                      {node.name.length > 9 ? `${node.name.slice(0, 9)}…` : node.name}
                    </text>
                  ) : null,
                )}
              </g>
            </g>
          </svg>
        )}
      </div>
    </div>
  )
}
