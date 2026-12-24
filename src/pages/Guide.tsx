import { useState } from 'react'
import { ArrowRight, Check, Clapperboard, Clock3, Eye, Scissors, Sparkles } from 'lucide-react'

interface GuideProps {
  onCreate: () => void
  onOpenProject: () => void
}

const checklistItems = [
  '第一颗镜头就能让人产生一个问题',
  '主角在前 30 秒内做了一个选择',
  '本集至少有一次信息差反转',
  '每 30 秒有一次情绪变化',
  '最后一句台词制造了新的危险',
  '卡点之后，观众能猜三个方向，但都猜错',
]

const cliffhangers = [
  { name: '信息卡点', text: '把最关键的信息说到一半，画面切黑。', example: '「其实当年放火的人，就是——」' },
  { name: '关系卡点', text: '用一句关系宣告，让观众重新理解前面所有戏。', example: '「她不是我的未婚妻，是我嫂子。」' },
  { name: '危险卡点', text: '危险真正降临到主角身上，而不是停留在台词里。', example: '门把手转动。她屏住呼吸，手机在此时亮了。' },
  { name: '选择卡点', text: '让主角在两条都对的路上选一条错的。', example: '她按下删除键，删掉的却是唯一能救他的证据。' },
  { name: '反打卡点', text: '反派先一步行动，把主角的自以为是一击打碎。', example: '「你以为你在查我？」他笑着，把录音笔放在桌上。' },
]

