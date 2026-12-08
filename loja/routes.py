import re
from uuid import uuid4

from flask import (
    Blueprint, abort, current_app, flash, g, redirect, render_template, request,
    send_from_directory, session, url_for,
)
from flask_wtf.csrf import CSRFError
from werkzeug.routing import IntegerConverter

from . import accounts, auth, images, services
from .auth import CART_SESSION_KEY
from .validation import MAX_DATABASE_ID, ValidationError

shop = Blueprint("shop", __name__)
shop.before_app_request(auth.load_user)


class DatabaseIdConverter(IntegerConverter):
    regex = r"[0-9]{1,19}"

    def __init__(self, url_map):
        super().__init__(url_map, min=1, max=MAX_DATABASE_ID)


@shop.app_template_filter("euros")
def euros(cents):
    whole, remainder = divmod(cents, 100)
    return f"{whole:,}".replace(",", " ") + f",{remainder:02d} €"


@shop.app_template_filter("data_utc")
def date_utc(timestamp):
    return f"{timestamp[8:10]}/{timestamp[5:7]}/{timestamp[:4]} · {timestamp[11:16]} UTC"


@shop.app_context_processor
def template_values():
    return {
        "cart_count": sum(session.get(CART_SESSION_KEY, session.get("cart", {})).values()),
        "order_labels": services.ORDER_LABELS,
        "staff_roles": accounts.STAFF,
    }


@shop.after_app_request
def response_headers(response):
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "same-origin"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
    )
    return response


@shop.app_errorhandler(CSRFError)
def invalid_form(error):
    return render_template("erro.html", title="Formulário expirado",
                           message="Atualize a página do formulário e volte a tentar."), 400


@shop.app_errorhandler(403)
def forbidden(error):
    return render_template("erro.html", title="Acesso reservado",
                           message="A sua conta não tem acesso a esta operação."), 403


@shop.app_errorhandler(404)
def not_found(error):
    return render_template("erro.html", title="Página não encontrada",
                           message="A página ou o artigo que procurava pode ter sido desativado."), 404


@shop.app_errorhandler(413)
def too_large(error):
    return render_template("erro.html", title="Ficheiro demasiado grande",
                           message="O formulário completo pode ter até 5 MB."), 413


@shop.app_errorhandler(500)
def unexpected_error(error):
    return render_template("erro.html", title="Ocorreu um erro",
                           message="Não foi possível concluir a operação. Volte a tentar."), 500


@shop.get("/")
def home():
    return render_template(
        "inicio.html", products=services.featured_products(), categories=services.catalog_categories(),
    )


def catalog_filters():
    category = request.args.get("categoria", "").strip()
    if category and (
        not re.fullmatch(DatabaseIdConverter.regex, category) or not 1 <= int(category) <= MAX_DATABASE_ID
    ):
        abort(404)
    try:
        search, sort = services.validate_catalog_query(request.args.get("q", ""), request.args.get("ordem", ""))
    except ValidationError as error:
        abort(current_app.make_response((
            render_template("erro.html", title="Filtros inválidos", message=str(error)), 400,
        )))
    return {"q": search or None, "categoria": int(category) if category else None, "ordem": sort or None}


@shop.get("/catalogo")
def catalog():
    filters = catalog_filters()
    sort = filters["ordem"] or services.DEFAULT_CATALOG_SORT
    return render_template(
        "catalogo.html",
        products=services.catalog(filters["categoria"], search=filters["q"] or "", sort=sort),
        categories=services.catalog_categories(),
        filters=filters,
        sort=sort,
        sort_options=services.CATALOG_SORT_OPTIONS,
        search_limit=services.CATALOG_SEARCH_LIMIT,
    )


@shop.get("/produtos/<dbid:product_id>")
def product_detail(product_id):
    product = services.catalog_product(product_id)
    if product is None:
        abort(404)
    return render_product(product, catalog_filters())


def render_product(product, filters, **form_values):
    all_variants = services.product_variants(product["id"])
    variants = [variant for variant in all_variants if variant["ativo"]]
    return render_template(
        "produto.html", product=product, filters=filters, variants=variants,
        inactive_count=len(all_variants) - len(variants), max_quantity=services.MAX_QUANTITY, **form_values,
    )


@shop.get("/imagens/<name>")
def uploaded_image(name):
    if not images.is_upload(name):
        abort(404)
    return send_from_directory(current_app.config["UPLOAD_FOLDER"], name, mimetype="image/webp")


def account_destination():
    return "finalizar" if request.args.get("destino") == "finalizar" else None


@shop.route("/registo", methods=["GET", "POST"])
def register():
    if g.user:
        return redirect(url_for("shop.home"))
    destination = account_destination()
    email = ""
    error = None
    if request.method == "POST":
        email = request.form.get("email", "")
        password = request.form.get("password", "")
        try:
            if password != request.form.get("confirmation", ""):
                raise ValidationError("As palavras-passe devem ser iguais.", "confirmation")
            accounts.register_buyer(email, password)
        except ValidationError as exc:
            error = exc
        else:
            flash("Conta criada. Inicie sessão para continuar.", "success")
            return redirect(url_for("shop.login", destino=destination), code=303)
    return render_template("conta.html", register=True, email=email, error=error, destination=destination), (
        422 if error else 200
    )


