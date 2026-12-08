from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

from . import accounts, services
from .auth import roles_required
from .validation import ValidationError

admin = Blueprint("admin", __name__, url_prefix="/gestao")


@admin.before_request
@roles_required(*accounts.STAFF)
def protect_management():
    """Confirma as permissões antes de qualquer operação de gestão."""


@admin.get("/")
def dashboard():
    return render_template("gestao/painel.html", stats=services.dashboard_stats())


@admin.get("/categorias")
def category_list():
    return render_template("gestao/categorias.html", categories=services.categories())


def confirmed_active(existing):
    active = request.form.get("ativo") == "1"
    if existing and existing["ativo"] and not active and request.form.get("confirmar") != "1":
        raise ValidationError("Confirme a desativação para guardar esta alteração.", "confirmar")
    return active


@admin.route("/categorias/nova", methods=["GET", "POST"])
@admin.route("/categorias/<dbid:category_id>", methods=["GET", "POST"])
def category_form(category_id=None):
    existing = services.category(category_id) if category_id is not None else None
    if category_id is not None and existing is None:
        abort(404)
    values = dict(existing) if existing else {"ativo": True}
    error = None
    if request.method == "POST":
        values = request.form.to_dict()
        try:
            services.save_category(
                values.get("nome", ""), values.get("descricao", ""), confirmed_active(existing), category_id,
            )
        except ValidationError as exc:
            error = exc
        else:
            flash("Categoria guardada.", "success")
            return redirect(url_for("admin.category_list"), code=303)
    return render_template("gestao/categoria_form.html", existing=existing, values=values, error=error), (
        422 if error else 200
    )


@admin.get("/produtos")
def product_list():
    return render_template("gestao/produtos.html", products=services.products())


@admin.route("/produtos/novo", methods=["GET", "POST"])
@admin.route("/produtos/<dbid:product_id>", methods=["GET", "POST"])
def product_form(product_id=None):
    existing = services.product(product_id) if product_id is not None else None
    if product_id is not None and existing is None:
        abort(404)
    categories = [
        category for category in services.categories()
        if category["ativo"] or (existing and category["id"] == existing["categoria_id"])
    ]
    values = dict(existing) if existing else {"ativo": True, "stock": 0}
    if existing:
        euros, cents = divmod(existing["preco_centimos"], 100)
        values["preco"] = f"{euros},{cents:02d}"
    error = None
    if request.method == "POST":
        values = request.form.to_dict()
        try:
            initial_stock = values.get("stock", "") if existing is None else None
            services.save_product(
                values.get("nome", ""), values.get("descricao", ""), values.get("categoria_id", ""),
                values.get("preco", ""), initial_stock, confirmed_active(existing),
                upload=request.files.get("imagem"), product_id=product_id,
                expected_revision=request.form.get("revisao", type=int),
            )
        except ValidationError as exc:
            if exc.field == "revisao":
                flash(str(exc), "error")
                return redirect(url_for("admin.product_form", product_id=product_id), code=303)
            error = exc
        else:
            flash("Produto guardado.", "success")
            return redirect(url_for("admin.product_list"), code=303)
    return render_template("gestao/produto_form.html", existing=existing, categories=categories,
                           values=values, error=error), (422 if error else 200)


@admin.get("/produtos/<dbid:product_id>/variantes")
def variant_list(product_id):
    product = services.product(product_id)
    if product is None:
        abort(404)
    return render_template("gestao/variantes.html", product=product, variants=services.product_variants(product_id))


@admin.route("/produtos/<dbid:product_id>/variantes/nova", methods=["GET", "POST"])
@admin.route("/produtos/<dbid:product_id>/variantes/<dbid:variant_id>", methods=["GET", "POST"])
def variant_form(product_id, variant_id=None):
    product = services.product(product_id)
    if product is None:
        abort(404)
    existing = None
    if variant_id is not None:
        existing = services.product_variant(product_id, variant_id)
        if existing is None:
            abort(404)

    values = dict(existing) if existing else {"ativo": True, "stock": 0}
    error = None
    if request.method == "POST":
        values = request.form.to_dict()
        try:
            services.save_variant(
                product_id, values.get("tamanho"), values.get("cor"), values.get("stock", ""),
                confirmed_active(existing), variant_id, request.form.get("revisao", type=int),
            )
        except ValidationError as exc:
            if exc.field == "revisao":
                flash(str(exc), "error")
                return redirect(url_for("admin.variant_form", product_id=product_id, variant_id=variant_id), code=303)
            error = exc
        else:
            flash("Variante guardada.", "success")
            return redirect(url_for("admin.variant_list", product_id=product_id), code=303)
    return render_template(
        "gestao/variante_form.html", product=product, existing=existing, values=values,
        error=error, attribute_limit=services.VARIANT_ATTRIBUTE_LIMIT,
    ), (422 if error else 200)


@admin.get("/encomendas")
def order_list():
    return render_template("encomendas.html", orders=services.orders(), admin_view=True)


@admin.route("/encomendas/<dbid:order_id>", methods=["GET", "POST"])
def order_detail(order_id):
    if request.method == "POST":
        status = request.form.get("estado")
        try:
            if status == "cancelada" and request.form.get("confirmar") != "1":
                raise ValidationError("Confirme que pretende cancelar a encomenda.")
            services.change_order_status(order_id, status)
        except ValidationError as error:
            flash(str(error), "error")
        else:
            flash("Estado da encomenda atualizado.", "success")
        return redirect(url_for("admin.order_detail", order_id=order_id), code=303)

    result = services.order_details(order_id)
    if not result:
        abort(404)
    order, lines = result
    return render_template("encomenda.html", order=order, lines=lines, admin_view=True,
                           next_states=services.TRANSITIONS[order["estado"]])


@admin.get("/administradores")
@roles_required(accounts.ROOT)
def administrator_list():
    return render_template("gestao/administradores.html", administrators=accounts.administrators())


@admin.route("/administradores/novo", methods=["GET", "POST"])
@admin.route("/administradores/<dbid:user_id>", methods=["GET", "POST"])
@roles_required(accounts.ROOT)
def administrator_form(user_id=None):
    existing = accounts.get_administrator(user_id) if user_id is not None else None
    if user_id is not None and existing is None:
        abort(404)
    values = {"email": existing["email"], "ativo": existing["ativo"]} if existing else {}
    error = None
    if request.method == "POST":
        values = {"email": request.form.get("email", ""), "ativo": request.form.get("ativo")}
        try:
            password = request.form.get("password", "")
            if password != request.form.get("confirmation", ""):
                raise ValidationError("As palavras-passe devem ser iguais.", "confirmation")
            active = confirmed_active(existing) if existing else True
            accounts.save_administrator(g.user["id"], values["email"], password, active, user_id)
        except ValidationError as exc:
            error = exc
        else:
            flash("Conta de administrador guardada.", "success")
            return redirect(url_for("admin.administrator_list"), code=303)
    return render_template("gestao/administrador_form.html", existing=existing, values=values, error=error), (
        422 if error else 200
    )
