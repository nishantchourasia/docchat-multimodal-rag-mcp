import { FileText, Globe, Type, Image as ImageIcon, Trash2, Loader2, AlertCircle, X } from 'lucide-react'
import SourceDropCard from './SourceDropCard'
import { fileUrl } from '../lib/api'

const ICONS = { pdf: FileText, url: Globe, text: Type }

export function SourceIcon({ type, className = 'h-4 w-4' }) {
  const Icon = ICONS[type] || FileText
  return <Icon className={className} />
}

function PendingRow({ item, onDismiss }) {
  const failed = item.status === 'error'
  return (
    <div className="animate-fade-up rounded-2xl border border-slate-200/70 p-3 dark:border-white/[0.07]">
      <div className="flex items-center gap-2.5">
        <div className="grid h-8 w-8 shrink-0 place-items-center rounded-lg bg-slate-100 dark:bg-white/5">
          {failed ? <AlertCircle className="h-4 w-4 text-rose-500" /> : <Loader2 className="h-4 w-4 animate-spin text-indigo-500" />}
        </div>
        <div className="min-w-0 flex-1">
          <div className="truncate text-sm font-medium">{item.label}</div>
          <div className={failed ? 'text-xs text-rose-500' : 'text-xs text-slate-500 dark:text-slate-400'}>
            {failed ? item.error : item.kind === 'pdf' ? 'Extracting text & reading diagrams…' : 'Fetching & indexing…'}
          </div>
        </div>
        {failed && (
          <button onClick={() => onDismiss(item.id)} className="rounded p-1 text-slate-400 hover:text-slate-600">
            <X className="h-4 w-4" />
          </button>
        )}
      </div>
      {!failed && (
        <div className="mt-3 space-y-1.5">
          <div className="skeleton h-2 w-full" />
          <div className="skeleton h-2 w-2/3" />
        </div>
      )}
    </div>
  )
}

export default function SourcesSidebar({ sources, pending, onDelete, onDismissPending, dropProps }) {
  return (
    <aside className="flex h-full min-h-0 flex-col gap-3">
      <div className="flex items-baseline justify-between px-1">
        <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">Sources</h2>
        <span className="text-xs text-slate-400">{sources.length}</span>
      </div>

      <SourceDropCard compact {...dropProps} />

      <div className="scroll-thin -mr-2 min-h-0 flex-1 space-y-2 overflow-y-auto pr-2">
        {pending.map((p) => <PendingRow key={p.id} item={p} onDismiss={onDismissPending} />)}

        {sources.map((s) => {
          const href = s.source_type === 'url' ? s.url : s.file_path ? fileUrl(s.file_path) : null
          return (
            <div
              key={s.source_id}
              className="group animate-fade-up rounded-2xl border border-transparent p-3 transition hover:border-slate-200 hover:bg-white/60 dark:hover:border-white/[0.07] dark:hover:bg-white/[0.03]"
            >
              <div className="flex items-start gap-2.5">
                <div className="grid h-8 w-8 shrink-0 place-items-center rounded-lg bg-indigo-500/10 text-indigo-600 dark:text-indigo-300">
                  <SourceIcon type={s.source_type} />
                </div>
                <div className="min-w-0 flex-1">
                  {href ? (
                    <a href={href} target="_blank" rel="noreferrer" className="block truncate text-sm font-medium hover:underline">
                      {s.source_name}
                    </a>
                  ) : (
                    <div className="truncate text-sm font-medium">{s.source_name}</div>
                  )}
                  <div className="mt-0.5 flex flex-wrap items-center gap-x-2 text-[11px] text-slate-500 dark:text-slate-400">
                    {s.pages > 0 && <span>{s.pages} pages</span>}
                    <span>{s.text_chunks} chunks</span>
                    {s.image_chunks > 0 && (
                      <span className="flex items-center gap-0.5">
                        <ImageIcon className="h-3 w-3" /> {s.image_chunks} visuals
                      </span>
                    )}
                  </div>
                </div>
                <button
                  onClick={() => onDelete(s.source_id)}
                  className="rounded-md p-1 text-slate-400 opacity-0 transition hover:bg-rose-50 hover:text-rose-500 group-hover:opacity-100 dark:hover:bg-rose-500/10"
                  title="Remove source"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
            </div>
          )
        })}

        {!sources.length && !pending.length && (
          <p className="px-2 py-6 text-center text-xs text-slate-400">No sources yet. You can still chat or ask about images.</p>
        )}
      </div>
    </aside>
  )
}
