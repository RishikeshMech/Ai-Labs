from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from sqlalchemy import desc, func
from app.database import get_db
from app.core.security import get_current_user, get_current_student
from app.models.user import User
from app.models.session import LabSession, StudentSkillProgress, LabResult, LabResultItem, LabSubmission
from app.models.lab import Lab, LabSkillWeight
from app.schemas.envelope import success_envelope
from datetime import datetime

router = APIRouter(prefix="/api/v1/students", tags=["Student"])

@router.get("/me/progress", response_model=dict)
def get_my_progress(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    # labs completed: count distinct lab sessions that have LabResult with passed?
    # Instead count submissions that have result passed
    sessions = db.query(LabSession).filter(LabSession.student_id == current_user.id).all()
    session_ids = [s.id for s in sessions]
    results = db.query(LabResult).filter(LabResult.session_id.in_(session_ids)).all() if session_ids else []
    labs_completed = len({r.session_id for r in results if r.passed})  # unique sessions passed - but better count labs?
    # For simplicity, labsCompleted = number of passed results
    total_labs = db.query(Lab).filter(Lab.status == "PUBLISHED").count()
    # Skills
    skills = db.query(StudentSkillProgress).filter(StudentSkillProgress.student_id == current_user.id).all()
    skill_data = [{"skillTag": s.skill_tag, "currentScore": round(s.current_score, 1), "updatedAt": s.updated_at.isoformat()} for s in skills]
    # Fill missing skills with 0
    from app.models.enums import SkillTag
    existing_tags = {s.skill_tag for s in skills}
    for tag in SkillTag:
        if tag.value not in existing_tags:
            skill_data.append({"skillTag": tag.value, "currentScore": 0, "updatedAt": None})
    # Streak: naive - days since last session? For MVP return 0 or calculate consecutive days with sessions
    streak = 0
    if sessions:
        # Count distinct dates with activity
        dates = sorted({s.started_at.date() for s in sessions}, reverse=True)
        if dates:
            streak = 1
            # Simple: if last session was today or yesterday, count 1+ ?
            # For MVP keep simple
            streak = min(len(dates), 7)
    # Recent sessions
    recent = db.query(LabSession).filter(LabSession.student_id == current_user.id).order_by(desc(LabSession.started_at)).limit(5).all()
    recent_data = []
    for s in recent:
        lab = db.query(Lab).filter(Lab.id == s.lab_id).first()
        result = db.query(LabResult).filter(LabResult.session_id == s.id).order_by(desc(LabResult.evaluated_at)).first()
        recent_data.append({
            "sessionId": s.id,
            "labId": s.lab_id,
            "labCode": lab.code if lab else None,
            "labTitle": lab.title if lab else None,
            "status": s.status,
            "startedAt": s.started_at.isoformat(),
            "totalScore": result.total_score if result else None,
            "maxScore": result.max_score if result else None,
            "passed": result.passed if result else None
        })
    data = {
        "studentId": current_user.id,
        "labsCompleted": labs_completed,
        "totalLabs": total_labs,
        "streakDays": streak,
        "skills": skill_data,
        "recentSessions": recent_data
    }
    return success_envelope(data)

@router.get("/me/lab-history", response_model=dict)
def get_history(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    sessions = db.query(LabSession).filter(LabSession.student_id == current_user.id).order_by(desc(LabSession.started_at)).all()
    data = []
    for s in sessions:
        lab = db.query(Lab).filter(Lab.id == s.lab_id).first()
        result = db.query(LabResult).filter(LabResult.session_id == s.id).order_by(desc(LabResult.evaluated_at)).first()
        data.append({
            "sessionId": s.id,
            "labId": s.lab_id,
            "labCode": lab.code if lab else None,
            "labTitle": lab.title if lab else None,
            "status": s.status,
            "startedAt": s.started_at.isoformat(),
            "expiresAt": s.expires_at.isoformat(),
            "submittedAt": s.submitted_at.isoformat() if s.submitted_at else None,
            "totalScore": result.total_score if result else None,
            "maxScore": result.max_score if result else None,
            "passed": result.passed if result else None,
            "attemptNumber": s.attempt_number
        })
    return success_envelope(data)
