import type {
  Character,
  CoverTheme,
  DialogueLine,
  Episode,
  Format,
  Project,
  Scene,
  Shot,
  StoryBible,
} from '../types'
import { nextSceneNo, nextShotNo, nowISO, uid } from './utils'

export interface NewProjectInput {
  title: string
  idea: string
  genres: string[]
  episodesPlanned: number
  episodeDuration: number
  format: Format
  cover: CoverTheme
}

export type AITask = 'synopsis' | 'characters' | 'episodes' | 'hook' | 'scene' | 'pitch'

export interface AIResult {
  task: AITask
  title: string
  content: string
  applyLabel: string
}

const coverByGenre: Record<string, CoverTheme> = {
  民国: 'noir',
  悬疑: 'noir',
  都市: 'blossom',
  女性: 'blossom',
  甜宠: 'desert',
  情感: 'desert',
  古装: 'lantern',
  喜剧: 'lantern',
  美食: 'lantern',
  科幻: 'cyber',
  奇幻: 'cyber',
  重生: 'ink',
  复仇: 'ink',
}

export function coverFromGenres(genres: string[]): CoverTheme {
  for (const genre of genres) {
    if (coverByGenre[genre]) return coverByGenre[genre]
  }
  return 'ink'
}

const namePools: Record<string, { lead: string; coLead: string; rival: string }> = {
  民国: { lead: '沈砚秋', coLead: '陆景明', rival: '宋伯年' },
  古装: { lead: '姜照月', coLead: '裴行之', rival: '柳含烟' },
  都市: { lead: '林见夏', coLead: '周予川', rival: '苏曼青' },
  科幻: { lead: '周野', coLead: '林雾', rival: '零点系统' },
  甜宠: { lead: '姜晚', coLead: '傅沉', rival: '林西西' },
  奇幻: { lead: '许多栗', coLead: '墨言', rival: '白桃' },
  重生: { lead: '沈照月', coLead: '萧彻', rival: '沈夫人' },
}

function pickNames(genres: string[]) {
  const key = Object.keys(namePools).find((item) => genres.some((genre) => genre.includes(item)))
  return key ? namePools[key] : { lead: '林晚星', coLead: '周叙白', rival: '宋昭' }
}

function genreLine(genres: string[]): string {
  return genres.length ? genres.join(' · ') : '剧情'
}

function genreTone(genres: string[]): { tone: string; visual: string } {
  if (genres.some((genre) => ['民国', '悬疑'].includes(genre))) {
    return {
      tone: '冷峻、克制、潮湿；在极致的压迫里留一点体温',
      visual: '低饱和青灰 + 钨丝暖光，大量雨夜、窗影与特写，竖屏构图强调人物距离。',
    }
  }
  if (genres.some((genre) => ['古装', '喜剧', '美食'].includes(genre))) {
    return {
      tone: '明快、烟火气、包袱密集；爽点来自专业降维打击',
      visual: '暖橘灯笼 + 青绿街市，食物特写要有锅气；竖屏多用中景与手部动作。',
    }
  }
  if (genres.some((genre) => ['科幻', '奇幻', '循环'].includes(genre))) {
    return {
      tone: '冷冽、孤独、诗意；在高概念里留一点浪漫',
      visual: '冷蓝霓虹 + 大雾，单一暖光作为情绪出口；强调城市空镜与声音设计。',
    }
  }
  return {
    tone: '轻盈、真实、微酸；笑点来自生活，情绪留白多于台词',
    visual: '自然光 + 胶片颗粒，城市空镜与人物近景交替，保持呼吸感与生活质感。',
  }
}

