"""Environmental standard endpoints."""

from fastapi import APIRouter

router = APIRouter()


@router.get("/")
def list_standards():
    return []
