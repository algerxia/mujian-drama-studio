export interface NovelBrief {
  id: string
  title: string
  author: string
  synopsis: string
  char_count: number
  chapter_count: number
  status: string
  progress: number
  error: string
  source_filename: string
  is_generated?: boolean
  source_novel_ids?: string[]
  generation_meta?: Record<string, unknown>
  created_at: string
  updated_at: string
  entity_count: number
  event_count: number
  chunk_count: number
}

export interface Entity {
  id: string
  novel_id?: string
  type: string
  name: string
  aliases: string[]
  description: string
  attributes?: Record<string, unknown>
  appearance?: Appearance
  first_chapter: number
  last_chapter: number
  importance: number
}

export interface WorldEvent {
  id: string
  novel_id?: string
  chapter_index: number
  order_index: number
  title: string
  summary: string
  location: string
  time_label: string
  participants: string[]
  satisfaction_tag?: string
  conflict_weight?: number
}

export interface Fact {
  id: string
  subject_id: string
  subject: string
  predicate: string
  object_id: string
  object: string
  chapter: number
  confidence: number
  evidence: string
  satisfaction_tag?: string
  conflict_weight?: number
}

export interface World {
  novel: NovelBrief
  entities: Entity[]
  grouped: Record<string, Entity[]>
  events: WorldEvent[]
  facts: Fact[]
}

export interface GraphNode {
  id: string
  name: string
  type: string
  description: string
  importance: number
  first_chapter: number
  chapter_index?: number
  location?: string
  time_label?: string
  satisfaction_tag?: string
  conflict_weight?: number
}

export interface GraphEdge {
  source: string
  target: string
  type: string
  description: string
  satisfaction_tag?: string
  conflict_weight?: number
}

export interface GraphData {
  nodes: GraphNode[]
  edges: GraphEdge[]
}

export interface DialogueLine {
  id?: string
  character: string
  parenthetical: string
  text: string
  kind?: 'spoken' | 'inner' | 'voiceover'
}

export interface Shot {
  id: string
  episode_id: string
  scene_id: string
  no: number
  size: string
  angle: string
  movement: string
  duration: number
  description: string
  dialogue: string
  sfx: string
  image_prompt: string
  video_prompt: string
  status: string
  image_url: string
  end_image_url?: string
  video_url: string
  audio_url: string
}

export interface Scene {
  id: string
  no: number
  title: string
  interior: string
  location: string
  time_of_day: string
  action: string
  dialogue: DialogueLine[]
  notes: string
  shots: Shot[]
}

export interface CinematicPromptReference {
  label: string
  type: string
  name: string
  asset_id: string
  image_url: string
  audio_url?: string
  voice?: string
  display_name?: string
  instruct?: string
}

export interface CinematicPromptShot {
  no: number
  scene_no: number
  scene_title: string
  duration_sec: number
  prompt: string
}

export interface CinematicPromptGroup {
  no: number
  title: string
  scene_id?: string
  scene_no?: number
  scene_title?: string
  location?: string
  start_sec: number
  end_sec: number
  duration_sec: number
  shot_numbers: number[]
  references: CinematicPromptReference[]
  segments?: string[]
  shots?: CinematicPromptShot[]
  prompt: string
}

export interface VideoGeneration {
  shot_id: string
  shot_no: number
  shot_duration?: number
  video_url: string
  provider: string
  model: string
  endpoint: string
  task_id: string
  status: string
  resolution: string
  duration: string | number
  reference_image_count: number
  reference_image_role?: string
  reference_audio_names: string[]
  prompt: string
  request: Record<string, unknown>
  response: Record<string, unknown>
  log_source?: string
}

export interface StoryboardGridResult {
  panels: number
  style: string
  style_label: string
  characters_setting: string
  beats: { no: number; camera: string; action: string }[]
  prompt: string
  model?: string
  created_at?: string
}

export interface BgmTrack {
  id: string
  title: string
  category: string
  duration: number
  url: string
  source_url?: string
}

export interface BgmLibrary {
  source?: {
    bvid?: string
    title?: string
    owner?: string
    url?: string
    note?: string
  }
  categories: string[]
  tracks: BgmTrack[]
  count?: number
}

export interface CourseEngine {
  provider: string
  model: string
  label: string
  short: string
  resolution: string
}

