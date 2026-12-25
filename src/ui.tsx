import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from 'react'
import { CheckCircle2, Info, X, XCircle } from 'lucide-react'

// ---------------- Toast ----------------
type ToastKind = 'success' | 'error' | 'info'
interface ToastItem {
  id: number
  msg: string
  kind: ToastKind
}
const ToastContext = createContext<(msg: string, kind?: ToastKind) => void>(() => {})
export function useToast() {
  return useContext(ToastContext)
}

export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<ToastItem[]>([])
  const seq = useRef(0)
  const push = useCallback((msg: string, kind: ToastKind = 'info') => {
    const id = ++seq.current
    setItems((prev) => [...prev.slice(-4), { id, msg, kind }])
    setTimeout(() => setItems((prev) => prev.filter((t) => t.id !== id)), 4200)
  }, [])
  return (
    <ToastContext.Provider value={push}>
      {children}
      <div className="toasts">
        {items.map((t) => (
          <div key={t.id} className={`toast toast-${t.kind}`}>
            {t.kind === 'success' ? <CheckCircle2 size={16} /> : t.kind === 'error' ? <XCircle size={16} /> : <Info size={16} />}
            <span>{t.msg}</span>
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  )
}

// ---------------- Loader hook ----------------
export function useLoader<T>(loader: () => Promise<T>, deps: unknown[], pollMs?: number | null) {
  const [data, setData] = useState<T | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const loaderRef = useRef(loader)
  loaderRef.current = loader

  const reload = useCallback(async () => {
    try {
      const d = await loaderRef.current()
      setData(d)
      setError('')
    } catch (e: any) {
      setError(e?.message || String(e))
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    setLoading(true)
    void reload()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps)

  useEffect(() => {
    if (!pollMs) return
    const timer = setInterval(() => void reload(), pollMs)
    return () => clearInterval(timer)
  }, [reload, pollMs])

  return { data, loading, error, reload, setData }
}

// ---------------- 基础组件 ----------------
export function Spinner({ size = 18 }: { size?: number }) {
  return <span className="spinner" style={{ width: size, height: size }} />
}

export function Progress({ value, small = false }: { value: number; small?: boolean }) {
  const pct = Math.max(0, Math.min(100, Math.round((value || 0) * 100)))
  return (
    <div className={`progress ${small ? 'progress-sm' : ''}`}>
      <div className="progress-bar" style={{ width: `${pct}%` }} />
    </div>
  )
}

export function StatusBadge({ status }: { status: string }) {
  const cls = ['succeeded', 'ready', '完成', '已完成', '已出片', '已生成'].includes(status)
    ? 'badge-green'
    : ['failed', '失败', '已中断', 'cancelled', 'interrupted'].includes(status)
      ? 'badge-red'
      : ['processing', 'running', 'queued', '处理中', '运行中', '生成中', '处理中…'].includes(status)
        ? 'badge-amber'
        : 'badge-neutral'
  const label = status === 'cancelled' || status === 'interrupted' ? '已中断' : status
  return <span className={`badge ${cls}`}>{label}</span>
}

export function Empty({ icon, title, text, action }: { icon?: ReactNode; title: string; text?: string; action?: ReactNode }) {
  return (
    <div className="empty">
      {icon && <div className="empty-icon">{icon}</div>}
      <div className="empty-title">{title}</div>
      {text && <div className="empty-text">{text}</div>}
      {action && <div className="empty-action">{action}</div>}
    </div>
  )
}

export function Modal({ title, onClose, children, footer, wide }: { title: string; onClose: () => void; children: ReactNode; footer?: ReactNode; wide?: boolean }) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && onClose()
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose])
  return (
    <div className="modal-mask" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div className={`modal ${wide ? 'modal-wide' : ''}`}>
        <div className="modal-head">
          <h3>{title}</h3>
          <button className="icon-btn" onClick={onClose} aria-label="关闭">
            <X size={18} />
          </button>
        </div>
        <div className="modal-body">{children}</div>
        {footer && <div className="modal-foot">{footer}</div>}
      </div>
    </div>
  )
}

export function Field({ label, hint, children }: { label: string; hint?: string; children: ReactNode }) {
  return (
    <label className="field">
      <span className="field-label">{label}</span>
      {children}
      {hint && <span className="field-hint">{hint}</span>}
    </label>
  )
}

export function PageHead({ title, subtitle, actions }: { title: string; subtitle?: string; actions?: ReactNode }) {
  return (
    <div className="page-head">
      <div>
        <h1>{title}</h1>
        {subtitle && <p>{subtitle}</p>}
      </div>
      {actions && <div className="page-actions">{actions}</div>}
    </div>
  )
}

export function JobProgress({ job }: { job: { status: string; progress: number; message: string; error?: string } }) {
  return (
    <div className="job-progress">
      <div className="job-progress-row">
        <StatusBadge status={job.status} />
        <span className="job-progress-msg">{job.error || job.message}</span>
      </div>
      {job.status !== 'succeeded' && <Progress value={job.progress} small />}
    </div>
  )
}
