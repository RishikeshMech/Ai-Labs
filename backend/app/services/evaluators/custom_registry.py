from typing import Dict, Optional
from app.services.evaluators.base import RequirementEvaluator

_custom_validators: Dict[str, RequirementEvaluator] = {}

def register_custom_validator(name: str, validator: RequirementEvaluator):
    _custom_validators[name] = validator

def get_custom_validator(name: str) -> Optional[RequirementEvaluator]:
    return _custom_validators.get(name)

# Example custom validator interface expected:
# class MyValidator(RequirementEvaluator):
#     def supports(...): return True
#     def evaluate(...): ...
# Then register: register_custom_validator("myBean", MyValidator())
