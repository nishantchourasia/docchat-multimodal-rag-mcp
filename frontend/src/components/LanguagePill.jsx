import clsx from 'clsx'
import { Languages } from 'lucide-react'

export const LANGUAGES = [
  { id: 'auto', label: 'Auto', hint: 'Match user' },
  { id: 'english', label: 'English' },
  { id: 'hindi', label: 'हिंदी' },
  { id: 'hinglish', label: 'Hinglish' },
]

export default function LanguagePill({ value, onChange }) {
  return (
    <div className="glass inline-flex items-center gap-0.5 rounded-full p-1 text-xs">
      <Languages className="mx-1.5 h-3.5 w-3.5 text-slate-400" />
      {LANGUAGES.map((l) => (
        <button
          key={l.id}
          onClick={() => onChange(l.id)}
          className={clsx(
            'rounded-full px-3 py-1 font-medium transition-all',
            value === l.id
              ? 'bg-slate-900 text-white shadow-sm dark:bg-white dark:text-slate-900'
              : 'text-slate-500 hover:text-slate-800 dark:text-slate-400 dark:hover:text-slate-100',
          )}
          title={l.hint}
        >
          {l.label}
          {l.hint && value === l.id && <span className="ml-1 opacity-60">({l.hint})</span>}
        </button>
      ))}
    </div>
  )
}
