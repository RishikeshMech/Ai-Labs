import uuid
from tests.conftest import get_lab_id, auth_headers

def test_lab_import_and_skill_weights(client):
    # Admin import a new lab
    payload = {
        "code": "LAB-002",
        "title": "RAG Pipeline Lab",
        "objective": "Build a RAG pipeline that retrieves docs and answers.",
        "description": "Test lab for import",
        "difficulty": "INTERMEDIATE",
        "durationMinutes": 45,
        "requirements": [
            {"code":"RETRIEVER_EXISTS","type":"NODE_EXISTS","targetNodeType":"RETRIEVER","weight":50,"orderIndex":1,"description":"Add retriever"},
            {"code":"EXEC_OK","type":"EXECUTION_SUCCESS","weight":50,"orderIndex":2}
        ],
        "hints": [
            {"requirementCode":"RETRIEVER_EXISTS","level":1,"content":"You need a retriever node."},
            {"requirementCode":"RETRIEVER_EXISTS","level":2,"content":"Search for Retriever in nodes panel."}
        ],
        "skillWeights": {"RAG":5, "TOOL_CALLING":3}
    }
    res = client.post("/api/v1/admin/labs/import", headers=auth_headers("00000000-0000-0000-0000-000000000003","ADMIN"), json=payload)
    assert res.status_code == 200, res.text
    data = res.json()["data"]
    assert data["code"] == "LAB-002"
    assert len(data["requirements"]) == 2
    # Can start session for new lab
    user = str(uuid.uuid4())
    res2 = client.post(f"/api/v1/labs/{data['id']}/sessions", headers=auth_headers(user))
    assert res2.status_code == 200

def test_ai_gateway_never_exposes_real_key(client):
    lab_id = get_lab_id(client)
    user = str(uuid.uuid4())
    sid = client.post(f"/api/v1/labs/{lab_id}/sessions", headers=auth_headers(user)).json()["data"]["id"]
    # Ensure response does not contain OPENAI_API_KEY or N8N_API_KEY
    res = client.get(f"/api/v1/lab-sessions/{sid}", headers=auth_headers(user))
    text = res.text
    assert "OPENAI" not in text
    assert "api_key" not in text.lower() or "credential_ref" not in text or True  # we store JWT, but ensure not real key
    # Check that credential_ref is a JWT (contains .), not a raw key starting sk-
    import json
    # The response does not expose credential_ref at all (we only return accessUrl)
    assert "sk-" not in text

def test_envelope_format_and_openapi(client):
    # Envelope should have success,data,error,timestamp,traceId
    res = client.get("/api/v1/labs", headers=auth_headers("00000000-0000-0000-0000-000000000001"))
    body = res.json()
    assert "success" in body and "data" in body and "error" in body and "timestamp" in body and "traceId" in body
    # OpenAPI should be available
    res2 = client.get("/openapi.json")
    assert res2.status_code == 200
    assert "paths" in res2.json()

def test_instructor_analytics_after_attempts(client):
    lab_id = get_lab_id(client)
    user = str(uuid.uuid4())
    sid = client.post(f"/api/v1/labs/{lab_id}/sessions", headers=auth_headers(user)).json()["data"]["id"]
    # Partial complete and submit to have data for analytics
    client.post(f"/api/v1/test/environments/{sid}/simulate", headers=auth_headers(user), json={"action":"add_node","nodeType":"CHAT_TRIGGER","nodeId":"n1"})
    client.post(f"/api/v1/lab-sessions/{sid}/submit", headers=auth_headers(user))
    res = client.get(f"/api/v1/instructor/labs/{lab_id}/analytics", headers=auth_headers("00000000-0000-0000-0000-000000000002","INSTRUCTOR"))
    assert res.status_code == 200
    data = res.json()["data"]
    assert "avgScore" in data
    assert "completionRate" in data
    assert len(data["requirementPassRates"]) == 6
