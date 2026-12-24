import { useEffect, useState } from 'react'
import { ArrowRight, Check, Film, Sparkles, WandSparkles } from 'lucide-react'
import type { CoverTheme, DramaTemplate, Format, Project } from '../types'
import { buildProject, coverFromGenres } from '../lib/ai'
import { coverArtThemes, genreOptions } from '../lib/options'
import { CoverArt } from './CoverArt'
import { Modal } from './ui'

interface CreateProjectModalProps {
  open: boolean
  template: DramaTemplate | null
  defaultFormat: Format
  onClose: () => void
  onCreated: (project: Project) => void
}

const durationOptions = [
  { value: 60, label: '60 秒', hint: '超短钩子' },
  { value: 90, label: '90 秒', hint: '轻量叙事' },
  { value: 120, label: '120 秒', hint: '标准短剧' },
  { value: 150, label: '150 秒', hint: '长钩子' },
  { value: 180, label: '180 秒', hint: '强情节' },
]

const titleIdeas: Record<string, string> = {
  民国: '雾城来信',
  悬疑: '第七个证人',
  都市: '晚风替我说',
  女性: '三十岁出走',
  甜宠: '先婚后爱请签字',
  古装: '长安小食光',
  喜剧: '我在王府当团宠',
  科幻: '零点的第 37 位听众',
  奇幻: '我的房东是只猫',
  重生: '回到退婚那日',
}

