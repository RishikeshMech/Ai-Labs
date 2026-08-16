from datetime import datetime, timedelta
from typing import Optional
import uuid
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from app.models.lab import Lab, LabRequirement
from app.models.session import LabSession, LabEnvironment, LabProgress, LabActivityEvent, LabExecution
from app.models.user import User
from app.core.config import settings
from app.core.exceptions import LabNotFound, SessionAlreadyActive, SessionNotFound, SessionExpired, SessionAlreadyFinalized, EnvironmentProvisionFailed
from app.services.lab_environment.base import LabEnvironmentHandle, LabEnvironmentSnapshot
from app.services.lab_environment.mock_provider import get_provider
from app.services.ai_gateway import generate_ai_gateway_token

def start_lab_session(student: User, lab_id: str, db: Session) -> LabSession:
    lab = db.query(Lab).filter(Lab.id == lab_id).first()
    if not lab:
        raise LabNotFound()
    if lab.status != "PUBLISHED":
        raise LabNotFound(details="Lab not published")

    # Check MAX_CONCURRENT_SESSIONS
    active_count = db.query(LabSession).filter(LabSession.status.in_(["CREATED","ACTIVE","WARNING"])).count()
    if active_count >= settings.max_concurrent_sessions:
        raise EnvironmentProvisionFailed(details=f"Platform at capacity ({settings.max_concurrent_sessions} active sessions). Please try later.")

    # D10: one active per student platform-wide
    existing = db.query(LabSession).filter(
        LabSession.student_id == student.id,
        LabSession.status.in_(["CREATED","ACTIVE","WARNING"])
    ).first()
    if existing:
        raise SessionAlreadyActive(details={"existingSessionId": existing.id, "labId": existing.lab_id})

    # Determine duration
    duration = lab.duration_minutes or settings.default_session_duration_minutes
    now = datetime.utcnow()
    expires_at = now + timedelta(minutes=duration)
    warning_at = expires_at - timedelta(minutes=settings.warning_before_minutes)
    # Compute attempt number
    prev_attempts = db.query(LabSession).filter(LabSession.student_id == student.id, LabSession.lab_id == lab.id).count()
    session = LabSession(
        id=str(uuid.uuid4()),
        student_id=student.id,
        lab_id=lab.id,
        status="ACTIVE",  # directly active for MVP; spec says CREATED->ACTIVE
        started_at=now,
        expires_at=expires_at,
        warning_at=warning_at,
        attempt_number=prev_attempts + 1,
        version=1
    )
    db.add(session)
    db.flush()

    # Create progress rows
    reqs = db.query(LabRequirement).filter(LabRequirement.lab_id == lab.id).all()
    for req in reqs:
        prog = LabProgress(
            id=str(uuid.uuid4()),
            session_id=session.id,
            lab_requirement_id=req.id,
            status="NOT_STARTED",
            last_checked_at=now
        )
        db.add(prog)

    # Provision environment via provider abstraction
    provider = get_provider()
    try:
        handle: LabEnvironmentHandle = provider.provision(session, lab)
        # Generate AI gateway token
        token = generate_ai_gateway_token(session.id, expires_at)
        # Build access url
        access_url = provider.build_access_url(handle, student)
        env = LabEnvironment(
            id=str(uuid.uuid4()),
            session_id=session.id,
            provider=handle.provider,
            external_workflow_id=handle.external_workflow_id,
            external_user_ref=handle.external_user_ref,
            access_url=access_url,
            credential_ref=token,  # store token (short-lived)
            status="ACTIVE",
            created_at=now
        )
        db.add(env)
        # Activity log
        db.add(LabActivityEvent(session_id=session.id, type="SESSION_STARTED", payload={"labId": lab.id, "provider": handle.provider}, occurred_at=now))
        db.commit()
        return session
    except Exception as e:
        db.rollback()
        if isinstance(e, EnvironmentProvisionFailed):
            raise
        raise EnvironmentProvisionFailed(details=str(e))

def get_session(session_id: str, student: User, db: Session, allow_instructor=False) -> LabSession:
    sess = db.query(LabSession).filter(LabSession.id == session_id).first()
    if not sess:
        raise SessionNotFound()
    if sess.student_id != student.id and not allow_instructor and student.role not in ("INSTRUCTOR", "ADMIN"):
        raise SessionNotFound(details="Session not owned by student")
    return sess

def get_session_status(session_id: str, db: Session):
    sess = db.query(LabSession).filter(LabSession.id == session_id).first()
    if not sess:
        raise SessionNotFound()
    now = datetime.utcnow()
    remaining = int((sess.expires_at - now).total_seconds())
    if remaining < 0:
        remaining = 0
    from app.services.evaluation_service import calculate_progress_percent
    progress = calculate_progress_percent(session_id, db)
    return {
        "sessionId": sess.id,
        "status": sess.status,
        "remainingSeconds": remaining,
        "progressPercent": progress,
        "warningAt": sess.warning_at,
        "expiresAt": sess.expires_at,
        "startedAt": sess.started_at
    }

def submit_session(session_id: str, student: User, db: Session, trigger_type="MANUAL"):
    sess = db.query(LabSession).filter(LabSession.id == session_id).first()
    if not sess:
        raise SessionNotFound()
    if sess.student_id != student.id and student.role not in ("INSTRUCTOR","ADMIN") and trigger_type=="MANUAL":
        raise SessionNotFound()
    if sess.status in ("EXPIRED","SUBMITTED","TERMINATED","ABANDONED"):
        raise SessionAlreadyFinalized(details={"status": sess.status})

    provider = get_provider()
    env = db.query(LabEnvironment).filter(LabEnvironment.session_id == sess.id).first()

    # Build handle and fetch snapshot/executions
    if env:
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
        # Persist executions
        for ex in executions:
            existing = db.query(LabExecution).filter(LabExecution.external_execution_id == ex.external_execution_id).first()
            if not existing:
                db.add(LabExecution(
                    id=str(uuid.uuid4()),
                    session_id=sess.id,
                    external_execution_id=ex.external_execution_id,
                    status=ex.status,
                    started_at=ex.started_at,
                    finished_at=ex.finished_at,
                    error_summary=ex.error_summary,
                    raw_snapshot=ex.raw
                ))
        db.flush()
    else:
        handle = LabEnvironmentHandle(session_id=sess.id, provider="MOCK")
        snapshot = LabEnvironmentSnapshot(handle=handle, nodes=[], connections=[], workflow_json={}, fetched_at=datetime.utcnow())
        executions = []

    # Refresh progress before scoring
    from app.services.evaluation_service import refresh_progress, evaluate_and_score
    refresh_progress(sess, snapshot, executions, db)
    result, items, submission = evaluate_and_score(sess, snapshot, executions, db, trigger_type=trigger_type)
    # Transition session
    sess.status = "SUBMITTED" if trigger_type=="MANUAL" else "EXPIRED"
    sess.submitted_at = datetime.utcnow()
    sess.version += 1
    db.add(LabActivityEvent(session_id=sess.id, type="SUBMITTED", payload={"trigger": trigger_type, "score": result.total_score}, occurred_at=datetime.utcnow()))
    db.commit()
    # Schedule teardown async
    try:
        if env and handle:
            provider.teardown(handle)
            env.status = "TEARING_DOWN"
            db.commit()
    except:
        pass
    return result

def get_lab_detail(lab_id: str, db: Session):
    lab = db.query(Lab).filter(Lab.id == lab_id).first()
    if not lab:
        raise LabNotFound()
    return lab
