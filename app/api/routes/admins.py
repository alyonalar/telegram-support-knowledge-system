from fastapi import APIRouter, HTTPException

from app.api.deps import AdminToken, DbSession
from app.repositories.admins import AdminRepository
from app.schemas.entities import AdminCreate, AdminRead, AdminUpdate
from app.services.admin_service import AdminService

router = APIRouter(prefix="/admins", tags=["admins"])


@router.get("", response_model=list[AdminRead])
def list_admins(db: DbSession, _: AdminToken):
    return AdminRepository(db).list()


@router.post("", response_model=AdminRead)
def create_admin(payload: AdminCreate, db: DbSession, _: AdminToken):
    admin = AdminService(db).create_admin(**payload.model_dump())
    db.commit()
    return admin


@router.patch("/{admin_id}", response_model=AdminRead)
def update_admin(admin_id: int, payload: AdminUpdate, db: DbSession, _: AdminToken):
    admin = AdminRepository(db).get(admin_id)
    if admin is None:
        raise HTTPException(404, "admin not found")
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(admin, key, value)
    db.commit()
    return admin


@router.delete("/{admin_id}")
def delete_admin(admin_id: int, db: DbSession, _: AdminToken):
    admin = AdminRepository(db).get(admin_id)
    if admin is None:
        raise HTTPException(404, "admin not found")
    admin.is_active = False
    db.commit()
    return {"status": "deactivated"}
