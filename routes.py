from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from fastapi.security import OAuth2PasswordRequestForm
from pydantic import BaseModel
from sqlalchemy.orm import Session

from database import get_db
from models import User, Profile, SchoolResult, ParentChildLink, UserRole
from schemas import (
    UserCreate,
    UserOut,
    Token,
    SchoolResultCreate,
    SchoolResultUpdate,
    SchoolResultOut,
    LinkChildRequest,
    ParentChildLinkOut,
)
from service import hash_password, verify_password, create_access_token, get_current_user

router = APIRouter(prefix="/auth", tags=["Authentification & Profils"])

PASSING_THRESHOLD_ON_20 = 10.0


class SubjectAverageOut(BaseModel):
    subject: str
    average_on_20: float
    count: int


class ResultsAverageOut(BaseModel):
    average_on_20: float
    total_results: int
    term: Optional[str] = None
    can_advance: bool
    passing_threshold: float = PASSING_THRESHOLD_ON_20
    by_subject: list[SubjectAverageOut]


def _compute_average_payload(
    results: list[SchoolResult],
    term: Optional[str] = None,
    passing_threshold: float = PASSING_THRESHOLD_ON_20,
) -> ResultsAverageOut:
    valid_results = [r for r in results if r.max_grade and r.max_grade > 0]
    if not valid_results:
        return ResultsAverageOut(
            average_on_20=0.0,
            total_results=0,
            term=term,
            can_advance=False,
            passing_threshold=passing_threshold,
            by_subject=[],
        )

    normalized_scores = [(r.grade / r.max_grade) * 20.0 for r in valid_results]
    overall_avg = round(sum(normalized_scores) / len(normalized_scores), 2)
    can_advance = overall_avg >= passing_threshold

    grouped: dict[str, list[float]] = {}
    for r, score_20 in zip(valid_results, normalized_scores):
        grouped.setdefault(r.subject, []).append(score_20)

    by_subject = [
        SubjectAverageOut(
            subject=subj,
            average_on_20=round(sum(scores) / len(scores), 2),
            count=len(scores),
        )
        for subj, scores in grouped.items()
    ]

    return ResultsAverageOut(
        average_on_20=overall_avg,
        total_results=len(valid_results),
        term=term,
        can_advance=can_advance,
        passing_threshold=passing_threshold,
        by_subject=by_subject,
    )


