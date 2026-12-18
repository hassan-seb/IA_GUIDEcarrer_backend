from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from database import get_db
from models import (
    Career,
    SchoolResult,
    User,
    UserCareerInteraction,
    UserInterest,
)
from service import get_current_user

router = APIRouter(tags=["WIJHA Dashboard, Intérêts & Métiers"])

PASSING_THRESHOLD_ON_20 = 10.0




class InterestItemIn(BaseModel):
    category: str = Field(..., min_length=1, max_length=120)
    score: int = Field(..., ge=0, le=100)


class InterestsUpdateIn(BaseModel):
    interests: list[InterestItemIn]


class InterestOut(BaseModel):
    id: int
    category: str
    score: int

    class Config:
        from_attributes = True


class CareerOut(BaseModel):
    id: int
    code: str
    title: str
    domain: str
    description: Optional[str] = None
    required_subjects: Optional[str] = None
    min_average_recommended: float
    is_discovered: bool = False
    is_favorite: bool = False
    match_score: float = 0.0


class DashboardSummaryOut(BaseModel):
    full_name: Optional[str] = None
    role: str
    profile_completion_percentage: int
    remaining_steps: int
    subjects_count: int
    average_on_20: float
    can_advance: bool
    passing_threshold: float = PASSING_THRESHOLD_ON_20
    discovered_careers_count: int
    favorites_count: int
    interests: list[InterestOut]



def _compute_average(results: list[SchoolResult]) -> tuple[float, int, bool]:
    valid = [r for r in results if r.max_grade and r.max_grade > 0]
    if not valid:
        return 0.0, 0, False
    scores_20 = [(r.grade / r.max_grade) * 20.0 for r in valid]
    avg = round(sum(scores_20) / len(scores_20), 2)
    subjects_count = len({r.subject.strip().lower() for r in valid if r.subject})
    return avg, subjects_count, avg >= PASSING_THRESHOLD_ON_20


def _compute_profile_completion(
    user: User,
    results_count: int,
    interests_count: int,
    discovered_count: int,
) -> tuple[int, int]:
    profile = getattr(user, "profile", None)
    checks = [
        bool(getattr(profile, "full_name", None)),
        bool(getattr(profile, "school_level", None)),
        results_count > 0,
        interests_count > 0,
        discovered_count >= 3,
    ]
    completed = sum(1 for ok in checks if ok)
    percentage = int(round((completed / len(checks)) * 100))
    remaining_steps = max(0, len(checks) - completed)
    return percentage, remaining_steps




