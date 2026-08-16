import React, { useEffect, useState } from 'react'
import client from '../api/client.js'

export default function StudentDashboard(){
  const [progress, setProgress] = useState(null)
  const [history, setHistory] = useState([])
  const [labs, setLabs] = useState([])

  useEffect(()=>{
    (async()=>{
      const [p, h, l] = await Promise.all([
        client.get('/api/v1/students/me/progress').catch(()=>({data:null})),
        client.get('/api/v1/students/me/lab-history').catch(()=>({data:[]})),
        client.get('/api/v1/labs').catch(()=>({data:[]}))
      ])
      setProgress(p.data); setHistory(h.data||[]); setLabs(l.data||[])
    })()
  },[])

  if(!progress) return <div style={{padding:40, textAlign:'center', color:'var(--text-muted)'}}>Loading dashboard…</div>

  return (
    <div style={{ maxWidth:1280, margin:'0 auto', padding:'24px 24px 60px', display:'grid', gap:20 }}>
      {/* Hero stats */}
      <div style={{ display:'grid', gridTemplateColumns:'repeat(3,1fr)', gap:16 }}>
        <StatCard label="Labs completed" value={`${progress.labsCompleted} / ${progress.totalLabs}`} sub={`${Math.round((progress.labsCompleted/progress.totalLabs)*100)||0}% of catalog`} accent="#7c3aed" />
        <StatCard label="Streak" value={`${progress.streakDays} days`} sub="Consecutive active days (mock)" accent="#10b981" />
        <StatCard label="Skills tracked" value={`${progress.skills.filter(s=>s.currentScore>0).length} / 8`} sub="PROMPT • AGENTS • RAG • TOOLS • AUTOMATION…" accent="#4f46e5" />
      </div>

      {/* Skills */}
      <div style={{ background:'var(--bg-card)', border:'1px solid var(--border)', borderRadius:16, padding:20 }}>
        <h3 style={{ fontWeight:700, marginBottom:14 }}>Skill progress</h3>
        <div style={{ display:'grid', gridTemplateColumns:'repeat(2,1fr)', gap:16 }}>
          {progress.skills.map(s=>(
            <div key={s.skillTag} style={{ display:'flex', flexDirection:'column', gap:6 }}>
              <div style={{ display:'flex', justifyContent:'space-between', fontSize:12, fontWeight:600 }}>
                <span style={{ letterSpacing:'0.04em' }}>{s.skillTag.replaceAll('_',' ')}</span>
                <span style={{ color:'var(--text-muted)' }}>{Math.round(s.currentScore)} / 100</span>
              </div>
              <div style={{ height:8, background:'var(--bg-elevated)', border:'1px solid var(--border)', borderRadius:999, overflow:'hidden' }}>
                <div style={{ width:`${s.currentScore}%`, height:'100%', background: s.currentScore>70 ? '#10b981' : s.currentScore>30 ? '#7c3aed' : 'var(--border)', transition:'width 0.6s' }} />
              </div>
            </div>
          ))}
        </div>
      </div>

      <div style={{ display:'grid', gridTemplateColumns:'1.1fr 0.9fr', gap:16 }}>
        <div style={{ background:'var(--bg-card)', border:'1px solid var(--border)', borderRadius:16, padding:20 }}>
          <h3 style={{ fontWeight:700, marginBottom:12 }}>Recent sessions</h3>
          {progress.recentSessions?.length ? (
            <div style={{ display:'grid', gap:10 }}>
              {progress.recentSessions.map(s=>(
                <div key={s.sessionId} style={{ display:'flex', justifyContent:'space-between', alignItems:'center', padding:'12px 14px', background:'var(--bg-elevated)', border:'1px solid var(--border)', borderRadius:12 }}>
                  <div>
                    <div style={{ fontWeight:600, fontSize:13 }}>{s.labCode} • {s.labTitle}</div>
                    <div style={{ fontSize:12, color:'var(--text-muted)' }}>{s.status} • {new Date(s.startedAt).toLocaleString()}</div>
                  </div>
                  <div style={{ textAlign:'right' }}>
                    <div style={{ fontWeight:700, color: s.passed ? '#10b981' : s.passed===false ? '#f59e0b' : 'var(--text-muted)', fontSize:13 }}>{s.totalScore!=null ? `${s.totalScore}/${s.maxScore}` : '—'}</div>
                    <div style={{ fontSize:11, color:'var(--text-muted)' }}>{s.passed ? 'Passed' : s.passed===false ? 'Needs retry' : s.status}</div>
                  </div>
                </div>
              ))}
            </div>
          ) : <div style={{ color:'var(--text-muted)', fontSize:13 }}>No sessions yet. Start <a href="/lab" style={{color:'#a78bfa', textDecoration:'underline'}}>Lab 001</a>.</div>}
        </div>

        <div style={{ background:'var(--bg-card)', border:'1px solid var(--border)', borderRadius:16, padding:20 }}>
          <h3 style={{ fontWeight:700, marginBottom:12 }}>Lab history</h3>
          <div style={{ display:'grid', gap:8, maxHeight:420, overflow:'auto', paddingRight:4 }}>
            {history.length ? history.map(h=>(
              <div key={h.sessionId} style={{ display:'flex', justifyContent:'space-between', padding:'10px 12px', border:'1px solid var(--border)', borderRadius:10, background:h.passed ? 'rgba(16,185,129,0.06)' : 'var(--bg-elevated)' }}>
                <div>
                  <div style={{ fontSize:12, fontWeight:600 }}>{h.labCode} • Attempt {h.attemptNumber}</div>
                  <div style={{ fontSize:11, color:'var(--text-muted)' }}>{h.status} • {new Date(h.startedAt).toLocaleDateString()}</div>
                </div>
                <div style={{ fontSize:12, fontWeight:700, color: h.passed ? '#10b981' : 'var(--text-muted)' }}>{h.totalScore!=null ? `${h.totalScore}/${h.maxScore}` : '—'}</div>
              </div>
            )) : <div style={{ color:'var(--text-muted)', fontSize:13 }}>No history.</div>}
          </div>
        </div>
      </div>

      {/* Catalog */}
      <div style={{ background:'var(--bg-card)', border:'1px solid var(--border)', borderRadius:16, padding:20 }}>
        <h3 style={{ fontWeight:700, marginBottom:12 }}>Lab catalog</h3>
        <div style={{ display:'grid', gridTemplateColumns:'repeat(2,1fr)', gap:12 }}>
          {labs.map(l=>(
            <a key={l.id} href="/lab" style={{ border:'1px solid var(--border)', borderRadius:12, padding:16, background:'var(--bg-elevated)', display:'block' }}>
              <div style={{ fontSize:11, fontWeight:700, color:'#a78bfa' }}>{l.code} • {l.difficulty}</div>
              <div style={{ fontWeight:700, marginTop:4 }}>{l.title}</div>
              <div style={{ fontSize:12, color:'var(--text-secondary)', marginTop:6, display:'-webkit-box', WebkitLineClamp:2, WebkitBoxOrient:'vertical', overflow:'hidden' }}>{l.objective}</div>
              <div style={{ marginTop:10, fontSize:11, color:'var(--text-muted)' }}>{l.requirements?.length} requirements • {l.durationMinutes} min</div>
            </a>
          ))}
        </div>
      </div>
    </div>
  )
}
function StatCard({label, value, sub, accent}){
  return (
    <div style={{ background:'var(--bg-card)', border:'1px solid var(--border)', borderRadius:16, padding:20, position:'relative', overflow:'hidden' }}>
      <div style={{ position:'absolute', top:0, left:0, right:0, height:3, background: accent }} />
      <div style={{ fontSize:11, letterSpacing:'0.08em', fontWeight:700, color:'var(--text-muted)' }}>{label.toUpperCase()}</div>
      <div style={{ fontSize:28, fontWeight:800, marginTop:6 }}>{value}</div>
      <div style={{ fontSize:12, color:'var(--text-secondary)', marginTop:4 }}>{sub}</div>
    </div>
  )
}
