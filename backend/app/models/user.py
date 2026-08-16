import uuid
from datetime import datetime
from sqlalchemy import Column, String, DateTime, Enum as SAEnum
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy import String as UUIDStr
from app.database import Base
import uuid as uuidlib

# Use String UUID for sqlite compatibility, but handle both
def uuid_col():
    return Column(String, primary_key=True, default=lambda: str(uuidlib.uuid4()))

class User(Base):
    __tablename__ = "users"
    id = Column(String, primary_key=True, default=lambda: str(uuidlib.uuid4()))
    email = Column(String, nullable=False, unique=True)
    name = Column(String, nullable=False)
    role = Column(String, nullable=False, default="STUDENT")  # STUDENT / INSTRUCTOR / ADMIN
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    # For stub LMS: password hash not needed; auth via headers