export function CreateProjectModal({
  open,
  template,
  defaultFormat,
  onClose,
  onCreated,
}: CreateProjectModalProps) {
  const [title, setTitle] = useState('')
  const [idea, setIdea] = useState('')
  const [genres, setGenres] = useState<string[]>([])
  const [format, setFormat] = useState<Format>(defaultFormat)
  const [episodes, setEpisodes] = useState(24)
  const [duration, setDuration] = useState(120)
  const [cover, setCover] = useState<CoverTheme>('ink')
  const [coverTouched, setCoverTouched] = useState(false)
  const [enhanced, setEnhanced] = useState(false)

  useEffect(() => {
    if (!open) return
    if (template) {
      setTitle(template.subtitle)
      setIdea(template.description)
      setGenres(template.genres)
      setEpisodes(template.episodes)
      setDuration(template.duration)
      setCover(template.cover)
      setFormat(defaultFormat)
    } else {
      setTitle('')
      setIdea('')
      setGenres([])
      setEpisodes(24)
      setDuration(120)
      setCover('ink')
      setFormat(defaultFormat)
    }
    setEnhanced(false)
    setCoverTouched(false)
  }, [open, template, defaultFormat])

  const toggleGenre = (genre: string) => {
    setGenres((current) => {
      const next = current.includes(genre)
        ? current.filter((item) => item !== genre)
        : current.length >= 3
          ? [...current.slice(1), genre]
          : [...current, genre]
      if (!coverTouched && next.length) setCover(coverFromGenres(next))
      return next
    })
  }

  const autoComplete = () => {
    const key = genres.find((genre) => titleIdeas[genre]) ?? genres[0]
    const suggestion = key ? titleIdeas[key] : '长夜之后'
    if (!title.trim()) setTitle(suggestion)
    const genreText = genres.length ? genres.join('、') : '强情节'
    if (!idea.trim()) {
      setIdea(
        `一个被所有人低估的人，在人生最低谷时意外握住了一张改变命运的底牌。她必须在谎言、利益与真心之间做出选择，而每一次选择，都会让身边的人露出真面目。`,
      )
    } else if (!enhanced) {
      setIdea(
        `${idea.replace(/[。！？!?]$/, '')}。当所有人都以为故事已经结束时，一个不该出现的人带着旧证据回来了。这一次，主角决定不再退让，而是用自己的方式，把被夺走的东西一件件拿回来。`,
      )
    }
    setEnhanced(true)
  }

  const submit = (event: React.FormEvent) => {
    event.preventDefault()
    const finalTitle = title.trim() || '未命名故事'
    const finalIdea =
      idea.trim() ||
      '一个被命运推到悬崖边的人，抓住了一次看似不可能的机会，却在得到一切之后发现，真正想守住的东西一直就在身边。'
    const project = buildProject({
      title: finalTitle,
      idea: finalIdea,
      genres: genres.length ? genres : ['剧情'],
      episodesPlanned: episodes,
      episodeDuration: duration,
      format,
      cover,
    })
    onCreated(project)
  }

  return (
    <Modal
      open={open}
      onClose={onClose}
      eyebrow="NEW STORY / 新建项目"
      title="把一句话，变成一部短剧"
      subtitle="我们会据此生成故事圣经、人物小传与第一集开场戏。后续所有内容都可以修改。"
      size="xl"
    >
      <form className="create-form" onSubmit={submit}>
        <div className="create-main">
          <div className="form-section">
            <div className="form-section-head">
              <span className="step-number">01</span>
              <div>
                <h3>你的故事，从哪一刻开始？</h3>
                <p>先写下最想拍出来的那个画面或冲突。</p>
              </div>
            </div>
            <label className="field">
              <span className="field-label">
                项目标题 <em>可稍后修改</em>
              </span>
              <input
                className="input input-title"
                value={title}
                onChange={(event) => setTitle(event.target.value)}
                placeholder="例如：长夜将明"
                maxLength={24}
              />
            </label>
            <label className="field">
              <span className="field-label">
                一句话灵感 <em>{idea.length}/160</em>
              </span>
              <textarea
                className="input textarea"
                value={idea}
                onChange={(event) => {
                  setIdea(event.target.value.slice(0, 160))
                  setEnhanced(false)
                }}
                placeholder="例如：一桩灭门旧案，让法医之女与少帅在七年后重逢。她为亡者翻案，他要掩盖真相……"
                rows={4}
              />
            </label>
            <button type="button" className="ai-suggest" onClick={autoComplete}>
              <span className="ai-suggest-icon"><WandSparkles size={15} /></span>
              <span>
                <strong>{enhanced ? '再补全一次' : 'AI 帮我补全'}</strong>
                <small>根据题材补全标题与故事钩子</small>
              </span>
              <Sparkles size={14} className="ai-suggest-spark" />
            </button>
          </div>

          <div className="form-section">
            <div className="form-section-head">
              <span className="step-number">02</span>
              <div>
                <h3>找到它的类型与节奏</h3>
                <p>题材会影响封面气质与 AI 的创作语气。</p>
              </div>
            </div>
            <div className="field">
              <span className="field-label">题材标签 <em>最多 3 个</em></span>
              <div className="chip-select">
                {genreOptions.map((genre) => (
                  <button
                    type="button"
                    key={genre}
                    className={`select-chip ${genres.includes(genre) ? 'is-selected' : ''}`}
                    onClick={() => toggleGenre(genre)}
                  >
                    {genres.includes(genre) ? <Check size={12} /> : null}
                    {genre}
                  </button>
                ))}
              </div>
            </div>

            <div className="form-row">
              <div className="field">
                <span className="field-label">画幅</span>
                <div className="segmented">
                  {(['竖屏', '横屏'] as Format[]).map((item) => (
                    <button
                      type="button"
                      key={item}
                      className={format === item ? 'is-active' : ''}
                      onClick={() => setFormat(item)}
                    >
                      {item}
                      <small>{item === '竖屏' ? '9:16' : '16:9'}</small>
                    </button>
                  ))}
                </div>
              </div>
              <div className="field">
                <span className="field-label">单集时长</span>
                <select
                  className="input select"
                  value={duration}
                  onChange={(event) => setDuration(Number(event.target.value))}
                >
                  {durationOptions.map((option) => (
                    <option key={option.value} value={option.value}>
                      {option.label} · {option.hint}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            <div className="field">
              <span className="field-label">
                规划集数 <em>{episodes} 集</em>
              </span>
              <div className="range-row">
                <input
                  className="range"
                  type="range"
                  min={8}
                  max={48}
                  step={2}
                  value={episodes}
                  onChange={(event) => setEpisodes(Number(event.target.value))}
                />
                <span className="range-badge">{episodes}</span>
              </div>
            </div>

            <div className="field">
              <span className="field-label">封面色调</span>
              <div className="cover-swatches">
                {coverArtThemes.map((theme) => (
                  <button
                    type="button"
                    key={theme.id}
                    aria-label={theme.label}
                    title={theme.label}
                    className={`cover-swatch cover-${theme.id} ${cover === theme.id ? 'is-selected' : ''}`}
                    onClick={() => {
                      setCover(theme.id)
                      setCoverTouched(true)
                    }}
                  >
                    {cover === theme.id ? <Check size={13} /> : null}
                  </button>
                ))}
              </div>
            </div>
          </div>
        </div>

        <aside className="create-preview">
          <div className="create-preview-head">
            <span className="eyebrow">LIVE PREVIEW</span>
            <span className="preview-format">{format === '竖屏' ? '9:16' : '16:9'}</span>
          </div>
          <CoverArt
            theme={cover}
            title={title || '未命名故事'}
            subtitle={genres.length ? genres.join(' · ') : '等待一个故事'}
            eyebrow={`${episodes} 集 × ${duration}s`}
          >
            <div className="preview-film-strip">
              <Film size={13} />
              <span>短剧企划 · 预演</span>
            </div>
          </CoverArt>
          <div className="create-preview-meta">
            <div>
              <span>类型</span>
              <strong>{genres.length ? genres.join(' / ') : '待选择'}</strong>
            </div>
            <div>
              <span>规格</span>
              <strong>{format} · {episodes} 集</strong>
            </div>
            <div>
              <span>单集</span>
              <strong>{duration} 秒</strong>
            </div>
          </div>
          <p className="create-preview-note">
            创建后可随时编辑故事圣经、人物与剧本；所有数据自动保存在本地。
          </p>
        </aside>

        <div className="modal-footer create-footer">
          <span className="create-footer-hint">创建后将自动生成 3 集大纲与第一场戏</span>
          <div className="modal-actions">
            <button type="button" className="btn btn-ghost" onClick={onClose}>
              取消
            </button>
            <button type="submit" className="btn btn-primary">
              创建并进入创作台
              <ArrowRight size={16} />
            </button>
          </div>
        </div>
      </form>
    </Modal>
  )
}
