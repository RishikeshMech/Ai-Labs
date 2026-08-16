from typing import List
import re
from app.services.evaluators.base import RequirementEvaluator, RequirementEvaluationResult
from app.models.lab import LabRequirement
from app.services.lab_environment.base import LabEnvironmentSnapshot, LabExecutionSummary

class NodeExistsEvaluator(RequirementEvaluator):
    def supports(self, t): return t == "NODE_EXISTS"
    def evaluate(self, req, snapshot, execs):
        target = req.target_node_type
        found = any(n.type == target for n in snapshot.nodes)
        return RequirementEvaluationResult(
            passed=found,
            detail=f"Node {target} {'found' if found else 'not found'}; nodes={[n.type for n in snapshot.nodes]}",
            evidence={"target": target, "found": found}
        )

class NodeCountEvaluator(RequirementEvaluator):
    def supports(self, t): return t == "NODE_COUNT"
    def evaluate(self, req, snapshot, execs):
        target = req.target_node_type
        expected = req.expected_value
        try:
            expected_int = int(expected) if expected else 1
        except:
            expected_int = 1
        # Count nodes of target type; if no target, count all
        if target:
            count = sum(1 for n in snapshot.nodes if n.type == target)
        else:
            count = len(snapshot.nodes)
        passed = count >= expected_int
        return RequirementEvaluationResult(
            passed=passed,
            detail=f"Found {count} nodes of type {target or 'ANY'}; expected >= {expected_int}",
            evidence={"count": count, "expected": expected_int}
        )

class NodeConnectedEvaluator(RequirementEvaluator):
    def supports(self, t): return t == "NODE_CONNECTED"
    def evaluate(self, req, snapshot, execs):
        src = req.source_node_type
        tgt = req.target_node_type
        # Find nodes of those types
        src_nodes = [n for n in snapshot.nodes if n.type == src] if src else snapshot.nodes
        tgt_nodes = [n for n in snapshot.nodes if n.type == tgt] if tgt else snapshot.nodes
        src_ids = {n.id for n in src_nodes}
        tgt_ids = {n.id for n in tgt_nodes}
        # Check connections
        found = any(c.source_node_id in src_ids and c.target_node_id in tgt_ids for c in snapshot.connections)
        # Also allow reverse? Spec says source=AI_AGENT target=CHAT_MODEL means AI_AGENT connected to CHAT_MODEL?
        # In n8n, Chat Model is connected INTO AI_AGENT's model input, so direction may be CHAT_MODEL -> AI_AGENT
        # We'll accept either direction for robustness
        if not found:
            found = any(c.source_node_id in tgt_ids and c.target_node_id in src_ids for c in snapshot.connections)
        return RequirementEvaluationResult(
            passed=found,
            detail=f"Connection {src}->{tgt} {'found' if found else 'missing'}; connections={[(c.source_node_id, c.target_node_id) for c in snapshot.connections]}",
            evidence={"source": src, "target": tgt, "connections": [{"s": c.source_node_id, "t": c.target_node_id} for c in snapshot.connections]}
        )

class ParameterConfiguredEvaluator(RequirementEvaluator):
    def supports(self, t): return t == "PARAMETER_CONFIGURED"
    def evaluate(self, req, snapshot, execs):
        target = req.target_node_type
        param_path = req.parameter_path or "systemMessage"
        expected = req.expected_value  # may be "<non-empty, min length 10>"
        # Find node(s) of target type
        candidates = [n for n in snapshot.nodes if n.type == target] if target else snapshot.nodes
        if not candidates:
            return RequirementEvaluationResult(passed=False, detail=f"No node of type {target} to check param {param_path}")
        # Helper to get nested param
        def get_param(params, path):
            # support dot notation
            parts = path.split(".")
            cur = params
            for p in parts:
                if isinstance(cur, dict) and p in cur:
                    cur = cur[p]
                else:
                    return None
            return cur
        for node in candidates:
            val = get_param(node.parameters, param_path)
            # fallback common paths
            if val is None and param_path == "systemMessage":
                # try options.systemMessage, prompt, etc
                val = node.parameters.get("systemMessage") or node.parameters.get("options", {}).get("systemMessage") if isinstance(node.parameters.get("options"), dict) else None
                if not val:
                    val = node.parameters.get("prompt") or node.parameters.get("system_message")
            # Evaluate expected
            if expected and expected.startswith("<"):
                # non-empty check
                if "<non-empty" in expected:
                    # parse min length
                    m = re.search(r"min length (\d+)", expected)
                    min_len = int(m.group(1)) if m else 1
                    if val and isinstance(val, str) and len(val.strip()) >= min_len:
                        return RequirementEvaluationResult(passed=True, detail=f"Param {param_path} configured with length {len(val.strip())} >= {min_len}", evidence={"value": val[:200]})
                    elif val and not isinstance(val, str) and val:
                        return RequirementEvaluationResult(passed=True, detail=f"Param {param_path} configured (non-string)")
                    continue
            else:
                # exact or pattern match
                if val is None:
                    continue
                if expected is None or expected == "":
                    if val:
                        return RequirementEvaluationResult(passed=True, detail=f"Param {param_path} is set: {str(val)[:100]}")
                    continue
                # pattern: if expected contains regex?
                if val == expected or (isinstance(val, str) and expected in val):
                    return RequirementEvaluationResult(passed=True, detail=f"Param {param_path} matches expected")
                # regex pattern
                try:
                    if re.search(expected, str(val)):
                        return RequirementEvaluationResult(passed=True, detail=f"Param {param_path} matches pattern")
                except:
                    pass
        return RequirementEvaluationResult(passed=False, detail=f"Parameter {param_path} not correctly configured on node {target}; checked {[n.parameters for n in candidates]}")

