import { useEffect, useMemo, useRef, useState } from 'react'
import {
  AlertCircle,
  BarChart3,
  Bot,
  Brain,
  CheckCircle2,
  Clock,
  Crown,
  Database,
  FileText,
  FileUp,
  FolderOpen,
  History,
  Image,
  Loader2,
  Medal,
  MessageSquare,
  Plus,
  RefreshCcw,
  Rocket,
  Scale,
  Send,
  Sparkles,
  Trophy,
  UploadCloud,
  XCircle,
} from 'lucide-react'

const API = ''

async function api(path, options = {}) {
  const response = await fetch(`${API}${path}`, options)
  if (!response.ok) {
    let message = `Error HTTP ${response.status}`
    try {
      const data = await response.json()
      message = data.detail || message
    } catch (_) {}
    throw new Error(message)
  }
  return response.json()
}

function Badge({ children, tone = 'neutral' }) {
  return <span className={`badge badge-${tone}`}>{children}</span>
}

function EmptyState({ icon: Icon, title, text }) {
  return (
    <div className="empty-state">
      <Icon size={42} />
      <h3>{title}</h3>
      <p>{text}</p>
    </div>
  )
}
function formatMs(value) {
  const n = Number(value || 0)
  if (!Number.isFinite(n)) return '0 ms'
  return `${Math.round(n)} ms`
}

function average(values) {
  if (!values.length) return 0
  return values.reduce((acc, v) => acc + v, 0) / values.length
}

function median(values) {
  if (!values.length) return 0
  const sorted = [...values].sort((a, b) => a - b)
  const mid = Math.floor(sorted.length / 2)
  return sorted.length % 2 === 0
    ? (sorted[mid - 1] + sorted[mid]) / 2
    : sorted[mid]
}

function standardDeviation(values) {
  if (!values.length) return 0
  const avg = average(values)
  const variance = average(values.map((v) => (v - avg) ** 2))
  return Math.sqrt(variance)
}

function percentile(values, p) {
  if (!values.length) return 0
  const sorted = [...values].sort((a, b) => a - b)
  const index = Math.ceil((p / 100) * sorted.length) - 1
  return sorted[Math.max(0, Math.min(index, sorted.length - 1))]
}

function buildHistogram(values, binCount = 6) {
  if (!values.length) return []

  const min = Math.min(...values)
  const max = Math.max(...values)

  if (min === max) {
    return [{
      label: `${Math.round(min)}-${Math.round(max)} ms`,
      count: values.length,
      min,
      max,
    }]
  }

  const width = (max - min) / binCount
  const bins = Array.from({ length: binCount }, (_, i) => {
    const start = min + i * width
    const end = i === binCount - 1 ? max : start + width
    return {
      label: `${Math.round(start)}-${Math.round(end)} ms`,
      count: 0,
      min: start,
      max: end,
    }
  })

  values.forEach((v) => {
    let index = Math.floor((v - min) / width)
    if (index >= binCount) index = binCount - 1
    bins[index].count += 1
  })

  return bins
}

function ModelSelect({ models, selected, onChange, onlyConfigured = false }) {
  const shownModels = onlyConfigured ? models.filter((m) => m.configured) : models
  return (
    <select value={selected} onChange={(e) => onChange(e.target.value)}>
      {shownModels.map((m) => (
        <option key={m.key} value={m.key}>
          {m.display_name} {m.configured ? '✅' : '⚠️'}
        </option>
      ))}
    </select>
  )
}

