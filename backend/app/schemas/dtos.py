from pydantic import BaseModel, Field
from typing import Optional, List, Any, Dict
from datetime import datetime
from enum import Enum

# Lab DTOs
class LabRequirementDto(BaseModel):
    id: str
    code: str
    type: str
    targetNodeType: Optional[str] = None
    sourceNodeType: Optional[str] = None
    parameterPath: Optional[str] = None
    expectedValue: Optional[str] = None
    expectedPattern: Optional[str] = None
    weight: int
    orderIndex: int
    description: Optional[str] = None

class LabDto(BaseModel):
    id: str
    code: str
    title: str
    objective: str
    description: Optional[str] = None
    instructions: Optional[str] = None
    prerequisites: Optional[str] = None
    difficulty: str
    durationMinutes: int
    lessonId: Optional[str] = None
    status: str
    maxHintLevel: int
    requirements: List[LabRequirementDto] = []
    skillWeights: Dict[str, int] = {}

class CreateLabImportDto(BaseModel):
    code: str
    title: str
    objective: str
    description: Optional[str] = None
    instructions: Optional[str] = None
    prerequisites: Optional[str] = None
    difficulty: str = "BEGINNER"
    durationMinutes: int = 40
    lessonId: Optional[str] = None
    starterWorkflowTemplateKey: Optional[str] = None
    status: str = "PUBLISHED"
    maxHintLevel: int = 4
    requirements: List[Dict[str, Any]] = []
    skillWeights: Optional[Dict[str, int]] = None
    hints: Optional[List[Dict[str, Any]]] = None  # hint catalog

class LabSessionDto(BaseModel):
    id: str
    studentId: str
    labId: str
    status: str
    startedAt: datetime
    expiresAt: datetime
    warningAt: Optional[datetime] = None
    submittedAt: Optional[datetime] = None
    attemptNumber: int
    remainingSeconds: Optional[int] = None
    accessUrl: Optional[str] = None
    provider: Optional[str] = None

class SessionStatusDto(BaseModel):
    sessionId: str
    status: str
    remainingSeconds: int
    progressPercent: int
    warningAt: Optional[datetime] = None
    expiresAt: datetime

class ProgressItemDto(BaseModel):
    requirementId: str
    code: str
    type: str
    description: Optional[str] = None
    weight: int
    orderIndex: int
    status: str
    completedAt: Optional[datetime] = None
    evidence: Optional[Any] = None

class HintDefinitionDto(BaseModel):
    id: str
    requirementId: Optional[str] = None
    level: int
    content: str
    triggerAfterSeconds: Optional[int] = None

class HintRequestDto(BaseModel):
    id: str
    sessionId: str
    requirementId: Optional[str] = None
    level: int
    contentServed: str
    requestedAt: datetime
    autoTriggered: bool

class LabResultItemDto(BaseModel):
    requirementId: str
    code: Optional[str] = None
    earnedPoints: int
    maxPoints: int
    passed: bool
    evaluatorType: str
    detail: Optional[str] = None

class LabResultDto(BaseModel):
    id: str
    submissionId: str
    sessionId: str
    totalScore: int
    maxScore: int
    passed: bool
    evaluatedAt: datetime
    aiQualityNotes: Optional[str] = None
    items: List[LabResultItemDto] = []

class StudentProgressDto(BaseModel):
    studentId: str
    labsCompleted: int
    totalLabs: int
    streakDays: int = 0
    skills: List[Dict[str, Any]] = []
    recentSessions: List[Dict[str, Any]] = []

class InstructorSessionDto(BaseModel):
    sessionId: str
    studentId: str
    studentName: Optional[str] = None
    studentEmail: Optional[str] = None
    labId: str
    labCode: Optional[str] = None
    status: str
    startedAt: datetime
    expiresAt: datetime
    remainingSeconds: int
    progressPercent: int
    hintsUsed: int
    executions: int
    lastActivityAt: Optional[datetime] = None

class AnalyticsDto(BaseModel):
    labId: str
    activeSessions: int
    totalAttempts: int
    avgScore: Optional[float] = None
    completionRate: Optional[float] = None
    requirementPassRates: List[Dict[str, Any]] = []

class ChatCompletionRequestDto(BaseModel):
    model: str
    messages: List[Dict[str, str]]
    max_tokens: Optional[int] = None
    temperature: Optional[float] = None
    stream: Optional[bool] = False

class SimulateRequestDto(BaseModel):
    action: str  # add_node, remove_node, connect, execution, set_param, etc
    nodeType: Optional[str] = None
    nodeId: Optional[str] = None
    nodeName: Optional[str] = None
    parameters: Optional[Dict[str, Any]] = None
    sourceNodeId: Optional[str] = None
    targetNodeId: Optional[str] = None
    executionStatus: Optional[str] = None  # SUCCESS/FAILED
    payload: Optional[Dict[str, Any]] = None
