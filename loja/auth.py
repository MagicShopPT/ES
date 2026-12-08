from functools import wraps

from flask import abort, g, redirect, request, session, url_for

from . import accounts

CART_SESSION_KEY = "variant_cart"


def load_user():
    user_id = session.get("user_id")
    g.user = accounts.active_user(user_id) if user_id is not None else None
    if g.user and g.user["versao_sessao"] != session.get("session_version"):
        g.user = None
    if user_id is not None and g.user is None:
        session.clear()


def login_user(user):
    cart = session.get(CART_SESSION_KEY, {})
    session.clear()
    session[CART_SESSION_KEY] = cart
    session["user_id"] = user["id"]
    session["session_version"] = user["versao_sessao"]


def roles_required(*roles, checkout=False):
    def decorate(view):
        @wraps(view)
        def protected(*args, **kwargs):
            if g.user is None:
                if request.method == "GET":
                    next_page = {"destino": "finalizar"} if checkout else {}
                    return redirect(url_for("shop.login", **next_page))
                abort(403)
            if g.user["perfil"] not in roles:
                abort(403)
            return view(*args, **kwargs)

        return protected

    return decorate
