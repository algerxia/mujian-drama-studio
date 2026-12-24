export type ProjectStatus = '构思中' | '开发中' | '筹备中' | '拍摄中' | '已完成'
export type EpisodeStatus = '大纲' | '剧本' | '分镜' | '完成'
export type ShotStatus = '待分镜' | '已确认' | '已拍摄'
export type CoverTheme = 'noir' | 'blossom' | 'lantern' | 'cyber' | 'desert' | 'ink'
export type Format = '竖屏' | '横屏'
export type StudioTab = 'overview' | 'bible' | 'characters' | 'episodes' | 'script' | 'storyboard'

export interface DialogueLine {
  id: string
  character: string
  parenthetical?: string
  text: string
  /** spoken=真实开口；inner=人物内心OS（画外音、不对口型）；voiceover=画外音/旁白 */
  kind?: 'spoken' | 'inner' | 'voiceover'
}

export interface Character {
  id: string
  name: string
  role: string
  age: string
  identity: string
  appearance: string
  personality: string
  want: string
  fear: string
  secret: string
  arc: string
  quote: string
  color: string
}

export interface Episode {
  id: string
  number: number
  title: string
  summary: string
  hook: string
  cliffhanger: string
  status: EpisodeStatus
  durationSec: number
}

export interface Scene {
  id: string
  episodeId: string
  no: number
  title: string
  interior: '内' | '外'
  location: string
  timeOfDay: string
  action: string
  dialogue: DialogueLine[]
  notes: string
}

export interface Shot {
  id: string
  episodeId: string
  sceneId: string
  no: number
  size: string
  angle: string
  movement: string
  duration: number
  description: string
  dialogue: string
  sfx: string
  status: ShotStatus
}

export interface StoryBible {
  theme: string
  world: string
  conflict: string
  audience: string
  tone: string
  visualStyle: string
  sellingPoints: string[]
  keywords: string[]
}

export interface Activity {
  id: string
  type: 'script' | 'character' | 'outline' | 'shot' | 'create'
  text: string
  time: string
}

export interface Project {
  id: string
  title: string
  subtitle: string
  logline: string
  synopsis: string
  genres: string[]
  format: Format
  episodesPlanned: number
  episodeDuration: number
  status: ProjectStatus
  progress: number
  cover: CoverTheme
  bible: StoryBible
  characters: Character[]
  episodes: Episode[]
  scenes: Scene[]
  shots: Shot[]
  notes: string
  createdAt: string
  updatedAt: string
  activity: Activity[]
}

export interface TemplateBeat {
  label: string
  text: string
}

export interface DramaTemplate {
  id: string
  title: string
  category: string
  subtitle: string
  description: string
  genres: string[]
  episodes: number
  duration: number
  cover: CoverTheme
  hook: string
  beats: TemplateBeat[]
  characters: string[]
}

export interface UserProfile {
  name: string
  role: string
}

export interface AppSettings {
  defaultFormat: Format
  autoSave: boolean
  aiTone: '专业' | '犀利' | '温柔'
  accent: 'amber' | 'coral' | 'teal' | 'violet'
}

export interface AppData {
  projects: Project[]
  profile: UserProfile
  settings: AppSettings
  version: number
}
