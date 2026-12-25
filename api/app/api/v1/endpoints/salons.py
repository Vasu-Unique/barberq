import math
import uuid
from typing import List, Literal, Optional
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import get_current_user, get_optional_current_user
from app.core.permissions import require_staff, verify_salon_staff_access
from app.models.user import User
from app.repositories.salon_repository import SalonRepository
from app.schemas.common import ApiResponse, PaginatedResponse
from app.schemas.salon import (
    SalonCreate,
    SalonDetailOut,
    SalonListItemOut,
    SalonOut,
    SalonUpdate,
)
from app.services.salon_service import SalonService

router = APIRouter(prefix="/salons", tags=["Salons"])


@router.get("/", response_model=ApiResponse[PaginatedResponse[SalonListItemOut]])
async def list_salons(
    search: Optional[str] = Query(None, description="Search by name, address, city, or description"),
    city: Optional[str] = Query(None, description="Filter by city"),
    is_active: Optional[bool] = Query(True, description="Filter by active status"),
    sort: Literal["name", "wait"] = Query("name", description="Alphabetical, or shortest wait first"),
    max_wait: Optional[int] = Query(None, ge=0, description="Longest estimated wait, in minutes"),
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db, scope="function"),
):
    service = SalonService(db)
    items, total = await service.list_salons(
        search=search,
        city=city,
        is_active=is_active,
        sort=sort,
        max_wait=max_wait,
        page=page,
        limit=limit,
    )
    return ApiResponse(
        data=PaginatedResponse(
            items=items,
            total=total,
            page=page,
            limit=limit,
            total_pages=math.ceil(total / limit) if limit else 1,
        )
    )


# These fixed paths come before /{salon_id}, which would otherwise match them
@router.get("/cities", response_model=ApiResponse[List[str]])
async def list_cities(db: AsyncSession = Depends(get_db, scope="function")):
    return ApiResponse(data=await SalonRepository(db).list_cities())


@router.get("/mine", response_model=ApiResponse[List[SalonOut]])
async def list_my_salons(
    current_user: User = Depends(require_staff),
    db: AsyncSession = Depends(get_db, scope="function"),
):
    """Salons the signed-in user manages, including inactive ones. Admins get all."""
    is_admin = any(ur.role and ur.role.role_name == "admin" for ur in current_user.user_roles)
    salons = await SalonRepository(db).list_managed_salons(
        None if is_admin else current_user.id
    )
    return ApiResponse(data=[SalonOut.model_validate(s) for s in salons])


@router.get("/{salon_id}", response_model=ApiResponse[SalonDetailOut])
async def get_salon(
    salon_id: uuid.UUID,
    db: AsyncSession = Depends(get_db, scope="function"),
):
    service = SalonService(db)
    salon = await service.get_salon(salon_id, load_details=True)
    return ApiResponse(data=SalonDetailOut.model_validate(salon))


@router.post(
    "/",
    response_model=ApiResponse[SalonOut],
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_staff)],
)
async def create_salon(
    body: SalonCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db, scope="function"),
):
    service = SalonService(db)
    salon = await service.create_salon(owner_id=current_user.id, data=body)
    return ApiResponse(
        message="Salon created successfully",
        data=SalonOut.model_validate(salon),
    )


@router.patch("/{salon_id}", response_model=ApiResponse[SalonOut])
async def update_salon(
    salon_id: uuid.UUID,
    body: SalonUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db, scope="function"),
):
    await verify_salon_staff_access(salon_id, current_user, db)
    service = SalonService(db)
    updated = await service.update_salon(salon_id, body)
    return ApiResponse(
        message="Salon updated successfully",
        data=SalonOut.model_validate(updated),
    )


@router.delete("/{salon_id}", response_model=ApiResponse[None])
async def delete_salon(
    salon_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db, scope="function"),
):
    await verify_salon_staff_access(salon_id, current_user, db)
    service = SalonService(db)
    await service.delete_salon(salon_id)
    return ApiResponse(message="Salon deleted successfully")
