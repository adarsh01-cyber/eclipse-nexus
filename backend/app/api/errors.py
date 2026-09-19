"""Shared HTTP exception helpers for consistent error responses.

All API endpoints raise ``HTTPException`` via these helpers so the
response shape stays uniform across the codebase:

    {"detail": "<message>"}

FastAPI's default behaviour already matches this shape, so the helpers
exist purely as a single source of truth for the messages and status
codes — they don't add any wrapper structure.
"""

from __future__ import annotations

from fastapi import HTTPException, status


def not_found(entity: str, identifier: str | int) -> HTTPException:
    """404 — entity not found by identifier."""
    return HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail=f"{entity} not found: {identifier}",
    )


def conflict(entity: str, detail: str) -> HTTPException:
    """409 — uniqueness / integrity conflict."""
    return HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail=f"{entity} conflict: {detail}",
    )


def bad_request(detail: str) -> HTTPException:
    """400 — generic client error."""
    return HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail=detail,
    )
