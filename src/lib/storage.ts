import { seedProjects } from '../data/seed'
import type { AppData, AppSettings, Project, UserProfile } from '../types'

export const STORAGE_KEY = 'mujian-studio-v1'

export const accentMap: Record<
  AppSettings['accent'],
  { name: string; color: string; soft: string; glow: string }
> = {
  amber: { name: '琥珀', color: '#e6b26d', soft: '#3a2d1c', glow: 'rgba(230, 178, 109, 0.18)' },
  coral: { name: '珊瑚', color: '#ef8b72', soft: '#3d241f', glow: 'rgba(239, 139, 114, 0.18)' },
  teal: { name: '青瓷', color: '#7fc1b4', soft: '#1d3531', glow: 'rgba(127, 193, 180, 0.18)' },
  violet: { name: '紫藤', color: '#b6a1d8', soft: '#2d263b', glow: 'rgba(182, 161, 216, 0.18)' },
}

export const defaultProfile: UserProfile = {
  name: '林未',
  role: '主编剧 / 制片人',
}

export const defaultSettings: AppSettings = {
  defaultFormat: '竖屏',
  autoSave: true,
  aiTone: '专业',
  accent: 'amber',
}

export function cloneSeedProjects(): Project[] {
  return JSON.parse(JSON.stringify(seedProjects)) as Project[]
}

export function createDefaultData(): AppData {
  return {
    projects: cloneSeedProjects(),
    profile: defaultProfile,
    settings: defaultSettings,
    version: 1,
  }
}

export function loadData(): AppData {
  try {
    const raw = localStorage.getItem(STORAGE_KEY)
    if (!raw) return createDefaultData()
    const parsed = JSON.parse(raw) as Partial<AppData>
    if (!Array.isArray(parsed.projects)) return createDefaultData()
    return {
      projects: parsed.projects as Project[],
      profile: { ...defaultProfile, ...(parsed.profile ?? {}) },
      settings: { ...defaultSettings, ...(parsed.settings ?? {}) },
      version: 1,
    }
  } catch {
    return createDefaultData()
  }
}

export function saveData(data: AppData): void {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(data))
  } catch {
    // Storage can be unavailable in private mode; the UI remains usable in memory.
  }
}

export function applyAccent(accent: AppSettings['accent']): void {
  const value = accentMap[accent] ?? accentMap.amber
  const root = document.documentElement
  root.style.setProperty('--accent', value.color)
  root.style.setProperty('--accent-soft', value.soft)
  root.style.setProperty('--accent-glow', value.glow)
}

export function parseBackup(raw: string): Project[] {
  const parsed = JSON.parse(raw) as unknown
  const candidates = Array.isArray(parsed)
    ? parsed
    : parsed && typeof parsed === 'object' && 'projects' in parsed
      ? (parsed as { projects: unknown }).projects
      : null
  if (!Array.isArray(candidates)) throw new Error('备份文件中没有项目数据')
  const projects = candidates.filter(isProject)
  if (!projects.length) throw new Error('备份文件中没有可用的项目')
  return projects
}

function isProject(value: unknown): value is Project {
  if (!value || typeof value !== 'object') return false
  const project = value as Partial<Project>
  return (
    typeof project.id === 'string' &&
    typeof project.title === 'string' &&
    Array.isArray(project.episodes) &&
    Array.isArray(project.scenes) &&
    Array.isArray(project.characters) &&
    Array.isArray(project.shots)
  )
}
