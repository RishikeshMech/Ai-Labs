from fastapi import APIRouter, Depends, Body
from sqlalchemy.orm import Session
import uuid
from app.database import get_db
from app.core.security import require_role
from app.models.user import User
from app.models.lab import Lab, LabRequirement, LabHintDefinition, LabSkillWeight
from app.schemas.envelope import success_envelope
from app.core.exceptions import ValidationFailed

router = APIRouter(prefix="/api/v1/admin", tags=["Admin"])

@router.post("/labs/import", response_model=dict)
def import_lab(payload: dict = Body(...), db: Session = Depends(get_db), current_user: User = Depends(require_role(["ADMIN"]))):
    # payload is full lab definition JSON per D11
    code = payload.get("code")
    if not code:
        raise ValidationFailed(message="code is required", details="Lab code missing")
    # Check if exists: update or create
    lab = db.query(Lab).filter(Lab.code == code).first()
    is_update = lab is not None
    if not lab:
        lab = Lab(id=str(uuid.uuid4()), code=code)
        db.add(lab)
    # Update fields
    lab.title = payload.get("title", lab.title or code)
    lab.objective = payload.get("objective", lab.objective or "")
    lab.description = payload.get("description", lab.description)
    lab.instructions = payload.get("instructions", lab.instructions)
    lab.prerequisites = payload.get("prerequisites", lab.prerequisites)
    lab.difficulty = payload.get("difficulty", lab.difficulty or "BEGINNER")
    lab.duration_minutes = payload.get("durationMinutes", payload.get("duration_minutes", lab.duration_minutes or 40))
    lab.lesson_id = payload.get("lessonId", lab.lesson_id)
    lab.starter_workflow_template_key = payload.get("starterWorkflowTemplateKey", lab.starter_workflow_template_key)
    lab.status = payload.get("status", lab.status or "PUBLISHED")
    lab.max_hint_level = payload.get("maxHintLevel", lab.max_hint_level or 4)
    db.flush()

    # Requirements: replace all
    if "requirements" in payload:
        # Delete existing
        for existing in db.query(LabRequirement).filter(LabRequirement.lab_id == lab.id).all():
            # hints cascade
            db.delete(existing)
        db.flush()
        for idx, req in enumerate(payload.get("requirements", [])):
            r = LabRequirement(
                id=str(uuid.uuid4()),
                lab_id=lab.id,
                code=req.get("code", f"REQ-{idx+1}"),
                type=req.get("type"),
                target_node_type=req.get("targetNodeType", req.get("target_node_type")),
                source_node_type=req.get("sourceNodeType", req.get("source_node_type")),
                parameter_path=req.get("parameterPath", req.get("parameter_path")),
                expected_value=req.get("expectedValue", req.get("expected_value", req.get("expectedPattern"))),
                expected_pattern=req.get("expectedPattern", req.get("expected_pattern")),
                weight=req.get("weight", 10),
                order_index=req.get("orderIndex", req.get("order_index", idx+1)),
                description=req.get("description", ""),
                validator_bean_name=req.get("validatorBeanName", req.get("validator_bean_name"))
            )
            if not r.type:
                raise ValidationFailed(message="Requirement type missing", details=req)
            db.add(r)
        db.flush()

        # Hints: payload may contain hints separate or embedded per requirement
        # Support hints at top level: hints: [{ requirementCode, level, content, triggerAfterSeconds }]
        hints_payload = payload.get("hints", [])
        # Also support requirements with nested hints
        for req_raw in payload.get("requirements", []):
            if "hints" in req_raw:
                for h in req_raw["hints"]:
                    h["requirementCode"] = req_raw.get("code")
                    hints_payload.append(h)
        for h in hints_payload:
            req_code = h.get("requirementCode", h.get("requirement_code"))
            # Find requirement id
            req = None
            if req_code:
                req = db.query(LabRequirement).filter(LabRequirement.lab_id == lab.id, LabRequirement.code == req_code).first()
            else:
                req_id = h.get("requirementId", h.get("labRequirementId"))
                if req_id:
                    req = db.query(LabRequirement).filter(LabRequirement.id == req_id).first()
            # If no requirement specified, it's a whole-lab hint ( nullable)
            hd = LabHintDefinition(
                id=str(uuid.uuid4()),
                lab_requirement_id=req.id if req else None,
                level=h.get("level"),
                content=h.get("content"),
                trigger_after_seconds=h.get("triggerAfterSeconds", h.get("trigger_after_seconds"))
            )
            db.add(hd)

    # Skill weights
    if "skillWeights" in payload and payload["skillWeights"]:
        # Clear existing
        for sw in db.query(LabSkillWeight).filter(LabSkillWeight.lab_id == lab.id).all():
            db.delete(sw)
        db.flush()
        for tag, weight in payload["skillWeights"].items():
            db.add(LabSkillWeight(lab_id=lab.id, skill_tag=tag, weight=weight))

    db.commit()
    # Return lab dto
    from app.routers.labs import to_lab_dto
    return success_envelope(to_lab_dto(lab, db))

@router.get("/labs", response_model=dict)
def list_labs_admin(db: Session = Depends(get_db), current_user: User = Depends(require_role(["ADMIN"]))):
    labs = db.query(Lab).all()
    from app.routers.labs import to_lab_dto
    return success_envelope([to_lab_dto(l, db) for l in labs])