export interface CourseNodeLog {
  node_no: number
  shot_nos: number[]
  duration: number
  prompt: string
  provider: string
  model: string
  request: Record<string, unknown>
  response: Record<string, unknown>
  video_url?: string
}

export interface CourseNode {
  no: number
  shot_nos: number[]
  duration: number
  group_url?: string
  video_url?: string
  status?: string
  error?: string
  elapsed_sec?: number
  reference_count?: number
  task_id?: string
}

export interface Episode {
  id: string
  number: number
  title: string
  summary: string
  hook: string
  cliffhanger: string
  status: string
  duration_sec: number
  cinematic_prompts?: CinematicPromptGroup[]
  cinematic_review?: ScriptReviewReport | null
  scenes: Scene[]
  shots_count: number
  final_url: string
  subtitle_url: string
  final_meta: Record<string, unknown>
  video_generations?: VideoGeneration[]
  storyboard_grids?: Record<string, StoryboardGridResult>
  course_nodes?: CourseNode[]
  course_node_logs?: CourseNodeLog[]
  course_engine?: CourseEngine
  bgm_track_id?: string
  bgm_volume?: number
  bgm_track?: Partial<BgmTrack>
}

export interface EpisodePlanBeat {
  event_id: string
  chapter: number
  title: string
  summary?: string
  satisfaction_tag: string
  conflict_weight: number
  order_index?: number
}

export interface EpisodePlanItem {
  number: number
  duration_sec: number
  chapters: number[]
  title: string
  summary: string
  beats: EpisodePlanBeat[]
}

export interface AutoPlanResponse {
  episodes: EpisodePlanItem[]
  meta: {
    total_events: number
    selected_beats: number
    total_chapters: number
    selected_chapters: number
    dropped_chapters: number
    min_conflict_weight: number
    max_beats_per_chapter: number
    target_min_sec: number
    target_max_sec: number
    episode_count: number
    total_duration_sec: number
    average_duration_sec: number
  }
}

export interface Project {
  id: string
  novel_id: string
  novel_title: string
  title: string
  subtitle: string
  logline: string
  synopsis: string
  style: string
  format: string
  aspect_ratio: string
  status: string
  episodes_planned: number
  episode_duration: number
  episode_plan?: EpisodePlanItem[]
  cover: string
  created_at: string
  updated_at: string
  episodes: Episode[]
}

export interface Job {
  id: string
  type: string
  status: string
  progress: number
  message: string
  payload: Record<string, unknown>
  result: Record<string, unknown>
  error: string
  project_id: string
  novel_id: string
  parent_job_id?: string
  resumed_by?: string
  resumable?: boolean
  created_at: string
  updated_at: string
}

export interface HealthService {
  ok: boolean
  url?: string
  error?: string
  models?: string[]
  bin?: string
  uri?: string
}

export interface StorySkill {
  id: string
  name: string
  category: string
  summary: string
  rules: string[]
  checks: string[]
  failure_modes: string[]
  stages: string[]
}

export interface SkillLibrary {
  source: string
  skill_count: number
  enabled: boolean
  profiles: Record<string, { label: string; skill_ids: string[]; count: number }>
  skills: StorySkill[]
}

export interface NovelSkillLibrary {
  source: string
  skill_count: number
  profiles: Record<string, { label: string; skill_ids: string[]; count: number }>
  skills: StorySkill[]
}

export interface ScriptReviewIssue {
  scene_no?: number
  shot_no?: number | null
  skill: string
  severity: string
  problem: string
  fix: string
}

export interface ScriptReviewReport {
  overall_score: number
  pass: boolean
  strengths: string[]
  issues: ScriptReviewIssue[]
  priority_fix: string
  reviewer_note?: string
}

export interface ScriptReviewResponse {
  episode_id: string
  episode_number: number
  title: string
  review: ScriptReviewReport
}

export interface ReactIteration {
  iteration: number
  action: string
  score: number
  pass: boolean
  priority_fix: string
  review: ScriptReviewReport
}

export interface ReactRunResult {
  episode_id: string
  episode_number: number
  title: string
  max_iterations: number
  iterations_count: number
  final_score: number
  final_pass: boolean
  accepted: boolean
  stop_reason: string
  iterations: ReactIteration[]
  final_review: ScriptReviewReport
}