function ChatMode({ models, repositories, refreshHistory, openConversationId, onOpenedConversation }) {
  const [mode, setMode] = useState('normal')
  const [modelKey, setModelKey] = useState('demo-local')
  const [repoId, setRepoId] = useState('')
  const [message, setMessage] = useState('')
  const [conversationId, setConversationId] = useState(null)
  const [conversationTitle, setConversationTitle] = useState('Nueva conversación')
  const [messages, setMessages] = useState([])
  const [loading, setLoading] = useState(false)
  const [sources, setSources] = useState([])
  const [status, setStatus] = useState('')
  const chatEndRef = useRef(null)

  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' })
  }, [messages, loading])

  useEffect(() => {
    if (!openConversationId) return
    loadConversation(openConversationId)
  }, [openConversationId])

  async function loadConversation(id) {
    setLoading(true)
    setStatus('Cargando conversación anterior...')
    try {
      const data = await api(`/api/conversations/${id}`)
      const c = data.conversation
      setConversationId(c.id)
      setConversationTitle(c.title || `Conversación ${c.id}`)
      setMode(c.mode || 'normal')
      setModelKey(c.model_key || 'demo-local')
      setRepoId(c.repository_id ? String(c.repository_id) : '')
      setMessages((data.messages || []).map((m) => ({
        role: m.role,
        content: m.content,
        model: m.model_key,
        latency: m.latency_ms,
      })))
      setSources([])
      setStatus('Conversación cargada. Puedes seguir escribiendo y se guardará en el mismo hilo.')
      onOpenedConversation?.()
    } catch (error) {
      setStatus(`No pude abrir la conversación: ${error.message}`)
    } finally {
      setLoading(false)
    }
  }

  function newConversation() {
    setConversationId(null)
    setConversationTitle('Nueva conversación')
    setMessages([])
    setSources([])
    setMessage('')
    setStatus('Nueva conversación lista.')
  }

  async function submitMessage() {
    if (loading) return
    if (!message.trim()) return
    if (mode === 'rag' && !repoId) {
      alert('Selecciona un repositorio para el modo aprendizaje.')
      return
    }
    const userText = message.trim()
    setMessages((prev) => [...prev, { role: 'user', content: userText }])
    setMessage('')
    setLoading(true)
    setStatus('')
    try {
      const data = await api('/api/chat', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          model_key: modelKey,
          message: userText,
          conversation_id: conversationId,
          repository_id: repoId ? Number(repoId) : null,
          mode,
        }),
      })
      setConversationId(data.conversation_id)
      if (conversationTitle === 'Nueva conversación') {
        setConversationTitle(userText.slice(0, 70))
      }
      setMessages((prev) => [
        ...prev,
        { role: 'assistant', content: data.answer || 'El modelo no devolvió texto.', model: data.model_key, latency: data.latency_ms, error: data.error },
      ])
      setSources(data.sources || [])
      refreshHistory()
    } catch (error) {
      setMessages((prev) => [...prev, { role: 'assistant', content: `Error: ${error.message}`, error: true }])
    } finally {
      setLoading(false)
    }
  }

  function handleSubmit(e) {
    e.preventDefault()
    submitMessage()
  }

  function handleKeyDown(e) {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      submitMessage()
    }
  }

  const visibleSources = sources.slice(0, 3)

  return (
    <section className="grid-two chat-layout">
      <div className="panel glass chat-panel">
        <div className="panel-title between">
          <div className="panel-title compact-title">
            <MessageSquare />
            <div>
              <h2>Chatbot normal / aprendizaje</h2>
              <p>{conversationId ? `Retomando: ${conversationTitle}` : 'Elige un modelo y conversa. Enter envía, Shift + Enter hace salto de línea.'}</p>
            </div>
          </div>
          <button type="button" className="ghost-button" onClick={newConversation}><Plus size={17} /> Nueva</button>
        </div>

        <div className="form-grid">
          <label>
            Modo
            <select value={mode} onChange={(e) => setMode(e.target.value)}>
              <option value="normal">Uso normal chatbot</option>
              <option value="rag">Aprendizaje seleccionado</option>
            </select>
          </label>
          <label>
            Modelo
            <ModelSelect models={models} selected={modelKey} onChange={setModelKey} />
          </label>
          {mode === 'rag' && (
            <label className="full">
              Repositorio documental
              <select value={repoId} onChange={(e) => setRepoId(e.target.value)}>
                <option value="">Selecciona repositorio</option>
                {repositories.map((r) => (
                  <option key={r.id} value={r.id}>
                    {r.name} · {r.documents || 0} docs · {r.chunks || 0} fragmentos
                  </option>
                ))}
              </select>
            </label>
          )}
        </div>

        {status && <p className="status slim-status">{status}</p>}

        <div className="chat-window">
          {messages.length === 0 ? (
            <EmptyState icon={Bot} title="Listo para conversar" text="Prueba algo como: ¿cuánto es 5+5x25? o pregunta por un documento cargado." />
          ) : (
            messages.map((m, i) => (
              <div key={i} className={`bubble ${m.role === 'user' ? 'user' : 'assistant'} ${m.error ? 'error' : ''}`}>
                <div className="bubble-meta">
                  <strong>{m.role === 'user' ? 'Tú' : m.model || 'Asistente'}</strong>
                  {m.latency ? <span><Clock size={13} /> {m.latency} ms</span> : null}
                </div>
                <p>{m.content}</p>
              </div>
            ))
          )}
          {loading && <div className="typing"><Loader2 className="spin" /> Pensando y redactando respuesta...</div>}
          <div ref={chatEndRef} />
        </div>

        <form onSubmit={handleSubmit} className="composer">
          <textarea
            value={message}
            onChange={(e) => setMessage(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder="Escribe tu pregunta... Enter para enviar"
          />
          <button disabled={loading || !message.trim()} type="submit">
            {loading ? <Loader2 className="spin" /> : <Send />} Enviar
          </button>
        </form>
      </div>

      <div className="panel side-card sources-panel">
        <h3><Brain /> Fuentes usadas por el RAG</h3>
        {sources.length === 0 ? (
          <p className="muted">En modo aprendizaje aquí aparecerán las fuentes que ayudaron a construir la respuesta.</p>
        ) : (
          <>
            <div className="source-summary">
              <CheckCircle2 size={18} />
              <span>{sources.length} fragmentos recuperados. Mostrando los {visibleSources.length} más relevantes.</span>
            </div>
            {visibleSources.map((s, idx) => (
              <details className="source source-detail" key={s.chunk_id} open={idx === 0}>
                <summary>
                  <span><FileText size={16} /> <strong>{s.filename}</strong></span>
                  <Badge tone="blue">score {s.score}</Badge>
                </summary>
                <p>{s.content.slice(0, 520)}{s.content.length > 520 ? '...' : ''}</p>
              </details>
            ))}
          </>
        )}
      </div>
    </section>
  )
}

function Repositories({ repositories, refreshRepositories }) {
  const [name, setName] = useState('')
  const [description, setDescription] = useState('')
  const [selectedRepo, setSelectedRepo] = useState('')
  const [file, setFile] = useState(null)
  const [documents, setDocuments] = useState([])
  const [loading, setLoading] = useState(false)
  const [status, setStatus] = useState('')

  useEffect(() => {
    if (selectedRepo) loadDocuments(selectedRepo)
  }, [selectedRepo])

  async function createRepo(e) {
    e.preventDefault()
    if (!name.trim()) return
    setLoading(true)
    try {
      const data = await api('/api/repositories', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ name, description }),
      })
      setName('')
      setDescription('')
      setSelectedRepo(String(data.repository.id))
      await refreshRepositories()
      setStatus('Repositorio creado correctamente.')
    } catch (error) {
      setStatus(`Error: ${error.message}`)
    } finally {
      setLoading(false)
    }
  }

  async function loadDocuments(repoId) {
    const data = await api(`/api/repositories/${repoId}/documents`)
    setDocuments(data.documents || [])
  }

  async function uploadFile(e) {
    e.preventDefault()
    if (!selectedRepo || !file) return
    const formData = new FormData()
    formData.append('file', file)
    setLoading(true)
    setStatus('Subiendo e indexando archivo...')
    try {
      const data = await api(`/api/repositories/${selectedRepo}/upload`, {
        method: 'POST',
        body: formData,
      })
      setFile(null)
      await loadDocuments(selectedRepo)
      await refreshRepositories()
      setStatus(`Archivo indexado: ${data.chunks_indexed} fragmentos. ${data.notes || ''}`)
    } catch (error) {
      setStatus(`Error: ${error.message}`)
    } finally {
      setLoading(false)
    }
  }

  return (
    <section className="grid-two">
      <div className="panel glass">
        <div className="panel-title">
          <Database />
          <div>
            <h2>Repositorios de aprendizaje</h2>
            <p>Sube tus archivos. El sistema los fragmenta e indexa para responder con RAG.</p>
          </div>
        </div>

        <form onSubmit={createRepo} className="repo-form">
          <input value={name} onChange={(e) => setName(e.target.value)} placeholder="Nombre del repositorio, ej. Proyecto dashboard" />
          <input value={description} onChange={(e) => setDescription(e.target.value)} placeholder="Descripción breve" />
          <button disabled={loading || !name.trim()}><Sparkles /> Crear</button>
        </form>

        <form onSubmit={uploadFile} className="upload-box">
          <label>
            Selecciona repositorio
            <select value={selectedRepo} onChange={(e) => setSelectedRepo(e.target.value)}>
              <option value="">Elegir...</option>
              {repositories.map((r) => (
                <option key={r.id} value={r.id}>{r.name}</option>
              ))}
            </select>
          </label>
          <label className="file-input">
            <UploadCloud />
            <span>{file ? file.name : 'Elegir archivo PDF, Word, Excel, PPT, TXT, JSON, etc.'}</span>
            <input type="file" onChange={(e) => setFile(e.target.files?.[0] || null)} />
          </label>
          <button disabled={!selectedRepo || !file || loading}>{loading ? <Loader2 className="spin" /> : <FileUp />} Subir e indexar</button>
        </form>
        {status && <p className="status">{status}</p>}
      </div>

      <div className="panel side-card">
        <h3><Database /> Repositorios</h3>
        {repositories.length === 0 ? (
          <p className="muted">Aún no hay repositorios creados.</p>
        ) : (
          <div className="repo-list">
            {repositories.map((r) => (
              <button key={r.id} type="button" className={String(r.id) === selectedRepo ? 'repo-item active' : 'repo-item'} onClick={() => setSelectedRepo(String(r.id))}>
                <strong>{r.name}</strong>
                <span>{r.documents || 0} documentos · {r.chunks || 0} fragmentos</span>
              </button>
            ))}
          </div>
        )}

        <h3 className="mt"><FileUp /> Documentos</h3>
        {documents.length === 0 ? <p className="muted">Selecciona un repositorio para ver documentos.</p> : documents.map((d) => (
          <article className="doc" key={d.id}>
            <strong>{d.filename}</strong>
            <span>{d.status} · {d.chars} caracteres</span>
            {d.notes ? <small>{d.notes}</small> : null}
          </article>
        ))}
      </div>
    </section>
  )
}

