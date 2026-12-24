import type { CoverTheme, EpisodeStatus, ProjectStatus, ShotStatus } from '../types'

export const genreOptions = [
  '民国',
  '悬疑',
  '爱情',
  '都市',
  '女性',
  '甜宠',
  '古装',
  '喜剧',
  '美食',
  '重生',
  '复仇',
  '科幻',
  '奇幻',
  '逆袭',
]

export const coverArtThemes: { id: CoverTheme; label: string }[] = [
  { id: 'noir', label: '雨夜电影' },
  { id: 'blossom', label: '都市柔光' },
  { id: 'lantern', label: '古装烟火' },
  { id: 'cyber', label: '霓虹科幻' },
  { id: 'desert', label: '落日情绪' },
  { id: 'ink', label: '东方水墨' },
]

export const projectStatuses: ProjectStatus[] = [
  '构思中',
  '开发中',
  '筹备中',
  '拍摄中',
  '已完成',
]

export const episodeStatuses: EpisodeStatus[] = ['大纲', '剧本', '分镜', '完成']

export const shotStatuses: ShotStatus[] = ['待分镜', '已确认', '已拍摄']

export const shotSizes = ['大远景', '远景', '全景', '中景', '近景', '特写', '大特写']

export const cameraAngles = ['平视', '俯拍', '仰拍', '侧拍', '过肩', '双人侧拍', '主观视角']

export const cameraMoves = ['固定', '缓慢推近', '微推', '拉远', '横移', '跟拍', '手持', '环绕']

export const timeOfDayOptions = ['日', '夜', '清晨', '黄昏', '深夜', '日 / 雨', '夜 / 暴雨', '清晨 / 雾']
