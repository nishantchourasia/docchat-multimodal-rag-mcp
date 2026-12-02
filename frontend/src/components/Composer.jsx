import { useEffect, useRef, useState } from 'react'
import clsx from 'clsx'
import { ArrowUp, ImagePlus, Loader2, Square, X, AlertCircle } from 'lucide-react'
import LanguagePill from './LanguagePill'

/** Chat input: autosizing textarea, paste/drop/attach images, language selector above. */
export default function Composer({
  onSend, onStop, streaming, language, onLanguage,
  attachments, onAddImages, onRemoveAttachment, onPdf, placeholder,
}) {
  const [text, setText] = useState('')
  const [dragging, setDragging] = useState(false)
  const taRef = useRef(null)
  const fileRef = useRef(null)

  useEffect(() => {
    const ta = taRef.current
    if (!ta) return
    ta.style.height = 'auto'
    ta.style.height = Math.min(ta.scrollHeight, 220) + 'px'
  }, [text])

  const uploading = attachments.some((a) => a.status === 'uploading')
  const canSend = !streaming && !uploading && (text.trim() || attachments.some((a) => a.status === 'ready'))

  const send = () => {
    if (!canSend) return
    onSend(text.trim())
    setText('')
  }

  const routeFiles = (files) => {
    const list = Array.from(files || [])
    const imgs = list.filter((f) => f.type.startsWith('image/'))
    if (imgs.length) onAddImages(imgs)
    list.filter((f) => f.name.toLowerCase().endsWith('.pdf')).forEach(onPdf)
  }

  return (
    <div className="w-full">
      <div className="mb-2 flex justify-center">
        <LanguagePill value={language} onChange={onLanguage} />
      </div>

      <div
        onDragOver={(e) => { e.preventDefault(); setDragging(true) }}
        onDragLeave={() => setDragging(false)}
        onDrop={(e) => { e.preventDefault(); setDragging(false); routeFiles(e.dataTransfer.files) }}
        className={clsx(
          'glass rounded-3xl p-2 transition focus-within:ring-4 focus-within:ring-indigo-500/10',
          dragging && 'ring-2 ring-indigo-400/70',
        )}
      >
        {attachments.length > 0 && (
          <div className="flex flex-wrap gap-2 px-2 pb-1 pt-2">
            {attachments.map((a) => (
              <div key={a.id} className="group relative h-16 w-16 overflow-hidden rounded-xl border border-slate-200 dark:border-white/10">
                <img src={a.preview} alt="" className="h-full w-full object-cover" />
                {a.status !== 'ready' && (
                  <div className="absolute inset-0 grid place-items-center bg-black/40">
                    {a.status === 'uploading'
                      ? <Loader2 className="h-4 w-4 animate-spin text-white" />
                      : <AlertCircle className="h-4 w-4 text-rose-300" />}
                  </div>
                )}
                <button
                  onClick={() => onRemoveAttachment(a.id)}
                  className="absolute right-0.5 top-0.5 grid h-5 w-5 place-items-center rounded-full bg-black/60 text-white opacity-0 transition group-hover:opacity-100"
                >
                  <X className="h-3 w-3" />
                </button>
              </div>
            ))}
          </div>
        )}

        <div className="flex items-end gap-1">
          <button
            onClick={() => fileRef.current?.click()}
            className="grid h-10 w-10 shrink-0 place-items-center rounded-2xl text-slate-500 transition hover:bg-slate-100 hover:text-slate-800 dark:hover:bg-white/10 dark:hover:text-slate-100"
            title="Attach image / diagram"
          >
            <ImagePlus className="h-5 w-5" />
          </button>
          <textarea
            ref={taRef}
            rows={1}
            value={text}
            onChange={(e) => setText(e.target.value)}
            onPaste={(e) => {
              if (e.clipboardData.files?.length) { e.preventDefault(); routeFiles(e.clipboardData.files) }
            }}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); send() }
            }}
            placeholder={placeholder || 'Ask in English, हिंदी or Hinglish… (paste an image too)'}
            className="scroll-thin max-h-[220px] min-h-10 flex-1 resize-none bg-transparent px-2 py-2.5 text-[15px] outline-none placeholder:text-slate-400 dark:placeholder:text-slate-500"
          />
          {streaming ? (
            <button
              onClick={onStop}
              className="grid h-10 w-10 shrink-0 place-items-center rounded-2xl bg-slate-900 text-white transition hover:bg-slate-700 dark:bg-white dark:text-slate-900"
              title="Stop"
            >
              <Square className="h-3.5 w-3.5 fill-current" />
            </button>
          ) : (
            <button
              onClick={send}
              disabled={!canSend}
              className="grid h-10 w-10 shrink-0 place-items-center rounded-2xl bg-gradient-to-br from-indigo-500 to-cyan-500 text-white shadow-md shadow-indigo-500/25 transition enabled:hover:brightness-110 disabled:opacity-30 disabled:shadow-none"
              title="Send (Enter)"
            >
              <ArrowUp className="h-5 w-5" />
            </button>
          )}
        </div>
      </div>
      <input ref={fileRef} type="file" accept="image/*" multiple hidden onChange={(e) => { routeFiles(e.target.files); e.target.value = '' }} />
    </div>
  )
}