function Arena({ models, repositories, refreshHistory }) {
  const configured = models.filter((m) => m.configured)
  const [mode, setMode] = useState('general')
  const [evaluationMode, setEvaluationMode] = useState('scored')
  const [repoId, setRepoId] = useState('')
  const [prompt, setPrompt] = useState('¿Cuánto es 5+5x25? Explica brevemente.')
  const [selected, setSelected] = useState(() => ['demo-local'])
  const [loading, setLoading] = useState(false)
  const [result, setResult] = useState(null)

  useEffect(() => {
    if (configured.length >= 2 && selected.length < 2) {
      setSelected(configured.slice(0, 3).map((m) => m.key))
    }
  }, [models])

  function toggleModel(key) {
    setSelected((prev) => prev.includes(key) ? prev.filter((x) => x !== key) : [...prev, key])
  }

  async function runArena(e) {
    e.preventDefault()
    if (selected.length < 2) {
      alert('Selecciona mínimo dos modelos para competir.')
      return
    }
    if (mode === 'rag' && !repoId) {
      alert('Selecciona repositorio para comparación documental.')
      return
    }
    setLoading(true)
    setResult(null)
    try {
      const data = await api('/api/compare', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          model_keys: selected,
          prompt,
          mode,
          evaluation_mode: evaluationMode,
          repository_id: repoId ? Number(repoId) : null,
        }),
      })
      setResult(data)
      refreshHistory()
    } catch (error) {
      alert(error.message)
    } finally {
      setLoading(false)
    }
  }

  function handleArenaKeyDown(e) {
    if (e.key === 'Enter' && e.ctrlKey) {
      e.preventDefault()
      document.getElementById('arena-submit')?.click()
    }
  }

  const isScored = evaluationMode === 'scored'
  const resultIsScored = result?.evaluation_mode !== 'direct'

  return (
    <section className="panel glass">
      <div className="panel-title">
        <Scale />
        <div>
          <h2>Modo comparativo: arena de chatbots</h2>
          <p>
            Elige si quieres una comparación directa, donde todas las IA responden sin calificarse,
            o una comparación con calificación cruzada de 1 a 100.
          </p>
        </div>
      </div>

      <form onSubmit={runArena} className="arena-form">
        <div className="form-grid">
          <label>
            Tipo de competencia
            <select value={mode} onChange={(e) => setMode(e.target.value)}>
              <option value="general">Chatbot general</option>
              <option value="rag">Aprendizaje seleccionado</option>
            </select>
          </label>

          <label>
            Evaluación de respuestas
            <select value={evaluationMode} onChange={(e) => setEvaluationMode(e.target.value)}>
              <option value="direct">Sin calificación: solo respuestas</option>
              <option value="scored">Con calificación cruzada</option>
            </select>
          </label>

          {mode === 'rag' && (
            <label>
              Repositorio
              <select value={repoId} onChange={(e) => setRepoId(e.target.value)}>
                <option value="">Selecciona...</option>
                {repositories.map((r) => (
                  <option key={r.id} value={r.id}>{r.name}</option>
                ))}
              </select>
            </label>
          )}
        </div>

        <div className="hint-card arena-mode-note">
          {isScored ? (
            <>
              <strong>Con calificación:</strong> cada IA responde y luego las demás IA califican su respuesta.
              El sistema calcula promedio de calidad y, si hay empate, usa el menor tiempo como desempate.
            </>
          ) : (
            <>
              <strong>Sin calificación:</strong> todas las IA responden en paralelo y el sistema guarda las respuestas y tiempos,
              pero no hace evaluación cruzada ni declara ganador.
            </>
          )}
        </div>

        <div className="models-grid">
          {models.map((m) => (
            <label key={m.key} className={`model-card ${selected.includes(m.key) ? 'selected' : ''} ${!m.configured ? 'disabled' : ''}`}>
              <input type="checkbox" checked={selected.includes(m.key)} disabled={!m.configured} onChange={() => toggleModel(m.key)} />
              <div>
                <strong>{m.display_name}</strong>
                <span>{m.provider} · {m.model}</span>
              </div>
              {m.configured ? <Badge tone="green">listo</Badge> : <Badge tone="yellow">configurar</Badge>}
            </label>
          ))}
        </div>

        <textarea className="arena-prompt" value={prompt} onChange={(e) => setPrompt(e.target.value)} onKeyDown={handleArenaKeyDown} placeholder="Pregunta para ponerlos a competir... Ctrl + Enter inicia" />
        <button id="arena-submit" disabled={loading} className="big-button">{loading ? <Loader2 className="spin" /> : <Trophy />} Iniciar competencia</button>
      </form>

      {result && (
        <div className="arena-results">
          <div className="winner-card">
            <Crown />
            <div>
              {resultIsScored ? (
                <>
                  <h3>Ganador: {result.winner_model || 'sin ganador'}</h3>
                  <p>Se determinó por promedio de calificación y, en empate, por menor tiempo.</p>
                </>
              ) : (
                <>
                  <h3>Comparación sin calificación</h3>
                  <p>Las IA respondieron en paralelo. Se guardaron respuestas y tiempos, pero no se calculó ganador.</p>
                </>
              )}
            </div>
          </div>

          <div className="answer-grid">
            {result.answers.map((a, idx) => (
              <article className={`answer-card ${resultIsScored && a.model_key === result.winner_model ? 'winner' : ''}`} key={a.model_key}>
                <div className="answer-head">
                  <h3>{idx + 1}. {a.model_key}</h3>
                  <Badge tone={a.error ? 'red' : 'blue'}>{a.latency_ms} ms</Badge>
                </div>

                {resultIsScored ? (
                  <div className="score-line"><Medal /> Promedio: <strong>{a.avg_score ?? 0}</strong>/100</div>
                ) : (
                  <div className="score-line"><Clock /> Respuesta directa sin calificación cruzada</div>
                )}

                {a.error ? <p className="error-text">{a.error}</p> : <p>{a.answer}</p>}

                {resultIsScored && (
                  <details>
                    <summary>Ver calificaciones cruzadas</summary>
                    {a.scores?.length ? a.scores.map((s, i) => (
                      <div className="judge" key={i}>
                        <strong>{s.judge_model}</strong> calificó <b>{s.score}/100</b>
                        <span>{s.justification}</span>
                      </div>
                    )) : <p className="muted">No hay calificaciones registradas.</p>}
                  </details>
                )}
              </article>
            ))}
          </div>
        </div>
      )}
    </section>
  )
}

