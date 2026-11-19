import os
from pathlib import Path


def settings(instance_path):
    instance = Path(instance_path)
    return {
        "SECRET_KEY": os.environ.get("SECRET_KEY"),
        "DATABASE": instance / "loja.sqlite3",
        "UPLOAD_FOLDER": instance / "imagens",
        "MAX_CONTENT_LENGTH": 5 * 1024 * 1024,
        "SESSION_COOKIE_HTTPONLY": True,
        "SESSION_COOKIE_SAMESITE": "Lax",
        "PROPAGATE_EXCEPTIONS": False,
    }