export function buildProject(input: NewProjectInput): Project {
  const names = pickNames(input.genres)
  const tone = genreTone(input.genres)
  const idea = input.idea.trim() || '一个普通人被命运推着向前，却发现所有偶然都是精心安排。'
  const title = input.title.trim() || '未命名故事'
  const cover = input.cover || coverFromGenres(input.genres)
  const now = nowISO()
  const episodeCount = Math.min(3, input.episodesPlanned)

  const bible: StoryBible = {
    theme: `如果真相会改变你拥有的一切，你还会不会继续追问？`,
    world: `故事发生在${genreLine(input.genres)}的世界里。${idea.replace(/。$/, '')}——这句话是整部剧的起点，也是所有人物的困局。`,
    conflict: `${names.lead}想守住自己相信的东西，${names.coLead}却必须用相反的方式保护她/他。${names.rival}在两人之间布下无法拒绝的条件。`,
    audience: '18–35 岁，喜欢强钩子、快节奏与人物拉扯的短剧观众',
    tone: tone.tone,
    visualStyle: tone.visual,
    sellingPoints: ['开场即钩子', '每集一次关系逆转', '强情绪留白', '适合竖屏的特写表演'],
    keywords: input.genres.length ? input.genres : ['剧情', '反转'],
  }

  const characters: Character[] = [
    {
      id: uid('c'),
      name: names.lead,
      role: '主角',
      age: '27',
      identity: '故事的核心视角人物',
      appearance: '清瘦、目光坚定，习惯在紧张时握紧右手。',
      personality: '聪明、倔强、重情义；越在意的人，越不肯好好说话。',
      want: '查清一个被所有人刻意回避的真相。',
      fear: '自己一直相信的人，才是谎言的开始。',
      secret: `${names.coLead}与这件事的关联，远比想象中更深。`,
      arc: '从只想赢，到明白自己真正想守住的是什么。',
      quote: '我不是不信你，我是不信这件事会这么简单。',
      color: '#c6a46a',
    },
    {
      id: uid('c'),
      name: names.coLead,
      role: '对手 / 情感线',
      age: '30',
      identity: '与主角立场相反的关键人物',
      appearance: '衣着克制、姿态从容，很少让人看出情绪。',
      personality: '冷静、周到、危险；习惯替别人做决定。',
      want: '把局面控制在所有人都能活下去的范围里。',
      fear: '真相揭开后，自己会失去最重要的人。',
      secret: '七年前那件事，他/她不是旁观者。',
      arc: '从替对方选择，到把选择权交还。',
      quote: '有些真相，活着的人承受不起。',
      color: '#657f83',
    },
    {
      id: uid('c'),
      name: names.rival,
      role: '反派',
      age: '48',
      identity: '掌控规则的上位者',
      appearance: '体面、温和，笑意从不达眼底。',
      personality: '优雅、耐心、残忍；把秩序看得比个体重要。',
      want: '让所有证据永远沉底。',
      fear: '失去对局面的控制。',
      secret: '主角追查的真相，正是他/她亲手埋下的。',
      arc: '从棋手到棋子，被自己维护的规则反噬。',
      quote: '这世界需要的是秩序，不是真相。',
      color: '#7e5d5a',
    },
  ]

  const episodeTitles = ['裂缝', '旧人', '第一笔代价']
  const episodes: Episode[] = Array.from({ length: episodeCount }, (_, index) => ({
    id: uid('e'),
    number: index + 1,
    title: episodeTitles[index] ?? `第 ${index + 1} 次选择`,
    summary:
      index === 0
        ? `${names.lead}在一次看似寻常的相遇里，发现了一个不该存在的细节。${idea.replace(/。$/, '')}`
        : `${names.lead}试图沿着上一条线索往前走，却被${names.rival}抢先一步。${names.coLead}给出一个无法拒绝的交换条件。`,
    hook:
      index === 0
        ? `细节背后，牵出${names.coLead}不愿被提起的过去。`
        : `一个本不该出现的人，出现在最安全的地方。`,
    cliffhanger:
      index === 0
        ? `${names.coLead}：别再查了，下一次我不会再拦你。`
        : `${names.lead}：你早就知道，对吗？`,
    status: '大纲',
    durationSec: input.episodeDuration,
  }))

  const firstEpisode = episodes[0]
  const openingLines: DialogueLine[] = [
    { id: uid('l'), character: names.lead, text: '你早就知道，对吗？' },
    { id: uid('l'), character: names.coLead, text: '知道什么？' },
    { id: uid('l'), character: names.lead, text: '知道我为什么会在这里。' },
    { id: uid('l'), character: names.coLead, text: '……你只需要知道，现在走，还来得及。', parenthetical: '移开视线' },
  ]
  const scenes: Scene[] = [
    {
      id: uid('s'),
      episodeId: firstEpisode.id,
      no: 1,
      title: '开场',
      interior: '内',
      location: '主场景 · 内室',
      timeOfDay: '夜',
      action: `一盏灯亮着。${names.lead}推门进来，身上还带着外面的寒气。桌上放着一件不该出现在这里的东西。${names.coLead}站在窗边，没有回头。`,
      dialogue: openingLines,
      notes: '前 3 秒先给物件特写，再给人物反应。不要用旁白解释设定。',
    },
  ]
  const shots: Shot[] = [
    {
      id: uid('sh'),
      episodeId: firstEpisode.id,
      sceneId: scenes[0].id,
      no: 1,
      size: '特写',
      angle: '俯拍',
      movement: '缓慢推近',
      duration: 4,
      description: '桌上那只物件，被灯光切出一半阴影。',
      dialogue: '',
      sfx: '环境底噪',
      status: '待分镜',
    },
    {
      id: uid('sh'),
      episodeId: firstEpisode.id,
      sceneId: scenes[0].id,
      no: 2,
      size: '中景',
      angle: '过肩',
      movement: '固定',
      duration: 5,
      description: `${names.lead}停在门口，没有往里走。`,
      dialogue: '你早就知道，对吗？',
      sfx: '门轴轻响',
      status: '待分镜',
    },
    {
      id: uid('sh'),
      episodeId: firstEpisode.id,
      sceneId: scenes[0].id,
      no: 3,
      size: '近景',
      angle: '平视',
      movement: '微推',
      duration: 4,
      description: `${names.coLead}侧过脸，表情藏在光外。`,
      dialogue: '现在走，还来得及。',
      sfx: '心跳声',
      status: '待分镜',
    },
  ]

  return {
    id: uid('p'),
    title,
    subtitle: genreLine(input.genres),
    logline: idea,
    synopsis: `${idea}\n\n${names.lead}以为这只是一次偶然，直到发现所有线索都指向同一个名字：${names.coLead}。两个人一个要真相，一个要掩盖真相，却在一次次交锋里发现，他们想保护的是同一样东西。\n\n当${names.rival}把最后一张底牌摊在桌上，${names.lead}必须做一个选择：说出真相，还是留住眼前的人。`,
    genres: input.genres,
    format: input.format,
    episodesPlanned: input.episodesPlanned,
    episodeDuration: input.episodeDuration,
    status: '构思中',
    progress: 18,
    cover,
    bible,
    characters,
    episodes,
    scenes,
    shots,
    notes: '先确定第一集最后 5 秒的卡点，再倒推整集的信息释放节奏。',
    createdAt: now,
    updatedAt: now,
    activity: [
      {
        id: uid('a'),
        type: 'create',
        text: `创建项目《${title}》`,
        time: '刚刚',
      },
      {
        id: uid('a'),
        type: 'character',
        text: '生成了 3 个核心人物与第 1 集场景',
        time: '刚刚',
      },
    ],
  }
}

