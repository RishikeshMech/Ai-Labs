import uuid as uuidlib
from datetime import datetime
from sqlalchemy import Column, String, Integer, DateTime, Text, ForeignKey, Enum as SAEnum, UniqueConstraint, Index, Float
from sqlalchemy.orm import relationship
from app.database import Base
from app.models.enums import Difficulty, LabStatus, RequirementType, SkillTag

class Lab(Base):
    __tablename__ = "labs"
    id = Column(String, primary_key=True, default=lambda: str(uuidlib.uuid4()))
    code = Column(String, nullable=False, unique=True)  # e.g. LAB-001
    title = Column(String, nullable=False)
    objective = Column(Text, nullable=False)
    description = Column(Text, nullable=True)
    instructions = Column(Text, nullable=True)
    prerequisites = Column(Text, nullable=True)
    difficulty = Column(String, nullable=False, default=Difficulty.BEGINNER.value)
    duration_minutes = Column(Integer, nullable=False, default=40)
    lesson_id = Column(String, nullable=True)  # FK to LMS Lesson (stub)
    starter_workflow_template_key = Column(String, nullable=True)
    status = Column(String, nullable=False, default=LabStatus.PUBLISHED.value)
    max_hint_level = Column(Integer, nullable=False, default=4)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    requirements = relationship("LabRequirement", back_populates="lab", cascade="all, delete-orphan", order_by="LabRequirement.order_index")
    skill_weights = relationship("LabSkillWeight", back_populates="lab", cascade="all, delete-orphan")
    hint_definitions = relationship("LabHintDefinition", secondary="lab_requirements", viewonly=True)  # not direct

class LabRequirement(Base):
    __tablename__ = "lab_requirements"
    id = Column(String, primary_key=True, default=lambda: str(uuidlib.uuid4()))
    lab_id = Column(String, ForeignKey("labs.id", ondelete="CASCADE"), nullable=False)
    code = Column(String, nullable=False)
    type = Column(String, nullable=False)  # RequirementType
    target_node_type = Column(String, nullable=True)
    source_node_type = Column(String, nullable=True)
    parameter_path = Column(String, nullable=True)
    expected_value = Column(Text, nullable=True)
    expected_pattern = Column(Text, nullable=True)
    weight = Column(Integer, nullable=False, default=10)
    order_index = Column(Integer, nullable=False, default=0)
    description = Column(Text, nullable=True)
    validator_bean_name = Column(String, nullable=True)

    lab = relationship("Lab", back_populates="requirements")
    hint_definitions = relationship("LabHintDefinition", back_populates="requirement", cascade="all, delete-orphan")

    __table_args__ = (
        Index("ix_lab_requirements_lab_order", "lab_id", "order_index"),
        UniqueConstraint("lab_id", "code", name="uq_lab_req_lab_code"),
    )

class LabHintDefinition(Base):
    __tablename__ = "lab_hint_definitions"
    id = Column(String, primary_key=True, default=lambda: str(uuidlib.uuid4()))
    lab_requirement_id = Column(String, ForeignKey("lab_requirements.id", ondelete="CASCADE"), nullable=True)
    level = Column(Integer, nullable=False)  # 1-4
    content = Column(Text, nullable=False)
    trigger_after_seconds = Column(Integer, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    requirement = relationship("LabRequirement", back_populates="hint_definitions")

class LabSkillWeight(Base):
    __tablename__ = "lab_skill_weights"
    lab_id = Column(String, ForeignKey("labs.id", ondelete="CASCADE"), primary_key=True)
    skill_tag = Column(String, primary_key=True)  # SkillTag
    weight = Column(Integer, nullable=False, default=1)

    lab = relationship("Lab", back_populates="skill_weights")
