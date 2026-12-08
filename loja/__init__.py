from os import environ
from pathlib import Path

from flask import Flask
from flask_wtf.csrf import CSRFProtect

from config import settings


def create_app(overrides=None):
    instance = environ.get("LOJA_INSTANCE_PATH")
    app = Flask(__name__, instance_path=str(Path(instance).resolve()) if instance else None)
    app.config.from_mapping(settings(app.instance_path))
    if overrides is not None:
        app.config.update(overrides)
    if not app.secret_key:
        raise RuntimeError("Defina a variável de ambiente SECRET_KEY antes de iniciar a loja.")

    CSRFProtect(app)
    from . import admin_routes, cli, database, routes

    database.init_app(app)
    cli.init_app(app)
    app.url_map.converters["dbid"] = routes.DatabaseIdConverter
    app.register_blueprint(routes.shop)
    app.register_blueprint(admin_routes.admin)
    return app
