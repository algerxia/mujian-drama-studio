import { createContext, useCallback, useContext, useMemo, useRef, useState, type ReactNode } from 'react'
import { Check, Info } from 'lucide-react'

interface ToastItem {
  id: number
  message: string
  detail?: string
  tone: 'success' | 'info'
}

interface ToastContextValue {
  notify: (message: string, detail?: string) => void
  info: (message: string, detail?: string) => void
}

const ToastContext = createContext<ToastContextValue | null>(null)

export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<ToastItem[]>([])
  const counter = useRef(0)

  const push = useCallback((message: string, detail: string | undefined, tone: ToastItem['tone']) => {
    const id = ++counter.current
    setItems((current) => [...current, { id, message, detail, tone }])
    window.setTimeout(() => {
      setItems((current) => current.filter((item) => item.id !== id))
    }, 3600)
  }, [])

  const value = useMemo<ToastContextValue>(
    () => ({
      notify: (message, detail) => push(message, detail, 'success'),
      info: (message, detail) => push(message, detail, 'info'),
    }),
    [push],
  )

  return (
    <ToastContext.Provider value={value}>
      {children}
      <div className="toast-stack" aria-live="polite">
        {items.map((item) => (
          <div className="toast" key={item.id}>
            <span className={`toast-icon ${item.tone}`}>
              {item.tone === 'success' ? <Check size={15} /> : <Info size={15} />}
            </span>
            <span className="toast-copy">
              <strong>{item.message}</strong>
              {item.detail ? <small>{item.detail}</small> : null}
            </span>
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  )
}

export function useToast(): ToastContextValue {
  const context = useContext(ToastContext)
  if (!context) throw new Error('useToast must be used inside ToastProvider')
  return context
}