function ImageLab() {
  const [prompt, setPrompt] = useState('Un robot docente amigable explicando inteligencia artificial en un aula rural, estilo ilustración moderna')
  const [width, setWidth] = useState(1024)
  const [height, setHeight] = useState(1024)
  const [result, setResult] = useState(null)
  const [requesting, setRequesting] = useState(false)
  const [imageLoading, setImageLoading] = useState(false)
  const [imageLoaded, setImageLoaded] = useState(false)
  const [imageError, setImageError] = useState('')
  const [attempt, setAttempt] = useState(0)
  const [progress, setProgress] = useState(0)
  const [elapsed, setElapsed] = useState(0)
  const [retryCountdown, setRetryCountdown] = useState(0)

  const MAX_ATTEMPTS = 3
  const RETRY_SECONDS = 10
  const ESTIMATED_SECONDS = 90

  const busy = requesting || imageLoading || retryCountdown > 0

  useEffect(() => {
    if (!imageLoading) return

    setProgress(5)
    setElapsed(0)

    const timer = setInterval(() => {
      setElapsed((seconds) => {
        const next = seconds + 1
        const calculated = Math.min(96, Math.round((next / ESTIMATED_SECONDS) * 100))
        setProgress(calculated)
        return next
      })
    }, 1000)

    return () => clearInterval(timer)
  }, [imageLoading, result?.image_url])

  useEffect(() => {
    if (retryCountdown <= 0) return

    const timer = setTimeout(() => {
      setRetryCountdown((value) => Math.max(0, value - 1))
    }, 1000)

    return () => clearTimeout(timer)
  }, [retryCountdown])

  useEffect(() => {
    if (retryCountdown !== 0) return
    if (!imageError) return
    if (imageLoaded) return
    if (imageLoading) return
    if (attempt >= MAX_ATTEMPTS) return

    requestImage({ auto: true })
  }, [retryCountdown, imageError, imageLoaded, imageLoading, attempt])

  async function requestImage({ auto = false } = {}) {
    if (!prompt.trim()) return
    if (busy && !auto) return

    setRequesting(true)
    setRetryCountdown(0)
    setImageError('')
    setImageLoaded(false)
    setImageLoading(false)

    if (!auto) {
      setResult(null)
      setAttempt(0)
      setProgress(0)
      setElapsed(0)
    }

    try {
      const data = await api('/api/image', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ prompt, width, height }),
      })

      setAttempt((value) => value + 1)
      setResult(data)
      setImageLoading(true)
      setProgress(5)
    } catch (error) {
      setImageError(error.message || 'No se pudo iniciar la generación de imagen.')
      setImageLoading(false)
    } finally {
      setRequesting(false)
    }
  }

  function generate(e) {
    e.preventDefault()
    requestImage()
  }

  function handleImageLoad() {
    setImageLoaded(true)
    setImageLoading(false)
    setImageError('')
    setRetryCountdown(0)
    setProgress(100)
  }

  function handleImageError() {
    setImageLoading(false)
    setImageLoaded(false)

    if (attempt < MAX_ATTEMPTS) {
      setImageError(`La imagen no cargó en el intento ${attempt}. Reintentando automáticamente en ${RETRY_SECONDS} segundos.`)
      setRetryCountdown(RETRY_SECONDS)
    } else {
      setImageError('No se pudo mostrar la imagen después de varios intentos. Cambia un poco el prompt o vuelve a intentar manualmente.')
      setRetryCountdown(0)
    }
  }

  const statusText = requesting
    ? 'Preparando solicitud...'
    : imageLoading
      ? 'Generando y cargando imagen...'
      : retryCountdown > 0
        ? `Reintentando en ${retryCountdown} segundos...`
        : ''

  return (
    <section className="grid-two">
      <div className="panel glass">
        <div className="panel-title">
          <Image />
          <div>
            <h2>Generador gratuito de imágenes</h2>
            <p>Genera una imagen a la vez. El botón queda bloqueado hasta que cargue, falle o termine el reintento.</p>
          </div>
        </div>

        <form onSubmit={generate} className="image-form">
          <textarea
            value={prompt}
            onChange={(e) => setPrompt(e.target.value)}
            disabled={busy}
            placeholder="Describe la imagen que quieres generar..."
          />

          <div className="form-grid">
            <label>
              Ancho
              <input
                type="number"
                value={width}
                min="256"
                max="1536"
                disabled={busy}
                onChange={(e) => setWidth(Number(e.target.value))}
              />
            </label>

            <label>
              Alto
              <input
                type="number"
                value={height}
                min="256"
                max="1536"
                disabled={busy}
                onChange={(e) => setHeight(Number(e.target.value))}
              />
            </label>
          </div>

          <button disabled={busy || !prompt.trim()}>
            {busy ? <Loader2 className="spin" /> : <Sparkles />}
            {busy ? 'Generando imagen...' : 'Generar imagen'}
          </button>
        </form>

        <div className="hint-card">
          <strong>Tiempo estimado:</strong> 10 a 90 segundos.  
          <br />
          Si el proveedor gratuito falla, la app espera 10 segundos y reintenta automáticamente.
        </div>
      </div>

      <div className="panel preview-card image-preview-card">
        {busy && (
          <div className="image-loader">
            <Loader2 className="spin" size={44} />
            <h3>{statusText}</h3>

            {imageLoading && (
              <p>
                Tiempo transcurrido: <strong>{elapsed}s</strong> de aproximadamente <strong>{ESTIMATED_SECONDS}s</strong>.
              </p>
            )}

            {retryCountdown > 0 && (
              <p>
                El generador externo no respondió bien. Nuevo intento automático en:
                <strong> {retryCountdown}s</strong>
              </p>
            )}

            <div className="progress-bar">
              <span style={{ width: `${progress}%` }} />
            </div>

            <small>
              Intento {Math.max(1, attempt)} de {MAX_ATTEMPTS}
            </small>
          </div>
        )}

        {result && (imageLoading || imageLoaded) && (
          <img
            key={result.image_url}
            src={result.image_url}
            alt="Imagen generada por IA"
            className={imageLoaded ? 'generated-image visible' : 'generated-image hidden'}
            onLoad={handleImageLoad}
            onError={handleImageError}
          />
        )}

        {imageLoaded && result && (
          <div className="image-actions">
            <Badge tone="green">
              <CheckCircle2 size={14} /> Imagen lista
            </Badge>

            <button
              type="button"
              className="ghost-button"
              onClick={() => requestImage()}
              disabled={busy}
            >
              <RefreshCcw size={16} /> Recargar / variación
            </button>
          </div>
        )}

        {!busy && imageError && (
          <div className="image-error-box">
            <XCircle size={42} />
            <h3>No se pudo mostrar la imagen</h3>
            <p>{imageError}</p>

            <button type="button" onClick={() => requestImage()} disabled={busy}>
              <RefreshCcw /> Intentar otra vez
            </button>
          </div>
        )}

        {!busy && !result && !imageError && (
          <EmptyState
            icon={Image}
            title="Vista previa"
            text="Aquí aparecerá la imagen generada cuando esté lista."
          />
        )}
      </div>
    </section>
  )
}

