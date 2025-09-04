import { useEffect, useRef, useState } from 'react'

const API_BASE = import.meta.env.VITE_API_BASE || 'http://localhost:8000'

function Message({ role, content, sources }) {
  return (
    <div className={`w-full flex ${role === 'user' ? 'justify-end' : 'justify-start'} my-2`}>
      <div className={`max-w-[85%] rounded-2xl p-3 shadow ${role === 'user' ? 'bg-blue-600 text-white rounded-br-sm' : 'bg-white text-gray-900 rounded-bl-sm border'}`}>
        <div className="whitespace-pre-wrap leading-relaxed">{content}</div>
        {sources && sources.length > 0 && (
          <div className="mt-2 text-xs opacity-80 border-t pt-2">
            <div className="font-semibold mb-1">Sources</div>
            <ul className="list-disc list-inside space-y-1">
              {sources.map((s) => (
                <li key={s.n}><a className="underline" href={s.url} target="_blank" rel="noreferrer">[{s.n}] {s.url}</a></li>
              ))}
            </ul>
          </div>
        )}
      </div>
    </div>
  )
}

export default function App() {
  const [messages, setMessages] = useState([
    { role: 'assistant', content: 'Hi! I am a health assistant grounded on Government of India sources. Ask me anything (e.g., vaccination schedules, PM-JAY benefits, MoHFW advisories).' }
  ])
  const [input, setInput] = useState('')
  const [loading, setLoading] = useState(false)
  const scroller = useRef(null)

  useEffect(() => {
    scroller.current?.scrollTo({ top: scroller.current.scrollHeight, behavior: 'smooth' })
  }, [messages])

  async function send() {
    const q = input.trim()
    if (!q) return
    setInput('')
    setMessages((m) => [...m, { role: 'user', content: q }])
    setLoading(true)

    try {
      const res = await fetch(`${API_BASE}/ask`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ question: q })
      })
      if (!res.ok) throw new Error('API error')
      const data = await res.json()
      setMessages((m) => [...m, { role: 'assistant', content: data.answer, sources: data.sources }])
    } catch (e) {
      setMessages((m) => [...m, { role: 'assistant', content: 'Sorry—something went wrong contacting the API.' }])
    } finally {
      setLoading(false)
    }
  }

  function onKey(e) {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      send()
    }
  }

  return (
    <div className="min-h-screen bg-gray-100 flex flex-col">
      <header className="px-4 py-3 bg-white border-b sticky top-0 z-10">
        <div className="max-w-4xl mx-auto flex items-center justify-between">
          <div className="font-bold text-lg">GoI Health Assistant</div>
          <div className="text-xs text-gray-500">Answers restricted to *.gov.in / *.nic.in</div>
        </div>
      </header>

      <main className="flex-1">
        <div ref={scroller} className="max-w-4xl mx-auto p-4 overflow-y-auto" style={{ height: 'calc(100vh - 160px)' }}>
          {messages.map((m, idx) => (
            <Message key={idx} role={m.role} content={m.content} sources={m.sources} />
          ))}
        </div>
      </main>

      <footer className="bg-white border-t">
        <div className="max-w-4xl mx-auto p-4">
          <div className="flex gap-2">
            <textarea
              className="flex-1 border rounded-xl p-3 focus:outline-none focus:ring"
              rows={2}
              placeholder="Ask about vaccines, PM-JAY, advisories…"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={onKey}
            />
            <button disabled={loading} onClick={send} className="px-4 py-2 rounded-xl bg-blue-600 text-white shadow disabled:opacity-50">Send</button>
          </div>
          <p className="text-[10px] text-gray-500 mt-2">This is not medical advice. For emergencies call 108/112.</p>
        </div>
      </footer>
    </div>
  )
}