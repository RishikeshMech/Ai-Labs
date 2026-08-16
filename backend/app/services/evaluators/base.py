from abc import ABC, abstractmethod
from typing import List, Optional
from app.models.lab import LabRequirement
from app.services.lab_environment.base import LabEnvironmentSnapshot, LabExecutionSummary
from pydantic import BaseModel

class RequirementEvaluationResult(BaseModel):
    passed: bool
    detail: str = ""
    evidence: Optional[dict] = None
    evaluator_type: str = "DETERMINISTIC"

class RequirementEvaluator(ABC):
    @abstractmethod
    def supports(self, requirement_type: str) -> bool:
        pass

    @abstractmethod
    def evaluate(self, requirement: LabRequirement, snapshot: LabEnvironmentSnapshot, executions: List[LabExecutionSummary]) -> RequirementEvaluationResult:
        pass