export function projectLead(project: Project): Character | undefined {
  return project.characters.find((character) => character.role.includes('女主角')) ?? project.characters[0]
}

export function projectCoLead(project: Project): Character | undefined {
  return (
    project.characters.find((character) => character.role.includes('男主角')) ??
    project.characters.find((character) => character.role !== '反派') ??
    project.characters[1]
  )
}

export function projectRival(project: Project): Character | undefined {
  return project.characters.find((character) => character.role.includes('反派')) ?? project.characters[2]
}

function episodeContext(project: Project, episodeId?: string): Episode {
  return project.episodes.find((episode) => episode.id === episodeId) ?? project.episodes[0]
}

export function generateSynopsis(project: Project): AIResult {
  const lead = projectLead(project)?.name ?? '主角'
  const coLead = projectCoLead(project)?.name ?? '另一个人'
  const rival = projectRival(project)?.name ?? '幕后之人'
  const genre = genreLine(project.genres)
  const content = [
    `**《${project.title}》· ${genre} · ${project.episodesPlanned} 集提案梗概**`,
    '',
    `故事从一个不该被重新提起的细节开始。${lead}原本只想把日子过下去，却因为一次意外，撞见了${project.bible.conflict.split('。')[0] || '一桩被所有人刻意回避的旧事'}。`,
    '',
    `为了弄清真相，${lead}不得不接近${coLead}——一个立场与自己完全相反、却比任何人都了解自己的人。两人从试探、交换条件到并肩，每一次靠近都让真相更危险，也让彼此更无法抽身。`,
    '',
    `当${rival}亮出最后一张底牌，${lead}发现所谓真相并不是一个答案，而是一道选择题：**说出它，会毁掉眼前的人；不说，会毁掉自己。**`,
    '',
    `最终，${lead}没有选择替任何人原谅。她/他让所有证据见光，也第一次允许自己为一个人留下来。`,
    '',
    `> 一句话卖点：${project.logline}`,
  ].join('\n')
  return {
    task: 'synopsis',
    title: '故事梗概 · 提案版',
    content,
    applyLabel: '替换项目梗概',
  }
}

