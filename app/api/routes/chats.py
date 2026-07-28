from fastapi import APIRouter, HTTPException

from app.api.deps import AdminToken, DbSession
from app.repositories.admins import AdminRepository
from app.repositories.chats import ChatRepository
from app.schemas.entities import (
    ChatAdminRead,
    ChatAdminSettings,
    ChatCreate,
    ChatRead,
    ChatUpdate,
)
from app.services.admin_service import AdminService

router = APIRouter(prefix="/chats", tags=["chats"])


@router.get("", response_model=list[ChatRead])
def list_chats(db: DbSession, _: AdminToken):
    return ChatRepository(db).list()


@router.post("", response_model=ChatRead)
def create_chat(payload: ChatCreate, db: DbSession, _: AdminToken):
    chat = ChatRepository(db).create(**payload.model_dump())
    if chat.fallback_admin_id:
        AdminService(db).add_admin_to_chat(chat.id, chat.fallback_admin_id)
    db.commit()
    return chat


@router.patch("/{chat_id}", response_model=ChatRead)
def update_chat(chat_id: int, payload: ChatUpdate, db: DbSession, _: AdminToken):
    chat = ChatRepository(db).get(chat_id)
    if chat is None:
        raise HTTPException(404, "chat not found")
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(chat, key, value)
    if payload.fallback_admin_id:
        AdminService(db).add_admin_to_chat(chat.id, payload.fallback_admin_id)
    db.commit()
    return chat


@router.get("/{chat_id}/admins", response_model=list[ChatAdminRead])
def list_chat_admins(chat_id: int, db: DbSession, _: AdminToken):
    if ChatRepository(db).get(chat_id) is None:
        raise HTTPException(404, "chat not found")
    return AdminRepository(db).list_chat_admins(chat_id)


@router.post("/{chat_id}/admins/{admin_id}", response_model=ChatAdminRead)
def add_chat_admin(chat_id: int, admin_id: int, db: DbSession, _: AdminToken):
    if ChatRepository(db).get(chat_id) is None:
        raise HTTPException(404, "chat not found")
    admin = AdminRepository(db).get(admin_id)
    if admin is None:
        raise HTTPException(404, "admin not found")
    AdminService(db).add_admin_to_chat(chat_id, admin_id)
    db.commit()
    return admin


@router.delete("/{chat_id}/admins/{admin_id}")
def remove_chat_admin(chat_id: int, admin_id: int, db: DbSession, _: AdminToken):
    if ChatRepository(db).get(chat_id) is None:
        raise HTTPException(404, "chat not found")
    row = AdminService(db).remove_admin_from_chat(chat_id, admin_id)
    if row is None:
        raise HTTPException(404, "chat admin not found")
    db.commit()
    return {"status": "deactivated"}


@router.patch("/{chat_id}/admins/{admin_id}/settings")
def update_chat_admin_settings(
    chat_id: int,
    admin_id: int,
    payload: ChatAdminSettings,
    db: DbSession,
    _: AdminToken,
):
    assignment = AdminRepository(db).get_chat_assignment(chat_id, admin_id)
    if assignment is None or not assignment.is_active:
        raise HTTPException(404, "chat admin not found")
    assignment.receive_escalations = payload.receive_escalations
    db.commit()
    return {"status": "updated", "receive_escalations": assignment.receive_escalations}