function getModelLimitInfo(m) {
  const raw = `${m.key || ''} ${m.display_name || ''} ${m.provider || ''} ${m.model || ''}`.toLowerCase()

  if (raw.includes('demo')) {
    return {
      questions: 'Ilimitadas',
      practicalLimit: 'No es IA real externa; funciona como prueba interna del sistema.',
    }
  }

  if (raw.includes('ollama') || raw.includes('llama3') || raw.includes('gemma') || raw.includes('qwen') || raw.includes('tinyllama')) {
    return {
      questions: 'Ilimitadas por cuota',
      practicalLimit: 'No cobra por tokens. Te limita tu PC: RAM, CPU, temperatura, lentitud y tamaño del modelo.',
    }
  }

  if (raw.includes('gemini')) {
    return {
      questions: 'Depende del modelo y del proyecto en Google AI Studio',
      practicalLimit: 'Maneja RPM, TPM y RPD. En modo repositorio consume más tokens porque envía contexto documental.',
    }
  }

  if (raw.includes('groq')) {
    return {
      questions: 'Hasta 14.400 solicitudes/día para llama-3.1-8b-instant, si no se alcanza antes el límite de tokens',
      practicalLimit: '30 solicitudes/minuto, 6K tokens/minuto y 500K tokens/día. Ideal para velocidad, pero puede devolver 429 si se excede.',
    }
  }

  if (raw.includes('openrouter')) {
    return {
      questions: '50 solicitudes/día si tienes menos de 10 créditos; 1000/día si compras al menos 10 créditos',
      practicalLimit: '20 solicitudes/minuto en modelos gratuitos. En modo arena se consume rápido porque una pregunta genera varias llamadas.',
    }
  }

  if (raw.includes('hugging') || raw.includes('hf')) {
    return {
      questions: 'Depende del crédito mensual y del proveedor/modelo usado',
      practicalLimit: 'Free suele funcionar con crédito limitado; al agotarse requiere esperar renovación o activar pago por uso.',
    }
  }

  return {
    questions: 'Depende del proveedor configurado',
    practicalLimit: 'Revisa la consola del proveedor. Puede tener límites por solicitudes, tokens, créditos o disponibilidad.',
  }
}

