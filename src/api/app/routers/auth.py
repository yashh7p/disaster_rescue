import datetime as dt
import secrets
import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import AuditLog, User, UserSession
from ..schemas import LoginIn, RegisterIn, TokenOut, UserOut
from ..security import (
    TOKEN_TTL_HOURS,
    create_access_token,
    decrypt_field,
    encrypt_field,
    get_current_user,
    hash_password,
    sanitize_text,
    verify_password,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _user_out(user: User) -> UserOut:
    contact = None
    if user.encrypted_contact:
        try:
            contact = decrypt_field(user.encrypted_contact)
        except ValueError:
            contact = None
    return UserOut(
        user_id=str(user.id),
        email=user.email,
        role=user.role,
        contact=contact,
        created_utc=user.created_utc.isoformat() if user.created_utc else "",
    )


def _issue_session(user: User, response: Response, db: Session) -> TokenOut:
    jti = uuid.uuid4().hex
    csrf_token = secrets.token_urlsafe(24)
    expires = dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=TOKEN_TTL_HOURS)

    db.add(
        UserSession(
            id=str(uuid.uuid4()),
            user_id=str(user.id),
            token_jti=jti,
            csrf_token=csrf_token,
            expires_utc=expires,
            revoked=False,
        )
    )
    db.commit()

    token = create_access_token(str(user.id), user.role, jti, expires)
    response.set_cookie(
        key="fr_session",
        value=token,
        httponly=True,
        samesite="lax",
        max_age=TOKEN_TTL_HOURS * 3600,
    )
    return TokenOut(
        access_token=token,
        csrf_token=csrf_token,
        expires_utc=expires.isoformat(),
        user=_user_out(user),
    )


@router.post("/register", response_model=TokenOut, status_code=201)
def register(body: RegisterIn, response: Response, db: Session = Depends(get_db)):
    if db.query(User).filter(User.email == body.email).first():
        raise HTTPException(status_code=409, detail="Email already registered")

    user = User(
        id=str(uuid.uuid4()),
        email=body.email,
        password_hash=hash_password(body.password),
        role=body.role,
        encrypted_contact=encrypt_field(sanitize_text(body.contact, 64)) if body.contact else None,
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return _issue_session(user, response, db)


@router.post("/login", response_model=TokenOut)
def login(body: LoginIn, response: Response, db: Session = Depends(get_db)):
    email = body.email.strip().lower()
    user = db.query(User).filter(User.email == email, User.is_active == True).first()  # noqa: E712
    if not user or not verify_password(body.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password")
    return _issue_session(user, response, db)


@router.post("/logout")
def logout(
    request: Request,
    response: Response,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    jti = getattr(request.state, "session_jti", None)
    if jti:
        sess = db.query(UserSession).filter(UserSession.token_jti == jti).first()
        if sess:
            sess.revoked = True
            db.commit()
    response.delete_cookie("fr_session")
    return {"logged_out": True}


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return _user_out(user)


@router.delete("/account")
def delete_account(
    response: Response,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Self-service account deletion (#45): revokes sessions, anonymizes PII, deactivates user."""
    sessions = db.query(UserSession).filter(UserSession.user_id == str(user.id)).all()
    for s in sessions:
        s.revoked = True

    db.add(
        AuditLog(
            id=str(uuid.uuid4()),
            incident_id=None,
            candidate_id=None,
            operator_id=str(user.id),
            action="account_deleted",
            detail={"email_redacted": True},
        )
    )
    user.is_active = False
    user.encrypted_contact = None
    user.email = f"deleted-{user.id}@redacted.local"
    db.commit()
    response.delete_cookie("fr_session")
    return {"deleted": True}