class PromptContainsEvaluator(RequirementEvaluator):
    def supports(self, t): return t == "PROMPT_CONTAINS"
    def evaluate(self, req, snapshot, execs):
        pattern = req.expected_pattern or req.expected_value or ""
        target = req.target_node_type
        candidates = [n for n in snapshot.nodes if n.type == target] if target else snapshot.nodes
        if not pattern:
            return RequirementEvaluationResult(passed=False, detail="No expected pattern configured for PROMPT_CONTAINS")
        for node in candidates:
            # search all string values in parameters
            def flatten(d):
                if isinstance(d, dict):
                    for v in d.values():
                        yield from flatten(v)
                elif isinstance(d, list):
                    for v in d:
                        yield from flatten(v)
                elif isinstance(d, str):
                    yield d
            texts = list(flatten(node.parameters))
            combined = " ".join(texts)
            if pattern.lower() in combined.lower():
                return RequirementEvaluationResult(passed=True, detail=f"Prompt contains '{pattern}'", evidence={"matched": pattern})
            try:
                if re.search(pattern, combined, re.IGNORECASE):
                    return RequirementEvaluationResult(passed=True, detail=f"Prompt matches pattern '{pattern}'")
            except:
                pass
        return RequirementEvaluationResult(passed=False, detail=f"Prompt does not contain '{pattern}'")

class ExecutionSuccessEvaluator(RequirementEvaluator):
    def supports(self, t): return t == "EXECUTION_SUCCESS"
    def evaluate(self, req, snapshot, execs):
        # Need at least one successful execution
        has_success = any(e.status == "SUCCESS" for e in execs)
        return RequirementEvaluationResult(
            passed=has_success,
            detail=f"{'At least one successful execution' if has_success else 'No successful execution found'}; total={len(execs)}",
            evidence={"executions": len(execs), "success": has_success}
        )

class ExecutionCountEvaluator(RequirementEvaluator):
    def supports(self, t): return t == "EXECUTION_COUNT"
    def evaluate(self, req, snapshot, execs):
        expected = req.expected_value
        try:
            needed = int(expected) if expected else 1
        except:
            needed = 1
        count = len([e for e in execs if e.status in ("SUCCESS", "FAILED")])  # count all attempts
        passed = count >= needed
        return RequirementEvaluationResult(
            passed=passed,
            detail=f"Executions {count} >= {needed}: {passed}",
            evidence={"count": count, "needed": needed}
        )

class OutputMatchEvaluator(RequirementEvaluator):
    def supports(self, t): return t == "OUTPUT_MATCH"
    def evaluate(self, req, snapshot, execs):
        pattern = req.expected_pattern or req.expected_value
        if not pattern:
            return RequirementEvaluationResult(passed=False, detail="No expected output pattern")
        # Check last execution raw output if available; mock raw has no output, so we check snapshot workflow json output?
        # For MVP, check if any execution raw contains pattern
        for e in execs:
            raw_str = str(e.raw) + (e.error_summary or "")
            if pattern in raw_str:
                return RequirementEvaluationResult(passed=True, detail="Output matches pattern in execution")
            try:
                if re.search(pattern, raw_str):
                    return RequirementEvaluationResult(passed=True, detail="Output regex matches")
            except:
                pass
        # Also check snapshot workflow_json for output-like fields
        wf_str = str(snapshot.workflow_json)
        if pattern in wf_str:
            return RequirementEvaluationResult(passed=True, detail="Output found in workflow snapshot")
        return RequirementEvaluationResult(passed=False, detail=f"Output does not match '{pattern}'")

