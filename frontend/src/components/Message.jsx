import { useMemo, useState } from 'react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { Sparkles, AlertCircle } from 'lucide-react'
import ToolBadges from './ToolBadges'
import Citations from './Citations'

/** Turn [3] / [1, 2] into markdown links #cite-n so they render as clickable chips. */
function linkifyCitations(md) {
  return md
    .replace(/\[(\d{1,3}(?:\s*,\s*\d{1,3})+)\]/g, (_, list) =>
      list.split(',').map((n) => `[${n.trim()}](#cite-${n.trim()})`).join(''))
    .replace(/\[(\d{1,3})\](?!\()/g, '[$1](#cite-$1)')
}

function AnswerSkeleton() {
  return (
    <div className="space-y-2.5 py-1">
      <div className="skeleton h-3 w-11/12" />
      <div className="skeleton h-3 w-10/12" />
      <div className="skeleton h-3 w-7/12" />
    </div>
  )
}

function UserMessage({ msg }) {
  return (
    <div className="flex animate-fade-up justify-end">
      <div className="max-w-[85%] space-y-2">
        {msg.images?.length > 0 && (
          <div className="flex flex-wrap justify-end gap-2">
            {msg.images.map((src, i) => (
              <img key={i} src={src} alt="" className="h-28 max-w-[220px] rounded-2xl border border-slate-200 object-cover dark:border-white/10" />
            ))}
          </div>
        )}
        {msg.content && (
          <div className="whitespace-pre-wrap rounded-3xl rounded-br-lg bg-slate-900 px-4 py-2.5 text-[15px] leading-relaxed text-white dark:bg-white/10 dark:text-slate-100">
            {msg.content}
          </div>
        )}
      </div>
    </div>
  )
}

function AssistantMessage({ msg }) {
  const [open, setOpen] = useState(false)
  const [highlight, setHighlight] = useState(null)

  const cited = useMemo(() => {
    const s = new Set()
    for (const m of msg.content.matchAll(/\[(\d{1,3}(?:\s*,\s*\d{1,3})*)\]/g))
      m[1].split(',').forEach((n) => s.add(Number(n.trim())))
    return s
  }, [msg.content])

  const showCitation = (n) => {
    setOpen(true)
    setHighlight(n)
    setTimeout(() => document.getElementById(`cite-${msg.id}-${n}`)?.scrollIntoView({ behavior: 'smooth', block: 'nearest' }), 320)
    setTimeout(() => setHighlight(null), 2200)
  }

  const components = {
    a: ({ href = '', children, ...props }) => {
      if (href.startsWith('#cite-')) {
        const n = Number(href.slice(6))
        const known = msg.citations?.some((c) => c.id === n)
        return (
          <button
            onClick={() => showCitation(n)}
            className="mx-0.5 inline-flex h-[18px] min-w-[18px] -translate-y-px items-center justify-center rounded-md leading-none bg-indigo-500/15 px-1 align-middle text-[10px] font-semibold text-indigo-600 no-underline transition hover:bg-indigo-500 hover:text-white disabled:opacity-50 dark:text-indigo-300"
            disabled={!known}
          >
            {children}
          </button>
        )
      }
      return <a href={href} target="_blank" rel="noreferrer" {...props}>{children}</a>
    },
  }

  const waiting = msg.streaming && !msg.content

  return (
    <div className="flex animate-fade-up gap-3">
      <div className="mt-0.5 grid h-7 w-7 shrink-0 place-items-center rounded-lg bg-gradient-to-br from-indigo-500 to-cyan-500 shadow-sm">
        <Sparkles className="h-3.5 w-3.5 text-white" />
      </div>
      <div className="min-w-0 flex-1">
        <ToolBadges tools={msg.tools} />
        {waiting ? (
          <AnswerSkeleton />
        ) : (
          <div className="answer prose prose-slate max-w-none text-[15px] dark:prose-invert prose-headings:font-semibold prose-a:text-indigo-600 dark:prose-a:text-indigo-300">
            <ReactMarkdown remarkPlugins={[remarkGfm]} components={components}>
              {linkifyCitations(msg.content) + (msg.streaming ? ' ▍' : '')}
            </ReactMarkdown>
          </div>
        )}
        {msg.error && (
          <div className="mt-2 flex items-center gap-2 rounded-xl border border-rose-200 bg-rose-50 px-3 py-2 text-sm text-rose-600 dark:border-rose-500/20 dark:bg-rose-500/10 dark:text-rose-300">
            <AlertCircle className="h-4 w-4 shrink-0" /> {msg.error}
          </div>
        )}
        {!msg.streaming && (
          <Citations
            msgId={msg.id}
            items={msg.citations}
            cited={cited}
            open={open}
            onToggle={() => setOpen((o) => !o)}
            highlight={highlight}
          />
        )}
      </div>
    </div>
  )
}

export default function Message({ msg }) {
  return msg.role === 'user' ? <UserMessage msg={msg} /> : <AssistantMessage msg={msg} />
}
