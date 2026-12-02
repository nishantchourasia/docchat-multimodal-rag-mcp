import clsx from 'clsx'
import { Search, Globe, Eye, Wrench, Check, Loader2, AlertTriangle } from 'lucide-react'

const META = {
  search_knowledge_base: { icon: Search, label: 'Searched knowledge base', tint: 'indigo' },
  ingest_url_source: { icon: Globe, label: 'Ingested URL', tint: 'emerald' },
  analyze_visual: { icon: Eye, label: 'Analyzed visual', tint: 'amber' },
}

const TINTS = {
  indigo: 'border-indigo-200/80 bg-indigo-50/80 text-indigo-700 dark:border-indigo-400/20 dark:bg-indigo-500/10 dark:text-indigo-300',
  emerald: 'border-emerald-200/80 bg-emerald-50/80 text-emerald-700 dark:border-emerald-400/20 dark:bg-emerald-500/10 dark:text-emerald-300',
  amber: 'border-amber-200/80 bg-amber-50/80 text-amber-700 dark:border-amber-400/20 dark:bg-amber-500/10 dark:text-amber-300',
  slate: 'border-slate-200 bg-slate-50 text-slate-700 dark:border-white/10 dark:bg-white/5 dark:text-slate-300',
}

function argPreview(name, args = {}) {
  const v = args.query || args.url || args.question || ''
  return v.length > 48 ? v.slice(0, 48) + '…' : v
}

/** MCP tool-call badges shown above an assistant answer. */
export default function ToolBadges({ tools }) {
  if (!tools?.length) return null
  return (
    <div className="mb-3 flex flex-wrap gap-1.5">
      {tools.map((t) => {
        const m = META[t.name] || { icon: Wrench, label: t.name, tint: 'slate' }
        const Icon = m.icon
        const preview = argPreview(t.name, t.args)
        return (
          <div
            key={t.id}
            title={t.summary || ''}
            className={clsx(
              'animate-fade-up inline-flex max-w-full items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs',
              TINTS[t.status === 'error' ? 'slate' : m.tint],
            )}
          >
            <span className="rounded bg-black/5 px-1 font-mono text-[10px] uppercase tracking-wide dark:bg-white/10">mcp</span>
            <Icon className="h-3.5 w-3.5 shrink-0" />
            <span className="font-medium">{m.label}</span>
            {preview && <span className="truncate opacity-70">“{preview}”</span>}
            {t.status === 'running' && <Loader2 className="h-3 w-3 shrink-0 animate-spin" />}
            {t.status === 'done' && (
              <>
                <Check className="h-3 w-3 shrink-0" />
                {t.summary && <span className="hidden shrink-0 opacity-70 sm:inline">· {t.summary}</span>}
              </>
            )}
            {t.status === 'error' && <AlertTriangle className="h-3 w-3 shrink-0 text-rose-500" />}
          </div>
        )
      })}
    </div>
  )
}
