import React from 'react'
import { Link, useLocation } from 'react-router-dom'

export default function Navbar() {
  const loc = useLocation()
  const isActive = (p) => loc.pathname.startsWith(p) ? 'active' : ''
  return (
    <nav style={{
      position: 'sticky', top: 0, zIndex: 50,
      backdropFilter: 'blur(12px)', background: 'rgba(11,14,19,0.85)',
      borderBottom: '1px solid var(--border)', padding: '0 24px'
    }}>
      <div style={{ maxWidth: 1280, margin: '0 auto', display:'flex', alignItems:'center', height: 64, gap: 32 }}>
        <Link to="/" style={{ display:'flex', alignItems:'center', gap:10, fontWeight:700, fontSize:18 }}>
          <span style={{ width:32, height:32, borderRadius:8, background:'linear-gradient(135deg,#7c3aed,#4f46e5)', display:'grid', placeItems:'center', fontSize:14 }}>◈</span>
          AI Labs
          <span style={{ fontWeight:400, color:'var(--text-muted)', fontSize:13, marginLeft:4, padding:'2px 8px', border:'1px solid var(--border)', borderRadius:999 }}>MVP</span>
        </Link>
        <div style={{ display:'flex', gap:4, marginLeft: 12 }}>
          <Link to="/lab" className={isActive('/lab')} style={linkStyle(isActive('/lab'))}>Lab</Link>
          <Link to="/dashboard" className={isActive('/dashboard')} style={linkStyle(isActive('/dashboard'))}>My Progress</Link>
          <Link to="/instructor" className={isActive('/instructor')} style={linkStyle(isActive('/instructor'))}>Instructor</Link>
        </div>
        <div style={{ marginLeft:'auto', display:'flex', alignItems:'center', gap:12 }}>
          <span style={{ fontSize:12, color:'var(--text-muted)', border:'1px solid var(--border)', padding:'4px 10px', borderRadius:999 }}>mock profile • zero keys needed</span>
          <div style={{ width:32, height:32, borderRadius:'50%', background:'#1a1f2e', border:'1px solid var(--border)', display:'grid', placeItems:'center', fontSize:12, color:'var(--text-secondary)' }}>S</div>
        </div>
      </div>
    </nav>
  )
}
function linkStyle(active){
  return {
    padding:'8px 14px', borderRadius:999, fontSize:14, fontWeight:500,
    background: active ? 'var(--bg-elevated)' : 'transparent',
    color: active ? 'var(--text-primary)' : 'var(--text-secondary)',
    border: active ? '1px solid var(--border)' : '1px solid transparent'
  }
}
