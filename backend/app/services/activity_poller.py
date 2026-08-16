import time
from datetime import datetime, timedelta
from typing import Dict, Any
from sqlalchemy.orm import Session
from app.database import SessionLocal
from app.models.session import LabSession, LabActivityEvent, LabExecution
from app.services.lab_environment.mock_provider import get_provider
from app.services.lab_environment.base import LabEnvironmentHandle
from app.core.config import settings
import uuid

# In-memory diff cache for last snapshots
_last_snapshots: Dict[str, Dict] = {}

def poll_all_sessions():
    db = SessionLocal()
    try:
        sessions = db.query(LabSession).filter(LabSession.status.in_(["ACTIVE","WARNING","CREATED"])).all()
        provider = get_provider()
        for sess in sessions:
            try:
                env = db.query(__import__("app.models.session", fromlist=["LabEnvironment"]).LabEnvironment).filter_by(session_id=sess.id).first()
                if not env:
                    continue
                handle = LabEnvironmentHandle(
                    session_id=sess.id,
                    provider=env.provider,
                    external_workflow_id=env.external_workflow_id,
                    external_user_ref=env.external_user_ref,
                    access_url=env.access_url,
                    credential_ref=env.credential_ref
                )
                snapshot = provider.fetch_snapshot(handle)
                executions = provider.fetch_executions(handle)
                # Diff against last snapshot
                last = _last_snapshots.get(sess.id)
                cur_nodes = {(n.id, n.type) for n in snapshot.nodes}
                cur_conns = {(c.source_node_id, c.target_node_id) for c in snapshot.connections}
                if last:
                    last_nodes = last.get("nodes", set())
                    last_conns = last.get("conns", set())
                    added = cur_nodes - last_nodes
                    removed = last_nodes - cur_nodes
                    for nid, ntype in added:
                        db.add(LabActivityEvent(session_id=sess.id, type="NODE_ADDED", payload={"nodeId": nid, "nodeType": ntype}, occurred_at=datetime.utcnow()))
                    for nid, ntype in removed:
                        db.add(LabActivityEvent(session_id=sess.id, type="NODE_REMOVED", payload={"nodeId": nid, "nodeType": ntype}, occurred_at=datetime.utcnow()))
                    if added or removed or cur_conns != last_conns:
                        db.add(LabActivityEvent(session_id=sess.id, type="WORKFLOW_CHANGED", payload={"nodes": len(cur_nodes), "connections": len(cur_conns)}, occurred_at=datetime.utcnow()))
                    # Check executions diff
                    last_exec_ids = last.get("exec_ids", set())
                    cur_exec_ids = {e.external_execution_id for e in executions}
                    new_execs = cur_exec_ids - last_exec_ids
                    for e in executions:
                        if e.external_execution_id in new_execs:
                            if e.status == "SUCCESS":
                                db.add(LabActivityEvent(session_id=sess.id, type="EXECUTION_SUCCEEDED", payload={"executionId": e.external_execution_id}, occurred_at=datetime.utcnow()))
                            elif e.status == "FAILED":
                                db.add(LabActivityEvent(session_id=sess.id, type="EXECUTION_FAILED", payload={"executionId": e.external_execution_id, "error": e.error_summary}, occurred_at=datetime.utcnow()))
                            else:
                                db.add(LabActivityEvent(session_id=sess.id, type="EXECUTION_TRIGGERED", payload={"executionId": e.external_execution_id}, occurred_at=datetime.utcnow()))
                            # Persist execution
                            existing = db.query(LabExecution).filter(LabExecution.external_execution_id == e.external_execution_id).first()
                            if not existing:
                                db.add(LabExecution(
                                    id=str(uuid.uuid4()),
                                    session_id=sess.id,
                                    external_execution_id=e.external_execution_id,
                                    status=e.status,
                                    started_at=e.started_at,
                                    finished_at=e.finished_at,
                                    error_summary=e.error_summary,
                                    raw_snapshot=e.raw
                                ))
                    # Refresh progress
                    from app.services.evaluation_service import refresh_progress
                    refresh_progress(sess, snapshot, executions, db)
                    # Hint auto evaluation
                    from app.services.hint_engine import hint_engine
                    hint_engine.evaluate(sess.id, db)
                # Update cache
                _last_snapshots[sess.id] = {
                    "nodes": cur_nodes,
                    "conns": cur_conns,
                    "exec_ids": {e.external_execution_id for e in executions}
                }
                db.commit()
            except Exception as e:
                print(f"Poll error for session {sess.id}: {e}")
                db.rollback()
    finally:
        db.close()

# Adaptive interval logic simplified: fixed poll interval; can back off when no change detected (not implemented fully for MVP)
