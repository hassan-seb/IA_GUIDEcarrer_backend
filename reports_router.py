from datetime import datetime
from typing import List
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from database import get_db
from models import SchoolResult, User, UserCareerInteraction, UserInterest
from service import get_current_user

router = APIRouter(prefix="/reports", tags=["WIJHA Rapports d'évolution"])


class ReportOut(BaseModel):
    id: str
    report_type: str  
    period_label: str
    title: str
    summary: str
    status: str  


def _build_reports(current_user: User, db: Session) -> List[ReportOut]:
    results = db.query(SchoolResult).filter(SchoolResult.user_id == current_user.id).all()
    interests = db.query(UserInterest).filter(UserInterest.user_id == current_user.id).all()
    interactions = (
        db.query(UserCareerInteraction)
        .filter(UserCareerInteraction.user_id == current_user.id)
        .all()
    )

    notes = [r.grade for r in results if getattr(r, "grade", None) is not None]
    avg_text = f"{sum(notes) / len(notes):.2f}/20" if notes else "aucune note saisie"

    nb_interests = len(interests)
    nb_careers = len(interactions)
    current_month = datetime.now().strftime("%B %Y")

    return [
        ReportOut(
            id="monthly",
            report_type="monthly",
            period_label=current_month.upper(),
            title="Rapport mensuel",
            summary=(
                f"Moyenne actuelle : {avg_text}. Tu as enregistré {nb_interests} centre(s) d'intérêt "
                f"et exploré {nb_careers} métier(s)."
            ),
            status="available",
        ),
        ReportOut(
            id="semester",
            report_type="semester",
            period_label="JANVIER — JUIN",
            title="Bilan semestriel",
            summary=(
                f"Synthèse basée sur {len(results)} résultat(s) scolaire(s) (moyenne : {avg_text}) "
                f"et {nb_careers} interaction(s) avec des fiches métiers."
            ),
            status="available",
        ),
        ReportOut(
            id="annual",
            report_type="annual",
            period_label="ANNÉE SCOLAIRE EN COURS",
            title="Synthèse annuelle",
            summary="Disponible à la fin du troisième trimestre.",
            status="coming_soon",
        ),
    ]


@router.get("", response_model=List[ReportOut])
def list_reports(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return _build_reports(current_user, db)


@router.get("/{report_id}", response_model=ReportOut)
def get_report(
    report_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    reports = _build_reports(current_user, db)
    for report in reports:
        if report.id == report_id:
            return report
    raise HTTPException(status_code=404, detail="Rapport introuvable.")


@router.post("/generate", response_model=ReportOut)
def generate_report(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    reports = _build_reports(current_user, db)
    return reports[0]
