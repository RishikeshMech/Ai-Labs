import React, { useEffect, useState } from 'react'
import client, { setRole } from '../api/client.js'

export default function InstructorDashboard(){
  const [lab, setLab] = useState(null)
  const [sessions, setSessions] = useState([])
  const [selected, setSelected] = useState(null)
  const [analytics, setAnalytics] = useState(null)
  const [labId, setLabId] = useState(null)

  useEffect(()=>{
    // Persist instructor role for API
    localStorage.setItem('ailabs_role','INSTRUCTOR')
    localStorage.setItem('ailabs_user_id','00000000-0000-0000-0000-000000000002')
    ;(async()=>{
      const labs = await client.get('/api/v1/labs')
      const first = labs.data?.[0]
      if(first){ setLab(first); setLabId(first.id) }
    })()
  },[])

  useEffect(()=>{
    if(!labId) return
    const load = async()=>{
      try{
        const [s, a] = await Promise.all([
          client.get(`/api/v1/instructor/labs/${labId}/active-sessions`),
          client.get(`/api/v1/instructor/labs/${labId}/analytics`)
        ])
        setSessions(s.data)
        setAnalytics(a.data)
      }catch(e){ console.warn(e) }
    }
    load()
    const iv = setInterval(load, 5000)
    return ()=>clearInterval(iv)
  },[labId])

  const open = async(id)=>{
    const res = await client.get(`/api/v1/instructor/lab-sessions/${id}`)
    setSelected(res.data)
  }

  if(!lab) return <div style={{padding:40}}>Loading…</div>

  return (
    <div style={{ maxWidth:1280, margin:'0 auto', padding:'24px 24px 60px', display:'grid', gap:16 }}>
      <div style={{ background:'var(--bg-card)', border:'1px solid var(--border)', borderRadius:16, padding:16, display:'flex', alignItems:'center', justifyContent:'space-between' }}>
        <div>
          <div style={{ fontSize:11, fontWeight:700, color:'#a78bfa', letterSpacing:'0.08em' }}>INSTRUCTOR DASHBOARD • READ-ONLY</div>
          <div style={{ fontWeight:700, fontSize:18 }}>{lab.code} — {lab.title}</div>
          <div style={{ fontSize:12, color:'var(--text-secondary)' }}>{lab.objective.slice(0,120)}…</div>
        </div>
        <div style={{ textAlign:'right' }}>
          <div style={{ fontSize:12, color:'var(--text-muted)' }}>Active sessions</div>
          <div style={{ fontSize:32, fontWeight:800 }}>{sessions.length}</div>
        </div>
      </div>

      {analytics && (
        <div style={{ display:'grid', gridTemplateColumns:'repeat(4,1fr)', gap:12 }}>
          <Kpi label="Total attempts" value={analytics.totalAttempts} />
          <Kpi label="Avg score" value={analytics.avgScore ?? '—'} suffix={analytics.avgScore ? '/100' : ''} />
          <Kpi label="Completion rate" value={`${analytics.completionRate}%`} />
          <Kpi label="Active now" value={analytics.activeSessions} />
        </div>
      )}

      <div style={{ display:'grid', gridTemplateColumns: selected ? '1.1fr 0.9fr' : '1fr', gap:16 }}>
        <div style={{ background:'var(--bg-card)', border:'1px solid var(--border)', borderRadius:16, overflow:'hidden' }}>
          <div style={{ padding:'14px 16px', borderBottom:'1px solid var(--border)', fontWeight:700, fontSize:13 }}>Active sessions • auto-refresh every 5s</div>
          <div style={{ overflow:'auto' }}>
            <table style={{ width:'100%', borderCollapse:'collapse', fontSize:13 }}>
              <thead style={{ background:'var(--bg-elevated)', color:'var(--text-muted)', fontSize:11, letterSpacing:'0.06em' }}>
                <tr><th style={th}>Student</th><th style={th}>Status</th><th style={th}>Progress</th><th style={th}>Hints</th><th style={th}>Execs</th><th style={th}>Remaining</th><th style={th}>Action</th></tr>
              </thead>
              <tbody>
                {sessions.length ? sessions.map(s=>(
                  <tr key={s.sessionId} style={{ borderTop:'1px solid var(--border)', background: selected?.session.id===s.sessionId ? 'rgba(124,58,237,0.08)' : 'transparent' }}>
                    <td style={td}><div style={{fontWeight:600}}>{s.studentName || s.studentId.slice(0,8)}</div><div style={{fontSize:11, color:'var(--text-muted)'}}>{s.studentEmail || s.studentId}</div></td>
                    <td style={td}><span style={{ padding:'3px 8px', borderRadius:999, background: s.status==='WARNING' ? 'rgba(239,68,68,0.15)' : 'var(--bg-elevated)', border:'1px solid var(--border)', fontSize:11, fontWeight:700, color: s.status==='WARNING'?'#ef4444':'var(--text-secondary)' }}>{s.status}</span></td>
                    <td style={td}>
                      <div style={{ width:100, height:6, background:'var(--bg-elevated)', border:'1px solid var(--border)', borderRadius:999, overflow:'hidden' }}><div style={{ width:`${s.progressPercent}%`, height:'100%', background:'#7c3aed' }} /></div>
                      <div style={{ fontSize:11, color:'var(--text-muted)', marginTop:3 }}>{s.progressPercent}%</div>
                    </td>
                    <td style={td}>{s.hintsUsed}</td>
                    <td style={td}>{s.executions}</td>
                    <td style={td}><span style={{ fontVariantNumeric:'tabular-nums', fontWeight:600 }}>{Math.floor(s.remainingSeconds/60)}:{String(s.remainingSeconds%60).padStart(2,'0')}</span></td>
                    <td style={td}><button onClick={()=>open(s.sessionId)} style={{ background:'var(--bg-elevated)', border:'1px solid var(--border)', padding:'6px 12px', borderRadius:999, fontSize:12, fontWeight:600 }}>Drill-down</button></td>
                  </tr>
                )) : <tr><td colSpan={7} style={{ padding:24, textAlign:'center', color:'var(--text-muted)' }}>No active sessions. Ask a student to Start Lab.</td></tr>}
              </tbody>
            </table>
          </div>
          {analytics?.requirementPassRates && (
            <div style={{ padding:16, borderTop:'1px solid var(--border)', display:'grid', gap:8 }}>
              <div style={{ fontWeight:700, fontSize:12, color:'var(--text-muted)', letterSpacing:'0.06em' }}>REQUIREMENT PASS RATES</div>
              <div style={{ display:'grid', gap:6 }}>
                {analytics.requirementPassRates.map(r=>(
                  <div key={r.requirementId} style={{ display:'flex', alignItems:'center', gap:12, fontSize:12 }}>
                    <span style={{ flex:1, fontWeight:600 }}>{r.code}</span>
                    <span style={{ color:'var(--text-muted)' }}>{r.passRate}% ({r.total} attempts)</span>
                    <div style={{ width:120, height:6, background:'var(--bg-elevated)', border:'1px solid var(--border)', borderRadius:999, overflow:'hidden' }}><div style={{ width:`${r.passRate}%`, height:'100%', background: r.passRate>70 ? '#10b981' : r.passRate>40 ? '#f59e0b' : '#ef4444' }} /></div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>

        {selected && (
          <div style={{ background:'var(--bg-card)', border:'1px solid var(--border)', borderRadius:16, padding:0, overflow:'hidden', maxHeight:900, display:'flex', flexDirection:'column' }}>
            <div style={{ padding:'14px 16px', borderBottom:'1px solid var(--border)', display:'flex', justifyContent:'space-between', alignItems:'center' }}>
              <div>
                <div style={{ fontWeight:700 }}>{selected.session.studentName} • {selected.session.labCode}</div>
                <div style={{ fontSize:12, color:'var(--text-muted)' }}>{selected.session.id.slice(0,8)} • {selected.session.status} • {selected.session.remainingSeconds}s left</div>
              </div>
              <button onClick={()=>setSelected(null)} style={{ background:'var(--bg-elevated)', border:'1px solid var(--border)', padding:'6px 10px', borderRadius:999 }}>✕</button>
            </div>
            <div style={{ overflow:'auto', padding:16, display:'grid', gap:14 }}>
              <Section title="Progress (per requirement)">
                {selected.progress.map(p=>(
                  <div key={p.requirementId} style={{ display:'flex', justifyContent:'space-between', padding:'8px 10px', background:'var(--bg-elevated)', border:'1px solid var(--border)', borderRadius:10, fontSize:12 }}>
                    <span style={{fontWeight:600}}>{p.code} • {p.status}</span>
                    <span style={{ color: p.status==='COMPLETE'?'#10b981':'var(--text-muted)' }}>{p.status}</span>
                  </div>
                ))}
              </Section>
              <Section title={`Hints used • ${selected.hints.length}`}>
                {selected.hints.length ? selected.hints.map(h=>(
                  <div key={h.id} style={{ padding:'10px 12px', background:'var(--bg-elevated)', border:'1px solid var(--border)', borderRadius:10 }}>
                    <div style={{ fontSize:11, fontWeight:700, color:'#a78bfa' }}>L{h.level} {h.autoTriggered?'• auto':''} — {new Date(h.requestedAt).toLocaleTimeString()}</div>
                    <div style={{ fontSize:12, marginTop:4 }}>{h.contentServed}</div>
                  </div>
                )) : <div style={{ color:'var(--text-muted)', fontSize:12 }}>No hints yet.</div>}
              </Section>
              <Section title={`Executions • ${selected.executions.length}`}>
                {selected.executions.length ? selected.executions.map(e=>(
                  <div key={e.id} style={{ padding:'8px 10px', background:'var(--bg-elevated)', border:'1px solid var(--border)', borderRadius:10, fontSize:12, display:'flex', justifyContent:'space-between' }}>
                    <span>{e.externalExecutionId.slice(0,12)} • {e.status}</span>
                    <span style={{ color:'var(--text-muted)' }}>{new Date(e.startedAt).toLocaleTimeString()}</span>
                  </div>
                )) : <div style={{ color:'var(--text-muted)', fontSize:12 }}>No executions polled yet.</div>}
              </Section>
              <Section title="Activity timeline (last 50)">
                {selected.activities.map(a=>(
                  <div key={a.id} style={{ fontSize:11, padding:'6px 0', borderBottom:'1px solid var(--border)', display:'flex', gap:10 }}>
                    <span style={{ color:'var(--text-muted)', minWidth:90 }}>{new Date(a.occurredAt).toLocaleTimeString()}</span>
                    <span style={{ fontWeight:600 }}>{a.type}</span>
                    <span style={{ color:'var(--text-muted)', overflow:'hidden', textOverflow:'ellipsis' }}>{JSON.stringify(a.payload||{}).slice(0,80)}</span>
                  </div>
                ))}
              </Section>
              {selected.result && <Section title="Result"><pre style={{ background:'var(--bg-elevated)', border:'1px solid var(--border)', padding:12, borderRadius:10, fontSize:12, whiteSpace:'pre-wrap' }}>{JSON.stringify(selected.result,null,2)}</pre></Section>}
            </div>
          </div>
        )}
      </div>
    </div>
  )
}
function Section({title, children}){ return <div><div style={{ fontSize:11, fontWeight:700, letterSpacing:'0.06em', color:'var(--text-muted)', marginBottom:8 }}>{title}</div><div style={{ display:'grid', gap:8 }}>{children}</div></div> }
const th = { padding:'10px 12px', textAlign:'left', fontWeight:700 }
const td = { padding:'10px 12px' }
function Kpi({label, value, suffix=''}){ return <div style={{ background:'var(--bg-card)', border:'1px solid var(--border)', borderRadius:16, padding:16 }}><div style={{ fontSize:11, fontWeight:700, color:'var(--text-muted)', letterSpacing:'0.06em' }}>{label.toUpperCase()}</div><div style={{ fontSize:22, fontWeight:800, marginTop:4 }}>{value}{suffix}</div></div>}
