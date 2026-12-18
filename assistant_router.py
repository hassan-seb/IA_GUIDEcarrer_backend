import os
from datetime import datetime
from typing import List
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from database import get_db
from models import AssistantMessage, SchoolResult, User, UserInterest
from service import get_current_user

router = APIRouter(prefix="/assistant", tags=["WIJHA Assistant IA"])


class ChatMessageIn(BaseModel):
    message: str = Field(..., min_length=1, max_length=1000)


class ChatMessageOut(BaseModel):
    reply: str
    mode: str  # "ai" ou "fallback"


class HistoryItemOut(BaseModel):
    id: int
    role: str
    content: str
    created_at: datetime

    class Config:
        from_attributes = True


@router.get("/history", response_model=List[HistoryItemOut])
def get_chat_history(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return (
        db.query(AssistantMessage)
        .filter(AssistantMessage.user_id == current_user.id)
        .order_by(AssistantMessage.created_at.asc())
        .all()
    )


@router.post("/chat", response_model=ChatMessageOut)
def chat_with_assistant(
    payload: ChatMessageIn,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    # 1. Enregistrer le message de l'élève
    user_msg = AssistantMessage(
        user_id=current_user.id,
        role="user",
        content=payload.message,
    )
    db.add(user_msg)
    db.commit()

    results = db.query(SchoolResult).filter(SchoolResult.user_id == current_user.id).all()
    interests = db.query(UserInterest).filter(UserInterest.user_id == current_user.id).all()

    api_key = os.getenv("AI_API_KEY")
    if not api_key:
        msg = payload.message.lower()
        if "math" in msg:
            reply = (
                "Avec un intérêt pour les mathématiques, tu peux explorer l'ingénierie, "
                "la data science, la finance ou l'informatique."
            )
        elif "programmation" in msg or "code" in msg:
            reply = (
                "Pour découvrir la programmation, commence par Python ou JavaScript "
                "avec de petits projets pratiques (site web, quiz, script)."
            )
        elif "architecture" in msg:
            reply = (
                "Les études d'architecture combinent dessin, créativité, mathématiques "
                "et physique (au Maroc, notamment via les écoles d'architecture ENA)."
            )
        else:
            reply = (
                f"Merci pour ta question ! J'ai bien accès à ton profil ({len(results)} note(s), "
                f"{len(interests)} centre(s) d'intérêt). Pour l'instant je suis en mode démo — "
                "dès que la clé API IA sera ajoutée dans .env, je pourrai te répondre de façon détaillée."
            )
        mode = "fallback"
    else:
        
        reply = "Branchement API IA à activer."
        mode = "ai"

    
    assistant_msg = AssistantMessage(
        user_id=current_user.id,
        role="assistant",
        content=reply,
    )
    db.add(assistant_msg)
    db.commit()

    return ChatMessageOut(reply=reply, mode=mode)