function ModelTable({ models }) {
  return (
    <section className="panel glass">
      <div className="panel-title">
        <Rocket />
        <div>
          <h2>Tabla comparativa de modelos</h2>
          <p>Sirve para decidir cuáles usar en las pruebas y cuáles dejar como respaldo.</p>
        </div>
      </div>

      <div className="hint-card">
        <strong>Importante:</strong> las IA locales como Ollama no tienen cuota externa, pero dependen del rendimiento del computador. 
        Las IA en la nube sí pueden tener límites por solicitudes, tokens, créditos o plan de uso.
      </div>

      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Modelo</th>
              <th>Uso diario</th>
              <th>Preguntas aproximadas</th>
              <th>Límite práctico</th>
              <th>Virtudes</th>
              <th>Defectos</th>
              <th>Exigencias</th>
              <th>Estado</th>
            </tr>
          </thead>
          <tbody>
            {models.map((m) => {
              const limit = getModelLimitInfo(m)

              return (
                <tr key={m.key}>
                  <td>
                    <strong>{m.display_name}</strong>
                    <br />
                    <small>{m.provider} · {m.model}</small>
                  </td>
                  <td>{m.daily_use}</td>
                  <td><strong>{limit.questions}</strong></td>
                  <td>{limit.practicalLimit}</td>
                  <td>{m.strengths}</td>
                  <td>{m.weaknesses}</td>
                  <td>{m.requirements}</td>
                  <td>{m.configured ? <Badge tone="green">Activo</Badge> : <Badge tone="yellow">Pendiente</Badge>}</td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>

      <div className="hint-card">
        <strong>Nota para el modo arena:</strong> una sola pregunta puede convertirse en varias llamadas reales. 
        Con 2 IA se hacen aproximadamente 4 llamadas, con 3 IA unas 9 llamadas, con 4 IA unas 16 llamadas y con 5 IA unas 25 llamadas.
      </div>
    </section>
  )
}

function Analytics() {
  const [data, setData] = useState({ stats: [], recent: [] })
  const [loading, setLoading] = useState(true)
  const [selectedModel, setSelectedModel] = useState('')
  const [selectedPanel, setSelectedPanel] = useState('overview')

  useEffect(() => {
    loadAnalytics()
  }, [])

  useEffect(() => {
    const firstModel = data.stats?.[0]?.model_key
    if (firstModel && !selectedModel) {
      setSelectedModel(firstModel)
    }
  }, [data.stats, selectedModel])

  async function loadAnalytics() {
    setLoading(true)
    try {
      const result = await api('/api/analytics')
      setData(result)
    } catch (error) {
      console.error(error)
    } finally {
      setLoading(false)
    }
  }

  const stats = data.stats || []
  const recent = data.recent || []
  const modelOptions = stats.map((s) => s.model_key)

  const selectedStats = stats.find((s) => s.model_key === selectedModel)
  const selectedRuns = recent.filter((r) => r.model_key === selectedModel)

  const latencies = selectedRuns
    .map((r) => Number(r.latency_ms || 0))
    .filter((n) => n > 0)

  const scores = selectedRuns
    .map((r) => Number(r.score || 0))
    .filter((n) => n > 0)

  const histogram = buildHistogram(latencies, 6)
  const maxBin = Math.max(...histogram.map((b) => b.count), 1)

  const avgLatency = average(latencies)
  const medianLatency = median(latencies)
  const p90Latency = percentile(latencies, 90)
  const stdLatency = standardDeviation(latencies)
  const avgScore = scores.length ? average(scores) : 0

  const fastestRun = selectedRuns
    .filter((r) => Number(r.latency_ms || 0) > 0)
    .sort((a, b) => Number(a.latency_ms) - Number(b.latency_ms))[0]

  const slowestRun = selectedRuns
    .filter((r) => Number(r.latency_ms || 0) > 0)
    .sort((a, b) => Number(b.latency_ms) - Number(a.latency_ms))[0]

  return (
    <section className="analytics-layout fade-in-page">
      <div className="panel glass animated-panel">
        <div className="panel-title between">
          <div className="panel-title compact-title">
            <BarChart3 />
            <div>
              <h2>Analítica de modelos IA</h2>
              <p>Selecciona una IA para ver sus métricas sin saturar la pantalla.</p>
            </div>
          </div>

          <div className="analytics-toolbar">
            <select
              value={selectedModel}
              onChange={(e) => setSelectedModel(e.target.value)}
            >
              {modelOptions.length === 0 ? (
                <option value="">Sin modelos con datos</option>
              ) : (
                modelOptions.map((key) => (
                  <option key={key} value={key}>{key}</option>
                ))
              )}
            </select>

            <button type="button" className="ghost-button" onClick={loadAnalytics}>
              <RefreshCcw size={16} /> Actualizar
            </button>
          </div>
        </div>

        {loading ? (
          <div className="loading-screen">
            <Loader2 className="spin" /> Calculando analítica...
          </div>
        ) : stats.length === 0 ? (
          <EmptyState
            icon={BarChart3}
            title="Sin datos todavía"
            text="Usa el chat o el modo arena para empezar a generar estadísticas."
          />
        ) : (
          <>
            <div className="model-focus-card pop-in">
              <div>
                <span>Modelo seleccionado</span>
                <h3>{selectedModel}</h3>
                <p>
                  {selectedStats?.executions || 0} ejecuciones ·{' '}
                  {selectedStats?.wins || 0} victorias ·{' '}
                  promedio {formatMs(selectedStats?.avg_latency_ms)}
                </p>
              </div>

              <Badge tone="blue">
                {selectedStats?.avg_score ? `${selectedStats.avg_score}/100` : 'sin score'}
              </Badge>
            </div>

            <div className="section-switch">
              <button
                type="button"
                className={selectedPanel === 'overview' ? 'active' : ''}
                onClick={() => setSelectedPanel('overview')}
              >
                <Brain size={16} /> Resumen
              </button>

              <button
                type="button"
                className={selectedPanel === 'histogram' ? 'active' : ''}
                onClick={() => setSelectedPanel('histogram')}
              >
                <BarChart3 size={16} /> Histograma
              </button>

              <button
                type="button"
                className={selectedPanel === 'answers' ? 'active' : ''}
                onClick={() => setSelectedPanel('answers')}
              >
                <FileText size={16} /> Respuestas
              </button>
            </div>

            {selectedPanel === 'overview' && (
              <div className="analytics-panel-slide">
                <div className="stats-grid staggered-grid">
                  <div className="stat-box">
                    <span>Ejecuciones</span>
                    <strong>{selectedStats?.executions || 0}</strong>
                  </div>

                  <div className="stat-box">
                    <span>Chat normal</span>
                    <strong>{selectedStats?.chat_executions || 0}</strong>
                  </div>

                  <div className="stat-box">
                    <span>Arena</span>
                    <strong>{selectedStats?.arena_executions || 0}</strong>
                  </div>

                  <div className="stat-box">
                    <span>Victorias</span>
                    <strong>{selectedStats?.wins || 0}</strong>
                  </div>

                  <div className="stat-box">
                    <span>Promedio</span>
                    <strong>{formatMs(avgLatency)}</strong>
                  </div>

                  <div className="stat-box">
                    <span>Mediana</span>
                    <strong>{formatMs(medianLatency)}</strong>
                  </div>

                  <div className="stat-box">
                    <span>P90</span>
                    <strong>{formatMs(p90Latency)}</strong>
                  </div>

                  <div className="stat-box">
                    <span>Desv. estándar</span>
                    <strong>{formatMs(stdLatency)}</strong>
                  </div>

                  <div className="stat-box">
                    <span>Mínimo</span>
                    <strong>{formatMs(selectedStats?.min_latency_ms)}</strong>
                  </div>

                  <div className="stat-box">
                    <span>Máximo</span>
                    <strong>{formatMs(selectedStats?.max_latency_ms)}</strong>
                  </div>

                  <div className="stat-box">
                    <span>Calificación media</span>
                    <strong>{avgScore ? avgScore.toFixed(2) : 'N/A'}</strong>
                  </div>

                  <div className="stat-box">
                    <span>Respuestas registradas</span>
                    <strong>{selectedRuns.length}</strong>
                  </div>
                </div>

                <div className="insight-grid">
                  <article className="insight-card">
                    <Clock />
                    <div>
                      <strong>Respuesta más rápida</strong>
                      <p>
                        {fastestRun
                          ? `${formatMs(fastestRun.latency_ms)} · ${fastestRun.source === 'arena' ? 'Arena' : 'Chat'}`
                          : 'Sin datos'}
                      </p>
                    </div>
                  </article>

                  <article className="insight-card">
                    <AlertCircle />
                    <div>
                      <strong>Respuesta más lenta</strong>
                      <p>
                        {slowestRun
                          ? `${formatMs(slowestRun.latency_ms)} · ${slowestRun.source === 'arena' ? 'Arena' : 'Chat'}`
                          : 'Sin datos'}
                      </p>
                    </div>
                  </article>

                  <article className="insight-card">
                    <Trophy />
                    <div>
                      <strong>Lectura rápida</strong>
                      <p>
                        {avgLatency
                          ? avgLatency < 5000
                            ? 'Modelo rápido para uso diario.'
                            : avgLatency < 20000
                              ? 'Modelo aceptable, pero puede sentirse lento.'
                              : 'Modelo pesado o saturado; conviene usarlo solo para calidad.'
                          : 'Aún no hay suficientes ejecuciones.'}
                      </p>
                    </div>
                  </article>
                </div>
              </div>
            )}

            {selectedPanel === 'histogram' && (
              <div className="analytics-panel-slide">
                <article className="histogram-card">
                  <div className="histogram-head">
                    <div>
                      <h3>Histograma de latencia</h3>
                      <p>Distribución de tiempos de respuesta para {selectedModel}.</p>
                    </div>
                    <Badge tone="neutral">{latencies.length} muestras</Badge>
                  </div>

                  <div className="histogram-bars">
                    {histogram.length === 0 ? (
                      <p className="muted">Aún no hay suficientes datos para graficar.</p>
                    ) : (
                      histogram.map((bin, idx) => {
                        const height = Math.max(12, (bin.count / maxBin) * 150)

                        return (
                          <div
                            className="histogram-bin"
                            key={`${selectedModel}-${idx}`}
                            style={{ animationDelay: `${idx * 90}ms` }}
                          >
                            <div className="histogram-value">{bin.count}</div>
                            <div
                              className="histogram-column animated-bar"
                              style={{ '--bar-height': `${height}px` }}
                            />
                            <div className="histogram-label">{bin.label}</div>
                          </div>
                        )
                      })
                    )}
                  </div>
                </article>
              </div>
            )}

            {selectedPanel === 'answers' && (
              <div className="analytics-panel-slide">
                <div className="analytics-history">
                  {selectedRuns.length === 0 ? (
                    <p className="muted">Este modelo aún no tiene respuestas registradas.</p>
                  ) : selectedRuns.slice(0, 40).map((r, index) => (
                    <article
                      className="run-item detailed-run-item pop-in"
                      key={`${r.model_key}-${r.created_at}-${index}`}
                      style={{ animationDelay: `${Math.min(index, 8) * 60}ms` }}
                    >
                      <div className="run-top">
                        <div>
                          <strong>{r.model_key}</strong>
                          <span>
                            {r.source === 'arena' ? 'Modo arena' : 'Chat'} · {formatMs(r.latency_ms)}
                          </span>
                        </div>

                        <div className="run-badges">
                          {r.score ? (
                            <Badge tone="green">{r.score}/100</Badge>
                          ) : (
                            <Badge tone="neutral">chat</Badge>
                          )}
                        </div>
                      </div>

                      <details>
                        <summary>Ver pregunta y respuesta</summary>

                        <div className="run-body">
                          <div className="run-block">
                            <label>Pregunta / contexto</label>
                            <p>{r.prompt || 'Sin prompt registrado'}</p>
                          </div>

                          <div className="run-block">
                            <label>Respuesta del modelo</label>
                            <p>{r.answer || 'Sin respuesta registrada'}</p>
                          </div>
                        </div>
                      </details>
                    </article>
                  ))}
                </div>
              </div>
            )}
          </>
        )}
      </div>
    </section>
  )
}

function HistoryView({ history, onOpenConversation }) {
  const [battleFilter, setBattleFilter] = useState('all')
  const [selectedBattle, setSelectedBattle] = useState(null)
  const [battleLoading, setBattleLoading] = useState(false)
  const [battleError, setBattleError] = useState('')

  const filteredBattles = (history.battles || []).filter((b) => {
    if (battleFilter === 'all') return true
    return b.mode === battleFilter
  })

  async function openBattle(id) {
    setBattleLoading(true)
    setBattleError('')
    try {
      const data = await api(`/api/battles/${id}`)
      setSelectedBattle(data)
    } catch (error) {
      setBattleError(error.message)
    } finally {
      setBattleLoading(false)
    }
  }

  function scoresFor(modelKey) {
    return (selectedBattle?.scores || []).filter((s) => s.target_model === modelKey)
  }

  const selectedIsScored = (selectedBattle?.battle?.evaluation_mode || 'scored') !== 'direct'

  return (
    <section className="history-layout">
      <div className="grid-two">
        <div className="panel glass">
          <h2><History /> Conversaciones retomables</h2>

          {history.conversations?.length ? history.conversations.map((c) => (
            <article className="history-item history-clickable" key={c.id}>
              <div>
                <strong>{c.title}</strong>
                <span>{c.mode} · {c.model_key} · {c.messages} mensajes</span>
                <small>{c.created_at}</small>
              </div>

              <button type="button" className="ghost-button" onClick={() => onOpenConversation(c.id)}>
                <FolderOpen size={16} /> Retomar
              </button>
            </article>
          )) : <p className="muted">Aún no hay conversaciones guardadas.</p>}
        </div>

        <div className="panel glass">
          <div className="panel-title between">
            <div className="panel-title compact-title">
              <Trophy />
              <div>
                <h2>Historial de arena</h2>
                <p>Selecciona una batalla para ver pregunta, respuestas, tiempos y calificaciones si aplica.</p>
              </div>
            </div>

            <select value={battleFilter} onChange={(e) => setBattleFilter(e.target.value)}>
              <option value="all">Todos</option>
              <option value="general">Chatbot general</option>
              <option value="rag">Aprendizaje seleccionado</option>
            </select>
          </div>

          {filteredBattles.length ? filteredBattles.map((b) => (
            <article className="history-item history-clickable" key={b.id}>
              <div>
                <strong>{(b.evaluation_mode || 'scored') === 'direct' ? 'Sin calificación' : `Ganador: ${b.winner_model || 'sin ganador'}`}</strong>
                <span>
                  {b.mode} · {(b.evaluation_mode || 'scored') === 'direct' ? 'respuestas directas' : 'calificación cruzada'} · {b.prompt.slice(0, 90)}{b.prompt.length > 90 ? '...' : ''}
                </span>
                <small>{b.created_at}</small>
              </div>

              <button type="button" className="ghost-button" onClick={() => openBattle(b.id)}>
                <FolderOpen size={16} /> Ver detalle
              </button>
            </article>
          )) : <p className="muted">No hay competencias para este filtro.</p>}

          {battleLoading && (
            <div className="typing">
              <Loader2 className="spin" /> Cargando batalla...
            </div>
          )}

          {battleError && <p className="status error-text">{battleError}</p>}
        </div>
      </div>

      {selectedBattle && (
        <div className="panel glass battle-detail">
          <div className="winner-card">
            <Crown />
            <div>
              <h3>Batalla #{selectedBattle.battle.id}</h3>
              {selectedIsScored ? (
                <p>
                  Modo: <strong>{selectedBattle.battle.mode}</strong> ·
                  Evaluación: <strong>con calificación cruzada</strong> ·
                  Ganador: <strong>{selectedBattle.battle.winner_model || 'sin ganador'}</strong>
                </p>
              ) : (
                <p>
                  Modo: <strong>{selectedBattle.battle.mode}</strong> ·
                  Evaluación: <strong>sin calificación</strong> ·
                  se almacenaron respuestas y tiempos sin declarar ganador.
                </p>
              )}
            </div>
          </div>

          <div className="battle-question">
            <strong>Pregunta evaluada</strong>
            <p>{selectedBattle.battle.prompt}</p>
          </div>

          <div className="answer-grid">
            {(selectedBattle.answers || []).map((a, index) => (
              <article className={`answer-card ${selectedIsScored && a.model_key === selectedBattle.battle.winner_model ? 'winner' : ''}`} key={a.id}>
                <div className="answer-head">
                  <h3>{index + 1}. {a.model_key}</h3>
                  <Badge tone={a.error ? 'red' : 'blue'}>{a.latency_ms} ms</Badge>
                </div>

                {selectedIsScored ? (
                  <div className="score-line">
                    <Medal /> Promedio: <strong>{a.avg_score ?? 0}</strong>/100
                  </div>
                ) : (
                  <div className="score-line">
                    <Clock /> Respuesta almacenada sin calificación cruzada
                  </div>
                )}

                {a.error ? (
                  <p className="error-text">{a.error}</p>
                ) : (
                  <p>{a.answer || 'Sin respuesta registrada.'}</p>
                )}

                {selectedIsScored && (
                  <details>
                    <summary>Ver calificaciones cruzadas</summary>
                    {scoresFor(a.model_key).length ? scoresFor(a.model_key).map((s) => (
                      <div className="judge" key={s.id}>
                        <strong>{s.judge_model}</strong> calificó <b>{s.score}/100</b>
                        <span>{s.justification}</span>
                      </div>
                    )) : <p className="muted">No hay calificaciones registradas para esta respuesta.</p>}
                  </details>
                )}
              </article>
            ))}
          </div>
        </div>
      )}
    </section>
  )
}

export default function App() {
  const [tab, setTab] = useState('chat')
  const [models, setModels] = useState([])
  const [repositories, setRepositories] = useState([])
  const [history, setHistory] = useState({ conversations: [], battles: [] })
  const [booting, setBooting] = useState(true)
  const [openConversationId, setOpenConversationId] = useState(null)

  async function refreshModels() {
    const data = await api('/api/models')
    setModels(data.models || [])
  }

  async function refreshRepositories() {
    const data = await api('/api/repositories')
    setRepositories(data.repositories || [])
  }

  async function refreshHistory() {
    const data = await api('/api/history')
    setHistory(data)
  }

  useEffect(() => {
    Promise.all([refreshModels(), refreshRepositories(), refreshHistory()]).finally(() => setBooting(false))
  }, [])

  const activeCount = useMemo(() => models.filter((m) => m.configured).length, [models])

  function openConversation(id) {
    setOpenConversationId(id)
    setTab('chat')
  }

  return (
    <main className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-icon"><Sparkles /></div>
          <div>
            <h1>AI Arena</h1>
            <p>Chatbots + documentos + competencia</p>
          </div>
        </div>
        <nav>
          <button className={tab === 'chat' ? 'active' : ''} onClick={() => setTab('chat')}><MessageSquare /> Chat</button>
          <button className={tab === 'repos' ? 'active' : ''} onClick={() => setTab('repos')}><Database /> Repositorios</button>
          <button className={tab === 'arena' ? 'active' : ''} onClick={() => setTab('arena')}><Scale /> Arena</button>
          <button className={tab === 'images' ? 'active' : ''} onClick={() => setTab('images')}><Image /> Imágenes</button>
          <button className={tab === 'models' ? 'active' : ''} onClick={() => setTab('models')}><Bot /> Modelos</button>
          <button className={tab === 'analytics' ? 'active' : ''} onClick={() => setTab('analytics')}><BarChart3 /> Analítica</button>
          <button className={tab === 'history' ? 'active' : ''} onClick={() => setTab('history')}><History /> Historial</button>
        </nav>
        <div className="sidebar-footer">
          <Badge tone="green">{activeCount} activos</Badge>
          <Badge tone="blue">{repositories.length} repos</Badge>
        </div>
      </aside>

      <section className="content">
        <header className="hero">
          <div>
            <h1>Laboratorio local de modelos IA</h1>
            <p>Compara calidad, tiempo, uso documental y respuestas de varios modelos en una sola interfaz.</p>
          </div>
          <div className="hero-card">
            <Trophy />
            <span>Ganador por calidad + velocidad</span>
          </div>
        </header>

        {booting ? (
          <div className="loading-screen"><Loader2 className="spin" /> Cargando sistema...</div>
        ) : (
          <>
            {tab === 'chat' && (
              <ChatMode
                models={models}
                repositories={repositories}
                refreshHistory={refreshHistory}
                openConversationId={openConversationId}
                onOpenedConversation={() => setOpenConversationId(null)}
              />
            )}
            {tab === 'repos' && <Repositories repositories={repositories} refreshRepositories={refreshRepositories} />}
            {tab === 'arena' && <Arena models={models} repositories={repositories} refreshHistory={refreshHistory} />}
            {tab === 'images' && <ImageLab />}
            {tab === 'models' && <ModelTable models={models} />}
            {tab === 'analytics' && <Analytics />}
            {tab === 'history' && <HistoryView history={history} onOpenConversation={openConversation} />}
          </>
        )}
      </section>
    </main>
  )
}