@shop.route("/entrar", methods=["GET", "POST"])
def login():
    if g.user:
        return redirect(url_for("shop.home"))
    destination = account_destination()
    email = ""
    error = None
    if request.method == "POST":
        email = request.form.get("email", "")
        user = accounts.authenticate(email, request.form.get("password", ""))
        if user:
            auth.login_user(user)
            if user["perfil"] in accounts.STAFF:
                return redirect(url_for("admin.dashboard"), code=303)
            return redirect(url_for("shop.checkout" if destination else "shop.home"), code=303)
        error = ValidationError("E-mail ou palavra-passe inválidos, ou conta inativa.")
    return render_template("conta.html", register=False, email=email, error=error, destination=destination), (
        422 if error else 200
    )


@shop.post("/sair")
def logout():
    session.clear()
    return redirect(url_for("shop.home"), code=303)


def update_session_cart(cart):
    session[CART_SESSION_KEY] = cart
    session.pop("checkout", None)


@shop.before_request
def upgrade_session_cart():
    if "cart" in session:
        update_session_cart(services.upgrade_cart(session.pop("cart")))


@shop.get("/carrinho")
def cart():
    lines, total = services.cart_summary(session.get(CART_SESSION_KEY, {}))
    return render_template("carrinho.html", lines=lines, total=total,
                           ready=bool(lines) and not any(line["problem"] for line in lines))


@shop.post("/carrinho/adicionar/<dbid:product_id>")
def add_to_cart(product_id):
    filters = catalog_filters()
    quantity = request.form.get("quantidade", "")
    selection = request.form.get("variante_id", "")
    try:
        update_session_cart(services.add_product_to_cart(
            session.get(CART_SESSION_KEY, {}), product_id, selection, quantity,
        ))
    except ValidationError as error:
        product = services.catalog_product(product_id)
        if product:
            return render_product(product, filters, error=error, quantity=quantity, selection=selection), 422
        flash(str(error), "error")
        return redirect(url_for("shop.catalog", **filters), code=303)
    added_quantity = int(quantity)
    message = (
        "1 unidade adicionada ao carrinho."
        if added_quantity == 1
        else f"{added_quantity} unidades adicionadas ao carrinho."
    )
    flash(message, "success")
    return redirect(url_for("shop.product_detail", product_id=product_id, **filters), code=303)


@shop.post("/carrinho/<dbid:variant_id>")
def update_cart(variant_id):
    contents = session.get(CART_SESSION_KEY, {})
    if str(variant_id) not in contents:
        abort(404)
    action = request.form.get("acao")
    if action == "remover":
        update_session_cart({key: value for key, value in contents.items() if key != str(variant_id)})
    elif action == "atualizar":
        try:
            update_session_cart(services.change_cart(contents, variant_id, request.form.get("quantidade", "")))
        except ValidationError as error:
            flash(str(error), "error")
    else:
        abort(404)
    return redirect(url_for("shop.cart"), code=303)


@shop.route("/finalizar", methods=["GET", "POST"])
@auth.roles_required(accounts.BUYER, checkout=True)
def checkout():
    contents = session.get(CART_SESSION_KEY, {})
    saved = session.get("checkout", {})
    if request.method == "POST":
        token = request.form.get("confirmacao", "")
        try:
            order_id = services.confirm_order(
                g.user["id"], contents, token, saved.get("quote") if saved.get("token") == token else None
            )
        except ValidationError as error:
            flash(str(error), "error")
            return redirect(url_for("shop.checkout"), code=303)
        if saved.get("token") == token:
            update_session_cart({})
        flash("Encomenda confirmada. Consulte o estado no seu histórico.", "success")
        return redirect(url_for("shop.order_detail", order_id=order_id), code=303)

    lines, total = services.cart_summary(contents)
    if not lines or any(line["problem"] for line in lines):
        flash("Reveja o carrinho antes de finalizar a encomenda.", "error")
        return redirect(url_for("shop.cart"))
    quote = services.cart_quote(lines)
    if saved.get("quote") != quote:
        saved = {"quote": quote, "token": uuid4().hex}
        session["checkout"] = saved
    return render_template("finalizar.html", lines=lines, total=total, confirmation=saved["token"])


@shop.get("/encomendas")
@auth.roles_required(accounts.BUYER)
def history():
    return render_template("encomendas.html", orders=services.orders(g.user["id"]), admin_view=False)


@shop.get("/encomendas/<dbid:order_id>")
@auth.roles_required(accounts.BUYER)
def order_detail(order_id):
    result = services.order_details(order_id, buyer_id=g.user["id"])
    if not result:
        abort(404)
    order, lines = result
    return render_template("encomenda.html", order=order, lines=lines, admin_view=False)