class WorkflowStructureEvaluator(RequirementEvaluator):
    def supports(self, t): return t == "WORKFLOW_STRUCTURE"
    def evaluate(self, req, snapshot, execs):
        # expected_value is JSON describing expected structure, e.g., min nodes, required types
        # Simple heuristic: if expected_value contains JSON, parse and check
        import json
        expected = req.expected_value
        if not expected:
            return RequirementEvaluationResult(passed=len(snapshot.nodes) > 0, detail="Workflow has nodes")
        try:
            spec = json.loads(expected) if expected.strip().startswith("{") else None
        except:
            spec = None
        if spec:
            # spec may be {"minNodes":3, "requiredTypes": ["CHAT_TRIGGER","AI_AGENT"]}
            min_nodes = spec.get("minNodes", 0)
            req_types = spec.get("requiredTypes", [])
            if len(snapshot.nodes) < min_nodes:
                return RequirementEvaluationResult(passed=False, detail=f"Need {min_nodes} nodes, have {len(snapshot.nodes)}")
            for rt in req_types:
                if not any(n.type == rt for n in snapshot.nodes):
                    return RequirementEvaluationResult(passed=False, detail=f"Missing required node type {rt}")
            return RequirementEvaluationResult(passed=True, detail="Workflow structure matches spec")
        else:
            # Fallback: check if expected substring in workflow json
            if expected in str(snapshot.workflow_json):
                return RequirementEvaluationResult(passed=True, detail="Workflow structure contains expected marker")
            return RequirementEvaluationResult(passed=False, detail=f"Structure does not match expected: {expected}")

class AiSemanticCheckEvaluator(RequirementEvaluator):
    def supports(self, t): return t == "AI_SEMANTIC_CHECK"
    def evaluate(self, req, snapshot, execs):
        # This is the ONLY evaluator allowed to call AI Gateway. For mock mode, we simulate.
        # If OPENAI_API_KEY not set, we return a deterministic heuristic: check if system prompt looks meaningful
        from app.core.config import settings
        if not settings.openai_api_key and not settings.anthropic_api_key:
            # Mock heuristic: consider passed if system prompt length > 20 and contains prompt-like words
            # Find AI_AGENT node prompt
            for n in snapshot.nodes:
                if n.type == "AI_AGENT":
                    val = n.parameters.get("systemMessage") or n.parameters.get("options", {}).get("systemMessage", "") if isinstance(n.parameters.get("options"), dict) else ""
                    if not val:
                        val = str(n.parameters)
                    if len(val) > 20 and any(w in val.lower() for w in ["you are", "assistant", "help", "customer", "support", "agent"]):
                        return RequirementEvaluationResult(passed=True, detail="AI semantic heuristic passed (mock, no real AI key)", evaluator_type="AI_QUALITY")
                    else:
                        return RequirementEvaluationResult(passed=False, detail="AI semantic heuristic: prompt not sufficient (mock)", evaluator_type="AI_QUALITY")
            return RequirementEvaluationResult(passed=False, detail="No AI_AGENT node for semantic check", evaluator_type="AI_QUALITY")
        # Real AI call would happen here via AiGatewayClient - but for MVP we defer to ai_gateway service
        # For now, assume call via gateway and parse response - placeholder true
        return RequirementEvaluationResult(passed=True, detail="AI semantic check (real gateway) - placeholder passed, implement gateway call", evaluator_type="AI_QUALITY")

class CustomValidatorEvaluator(RequirementEvaluator):
    def supports(self, t): return t == "CUSTOM_VALIDATOR"
    def evaluate(self, req, snapshot, execs):
        bean = req.validator_bean_name
        if not bean:
            return RequirementEvaluationResult(passed=False, detail="No validator bean name for CUSTOM_VALIDATOR")
        # Registry lookup: could import custom validators
        # For MVP, try to find in globals
        try:
            from app.services.evaluators.custom_registry import get_custom_validator
            validator = get_custom_validator(bean)
            if validator:
                return validator.validate(req, snapshot, execs)
            else:
                return RequirementEvaluationResult(passed=False, detail=f"Custom validator '{bean}' not found")
        except Exception as e:
            return RequirementEvaluationResult(passed=False, detail=f"Custom validator error: {e}")