export function generateCharacters(project: Project): AIResult {
  const lead = projectLead(project)
  const coLead = projectCoLead(project)
  const names = [
    { name: '顾行舟', role: '关键证人', identity: '知道旧事全部经过的人' },
    { name: '温以宁', role: '旧日故人', identity: '主角最不愿面对的一段过去' },
    { name: '陈默', role: '灰色盟友', identity: '在两方之间反复横跳的中间人' },
  ]
  const existing = new Set(project.characters.map((character) => character.name))
  const available = names.filter((item) => !existing.has(item.name)).slice(0, 2)
  const chosen = available.length
    ? available
    : [
        { name: `程${project.characters.length + 1}`, role: '新角色', identity: '带着秘密进入故事的人' },
        { name: `沈${project.characters.length + 2}`, role: '新角色', identity: '改变局面的意外来客' },
      ]
  const generated: Character[] = chosen.map((item, index) => ({
    id: uid('c'),
    name: item.name,
    role: item.role,
    age: index === 0 ? '34' : '28',
    identity: item.identity,
    appearance:
      index === 0
        ? '戴旧式圆框眼镜，衣着整洁，手指有长期翻检纸张留下的薄茧。'
        : '眉目温和，笑容有分寸，习惯把手插在口袋里。',
    personality:
      index === 0
        ? '谨慎、念旧、擅长观察；说话只说一半，剩下的留给别人猜。'
        : '松弛、聪明、边界感强；越重要的事越像在开玩笑。',
    want:
      index === 0
        ? `把当年那件事的真相交给${lead?.name ?? '主角'}，而不是带进土里。`
        : `确认${lead?.name ?? '主角'}是否还值得自己再信一次。`,
    fear: index === 0 ? '自己成为下一个被灭口的人。' : `再次被${lead?.name ?? '主角'}丢下。`,
    secret:
      index === 0
        ? `手里有一份能直接指认${projectRival(project)?.name ?? '幕后之人'}的证据。`
        : `当年最后一个见到${coLead?.name ?? '关键人物'}的人，正是他/她。`,
    arc:
      index === 0
        ? '从旁观者，到愿意为真相承担代价。'
        : '从试探和保留，到在关键时刻站到主角这一边。',
    quote:
      index === 0
        ? '我不是来帮你的，我是来把东西交给你。'
        : '有些话，十年前就该说了。',
    color: index === 0 ? '#8a9a6b' : '#9c7b8e',
  }))

  const content = [
    `**为《${project.title}》补充 2 个功能型角色**`,
    '',
    ...generated.flatMap((character) => [
      `### ${character.name} · ${character.role}`,
      `${character.identity}｜${character.age} 岁｜「${character.quote}」`,
      `**欲望**：${character.want}`,
      `**秘密**：${character.secret}`,
      `**人物弧光**：${character.arc}`,
      '',
    ]),
    `> 建议把${generated[0].name}放在第 ${Math.max(2, project.episodes.length - 1)} 集结尾登场，用一件旧物作为身份钩子。`,
  ].join('\n')

  return {
    task: 'characters',
    title: '人物小传 · 2 个新角色',
    content,
    applyLabel: '加入角色库',
  }
}

