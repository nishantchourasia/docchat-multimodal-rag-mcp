import clsx from 'clsx'
import { ChevronDown, ExternalLink, Image as ImageIcon } from 'lucide-react'
import { fileUrl } from '../lib/api'
import { SourceIcon } from './SourcesSidebar'

function citationHref(c) {
  if (c.source_type === 'url' && c.url) return c.url
  if (c.file_path) return fileUrl(c.file_path) + (c.page_number > 0 ? `#page=${c.page_number}` : '')
  if (c.image_path) return fileUrl(c.image_path)
  return null
}

/** Collapsible source-citation cards. `cited` = set of numbers actually used in the answer. */
export default function Citations({ msgId, items, cited, open, onToggle, highlight }) {
  if (!items?.length) return null
  const used = items.filter((c) => cited.has(c.id))
  const shown = used.length ? used : items
  return (
    <div className="mt-4">
      <button
        onClick={onToggle}
        className="flex items-center gap-2 rounded-full border border-slate-200 px-3 py-1 text-xs font-medium text-slate-600 transition hover:bg-slate-100 dark:border-white/10 dark:text-slate-300 dark:hover:bg-white/5"
      >
        <div className="flex -space-x-1">
          {shown.slice(0, 3).map((c) => (
            <span key={c.id} className="grid h-4 w-4 place-items-center rounded-full bg-indigo-500 text-[9px] font-semibold text-white ring-2 ring-white dark:ring-[#0b0d12]">
              {c.id}
            </span>
          ))}
        </div>
        {shown.length} source{shown.length === 1 ? '' : 's'}
        <ChevronDown className={clsx('h-3.5 w-3.5 transition-transform', open && 'rotate-180')} />
      </button>

      <div className={clsx('grid transition-all duration-300', open ? 'mt-3 grid-rows-[1fr] opacity-100' : 'grid-rows-[0fr] opacity-0')}>
        <div className="overflow-hidden">
          <div className="grid gap-2 sm:grid-cols-2">
            {shown.map((c) => {
              const href = citationHref(c)
              return (
                <div
                  key={c.id}
                  id={`cite-${msgId}-${c.id}`}
                  className={clsx(
                    'glass rounded-2xl p-3 text-xs transition',
                    highlight === c.id && 'ring-2 ring-indigo-400',
                  )}
                >
                  <div className="mb-1.5 flex items-center gap-2">
                    <span className="grid h-5 w-5 shrink-0 place-items-center rounded-md bg-indigo-500 text-[10px] font-semibold text-white">{c.id}</span>
                    <SourceIcon type={c.source_type} className="h-3.5 w-3.5 shrink-0 text-slate-400" />
                    <span className="truncate font-medium text-slate-700 dark:text-slate-200">{c.source_name}</span>
                    {c.page_number > 0 && <span className="shrink-0 text-slate-400">p.{c.page_number}</span>}
                    {c.chunk_type === 'image' && <ImageIcon className="h-3.5 w-3.5 shrink-0 text-amber-500" title="Diagram description" />}
                    {href && (
                      <a href={href} target="_blank" rel="noreferrer" className="ml-auto shrink-0 text-slate-400 hover:text-indigo-500">
                        <ExternalLink className="h-3.5 w-3.5" />
                      </a>
                    )}
                  </div>
                  <div className="flex gap-2">
                    {c.image_path && (
                      <a href={fileUrl(c.image_path)} target="_blank" rel="noreferrer" className="shrink-0">
                        <img src={fileUrl(c.image_path)} alt="" className="h-14 w-14 rounded-lg border border-slate-200 object-cover dark:border-white/10" />
                      </a>
                    )}
                    <p className="line-clamp-4 leading-relaxed text-slate-500 dark:text-slate-400">{c.snippet}</p>
                  </div>
                </div>
              )
            })}
          </div>
        </div>
      </div>
    </div>
  )
}