export function Guide({ onCreate, onOpenProject }: GuideProps) {
  const [checked, setChecked] = useState<Set<number>>(new Set())

  const toggle = (index: number) => {
    setChecked((current) => {
      const next = new Set(current)
      if (next.has(index)) next.delete(index)
      else next.add(index)
      return next
    })
  }

  return (
    <div className="guide-page page-enter">
      <section className="guide-hero">
        <div className="guide-hero-copy">
          <span className="eyebrow">WRITING MANUAL / 创作手册</span>
          <h1>
            短剧不是长剧的缩短版。
            <br />
            <em>它是一场情绪截拳道。</em>
          </h1>
          <p>
            每 8 秒给一个问题，每 30 秒给一次情绪变化，每 3 分钟给一个必须看下一集的理由。
            这里是幕间团队在项目里反复使用的四个基本功。
          </p>
          <div className="guide-metrics">
            <div><strong>8<span>秒</span></strong><small>完成第一次钩子</small></div>
            <div><strong>30<span>秒</span></strong><small>一次情绪变化</small></div>
            <div><strong>1<span>个</span></strong><small>每集只留一个卡点</small></div>
          </div>
        </div>
        <div className="guide-figure">
          <div className="guide-figure-frame">
            <span className="guide-figure-index">SCENE 01</span>
            <div className="guide-figure-visual">
              <span className="figure-line line-a" />
              <span className="figure-line line-b" />
              <span className="figure-line line-c" />
              <span className="figure-circle" />
              <span className="figure-figure" />
            </div>
            <div className="guide-figure-caption">
              <strong>一个镜头，一个问题。</strong>
              <span>观众不是因为看懂了才留下，是因为想知道才留下。</span>
            </div>
          </div>
        </div>
      </section>

      <div className="guide-layout">
        <aside className="guide-toc">
          <span className="eyebrow">CONTENTS</span>
          <a href="#hook"><span>01</span>前 8 秒的钩子</a>
          <a href="#structure"><span>02</span>一集的四拍结构</a>
          <a href="#cliff"><span>03</span>五种有效卡点</a>
          <a href="#checklist"><span>04</span>交稿前自检</a>
          <div className="guide-toc-note">
            <Sparkles size={15} />
            <p>读完只需 6 分钟，但能省下 3 版重写。</p>
          </div>
        </aside>

        <article className="guide-article">
          <section id="hook" className="guide-section">
            <div className="guide-section-head">
              <span className="guide-num">01</span>
              <div>
                <span className="eyebrow">THE FIRST 8 SECONDS</span>
                <h2>先给异常，再给解释。</h2>
              </div>
            </div>
            <p className="guide-lead">
              短剧的开场不是「介绍」，而是「打断」。观众并不关心主角叫什么，
              他们只关心：这个人现在遇到了什么不对劲的事？
            </p>
            <div className="hook-formula">
              <div><span>01</span><strong>异常画面</strong><small>一个不属于这里的物件 / 人 / 动作</small></div>
              <span className="formula-plus">+</span>
              <div><span>02</span><strong>错位台词</strong><small>一句和画面情绪相反的话</small></div>
              <span className="formula-plus">+</span>
              <div><span>03</span><strong>未完成动作</strong><small>手伸向某物，却停在半空</small></div>
            </div>
            <div className="guide-example">
              <div className="guide-example-label">
                <Eye size={15} />
                可复用示例
              </div>
              <p>
                <strong>画面：</strong>婚礼现场，所有人都在笑，新娘却死死盯着桌上的一杯水。
                <br />
                <strong>台词：</strong>「这杯水，谁动过？」
                <br />
                <strong>动作：</strong>她端起杯子，闻了一下，手忽然停住。
              </p>
              <span className="guide-example-tag">问题：水有什么问题？谁动过？她为什么知道？</span>
            </div>
            <div className="guide-tip">
              <span>写作提示</span>
              <p>不要在第一句台词里交代人物关系。把关系藏进动作、称呼和距离里，让观众自己拼。</p>
            </div>
          </section>

          <section id="structure" className="guide-section">
            <div className="guide-section-head">
              <span className="guide-num">02</span>
              <div>
                <span className="eyebrow">EPISODE STRUCTURE</span>
                <h2>一集只完成一件事。</h2>
              </div>
            </div>
            <p className="guide-lead">
              短剧的一集不是一个小故事，而是一次情绪推进。用四拍结构，把 90–150 秒切成四个明确的动作。
            </p>
            <div className="beat-timeline">
              <div className="beat-track">
                <span className="beat-seg seg-1" style={{ width: '18%' }}>钩子</span>
                <span className="beat-seg seg-2" style={{ width: '32%' }}>铺垫</span>
                <span className="beat-seg seg-3" style={{ width: '28%' }}>反转</span>
                <span className="beat-seg seg-4" style={{ width: '22%' }}>卡点</span>
              </div>
              <div className="beat-notes">
                <div><span>0–15s</span><strong>钩子</strong><p>用一个异常把观众拉进来，不给完整解释。</p></div>
                <div><span>15–55s</span><strong>铺垫</strong><p>让人物做出选择，制造新的信息差。</p></div>
                <div><span>55–110s</span><strong>反转</strong><p>推翻观众刚刚建立的判断，情绪抬到最高。</p></div>
                <div><span>110–150s</span><strong>卡点</strong><p>留下一个必须看下一集的问题，而不是总结。</p></div>
              </div>
            </div>
            <div className="guide-quote">
              <span className="quote-mark">“</span>
              <p>每集只解决一个问题，但要让另一个问题变得更大。</p>
              <span className="quote-source">— 幕间项目审稿标准</span>
            </div>
          </section>

          <section id="cliff" className="guide-section">
            <div className="guide-section-head">
              <span className="guide-num">03</span>
              <div>
                <span className="eyebrow">CLIFFHANGER PLAYBOOK</span>
                <h2>卡点不是截断，是重新定义。</h2>
              </div>
            </div>
            <p className="guide-lead">
              好的卡点会让前面已经发生的戏，在观众脑中重新排一次序。以下五种，覆盖大多数短剧场景。
            </p>
            <div className="cliff-grid">
              {cliffhangers.map((item, index) => (
                <div className="cliff-card" key={item.name}>
                  <span className="cliff-index">0{index + 1}</span>
                  <h3>{item.name}</h3>
                  <p>{item.text}</p>
                  <span className="cliff-example">{item.example}</span>
                </div>
              ))}
            </div>
          </section>

          <section id="checklist" className="guide-section">
            <div className="guide-section-head">
              <span className="guide-num">04</span>
              <div>
                <span className="eyebrow">FINAL CHECK</span>
                <h2>交稿前，用 30 秒过一遍。</h2>
              </div>
            </div>
            <div className="checklist">
              {checklistItems.map((item, index) => (
                <button
                  key={item}
                  className={`checklist-item ${checked.has(index) ? 'is-checked' : ''}`}
                  onClick={() => toggle(index)}
                >
                  <span className="checklist-box">{checked.has(index) ? <Check size={13} /> : null}</span>
                  <span>{item}</span>
                  <span className="checklist-index">0{index + 1}</span>
                </button>
              ))}
            </div>
            <div className="checklist-progress">
              <span>{checked.size} / {checklistItems.length} 项已检查</span>
              <div><span style={{ width: `${(checked.size / checklistItems.length) * 100}%` }} /></div>
            </div>
          </section>

          <section className="guide-cta">
            <div>
              <span className="eyebrow">READY TO SHOOT?</span>
              <h2>方法已经在这了。现在，写你的第一场。</h2>
              <p>把手册里的方法，直接带进项目里用。</p>
            </div>
            <div className="guide-cta-actions">
              <button className="btn btn-outline" onClick={onOpenProject}>
                <Clapperboard size={15} />
                打开创作台
              </button>
              <button className="btn btn-primary" onClick={onCreate}>
                新建项目
                <ArrowRight size={15} />
              </button>
            </div>
            <span className="guide-cta-icon"><Scissors size={26} /></span>
            <span className="guide-cta-icon clock"><Clock3 size={22} /></span>
          </section>
        </article>
      </div>
    </div>
  )
}
