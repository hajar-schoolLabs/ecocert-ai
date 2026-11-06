"""Certification application endpoints."""

from fastapi import APIRouter

router = APIRouter()


@router.get("/")
def list_demandes():
    return []
