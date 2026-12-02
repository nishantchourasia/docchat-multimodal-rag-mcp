import { useCallback, useEffect, useRef, useState } from 'react'
import { CheckCircle2, AlertCircle, X, FileSearch, Languages, ScanEye } from 'lucide-react'
import Header from './components/Header'
import SourceDropCard from './components/SourceDropCard'
import SourcesSidebar from './components/SourcesSidebar'
import Composer from './components/Composer'
import Message from './components/Message'
import { useTheme } from './hooks/useTheme'
import { api, rotateSessionId, streamChat } from './lib/api'

const uid = () => Math.random().toString(36).slice(2, 10)

const SUGGESTIONS = [
  'Summarize the key ideas in 5 bullet points',
  'इस डॉक्यूमेंट का मुख्य निष्कर्ष क्या है?',
  'Is diagram mein kya dikhaya gaya hai? Simple Hinglish mein samjhao',
  'Explain the methodology in Hindi, keep technical terms in English',
]

function Toasts({ toasts, onClose }) {
  return (
    <div className="pointer-events-none fixed bottom-5 right-5 z-50 flex w-80 flex-col gap-2">
      {toasts.map((t) => (
        <div key={t.id} className="glass pointer-events-auto flex animate-fade-up items-start gap-2.5 rounded-2xl p-3 text-sm">
          {t.kind === 'error'
            ? <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-500" />
            : <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-500" />}
          <div className="min-w-0 flex-1 break-words">{t.text}</div>
          <button onClick={() => onClose(t.id)} className="text-slate-400 hover:text-slate-600"><X className="h-4 w-4" /></button>
        </div>
      ))}
    </div>
  )
}

function BackgroundGlow() {
  return (
    <div aria-hidden className="pointer-events-none fixed inset-0 -z-0 overflow-hidden">
      <div className="absolute -top-40 left-1/2 h-[480px] w-[880px] -translate-x-1/2 rounded-full bg-gradient-to-r from-indigo-400/20 via-cyan-300/20 to-fuchsia-300/15 blur-3xl dark:from-indigo-600/15 dark:via-cyan-500/10 dark:to-fuchsia-600/10" />
      <div className="absolute bottom-0 right-0 h-72 w-72 rounded-full bg-cyan-300/10 blur-3xl dark:bg-cyan-500/5" />
    </div>
  )
}

export default function App() {
  const { dark, toggle } = useTheme()
  const [sources, setSources] = useState([])
  const [pending, setPending] = useState([])
  const [messages, setMessages] = useState([])
  const [attachments, setAttachments] = useState([])
  const [language, setLanguage] = useState(() => localStorage.getItem('dc_lang') || 'auto')
  const [streaming, setStreaming] = useState(false)
  const [toasts, setToasts] = useState([])
  const abortRef = useRef(null)
  const bottomRef = useRef(null)

  useEffect(() => localStorage.setItem('dc_lang', language), [language])

  const toast = useCallback((text, kind = 'ok') => {
    const id = uid()
    setToasts((t) => [...t, { id, text, kind }])
    setTimeout(() => setToasts((t) => t.filter((x) => x.id !== id)), kind === 'error' ? 7000 : 3500)
  }, [])

  const refreshSources = useCallback(async () => {
    try { setSources((await api.listSources()).sources || []) } catch { /* backend down */ }
  }, [])
  useEffect(() => { refreshSources() }, [refreshSources])

  useEffect(() => { bottomRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' }) }, [messages])

  // ---------------------------------------------------------------- ingestion
  const runIngest = useCallback(async (kind, label, fn) => {
    const id = uid()
    setPending((p) => [{ id, kind, label, status: 'running' }, ...p])
    try {
      const res = await fn()
      setPending((p) => p.filter((x) => x.id !== id))
      const extra = res.image_chunks ? ` + ${res.image_chunks} diagrams` : ''
      toast(`Indexed “${res.source_name}” — ${res.text_chunks} chunks${extra}`)
      refreshSources()
    } catch (e) {
      setPending((p) => p.map((x) => (x.id === id ? { ...x, status: 'error', error: e.message } : x)))
    }
  }, [refreshSources, toast])

  const addPdf = (file) => runIngest('pdf', file.name, () => api.ingestPdf(file))
  const addUrl = (url) => runIngest('url', url, () => api.ingestUrl(url))
  const addText = (text) => runIngest('text', text.trim().slice(0, 60) || 'Pasted text', () => api.ingestText(text))

  const addImages = (files) => {
    files.forEach(async (file) => {
      const id = uid()
      setAttachments((a) => [...a, { id, preview: URL.createObjectURL(file), status: 'uploading' }])
      try {
        const res = await api.uploadImage(file)
        setAttachments((a) => a.map((x) => (x.id === id ? { ...x, status: 'ready', image_path: res.image_path, url: res.url } : x)))
      } catch (e) {
        setAttachments((a) => a.map((x) => (x.id === id ? { ...x, status: 'error' } : x)))
        toast(`Image upload failed: ${e.message}`, 'error')
      }
    })
  }

  const deleteSource = async (id) => {
    setSources((s) => s.filter((x) => x.source_id !== id))
    try { await api.deleteSource(id) } catch (e) { toast(e.message, 'error') }
    refreshSources()
  }

  const newSession = async () => {
    abortRef.current?.abort()
    try { await api.clearSession() } catch { /* ignore */ }
    rotateSessionId()
    setSources([]); setPending([]); setMessages([]); setAttachments([])
  }

  // ---------------------------------------------------------------- chat
  const patchMsg = (id, fn) => setMessages((ms) => ms.map((m) => (m.id === id ? fn(m) : m)))

  const send = async (text) => {
    const ready = attachments.filter((a) => a.status === 'ready')
    const history = messages
      .filter((m) => m.content && !m.error)
      .map((m) => ({ role: m.role, content: m.content }))
    const userMsg = { id: uid(), role: 'user', content: text, images: ready.map((a) => a.url) }
    const botId = uid()
    setMessages((ms) => [...ms, userMsg, { id: botId, role: 'assistant', content: '', tools: [], citations: [], streaming: true }])
    setAttachments([])
    setStreaming(true)

    const ctrl = new AbortController()
    abortRef.current = ctrl
    try {
      await streamChat(
        { message: text, language, history, image_paths: ready.map((a) => a.image_path) },
        (ev) => {
          switch (ev.type) {
            case 'token':
              patchMsg(botId, (m) => ({ ...m, content: m.content + ev.text }))
              break
            case 'tool_start':
              patchMsg(botId, (m) => ({ ...m, tools: [...m.tools, { id: ev.id, name: ev.name, args: ev.args, status: 'running' }] }))
              break
            case 'tool_end':
              patchMsg(botId, (m) => ({
                ...m,
                tools: m.tools.map((t) => (t.id === ev.id ? { ...t, status: ev.ok ? 'done' : 'error', summary: ev.summary } : t)),
              }))
              break
            case 'citations':
              patchMsg(botId, (m) => ({ ...m, citations: ev.items }))
              break
            case 'sources_changed':
              refreshSources()
              break
            case 'error':
              patchMsg(botId, (m) => ({ ...m, error: ev.message }))
              break
            default:
          }
        },
        ctrl.signal,
      )
    } catch (e) {
      if (e.name !== 'AbortError') patchMsg(botId, (m) => ({ ...m, error: e.message }))
    } finally {
      patchMsg(botId, (m) => ({ ...m, streaming: false }))
      setStreaming(false)
    }
  }

  const composerProps = {
    onSend: send,
    onStop: () => abortRef.current?.abort(),
    streaming,
    language,
    onLanguage: setLanguage,
    attachments,
    onAddImages: addImages,
    onRemoveAttachment: (id) => setAttachments((a) => a.filter((x) => x.id !== id)),
    onPdf: addPdf,
  }
  const dropProps = { onPdf: addPdf, onUrl: addUrl, onText: addText, onImages: addImages }

  const isLanding = !sources.length && !pending.length && !messages.length

  return (
    <div className="relative flex h-full flex-col">
      <BackgroundGlow />
      <Header dark={dark} onToggleTheme={toggle} onNewSession={newSession} showNew={!isLanding} />

      {isLanding ? (
        // ------------------------------------------------------------ LANDING
        <main className="relative z-10 flex flex-1 flex-col items-center overflow-y-auto px-4 pb-10 pt-[8vh]">
          <div className="w-full max-w-2xl">
            <div className="mb-8 text-center">
              <h1 className="bg-gradient-to-br from-slate-900 to-slate-500 bg-clip-text text-4xl font-semibold tracking-tight text-transparent sm:text-5xl dark:from-white dark:to-slate-400">
                Ask anything about your documents
              </h1>
              <p className="mt-3 text-slate-500 dark:text-slate-400">
                Drop a PDF, paste a link or text — then chat in English, हिंदी or Hinglish. No sign-up.
              </p>
            </div>

            <SourceDropCard {...dropProps} />

            <div className="mt-6 grid grid-cols-1 gap-2 text-xs text-slate-500 sm:grid-cols-3 dark:text-slate-400">
              {[
                [FileSearch, 'Grounded answers with page citations'],
                [ScanEye, 'Reads diagrams, charts & screenshots'],
                [Languages, 'Hindi ⇄ English ⇄ Hinglish'],
              ].map(([Icon, label]) => (
                <div key={label} className="flex items-center justify-center gap-2 rounded-xl py-2">
                  <Icon className="h-4 w-4 text-indigo-500" /> {label}
                </div>
              ))}
            </div>

            <div className="mt-8">
              <Composer {...composerProps} placeholder="…or just ask a question / paste an image here" />
            </div>
          </div>
        </main>
      ) : (
        // ------------------------------------------------------------ WORKSPACE
        <main className="relative z-10 mx-auto flex min-h-0 w-full max-w-[1400px] flex-1 gap-6 px-4 pb-4 sm:px-6">
          <div className="hidden w-[300px] shrink-0 pt-2 lg:block">
            <SourcesSidebar
              sources={sources}
              pending={pending}
              onDelete={deleteSource}
              onDismissPending={(id) => setPending((p) => p.filter((x) => x.id !== id))}
              dropProps={dropProps}
            />
          </div>

          <section className="flex min-w-0 flex-1 flex-col">
            <div className="scroll-thin min-h-0 flex-1 overflow-y-auto">
              <div className="mx-auto max-w-3xl space-y-8 px-1 py-6">
                {/* mobile: compact add-source box */}
                <div className="lg:hidden"><SourceDropCard compact {...dropProps} /></div>

                {!messages.length && (
                  <div className="animate-fade-up py-10 text-center">
                    <p className="mb-4 text-sm text-slate-500 dark:text-slate-400">
                      {pending.length ? 'Indexing your sources… you can start asking meanwhile.' : 'Your sources are ready. Try asking:'}
                    </p>
                    <div className="flex flex-wrap justify-center gap-2">
                      {SUGGESTIONS.map((s) => (
                        <button key={s} onClick={() => send(s)} className="glass rounded-full px-3.5 py-1.5 text-sm transition hover:-translate-y-0.5">
                          {s}
                        </button>
                      ))}
                    </div>
                  </div>
                )}

                {messages.map((m) => <Message key={m.id} msg={m} />)}
                <div ref={bottomRef} />
              </div>
            </div>
            <div className="mx-auto w-full max-w-3xl pt-2">
              <Composer {...composerProps} />
              <p className="mt-2 text-center text-[11px] text-slate-400">
                Answers are AI-generated from your sources and may contain mistakes — check the citations.
              </p>
            </div>
          </section>
        </main>
      )}

      <Toasts toasts={toasts} onClose={(id) => setToasts((t) => t.filter((x) => x.id !== id))} />
    </div>
  )
}
