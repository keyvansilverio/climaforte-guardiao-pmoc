import React from 'react'
import { CheckCircle2, AlertTriangle, Info, X } from 'lucide-react'

export default function Toast({ toast, onClose }) {
  if (!toast) return null

  const styles = {
    success: 'bg-emerald-900 text-white border-emerald-700',
    error: 'bg-rose-900 text-white border-rose-700',
    info: 'bg-navy-900 text-white border-slate-700',
  }

  const icons = {
    success: <CheckCircle2 className="w-4 h-4 text-emerald-300 shrink-0" />,
    error: <AlertTriangle className="w-4 h-4 text-rose-300 shrink-0" />,
    info: <Info className="w-4 h-4 text-sky-300 shrink-0" />,
  }

  const variant = toast.type || 'success'

  return (
    <div
      role="status"
      aria-live="polite"
      className="fixed bottom-20 lg:bottom-6 right-4 lg:right-6 z-50 max-w-sm animate-[fadeIn_0.15s_ease-out]"
    >
      <div
        className={`flex items-center gap-2.5 px-4 py-3 rounded-xl border shadow-xl text-sm font-medium ${
          styles[variant] || styles.success
        }`}
      >
        {icons[variant] || icons.success}
        <span className="leading-snug">{toast.message}</span>
        {onClose && (
          <button
            type="button"
            onClick={onClose}
            className="ml-1 p-0.5 rounded hover:bg-white/10 transition-colors"
            aria-label="Fechar aviso"
          >
            <X className="w-4 h-4 opacity-80" />
          </button>
        )}
      </div>
    </div>
  )
}
