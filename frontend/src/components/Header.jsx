import { Moon, Plus, Sun, Sparkles } from 'lucide-react'

export default function Header({ dark, onToggleTheme, onNewSession, showNew }) {
  return (
    <header className="relative z-20 flex h-14 shrink-0 items-center justify-between px-4 sm:px-6">
      <div className="flex items-center gap-2.5">
        <div className="grid h-8 w-8 place-items-center rounded-xl bg-gradient-to-br from-indigo-500 to-cyan-500 shadow-lg shadow-indigo-500/25">
          <Sparkles className="h-4 w-4 text-white" />
        </div>
        <div className="leading-tight">
          <div className="text-[15px] font-semibold tracking-tight">DocChat</div>
          <div className="hidden text-[11px] text-slate-500 sm:block dark:text-slate-400">
            Multimodal · Cross-lingual · MCP-powered
          </div>
        </div>
      </div>

      <div className="flex items-center gap-1.5">
        {showNew && (
          <button
            onClick={onNewSession}
            className="flex items-center gap-1.5 rounded-full px-3 py-1.5 text-sm text-slate-600 transition hover:bg-slate-200/60 dark:text-slate-300 dark:hover:bg-white/10"
            title="Start a fresh workspace"
          >
            <Plus className="h-4 w-4" /> New
          </button>
        )}
        <button
          onClick={onToggleTheme}
          className="grid h-9 w-9 place-items-center rounded-full text-slate-600 transition hover:bg-slate-200/60 dark:text-slate-300 dark:hover:bg-white/10"
          aria-label="Toggle theme"
        >
          {dark ? <Sun className="h-[18px] w-[18px]" /> : <Moon className="h-[18px] w-[18px]" />}
        </button>
      </div>
    </header>
  )
}
