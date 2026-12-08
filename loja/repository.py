from .database import connection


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
        f"""SELECT p.*, c.nome AS categoria_nome, c.ativo AS categoria_ativa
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
        """SELECT product_stats.active_products, product_stats.low_stock,
                  order_stats.pending_orders, order_stats.order_total_cents
           FROM (
               SELECT COUNT(*) FILTER (WHERE ativo = 1) AS active_products,
                      COUNT(*) FILTER (WHERE stock <= 5) AS low_stock
               FROM produtos
           ) AS product_stats
           CROSS JOIN (
               SELECT COUNT(*) FILTER (WHERE estado = 'pendente') AS pending_orders,
                      COALESCE(SUM(total_centimos) FILTER (WHERE estado <> 'cancelada'), 0) AS order_total_cents
               FROM encomendas
           ) AS order_stats"""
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
    return connection().execute(
        """INSERT INTO produtos (categoria_id, nome, descricao, preco_centimos, stock, imagem, ativo)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (category_id, name, description, cents, stock, image, active),
    ).lastrowid


def product(product_id):
    return connection().execute(
        """SELECT p.*, c.nome AS categoria_nome, c.ativo AS categoria_ativa
           FROM produtos AS p JOIN categorias AS c ON p.categoria_id = c.id WHERE p.id = ?""",
        (product_id,),
    ).fetchone()


def all_products():
    return connection().execute(
        """SELECT p.*, c.nome AS categoria_nome, c.ativo AS categoria_ativa
           FROM produtos AS p JOIN categorias AS c ON p.categoria_id = c.id ORDER BY p.id"""
    ).fetchall()


def category(category_id):
    return connection().execute("SELECT * FROM categorias WHERE id = ?", (category_id,)).fetchone()


def update_category(category_id, name, description, active):
    connection().execute(
        "UPDATE categorias SET nome = ?, descricao = ?, ativo = ? WHERE id = ?",
        (name, description, active, category_id),
    )


def update_product(product_id, category_id, name, description, cents, stock, image, active):
    connection().execute(
        """UPDATE produtos SET categoria_id = ?, nome = ?, descricao = ?, preco_centimos = ?,
           stock = ?, imagem = ?, ativo = ?, revisao = revisao + 1 WHERE id = ?""",
        (category_id, name, description, cents, stock, image, active, product_id),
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
        "SELECT * FROM linhas_encomenda WHERE encomenda_id = ? ORDER BY produto_id", (order_id,)
    ).fetchall()


def insert_order(buyer_id, total, token):
    return connection().execute(
        "INSERT INTO encomendas (comprador_id, total_centimos, token_confirmacao) VALUES (?, ?, ?)",
        (buyer_id, total, token),
    ).lastrowid


def insert_order_line(order_id, product_id, name, quantity, cents):
    connection().execute(
        """INSERT INTO linhas_encomenda
           (encomenda_id, produto_id, nome_produto, quantidade, preco_unitario_centimos)
           VALUES (?, ?, ?, ?, ?)""",
        (order_id, product_id, name, quantity, cents),
    )


def take_stock(product_id, quantity):
    return connection().execute(
        "UPDATE produtos SET stock = stock - ?, revisao = revisao + 1 WHERE id = ? AND stock >= ?",
        (quantity, product_id, quantity),
    ).rowcount == 1


def restore_stock(product_id, quantity):
    connection().execute(
        "UPDATE produtos SET stock = stock + ?, revisao = revisao + 1 WHERE id = ?", (quantity, product_id)
    )


def update_order_status(order_id, status):
    connection().execute("UPDATE encomendas SET estado = ? WHERE id = ?", (status, order_id))
