import { useState } from 'react'
import {
  Check,
  Flame,
  LockKeyhole,
  Pencil,
  Plus,
  Quote,
  Target,
  Trash2,
  UserPlus,
  Users,
} from 'lucide-react'
import type { Character, Project } from '../../types'
import { nowISO, uid } from '../../lib/utils'
import { Badge, EmptyState, Modal } from '../../components/ui'
import { useToast } from '../../components/Toast'

interface CharactersTabProps {
  project: Project
  onUpdateProject: (updater: (project: Project) => Project) => void
}

const roleOptions = ['女主角', '男主角', '反派', '女二号', '男二号', '关键配角', '群像']
const colorOptions = ['#c6a46a', '#5f7e86', '#c97e74', '#9c7b8e', '#8a9a6b', '#6d7f95', '#d0894f', '#7e5d5a']

const blankCharacter = (): Character => ({
  id: uid('c'),
  name: '',
  role: '关键配角',
  age: '28',
  identity: '',
  appearance: '',
  personality: '',
  want: '',
  fear: '',
  secret: '',
  arc: '',
  quote: '',
  color: colorOptions[0],
})

function roleGroup(role: string): 'lead' | 'rival' | 'support' {
  if (role.includes('女主') || role.includes('男主') || role === '主角') return 'lead'
  if (role.includes('反派') || role.includes('对手')) return 'rival'
  return 'support'
}

