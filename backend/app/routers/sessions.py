from fastapi import APIRouter, Depends, Header, Body
from sqlalchemy.orm import Session
from typing import Optional
from app.database import get_db
from app.core.security import get_current_user, get_current_student
from app.core.exceptions import SessionNotFound
from app.models.session import LabSession, LabEnvironment, LabProgress, LabHintRequest, LabResult, LabActivityEvent, LabExecution
from app.models.lab import LabRequirement, Lab
from app.models.user import User
from app.services.lab_session_service import get_session_status, submit_session
from app.services.lab_environment.mock_provider import get_provider
from app.services.lab_environment.base import LabEnvironmentHandle
from app.schemas.envelope import success_envelope
from datetime import datetime
from sqlalchemy import desc

router = APIRouter(prefix="/api/v1/lab-sessions", tags=["Sessions"])

@router.get("/{session_id}", response_model=dict)
def get_session_detail(session_id: str, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    sess = db.query(LabSession).filter(LabSession.id == session_id).first()
    if not sess:
        raise SessionNotFound()
    if sess.student_id != current_user.id and current_user.role not in ("INSTRUCTOR","ADMIN"):
        raise SessionNotFound()
    env = db.query(LabEnvironment).filter(LabEnvironment.session_id == sess.id).first()
    lab = db.query(Lab).filter(Lab.id == sess.lab_id).first()
    remaining = int((sess.expires_at - datetime.utcnow()).total_seconds())
    if remaining < 0:
        remaining = 0
    return success_envelope({
        "id": sess.id,
        "studentId": sess.student_id,
        "labId": sess.lab_id,
        "labCode": lab.code if lab else None,
        "labTitle": lab.title if lab else None,
        "status": sess.status,
        "startedAt": sess.started_at.isoformat(),
        "expiresAt": sess.expires_at.isoformat(),
        "warningAt": sess.warning_at.isoformat() if sess.warning_at else None,
        "submittedAt": sess.submitted_at.isoformat() if sess.submitted_at else None,
        "attemptNumber": sess.attempt_number,
        "remainingSeconds": remaining,
        "accessUrl": env.access_url if env else None,
        "provider": env.provider if env else None,
        "labObjective": lab.objective if lab else None,
        "labInstructions": lab.instructions if lab else None,
        "labPrerequisites": lab.prerequisites if lab else None,
    })

@router.get("/{session_id}/status", response_model=dict)
def get_status(session_id: str, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    sess = db.query(LabSession).filter(LabSession.id == session_id).first()
    if not sess:
        raise SessionNotFound()
    if sess.student_id != current_user.id and current_user.role not in ("INSTRUCTOR","ADMIN"):
        raise SessionNotFound()
    # Also trigger poll & hint auto evaluation & progress refresh
    try:
        env = db.query(LabEnvironment).filter(LabEnvironment.session_id == sess.id).first()
        if env and sess.status in ("ACTIVE","WARNING"):
            provider = get_provider()
            handle = LabEnvironmentHandle(session_id=sess.id, provider=env.provider, external_workflow_id=env.external_workflow_id, external_user_ref=env.external_user_ref, access_url=env.access_url, credential_ref=env.credential_ref)
            snapshot = provider.fetch_snapshot(handle)
            execs = provider.fetch_executions(handle)
            from app.services.evaluation_service import refresh_progress
            refresh_progress(sess, snapshot, execs, db)
            from app.services.hint_engine import hint_engine
            hint_engine.evaluate(sess.id, db)
    except Exception as e:
        print(f"status refresh error: {e}")

    data = get_session_status(session_id, db)
    return success_envelope(data)

@router.get("/{session_id}/progress", response_model=dict)
def get_progress(session_id: str, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    sess = db.query(LabSession).filter(LabSession.id == session_id).first()
    if not sess:
        raise SessionNotFound()
    if sess.student_id != current_user.id and current_user.role not in ("INSTRUCTOR","ADMIN"):
        raise SessionNotFound()
    # Ensure fresh progress
    try:
        env = db.query(LabEnvironment).filter(LabEnvironment.session_id == sess.id).first()
        if env:
            provider = get_provider()
            handle = LabEnvironmentHandle(session_id=sess.id, provider=env.provider, external_workflow_id=env.external_workflow_id, external_user_ref=env.external_user_ref, access_url=env.access_url, credential_ref=env.credential_ref)
            snapshot = provider.fetch_snapshot(handle)
            execs = provider.fetch_executions(handle)
            from app.services.evaluation_service import refresh_progress
            refresh_progress(sess, snapshot, execs, db)
    except Exception as e:
        print(f"progress refresh error: {e}")

    progress = db.query(LabProgress).filter(LabProgress.session_id == session_id).all()
    # Enrich with requirement details
    req_ids = [p.lab_requirement_id for p in progress]
    reqs = {r.id: r for r in db.query(LabRequirement).filter(LabRequirement.id.in_(req_ids)).all()} if req_ids else {}
    data = []
    for p in progress:
        r = reqs.get(p.lab_requirement_id)
        data.append({
            "requirementId": p.lab_requirement_id,
            "code": r.code if r else p.lab_requirement_id,
            "type": r.type if r else "UNKNOWN",
            "description": r.description if r else None,
            "weight": r.weight if r else 0,
            "orderIndex": r.order_index if r else 0,
            "status": p.status,
            "completedAt": p.completed_at.isoformat() if p.completed_at else None,
            "lastCheckedAt": p.last_checked_at.isoformat() if p.last_checked_at else None,
            "evidence": p.raw_evidence
        })
    # Sort by orderIndex
    data.sort(key=lambda x: x["orderIndex"])
    return success_envelope(data)

@router.get("/{session_id}/hints", response_model=dict)
def list_hints(session_id: str, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    sess = db.query(LabSession).filter(LabSession.id == session_id).first()
    if not sess:
        raise SessionNotFound()
    if sess.student_id != current_user.id and current_user.role not in ("INSTRUCTOR","ADMIN"):
        raise SessionNotFound()
    hints = db.query(LabHintRequest).filter(LabHintRequest.session_id == session_id).order_by(LabHintRequest.requested_at).all()
    data = [{
        "id": h.id,
        "sessionId": h.session_id,
        "requirementId": h.lab_requirement_id,
        "level": h.level,
        "contentServed": h.content_served,
        "requestedAt": h.requested_at.isoformat(),
        "autoTriggered": h.auto_triggered
    } for h in hints]
    return success_envelope(data)

@router.post("/{session_id}/hints/request", response_model=dict)
def request_hint(session_id: str, body: dict = Body(default={}), db: Session = Depends(get_db), current_user: User = Depends(get_current_student)):
    sess = db.query(LabSession).filter(LabSession.id == session_id).first()
    if not sess:
        raise SessionNotFound()
    if sess.student_id != current_user.id:
        raise SessionNotFound(details="Not your session")
    requirement_id = body.get("requirementId") if body else None
    from app.services.hint_engine import hint_engine
    hr = hint_engine.request_next_hint(session_id, requirement_id, db)
    return success_envelope({
        "id": hr.id,
        "sessionId": hr.session_id,
        "requirementId": hr.lab_requirement_id,
        "level": hr.level,
        "contentServed": hr.content_served,
        "requestedAt": hr.requested_at.isoformat(),
        "autoTriggered": hr.auto_triggered
    })

@router.post("/{session_id}/submit", response_model=dict)
def submit(session_id: str, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    # Allow student owner or instructor? For manual, only owner
    sess = db.query(LabSession).filter(LabSession.id == session_id).first()
    if not sess:
        raise SessionNotFound()
    if sess.student_id != current_user.id and current_user.role not in ("INSTRUCTOR","ADMIN"):
        raise SessionNotFound()
    result = submit_session(session_id, current_user, db, trigger_type="MANUAL")
    # Build result DTO
    from app.models.session import LabResultItem
    items = db.query(LabResultItem).filter(LabResultItem.lab_result_id == result.id).all()
    # Need requirement codes
    reqs = {r.id: r for r in db.query(LabRequirement).filter(LabRequirement.lab_id == sess.lab_id).all()}
    return success_envelope({
        "id": result.id,
        "submissionId": result.submission_id,
        "sessionId": result.session_id,
        "totalScore": result.total_score,
        "maxScore": result.max_score,
        "passed": result.passed,
        "evaluatedAt": result.evaluated_at.isoformat(),
        "items": [{
            "requirementId": it.lab_requirement_id,
            "code": reqs.get(it.lab_requirement_id).code if reqs.get(it.lab_requirement_id) else it.lab_requirement_id,
            "earnedPoints": it.earned_points,
            "maxPoints": it.max_points,
            "passed": it.passed,
            "evaluatorType": it.evaluator_type,
            "detail": it.detail
        } for it in items]
    })

@router.get("/{session_id}/result", response_model=dict)
def get_result(session_id: str, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    sess = db.query(LabSession).filter(LabSession.id == session_id).first()
    if not sess:
        raise SessionNotFound()
    if sess.student_id != current_user.id and current_user.role not in ("INSTRUCTOR","ADMIN"):
        raise SessionNotFound()
    from app.models.session import LabResult, LabResultItem
    result = db.query(LabResult).filter(LabResult.session_id == session_id).order_by(desc(LabResult.evaluated_at)).first()
    if not result:
        return success_envelope(None)
    items = db.query(LabResultItem).filter(LabResultItem.lab_result_id == result.id).all()
    reqs = {r.id: r for r in db.query(LabRequirement).filter(LabRequirement.lab_id == sess.lab_id).all()}
    return success_envelope({
        "id": result.id,
        "submissionId": result.submission_id,
        "sessionId": result.session_id,
        "totalScore": result.total_score,
        "maxScore": result.max_score,
        "passed": result.passed,
        "evaluatedAt": result.evaluated_at.isoformat(),
        "aiQualityNotes": result.ai_quality_notes,
        "items": [{
            "requirementId": it.lab_requirement_id,
            "code": reqs.get(it.lab_requirement_id).code if reqs.get(it.lab_requirement_id) else it.lab_requirement_id,
            "earnedPoints": it.earned_points,
            "maxPoints": it.max_points,
            "passed": it.passed,
            "evaluatorType": it.evaluator_type,
            "detail": it.detail
        } for it in items]
    })
