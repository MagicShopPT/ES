from secrets import token_urlsafe

import pytest

from loja import create_app
from loja.database import init_db
from loja.demo import load_demo


@pytest.fixture
def empty_app(tmp_path):
    application = create_app({
        "TESTING": True,
        "PROPAGATE_EXCEPTIONS": True,
        "SECRET_KEY": token_urlsafe(32),
        "DATABASE": tmp_path / "teste.sqlite3",
        "UPLOAD_FOLDER": tmp_path / "imagens",
    })
    with application.app_context():
        init_db()
    return application


@pytest.fixture
def app(empty_app):
    with empty_app.app_context():
        load_demo()
    return empty_app


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def password():
    return token_urlsafe(24)
