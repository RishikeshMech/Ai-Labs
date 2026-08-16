from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from sqlalchemy import desc, func
from app.database import get_db
from app.core.security import require_role
from app.models.user import User
from app.models.session import LabSession, LabProgress, LabHintRequest, LabActivityEvent, LabResult, LabExecution, LabEnvironment, LabResultItem
from app.models.lab import Lab, LabRequirement
from app.schemas.envelope import success_envelope
from datetime import datetime

router = APIRouter(prefix="/api/v1/instructor", tags=["Instructor"])

@router.get("/labs/{lab_id}/active-sessions", response_model=dict)
def get_active_sessions(lab_id: str, db: Session = Depends(get_db), current_user: User = Depends(require_role(["INSTRUCTOR","ADMIN"]))):
    lab = db.query(Lab).filter(Lab.id == lab_id).first()
    if not lab:
        lab = db.query(Lab).filter(Lab.code == lab_id).first()
    if not lab:
        from app.core.exceptions import LabNotFound
        raise LabNotFound()
    sessions = db.query(LabSession).filter(LabSession.lab_id == lab.id, LabSession.status.in_(["ACTIVE","WARNING","CREATED"])).all()
    data = []
    for s in sessions:
        user = db.query(User).filter(User.id == s.student_id).first()
        prog = db.query(LabProgress).filter(LabProgress.session_id == s.id).all()
        complete = sum(1 for p in prog if p.status == "COMPLETE")
        pct = int((complete / len(prog))*100) if prog else 0
        hints = db.query(LabHintRequest).filter(LabHintRequest.session_id == s.id).count()
        execs = db.query(LabExecution).filter(LabExecution.session_id == s.id).count()
        last_act = db.query(LabActivityEvent).filter(LabActivityEvent.session_id == s.id).order_by(desc(LabActivityEvent.occurred_at)).first()
        remaining = int((s.expires_at - datetime.utcnow()).total_seconds())
        if remaining < 0:
            remaining = 0
        data.append({
            "sessionId": s.id,
            "studentId": s.student_id,
            "studentName": user.name if user else s.student_id,
            "studentEmail": user.email if user else None,
            "labId": s.lab_id,
            "labCode": lab.code,
            "status": s.status,
            "startedAt": s.started_at.isoformat(),
            "expiresAt": s.expires_at.isoformat(),
            "remainingSeconds": remaining,
            "progressPercent": pct,
            "hintsUsed": hints,
            "executions": execs,
            "lastActivityAt": last_act.occurred_at.isoformat() if last_act else None
        })
    return success_envelope(data)

