from typing import List, Optional
from datetime import datetime
import httpx

from app.services.lab_environment.base import (
    LabEnvironmentProvider, LabEnvironmentHandle, LabEnvironmentSnapshot,
    LabExecutionSummary, NodeSnapshot, ConnectionSnapshot
)
from app.core.config import settings
from app.core.exceptions import EnvironmentProvisionFailed

class N8nLabEnvironmentProvider(LabEnvironmentProvider):
    """
    Real n8n integration boundary.
    Reads N8N_BASE_URL and N8N_API_KEY from env.
    Fails gracefully with actionable error if unconfigured.
    """
    def _ensure_config(self):
        if not settings.n8n_base_url or not settings.n8n_api_key:
            raise EnvironmentProvisionFailed(
                details={
                    "reason": "n8n provider selected but N8N_BASE_URL / N8N_API_KEY not set",
                    "help": "Set APP_PROFILE=mock for local dev, or configure N8N_BASE_URL (e.g. http://n8n:5678) and N8N_API_KEY. See README.",
                    "n8n_base_url": settings.n8n_base_url,
                    "n8n_api_key_set": bool(settings.n8n_api_key)
                }
            )

    def _headers(self):
        return {"X-N8N-API-KEY": settings.n8n_api_key, "Content-Type": "application/json"}

    def provision(self, session, lab) -> LabEnvironmentHandle:
        self._ensure_config()
        # For MVP: one n8n user per student, one workflow per session.
        # Simplified: create workflow under platform API key; tagging by sessionId.
        # In real deployment, would create n8n user via API/admin, then create workflow.
        external_user_ref = f"student-{session.student_id}"
        # Try to create workflow
        try:
            with httpx.Client(timeout=15) as client:
                # Minimal workflow creation: empty workflow with name tied to session
                payload = {
                    "name": f"{lab.code}-{session.id[:8]}",
                    "nodes": [],
                    "connections": {},
                    "active": False,
                    "tags": [{"name": f"session-{session.id}"}]
                }
                resp = client.post(f"{settings.n8n_base_url.rstrip('/')}/api/v1/workflows", json=payload, headers=self._headers())
                resp.raise_for_status()
                data = resp.json()
                workflow_id = str(data.get("id") or data.get("data", {}).get("id"))
                # Build access URL & credential ref (AI gateway token)
                access_url = f"{settings.n8n_base_url.rstrip('/')}/workflow/{workflow_id}"
                # AI gateway token generation delegated to caller (lab session service)
                return LabEnvironmentHandle(
                    session_id=session.id,
                    provider="N8N",
                    external_workflow_id=workflow_id,
                    external_user_ref=external_user_ref,
                    access_url=access_url,
                    credential_ref=f"n8n-ai-token-{session.id[:8]}"
                )
        except Exception as e:
            raise EnvironmentProvisionFailed(details={"error": str(e), "hint": "Check N8N_BASE_URL reachable and API key valid"})

    def fetch_snapshot(self, handle: LabEnvironmentHandle) -> LabEnvironmentSnapshot:
        self._ensure_config()
        try:
            with httpx.Client(timeout=10) as client:
                resp = client.get(f"{settings.n8n_base_url.rstrip('/')}/api/v1/workflows/{handle.external_workflow_id}", headers=self._headers())
                resp.raise_for_status()
                data = resp.json()
                wf = data.get("data") or data
                nodes_raw = wf.get("nodes", [])
                connections_raw = wf.get("connections", {})
                # Normalize nodes
                nodes = []
                for n in nodes_raw:
                    n_type = n.get("type", "")
                    # Map n8n type to spec type for evaluator compatibility
                    # Keep original but also try to infer spec
                    # n8n types: @n8n/n8n-nodes-langchain.agent, @n8n/n8n-nodes-langchain.openAi, n8n-nodes-base.manualTrigger etc
                    inferred = n_type
                    if "agent" in n_type.lower():
                        inferred = "AI_AGENT"
                    elif "openai" in n_type.lower() or "lmchat" in n_type.lower():
                        inferred = "CHAT_MODEL"
                    elif "chatTrigger" in n_type or "manualTrigger" in n_type:
                        inferred = "CHAT_TRIGGER"
                    nodes.append(NodeSnapshot(
                        id=str(n.get("id", n.get("name"))),
                        type=inferred,
                        name=n.get("name"),
                        parameters=n.get("parameters", {}),
                        position=n.get("position"),
                        disabled=n.get("disabled", False)
                    ))
                # Normalize connections: n8n connections is dict: { "NodeName": { "main": [[ { "node": "Target", "type": "main", "index":0 } ]] } }
                # For MVP, we also fetch connections via name mapping to id
                name_to_id = {n.name: n.id for n in nodes if n.name}
                connections = []
                if isinstance(connections_raw, dict):
                    for src_name, outputs in connections_raw.items():
                        src_id = name_to_id.get(src_name, src_name)
                        for out_key, conn_lists in outputs.items():
                            for conn_group in conn_lists:
                                for conn in conn_group:
                                    tgt_name = conn.get("node")
                                    tgt_id = name_to_id.get(tgt_name, tgt_name)
                                    connections.append(ConnectionSnapshot(
                                        source_node_id=src_id,
                                        source_output=out_key,
                                        target_node_id=tgt_id,
                                        target_input=conn.get("type", "main")
                                    ))
                elif isinstance(connections_raw, list):
                    for c in connections_raw:
                        connections.append(ConnectionSnapshot(**c))
                return LabEnvironmentSnapshot(
                    handle=handle,
                    nodes=nodes,
                    connections=connections,
                    workflow_json=wf,
                    fetched_at=datetime.utcnow()
                )
        except Exception as e:
            # Fail gracefully: return empty snapshot with error logged
            # In MVP, we log and return empty to allow polling to continue
            import logging
            logging.getLogger(__name__).warning(f"n8n fetch_snapshot failed for {handle.session_id}: {e}")
            return LabEnvironmentSnapshot(handle=handle, nodes=[], connections=[], workflow_json={}, fetched_at=datetime.utcnow())

    def fetch_executions(self, handle: LabEnvironmentHandle, since=None) -> List[LabExecutionSummary]:
        self._ensure_config()
        try:
            with httpx.Client(timeout=10) as client:
                params = {"workflowId": handle.external_workflow_id, "limit": 20}
                resp = client.get(f"{settings.n8n_base_url.rstrip('/')}/api/v1/executions", params=params, headers=self._headers())
                resp.raise_for_status()
                data = resp.json()
                execs_raw = data.get("data", []) if isinstance(data, dict) else data
                summaries = []
                for e in execs_raw:
                    # n8n execution: { id, finished, mode, startedAt, stoppedAt, workflowId, data: { resultData: { error } } }
                    started = e.get("startedAt") or e.get("started_at")
                    stopped = e.get("stoppedAt") or e.get("finishedAt") or e.get("stopped_at")
                    # Parse datetime if string
                    def parse_dt(s):
                        if not s:
                            return None
                        try:
                            return datetime.fromisoformat(s.replace("Z", "+00:00"))
                        except:
                            return datetime.utcnow()
                    status = "SUCCESS" if e.get("finished") and not e.get("data", {}).get("resultData", {}).get("error") else "FAILED" if e.get("finished") else "RUNNING"
                    if e.get("status"):
                        # n8n sometimes gives status directly
                        s = e.get("status", "").upper()
                        if s in ("SUCCESS", "FAILED", "RUNNING"):
                            status = s
                    summaries.append(LabExecutionSummary(
                        external_execution_id=str(e.get("id")),
                        status=status,
                        started_at=parse_dt(started) or datetime.utcnow(),
                        finished_at=parse_dt(stopped),
                        error_summary=str(e.get("data", {}).get("resultData", {}).get("error", ""))[:500] if status=="FAILED" else None,
                        raw=e
                    ))
                if since:
                    summaries = [s for s in summaries if s.started_at >= since]
                return summaries
        except Exception as e:
            import logging
            logging.getLogger(__name__).warning(f"n8n fetch_executions failed: {e}")
            return []

    def teardown(self, handle: LabEnvironmentHandle):
        self._ensure_config()
        try:
            with httpx.Client(timeout=10) as client:
                # Deactivate and optionally delete workflow
                # For MVP, we just deactivate to preserve audit
                client.patch(f"{settings.n8n_base_url.rstrip('/')}/api/v1/workflows/{handle.external_workflow_id}", json={"active": False}, headers=self._headers())
                # Optionally delete: client.delete(...)
        except Exception as e:
            import logging
            logging.getLogger(__name__).warning(f"n8n teardown failed for {handle.session_id}: {e}")

    def build_access_url(self, handle: LabEnvironmentHandle, student) -> str:
        self._ensure_config()
        # In n8n mode, redirect to n8n editor if CSP allows, else new tab
        # We return direct n8n URL; frontend decides iframe vs redirect based on config
        return handle.access_url or f"{settings.n8n_base_url.rstrip('/')}/workflow/{handle.external_workflow_id}"
