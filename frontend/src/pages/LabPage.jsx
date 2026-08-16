import React, { useEffect, useState, useRef } from 'react'
import client from '../api/client.js'

export default function LabPage() {
  const [labs, setLabs] = useState([])
  const [lab, setLab] = useState(null)
  const [session, setSession] = useState(null)
  const [status, setStatus] = useState(null)
  const [progress, setProgress] = useState([])
  const [hints, setHints] = useState([])
  const [result, setResult] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [submitting, setSubmitting] = useState(false)
  const timerRef = useRef(null)

  // Load labs and pick first
  useEffect(() => {
    (async () => {
      try {
        const res = await client.get('/api/v1/labs')
        setLabs(res.data)
        const first = res.data?.[0]
        if (first) setLab(first)
      } catch (e) {
        setError(e.message)
      } finally { setLoading(false) }
    })()
  }, [])

  // Poll session status/progress when we have a session
  useEffect(() => {
    if (!session) return
    const fetchAll = async () => {
      try {
        const [s, p, h] = await Promise.all([
          client.get(`/api/v1/lab-sessions/${session.id}/status`),
          client.get(`/api/v1/lab-sessions/${session.id}/progress`),
          client.get(`/api/v1/lab-sessions/${session.id}/hints`)
        ])
        setStatus(s.data)
        setProgress(p.data)
        setHints(h.data)
        // Also check result if session is finalized
        if (s.data.status === 'SUBMITTED' || s.data.status === 'EXPIRED') {
          try {
            const r = await client.get(`/api/v1/lab-sessions/${session.id}/result`)
            if (r.data) setResult(r.data)
          } catch {}
        }
      } catch (e) {
        console.warn(e)
      }
    }
    fetchAll()
    timerRef.current = setInterval(fetchAll, 4000)
    return () => clearInterval(timerRef.current)
  }, [session])

  const startSession = async () => {
    setError(null)
    try {
      const res = await client.post(`/api/v1/labs/${lab.id}/sessions`)
      setSession(res.data)
      setResult(null)
    } catch (e) {
      setError(`${e.code || ''}: ${e.message}`)
    }
  }

  const submit = async () => {
    if (!session) return
    setSubmitting(true)
    try {
      const res = await client.post(`/api/v1/lab-sessions/${session.id}/submit`)
      setResult(res.data)
      // refresh status
      const s = await client.get(`/api/v1/lab-sessions/${session.id}/status`)
      setStatus(s.data)
    } catch (e) {
      setError(`${e.code}: ${e.message}`)
    } finally { setSubmitting(false) }
  }

  const requestHint = async (reqId) => {
    if (!session) return
    try {
      await client.post(`/api/v1/lab-sessions/${session.id}/hints/request`, { requirementId: reqId })
      const h = await client.get(`/api/v1/lab-sessions/${session.id}/hints`)
      setHints(h.data)
    } catch (e) {
      setError(`${e.code}: ${e.message} ${e.details ? JSON.stringify(e.details) : ''}`)
      setTimeout(()=>setError(null), 4000)
    }
  }

  const simulate = async (action, payload = {}) => {
    if (!session) return
    try {
      await client.post(`/api/v1/test/environments/${session.id}/simulate`, { action, ...payload })
      const p = await client.get(`/api/v1/lab-sessions/${session.id}/progress`)
      setProgress(p.data)
    } catch (e) { setError(e.message) }
  }

  const simulateAll = async () => {
    await simulate('add_node', { nodeType: 'CHAT_TRIGGER', nodeId: 'n1' })
    await new Promise(r=>setTimeout(r, 200))
    await simulate('add_node', { nodeType: 'AI_AGENT', nodeId: 'n2' })
    await new Promise(r=>setTimeout(r, 200))
    await simulate('add_node', { nodeType: 'CHAT_MODEL', nodeId: 'n3' })
    await new Promise(r=>setTimeout(r, 200))
    await simulate('connect', { sourceNodeId: 'n2', targetNodeId: 'n3' })
    await new Promise(r=>setTimeout(r, 200))
    await simulate('set_param', { nodeId: 'n2', parameterPath: 'systemMessage', value: 'You are a helpful assistant for new AI engineers. Be encouraging, concise and explain your reasoning.' })
    await new Promise(r=>setTimeout(r, 200))
    await simulate('execution', { status: 'SUCCESS' })
  }

  if (loading) return <div style={{padding:80, textAlign:'center', color:'var(--text-secondary)'}}>Loading lab catalog…</div>
  if (!lab) return <div style={{padding:40}}>No labs published. Seed LAB-001 via API.</div>

  const remaining = status?.remainingSeconds ?? (session ? Math.max(0, Math.floor((new Date(session.expiresAt) - new Date())/1000)) : 0)
  const pct = status?.progressPercent ?? 0
  const mm = String(Math.floor(remaining/60)).padStart(2,'0')
  const ss = String(remaining%60).padStart(2,'0')
  const isActive = session && ['ACTIVE','WARNING','CREATED'].includes(status?.status || session.status)
  const isSubmitted = status?.status === 'SUBMITTED' || status?.status === 'EXPIRED' || !!result

  return (
    <div style={{ maxWidth:1280, margin:'0 auto', padding:'24px 24px 60px', display:'grid', gridTemplateColumns:'1.15fr 0.85fr', gap:24 }}>
      {/* Left: lab details */}
      <div style={{ display:'flex', flexDirection:'column', gap:16 }}>
        {/* Header */}
        <div style={{ background:'var(--bg-card)', border:'1px solid var(--border)', borderRadius:'var(--radius)', padding:24 }}>
          <div style={{ display:'flex', gap:12, alignItems:'center', marginBottom:12 }}>
            <span style={{ fontSize:11, letterSpacing:'0.08em', fontWeight:700, color:'#a78bfa', background:'rgba(124,58,237,0.15)', border:'1px solid rgba(124,58,237,0.3)', padding:'4px 10px', borderRadius:999 }}>{lab.code}</span>
            <span style={{ fontSize:11, fontWeight:600, color: lab.difficulty==='BEGINNER' ? '#10b981' : '#f59e0b', border:'1px solid var(--border)', padding:'4px 10px', borderRadius:999 }}>{lab.difficulty}</span>
            <span style={{ fontSize:12, color:'var(--text-muted)' }}>{lab.durationMinutes} min • max level {lab.maxHintLevel}</span>
          </div>
          <h1 style={{ fontSize:28, fontWeight:700, lineHeight:1.2, marginBottom:8 }}>{lab.title}</h1>
          <p style={{ color:'var(--text-secondary)', fontSize:14 }}>{lab.objective}</p>
        </div>

        {/* Session bar */}
        {!session ? (
          <div style={{ background:'linear-gradient(135deg,#7c3aed,#4f46e5)', borderRadius:'var(--radius)', padding:20, display:'flex', alignItems:'center', justifyContent:'space-between', color:'white' }}>
            <div>
              <div style={{ fontWeight:700 }}>Ready to start?</div>
              <div style={{ opacity:0.9, fontSize:13 }}>40-minute timer begins on launch. Progress is saved server-side.</div>
            </div>
            <button onClick={startSession} style={{ background:'white', color:'#4f46e5', border:'none', padding:'10px 20px', borderRadius:999, fontWeight:700, fontSize:14 }}>Start Lab →</button>
          </div>
        ) : (
          <div style={{ background:'var(--bg-card)', border:'1px solid var(--border)', borderRadius:'var(--radius)', padding:16, display:'flex', alignItems:'center', justifyContent:'space-between' }}>
            <div style={{ display:'flex', alignItems:'center', gap:16 }}>
              <div style={{ width:86, height:86, borderRadius:16, background: remaining<300 ? 'rgba(239,68,68,0.1)' : 'var(--bg-elevated)', border:`1px solid ${remaining<300 ? 'rgba(239,68,68,0.3)' : 'var(--border)'}`, display:'grid', placeItems:'center' }}>
                <div style={{ textAlign:'center'}}>
                  <div style={{ fontSize:22, fontWeight:800, fontVariantNumeric:'tabular-nums', color: remaining<300 ? '#ef4444' : 'var(--text-primary)' }}>{mm}:{ss}</div>
                  <div style={{ fontSize:10, letterSpacing:'0.08em', fontWeight:700, color:'var(--text-muted)' }}>{status?.status || session.status}</div>
                </div>
              </div>
              <div>
                <div style={{ fontWeight:600, fontSize:14 }}>Session {session.id.slice(0,8)} • Attempt {session.attemptNumber}</div>
                <div style={{ fontSize:12, color:'var(--text-secondary)' }}>Expires {new Date(session.expiresAt).toLocaleTimeString()} • <span style={{ color: remaining<300 ? '#ef4444' : '#10b981'}}>{status?.status === 'WARNING' ? '⚠ 5 min left — auto-submit soon' : 'Server-authoritative timer'}</span></div>
                <div style={{ marginTop:8, width:220, height:6, background:'var(--bg-elevated)', border:'1px solid var(--border)', borderRadius:999, overflow:'hidden' }}>
                  <div style={{ width:`${pct}%`, height:'100%', background:'linear-gradient(90deg,#7c3aed,#4f46e5)', transition:'width 0.6s' }} />
                </div>
                <div style={{ fontSize:11, color:'var(--text-muted)', marginTop:4 }}>{pct}% complete • {progress.filter(p=>p.status==='COMPLETE').length}/{progress.length} requirements</div>
              </div>
            </div>
            <div style={{ display:'flex', flexDirection:'column', gap:8 }}>
              <a href={session.accessUrl || '#'} target="_blank" rel="noreferrer" style={{ background:'var(--bg-elevated)', border:'1px solid var(--border)', padding:'10px 16px', borderRadius:999, fontWeight:600, fontSize:13, textAlign:'center' }}>↗ Open Lab Environment</a>
              <button onClick={submit} disabled={submitting || isSubmitted} style={{ background: isSubmitted ? '#1a1f2e' : '#10b981', color: isSubmitted ? 'var(--text-muted)' : 'white', border:'1px solid var(--border)', padding:'10px 16px', borderRadius:999, fontWeight:700, opacity: isSubmitted?0.7:1 }}>{submitting ? 'Submitting…' : isSubmitted ? 'Submitted' : 'Submit Lab'}</button>
            </div>
          </div>
        )}

        {error && <div style={{ background:'rgba(239,68,68,0.1)', border:'1px solid rgba(239,68,68,0.3)', color:'#fca5a5', padding:'12px 16px', borderRadius:12, fontSize:13 }}>{error}</div>}

        {/* Requirements checklist */}
        <div style={{ background:'var(--bg-card)', border:'1px solid var(--border)', borderRadius:'var(--radius)', overflow:'hidden' }}>
          <div style={{ padding:'16px 20px', borderBottom:'1px solid var(--border)', display:'flex', alignItems:'center', justifyContent:'space-between' }}>
            <h3 style={{ fontSize:14, fontWeight:700, letterSpacing:'0.02em' }}>Requirements • {lab.requirements?.length} • weight 100</h3>
            {session && <button onClick={simulateAll} style={{ fontSize:12, background:'var(--bg-elevated)', border:'1px solid var(--border)', padding:'6px 12px', borderRadius:999, color:'var(--text-secondary)' }}>⚡ Simulate “Build Complete” (mock)</button>}
          </div>
          <div style={{}}>
            {(progress.length ? progress : lab.requirements?.map(r=>({ code:r.code, type:r.type, description:r.description, weight:r.weight, orderIndex:r.orderIndex, status:'NOT_STARTED' })) ).map((item, i) => {
              const state = progress.find(p=>p.requirementId===item.requirementId || p.code===item.code) || item
              const done = state.status === 'COMPLETE'
              const inProg = state.status === 'IN_PROGRESS'
              return (
                <div key={item.requirementId || item.code || i} style={{ display:'flex', gap:14, padding:'14px 20px', borderBottom:'1px solid var(--border)', background: done ? 'rgba(16,185,129,0.06)' : 'transparent', alignItems:'flex-start' }}>
                  <div style={{ width:28, height:28, borderRadius:'50%', display:'grid', placeItems:'center', flexShrink:0, marginTop:1, background: done ? '#10b981' : inProg ? '#f59e0b' : 'var(--bg-elevated)', border:'1px solid var(--border)', color: done ? 'white' : 'var(--text-muted)', fontSize:13 }}>{done ? '✓' : inProg ? '◑' : i+1}</div>
                  <div style={{ flex:1 }}>
                    <div style={{ display:'flex', gap:8, alignItems:'center', flexWrap:'wrap' }}>
                      <span style={{ fontWeight:600, fontSize:13 }}>{state.code || item.code}</span>
                      <span style={{ fontSize:11, padding:'2px 8px', borderRadius:999, background:'var(--bg-elevated)', border:'1px solid var(--border)', color:'var(--text-muted)' }}>{state.type || item.type}</span>
                      <span style={{ fontSize:11, color:'var(--text-muted)' }}>{state.weight || item.weight} pts • step {state.orderIndex || i+1}</span>
                      <span style={{ marginLeft:'auto', fontSize:11, fontWeight:700, padding:'3px 8px', borderRadius:999, background: done? 'rgba(16,185,129,0.15)': inProg? 'rgba(245,158,11,0.15)': 'var(--bg-elevated)', color: done? '#10b981': inProg? '#f59e0b': 'var(--text-muted)', border:'1px solid var(--border)' }}>{state.status}</span>
                    </div>
                    <div style={{ fontSize:13, color:'var(--text-secondary)', marginTop:4 }}>{state.description || item.description}</div>
                    {state.evidence?.detail && <div style={{ fontSize:11, color:'var(--text-muted)', marginTop:6, fontFamily:'JetBrains Mono', background:'var(--bg-elevated)', border:'1px solid var(--border)', padding:'6px 10px', borderRadius:8 }}>{state.evidence.detail}</div>}
                  </div>
                  {session && !done && (
                    <button onClick={()=>requestHint(state.requirementId || state.id)} style={{ fontSize:12, background:'var(--bg-elevated)', border:'1px solid var(--border)', padding:'6px 10px', borderRadius:999, color:'#a78bfa' }}>💡 Hint</button>
                  )}
                </div>
              )
            })}
          </div>
        </div>

        {/* Result */}
        {result && (
          <div style={{ background:'linear-gradient(135deg,#0f172a,#1e1b4b)', border:'1px solid #312e81', borderRadius:'var(--radius)', padding:20 }}>
            <h3 style={{ fontWeight:700, marginBottom:6 }}>Result • {result.passed ? 'Passed ✅' : 'Try again'} • {result.totalScore}/{result.maxScore}</h3>
            <div style={{ height:8, background:'rgba(255,255,255,0.1)', borderRadius:999, overflow:'hidden', marginBottom:12 }}>
              <div style={{ width:`${Math.round(result.totalScore/result.maxScore*100)}%`, height:'100%', background: result.passed ? '#10b981' : '#f59e0b' }} />
            </div>
            <div style={{ display:'grid', gap:8 }}>
              {result.items?.map(it=> (
                <div key={it.requirementId} style={{ display:'flex', justifyContent:'space-between', fontSize:13, background:'rgba(255,255,255,0.06)', border:'1px solid rgba(255,255,255,0.08)', padding:'8px 12px', borderRadius:10 }}>
                  <span>{it.code} <span style={{opacity:0.6}}>{it.detail?.slice(0,80)}</span></span>
                  <span style={{ fontWeight:700, color: it.passed ? '#10b981' : '#fca5a5' }}>{it.earnedPoints}/{it.maxPoints}</span>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* Instructions */}
        <div style={{ background:'var(--bg-card)', border:'1px solid var(--border)', borderRadius:'var(--radius)', padding:20 }}>
          <h3 style={{ fontWeight:700, marginBottom:8 }}>Instructions</h3>
          <pre style={{ whiteSpace:'pre-wrap', fontSize:13, color:'var(--text-secondary)', lineHeight:1.7 }}>{lab.instructions}</pre>
          {lab.prerequisites && <><h4 style={{ marginTop:16, fontSize:13, fontWeight:700 }}>Prerequisites</h4><pre style={{ whiteSpace:'pre-wrap', fontSize:12, color:'var(--text-muted)' }}>{lab.prerequisites}</pre></>}
        </div>
      </div>

      {/* Right: hints + simulation tools */}
      <div style={{ display:'flex', flexDirection:'column', gap:16, position:'sticky', top:80, alignSelf:'start' }}>
        <div style={{ background:'var(--bg-card)', border:'1px solid var(--border)', borderRadius:'var(--radius)', overflow:'hidden' }}>
          <div style={{ padding:'14px 16px', borderBottom:'1px solid var(--border)', display:'flex', alignItems:'center', justifyContent:'space-between' }}>
            <h3 style={{ fontSize:13, fontWeight:700 }}>Hints • progressive 1→4</h3>
            <span style={{ fontSize:11, color:'var(--text-muted)', border:'1px solid var(--border)', padding:'3px 8px', borderRadius:999 }}>L1 auto • L2-4 on request • 30s rate limit</span>
          </div>
          <div style={{ maxHeight:380, overflow:'auto' }}>
            {hints.length === 0 ? (
              <div style={{ padding:20, color:'var(--text-muted)', fontSize:13, textAlign:'center' }}>No hints yet. {isActive ? 'Hints for the first unmet requirement will auto-surface after ~3 min idle, or click Hint next to a requirement.' : 'Start a session to get hints.'}</div>
            ) : hints.map(h=> (
              <div key={h.id} style={{ padding:'14px 16px', borderBottom:'1px solid var(--border)' }}>
                <div style={{ display:'flex', gap:8, alignItems:'center', marginBottom:6 }}>
                  <span style={{ fontSize:11, fontWeight:800, letterSpacing:'0.06em', padding:'3px 8px', borderRadius:999, background: h.autoTriggered ? 'rgba(124,58,237,0.2)' : 'var(--bg-elevated)', border:'1px solid var(--border)', color: h.autoTriggered ? '#a78bfa' : 'var(--text-muted)' }}>L{h.level} {h.autoTriggered ? '• auto' : '• requested'}</span>
                  <span style={{ fontSize:11, color:'var(--text-muted)' }}>{new Date(h.requestedAt).toLocaleTimeString()}</span>
                </div>
                <div style={{ fontSize:13, color:'var(--text-primary)', lineHeight:1.5 }}>{h.contentServed}</div>
              </div>
            ))}
          </div>
          {session && <button onClick={()=>requestHint()} style={{ width:'100%', padding:12, background:'var(--bg-elevated)', border:'none', borderTop:'1px solid var(--border)', fontWeight:600, fontSize:13, color:'#a78bfa' }}>+ Request next hint (lowest unmet)</button>}
        </div>

        {session && (
          <div style={{ background:'var(--bg-card)', border:'1px solid var(--border)', borderRadius:'var(--radius)', padding:16 }}>
            <h4 style={{ fontSize:12, fontWeight:700, letterSpacing:'0.06em', color:'var(--text-muted)', marginBottom:10 }}>MOCK LAB BENCH</h4>
            <p style={{ fontSize:12, color:'var(--text-secondary)', marginBottom:12 }}>In <code>mock</code> profile you simulate n8n actions without a live instance. Each button calls <code style={{fontSize:11, background:'var(--bg-elevated)', padding:'2px 6px', borderRadius:6, border:'1px solid var(--border)'}}>POST /api/v1/test/environments/&#123;id&#125;/simulate</code>.</p>
            <div style={{ display:'grid', gridTemplateColumns:'1fr 1fr', gap:8 }}>
              <button onClick={()=>simulate('add_node',{nodeType:'CHAT_TRIGGER'})} style={simBtn}>+ Chat Trigger</button>
              <button onClick={()=>simulate('add_node',{nodeType:'AI_AGENT'})} style={simBtn}>+ AI Agent</button>
              <button onClick={()=>simulate('add_node',{nodeType:'CHAT_MODEL'})} style={simBtn}>+ Chat Model</button>
              <button onClick={async()=>{
                // try to auto-find ids
                const nodesRes = await client.get(`/api/v1/lab-sessions/${session.id}/progress`)
                // simulation connect via types
                await simulate('connect',{sourceNodeId:'AI_AGENT',targetNodeId:'CHAT_MODEL'})
              }} style={simBtn}>⇄ Connect Agent→Model</button>
              <button onClick={()=>simulate('set_param',{nodeId:'AI_AGENT', parameterPath:'systemMessage', value:'You are a helpful assistant for new AI engineers. Be encouraging, concise and explain your reasoning.'})} style={{...simBtn, gridColumn:'1 / -1', background:'#7c3aed', color:'white', border:'none'}}>✎ Set System Prompt (≥10)</button>
              <button onClick={()=>simulate('execution',{status:'SUCCESS'})} style={{...simBtn, background:'#10b981', color:'white', border:'none'}}>▶ Trigger Success Run</button>
              <button onClick={()=>simulate('execution',{status:'FAILED'})} style={{...simBtn, background:'rgba(239,68,68,0.15)', color:'#fca5a5'}}>○ Trigger Failed Run</button>
            </div>
            <div style={{ marginTop:12, fontSize:11, color:'var(--text-muted)', background:'var(--bg-elevated)', border:'1px solid var(--border)', padding:'10px 12px', borderRadius:10 }}>
              <b>Tip:</b> Click “⚡ Simulate Build Complete” on the left to fulfill all 6 requirements at once and see scoring.
            </div>
          </div>
        )}

        <div style={{ background:'var(--bg-card)', border:'1px solid var(--border)', borderRadius:'var(--radius)', padding:16 }}>
          <h4 style={{ fontSize:12, fontWeight:700, color:'var(--text-muted)', marginBottom:8 }}>Cost & Isolation</h4>
          <ul style={{ fontSize:12, color:'var(--text-secondary)', paddingLeft:16, display:'grid', gap:6 }}>
            <li>One active session per student (DB partial index)</li>
            <li>AI Gateway caps: 20 calls/session, 2000 tokens/call</li>
            <li>Mock profile requires <b>zero</b> external keys</li>
            <li>Switch to <code>APP_PROFILE=n8n</code> + <code>N8N_BASE_URL</code> for live bench</li>
          </ul>
        </div>
      </div>
    </div>
  )
}
const simBtn = { padding:'8px 10px', borderRadius:10, border:'1px solid var(--border)', background:'var(--bg-elevated)', fontSize:12, fontWeight:600, color:'var(--text-primary)' }
