import { useMemo, useState } from 'react'
import { ArrowRight, ArrowUpRight, Clapperboard, Plus, Sparkles, Wand2 } from 'lucide-react'
import type { DramaTemplate } from '../types'
import { CoverArt } from '../components/CoverArt'
import { Badge } from '../components/ui'

interface TemplatesProps {
  templates: DramaTemplate[]
  onCreate: () => void
  onUseTemplate: (template: DramaTemplate) => void
}

const filters = ['全部', '逆袭', '情感', '悬疑', '古装', '女性', '奇幻']

export function Templates({ templates, onCreate, onUseTemplate }: TemplatesProps) {
  const [filter, setFilter] = useState('全部')
  const [expanded, setExpanded] = useState<string | null>(null)

  const visible = useMemo(() => {
    if (filter === '全部') return templates
    const map: Record<string, string> = {
      逆袭: '重生复仇',
      情感: '闪婚甜宠',
      悬疑: '民国悬疑',
      古装: '古装轻喜',
      女性: '都市女性',
      奇幻: '奇幻脑洞',
    }
    return templates.filter((template) => template.title === map[filter])
  }, [templates, filter])

  return (
    <div className="templates-page page-enter">
      <section className="page-hero templates-hero">
        <div className="page-hero-copy">
          <span className="eyebrow">IDEA LIBRARY / 灵感库</span>
          <h1>
            别从空白页开始。
            <br />
            <em>从一个已验证的钩子开始。</em>
          </h1>
          <p>
            每个模板都拆好了开场钩子、三幕节拍与人物功能。选一个结构，把你自己的人物放进去。
          </p>
          <div className="page-hero-actions">
            <button className="btn btn-primary" onClick={onCreate}>
              <Plus size={16} />
              从零开始
            </button>
            <span className="hero-note"><Sparkles size={14} /> 模板会预填故事圣经与分集大纲</span>
          </div>
        </div>
        <div className="template-stat-card">
          <span className="eyebrow">CURATED / 本周策展</span>
          <div className="template-stat-big">06</div>
          <p>种经过验证的短剧结构</p>
          <div className="template-stat-rows">
            <div><span>平均集数</span><strong>26 集</strong></div>
            <div><span>平均时长</span><strong>110 秒</strong></div>
            <div><span>最短起量周期</span><strong>3 天</strong></div>
          </div>
        </div>
      </section>

      <div className="filter-row">
        <div className="filter-tabs">
          {filters.map((item) => (
            <button
              key={item}
              className={`filter-tab ${filter === item ? 'is-active' : ''}`}
              onClick={() => setFilter(item)}
            >
              {item}
            </button>
          ))}
        </div>
        <span className="filter-count">{visible.length} 个模板</span>
      </div>

      <div className="template-grid">
        {visible.map((template, index) => (
          <article className="template-card" key={template.id}>
            <button
              className="template-cover-btn"
              onClick={() => onUseTemplate(template)}
              aria-label={`使用模板 ${template.subtitle}`}
            >
              <CoverArt
                theme={template.cover}
                title={template.subtitle}
                subtitle={template.title}
                eyebrow={template.category}
                variant="backdrop"
              >
                <span className="template-order">0{index + 1}</span>
              </CoverArt>
            </button>
            <div className="template-content">
              <div className="template-topline">
                <Badge tone="amber">{template.category}</Badge>
                <span>{template.episodes} 集 × {template.duration}s</span>
              </div>
              <h2>{template.subtitle}</h2>
              <p>{template.description}</p>
              <div className="template-hook">
                <span>开场钩子</span>
                <strong>{template.hook}</strong>
              </div>
              <div className={`template-beats ${expanded === template.id ? 'is-expanded' : ''}`}>
                {template.beats.map((beat, beatIndex) => (
                  <div className="template-beat" key={beat.label}>
                    <span className="beat-dot">{beatIndex + 1}</span>
                    <div>
                      <strong>{beat.label}</strong>
                      <p>{beat.text}</p>
                    </div>
                  </div>
                ))}
              </div>
              <div className="template-tags">
                {template.characters.slice(0, 3).map((character) => (
                  <span key={character}>{character}</span>
                ))}
              </div>
              <div className="template-actions">
                <button
                  className="text-btn template-expand"
                  onClick={() => setExpanded((current) => (current === template.id ? null : template.id))}
                >
                  {expanded === template.id ? '收起结构' : '展开三幕结构'}
                </button>
                <button className="btn btn-primary btn-sm" onClick={() => onUseTemplate(template)}>
                  使用此模板
                  <ArrowUpRight size={14} />
                </button>
              </div>
            </div>
          </article>
        ))}
      </div>

      <section className="template-bottom-cta">
        <div>
          <span className="eyebrow">NOTHING FITS?</span>
          <h2>最好的模板，是你自己的那个「如果」。</h2>
          <p>写下一句话，我们帮你搭出人物、世界观和第一场戏。</p>
        </div>
        <div className="template-bottom-actions">
          <button className="btn btn-outline" onClick={onCreate}>
            <Wand2 size={15} />
            一句话生成项目
          </button>
          <button className="btn btn-primary" onClick={onCreate}>
            <Clapperboard size={15} />
            开始创作
            <ArrowRight size={15} />
          </button>
        </div>
      </section>
    </div>
  )
}
