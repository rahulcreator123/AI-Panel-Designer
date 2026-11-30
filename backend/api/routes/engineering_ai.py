from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from backend.ai.rag.engineering_rag import ask_engineering_question

router = APIRouter()


class EngineeringQuestion(BaseModel):
    question: str = Field(min_length=3, max_length=2000)
    top_k: int = Field(default=5, ge=1, le=8)


@router.post("/ask-engineering")
def ask_engineering(request: EngineeringQuestion):
    try:
        return ask_engineering_question(
            question=request.question,
            top_k=request.top_k,
        )
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail=f"Engineering AI request failed: {str(exc)}",
        )
