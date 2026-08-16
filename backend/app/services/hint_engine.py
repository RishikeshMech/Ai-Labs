from datetime import datetime, timedelta
from typing import Optional, List
from sqlalchemy.orm import Session
from app.models.lab import LabRequirement, LabHintDefinition
from app.models.session import LabSession, LabHintRequest, LabActivityEvent
from app.core.exceptions import HintLevelLocked, HintRateLimited, RequirementNotFound, SessionNotFound
from app.core.config import settings
from sqlalchemy import desc

class HintEngineService:
    def evaluate(self, session_id: str, db: Session):
        """Auto-surface Level 1 hints after inactivity. Called on status poll.
        Returns any newly auto-triggered hint request or None."""
        session = db.query(LabSession).filter(LabSession.id == session_id).first()
        if not session or session.status not in ("ACTIVE", "WARNING", "CREATED"):
            return None
        # Check if any requirement not completed that has not yet had level 1 surfaced, and inactivity threshold passed
        # Find the lowest orderIndex unmet requirement
        # Need progress to know which are incomplete; if no progress, treat all as incomplete
        from app.services.evaluation_service import get_progress_for_session
        progress_list = get_progress_for_session(session_id, db)
        unmet = [p for p in progress_list if p.status != "COMPLETE"]
        if not unmet:
            return None
        # Sort by order_index
        # Need mapping from requirement id to order
        req_map = {p.lab_requirement_id: p for p in progress_list}
        # Also need requirement objects
        reqs = db.query(LabRequirement).filter(LabRequirement.lab_id == session.lab_id).order_by(LabRequirement.order_index).all()
        # find first unmet in order
        first_unmet = None
        for req in reqs:
            prog = req_map.get(req.id)
            if prog and prog.status != "COMPLETE":
                first_unmet = req
                break
            if not prog:  # no progress yet, consider not started
                first_unmet = req
                break
        if not first_unmet:
            return None
        # Check if level 1 already served for this requirement
        existing = db.query(LabHintRequest).filter(
            LabHintRequest.session_id == session_id,
            LabHintRequest.lab_requirement_id == first_unmet.id,
            LabHintRequest.level == 1
        ).first()
        if existing:
            return None  # already surfaced
        # Check inactivity: time since session started or last activity/hint
        # Use last activity event time or session started_at
        last_event = db.query(LabActivityEvent).filter(LabActivityEvent.session_id == session_id).order_by(desc(LabActivityEvent.occurred_at)).first()
        last_time = last_event.occurred_at if last_event else session.started_at
        elapsed = (datetime.utcnow() - last_time).total_seconds()
        threshold = settings.hint_auto_level1_after_seconds
        # Allow override per hint definition
        hint_def = db.query(LabHintDefinition).filter(
            LabHintDefinition.lab_requirement_id == first_unmet.id,
            LabHintDefinition.level == 1
        ).first()
        if hint_def and hint_def.trigger_after_seconds:
            threshold = hint_def.trigger_after_seconds
        if elapsed < threshold:
            return None
        # Auto-trigger level 1
        content = hint_def.content if hint_def else f"Hint level 1 for {first_unmet.code}: Check requirement '{first_unmet.description or first_unmet.code}'"
        hr = LabHintRequest(
            id=str(__import__("uuid").uuid4()),
            session_id=session_id,
            lab_requirement_id=first_unmet.id,
            level=1,
            content_served=content,
            requested_at=datetime.utcnow(),
            auto_triggered=True
        )
        db.add(hr)
        # Also log activity
        db.add(LabActivityEvent(session_id=session_id, type="HINT_REQUESTED", payload={"level":1, "auto": True, "requirementId": first_unmet.id}, occurred_at=datetime.utcnow()))
        db.commit()
        return hr

    def request_next_hint(self, session_id: str, requirement_id: Optional[str], db: Session) -> LabHintRequest:
        session = db.query(LabSession).filter(LabSession.id == session_id).first()
        if not session:
            raise SessionNotFound()
        if session.status not in ("ACTIVE", "WARNING", "CREATED"):
            raise HintLevelLocked(details="Session not active, cannot request hints")
        # Rate limiting: 1 per 30s
        last_hint = db.query(LabHintRequest).filter(LabHintRequest.session_id == session_id).order_by(desc(LabHintRequest.requested_at)).first()
        if last_hint:
            delta = (datetime.utcnow() - last_hint.requested_at).total_seconds()
            if delta < settings.hint_rate_limit_seconds:
                raise HintRateLimited(details=f"Wait {settings.hint_rate_limit_seconds - int(delta)} seconds")
        # Determine requirement
        if requirement_id:
            req = db.query(LabRequirement).filter(LabRequirement.id == requirement_id, LabRequirement.lab_id == session.lab_id).first()
            if not req:
                raise RequirementNotFound()
        else:
            # auto pick lowest order unmet
            from app.services.evaluation_service import get_progress_for_session
            progress_list = get_progress_for_session(session_id, db)
            req_map = {p.lab_requirement_id: p for p in progress_list}
            reqs = db.query(LabRequirement).filter(LabRequirement.lab_id == session.lab_id).order_by(LabRequirement.order_index).all()
            req = None
            for r in reqs:
                prog = req_map.get(r.id)
                if not prog or prog.status != "COMPLETE":
                    req = r
                    break
            if not req:
                # all complete, pick first
                req = reqs[0] if reqs else None
            if not req:
                raise RequirementNotFound(details="No requirements for this lab")
            requirement_id = req.id
        # Determine next level: must be sequential
        existing_levels = db.query(LabHintRequest).filter(
            LabHintRequest.session_id == session_id,
            LabHintRequest.lab_requirement_id == requirement_id
        ).order_by(LabHintRequest.level).all()
        max_level = max([h.level for h in existing_levels], default=0)
        next_level = max_level + 1
        if next_level == 1:
            # Level 1 can be either auto or requested; if auto already exists, this would be duplicate, but allow explicit request for L1 only if not auto-triggered yet
            pass
        if next_level > 4:
            raise HintLevelLocked(details="Already at max hint level (4)")
        if next_level > 1 and max_level == 0:
            # Must have level 1 first; but if they never got auto L1, they still need to request L1 before L2
            # So enforce sequential: next must be 1 if none exists
            pass
        # Check that they don't skip: if they have 1, next must be 2, etc. Already ensured.
        # Never auto-serve level 4: but explicit request is allowed
        # Get hint definition
        hint_def = db.query(LabHintDefinition).filter(
            LabHintDefinition.lab_requirement_id == requirement_id,
            LabHintDefinition.level == next_level
        ).first()
        if not hint_def:
            # Fallback generic content per level
            level_content = {
                1: f"Level 1 hint for {req.code}: Think about what component fulfills this requirement. Review the lab instructions.",
                2: f"Level 2 hint for {req.code}: Look closely at the node's configuration panel and check required fields.",
                3: f"Level 3 hint for {req.code}: Try connecting or configuring the specific node type {req.target_node_type or req.code}.",
                4: f"Level 4 hint for {req.code}: Solution: Ensure you have a {req.target_node_type} node with correct parameters: {req.parameter_path or 'required field'} set to a valid value (e.g., '{req.expected_value or 'non-empty'}'). Connect it as specified."
            }
            content = level_content.get(next_level, f"Hint level {next_level}")
        else:
            content = hint_def.content

        # Check if level >=2 requires explicit request (we are explicit, so ok), level 4 never auto but explicit ok
        hr = LabHintRequest(
            id=str(__import__("uuid").uuid4()),
            session_id=session_id,
            lab_requirement_id=requirement_id,
            level=next_level,
            content_served=content,
            requested_at=datetime.utcnow(),
            auto_triggered=False
        )
        db.add(hr)
        db.add(LabActivityEvent(session_id=session_id, type="HINT_REQUESTED", payload={"level": next_level, "requirementId": requirement_id, "auto": False}, occurred_at=datetime.utcnow()))
        db.commit()
        return hr

hint_engine = HintEngineService()