@router.get("/dashboard/summary", response_model=DashboardSummaryOut)
def get_dashboard_summary(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    results = db.query(SchoolResult).filter(SchoolResult.user_id == current_user.id).all()
    avg, subjects_count, can_advance = _compute_average(results)

    interests = db.query(UserInterest).filter(UserInterest.user_id == current_user.id).all()
    interactions = (
        db.query(UserCareerInteraction)
        .filter(UserCareerInteraction.user_id == current_user.id)
        .all()
    )
    discovered_count = sum(1 for item in interactions if item.is_discovered)
    favorites_count = sum(1 for item in interactions if item.is_favorite)

    completion_pct, remaining_steps = _compute_profile_completion(
        current_user,
        results_count=len(results),
        interests_count=len(interests),
        discovered_count=discovered_count,
    )

    profile = getattr(current_user, "profile", None)
    role_value = current_user.role.value if hasattr(current_user.role, "value") else str(current_user.role)

    return DashboardSummaryOut(
        full_name=getattr(profile, "full_name", None),
        role=role_value,
        profile_completion_percentage=completion_pct,
        remaining_steps=remaining_steps,
        subjects_count=subjects_count,
        average_on_20=avg,
        can_advance=can_advance,
        passing_threshold=PASSING_THRESHOLD_ON_20,
        discovered_careers_count=discovered_count,
        favorites_count=favorites_count,
        interests=[InterestOut.model_validate(i) for i in interests],
    )




@router.get("/interests", response_model=list[InterestOut])
def list_interests(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return db.query(UserInterest).filter(UserInterest.user_id == current_user.id).all()


@router.put("/interests", response_model=list[InterestOut])
def upsert_interests(
    payload: InterestsUpdateIn,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    existing_map = {
        item.category.strip().lower(): item
        for item in db.query(UserInterest).filter(UserInterest.user_id == current_user.id).all()
    }

    for item in payload.interests:
        key = item.category.strip().lower()
        if key in existing_map:
            existing_map[key].category = item.category.strip()
            existing_map[key].score = item.score
        else:
            new_interest = UserInterest(
                user_id=current_user.id,
                category=item.category.strip(),
                score=item.score,
            )
            db.add(new_interest)

    db.commit()
    return db.query(UserInterest).filter(UserInterest.user_id == current_user.id).all()




@router.get("/careers", response_model=list[CareerOut])
def list_careers(
    domain: Optional[str] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = db.query(Career)
    if domain:
        query = query.filter(Career.domain.ilike(f"%{domain.strip()}%"))
    careers = query.all()

    interactions_map = {
        inter.career_id: inter
        for inter in db.query(UserCareerInteraction)
        .filter(UserCareerInteraction.user_id == current_user.id)
        .all()
    }

    output: list[CareerOut] = []
    for c in careers:
        inter = interactions_map.get(c.id)
        output.append(
            CareerOut(
                id=c.id,
                code=c.code,
                title=c.title,
                domain=c.domain,
                description=c.description,
                required_subjects=c.required_subjects,
                min_average_recommended=c.min_average_recommended,
                is_discovered=inter.is_discovered if inter else False,
                is_favorite=inter.is_favorite if inter else False,
                match_score=inter.match_score if inter else 0.0,
            )
        )
    return output


def _get_or_create_interaction(
    db: Session,
    user_id: int,
    career_id: int,
) -> UserCareerInteraction:
    career = db.query(Career).filter(Career.id == career_id).first()
    if not career:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Métier introuvable.")

    inter = (
        db.query(UserCareerInteraction)
        .filter(
            UserCareerInteraction.user_id == user_id,
            UserCareerInteraction.career_id == career_id,
        )
        .first()
    )
    if not inter:
        inter = UserCareerInteraction(
            user_id=user_id,
            career_id=career_id,
            is_discovered=False,
            is_favorite=False,
            match_score=0.0,
        )
        db.add(inter)
        db.flush()
    return inter


@router.post("/careers/{career_id}/discover", response_model=CareerOut)
def mark_career_discovered(
    career_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    career = db.query(Career).filter(Career.id == career_id).first()
    inter = _get_or_create_interaction(db, current_user.id, career_id)
    inter.is_discovered = True
    db.commit()
    db.refresh(inter)

    return CareerOut(
        id=career.id,
        code=career.code,
        title=career.title,
        domain=career.domain,
        description=career.description,
        required_subjects=career.required_subjects,
        min_average_recommended=career.min_average_recommended,
        is_discovered=inter.is_discovered,
        is_favorite=inter.is_favorite,
        match_score=inter.match_score,
    )


@router.post("/careers/{career_id}/favorite", response_model=CareerOut)
def toggle_career_favorite(
    career_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    career = db.query(Career).filter(Career.id == career_id).first()
    inter = _get_or_create_interaction(db, current_user.id, career_id)
    inter.is_favorite = not inter.is_favorite
    inter.is_discovered = True
    db.commit()
    db.refresh(inter)

    return CareerOut(
        id=career.id,
        code=career.code,
        title=career.title,
        domain=career.domain,
        description=career.description,
        required_subjects=career.required_subjects,
        min_average_recommended=career.min_average_recommended,
        is_discovered=inter.is_discovered,
        is_favorite=inter.is_favorite,
        match_score=inter.match_score,
    )