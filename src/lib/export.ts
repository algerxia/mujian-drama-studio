import type { Episode, Project } from '../types'
import { episodeScenes, episodeShots, fileSafeName, formatDate } from './utils'

function sceneMarkdown(project: Project, episode: Episode): string {
  const scenes = episodeScenes(project, episode.id)
  if (!scenes.length) return '_本集尚未写场景。_\n'
  return scenes
    .map((scene) => {
      const heading = `${scene.no}　${scene.interior}　${scene.location}　${scene.timeOfDay}`
      const dialogue = scene.dialogue
        .map(
          (line) =>
            `**${line.character}**${line.parenthetical ? `（${line.parenthetical}）` : ''}\n：${line.text}`,
        )
        .join('\n\n')
      const notes = scene.notes ? `\n\n> 创作备注：${scene.notes}` : ''
      return `### ${scene.title}\n\n${heading}\n\n${scene.action}\n\n${dialogue}${notes}\n`
    })
    .join('\n---\n\n')
}

export function projectToMarkdown(project: Project): string {
  const characters = project.characters
    .map(
      (character) =>
        `### ${character.name} · ${character.role}\n\n` +
        `- 年龄：${character.age}\n- 身份：${character.identity}\n- 欲望：${character.want}\n` +
        `- 恐惧：${character.fear}\n- 秘密：${character.secret}\n- 弧光：${character.arc}\n` +
        `- 金句：「${character.quote}」\n`,
    )
    .join('\n')

  const episodes = project.episodes
    .map(
      (episode) =>
        `## 第 ${episode.number} 集 · ${episode.title}\n\n` +
        `**状态**：${episode.status}　**时长**：${episode.durationSec}s\n\n` +
        `${episode.summary}\n\n- 钩子：${episode.hook || '—'}\n- 卡点：${episode.cliffhanger || '—'}\n\n` +
        sceneMarkdown(project, episode),
    )
    .join('\n\n---\n\n')

  return `# 《${project.title}》

> ${project.subtitle}　|　${project.genres.join(' · ')}　|　${project.format}　|　${project.episodesPlanned} 集 × ${project.episodeDuration}s

**一句话梗概**

${project.logline}

**故事梗概**

${project.synopsis}

---

## 故事圣经

- **核心命题**：${project.bible.theme}
- **世界观**：${project.bible.world}
- **核心冲突**：${project.bible.conflict}
- **目标观众**：${project.bible.audience}
- **情感基调**：${project.bible.tone}
- **视觉风格**：${project.bible.visualStyle}
- **核心卖点**：${project.bible.sellingPoints.join(' · ')}
- **关键词**：${project.bible.keywords.join(' / ')}

---

## 人物小传

${characters}

---

## 分集剧本

${episodes}

---

## 创作手记

${project.notes || '—'}

---

_由幕间 · 短剧创作平台导出于 ${formatDate(new Date().toISOString())}_
`
}

export function episodeToMarkdown(project: Project, episode: Episode): string {
  return `# 《${project.title}》第 ${episode.number} 集 · ${episode.title}

**一句话钩子**：${episode.hook}

**本集梗概**：${episode.summary}

**集尾卡点**：${episode.cliffhanger}

---

${sceneMarkdown(project, episode)}

---

_幕间 · 短剧创作平台_
`
}

export function projectToJSON(project: Project): string {
  return JSON.stringify(project, null, 2)
}

export function backupToJSON(projects: Project[]): string {
  return JSON.stringify(
    {
      app: 'mujian-studio',
      version: 1,
      exportedAt: new Date().toISOString(),
      projects,
    },
    null,
    2,
  )
}

export function storyboardToCSV(project: Project, episode: Episode): string {
  const rows = [
    ['镜号', '场次', '景别', '角度', '运镜', '时长(秒)', '画面描述', '台词', '音效', '状态'],
  ]
  const shots = episodeShots(project, episode.id)
  for (const shot of shots) {
    const scene = project.scenes.find((item) => item.id === shot.sceneId)
    rows.push([
      String(shot.no),
      scene ? String(scene.no) : '',
      shot.size,
      shot.angle,
      shot.movement,
      String(shot.duration),
      shot.description,
      shot.dialogue,
      shot.sfx,
      shot.status,
    ])
  }
  return rows
    .map((row) => row.map((cell) => `"${cell.replace(/"/g, '""')}"`).join(','))
    .join('\r\n')
}

export function downloadName(project: Project, suffix: string, extension: string): string {
  return `${fileSafeName(project.title)}-${suffix}.${extension}`
}