export function generateEpisodes(project: Project): AIResult {
  const start = project.episodes.length + 1
  const lead = projectLead(project)?.name ?? '主角'
  const coLead = projectCoLead(project)?.name ?? '对手'
  const rival = projectRival(project)?.name ?? '反派'
  const beats = [
    {
      title: '裂缝',
      summary: `${lead}以为上一件事已经结束，却在最日常的场景里发现新的裂缝：有人提前知道了结果。`,
      hook: `一个只有内部人才知道的细节，被陌生人说破。`,
      cliffhanger: `${coLead}：从今天起，别再一个人去查。`,
    },
    {
      title: '交换',
      summary: `${lead}决定与${coLead}做一笔交易，用自己掌握的证据换一个接近真相的机会。`,
      hook: `交易地点选在两人第一次见面的地方。`,
      cliffhanger: `${rival}出现在交易现场：你们谈完了吗？`,
    },
    {
      title: '反手',
      summary: `${rival}先一步布局，把所有证据指向${lead}。${coLead}第一次在公开场合站到${lead}身边。`,
      hook: `${coLead}当着所有人的面承认了关系。`,
      cliffhanger: `${lead}：你救我，是为了让我闭嘴，还是让我活着？`,
    },
    {
      title: '旧伤',
      summary: `一条旧线索把${lead}带回故事开始的地方。${coLead}隐瞒多年的秘密被迫露出一个角。`,
      hook: `旧物上出现了不该存在的新痕迹。`,
      cliffhanger: `${lead}：那一夜，你到底看见了什么？`,
    },
  ]
  const generated: Episode[] = beats.map((beat, index) => ({
    id: uid('e'),
    number: start + index,
    title: beat.title,
    summary: beat.summary,
    hook: beat.hook,
    cliffhanger: beat.cliffhanger,
    status: '大纲',
    durationSec: project.episodeDuration,
  }))

  const content = [
    `**续写《${project.title}》第 ${start}–${start + generated.length - 1} 集**`,
    '',
    ...generated.flatMap((episode) => [
      `**第 ${episode.number} 集 · ${episode.title}**`,
      episode.summary,
      `钩子：${episode.hook}`,
      `卡点：${episode.cliffhanger}`,
      '',
    ]),
    `> 节奏建议：第 ${start + 1} 集结尾必须让${rival}第一次主动出手，把「查案」升级成「保命」。`,
  ].join('\n')

  return {
    task: 'episodes',
    title: `分集大纲 · 第 ${start}–${start + generated.length - 1} 集`,
    content,
    applyLabel: `追加 ${generated.length} 集大纲`,
  }
}

export function generateHook(project: Project, episodeId?: string): AIResult {
  const episode = episodeContext(project, episodeId)
  const lead = projectLead(project)?.name ?? '主角'
  const coLead = projectCoLead(project)?.name ?? '对手'
  const hooks = [
    {
      hook: `第 ${episode.number} 集开场 3 秒：${lead}在完全不该出现的地方，看见了自己的名字。`,
      cliff: `卡点：${coLead}走过来，平静地把那个名字擦掉：你看错了。`,
    },
    {
      hook: `第 ${episode.number} 集开场 3 秒：一只手把一件旧物推到${lead}面前，画外音只有一句「你认识这个吗」。`,
      cliff: `卡点：${lead}抬头，看见推东西的人——是${coLead}。`,
    },
    {
      hook: `第 ${episode.number} 集开场 3 秒：所有人都在笑，只有${lead}盯着桌上那杯没有动过的水。`,
      cliff: `卡点：${lead}端起杯子，闻到了一股七年前的味道。`,
    },
  ]

  const content = [
    `**《${episode.title}》开场钩子与集尾卡点**`,
    '',
    '短剧的前 3 秒不是交代背景，是制造一个必须看下去的问题。以下三个方向任选其一：',
    '',
    ...hooks.flatMap((item, index) => [
      `### 方向 ${index + 1}`,
      `${item.hook}`,
      `**${item.cliff}**`,
      '',
    ]),
    `> 当前集钩子：${episode.hook || '尚未填写'}。建议把「物件特写」放在第一颗镜头，人物台词延后 2 秒进入。`,
  ].join('\n')

  return {
    task: 'hook',
    title: `第 ${episode.number} 集 · 钩子与卡点`,
    content,
    applyLabel: '采用方向 1',
  }
}

