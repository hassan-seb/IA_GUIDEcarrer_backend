from datetime import datetime
from typing import Optional
from pydantic import BaseModel, EmailStr, Field
from models import UserRole


class UserCreate(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=6)
    full_name: str
    role: UserRole
    age: Optional[int] = Field(None, ge=6, le=99)
    school_level: Optional[str] = None
    preferred_language: str = "fr"
    parental_consent: bool = False


class UserLogin(BaseModel):
    email: EmailStr
    password: str


class ProfileOut(BaseModel):
    full_name: str
    age: Optional[int]
    school_level: Optional[str]
    preferred_language: str

    class Config:
        from_attributes = True


class UserOut(BaseModel):
    id: int
    email: EmailStr
    role: UserRole
    parental_consent: bool
    profile: Optional[ProfileOut]

    class Config:
        from_attributes = True


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


class SchoolResultCreate(BaseModel):
    subject: str
    grade: float = Field(..., ge=0)
    max_grade: float = 20.0
    term: str


class SchoolResultUpdate(BaseModel):
    subject: Optional[str] = None
    grade: Optional[float] = Field(None, ge=0)
    max_grade: Optional[float] = Field(None, gt=0)
    term: Optional[str] = None


class SchoolResultOut(SchoolResultCreate):
    id: int
    user_id: int
    validated_by_parent: bool

    class Config:
        from_attributes = True


class LinkChildRequest(BaseModel):
    child_email: EmailStr


class ParentChildLinkOut(BaseModel):
    id: int
    parent_id: int
    child_id: int
    is_approved: bool
    created_at: datetime

    class Config:
        from_attributes = True