export interface AppearanceNovel {
  gender?: string
  age?: string
  face?: string
  hair?: string
  build?: string
  clothing?: string
  features?: string[]
  summary?: string
  summary_en?: string
  evidence?: string[]
  has_description?: boolean
}

export interface AppearanceInferred {
  role_zh?: string
  role_en?: string
  gender?: string
  age?: string
  face?: string
  hair?: string
  build?: string
  features?: string[]
  summary?: string
  summary_plain?: string
  summary_en?: string
  summary_plain_en?: string
  clothing_winter?: string
  clothing_summer?: string
  note?: string
  manual?: boolean
  [key: string]: unknown
}

export interface Appearance {
  novel?: AppearanceNovel
  inferred?: AppearanceInferred
  source?: string
  updated_at?: string
}

export interface StoryAsset {
  id: string
  project_id: string
  novel_id: string
  episode_id: string
  type: 'character' | 'location' | 'prop'
  name: string
  entity_id: string
  description: string
  appearance?: Appearance
  prompt: string
  status: string
  image_url: string
  details: Record<string, any>
  created_at: string
  updated_at: string
}

export interface AssetLibraryData {
  items: StoryAsset[]
  grouped: { character?: StoryAsset[]; location?: StoryAsset[]; prop?: StoryAsset[] }
  stats: { total: number; ready: number; pending: number; character: number; location: number; prop: number }
  synced?: Record<string, number>
}

export interface Health {
  services: Record<string, HealthService>
  runtime: Record<string, any>
}

export interface DashboardData {
  stats: Record<string, number>
  entity_types: Record<string, number>
  recent_novels: NovelBrief[]
  recent_projects: Project[]
  recent_jobs: Job[]
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const res = await fetch(`/api${path}`, options)
  if (!res.ok) {
    let detail = `${res.status} ${res.statusText}`
    try {
      const data = await res.json()
      if (data?.detail) detail = typeof data.detail === 'string' ? data.detail : JSON.stringify(data.detail)
    } catch {
      /* ignore */
    }
    throw new Error(detail)
  }
  return (await res.json()) as T
}

const json = (body: unknown): RequestInit => ({
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify(body),
})

