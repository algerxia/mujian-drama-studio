import { BookOpen, RefreshCw, Sparkles } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import type { NavProps } from '../App'
import { api } from '../api'
import { PageHead, Spinner, useLoader } from '../ui'

export default function SkillsView({ navigate }: NavProps) {
  const { data, reload, error } = useLoader(() => api.skills(), [], 30000)
  const { data: novelData, error: novelError } = useLoader(() => api.novelSkills(), [], 30000)
  const [kind, setKind] = useState<'story' | 'novel'>('story')
  const [category, setCategory] = useState('全部')
  const active = kind === 'story' ? data : novelData
  const categories = useMemo(
    () => ['全部', ...Array.from(new Set((active?.skills || []).map((s) => s.category)))],
    [active],
  )
  const skills = useMemo(
    () => (active?.skills || []).filter((s) => category === '全部' || s.category === category),
    [active, category],
  )
  useEffect(() => {
    setCategory('全部')
  }, [kind])

  return (
    <div className="page">
      <PageHead
        title="创作技能"
        subtitle={
          kind === 'story'
            ? '把《故事》的编剧方法和短剧商业化创作分享，转成平台可直接执行的创作规则和检查项。'
            : '把《小说写作：叙事技巧指南（第十版）》里的长篇写作方法，转成小说生成器可直接执行的规则。'
        }
        actions={
          <>
            <button className="btn" onClick={() => navigate('settings')}>
              <Sparkles size={15} /> 技能设置
            </button>
            <button className="btn" onClick={() => void reload()}>
              <RefreshCw size={15} /> 刷新
            </button>
          </>
        }
      />
      {(error || novelError) && <div className="alert alert-error">{error || novelError}</div>}
      <div className="chip-row skill-filter">
        <button className={`tab-btn ${kind === 'story' ? 'active' : ''}`} onClick={() => setKind('story')}>
          短剧编剧技能 · {data?.skill_count || 0}
        </button>
        <button className={`tab-btn ${kind === 'novel' ? 'active' : ''}`} onClick={() => setKind('novel')}>
          长篇小说技能 · {novelData?.skill_count || 0}
        </button>
      </div>
      {!active ? (
        <div className="panel empty-small">
          <Spinner size={18} /> 正在读取技能库…
        </div>
      ) : (
        <>
          <section className="panel skill-intro">
            <div className="skill-intro-head">
              <div>
                <h2>
                  <BookOpen size={18} /> {active.skill_count} 项{kind === 'story' ? '创作' : '长篇小说写作'}技能
                </h2>
                <p className="muted small">{active.source}</p>
              </div>
              {kind === 'story' ? (
                <span className={`chip ${data?.enabled ? 'chip-ok' : 'chip-off'}`}>
                  {data?.enabled ? '已注入剧本/分镜生成' : '当前未启用'}
                </span>
              ) : (
                <span className="chip chip-ok">已注入小说生成器</span>
              )}
            </div>
            <div className="chip-row">
              {Object.entries(active.profiles).map(([key, profile]) => (
                <span key={key} className="chip">
                  {profile.label} · {profile.count} 项
                </span>
              ))}
            </div>
            <p className="hint-line">
              {kind === 'story'
                ? '这些是平台内部执行规则，生成剧本和拆解分镜时会按阶段自动注入；不是原文摘录，也不包含书中的长段文字。'
                : '这些是平台内部的原创长篇小说写作规则，来源分析、全书大纲、逐章写作和修改阶段会按需注入；不是原文摘录。'}
            </p>
          </section>

          <div className="chip-row skill-filter">
            {categories.map((c) => (
              <button key={c} className={`tab-btn ${category === c ? 'active' : ''}`} onClick={() => setCategory(c)}>
                {c}
              </button>
            ))}
          </div>

          <div className="skill-grid">
            {skills.map((s) => (
              <article key={s.id} className="panel skill-card">
                <div className="skill-card-head">
                  <div>
                    <div className="skill-category">{s.category}</div>
                    <h3>{s.name}</h3>
                  </div>
                  <span className="skill-id">{s.id}</span>
                </div>
                <p className="skill-summary">{s.summary}</p>
                <div className="skill-section">
                  <b>执行规则</b>
                  <ul>
                    {s.rules.map((r, i) => (
                      <li key={i}>{r}</li>
                    ))}
                  </ul>
                </div>
                <details className="skill-details">
                  <summary>检查项与常见失败</summary>
                  <div className="skill-section">
                    <b>检查项</b>
                    <ul>
                      {s.checks.map((r, i) => (
                        <li key={i}>{r}</li>
                      ))}
                    </ul>
                  </div>
                  <div className="skill-section">
                    <b>常见失败</b>
                    <ul>
                      {s.failure_modes.map((r, i) => (
                        <li key={i}>{r}</li>
                      ))}
                    </ul>
                  </div>
                  <div className="chip-row">
                    {s.stages.map((st) => (
                      <span key={st} className="chip">
                        {st}
                      </span>
                    ))}
                  </div>
                </details>
              </article>
            ))}
          </div>
        </>
      )}
    </div>
  )
}
