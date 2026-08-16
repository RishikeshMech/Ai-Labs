from datetime import datetime
from typing import List, Dict, Tuple
from sqlalchemy.orm import Session
from app.models.lab import Lab, LabRequirement
from app.models.session import LabSession, LabProgress, LabResult, LabResultItem, LabSubmission, StudentSkillProgress
from app.models.lab import LabSkillWeight
from app.services.lab_environment.base import LabEnvironmentSnapshot, LabExecutionSummary
from app.services.evaluators.registry import evaluate_all
from app.core.exceptions import SessionAlreadyFinalized

def get_progress_for_session(session_id: str, db: Session) -> List[LabProgress]:
    return db.query(LabProgress).filter(LabProgress.session_id == session_id).all()

def refresh_progress(session: LabSession, snapshot: LabEnvironmentSnapshot, executions: List[LabExecutionSummary], db: Session):
    lab = db.query(Lab).filter(Lab.id == session.lab_id).first()
    if not lab:
        return
    requirements = db.query(LabRequirement).filter(LabRequirement.lab_id == lab.id).order_by(LabRequirement.order_index).all()
    results = evaluate_all(requirements, snapshot, executions)
    now = datetime.utcnow()
    for req in requirements:
        result = results[req.id]
        prog = db.query(LabProgress).filter(LabProgress.session_id == session.id, LabProgress.lab_requirement_id == req.id).first()
        if not prog:
            prog = LabProgress(
                id=str(__import__("uuid").uuid4()),
                session_id=session.id,
                lab_requirement_id=req.id,
                status="NOT_STARTED",
                last_checked_at=now
            )
            db.add(prog)
        # Update status
        if result.passed:
            prog.status = "COMPLETE"
            if not prog.completed_at:
                prog.completed_at = now
        else:
            # If previously complete but now failed? Should revert? Keep in_progress if ever had progress?
            # Simple: if not complete, mark in_progress if there's at least one node?
            if prog.status == "COMPLETE" and not result.passed:
                prog.status = "IN_PROGRESS"  # re-evaluate as not complete now (if workflow changed)
                prog.completed_at = None
            elif len(snapshot.nodes) > 0:
                prog.status = "IN_PROGRESS"
            else:
                prog.status = "NOT_STARTED"
        prog.last_checked_at = now
        prog.raw_evidence = {"detail": result.detail, "passed": result.passed, "evidence": result.evidence}
        # If requirement completed, log activity (once)
        if prog.status == "COMPLETE" and prog.completed_at == now:
            from app.models.session import LabActivityEvent
            db.add(LabActivityEvent(session_id=session.id, type="REQUIREMENT_COMPLETED", payload={"requirementId": req.id, "code": req.code}, occurred_at=now))
    db.commit()
    return results

def evaluate_and_score(session: LabSession, snapshot: LabEnvironmentSnapshot, executions: List[LabExecutionSummary], db: Session, trigger_type: str = "MANUAL"):
    """Create submission, evaluate, create results, update skill progress."""
    if session.status in ("EXPIRED", "SUBMITTED"):
        # Check if already has submission?
        existing = db.query(LabSubmission).filter(LabSubmission.session_id == session.id).first()
        if existing:
            raise SessionAlreadyFinalized(details="Session already has submission")
    lab = db.query(Lab).filter(Lab.id == session.lab_id).first()
    requirements = db.query(LabRequirement).filter(LabRequirement.lab_id == lab.id).all()
    max_score = sum(r.weight for r in requirements)
    results = evaluate_all(requirements, snapshot, executions)
    total = 0
    # Create submission if not exists for this finalize
    # For manual submit, we create new submission; for auto expiry, also create
    import uuid, json
    workflow_snapshot = {
        "nodes": [{"id": n.id, "type": n.type, "name": n.name, "parameters": n.parameters} for n in snapshot.nodes],
        "connections": [{"source": c.source_node_id, "target": c.target_node_id} for c in snapshot.connections],
        "workflow_json": snapshot.workflow_json,
        "executions": [{"id": e.external_execution_id, "status": e.status} for e in executions]
    }
    submission = LabSubmission(
        id=str(uuid.uuid4()),
        session_id=session.id,
        submitted_at=datetime.utcnow(),
        workflow_snapshot=workflow_snapshot,
        trigger_type=trigger_type
    )
    db.add(submission)
    db.flush()  # get id
    # Create LabResult
    passed_all = all(r.passed for r in results.values())
    # For MVP, pass threshold 60%
    # But spec says passed boolean; we set true if total >= 60%? Let's compute
    # Total is sum weights of passed requirements
    lab_result = LabResult(
        id=str(uuid.uuid4()),
        submission_id=submission.id,
        session_id=session.id,
        total_score=0,  # fill after
        max_score=max_score,
        passed=False,
        evaluated_at=datetime.utcnow()
    )
    db.add(lab_result)
    db.flush()
    items = []
    for req in requirements:
        res = results[req.id]
        earned = req.weight if res.passed else 0
        total += earned
        item = LabResultItem(
            id=str(uuid.uuid4()),
            lab_result_id=lab_result.id,
            lab_requirement_id=req.id,
            earned_points=earned,
            max_points=req.weight,
            passed=res.passed,
            evaluator_type=res.evaluator_type,
            detail=res.detail
        )
        db.add(item)
        items.append(item)
    lab_result.total_score = total
    # Decide passed: >=60% or all? Use 60% threshold
    lab_result.passed = (total / max_score >= 0.6) if max_score > 0 else False
    # Update skill progress
    update_skill_progress(session.student_id, lab, total, max_score, db)
    db.commit()
    return lab_result, items, submission

def update_skill_progress(student_id: str, lab: Lab, total: int, max_score: int, db: Session):
    # Fetch skill weights
    weights = db.query(LabSkillWeight).filter(LabSkillWeight.lab_id == lab.id).all()
    if not weights:
        return
    score_ratio = total / max_score if max_score else 0
    for sw in weights:
        prog = db.query(StudentSkillProgress).filter(StudentSkillProgress.student_id == student_id, StudentSkillProgress.skill_tag == sw.skill_tag).first()
        if not prog:
            prog = StudentSkillProgress(
                id=str(__import__("uuid").uuid4()),
                student_id=student_id,
                skill_tag=sw.skill_tag,
                current_score=0.0,
                updated_at=datetime.utcnow()
            )
            db.add(prog)
        # Rolling update: weighted average or incremental
        # Simple: new_score = old * 0.7 + (score_ratio*100 * weight_factor) *0.3 ?
        # For MVP: just move towards score_ratio*100 with damping
        # weight_factor normalized? Just use score_ratio*100 as target, with smoothing
        target = score_ratio * 100
        # If first time, set directly to target weighted?
        if prog.current_score == 0:
            prog.current_score = target * (sw.weight / 10.0 if sw.weight else 1.0)  # weight scaling? Keep 0-100
            prog.current_score = min(100, max(0, prog.current_score))
        else:
            # Exponential moving average
            prog.current_score = prog.current_score * 0.6 + target * 0.4
        prog.updated_at = datetime.utcnow()
    db.commit()

def calculate_progress_percent(session_id: str, db: Session) -> int:
    progress = db.query(LabProgress).filter(LabProgress.session_id == session_id).all()
    if not progress:
        return 0
    complete = sum(1 for p in progress if p.status == "COMPLETE")
    return int((complete / len(progress)) * 100) if progress else 0
