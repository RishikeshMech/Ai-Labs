from abc import ABC, abstractmethod
from typing import List, Optional, Dict, Any
from datetime import datetime, timezone
from pydantic import BaseModel

class LabEnvironmentHandle(BaseModel):
    session_id: str
    provider: str
    external_workflow_id: Optional[str] = None
    external_user_ref: Optional[str] = None
    access_url: Optional[str] = None
    credential_ref: Optional[str] = None

class NodeSnapshot(BaseModel):
    id: str
    type: str
    name: Optional[str] = None
    parameters: Dict[str, Any] = {}
    position: Optional[List[int]] = None
    disabled: bool = False

class ConnectionSnapshot(BaseModel):
    source_node_id: str
    source_output: Optional[str] = None
    target_node_id: str
    target_input: Optional[str] = None

class LabEnvironmentSnapshot(BaseModel):
    handle: LabEnvironmentHandle
    nodes: List[NodeSnapshot] = []
    connections: List[ConnectionSnapshot] = []
    workflow_json: Dict[str, Any] = {}
    fetched_at: datetime

class LabExecutionSummary(BaseModel):
    external_execution_id: str
    status: str  # SUCCESS / FAILED / RUNNING
    started_at: datetime
    finished_at: Optional[datetime] = None
    error_summary: Optional[str] = None
    raw: Dict[str, Any] = {}

class LabEnvironmentProvider(ABC):
    @abstractmethod
    def provision(self, session, lab) -> LabEnvironmentHandle:
        pass

    @abstractmethod
    def fetch_snapshot(self, handle: LabEnvironmentHandle) -> LabEnvironmentSnapshot:
        pass

    @abstractmethod
    def fetch_executions(self, handle: LabEnvironmentHandle, since: Optional[datetime] = None) -> List[LabExecutionSummary]:
        pass

    @abstractmethod
    def teardown(self, handle: LabEnvironmentHandle):
        pass

    @abstractmethod
    def build_access_url(self, handle: LabEnvironmentHandle, student) -> str:
        pass