@router.get("/lab-sessions/{session_id}", response_model=dict)
def get_session_detail(session_id: str, db: Session = Depends(get_db), current_user: User = Depends(require_role(["INSTRUCTOR","ADMIN"]))):
    sess = db.query(LabSession).filter(LabSession.id == session_id).first()
    if not sess:
        from app.core.exceptions import SessionNotFound
        raise SessionNotFound()
    lab = db.query(Lab).filter(Lab.id == sess.lab_id).first()
    user = db.query(User).filter(User.id == sess.student_id).first()
    env = db.query(LabEnvironment).filter(LabEnvironment.session_id == sess.id).first()
    prog = db.query(LabProgress).filter(LabProgress.session_id == sess.id).all()
    hints = db.query(LabHintRequest).filter(LabHintRequest.session_id == sess.id).order_by(LabHintRequest.requested_at).all()
    activities = db.query(LabActivityEvent).filter(LabActivityEvent.session_id == sess.id).order_by(desc(LabActivityEvent.occurred_at)).limit(50).all()
    execs = db.query(LabExecution).filter(LabExecution.session_id == sess.id).order_by(desc(LabExecution.started_at)).all()
    result = db.query(LabResult).filter(LabResult.session_id == sess.id).order_by(desc(LabResult.evaluated_at)).first()
    reqs = {r.id: r for r in db.query(LabRequirement).filter(LabRequirement.lab_id == sess.lab_id).all()}
    progress_data = []
    for p in prog:
        r = reqs.get(p.lab_requirement_id)
        progress_data.append({
            "requirementId": p.lab_requirement_id,
            "code": r.code if r else p.lab_requirement_id,
            "status": p.status,
            "completedAt": p.completed_at.isoformat() if p.completed_at else None,
            "evidence": p.raw_evidence
        })
    remaining = int((sess.expires_at - datetime.utcnow()).total_seconds())
    if remaining < 0:
        remaining = 0
    pct = int((sum(1 for p in prog if p.status=="COMPLETE")/len(prog)*100)) if prog else 0
    data = {
        "session": {
            "id": sess.id,
            "studentId": sess.student_id,
            "studentName": user.name if user else None,
            "studentEmail": user.email if user else None,
            "labId": sess.lab_id,
            "labCode": lab.code if lab else None,
            "labTitle": lab.title if lab else None,
            "status": sess.status,
            "startedAt": sess.started_at.isoformat(),
            "expiresAt": sess.expires_at.isoformat(),
            "submittedAt": sess.submitted_at.isoformat() if sess.submitted_at else None,
            "remainingSeconds": remaining,
            "progressPercent": pct,
            "attemptNumber": sess.attempt_number
        },
        "environment": {
            "id": env.id if env else None,
            "provider": env.provider if env else None,
            "externalWorkflowId": env.external_workflow_id if env else None,
            "accessUrl": env.access_url if env else None,
            "status": env.status if env else None
        },
        "progress": progress_data,
        "hints": [{"id": h.id, "requirementId": h.lab_requirement_id, "level": h.level, "contentServed": h.content_served, "requestedAt": h.requested_at.isoformat(), "autoTriggered": h.auto_triggered} for h in hints],
        "activities": [{"id": a.id, "type": a.type, "payload": a.payload, "occurredAt": a.occurred_at.isoformat()} for a in activities],
        "executions": [{"id": e.id, "externalExecutionId": e.external_execution_id, "status": e.status, "startedAt": e.started_at.isoformat(), "finishedAt": e.finished_at.isoformat() if e.finished_at else None, "errorSummary": e.error_summary} for e in execs],
        "result": {
            "id": result.id,
            "totalScore": result.total_score,
            "maxScore": result.max_score,
            "passed": result.passed,
            "evaluatedAt": result.evaluated_at.isoformat()
        } if result else None
    }
    return success_envelope(data)

@router.get("/labs/{lab_id}/analytics", response_model=dict)
def get_analytics(lab_id: str, db: Session = Depends(get_db), current_user: User = Depends(require_role(["INSTRUCTOR","ADMIN"]))):
    lab = db.query(Lab).filter(Lab.id == lab_id).first()
    if not lab:
        lab = db.query(Lab).filter(Lab.code == lab_id).first()
    if not lab:
        from app.core.exceptions import LabNotFound
        raise LabNotFound()
    active = db.query(LabSession).filter(LabSession.lab_id == lab.id, LabSession.status.in_(["ACTIVE","WARNING","CREATED"])).count()
    total_attempts = db.query(LabSession).filter(LabSession.lab_id == lab.id).count()
    avg_score = db.query(func.avg(LabResult.total_score)).join(LabSession, LabResult.session_id == LabSession.id).filter(LabSession.lab_id == lab.id).scalar()
    passed = db.query(LabResult).join(LabSession, LabResult.session_id == LabSession.id).filter(LabSession.lab_id == lab.id, LabResult.passed == True).count()
    total_with_result = db.query(LabResult).join(LabSession, LabResult.session_id == LabSession.id).filter(LabSession.lab_id == lab.id).count()
    completion_rate = (passed / total_with_result * 100) if total_with_result else 0
    reqs = db.query(LabRequirement).filter(LabRequirement.lab_id == lab.id).all()
    pass_rates = []
    for r in reqs:
        total_items = db.query(LabResultItem).join(LabResult, LabResultItem.lab_result_id == LabResult.id).join(LabSession, LabResult.session_id == LabSession.id).filter(LabSession.lab_id == lab.id, LabResultItem.lab_requirement_id == r.id).count()
        passed_items = db.query(LabResultItem).join(LabResult, LabResultItem.lab_result_id == LabResult.id).join(LabSession, LabResult.session_id == LabSession.id).filter(LabSession.lab_id == lab.id, LabResultItem.lab_requirement_id == r.id, LabResultItem.passed == True).count()
        rate = (passed_items / total_items * 100) if total_items else 0
        pass_rates.append({"requirementId": r.id, "code": r.code, "passRate": round(rate,1), "total": total_items})
    data = {
        "labId": lab.id,
        "labCode": lab.code,
        "activeSessions": active,
        "totalAttempts": total_attempts,
        "avgScore": round(float(avg_score),1) if avg_score else None,
        "completionRate": round(completion_rate,1),
        "requirementPassRates": pass_rates
    }
    return success_envelope(data)
