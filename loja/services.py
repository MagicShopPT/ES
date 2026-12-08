import re

from . import accounts, images, repository as repo
from .database import transaction
from .validation import ValidationError, description_text, price_cents, required_text, whole_number

MAX_CART_LINES = 30
MAX_QUANTITY = 1_000_000
CATALOG_SEARCH_LIMIT = 120
DEFAULT_CATALOG_SORT = "nome"
CATALOG_SORT_OPTIONS = {
    "nome": "Nome A–Z",
    "preco_asc": "Preço crescente",
    "preco_desc": "Preço decrescente",
    "recentes": "Mais recentes",
}
ORDER_LABELS = {
    "pendente": "Pendente",
    "em_preparacao": "Em preparação",
    "enviada": "Enviada",
    "cancelada": "Cancelada",
}
TRANSITIONS = {
    "pendente": ("em_preparacao", "cancelada"),
    "em_preparacao": ("enviada", "cancelada"),
    "enviada": (),
    "cancelada": (),
}


def validate_catalog_query(search, sort):
    search = search.strip()
    if len(search) > CATALOG_SEARCH_LIMIT or "\x00" in search:
        raise ValidationError(f"Indique um nome de produto com até {CATALOG_SEARCH_LIMIT} caracteres.", "q")
    if sort and sort not in CATALOG_SORT_OPTIONS:
        raise ValidationError("Selecione uma opção de ordenação do catálogo.", "ordem")
    return search, sort


def catalog(category_id=None, *, search="", sort=None):
    return repo.public_products(category_id, search=search, sort=sort)


def catalog_categories():
    return repo.categories(only_active=True)


def dashboard_stats():
    return repo.dashboard_stats()


def featured_products():
    result = {}
    for product in catalog():
        result.setdefault(product["categoria_id"], product)
        if len(result) == 3:
            break
    return list(result.values())


def publicly_available(product):
    return bool(product and product["ativo"] and product["categoria_ativa"])


def catalog_product(product_id):
    product = repo.product(product_id)
    return product if publicly_available(product) else None


def categories():
    return repo.categories()


def category(category_id):
    return repo.category(category_id)


def products():
    return repo.all_products()


def product(product_id):
    return repo.product(product_id)


def save_category(name, description, active, category_id=None):
    name = required_text(name, "um nome", "nome", 80)
    description = description_text(description)
    with transaction():
        duplicate = repo.category_by_name(name)
        if duplicate and duplicate["id"] != category_id:
            raise ValidationError("Já existe uma categoria com este nome.", "nome")
        if category_id is None:
            return repo.insert_category(name, description, active)
        if not repo.category(category_id):
            raise ValidationError("A categoria não existe.")
        repo.update_category(category_id, name, description, active)
        return category_id


def save_product(name, description, category_id, price, stock, active, upload=None,
                 product_id=None, expected_revision=None):
    name = required_text(name, "um nome", "nome", 120)
    description = description_text(description)
    category_id = whole_number(category_id, "categoria_id", 1)
    cents = price_cents(price)
    stock = whole_number(stock, "stock")
    new_image = previous_image = None
    try:
        with transaction():
            existing = repo.product(product_id) if product_id is not None else None
            if product_id is not None and existing is None:
                raise ValidationError("O produto não existe.")
            if existing and existing["revisao"] != expected_revision:
                raise ValidationError("O produto foi atualizado entretanto. Reveja os dados.", "revisao")
            category = repo.category(category_id)
            keeping_category = existing and existing["categoria_id"] == category_id
            reactivating = existing and active and not existing["ativo"]
            if not category or (not category["ativo"] and (not keeping_category or reactivating)):
                raise ValidationError("Selecione uma categoria ativa.", "categoria_id")
            duplicate = repo.product_by_name(category_id, name)
            if duplicate and duplicate["id"] != product_id:
                raise ValidationError("Já existe um produto com este nome na categoria.", "nome")
            previous_image = existing["imagem"] if existing else None
            if upload and upload.filename:
                new_image = images.save_upload(upload)
            values = (category_id, name, description, cents, stock, new_image or previous_image, active)
            if existing is None:
                product_id = repo.insert_product(*values)
            else:
                repo.update_product(product_id, *values)
    except BaseException:
        images.discard_upload(new_image)
        raise
    if new_image is not None:
        images.discard_upload(previous_image)
    return product_id


