from .database import connection


PRODUCT_FIELDS = """
    p.*, c.nome AS categoria_nome, c.ativo AS categoria_ativa,
    (SELECT COALESCE(SUM(v.stock), 0) FROM variantes_produto AS v
     WHERE v.produto_id = p.id AND v.ativo = 1) AS stock
"""

PUBLIC_PRODUCT_ORDER = {
    None: "p.id",
    "nome": "catalog_name_key(p.nome), p.id",
    "preco_asc": "p.preco_centimos ASC, p.id",
    "preco_desc": "p.preco_centimos DESC, p.id",
    "recentes": "p.id DESC",
}


def public_products(category_id=None, *, search="", sort=None):
    order_by = PUBLIC_PRODUCT_ORDER[sort]
    return connection().execute(
        f"""SELECT {PRODUCT_FIELDS}
           FROM produtos AS p JOIN categorias AS c ON p.categoria_id = c.id
           WHERE p.ativo = 1 AND c.ativo = 1 AND (? IS NULL OR c.id = ?)
             AND (? = '' OR instr(unicode_casefold(p.nome), unicode_casefold(?)) > 0)
           ORDER BY {order_by}""",
        (category_id, category_id, search, search),
    ).fetchall()


def categories(only_active=False):
    return connection().execute(
        "SELECT * FROM categorias WHERE ativo = 1 OR ? = 0 ORDER BY id", (only_active,)
    ).fetchall()


def dashboard_stats():
    return connection().execute(
        """SELECT
               (SELECT COUNT(*) FROM produtos WHERE ativo = 1) AS active_products,
               (SELECT COUNT(*) FROM variantes_produto AS v
                JOIN produtos AS p ON p.id = v.produto_id JOIN categorias AS c ON c.id = p.categoria_id
                WHERE v.ativo = 1 AND p.ativo = 1 AND c.ativo = 1 AND v.stock BETWEEN 0 AND 5) AS low_stock,
               COUNT(*) FILTER (WHERE estado = 'pendente') AS pending_orders,
               COALESCE(SUM(total_centimos) FILTER (WHERE estado <> 'cancelada'), 0) AS order_total_cents
           FROM encomendas"""
    ).fetchone()


def demo_loaded():
    return connection().execute("SELECT 1 FROM cargas_demo WHERE versao = 1").fetchone() is not None


def mark_demo_loaded():
    connection().execute("INSERT INTO cargas_demo (versao) VALUES (1)")


def category_by_name(name):
    return connection().execute("SELECT * FROM categorias WHERE nome = ?", (name,)).fetchone()


def insert_category(name, description, active):
    return connection().execute(
        "INSERT INTO categorias (nome, descricao, ativo) VALUES (?, ?, ?)",
        (name, description, active),
    ).lastrowid


def product_by_name(category_id, name):
    return connection().execute(
        "SELECT * FROM produtos WHERE categoria_id = ? AND nome = ?", (category_id, name)
    ).fetchone()


def insert_product(category_id, name, description, cents, stock, image, active):
    product_id = connection().execute(
        """INSERT INTO produtos (categoria_id, nome, descricao, preco_centimos, imagem, ativo)
           VALUES (?, ?, ?, ?, ?, ?)""",
        (category_id, name, description, cents, image, active),
    ).lastrowid
    insert_variant(product_id, "", "", stock, True)
    return product_id


def product(product_id):
    return connection().execute(
        f"""SELECT {PRODUCT_FIELDS}
           FROM produtos AS p JOIN categorias AS c ON p.categoria_id = c.id WHERE p.id = ?""",
        (product_id,),
    ).fetchone()


def all_products():
    return connection().execute(
        f"""SELECT {PRODUCT_FIELDS}
           FROM produtos AS p JOIN categorias AS c ON p.categoria_id = c.id ORDER BY p.id"""
    ).fetchall()


def category(category_id):
    return connection().execute("SELECT * FROM categorias WHERE id = ?", (category_id,)).fetchone()


def update_category(category_id, name, description, active):
    connection().execute(
        "UPDATE categorias SET nome = ?, descricao = ?, ativo = ? WHERE id = ?",
        (name, description, active, category_id),
    )


def update_product(product_id, category_id, name, description, cents, image, active):
    connection().execute(
        """UPDATE produtos SET categoria_id = ?, nome = ?, descricao = ?, preco_centimos = ?,
           imagem = ?, ativo = ?, revisao = revisao + 1 WHERE id = ?""",
        (category_id, name, description, cents, image, active, product_id),
    )


def touch_product(product_id):
    connection().execute("UPDATE produtos SET revisao = revisao + 1 WHERE id = ?", (product_id,))


def product_variants(product_id, only_active=False):
    return connection().execute(
        """SELECT * FROM variantes_produto WHERE produto_id = ? AND (ativo = 1 OR ? = 0)
           ORDER BY id""",
        (product_id, only_active),
    ).fetchall()


