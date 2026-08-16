import uuid as uuidlib
from datetime import datetime
from sqlalchemy import Column, String, Integer, DateTime, Text, ForeignKey, Boolean, Float, JSON, UniqueConstraint, Index, func
from sqlalchemy.orm import relationship
from app.database import Base

class LabSession(Base):
    __tablename__ = "lab_sessions"
    id = Column(String, primary_key=True, default=lambda: str(uuidlib.uuid4()))
    student_id = Column(String, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    lab_id = Column(String, ForeignKey("labs.id", ondelete="CASCADE"), nullable=False)
    status = Column(String, nullable=False, default="CREATED")
    started_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    expires_at = Column(DateTime, nullable=False)
    warning_at = Column(DateTime, nullable=True)
    submitted_at = Column(DateTime, nullable=True)
    attempt_number = Column(Integer, nullable=False, default=1)
    version = Column(Integer, nullable=False, default=1)  # optimistic locking
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    __table_args__ = (
        Index("ix_lab_sessions_student_status", "student_id", "status"),
        Index("ix_lab_sessions_expires_at", "expires_at"),
        # partial unique index enforced in application logic + DB for postgres; sqlite will enforce via check in code
    )

class LabEnvironment(Base):
    __tablename__ = "lab_environments"
    id = Column(String, primary_key=True, default=lambda: str(uuidlib.uuid4()))
    session_id = Column(String, ForeignKey("lab_sessions.id", ondelete="CASCADE"), nullable=False, unique=True)
    provider = Column(String, nullable=False)  # N8N / MOCK
    external_workflow_id = Column(String, nullable=True)
    external_user_ref = Column(String, nullable=True)
    access_url = Column(String, nullable=True)
    credential_ref = Column(String, nullable=True)
    status = Column(String, nullable=False, default="PROVISIONING")
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    destroyed_at = Column(DateTime, nullable=True)

class LabProgress(Base):
    __tablename__ = "lab_progress"
    id = Column(String, primary_key=True, default=lambda: str(uuidlib.uuid4()))
    session_id = Column(String, ForeignKey("lab_sessions.id", ondelete="CASCADE"), nullable=False)
    lab_requirement_id = Column(String, ForeignKey("lab_requirements.id", ondelete="CASCADE"), nullable=False)
    status = Column(String, nullable=False, default="NOT_STARTED")
    completed_at = Column(DateTime, nullable=True)
    last_checked_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    raw_evidence = Column(JSON, nullable=True)

    __table_args__ = (
        UniqueConstraint("session_id", "lab_requirement_id", name="uq_progress_session_req"),
        Index("ix_lab_progress_session", "session_id"),
    )

class LabActivityEvent(Base):
    __tablename__ = "lab_activity_events"
    id = Column(String, primary_key=True, default=lambda: str(uuidlib.uuid4()))
    session_id = Column(String, ForeignKey("lab_sessions.id", ondelete="CASCADE"), nullable=False)
    type = Column(String, nullable=False)
    payload = Column(JSON, nullable=True)
    occurred_at = Column(DateTime, nullable=False, default=datetime.utcnow)

    __table_args__ = (
        Index("ix_activity_session_occurred", "session_id", "occurred_at"),
    )

class LabHintRequest(Base):
    __tablename__ = "lab_hint_requests"
    id = Column(String, primary_key=True, default=lambda: str(uuidlib.uuid4()))
    session_id = Column(String, ForeignKey("lab_sessions.id", ondelete="CASCADE"), nullable=False)
    lab_requirement_id = Column(String, ForeignKey("lab_requirements.id", ondelete="CASCADE"), nullable=True)
    level = Column(Integer, nullable=False)
    content_served = Column(Text, nullable=False)
    requested_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    auto_triggered = Column(Boolean, nullable=False, default=False)

    __table_args__ = (
        Index("ix_hint_session", "session_id"),
    )

class LabExecution(Base):
    __tablename__ = "lab_executions"
    id = Column(String, primary_key=True, default=lambda: str(uuidlib.uuid4()))
    session_id = Column(String, ForeignKey("lab_sessions.id", ondelete="CASCADE"), nullable=False)
    external_execution_id = Column(String, nullable=False, unique=True)
    status = Column(String, nullable=False)  # SUCCESS / FAILED / RUNNING
    started_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    finished_at = Column(DateTime, nullable=True)
    error_summary = Column(Text, nullable=True)
    raw_snapshot = Column(JSON, nullable=True)

    __table_args__ = (
        Index("ix_exec_session_started", "session_id", "started_at"),
    )

class LabSubmission(Base):
    __tablename__ = "lab_submissions"
    id = Column(String, primary_key=True, default=lambda: str(uuidlib.uuid4()))
    session_id = Column(String, ForeignKey("lab_sessions.id", ondelete="CASCADE"), nullable=False)
    submitted_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    workflow_snapshot = Column(JSON, nullable=True)
    trigger_type = Column(String, nullable=False)  # MANUAL / AUTO_ON_EXPIRY

class LabResult(Base):
    __tablename__ = "lab_results"
    id = Column(String, primary_key=True, default=lambda: str(uuidlib.uuid4()))
    submission_id = Column(String, ForeignKey("lab_submissions.id", ondelete="CASCADE"), nullable=False, unique=True)
    session_id = Column(String, ForeignKey("lab_sessions.id", ondelete="CASCADE"), nullable=False)
    total_score = Column(Integer, nullable=False, default=0)
    max_score = Column(Integer, nullable=False, default=100)
    passed = Column(Boolean, nullable=False, default=False)
    evaluated_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    ai_quality_notes = Column(Text, nullable=True)

class LabResultItem(Base):
    __tablename__ = "lab_result_items"
    id = Column(String, primary_key=True, default=lambda: str(uuidlib.uuid4()))
    lab_result_id = Column(String, ForeignKey("lab_results.id", ondelete="CASCADE"), nullable=False)
    lab_requirement_id = Column(String, ForeignKey("lab_requirements.id", ondelete="CASCADE"), nullable=False)
    earned_points = Column(Integer, nullable=False, default=0)
    max_points = Column(Integer, nullable=False, default=0)
    passed = Column(Boolean, nullable=False, default=False)
    evaluator_type = Column(String, nullable=False, default="DETERMINISTIC")
    detail = Column(Text, nullable=True)

    __table_args__ = (
        Index("ix_result_items_result", "lab_result_id"),
    )

class StudentSkillProgress(Base):
    __tablename__ = "student_skill_progress"
    id = Column(String, primary_key=True, default=lambda: str(uuidlib.uuid4()))
    student_id = Column(String, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    skill_tag = Column(String, nullable=False)
    current_score = Column(Float, nullable=False, default=0.0)
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)

    __table_args__ = (
        UniqueConstraint("student_id", "skill_tag", name="uq_student_skill"),
        Index("ix_skill_progress_student", "student_id"),
    )

class AiUsageLog(Base):
    __tablename__ = "ai_usage_logs"
    id = Column(String, primary_key=True, default=lambda: str(uuidlib.uuid4()))
    session_id = Column(String, ForeignKey("lab_sessions.id", ondelete="SET NULL"), nullable=True)
    provider = Column(String, nullable=False, default="openai")
    model = Column(String, nullable=False)
    prompt_tokens = Column(Integer, nullable=False, default=0)
    completion_tokens = Column(Integer, nullable=False, default=0)
    total_tokens = Column(Integer, nullable=False, default=0)
    cost_estimate_usd = Column(Float, nullable=False, default=0.0)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    success = Column(Boolean, nullable=False, default=True)
    error_message = Column(Text, nullable=True)

    __table_args__ = (
        Index("ix_ai_usage_session", "session_id"),
        Index("ix_ai_usage_created", "created_at"),
    )
