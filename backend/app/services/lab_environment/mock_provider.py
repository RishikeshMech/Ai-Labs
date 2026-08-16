from typing import List, Optional, Dict, Any
from datetime import datetime, timezone, timedelta
import uuid
import copy

from app.services.lab_environment.base import (
    LabEnvironmentProvider, LabEnvironmentHandle, LabEnvironmentSnapshot,
    LabExecutionSummary, NodeSnapshot, ConnectionSnapshot
)
from app.core.config import settings

# In-memory fake state store - keyed by session_id
_mock_workflows: Dict[str, Dict[str, Any]] = {}
_mock_executions: Dict[str, List[LabExecutionSummary]] = {}

def _ensure_session_state(session_id: str):
    if session_id not in _mock_workflows:
        _mock_workflows[session_id] = {
            "nodes": [],  # List[NodeSnapshot dict]
            "connections": [],
            "workflow_json": {"nodes": [], "connections": {}},
            "last_modified": datetime.utcnow()
        }
        _mock_executions[session_id] = []

class MockLabEnvironmentProvider(LabEnvironmentProvider):
    def provision(self, session, lab) -> LabEnvironmentHandle:
        _ensure_session_state(session.id)
        # Create a workflow id
        external_id = f"mock-wf-{session.id[:8]}"
        # Initialize with starter template if exists? For now empty
        handle = LabEnvironmentHandle(
            session_id=session.id,
            provider="MOCK",
            external_workflow_id=external_id,
            external_user_ref=f"mock-user-{session.student_id[:8]}",
            access_url=f"/mock/n8n/{external_id}",
            credential_ref=f"mock-ai-token-{session.id[:8]}"
        )
        # Reset workflow to empty on provision
        _mock_workflows[session.id] = {
            "nodes": [],
            "connections": [],
            "workflow_json": {"nodes": [], "connections": {}},
            "last_modified": datetime.utcnow()
        }
        _mock_executions[session.id] = []
        return handle

    def fetch_snapshot(self, handle: LabEnvironmentHandle) -> LabEnvironmentSnapshot:
        _ensure_session_state(handle.session_id)
        state = _mock_workflows[handle.session_id]
        nodes = [NodeSnapshot(**n) for n in state["nodes"]]
        connections = [ConnectionSnapshot(**c) for c in state["connections"]]
        return LabEnvironmentSnapshot(
            handle=handle,
            nodes=nodes,
            connections=connections,
            workflow_json=copy.deepcopy(state["workflow_json"]),
            fetched_at=datetime.utcnow()
        )

    def fetch_executions(self, handle: LabEnvironmentHandle, since: Optional[datetime] = None) -> List[LabExecutionSummary]:
        _ensure_session_state(handle.session_id)
        execs = _mock_executions[handle.session_id]
        if since:
            return [e for e in execs if e.started_at >= since]
        return list(execs)

    def teardown(self, handle: LabEnvironmentHandle):
        # Mark as destroyed but keep history for debugging; remove workflow
        if handle.session_id in _mock_workflows:
            # keep but mark destroyed
            pass

    def build_access_url(self, handle: LabEnvironmentHandle, student) -> str:
        # In mock mode, point to frontend lab page with mock editor flag
        return handle.access_url or f"/labs/mock/{handle.external_workflow_id}"

    # Test-only mutation helpers

    def simulate_add_node(self, session_id: str, node_type: str, node_id: Optional[str] = None, parameters: Optional[Dict]=None, name: Optional[str]=None):
        _ensure_session_state(session_id)
        nid = node_id or f"node-{uuid.uuid4().hex[:8]}"
        node = {
            "id": nid,
            "type": node_type,
            "name": name or node_type,
            "parameters": parameters or {},
            "position": [0, 0],
            "disabled": False
        }
        # Prevent duplicate id
        for n in _mock_workflows[session_id]["nodes"]:
            if n["id"] == nid:
                n.update(node)
                break
        else:
            _mock_workflows[session_id]["nodes"].append(node)
        _mock_workflows[session_id]["workflow_json"]["nodes"] = copy.deepcopy(_mock_workflows[session_id]["nodes"])
        _mock_workflows[session_id]["last_modified"] = datetime.utcnow()
        return node

    def simulate_remove_node(self, session_id: str, node_id: str):
        _ensure_session_state(session_id)
        _mock_workflows[session_id]["nodes"] = [n for n in _mock_workflows[session_id]["nodes"] if n["id"] != node_id]
        # also remove connections involving this node
        _mock_workflows[session_id]["connections"] = [c for c in _mock_workflows[session_id]["connections"] if c["source_node_id"] != node_id and c["target_node_id"] != node_id]
        _mock_workflows[session_id]["workflow_json"]["nodes"] = copy.deepcopy(_mock_workflows[session_id]["nodes"])
        _mock_workflows[session_id]["last_modified"] = datetime.utcnow()

    def simulate_connect(self, session_id: str, source_id: str, target_id: str, source_output: str="main", target_input: str="main"):
        _ensure_session_state(session_id)
        conn = {
            "source_node_id": source_id,
            "source_output": source_output,
            "target_node_id": target_id,
            "target_input": target_input
        }
        # avoid duplicate
        if conn not in _mock_workflows[session_id]["connections"]:
            _mock_workflows[session_id]["connections"].append(conn)
        _mock_workflows[session_id]["last_modified"] = datetime.utcnow()
        return conn

    def simulate_set_param(self, session_id: str, node_id: str, param_path: str, value: Any):
        _ensure_session_state(session_id)
        for n in _mock_workflows[session_id]["nodes"]:
            if n["id"] == node_id or n["type"] == node_id:  # allow type lookup if id not exact
                # param_path dot notation: systemMessage or parameters.systemMessage
                # Simple: if contains ".", nested; else top-level in parameters
                # For simplicity, set directly in parameters dict
                if "." in param_path:
                    parts = param_path.split(".")
                    target = n["parameters"]
                    for p in parts[:-1]:
                        if p not in target or not isinstance(target[p], dict):
                            target[p] = {}
                        target = target[p]
                    target[parts[-1]] = value
                else:
                    # Special handling: for AI_AGENT, systemMessage often at parameters.options.systemMessage or parameters.systemMessage
                    # We'll just set at top-level parameters and also at nested common paths
                    n["parameters"][param_path] = value
                    # Also ensure nested for evaluator compatibility
                    if param_path == "systemMessage":
                        n["parameters"]["systemMessage"] = value
                        n["parameters"]["options"] = n["parameters"].get("options", {})
                        n["parameters"]["options"]["systemMessage"] = value
                _mock_workflows[session_id]["last_modified"] = datetime.utcnow()
                return n
        # if not found by id, try first node of type
        return None

    def simulate_execution(self, session_id: str, status: str = "SUCCESS", error: Optional[str]=None):
        _ensure_session_state(session_id)
        ext_id = f"exec-{uuid.uuid4().hex[:12]}"
        now = datetime.utcnow()
        summary = LabExecutionSummary(
            external_execution_id=ext_id,
            status=status,
            started_at=now - timedelta(seconds=2),
            finished_at=now,
            error_summary=error,
            raw={"mock": True, "status": status}
        )
        _mock_executions[session_id].append(summary)
        return summary

    def simulate_workflow_change(self, session_id: str, workflow_json: Dict):
        _ensure_session_state(session_id)
        # Directly set workflow JSON if needed
        _mock_workflows[session_id]["workflow_json"] = copy.deepcopy(workflow_json)
        # Also try to sync nodes/connections from workflow_json if it has legacy n8n shape
        nodes = workflow_json.get("nodes", [])
        # Normalize to our shape if n8n shape
        normalized_nodes = []
        for n in nodes:
            # n8n node has 'type' like 'n8n-nodes-base.manualTrigger' but spec uses CHAT_TRIGGER etc
            # We'll map if possible, else keep type as is
            n_type = n.get("type", "UNKNOWN")
            # Simple mapping: map substring to spec types
            m = {
                "chatTrigger": "CHAT_TRIGGER",
                "agent": "AI_AGENT",
                "openAi": "CHAT_MODEL",
                "lmChatOpenAi": "CHAT_MODEL",
                "chatModel": "CHAT_MODEL",
            }
            for k, v in m.items():
                if k.lower() in n_type.lower():
                    n_type = v
                    break
            normalized_nodes.append({
                "id": n.get("id", f"node-{uuid.uuid4().hex[:6]}"),
                "type": n_type,
                "name": n.get("name", n_type),
                "parameters": n.get("parameters", {}),
                "position": n.get("position", [0,0]),
                "disabled": n.get("disabled", False)
            })
        _mock_workflows[session_id]["nodes"] = normalized_nodes
        # connections in n8n are mapping: connections: { sourceName: { main: [[{node: targetName, type: ...}]] } }
        # We'll not parse full; assume direct connections list provided in workflow_json["connectionsList"] for simplicity
        if "connectionsList" in workflow_json:
            _mock_workflows[session_id]["connections"] = workflow_json["connectionsList"]
        _mock_workflows[session_id]["last_modified"] = datetime.utcnow()

# Singleton
mock_provider = MockLabEnvironmentProvider()

def get_provider() -> LabEnvironmentProvider:
    from app.services.lab_environment.n8n_provider import N8nLabEnvironmentProvider
    if settings.app_profile == "n8n":
        return N8nLabEnvironmentProvider()
    return mock_provider