export function generateScene(project: Project, episodeId?: string): AIResult {
  const episode = episodeContext(project, episodeId)
  const lead = projectLead(project)?.name ?? '主角'
  const coLead = projectCoLead(project)?.name ?? '对手'
  const existing = project.scenes.filter((scene) => scene.episodeId === episode.id)
  const lastScene = existing.sort((a, b) => b.no - a.no)[0]
  const location = lastScene?.location || '主场景 · 内室'
  const nextNo = nextSceneNo(project, episode.id)
  const title = ['未说出口的话', '第二次试探', '门外的脚步声'][nextNo % 3]
  const dialogue: DialogueLine[] = [
    { id: uid('l'), character: lead, text: '你刚才，为什么要替我说话？' },
    { id: uid('l'), character: coLead, text: '我不是替你说话。我是不想听他们继续说下去。' },
    { id: uid('l'), character: lead, text: '有区别吗？' },
    { id: uid('l'), character: coLead, text: '对你来说，最好没有。', parenthetical: '停顿' },
  ]
  const content = [
    `**第 ${episode.number} 集 · 第 ${nextNo} 场 · ${title}**`,
    '',
    `${nextNo}　${lastScene?.interior ?? '内'}　${location}　夜`,
    '',
    `一盏灯只亮了一半。${lead}站在门内，没有让开。${coLead}停在走廊，肩上落着雨水。两个人之间只剩一步，却谁也没有先动。`,
    '',
    ...dialogue.map((item) => `**${item.character}**${item.parenthetical ? `（${item.parenthetical}）` : ''}：${item.text}`),
    '',
    `> 表演提示：${lead}不要先移开视线。${coLead}说完最后一句后，把门轻轻带上，不要回头。`,
  ].join('\n')

  return {
    task: 'scene',
    title: `第 ${episode.number} 集 · 新增一场戏`,
    content,
    applyLabel: '写进剧本',
  }
}

export function generatePitch(project: Project): AIResult {
  const lead = projectLead(project)?.name ?? '主角'
  const coLead = projectCoLead(project)?.name ?? '对手'
  const content = [
    `**《${project.title}》· 一句话提案**`,
    '',
    `1. 当${lead}发现${coLead}一直替自己隐瞒的真相，她/他必须在所有人面前，做出一个会毁掉彼此的选择。`,
    `2. ${lead}想查清真相，${coLead}想让她/他活下去；两个人只有站到彼此的对立面，才能保护对方。`,
    `3. 一部关于「真相与爱哪一个更伤人」的${genreLine(project.genres)}短剧，每集一个反转，最后一集才知道谁在说谎。`,
    '',
    `**推荐人群**：${project.bible.audience}`,
    `**核心卖点**：${project.bible.sellingPoints.join(' · ')}`,
  ].join('\n')
  return {
    task: 'pitch',
    title: '一句话提案 · 3 个版本',
    content,
    applyLabel: '采用版本 1 作为一句话梗概',
  }
}

export function generateForTask(project: Project, task: AITask, episodeId?: string): AIResult {
  switch (task) {
    case 'synopsis':
      return generateSynopsis(project)
    case 'characters':
      return generateCharacters(project)
    case 'episodes':
      return generateEpisodes(project)
    case 'hook':
      return generateHook(project, episodeId)
    case 'scene':
      return generateScene(project, episodeId)
    case 'pitch':
      return generatePitch(project)
  }
}

export function makeGeneratedCharacters(project: Project): Character[] {
  // Re-run the local generator and parse is fragile; rebuild from the same source instead.
  const lead = projectLead(project)
  const rival = projectRival(project)
  const coLead = projectCoLead(project)
  return [
    {
      id: uid('c'),
      name: '顾行舟',
      role: '关键证人',
      age: '34',
      identity: '知道旧事全部经过的人',
      appearance: '戴旧式圆框眼镜，衣着整洁，手指有长期翻检纸张留下的薄茧。',
      personality: '谨慎、念旧、擅长观察；说话只说一半，剩下的留给别人猜。',
      want: `把当年那件事的真相交给${lead?.name ?? '主角'}，而不是带进土里。`,
      fear: '自己成为下一个被灭口的人。',
      secret: `手里有一份能直接指认${rival?.name ?? '幕后之人'}的证据。`,
      arc: '从旁观者，到愿意为真相承担代价。',
      quote: '我不是来帮你的，我是来把东西交给你。',
      color: '#8a9a6b',
    },
    {
      id: uid('c'),
      name: '温以宁',
      role: '旧日故人',
      age: '28',
      identity: '主角最不愿面对的一段过去',
      appearance: '眉目温和，笑容有分寸，习惯把手插在口袋里。',
      personality: '松弛、聪明、边界感强；越重要的事越像在开玩笑。',
      want: `确认${lead?.name ?? '主角'}是否还值得自己再信一次。`,
      fear: `再次被${lead?.name ?? '主角'}丢下。`,
      secret: `当年最后一个见到${coLead?.name ?? '关键人物'}的人，正是他/她。`,
      arc: '从试探和保留，到在关键时刻站到主角这一边。',
      quote: '有些话，十年前就该说了。',
      color: '#9c7b8e',
    },
  ]
}

