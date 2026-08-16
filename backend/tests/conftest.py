import os
os.environ["DATABASE_URL"] = "sqlite:///./test_ailabs.db"
os.environ["APP_PROFILE"] = "mock"
os.environ["SECRET_KEY"] = "test-secret-key-32chars-long-for-tests"
os.environ["HINT_RATE_LIMIT_SECONDS"] = "1"
os.environ["HINT_AUTO_AFTER_SECONDS"] = "2"

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

# Must import after env set
import app.database as db_module
from app.database import Base, get_db, SessionLocal, engine
from app.main import app as fastapi_app
# Ensure models are loaded
import app.models.lab  # noqa
import app.models.session  # noqa
import app.models.user  # noqa

@pytest.fixture(scope="session", autouse=True)
def setup_db():
    if os.path.exists("./test_ailabs.db"):
        os.remove("./test_ailabs.db")
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    from app.initial_data import seed_data
    db = SessionLocal()
    try:
        seed_data(db)
    finally:
        db.close()
    yield

@pytest.fixture
def client():
    return TestClient(fastapi_app)

@pytest.fixture
def db_session():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def get_lab_id(client):
    res = client.get("/api/v1/labs", headers={"X-User-Id": "00000000-0000-0000-0000-000000000001"})
    assert res.status_code == 200
    return res.json()["data"][0]["id"]

def auth_headers(user_id, role="STUDENT"):
    return {"X-User-Id": user_id, "X-User-Role": role}

@pytest.fixture(autouse=True)
def cleanup_sessions(db_session):
    yield
    from app.models.session import LabSession, LabEnvironment, LabProgress, LabActivityEvent, LabHintRequest, LabExecution, LabSubmission, LabResult, LabResultItem, StudentSkillProgress, AiUsageLog
    from app.services.lab_environment.mock_provider import _mock_workflows, _mock_executions
    _mock_workflows.clear()
    _mock_executions.clear()
    for tbl in [LabResultItem, LabResult, LabSubmission, LabExecution, LabHintRequest, LabActivityEvent, LabProgress, LabEnvironment, LabSession]:
        db_session.query(tbl).delete()
    db_session.query(AiUsageLog).delete()
    db_session.commit()
    db_session.query(StudentSkillProgress).delete()
    db_session.commit()
