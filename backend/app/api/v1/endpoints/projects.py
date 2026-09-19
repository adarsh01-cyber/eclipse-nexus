"""Project API endpoints.

    GET    /api/v1/projects/            list projects (paginated)
    POST   /api/v1/projects/             create a project
    GET    /api/v1/projects/{id}         get a project by id
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.errors import conflict, not_found
from app.db.session import get_db
from app.models.project import Project as ProjectModel
from app.schemas.project import Project, ProjectCreate

router = APIRouter()


@router.get("", response_model=list[Project])
async def list_projects(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    db: AsyncSession = Depends(get_db),  # noqa: B008
):
    result = await db.execute(select(ProjectModel).offset(skip).limit(limit))
    return result.scalars().all()


@router.post("", response_model=Project, status_code=201)
async def create_project(
    project_in: ProjectCreate,
    db: AsyncSession = Depends(get_db),  # noqa: B008
):
    project = ProjectModel(**project_in.model_dump())
    db.add(project)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise conflict("Project", str(exc.orig).split("\n")[0]) from exc
    await db.refresh(project)
    return project


@router.get("/{project_id}", response_model=Project)
async def get_project(
    project_id: int,
    db: AsyncSession = Depends(get_db),  # noqa: B008
):
    result = await db.execute(select(ProjectModel).where(ProjectModel.id == project_id))
    project = result.scalar_one_or_none()
    if project is None:
        raise not_found("Project", project_id)
    return project
