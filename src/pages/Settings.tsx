import { useRef, useState } from 'react'
import {
  Check,
  Database,
  Download,
  HardDrive,
  RefreshCw,
  ShieldCheck,
  Sparkles,
  Upload,
  UserRound,
} from 'lucide-react'
import type { AppSettings, Format, Project, UserProfile } from '../types'
import { accentMap } from '../lib/storage'
import { Badge, Modal } from '../components/ui'
import { useToast } from '../components/Toast'

interface SettingsProps {
  profile: UserProfile
  settings: AppSettings
  projects: Project[]
  onUpdateProfile: (patch: Partial<UserProfile>) => void
  onUpdateSettings: (patch: Partial<AppSettings>) => void
  onExportBackup: () => void
  onImportBackup: (raw: string) => void
  onReset: () => void
}

export function Settings({
  profile,
  settings,
  projects,
  onUpdateProfile,
  onUpdateSettings,
  onExportBackup,
  onImportBackup,
  onReset,
}: SettingsProps) {
  const [resetOpen, setResetOpen] = useState(false)
  const fileRef = useRef<HTMLInputElement>(null)
  const toast = useToast()

  const totalScenes = projects.reduce((sum, project) => sum + project.scenes.length, 0)
  const totalCharacters = projects.reduce((sum, project) => sum + project.characters.length, 0)
  const totalShots = projects.reduce((sum, project) => sum + project.shots.length, 0)

  const importFile = (file?: File) => {
    if (!file) return
    const reader = new FileReader()
    reader.onload = () => {
      try {
        onImportBackup(String(reader.result))
      } catch {
        toast.info('导入失败', '请选择幕间导出的 JSON 备份文件')
      }
    }
    reader.onerror = () => toast.info('文件读取失败')
    reader.readAsText(file)
  }

  return (
    <div className="settings-page page-enter">
      <section className="page-hero settings-hero">
        <div>
          <span className="eyebrow">PREFERENCES / 偏好设置</span>
          <h1>把工作台，<em>调成你的样子。</em></h1>
          <p>配置默认创作规格、界面色调与数据备份。所有设置只作用于当前浏览器。</p>
        </div>
        <div className="settings-hero-card">
          <span className="avatar large">{profile.name.slice(0, 1)}</span>
          <div>
            <strong>{profile.name}</strong>
            <span>{profile.role}</span>
          </div>
          <Badge tone="green">本地账户</Badge>
        </div>
      </section>

      <div className="settings-layout">
        <div className="settings-main">
          <section className="settings-card">
            <div className="settings-card-head">
              <span className="settings-icon"><UserRound size={17} /></span>
              <div>
                <h2>创作者信息</h2>
                <p>用于工作台招呼语和项目署名。</p>
              </div>
            </div>
            <div className="settings-form-grid">
              <label className="field">
                <span className="field-label">显示名称</span>
                <input
                  className="input"
                  value={profile.name}
                  maxLength={16}
                  onChange={(event) => onUpdateProfile({ name: event.target.value })}
                  placeholder="你的名字"
                />
              </label>
              <label className="field">
                <span className="field-label">职位 / 身份</span>
                <input
                  className="input"
                  value={profile.role}
                  maxLength={24}
                  onChange={(event) => onUpdateProfile({ role: event.target.value })}
                  placeholder="编剧 / 制片人"
                />
              </label>
            </div>
          </section>

          <section className="settings-card">
            <div className="settings-card-head">
              <span className="settings-icon"><Sparkles size={17} /></span>
              <div>
                <h2>创作偏好</h2>
                <p>影响新建项目时的默认规格与 AI 建议语气。</p>
              </div>
            </div>
            <div className="settings-row">
              <div>
                <strong>默认画幅</strong>
                <p>新建项目时预选的画幅比例。</p>
              </div>
              <div className="segmented compact">
                {(['竖屏', '横屏'] as Format[]).map((item) => (
                  <button
                    key={item}
                    className={settings.defaultFormat === item ? 'is-active' : ''}
                    onClick={() => onUpdateSettings({ defaultFormat: item })}
                  >
                    {item}
                    <small>{item === '竖屏' ? '9:16' : '16:9'}</small>
                  </button>
                ))}
              </div>
            </div>
            <div className="settings-row">
              <div>
                <strong>AI 建议语气</strong>
                <p>影响梗概、人物小传的措辞密度。</p>
              </div>
              <div className="chip-select">
                {(['专业', '犀利', '温柔'] as const).map((tone) => (
                  <button
                    key={tone}
                    className={`select-chip ${settings.aiTone === tone ? 'is-selected' : ''}`}
                    onClick={() => onUpdateSettings({ aiTone: tone })}
                  >
                    {settings.aiTone === tone ? <Check size={12} /> : null}
                    {tone}
                  </button>
                ))}
              </div>
            </div>
            <div className="settings-row">
              <div>
                <strong>自动保存</strong>
                <p>关闭后，剧本修改需要在顶栏手动保存。</p>
              </div>
              <button
                className={`switch ${settings.autoSave ? 'is-on' : ''}`}
                onClick={() => onUpdateSettings({ autoSave: !settings.autoSave })}
                aria-pressed={settings.autoSave}
                aria-label="自动保存"
              >
                <span />
              </button>
            </div>
          </section>

          <section className="settings-card">
            <div className="settings-card-head">
              <span className="settings-icon"><HardDrive size={17} /></span>
              <div>
                <h2>数据与备份</h2>
                <p>项目存储在当前浏览器。建议定期导出备份。</p>
              </div>
            </div>
            <div className="data-stats">
              <div><span>项目</span><strong>{projects.length}</strong></div>
              <div><span>场次</span><strong>{totalScenes}</strong></div>
              <div><span>角色</span><strong>{totalCharacters}</strong></div>
              <div><span>镜头</span><strong>{totalShots}</strong></div>
            </div>
            <div className="data-actions">
              <button className="btn btn-outline" onClick={onExportBackup}>
                <Download size={15} />
                导出全部备份
              </button>
              <button className="btn btn-outline" onClick={() => fileRef.current?.click()}>
                <Upload size={15} />
                导入备份
              </button>
              <input
                ref={fileRef}
                type="file"
                accept="application/json,.json"
                hidden
                onChange={(event) => {
                  importFile(event.target.files?.[0])
                  event.target.value = ''
                }}
              />
            </div>
            <div className="settings-note">
              <ShieldCheck size={15} />
              <span>数据不会上传到服务器。清除浏览器数据前，请先导出备份。</span>
            </div>
          </section>

          <section className="settings-card danger-card">
            <div className="settings-card-head">
              <span className="settings-icon danger"><RefreshCw size={17} /></span>
              <div>
                <h2>重置演示数据</h2>
                <p>恢复 4 部示例项目，当前所有本地修改将被覆盖。</p>
              </div>
            </div>
            <button className="btn btn-danger" onClick={() => setResetOpen(true)}>
              恢复示例项目
            </button>
          </section>
        </div>

        <aside className="settings-side">
          <section className="settings-card appearance-card">
            <span className="eyebrow">ACCENT / 界面强调色</span>
            <div className="accent-grid">
              {(Object.keys(accentMap) as AppSettings['accent'][]).map((accent) => (
                <button
                  key={accent}
                  className={`accent-option ${settings.accent === accent ? 'is-active' : ''}`}
                  onClick={() => onUpdateSettings({ accent })}
                >
                  <span className="accent-swatch" style={{ background: accentMap[accent].color }}>
                    {settings.accent === accent ? <Check size={13} /> : null}
                  </span>
                  <span>{accentMap[accent].name}</span>
                </button>
              ))}
            </div>
            <div className="appearance-preview">
              <div className="appearance-preview-bar">
                <span />
                <span />
                <span />
              </div>
              <div className="appearance-preview-body">
                <div className="appearance-preview-circle" />
                <div className="appearance-preview-lines">
                  <span />
                  <span />
                  <span className="short" />
                </div>
              </div>
              <span className="appearance-preview-tag">预览</span>
            </div>
          </section>

          <section className="settings-card about-card">
            <span className="eyebrow">ABOUT / 关于</span>
            <div className="about-logo">
              <span>幕</span>
              <div>
                <strong>幕间</strong>
                <small>MUJIAN STUDIO</small>
              </div>
            </div>
            <p>为短剧创作者打造的本地优先创作工作台。从灵感到剧本，再到分镜，一间房完成全部工作。</p>
            <div className="about-meta">
              <span>版本</span>
              <strong>1.0.0</strong>
              <span>数据</span>
              <strong>Local-first</strong>
              <span>AI 引擎</span>
              <strong>Local Beta</strong>
            </div>
            <div className="about-db">
              <Database size={14} />
              <span>存储键：mujian-studio-v1</span>
            </div>
          </section>
        </aside>
      </div>

      <Modal
        open={resetOpen}
        onClose={() => setResetOpen(false)}
        eyebrow="RESET DATA"
        title="确定恢复示例项目吗？"
        subtitle="当前的 4 部示例项目及所有本地修改将被覆盖。此操作无法撤销，建议先导出备份。"
        size="sm"
      >
        <div className="confirm-actions">
          <button className="btn btn-ghost" onClick={() => setResetOpen(false)}>取消</button>
          <button
            className="btn btn-danger"
            onClick={() => {
              onReset()
              setResetOpen(false)
            }}
          >
            确认恢复
          </button>
        </div>
      </Modal>
    </div>
  )
}