def stock_problem(product, quantity):
    if not product:
        return "O produto já não existe."
    if not publicly_available(product):
        return f"«{product['nome']}» já não está disponível."
    if quantity > product["stock"]:
        return f"Stock insuficiente para «{product['nome']}» ({product['stock']} disponíveis)."
    return None


def change_cart(cart, product_id, quantity, *, add=False):
    quantity = whole_number(quantity, "quantidade", 1, MAX_QUANTITY)
    product_key = str(product_id)
    if len(cart) >= MAX_CART_LINES and product_key not in cart:
        raise ValidationError(f"O carrinho pode conter até {MAX_CART_LINES} produtos diferentes.")
    if add:
        quantity = whole_number(quantity + cart.get(product_key, 0), "quantidade", 1, MAX_QUANTITY)
    problem = stock_problem(repo.product(product_id), quantity)
    if problem:
        raise ValidationError(problem, "quantidade")
    return {**cart, product_key: quantity}


def cart_summary(cart):
    lines = []
    for key, value in sorted(cart.items(), key=lambda item: int(item[0])):
        product_id = int(key)
        quantity = whole_number(value, "quantidade", 1, MAX_QUANTITY)
        product = repo.product(product_id)
        lines.append({
            "id": product_id,
            "product": product,
            "quantity": quantity,
            "problem": stock_problem(product, quantity),
            "subtotal": product["preco_centimos"] * quantity if product else 0,
        })
    return lines, sum(line["subtotal"] for line in lines)


def cart_quote(lines):
    return [[line["id"], line["quantity"], line["product"]["preco_centimos"]] for line in lines]


def confirm_order(buyer_id, cart, token, quote):
    if not re.fullmatch(r"[0-9a-f]{32}", token):
        raise ValidationError("Volte a rever a encomenda antes de a confirmar.")

    with transaction():
        buyer = accounts.active_user(buyer_id)
        if not buyer or buyer["perfil"] != accounts.BUYER:
            raise PermissionError("A confirmação exige uma conta de comprador ativa.")

        existing = repo.order_by_token(buyer_id, token)
        if existing:
            return existing["id"]
        if not cart or len(cart) > MAX_CART_LINES or quote is None:
            raise ValidationError("Volte a rever o carrinho antes de confirmar a encomenda.")

        lines, total = cart_summary(cart)
        for line in lines:
            if line["problem"]:
                raise ValidationError(line["problem"])
        if quote != cart_quote(lines):
            raise ValidationError("O preço ou as quantidades mudaram. Reveja a sua encomenda.")

        order_id = repo.insert_order(buyer_id, total, token)
        for line in lines:
            product = line["product"]
            if not repo.take_stock(product["id"], line["quantity"]):
                raise ValidationError("O stock mudou. Reveja a sua encomenda.")
            repo.insert_order_line(
                order_id, product["id"], product["nome"], line["quantity"], product["preco_centimos"]
            )
        return order_id


def orders(buyer_id=None):
    return repo.orders(buyer_id)


def order_details(order_id, buyer_id=None):
    order = repo.order(order_id)
    if not order or (buyer_id is not None and order["comprador_id"] != buyer_id):
        return None
    return order, repo.order_lines(order_id)


def change_order_status(order_id, new_status):
    with transaction():
        order = repo.order(order_id)
        if not order:
            raise ValidationError("A encomenda não existe.")
        if new_status not in TRANSITIONS[order["estado"]]:
            raise ValidationError("Esta mudança de estado já não é permitida.")
        if new_status == "cancelada":
            for line in repo.order_lines(order_id):
                repo.restore_stock(line["produto_id"], line["quantidade"])
        repo.update_order_status(order_id, new_status)
