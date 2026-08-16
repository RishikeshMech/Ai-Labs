from fastapi import APIRouter, Depends, Body, HTTPException
from sqlalchemy.orm import Session
from app.database import get_db
from app.core.config import settings
from app.models.session import LabSession, LabEnvironment
from app.services.lab_environment.mock_provider import mock_provider, get_provider
from app.core.exceptions import SessionNotFound
from app.schemas.envelope import success_envelope
import uuid
from datetime import datetime

router = APIRouter(prefix="/api/v1/test", tags=["Test (mock only)"])

def ensure_mock():
    if settings.app_profile != "mock":
        raise HTTPException(status_code=403, detail="Test endpoint only available in mock profile")

@router.post("/environments/{identifier}/simulate", response_model=dict)
def simulate(identifier: str, body: dict = Body(...), db: Session = Depends(get_db)):
    ensure_mock()
    # identifier may be sessionId or environment id or externalWorkflowId
    # Try to resolve to session_id
    session_id = None
    # direct session?
    sess = db.query(LabSession).filter(LabSession.id == identifier).first()
    if sess:
        session_id = sess.id
    else:
        env = db.query(LabEnvironment).filter(LabEnvironment.id == identifier).first()
        if env:
            session_id = env.session_id
        else:
            env2 = db.query(LabEnvironment).filter(LabEnvironment.external_workflow_id == identifier).first()
            if env2:
                session_id = env2.session_id
            else:
                # Could be session_id without dash?
                # Try mock provider state directly
                from app.services.lab_environment.mock_provider import _mock_workflows
                if identifier in _mock_workflows:
                    session_id = identifier
                else:
                    raise SessionNotFound(details=f"No session/environment found for {identifier}")
    action = body.get("action") or body.get("type") or "add_node"
    # Body may contain SimulateRequestDto fields
    result = None
    if action in ("add_node", "NODE_ADDED", "addNode"):
        node_type = body.get("nodeType") or body.get("targetNodeType") or body.get("type") or "AI_AGENT"
        result = mock_provider.simulate_add_node(
            session_id,
            node_type=node_type,
            node_id=body.get("nodeId"),
            parameters=body.get("parameters") or body.get("params"),
            name=body.get("nodeName") or body.get("name")
        )
    elif action in ("remove_node", "removeNode", "NODE_REMOVED"):
        nid = body.get("nodeId") or body.get("id")
        mock_provider.simulate_remove_node(session_id, nid)
        result = {"removed": nid}
    elif action in ("connect", "connect_nodes", "NODE_CONNECTED"):
        src = body.get("sourceNodeId") or body.get("source") or body.get("from")
        tgt = body.get("targetNodeId") or body.get("target") or body.get("to")
        # If not ids, try to resolve by type: find nodes of those types
        from app.services.lab_environment.mock_provider import _mock_workflows
        state = _mock_workflows.get(session_id, {})
        nodes = state.get("nodes", [])
        def find_id_by_type(t):
            for n in nodes:
                if n["type"] == t:
                    return n["id"]
            return t
        if src and tgt:
            # If src/tgt look like type names (CHAT_TRIGGER etc), map to id
            src_id = find_id_by_type(src) if src in ["CHAT_TRIGGER","AI_AGENT","CHAT_MODEL"] else src
            tgt_id = find_id_by_type(tgt) if tgt in ["CHAT_TRIGGER","AI_AGENT","CHAT_MODEL"] else tgt
            result = mock_provider.simulate_connect(session_id, src_id, tgt_id, body.get("sourceOutput","main"), body.get("targetInput","main"))
        else:
            raise HTTPException(status_code=400, detail="connect requires sourceNodeId and targetNodeId")
    elif action in ("set_param", "PARAMETER_CONFIGURED", "configure"):
        nid = body.get("nodeId") or body.get("nodeType") or body.get("targetNodeType")
        param_path = body.get("parameterPath") or body.get("param") or "systemMessage"
        value = body.get("value") if "value" in body else body.get("expectedValue") or body.get("parameters", {}).get(param_path) if body.get("parameters") else body.get("content")
        # If body has parameters dict, use it
        if not value and body.get("parameters"):
            # take first value?
            value = list(body["parameters"].values())[0] if body["parameters"] else None
        if not value:
            value = body.get("value", "test prompt value for AI agent system message that is longer than 10 chars")
        result = mock_provider.simulate_set_param(session_id, nid, param_path, value)
    elif action in ("execution", "trigger_execution", "EXECUTION_SUCCESS", "EXECUTION_FAILED"):
        status = body.get("executionStatus") or body.get("status") or ("SUCCESS" if action=="EXECUTION_SUCCESS" else "FAILED" if action=="EXECUTION_FAILED" else "SUCCESS")
        result = mock_provider.simulate_execution(session_id, status=status, error=body.get("error"))
        # Also need to persist LabExecution? The poller will do it, but we can also create immediately
        from app.services.lab_environment.base import LabExecutionSummary
        # Ensure DB record for immediate query? We'll add via DB as well for speed
        from app.models.session import LabExecution
        db.add(LabExecution(
            id=str(uuid.uuid4()),
            session_id=session_id,
            external_execution_id=result.external_execution_id,
            status=result.status,
            started_at=result.started_at,
            finished_at=result.finished_at,
            error_summary=result.error_summary,
            raw_snapshot=result.raw
        ))
        db.commit()
    elif action == "workflow":
        workflow_json = body.get("workflow") or body.get("workflowJson") or body
        result = mock_provider.simulate_workflow_change(session_id, workflow_json)
    elif action == "reset":
        mock_provider.provision(db.query(LabSession).filter(LabSession.id==session_id).first(), db.query(__import__("app.models.lab", fromlist=["Lab"]).Lab).filter(__import__("app.models.lab", fromlist=["Lab"]).Lab.id == db.query(LabSession).filter(LabSession.id==session_id).first().lab_id).first())
        result = {"reset": True}
    else:
        raise HTTPException(status_code=400, detail=f"Unknown simulate action: {action}")

    # After mutation, refresh progress synchronously so GET /progress returns updated immediately
    try:
        env = db.query(LabEnvironment).filter(LabEnvironment.session_id == session_id).first()
        if env:
            from app.services.lab_environment.base import LabEnvironmentHandle
            handle = LabEnvironmentHandle(session_id=session_id, provider=env.provider, external_workflow_id=env.external_workflow_id, external_user_ref=env.external_user_ref, access_url=env.access_url, credential_ref=env.credential_ref)
            snapshot = mock_provider.fetch_snapshot(handle)
            execs = mock_provider.fetch_executions(handle)
            from app.services.evaluation_service import refresh_progress
            sess = db.query(LabSession).filter(LabSession.id == session_id).first()
            refresh_progress(sess, snapshot, execs, db)
    except Exception as e:
        print(f"simulate refresh error: {e}")

    return success_envelope({"sessionId": session_id, "action": action, "result": result})