def variant(variant_id):
    return connection().execute(
        """SELECT v.*, p.nome, p.imagem, p.preco_centimos, p.ativo AS produto_ativo,
                  c.ativo AS categoria_ativa
           FROM variantes_produto AS v JOIN produtos AS p ON v.produto_id = p.id
           JOIN categorias AS c ON p.categoria_id = c.id WHERE v.id = ?""",
        (variant_id,),
    ).fetchone()


def variant_options_exist(product_id, size, color, exclude_id):
    return connection().execute(
        """SELECT 1 FROM variantes_produto
           WHERE produto_id = ? AND id IS NOT ?
             AND unicode_casefold(tamanho) = unicode_casefold(?) AND unicode_casefold(cor) = unicode_casefold(?)
           LIMIT 1""",
        (product_id, exclude_id, size, color),
    ).fetchone() is not None


def insert_variant(product_id, size, color, stock, active):
    return connection().execute(
        """INSERT INTO variantes_produto (produto_id, tamanho, cor, stock, ativo)
           VALUES (?, ?, ?, ?, ?)""",
        (product_id, size, color, stock, active),
    ).lastrowid


def update_variant(variant_id, size, color, stock, active):
    connection().execute(
        """UPDATE variantes_produto SET tamanho = ?, cor = ?, stock = ?, ativo = ?, revisao = revisao + 1
           WHERE id = ?""",
        (size, color, stock, active, variant_id),
    )


def user(user_id):
    return connection().execute("SELECT * FROM utilizadores WHERE id = ?", (user_id,)).fetchone()


def user_by_email(email):
    return connection().execute("SELECT * FROM utilizadores WHERE email = ?", (email,)).fetchone()


def user_by_role(role):
    return connection().execute("SELECT * FROM utilizadores WHERE perfil = ? LIMIT 1", (role,)).fetchone()


def administrators():
    return connection().execute(
        "SELECT id, email, ativo FROM utilizadores WHERE perfil = 'administrador' ORDER BY email"
    ).fetchall()


def insert_user(email, password_hash, role):
    return connection().execute(
        "INSERT INTO utilizadores (email, password_hash, perfil) VALUES (?, ?, ?)",
        (email, password_hash, role),
    ).lastrowid


def update_administrator(user_id, email, active, password_hash, revoke_sessions):
    connection().execute(
        """UPDATE utilizadores SET email = ?, ativo = ?, password_hash = COALESCE(?, password_hash),
           versao_sessao = versao_sessao + ? WHERE id = ? AND perfil = 'administrador'""",
        (email, active, password_hash, revoke_sessions, user_id),
    )


def orders(buyer_id=None):
    return connection().execute(
        """SELECT e.*, u.email FROM encomendas AS e
           JOIN utilizadores AS u ON u.id = e.comprador_id
           WHERE (? IS NULL OR e.comprador_id = ?) ORDER BY e.id DESC""",
        (buyer_id, buyer_id),
    ).fetchall()


def order(order_id):
    return connection().execute(
        """SELECT e.*, u.email FROM encomendas AS e
           JOIN utilizadores AS u ON u.id = e.comprador_id WHERE e.id = ?""",
        (order_id,),
    ).fetchone()


def order_by_token(buyer_id, token):
    return connection().execute(
        "SELECT id FROM encomendas WHERE comprador_id = ? AND token_confirmacao = ?",
        (buyer_id, token),
    ).fetchone()


def order_lines(order_id):
    return connection().execute(
        "SELECT * FROM linhas_encomenda WHERE encomenda_id = ? ORDER BY produto_id, variante_id", (order_id,)
    ).fetchall()


def insert_order(buyer_id, total, token):
    return connection().execute(
        "INSERT INTO encomendas (comprador_id, total_centimos, token_confirmacao) VALUES (?, ?, ?)",
        (buyer_id, total, token),
    ).lastrowid


def insert_order_line(order_id, variant, quantity):
    connection().execute(
        """INSERT INTO linhas_encomenda
           (encomenda_id, produto_id, variante_id, nome_produto, tamanho, cor, quantidade, preco_unitario_centimos)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        (order_id, variant["produto_id"], variant["id"], variant["nome"], variant["tamanho"], variant["cor"],
         quantity, variant["preco_centimos"]),
    )


def take_stock(variant_id, quantity):
    return connection().execute(
        """UPDATE variantes_produto SET stock = stock - ?, revisao = revisao + 1
           WHERE id = ? AND ativo = 1 AND stock >= ?""",
        (quantity, variant_id, quantity),
    ).rowcount == 1


def restore_stock(variant_id, quantity):
    connection().execute(
        "UPDATE variantes_produto SET stock = stock + ?, revisao = revisao + 1 WHERE id = ?",
        (quantity, variant_id),
    )


def update_order_status(order_id, status):
    connection().execute("UPDATE encomendas SET estado = ? WHERE id = ?", (status, order_id))
