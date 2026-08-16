from typing import List, Dict
from app.models.lab import LabRequirement
from app.services.lab_environment.base import LabEnvironmentSnapshot, LabExecutionSummary
from app.services.evaluators.base import RequirementEvaluator, RequirementEvaluationResult
from app.services.evaluators.deterministic import (
    NodeExistsEvaluator, NodeCountEvaluator, NodeConnectedEvaluator,
    ParameterConfiguredEvaluator, PromptContainsEvaluator,
    ExecutionSuccessEvaluator, ExecutionCountEvaluator,
    OutputMatchEvaluator, WorkflowStructureEvaluator,
    AiSemanticCheckEvaluator, CustomValidatorEvaluator
)

# Registry
_evaluators: List[RequirementEvaluator] = [
    NodeExistsEvaluator(),
    NodeCountEvaluator(),
    NodeConnectedEvaluator(),
    ParameterConfiguredEvaluator(),
    PromptContainsEvaluator(),
    ExecutionSuccessEvaluator(),
    ExecutionCountEvaluator(),
    OutputMatchEvaluator(),
    WorkflowStructureEvaluator(),
    AiSemanticCheckEvaluator(),
    CustomValidatorEvaluator(),
]

def get_evaluator_for(requirement_type: str) -> RequirementEvaluator:
    for ev in _evaluators:
        if ev.supports(requirement_type):
            return ev
    raise ValueError(f"No evaluator for type {requirement_type}")

def evaluate_all(requirements: List[LabRequirement], snapshot: LabEnvironmentSnapshot, executions: List[LabExecutionSummary]) -> Dict[str, RequirementEvaluationResult]:
    results = {}
    for req in requirements:
        ev = get_evaluator_for(req.type)
        result = ev.evaluate(req, snapshot, executions)
        results[req.id] = result
    return results