export function makeGeneratedEpisodes(project: Project): Episode[] {
  const start = project.episodes.length + 1
  const lead = projectLead(project)?.name ?? '主角'
  const coLead = projectCoLead(project)?.name ?? '对手'
  const rival = projectRival(project)?.name ?? '反派'
  const beats = [
    {
      title: '裂缝',
      summary: `${lead}以为上一件事已经结束，却在最日常的场景里发现新的裂缝：有人提前知道了结果。`,
      hook: '一个只有内部人才知道的细节，被陌生人说破。',
      cliffhanger: `${coLead}：从今天起，别再一个人去查。`,
    },
    {
      title: '交换',
      summary: `${lead}决定与${coLead}做一笔交易，用自己掌握的证据换一个接近真相的机会。`,
      hook: '交易地点选在两人第一次见面的地方。',
      cliffhanger: `${rival}出现在交易现场：你们谈完了吗？`,
    },
    {
      title: '反手',
      summary: `${rival}先一步布局，把所有证据指向${lead}。${coLead}第一次在公开场合站到${lead}身边。`,
      hook: `${coLead}当着所有人的面承认了关系。`,
      cliffhanger: `${lead}：你救我，是为了让我闭嘴，还是让我活着？`,
    },
    {
      title: '旧伤',
      summary: `一条旧线索把${lead}带回故事开始的地方。${coLead}隐瞒多年的秘密被迫露出一个角。`,
      hook: '旧物上出现了不该存在的新痕迹。',
      cliffhanger: `${lead}：那一夜，你到底看见了什么？`,
    },
  ]
  return beats.map((beat, index) => ({
    id: uid('e'),
    number: start + index,
    title: beat.title,
    summary: beat.summary,
    hook: beat.hook,
    cliffhanger: beat.cliffhanger,
    status: '大纲',
    durationSec: project.episodeDuration,
  }))
}

export function makeGeneratedScene(project: Project, episodeId?: string): Scene {
  const episode = episodeContext(project, episodeId)
  const lead = projectLead(project)?.name ?? '主角'
  const coLead = projectCoLead(project)?.name ?? '对手'
  const existing = project.scenes.filter((item) => item.episodeId === episode.id)
  const lastScene = existing.sort((a, b) => b.no - a.no)[0]
  const nextNo = nextSceneNo(project, episode.id)
  return {
    id: uid('s'),
    episodeId: episode.id,
    no: nextNo,
    title: ['未说出口的话', '第二次试探', '门外的脚步声'][nextNo % 3],
    interior: lastScene?.interior ?? '内',
    location: lastScene?.location || '主场景 · 内室',
    timeOfDay: '夜',
    action: `一盏灯只亮了一半。${lead}站在门内，没有让开。${coLead}停在走廊，肩上落着雨水。两个人之间只剩一步，却谁也没有先动。`,
    dialogue: [
      { id: uid('l'), character: lead, text: '你刚才，为什么要替我说话？' },
      { id: uid('l'), character: coLead, text: '我不是替你说话。我是不想听他们继续说下去。' },
      { id: uid('l'), character: lead, text: '有区别吗？' },
      { id: uid('l'), character: coLead, text: '对你来说，最好没有。', parenthetical: '停顿' },
    ],
    notes: `表演提示：${lead}不要先移开视线。${coLead}说完最后一句后，把门轻轻带上，不要回头。`,
  }
}

export function makeShotsForScene(project: Project, scene: Scene): Shot[] {
  const lead = projectLead(project)?.name ?? '主角'
  const coLead = projectCoLead(project)?.name ?? '对手'
  const base = nextShotNo(project, scene.episodeId)
  return [
    {
      id: uid('sh'),
      episodeId: scene.episodeId,
      sceneId: scene.id,
      no: base,
      size: '特写',
      angle: '俯拍',
      movement: '固定',
      duration: 3,
      description: '半亮的灯与门槛上的水渍，先建立不安感。',
      dialogue: '',
      sfx: '远处雨声',
      status: '待分镜',
    },
    {
      id: uid('sh'),
      episodeId: scene.episodeId,
      sceneId: scene.id,
      no: base + 1,
      size: '近景',
      angle: '过肩',
      movement: '微推',
      duration: 5,
      description: `${lead}没有让开，目光落在${coLead}肩上。`,
      dialogue: '你刚才，为什么要替我说话？',
      sfx: '衣料摩擦',
      status: '待分镜',
    },
  ]
}