export function CharactersTab({ project, onUpdateProject }: CharactersTabProps) {
  const [filter, setFilter] = useState<'all' | 'lead' | 'rival' | 'support'>('all')
  const [draft, setDraft] = useState<Character | null>(null)
  const [isNew, setIsNew] = useState(false)
  const [confirmDelete, setConfirmDelete] = useState(false)
  const toast = useToast()

  const visible = project.characters.filter((character) => {
    if (filter === 'all') return true
    return roleGroup(character.role) === filter
  })

  const openNew = () => {
    setDraft(blankCharacter())
    setIsNew(true)
    setConfirmDelete(false)
  }

  const openEdit = (character: Character) => {
    setDraft(JSON.parse(JSON.stringify(character)) as Character)
    setIsNew(false)
    setConfirmDelete(false)
  }

  const patchDraft = (patch: Partial<Character>) => {
    setDraft((current) => (current ? { ...current, ...patch } : current))
  }

  const save = (event: React.FormEvent) => {
    event.preventDefault()
    if (!draft) return
    if (!draft.name.trim()) {
      toast.info('角色还需要一个名字')
      return
    }
    const character: Character = { ...draft, name: draft.name.trim() }
    onUpdateProject((current) => ({
      ...current,
      characters: isNew
        ? [...current.characters, character]
        : current.characters.map((item) => (item.id === character.id ? character : item)),
      updatedAt: nowISO(),
      activity: [
        {
          id: uid('a'),
          type: 'character',
          text: `${isNew ? '新增' : '更新'}角色「${character.name}」`,
          time: '刚刚',
        },
        ...current.activity,
      ],
    }))
    toast.notify(isNew ? '角色已加入故事' : '角色已更新', character.name)
    setDraft(null)
  }

  const remove = () => {
    if (!draft) return
    onUpdateProject((current) => ({
      ...current,
      characters: current.characters.filter((item) => item.id !== draft.id),
      updatedAt: nowISO(),
      activity: [
        {
          id: uid('a'),
          type: 'character',
          text: `删除了角色「${draft.name}」`,
          time: '刚刚',
        },
        ...current.activity,
      ],
    }))
    toast.notify('角色已删除', draft.name)
    setDraft(null)
    setConfirmDelete(false)
  }

  return (
    <div className="characters-tab tab-enter">
      <div className="tab-head">
        <div>
          <span className="eyebrow">CHARACTER BIBLE / 角色图鉴</span>
          <h2>每个人，都要有不能退让的东西。</h2>
          <p>欲望、恐惧与秘密，决定了角色在压力下会怎么选。</p>
        </div>
        <button className="btn btn-primary" onClick={openNew}>
          <UserPlus size={16} />
          新建角色
        </button>
      </div>

      <div className="character-summary">
        <div className="character-summary-item">
          <span className="summary-num">{project.characters.length}</span>
          <span>核心角色</span>
        </div>
        <div className="character-summary-item">
          <span className="summary-num">{project.characters.filter((item) => item.secret).length}</span>
          <span>怀有秘密</span>
        </div>
        <div className="character-summary-item">
          <span className="summary-num">
            {project.characters.filter((item) => roleGroup(item.role) === 'lead').length}
          </span>
          <span>主线驱动者</span>
        </div>
        <div className="character-summary-quote">
          <Quote size={15} />
          <span>「人物不是属性表，是他在关键时刻做的那个选择。」</span>
        </div>
      </div>

      <div className="filter-row character-filter-row">
        <div className="filter-tabs">
          {[
            { key: 'all' as const, label: '全部角色', count: project.characters.length },
            { key: 'lead' as const, label: '主角 / 对手', count: project.characters.filter((c) => roleGroup(c.role) === 'lead').length },
            { key: 'rival' as const, label: '反派', count: project.characters.filter((c) => roleGroup(c.role) === 'rival').length },
            { key: 'support' as const, label: '配角 / 群像', count: project.characters.filter((c) => roleGroup(c.role) === 'support').length },
          ].map((item) => (
            <button
              key={item.key}
              className={`filter-tab ${filter === item.key ? 'is-active' : ''}`}
              onClick={() => setFilter(item.key)}
            >
              {item.label}
              <span>{item.count}</span>
            </button>
          ))}
        </div>
        <span className="filter-count">点击卡片编辑人物小传</span>
      </div>

      {visible.length ? (
        <div className="character-grid">
          {visible.map((character, index) => (
            <article
              className="character-card"
              key={character.id}
              style={{ '--char-color': character.color } as React.CSSProperties}
            >
              <div className="character-card-top">
                <div className="character-portrait">
                  <span className="character-initial">{character.name.slice(0, 1)}</span>
                  <span className="character-ring" />
                  <span className="character-index">C{String(index + 1).padStart(2, '0')}</span>
                </div>
                <div className="character-head-info">
                  <div className="character-role-line">
                    <Badge tone={roleGroup(character.role) === 'rival' ? 'coral' : roleGroup(character.role) === 'lead' ? 'amber' : 'neutral'}>
                      {character.role}
                    </Badge>
                    <span>{character.age} 岁</span>
                  </div>
                  <h3>{character.name}</h3>
                  <p>{character.identity || '身份待补充'}</p>
                </div>
                <button className="icon-btn character-edit" onClick={() => openEdit(character)} aria-label={`编辑 ${character.name}`}>
                  <Pencil size={15} />
                </button>
              </div>

              <blockquote className="character-quote">「{character.quote || '还没有写下一句属于他/她的话。'}」</blockquote>

              <div className="character-details">
                <div>
                  <span className="character-detail-label"><Target size={13} /> 想要</span>
                  <p>{character.want || '尚未填写'}</p>
                </div>
                <div>
                  <span className="character-detail-label"><LockKeyhole size={13} /> 秘密</span>
                  <p>{character.secret || '尚未填写'}</p>
                </div>
              </div>

              <div className="character-card-foot">
                <span className="character-mask">
                  <Flame size={13} />
                  {character.personality.split('；')[0] || '性格待补充'}
                </span>
                <span className="character-open" onClick={() => openEdit(character)}>
                  人物小传
                  <span>↗</span>
                </span>
              </div>
            </article>
          ))}

          <button className="character-add-card" onClick={openNew}>
            <span className="character-add-icon"><Plus size={20} /></span>
            <strong>再写一个人</strong>
            <p>给他一个欲望，再给他一个不能说出口的秘密。</p>
          </button>
        </div>
      ) : (
        <EmptyState
          icon={<Users size={24} />}
          title="这个分组还没有角色"
          description="切换其他分组，或创建一个人物。"
          action={<button className="btn btn-primary" onClick={openNew}><Plus size={15} />新建角色</button>}
        />
      )}

      <Modal
        open={Boolean(draft)}
        onClose={() => setDraft(null)}
        eyebrow={isNew ? 'NEW CHARACTER' : 'CHARACTER PROFILE'}
        title={isNew ? '写一个会做选择的人' : `编辑 · ${draft?.name || '角色'}`}
        subtitle="不用一次写完。先确定他最想要什么，最怕失去什么。"
        size="xl"
      >
        {draft ? (
          <form className="character-form" onSubmit={save}>
            <div className="character-form-top">
              <div
                className="character-form-avatar"
                style={{ background: `radial-gradient(circle at 30% 20%, ${draft.color}66, ${draft.color}14)`, borderColor: `${draft.color}66` }}
              >
                {draft.name.slice(0, 1) || '角'}
              </div>
              <div className="settings-form-grid">
                <label className="field">
                  <span className="field-label">姓名</span>
                  <input
                    className="input input-title"
                    value={draft.name}
                    maxLength={12}
                    onChange={(event) => patchDraft({ name: event.target.value })}
                    placeholder="角色姓名"
                    autoFocus
                  />
                </label>
                <label className="field">
                  <span className="field-label">角色功能</span>
                  <select className="input select" value={draft.role} onChange={(event) => patchDraft({ role: event.target.value })}>
                    {roleOptions.map((role) => <option key={role}>{role}</option>)}
                  </select>
                </label>
                <label className="field">
                  <span className="field-label">年龄</span>
                  <input className="input" value={draft.age} maxLength={8} onChange={(event) => patchDraft({ age: event.target.value })} placeholder="例如 26" />
                </label>
                <label className="field">
                  <span className="field-label">身份 / 职业</span>
                  <input className="input" value={draft.identity} maxLength={30} onChange={(event) => patchDraft({ identity: event.target.value })} placeholder="例如 雾城法医" />
                </label>
              </div>
            </div>

            <div className="character-color-picker">
              <span>角色色</span>
              {colorOptions.map((color) => (
                <button
                  type="button"
                  key={color}
                  className={draft.color === color ? 'is-selected' : ''}
                  style={{ background: color }}
                  onClick={() => patchDraft({ color })}
                  aria-label={`选择颜色 ${color}`}
                >
                  {draft.color === color ? <Check size={11} /> : null}
                </button>
              ))}
            </div>

            <div className="settings-form-grid">
              <label className="field">
                <span className="field-label">外貌与标志</span>
                <textarea className="input textarea" rows={3} value={draft.appearance} onChange={(event) => patchDraft({ appearance: event.target.value })} placeholder="观众第一眼会记住他/她的什么？" />
              </label>
              <label className="field">
                <span className="field-label">性格关键词</span>
                <textarea className="input textarea" rows={3} value={draft.personality} onChange={(event) => patchDraft({ personality: event.target.value })} placeholder="用矛盾词写，例如：冷静但护短；体面但记仇。" />
              </label>
            </div>

            <div className="character-drive-grid">
              <label className="field">
                <span className="field-label"><Target size={13} /> 外在欲望</span>
                <textarea className="input textarea" rows={3} value={draft.want} onChange={(event) => patchDraft({ want: event.target.value })} placeholder="他/她最想得到什么？为此愿意做什么？" />
              </label>
              <label className="field">
                <span className="field-label"><Flame size={13} /> 内在恐惧</span>
                <textarea className="input textarea" rows={3} value={draft.fear} onChange={(event) => patchDraft({ fear: event.target.value })} placeholder="他最怕失去什么？这如何阻止他行动？" />
              </label>
              <label className="field">
                <span className="field-label"><LockKeyhole size={13} /> 秘密</span>
                <textarea className="input textarea" rows={3} value={draft.secret} onChange={(event) => patchDraft({ secret: event.target.value })} placeholder="一个说出口就会改变所有人关系的事实。" />
              </label>
            </div>

            <label className="field">
              <span className="field-label">人物弧光</span>
              <textarea className="input textarea" rows={3} value={draft.arc} onChange={(event) => patchDraft({ arc: event.target.value })} placeholder="从什么状态，经历什么，变成什么状态？" />
            </label>
            <label className="field">
              <span className="field-label">标志性台词</span>
              <input className="input" value={draft.quote} maxLength={80} onChange={(event) => patchDraft({ quote: event.target.value })} placeholder="一句只有他/她会说的话。" />
            </label>

            <div className="modal-footer character-form-foot">
              <div>
                {!isNew ? (
                  confirmDelete ? (
                    <span className="inline-confirm">
                      确定删除这个角色？
                      <button type="button" className="inline-danger" onClick={remove}>确认删除</button>
                      <button type="button" className="inline-cancel" onClick={() => setConfirmDelete(false)}>取消</button>
                    </span>
                  ) : (
                    <button type="button" className="btn btn-danger-ghost btn-sm" onClick={() => setConfirmDelete(true)}>
                      <Trash2 size={14} />
                      删除角色
                    </button>
                  )
                ) : null}
              </div>
              <div className="modal-actions">
                <button type="button" className="btn btn-ghost" onClick={() => setDraft(null)}>取消</button>
                <button type="submit" className="btn btn-primary">
                  {isNew ? '加入角色库' : '保存人物小传'}
                </button>
              </div>
            </div>
          </form>
        ) : null}
      </Modal>
    </div>
  )
}
