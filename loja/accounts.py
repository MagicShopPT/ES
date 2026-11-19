import re

from werkzeug.security import check_password_hash, generate_password_hash

from . import repository as repo
from .database import transaction
from .validation import ValidationError

ROOT = "root"
ADMIN = "administrador"
BUYER = "comprador"
STAFF = (ROOT, ADMIN)


def valid_email(value):
    value = value.strip().lower()
    if len(value) > 254 or not re.fullmatch(r"[^\s@]+@[^\s@.]+(?:\.[^\s@.]+)+", value):
        raise ValidationError("Introduza um endereço de e-mail válido.", "email")
    return value


def hash_password(password):
    if not 12 <= len(password) <= 128:
        raise ValidationError("A palavra-passe deve ter entre 12 e 128 caracteres.", "password")
    return generate_password_hash(password)


def ensure_unique_email(email, user_id=None):
    existing = repo.user_by_email(email)
    if existing and existing["id"] != user_id:
        raise ValidationError("Já existe uma conta com este endereço de e-mail.", "email")


def active_user(user_id):
    user = repo.user(user_id)
    return user if user and user["ativo"] else None


def authenticate(email, password):
    user = repo.user_by_email(email.strip().lower())
    if not user or not user["ativo"] or len(password) > 128:
        return None
    return user if check_password_hash(user["password_hash"], password) else None


def register_buyer(email, password):
    email, password_hash = valid_email(email), hash_password(password)
    with transaction():
        ensure_unique_email(email)
        return repo.insert_user(email, password_hash, BUYER)


def create_root(email, password):
    email, password_hash = valid_email(email), hash_password(password)
    with transaction():
        if repo.user_by_role(ROOT):
            raise ValidationError("Já existe uma conta Root.")
        ensure_unique_email(email)
        return repo.insert_user(email, password_hash, ROOT)


def get_administrator(user_id):
    user = repo.user(user_id)
    return user if user and user["perfil"] == ADMIN else None


def administrators():
    return repo.administrators()


def require_root(root_id):
    root = active_user(root_id)
    if not root or root["perfil"] != ROOT:
        raise PermissionError("É necessário ter o perfil Root.")


def save_administrator(root_id, email, password, active=True, user_id=None):
    require_root(root_id)
    email = valid_email(email)
    password_hash = hash_password(password) if password or user_id is None else None
    with transaction():
        ensure_unique_email(email, user_id)
        if user_id is None:
            return repo.insert_user(email, password_hash, ADMIN)
        administrator = get_administrator(user_id)
        if not administrator:
            raise ValidationError("A conta de administrador não existe.")
        revoke_sessions = bool(password_hash) or administrator["ativo"] != active or administrator["email"] != email
        repo.update_administrator(user_id, email, active, password_hash, revoke_sessions)
        return user_id
