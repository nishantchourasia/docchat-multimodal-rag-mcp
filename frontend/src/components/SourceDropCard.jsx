import { useRef, useState } from 'react'
import clsx from 'clsx'
import { FileUp, Link2, Type, ArrowRight, UploadCloud } from 'lucide-react'
import { isUrl } from '../lib/api'

/**
 * Unified "drop & paste" box: drag a PDF, paste URL(s) or raw text.
 * Images dropped/pasted here are forwarded to the chat composer as attachments.
 */
export default function SourceDropCard({ onPdf, onUrl, onText, onImages, compact = false }) {
  const [value, setValue] = useState('')
  const [dragging, setDragging] = useState(false)
  const fileRef = useRef(null)

  const lines = value.split('\n').map((l) => l.trim()).filter(Boolean)
  const mode = !lines.length ? null : lines.every(isUrl) ? 'url' : 'text'

  const routeFiles = (files) => {
    const list = Array.from(files || [])
    list.filter((f) => f.type === 'application/pdf' || f.name.toLowerCase().endsWith('.pdf')).forEach(onPdf)
    const imgs = list.filter((f) => f.type.startsWith('image/'))
    if (imgs.length) onImages?.(imgs)
  }

  const submit = () => {
    if (mode === 'url') lines.forEach(onUrl)
    else if (mode === 'text') onText(value)
    setValue('')
  }

  return (
    <div
      onDragOver={(e) => { e.preventDefault(); setDragging(true) }}
      onDragLeave={() => setDragging(false)}
      onDrop={(e) => { e.preventDefault(); setDragging(false); routeFiles(e.dataTransfer.files) }}
      className={clsx(
        'glass group relative overflow-hidden rounded-3xl transition-all duration-300',
        dragging && 'scale-[1.01] ring-2 ring-indigo-400/70',
        compact ? 'p-3' : 'p-5 sm:p-6',
      )}
    >
      {dragging && (
        <div className="absolute inset-0 z-10 grid place-items-center bg-indigo-500/10 backdrop-blur-sm">
          <div className="flex flex-col items-center gap-2 text-indigo-600 dark:text-indigo-300">
            <UploadCloud className="h-8 w-8 animate-bounce" />
            <span className="text-sm font-medium">Drop PDF or image</span>
          </div>
        </div>
      )}

      {!compact && (
        <div className="mb-4 flex items-center gap-3">
          <button
            onClick={() => fileRef.current?.click()}
            className="flex flex-1 items-center gap-3 rounded-2xl border border-dashed border-slate-300 px-4 py-4 text-left transition hover:border-indigo-400 hover:bg-indigo-50/50 dark:border-white/15 dark:hover:border-indigo-400/60 dark:hover:bg-indigo-500/5"
          >
            <div className="grid h-10 w-10 shrink-0 place-items-center rounded-xl bg-indigo-500/10 text-indigo-600 dark:text-indigo-300">
              <FileUp className="h-5 w-5" />
            </div>
            <div>
              <div className="text-sm font-medium">Drag & drop a PDF</div>
              <div className="text-xs text-slate-500 dark:text-slate-400">
                Notes, research papers, manuals — text + diagrams are indexed
              </div>
            </div>
          </button>
        </div>
      )}

      <div className="relative">
        <textarea
          value={value}
          onChange={(e) => setValue(e.target.value)}
          onPaste={(e) => {
            if (e.clipboardData.files?.length) { e.preventDefault(); routeFiles(e.clipboardData.files) }
          }}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && (e.metaKey || e.ctrlKey || (mode === 'url' && !e.shiftKey))) { e.preventDefault(); submit() }
          }}
          rows={compact ? 2 : 3}
          placeholder={compact ? 'Add a URL, text or drop a PDF…' : 'Paste a web article / docs URL, or any raw text…'}
          className="scroll-thin w-full resize-none rounded-2xl border border-slate-200/80 bg-white/70 px-4 py-3 pr-28 text-sm outline-none transition placeholder:text-slate-400 focus:border-indigo-400 focus:ring-4 focus:ring-indigo-500/10 dark:border-white/10 dark:bg-black/20 dark:placeholder:text-slate-500"
        />
        <div className="absolute bottom-2.5 right-2.5 flex items-center gap-1.5">
          {compact && (
            <button
              onClick={() => fileRef.current?.click()}
              className="grid h-8 w-8 place-items-center rounded-lg text-slate-500 hover:bg-slate-100 dark:hover:bg-white/10"
              title="Upload PDF"
            >
              <FileUp className="h-4 w-4" />
            </button>
          )}
          <button
            disabled={!mode}
            onClick={submit}
            className="flex h-8 items-center gap-1.5 rounded-lg bg-slate-900 px-3 text-xs font-medium text-white transition enabled:hover:bg-slate-700 disabled:opacity-30 dark:bg-white dark:text-slate-900 dark:enabled:hover:bg-slate-200"
          >
            {mode === 'text' ? <Type className="h-3.5 w-3.5" /> : <Link2 className="h-3.5 w-3.5" />}
            {mode === 'text' ? 'Add text' : lines.length > 1 ? `Add ${lines.length} URLs` : 'Add URL'}
            <ArrowRight className="h-3.5 w-3.5" />
          </button>
        </div>
      </div>

      <input
        ref={fileRef}
        type="file"
        accept="application/pdf,image/*"
        multiple
        hidden
        onChange={(e) => { routeFiles(e.target.files); e.target.value = '' }}
      />
    </div>
  )
}
