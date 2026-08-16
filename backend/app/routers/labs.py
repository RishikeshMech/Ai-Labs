from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import List
from app.database import get_db
from app.core.security import get_current_user, get_current_student
from app.core.exceptions import LabNotFound
from app.models.lab import Lab, LabRequirement, LabSkillWeight
from app.models.user import User
from app.schemas.dtos import LabDto, LabRequirementDto

router = APIRouter(prefix="/api/v1/labs", tags=["Labs"])

def to_lab_dto(lab: Lab, db: Session) -> LabDto:
    reqs = db.query(LabRequirement).filter(LabRequirement.lab_id == lab.id).order_by(LabRequirement.order_index).all()
    weights = db.query(LabSkillWeight).filter(LabSkillWeight.lab_id == lab.id).all()
    return LabDto(
        id=lab.id,
        code=lab.code,
        title=lab.title,
        objective=lab.objective,
        description=lab.description,
        instructions=lab.instructions,
        prerequisites=lab.prerequisites,
        difficulty=lab.difficulty,
        durationMinutes=lab.duration_minutes,
        lessonId=lab.lesson_id,
        status=lab.status,
        maxHintLevel=lab.max_hint_level,
        requirements=[
            LabRequirementDto(
                id=r.id,
                code=r.code,
                type=r.type,
                targetNodeType=r.target_node_type,
                sourceNodeType=r.source_node_type,
                parameterPath=r.parameter_path,
                expectedValue=r.expected_value,
                expectedPattern=r.expected_pattern,
                weight=r.weight,
                orderIndex=r.order_index,
                description=r.description
            ) for r in reqs
        ],
        skillWeights={w.skill_tag: w.weight for w in weights}
    )

@router.get("", response_model=dict)
def list_labs(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    labs = db.query(Lab).filter(Lab.status == "PUBLISHED").all()
    data = [to_lab_dto(l, db) for l in labs]
    from app.schemas.envelope import success_envelope
    return success_envelope(data)

@router.get("/{lab_id}", response_model=dict)
def get_lab(lab_id: str, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    lab = db.query(Lab).filter(Lab.id == lab_id).first()
    if not lab:
        # also try by code
        lab = db.query(Lab).filter(Lab.code == lab_id).first()
    if not lab:
        raise LabNotFound()
    from app.schemas.envelope import success_envelope
    return success_envelope(to_lab_dto(lab, db))

@router.post("/{lab_id}/sessions", response_model=dict)
def start_session(lab_id: str, db: Session = Depends(get_db), current_user: User = Depends(get_current_student)):
    # lab_id may be code or uuid
    lab = db.query(Lab).filter(Lab.id == lab_id).first()
    if not lab:
        lab = db.query(Lab).filter(Lab.code == lab_id).first()
    if not lab:
        raise LabNotFound()
    from app.services.lab_session_service import start_lab_session
    session = start_lab_session(current_user, lab.id, db)
    from app.schemas.envelope import success_envelope
    # Return session dto
    from app.models.session import LabEnvironment
    env = db.query(LabEnvironment).filter(LabEnvironment.session_id == session.id).first()
    return success_envelope({
        "id": session.id,
        "studentId": session.student_id,
        "labId": session.lab_id,
        "status": session.status,
        "startedAt": session.started_at.isoformat(),
        "expiresAt": session.expires_at.isoformat(),
        "warningAt": session.warning_at.isoformat() if session.warning_at else None,
        "attemptNumber": session.attempt_number,
        "accessUrl": env.access_url if env else None,
        "provider": env.provider if env else None
    })