export const api = {
  health: () => request<Health>('/health'),
  dashboard: () => request<DashboardData>('/dashboard'),
  skills: () => request<SkillLibrary>('/skills'),

  bgm: () => request<BgmLibrary>('/bgm'),
  setEpisodeBgm: (projectId: string, number: number, body: { track_id: string | null; volume?: number }) =>
    request<{ ok: boolean; bgm_track_id: string; bgm_volume: number }>(`/projects/${projectId}/episodes/${number}/bgm`, json(body)),
  novels: () => request<NovelBrief[]>('/novels'),
  novel: (id: string) => request<NovelBrief & { chapters: { id: string; index: number; title: string; char_count: number }[] }>(`/novels/${id}`),
  uploadNovel: (form: FormData) => request<{ novel: NovelBrief; job: Job }>('/novels/upload', { method: 'POST', body: form }),
  uploadNovelBatch: (form: FormData) =>
    request<{
      imported: { filename: string; novel: NovelBrief; job: Job }[]
      failed: { filename: string; error: string }[]
      total: number
    }>('/novels/upload-batch', { method: 'POST', body: form }),
  createNovelText: (body: { title: string; author: string; text: string }) => request<{ novel: NovelBrief; job: Job }>('/novels/text', json(body)),
  generateNovel: (body: {
    source_novel_ids: string[]
    target_chars?: number
    chapter_count?: number | null
    title?: string
    author?: string
    genre?: string
    premise?: string
    extra_prompt?: string
    auto_analyze?: boolean
  }) => request<Job>('/novels/generate', json(body)),
  novelSkills: () => request<NovelSkillLibrary>('/novel-skills'),
  isolationAudit: () => request<Record<string, any>>('/isolation/audit'),
  deleteNovel: (id: string) => request<{ ok: boolean }>(`/novels/${id}`, { method: 'DELETE' }),
  ingestNovel: (id: string, body: { quick?: boolean; chapter_limit?: number | null; skip_extract?: boolean }) =>
    request<Job>(`/novels/${id}/ingest`, json(body)),
  world: (id: string) => request<World>(`/novels/${id}/world`),
  graph: (id: string) => request<GraphData>(`/novels/${id}/graph`),
  entity: (id: string, entityId: string) =>
    request<{
      entity: Entity | Record<string, any>
      connections: {
        node_id: string
        name: string
        relation: string
        description: string
        type?: string
        satisfaction_tag?: string
        conflict_weight?: number
      }[]
    }>(`/novels/${id}/entities/${entityId}`),
  search: (id: string, q: string) =>
    request<{ query: string; results: { chunk_id: string; chapter_index: number; chapter_title: string; text: string; score: number }[]; warning: string }>(`/novels/${id}/search?q=${encodeURIComponent(q)}&limit=8`),
  chapter: (id: string, index: number) => request<{ id: string; index: number; title: string; content: string }>(`/novels/${id}/chapters/${index}`),

  projects: () => request<Project[]>('/projects'),
  project: (id: string) => request<Project>(`/projects/${id}`),
  createProject: (body: {
    novel_id: string
    title?: string
    style?: string
    format?: string
    episodes_planned?: number
    episode_duration?: number
    auto_plan?: boolean
  }) => request<Project>('/projects', json(body)),
  autoPlan: (novelId: string) => request<AutoPlanResponse>(`/novels/${novelId}/auto-plan`),
  patchProject: (id: string, body: Record<string, unknown>) =>
    request<Project>(`/projects/${id}`, { method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }),
  deleteProject: (id: string) => request<{ ok: boolean }>(`/projects/${id}`, { method: 'DELETE' }),
  reviewScript: (id: string, number: number) => request<ScriptReviewResponse>(`/projects/${id}/episodes/${number}/review`, { method: 'POST' }),
  cinematicPrompts: (id: string, number: number, body: { revise?: boolean } = {}) =>
    request<Job>(`/projects/${id}/episodes/${number}/cinematic-prompts`, json(body)),
  reviewCinematic: (id: string, number: number) =>
    request<{ episode_id: string; episode_number: number; title: string; review: ScriptReviewReport }>(
      `/projects/${id}/episodes/${number}/cinematic-review`,
      { method: 'POST' },
    ),
  scriptExtra: (id: string, number: number, openingHook = '') =>
    request<{ episode_number: number; extra_prompt: string; source: string }>(
      `/projects/${id}/script-extra?episode_number=${number}${openingHook ? `&opening_hook=${encodeURIComponent(openingHook)}` : ''}`,
    ),
  startScript: (id: string, body: { episode_number: number; extra_prompt?: string; opening_hook?: string }) =>
    request<Job>(`/projects/${id}/script`, json(body)),
  scriptReact: (
    id: string,
    body: {
      episode_number: number
      extra_prompt?: string
      opening_hook?: string
      start_from_existing?: boolean
      max_iterations?: number
      initial_review?: ScriptReviewReport | null
    },
  ) => request<Job>(`/projects/${id}/script-react`, json(body)),
  startRender: (id: string, number: number, body: { with_videos?: boolean; force?: boolean; video_limit?: number | null }) =>
    request<Job>(`/projects/${id}/episodes/${number}/render`, json(body)),
  episodeVideos: (id: string, number: number, body: { force?: boolean; video_limit?: number | null }) =>
    request<Job>(`/projects/${id}/episodes/${number}/videos`, json(body)),
  courseVideos: (id: string, number: number, body: { force?: boolean } = {}) =>
    request<Job>(`/projects/${id}/episodes/${number}/course-videos`, json(body)),
  assemble: (id: string, number: number) =>
    request<Job>(`/projects/${id}/episodes/${number}/assemble`, { method: 'POST' }),
  assets: (projectId: string) => request<AssetLibraryData>(`/projects/${projectId}/assets`),
  syncAssets: (projectId: string, number?: number) =>
    request<AssetLibraryData>(`/projects/${projectId}/assets/sync${number ? `?number=${number}` : ''}`, { method: 'POST' }),
  linkAssets: (projectId: string) =>
    request<AssetLibraryData & { link: { assets: number; linked_postgres: number; graph: string; graph_error?: string } }>(
      `/projects/${projectId}/assets/link`,
      { method: 'POST' },
    ),
  generateAsset: (assetId: string, force = true) =>
    request<Job>(`/assets/${assetId}/generate?force=${force ? 'true' : 'false'}`, { method: 'POST' }),
  generateProjectAssets: (projectId: string, body: { force?: boolean; types?: string[]; asset_ids?: string[] }) =>
    request<Job>(`/projects/${projectId}/assets/generate`, json(body)),
  designProjectVoices: (projectId: string, body: { force?: boolean }) =>
    request<Job>(`/projects/${projectId}/voices/design`, json(body)),
  designAssetVoice: (assetId: string, force = true) =>
    request<Job>(`/assets/${assetId}/voice/design?force=${force ? 'true' : 'false'}`, { method: 'POST' }),
  analyzeTimeline: (projectId: string) =>
    request<{ assets_analyzed: number; variants: number; by_type: Record<string, number> }>(
      `/projects/${projectId}/timeline/analyze`,
      { method: 'POST' },
    ),
  generateTimelineVariants: (projectId: string, body: { force?: boolean; asset_ids?: string[] }) =>
    request<Job>(`/projects/${projectId}/timeline/generate`, json(body)),
  deleteAsset: (assetId: string) => request<{ ok: boolean }>(`/assets/${assetId}`, { method: 'DELETE' }),
  backfillAppearance: (novelId: string) =>
    request<Job>(`/novels/${novelId}/appearance/backfill`, { method: 'POST' }),

  patchShot: (shotId: string, body: Record<string, unknown>) =>
    request<Shot>(`/shots/${shotId}`, { method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }),
  shotAction: (shotId: string, action: 'image' | 'video' | 'audio') =>
    request<Job>(`/shots/${shotId}/${action}`, { method: 'POST' }),
  shotEndFrame: (shotId: string) =>
    request<Job>(`/shots/${shotId}/end-frame`, { method: 'POST' }),
  storyboardGrid: (projectId: string, number: number, body: { panels: 9 | 25; style?: string }) =>
    request<StoryboardGridResult>(`/projects/${projectId}/episodes/${number}/storyboard-grid`, json(body)),

  jobs: (params?: { project_id?: string; novel_id?: string; limit?: number }) => {
    const q = new URLSearchParams()
    if (params?.project_id) q.set('project_id', params.project_id)
    if (params?.novel_id) q.set('novel_id', params.novel_id)
    q.set('limit', String(params?.limit ?? 60))
    return request<Job[]>(`/jobs?${q.toString()}`)
  },
  job: (id: string) => request<Job>(`/jobs/${id}`),
  resumeJob: (id: string) => request<Job>(`/jobs/${id}/resume`, { method: 'POST' }),
  cancelJob: (id: string) => request<Job>(`/jobs/${id}/cancel`, { method: 'POST' }),

  settings: () => request<{ defaults: Record<string, any>; runtime: Record<string, any> }>('/settings'),
  saveSettings: (values: Record<string, unknown>) =>
    request<{ runtime: Record<string, any> }>('/settings', { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ values }) }),
}

