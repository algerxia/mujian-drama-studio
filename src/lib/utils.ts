import type { Episode, EpisodeStatus, Project, Scene, Shot } from '../types'

export function uid(prefix = 'id'): string {
  const random =
    typeof crypto !== 'undefined' && 'randomUUID' in crypto
      ? crypto.randomUUID().slice(0, 8)
      : Math.random().toString(36).slice(2, 10)
  return `${prefix}-${random}`
}

export function nowISO(): string {
  return new Date().toISOString()
}

export function formatRelative(iso: string): string {
  const diff = Date.now() - new Date(iso).getTime()
  const minutes = Math.floor(diff / 60000)
  if (minutes < 1) return '刚刚'
  if (minutes < 60) return `${minutes} 分钟前`
  const hours = Math.floor(minutes / 60)
  if (hours < 24) return `${hours} 小时前`
  const days = Math.floor(hours / 24)
  if (days < 7) return `${days} 天前`
  return new Intl.DateTimeFormat('zh-CN', { month: 'short', day: 'numeric' }).format(
    new Date(iso),
  )
}

export function formatDate(iso: string): string {
  return new Intl.DateTimeFormat('zh-CN', {
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  }).format(new Date(iso))
}

export function countWords(text: string): number {
  return text.replace(/\s/g, '').replace(/[，。！？；：、·—…“”‘’（）《》【】,.!?;:'"()[\]]/g, '').length
}

export function projectWordCount(project: Project): number {
  return project.scenes.reduce((sum, scene) => sum + sceneWords(scene), 0)
}

export function sceneWords(scene: Scene): number {
  const dialogue = scene.dialogue.reduce(
    (sum, line) => sum + countWords(line.character) + countWords(line.text),
    0,
  )
  return countWords(scene.action) + dialogue + countWords(scene.title)
}

export function episodeScenes(project: Project, episodeId: string): Scene[] {
  return project.scenes
    .filter((scene) => scene.episodeId === episodeId)
    .sort((a, b) => a.no - b.no)
}

export function episodeShots(project: Project, episodeId: string): Shot[] {
  return project.shots
    .filter((shot) => shot.episodeId === episodeId)
    .sort((a, b) => a.no - b.no)
}

export function shotRuntime(shots: Shot[]): number {
  return shots.reduce((sum, shot) => sum + shot.duration, 0)
}

export function scriptedEpisodes(episodes: Episode[]): number {
  return episodes.filter((episode) => episode.status !== '大纲').length
}

export function storyboardEpisodes(episodes: Episode[]): number {
  return episodes.filter((episode) => episode.status === '分镜' || episode.status === '完成').length
}

export function completedEpisodes(episodes: Episode[]): number {
  return episodes.filter((episode) => episode.status === '完成').length
}

export function episodeStatusLabel(status: EpisodeStatus): string {
  return status
}

export function episodeProgress(status: EpisodeStatus): number {
  return { 大纲: 25, 剧本: 55, 分镜: 80, 完成: 100 }[status]
}

export function statusTone(status: string): string {
  switch (status) {
    case '已完成':
    case '完成':
    case '已拍摄':
      return 'green'
    case '拍摄中':
    case '分镜':
      return 'blue'
    case '筹备中':
    case '剧本':
    case '已确认':
      return 'amber'
    case '开发中':
    case '大纲':
      return 'violet'
    default:
      return 'neutral'
  }
}

export function formatDuration(seconds: number): string {
  const mins = Math.floor(seconds / 60)
  const secs = Math.round(seconds % 60)
  return `${mins}:${secs.toString().padStart(2, '0')}`
}

export function formatNumber(value: number): string {
  if (value < 1000) return String(value)
  if (value < 10000) return `${(value / 1000).toFixed(1)}k`
  return `${(value / 10000).toFixed(1)}w`
}

export function downloadFile(filename: string, content: string, mime = 'text/plain;charset=utf-8'): void {
  const blob = new Blob([content], { type: mime })
  const url = URL.createObjectURL(blob)
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = filename
  document.body.appendChild(anchor)
  anchor.click()
  anchor.remove()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}

export function fileSafeName(name: string): string {
  return name.replace(/[\\/:*?"<>|]/g, '-')
}

export function clamp(value: number, min: number, max: number): number {
  return Math.min(max, Math.max(min, value))
}

export function nextSceneNo(project: Project, episodeId: string): number {
  const scenes = episodeScenes(project, episodeId)
  return scenes.length ? Math.max(...scenes.map((scene) => scene.no)) + 1 : 1
}

export function nextShotNo(project: Project, episodeId: string): number {
  const shots = episodeShots(project, episodeId)
  return shots.length ? Math.max(...shots.map((shot) => shot.no)) + 1 : 1
}