@router.post("/register", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def register(user_data: UserCreate, db: Session = Depends(get_db)):
    existing_user = db.query(User).filter(User.email == user_data.email).first()
    if existing_user:
        raise HTTPException(status_code=400, detail="Cette adresse e-mail est déjà utilisée.")

    # Vérification de l'autorisation parentale pour un mineur
    if user_data.role == UserRole.CHILD and (user_data.age is not None and user_data.age < 18):
        if not user_data.parental_consent:
            raise HTTPException(
                status_code=403,
                detail="L'autorisation parentale est obligatoire pour un utilisateur mineur."
            )

    new_user = User(
        email=user_data.email,
        hashed_password=hash_password(user_data.password),
        role=user_data.role,
        parental_consent=user_data.parental_consent,
    )
    db.add(new_user)
    db.flush()

    new_profile = Profile(
        user_id=new_user.id,
        full_name=user_data.full_name,
        age=user_data.age,
        school_level=user_data.school_level,
        preferred_language=user_data.preferred_language,
    )
    db.add(new_profile)
    db.commit()
    db.refresh(new_user)
    return new_user


@router.post("/login", response_model=Token)
def login(form_data: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == form_data.username).first()
    if not user or not verify_password(form_data.password, user.hashed_password):
        raise HTTPException(status_code=401, detail="E-mail ou mot de passe incorrect.")

    token = create_access_token(data={"sub": str(user.id), "role": user.role.value})
    return {"access_token": token, "token_type": "bearer"}


@router.get("/me", response_model=UserOut)
def read_current_user(current_user: User = Depends(get_current_user)):
    return current_user


@router.post("/results", response_model=SchoolResultOut, status_code=status.HTTP_201_CREATED)
def add_school_result(
    result_data: SchoolResultCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    result = SchoolResult(
        user_id=current_user.id,
        subject=result_data.subject,
        grade=result_data.grade,
        max_grade=result_data.max_grade,
        term=result_data.term,
    )
    db.add(result)
    db.commit()
    db.refresh(result)
    return result


@router.get("/results", response_model=list[SchoolResultOut])
def list_my_results(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return db.query(SchoolResult).filter(SchoolResult.user_id == current_user.id).all()


@router.get("/results/average", response_model=ResultsAverageOut)
def get_my_results_average(
    term: Optional[str] = Query(default=None),
    subject: Optional[str] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = db.query(SchoolResult).filter(SchoolResult.user_id == current_user.id)
    if term:
        query = query.filter(SchoolResult.term == term)
    if subject:
        query = query.filter(SchoolResult.subject == subject)

    return _compute_average_payload(query.all(), term=term)


@router.patch("/results/{result_id}", response_model=SchoolResultOut)
def update_school_result(
    result_id: int,
    result_data: SchoolResultUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    result = (
        db.query(SchoolResult)
        .filter(SchoolResult.id == result_id, SchoolResult.user_id == current_user.id)
        .first()
    )
    if not result:
        raise HTTPException(status_code=404, detail="Résultat scolaire introuvable.")

    update_fields = result_data.model_dump(exclude_unset=True)
    for field, value in update_fields.items():
        setattr(result, field, value)

    db.commit()
    db.refresh(result)
    return result


@router.delete("/results/{result_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_school_result(
    result_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    result = (
        db.query(SchoolResult)
        .filter(SchoolResult.id == result_id, SchoolResult.user_id == current_user.id)
        .first()
    )
    if not result:
        raise HTTPException(status_code=404, detail="Résultat scolaire introuvable.")

    db.delete(result)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/parent/link-child", response_model=ParentChildLinkOut, status_code=status.HTTP_201_CREATED)
def link_child_to_parent(
    link_data: LinkChildRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if current_user.role != UserRole.PARENT:
        raise HTTPException(
            status_code=403,
            detail="Seul un compte parent peut lier un compte enfant."
        )

    child = db.query(User).filter(User.email == link_data.child_email).first()
    if not child or child.role != UserRole.CHILD:
        raise HTTPException(status_code=404, detail="Compte enfant introuvable.")

    existing_link = (
        db.query(ParentChildLink)
        .filter(
            ParentChildLink.parent_id == current_user.id,
            ParentChildLink.child_id == child.id,
        )
        .first()
    )
    if existing_link:
        raise HTTPException(status_code=400, detail="Ce lien parent-enfant existe déjà.")

    new_link = ParentChildLink(
        parent_id=current_user.id,
        child_id=child.id,
        is_approved=False,
    )
    db.add(new_link)
    db.commit()
    db.refresh(new_link)
    return new_link


@router.patch("/child/links/{link_id}/approve", response_model=ParentChildLinkOut)
def approve_parent_link(
    link_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if current_user.role != UserRole.CHILD:
        raise HTTPException(status_code=403, detail="Accès réservé au compte enfant.")

    link = (
        db.query(ParentChildLink)
        .filter(
            ParentChildLink.id == link_id,
            ParentChildLink.child_id == current_user.id,
        )
        .first()
    )
    if not link:
        raise HTTPException(status_code=404, detail="Demande de liaison introuvable.")

    link.is_approved = True
    db.commit()
    db.refresh(link)
    return link


@router.get("/parent/children/{child_id}/results", response_model=list[SchoolResultOut])
def get_child_results(
    child_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if current_user.role != UserRole.PARENT:
        raise HTTPException(status_code=403, detail="Accès réservé aux parents.")

    link = (
        db.query(ParentChildLink)
        .filter(
            ParentChildLink.parent_id == current_user.id,
            ParentChildLink.child_id == child_id,
        )
        .first()
    )
    if not link:
        raise HTTPException(status_code=403, detail="Cet enfant n'est pas rattaché à votre compte.")

    return db.query(SchoolResult).filter(SchoolResult.user_id == child_id).all()


@router.get("/parent/children/{child_id}/average", response_model=ResultsAverageOut)
def get_child_results_average(
    child_id: int,
    term: Optional[str] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if current_user.role != UserRole.PARENT:
        raise HTTPException(status_code=403, detail="Accès réservé aux parents.")

    link = (
        db.query(ParentChildLink)
        .filter(
            ParentChildLink.parent_id == current_user.id,
            ParentChildLink.child_id == child_id,
        )
        .first()
    )
    if not link:
        raise HTTPException(status_code=403, detail="Cet enfant n'est pas rattaché à votre compte.")

    query = db.query(SchoolResult).filter(SchoolResult.user_id == child_id)
    if term:
        query = query.filter(SchoolResult.term == term)

    return _compute_average_payload(query.all(), term=term)


@router.patch("/results/{result_id}/validate", response_model=SchoolResultOut)
def validate_school_result(
    result_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if current_user.role != UserRole.PARENT:
        raise HTTPException(status_code=403, detail="Seul un parent peut valider une note.")

    result = db.query(SchoolResult).filter(SchoolResult.id == result_id).first()
    if not result:
        raise HTTPException(status_code=404, detail="Résultat scolaire introuvable.")

    link = (
        db.query(ParentChildLink)
        .filter(
            ParentChildLink.parent_id == current_user.id,
            ParentChildLink.child_id == result.user_id,
        )
        .first()
    )
    if not link:
        raise HTTPException(
            status_code=403,
            detail="Vous ne pouvez valider que les notes d'un enfant qui vous est rattaché."
        )

    result.validated_by_parent = True
    db.commit()
    db.refresh(result)
    return result