export function formatTime(iso: string): string {
  if (!iso) return ''
  try {
    return new Date(iso).toLocaleString('zh-CN', { month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' })
  } catch {
    return iso
  }
}

export function jobLabel(type: string): string {
  const map: Record<string, string> = {
    ingest: '小说导入与图谱抽取',
    generate_novel: '生成原创融合小说',
    cinematic_prompts: '生成导演级镜头提示词',
    script: '剧本与分镜生成',
    script_react: 'ReAct 生成 / 技能审查 / 自动调优',
    render_episode: '整集视频制作',
    assemble: '后期合成',
    generate_image: '分镜出图',
    generate_end_frame: '镜头尾帧',
    generate_video: '图生视频',
    generate_course_videos: '课程节点视频（Seedance 2.5）',
    generate_videos: '整集视频生成',
    generate_audio: '配音合成',
    generate_asset: '生成素材设定图',
    generate_assets: '批量生成素材设定图',
    timeline_generate: '按时间线生成年龄 / 状态变体',
    voice_design: '设计角色音色与试听',
    voice_design_all: '批量设计角色音色与试听',
    appearance_backfill: '从小说提取人物样貌',
  }
  return map[type] || type
}

export function statusLabel(s: string): string {
  const map: Record<string, string> = {
    uploaded: '待处理',
    processing: '处理中',
    ready: '已就绪',
    failed: '失败',
    queued: '排队中',
    running: '运行中',
    succeeded: '已完成',
    cancelled: '已中断',
    interrupted: '已中断',
  }
  return map[s] || s
}
