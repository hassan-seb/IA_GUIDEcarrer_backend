from datetime import datetime, timezone
import enum
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship

from database import Base


class UserRole(str, enum.Enum):
    CHILD = "child"
    PARENT = "parent"


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(255), unique=True, index=True, nullable=False)
    hashed_password = Column(String(255), nullable=False)
    role = Column(Enum(UserRole, name="user_role"), nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    parental_consent = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)

    profile = relationship(
        "Profile",
        back_populates="user",
        uselist=False,
        cascade="all, delete-orphan",
    )
    school_results = relationship(
        "SchoolResult",
        back_populates="user",
        cascade="all, delete-orphan",
    )
    parent_links = relationship(
        "ParentChildLink",
        foreign_keys="[ParentChildLink.parent_id]",
        back_populates="parent",
        cascade="all, delete-orphan",
    )
    child_links = relationship(
        "ParentChildLink",
        foreign_keys="[ParentChildLink.child_id]",
        back_populates="child",
        cascade="all, delete-orphan",
    )
    interests = relationship(
        "UserInterest",
        back_populates="user",
        cascade="all, delete-orphan",
    )
    career_interactions = relationship(
        "UserCareerInteraction",
        back_populates="user",
        cascade="all, delete-orphan",
    )
    assistant_messages = relationship(
        "AssistantMessage",
        back_populates="user",
        cascade="all, delete-orphan",
    )


class Profile(Base):
    __tablename__ = "profiles"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    full_name = Column(String(150), nullable=False)
    age = Column(Integer, nullable=True)
    school_level = Column(String(100), nullable=True)  # ex: Primaire, Collège, Lycée, Université
    preferred_language = Column(String(10), default="fr", nullable=False)  # fr, ar, en

    user = relationship("User", back_populates="profile")


class ParentChildLink(Base):
    __tablename__ = "parent_child_links"
    __table_args__ = (
        UniqueConstraint("parent_id", "child_id", name="uq_parent_child_link"),
    )

    id = Column(Integer, primary_key=True, index=True)
    parent_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    child_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    is_approved = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)

    parent = relationship("User", foreign_keys=[parent_id], back_populates="parent_links")
    child = relationship("User", foreign_keys=[child_id], back_populates="child_links")


class SchoolResult(Base):
    __tablename__ = "school_results"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    subject = Column(String(100), nullable=False)      # ex: Mathématiques, Physique, Français
    grade = Column(Float, nullable=False)              # ex: 16.5
    max_grade = Column(Float, default=20.0, nullable=False)
    term = Column(String(50), nullable=False)          # ex: Semestre 1 - 2026
    validated_by_parent = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)

    user = relationship("User", back_populates="school_results")


class UserInterest(Base):
    __tablename__ = "user_interests"
    __table_args__ = (
        UniqueConstraint("user_id", "category", name="uq_user_interest_category"),
    )

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    category = Column(String(120), nullable=False)
    score = Column(Integer, default=0, nullable=False)  # 0 à 100
    updated_at = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    user = relationship("User", back_populates="interests")


class Career(Base):
    __tablename__ = "careers"

    id = Column(Integer, primary_key=True, index=True)
    code = Column(String(20), unique=True, index=True, nullable=False)  # ex: "IE", "DI", "DS"
    title = Column(String(150), nullable=False)
    domain = Column(String(120), nullable=False)
    description = Column(Text, nullable=True)
    required_subjects = Column(String(255), nullable=True)
    min_average_recommended = Column(Float, default=10.0, nullable=False)

    user_interactions = relationship(
        "UserCareerInteraction",
        back_populates="career",
        cascade="all, delete-orphan",
    )


class UserCareerInteraction(Base):
    __tablename__ = "user_career_interactions"
    __table_args__ = (
        UniqueConstraint("user_id", "career_id", name="uq_user_career"),
    )

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    career_id = Column(
        Integer,
        ForeignKey("careers.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    is_discovered = Column(Boolean, default=False, nullable=False)
    is_favorite = Column(Boolean, default=False, nullable=False)
    match_score = Column(Float, default=0.0, nullable=False)
    updated_at = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    user = relationship("User", back_populates="career_interactions")
    career = relationship("Career", back_populates="user_interactions")


class AssistantMessage(Base):
    __tablename__ = "assistant_messages"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    role = Column(String(20), nullable=False)  
    content = Column(Text, nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)

    user = relationship("User", back_populates="assistant_messages")
