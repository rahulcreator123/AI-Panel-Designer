from fastapi import APIRouter, HTTPException
from backend.ai.ollama_client import get_models, test_model

router = APIRouter()


@router.get("/health")
def health():
    return {
        "status": "running",
        "application": "AI Panel Designer",
        "version": "0.1.0"
    }


@router.get("/ai/models")
def models():
    try:
        return {"models": get_models()}
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail=f"Could not connect to Ollama: {str(exc)}"
        )


@router.get("/ai/test")
def ai_test():
    try:
        answer = test_model()
        return {
            "status": "success",
            "model": "qwen3-coder:30b",
            "response": answer
        }
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail=f"AI model test failed: {str(exc)}"
        )
