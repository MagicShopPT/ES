import io
import re
from html import unescape
from pathlib import Path

import pytest
from PIL import Image

from loja import accounts, repository, services
from loja.database import transaction


def hidden(response, field="csrf_token"):
    assert response.status_code == 200
    return re.search(rf'name="{field}" value="([^"]+)"', response.get_data(as_text=True)).group(1)


def form(client, path, **data):
    return client.post(path, data={"csrf_token": hidden(client.get(path)), **data})


def login(client, email, password, path="/entrar"):
    return form(client, path, email=email, password=password)


def register(client, email, password, path="/registo", **extra):
    return form(client, path, email=email, password=password, confirmation=password, **extra)


def test_paginas_publicas_e_filtros(client):
    assert "Em destaque" in client.get("/").get_data(as_text=True)
    catalog = client.get("/catalogo")
    assert catalog.status_code == 200
    assert catalog.get_data(as_text=True).count('class="product-card"') == 12
    filtered = client.get("/catalogo?categoria=2")
    assert filtered.get_data(as_text=True).count('class="product-card"') == 2
    assert "Boné Estrela do Norte" in filtered.get_data(as_text=True)
    assert "24,90 €" in client.get("/produtos/1").get_data(as_text=True)
    assert client.get("/produtos/9999").status_code == 404
    assert client.get("/produtos/9999999999999999999").status_code == 404
    assert client.get("/catalogo?categoria=9999999999999999999").status_code == 404
    assert client.get("/static/css/loja.css").status_code == 200
    assert client.get("/static/img/colecao.webp").status_code == 200


@pytest.mark.parametrize("term", ["Estrela do Norte", "  bOnÉ eStReLa  ", "BONE\u0301 ESTRELA"])
def test_pesquisa_catalogo_por_nome_sem_distinguir_maiusculas(client, term):
    response = client.get("/catalogo", query_string={"q": term})
    assert response.status_code == 200
    assert re.findall(r"<h3>(.*?)</h3>", response.get_data(as_text=True)) == ["Boné Estrela do Norte"]


@pytest.mark.parametrize("term", ["artigo inexistente", "sarja", "%", "_"])
def test_pesquisa_catalogo_sem_resultados(client, term):
    response = client.get("/catalogo", query_string={"q": term})
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert "Não foram encontrados produtos." in html
    assert 'class="product-card"' not in html


def test_pesquisa_com_categoria_e_preservacao_dos_filtros(client):
    response = client.get("/catalogo", query_string={"q": "Lua", "categoria": 2, "ordem": "preco_desc"})
    assert response.status_code == 200
    html = unescape(response.get_data(as_text=True))
    assert re.findall(r"<h3>(.*?)</h3>", html) == ["Boné Lua de Bronze"]
    assert '<input type="hidden" name="categoria" value="2">' in html
    assert 'type="search" value="Lua"' in html
    assert '<option value="preco_desc" selected>' in html
    assert 'href="/catalogo?q=Lua&ordem=preco_desc">Todos</a>' in html
    assert 'href="/catalogo?q=Lua&categoria=1&ordem=preco_desc">T-shirts</a>' in html

    detail_path = "/produtos/4?q=Lua&categoria=2&ordem=preco_desc"
    assert f'href="{detail_path}"' in html
    detail = client.get(detail_path)
    assert detail.status_code == 200
    html = unescape(detail.get_data(as_text=True))
    assert 'href="/catalogo?q=Lua&categoria=2&ordem=preco_desc">Catálogo</a>' in html
    form_path = "/carrinho/adicionar/4?q=Lua&categoria=2&ordem=preco_desc"
    assert f'action="{form_path}"' in html

    invalid = client.post(form_path, data={"csrf_token": hidden(detail), "quantidade": "0"})
    assert invalid.status_code == 422
    assert f'action="{form_path}"' in unescape(invalid.get_data(as_text=True))


@pytest.mark.parametrize(("sort", "expected"), [
    ("preco_asc", [7, 8, 11, 12, 5, 6, 3, 4, 1, 2, 9, 10]),
    ("preco_desc", [9, 10, 1, 2, 3, 4, 5, 6, 11, 12, 7, 8]),
    ("recentes", list(range(12, 0, -1))),
])
def test_ordenacao_catalogo(client, sort, expected):
    response = client.get("/catalogo", query_string={"ordem": sort})
    assert response.status_code == 200
    product_ids = re.findall(r'class="product-link" href="/produtos/(\d+)', response.get_data(as_text=True))
    assert [int(product_id) for product_id in product_ids] == expected


def test_ordenacao_alfabetica_catalogo(app, client):
    with app.app_context():
        services.save_product("Álbum de coleção", "", 2, "12", 4, True)
        services.save_product("zéfiro", "", 2, "14", 4, True)
    expected = ["Álbum de coleção", "Boné Estrela do Norte", "Boné Lua de Bronze", "zéfiro"]
    for query in ({"categoria": 2}, {"categoria": 2, "ordem": "nome"}):
        response = client.get("/catalogo", query_string=query)
        assert response.status_code == 200
        assert re.findall(r"<h3>(.*?)</h3>", response.get_data(as_text=True)) == expected


@pytest.mark.parametrize(("query", "status"), [
    ({"categoria": "bonés"}, 404),
    ({"categoria": 0}, 404),
    ({"categoria": "9" * 50}, 404),
    ({"ordem": "aleatoria"}, 400),
    ({"q": "a" * 121}, 400),
    ({"q": "boné\x00"}, 400),
])
def test_catalogo_rejeita_parametros_invalidos(client, query, status):
    assert client.get("/catalogo", query_string=query).status_code == status


def test_pesquisa_catalogo_exclui_produtos_e_categorias_inativos(app, client):
    with app.app_context():
        services.save_product("Boné desativado", "", 2, "12", 6, False)
        category_id = services.save_category("Acessórios", "", True)
        services.save_product("Boné de treino", "", category_id, "14", 3, True)
        services.save_category("Acessórios", "", False, category_id)

    response = client.get("/catalogo", query_string={"q": "Boné"})
    assert response.status_code == 200
    assert re.findall(r"<h3>(.*?)</h3>", response.get_data(as_text=True)) == [
        "Boné Estrela do Norte", "Boné Lua de Bronze",
    ]


def test_percurso_do_comprador_e_historico_privado(app, client, password):
    detail = client.get("/produtos/1")
    csrf = hidden(detail)
    invalid = client.post("/carrinho/adicionar/1", data={"csrf_token": csrf, "quantidade": "2.5"})
    assert invalid.status_code == 422
    assert 'id="quantidade-erro"' in invalid.get_data(as_text=True)
    response = client.post("/carrinho/adicionar/1", data={"csrf_token": csrf, "quantidade": 2})
    assert response.status_code == 303
    assert "49,80 €" in client.get("/carrinho").get_data(as_text=True)

    assert "/entrar?destino=finalizar" in client.get("/finalizar").location
    assert client.post("/finalizar", data={"csrf_token": csrf}).status_code == 403
    response = register(client, "comprador@example.test", password, "/registo?destino=finalizar", perfil="root")
    assert "/entrar?destino=finalizar" in response.location
    assert login(client, "comprador@example.test", password, path="/entrar?destino=finalizar").location == "/finalizar"
    review = client.get("/finalizar")
    assert "Confirmar encomenda sem pagamento online" in review.get_data(as_text=True)
    confirmation = hidden(review, "confirmacao")
    data = {"csrf_token": hidden(review), "confirmacao": confirmation}
    order = client.post("/finalizar", data=data)
    assert order.location == "/encomendas/1"
    assert client.post("/finalizar", data=data).location == order.location
    detail = client.get(order.location).get_data(as_text=True)
    assert "Pendente" in detail
    assert "49,80 €" in detail
    assert "Encomenda #1" in client.get("/encomendas").get_data(as_text=True)
    assert "O seu carrinho está vazio." in client.get("/carrinho").get_data(as_text=True)
    assert client.get("/gestao/").status_code == 403
    assert client.post("/sair", data={"csrf_token": hidden(client.get("/"))}).status_code == 303
    assert client.get("/encomendas/1").location == "/entrar"

    other = app.test_client()
    assert register(other, "outro@example.test", password).status_code == 303
    assert login(other, "outro@example.test", password).status_code == 303
    assert other.get("/encomendas/1").status_code == 404
    with app.app_context():
        assert len(services.orders()) == 1
        assert accounts.authenticate("comprador@example.test", password)["perfil"] == accounts.BUYER


def test_confirmacao_exige_csrf_mesmo_com_token_de_encomenda_valido(app, client, password):
    with app.app_context():
        buyer = accounts.register_buyer("comprador@example.test", password)

    assert login(client, "comprador@example.test", password).status_code == 303
    detail = client.get("/produtos/1")
    assert client.post("/carrinho/adicionar/1", data={"csrf_token": hidden(detail), "quantidade": "2"}).status_code == 303
    review = client.get("/finalizar")
    response = client.post("/finalizar", data={"confirmacao": hidden(review, "confirmacao")})
    assert response.status_code == 400
    with app.app_context():
        assert services.orders(buyer) == []
        assert repository.variant(1)["stock"] == 18


def test_edicao_remocao_e_protecao_csrf(client):
    assert client.post("/carrinho/adicionar/1", data={"quantidade": 1}).status_code == 400
    assert client.post("/sair", data={"csrf_token": "inválido"}).status_code == 400
    assert client.get("/sair").status_code == 405
    csrf = hidden(client.get("/produtos/1"))
    assert client.post("/carrinho/adicionar/1", data={"csrf_token": csrf, "quantidade": 1}).status_code == 303
    response = client.post("/carrinho/1", data={"csrf_token": csrf, "acao": "atualizar", "quantidade": 3})
    assert response.status_code == 303
    assert "74,70 €" in client.get("/carrinho").get_data(as_text=True)
    response = client.post("/carrinho/1", data={"csrf_token": csrf, "acao": "remover", "quantidade": ""})
    assert response.status_code == 303
    assert "O seu carrinho está vazio." in client.get("/carrinho").get_data(as_text=True)


def test_root_cli_e_permissoes_de_administracao(app, client, password):
    runner = app.test_cli_runner()
    result = runner.invoke(args=["create-root"], input=f"root@example.test\n{password}\n{password}\n")
    assert result.exit_code == 0, result.output
    assert password not in result.output
    duplicate = runner.invoke(args=["create-root", "--email", "other@example.test"], input=f"{password}\n{password}\n")
    assert duplicate.exit_code != 0
    assert "Já existe uma conta Root" in duplicate.output
    assert client.get("/gestao/administradores").location == "/entrar"
    assert login(client, "root@example.test", password).location == "/gestao/"
    assert client.get("/gestao/administradores").status_code == 200
    assert client.get("/gestao/produtos").status_code == 200
    assert client.get("/gestao/categorias").status_code == 200
    assert client.get("/gestao/encomendas").status_code == 200
    response = form(client, "/gestao/administradores/novo", email="admin@example.test",
                    password=password, confirmation=password)
    assert response.location == "/gestao/administradores"
    assert client.get("/gestao/administradores/1").status_code == 404

    admin = app.test_client()
    assert login(admin, "admin@example.test", password).location == "/gestao/"
    assert admin.get("/gestao/produtos").status_code == 200
    assert admin.get("/gestao/administradores").status_code == 403
    assert admin.post("/gestao/administradores/novo", data={"csrf_token": hidden(admin.get("/gestao/produtos"))}).status_code == 403

    edit = "/gestao/administradores/2"
    response = form(client, edit, email="admin@example.test")
    assert response.status_code == 422
    assert "Confirme a desativação" in response.get_data(as_text=True)
    assert form(client, edit, email="admin@example.test", confirmar="1").status_code == 303
    assert admin.get("/gestao/").location == "/entrar"
    assert login(admin, "admin@example.test", password).status_code == 422
    assert form(client, edit, email="operador@example.test", ativo="1").status_code == 303
    assert login(admin, "operador@example.test", password).status_code == 303


def test_painel_root_sem_produtos_ou_encomendas(empty_app, password):
    with empty_app.app_context():
        accounts.create_root("root@example.test", password)

    root = empty_app.test_client()
    assert login(root, "root@example.test", password).location == "/gestao/"
    response = root.get("/gestao/")
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert '<dd id="active-products">0</dd>' in html
    assert '<dd id="pending-orders">0</dd>' in html
    assert '<dd id="low-stock">0</dd>' in html
    assert '<dd id="order-total">0,00 €</dd>' in html
    for path in ("categorias", "produtos", "encomendas", "administradores"):
        assert f'href="/gestao/{path}"' in html


def test_painel_administrador_conta_produtos_stock_e_encomendas(empty_app, password):
    with empty_app.app_context():
        root = accounts.create_root("root@example.test", password)
        accounts.save_administrator(root, "admin@example.test", password)
        buyer = accounts.register_buyer("comprador@example.test", password)
        category = services.save_category("Acessórios", "", True)
        limited = services.save_product("Stock no limite", "", category, "10", 5, True)
        services.save_variant(limited, "M", "", 4, True)
        services.save_variant(limited, "L", "", 0, False)
        archived_category = services.save_category("Categoria arquivada", "", True)
        services.save_product("Produto em categoria inativa", "", archived_category, "10", 0, True)
        services.save_category("Categoria arquivada", "", False, archived_category)
        for name, stock, active in (
            ("Esgotado", 0, True),
            ("Stock acima do limite", 6, True),
            ("Ativo com stock", 12, True),
            ("Inativo em stock reduzido", 4, False),
            ("Inativo com stock", 10, False),
        ):
            services.save_product(name, "", category, "10", stock, active)
        with transaction():
            repository.insert_order(buyer, 123450, "a" * 32)
            preparation = repository.insert_order(buyer, 234, "b" * 32)
            repository.update_order_status(preparation, "em_preparacao")
            sent = repository.insert_order(buyer, 5, "c" * 32)
            repository.update_order_status(sent, "enviada")
            canceled = repository.insert_order(buyer, 9999, "d" * 32)
            repository.update_order_status(canceled, "cancelada")

    admin = empty_app.test_client()
    assert login(admin, "admin@example.test", password).location == "/gestao/"
    response = admin.get("/gestao/")
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert '<dd id="active-products">5</dd>' in html
    assert '<dd id="pending-orders">1</dd>' in html
    assert '<dd id="low-stock">3</dd>' in html
    assert "Variantes com stock reduzido" in html
    assert '<dd id="order-total">1 236,89 €</dd>' in html
    for path in ("categorias", "produtos", "encomendas"):
        assert f'href="/gestao/{path}"' in html
    assert 'href="/gestao/administradores"' not in html


def test_painel_recusa_acesso_ao_visitante_e_ao_comprador(empty_app, password):
    with empty_app.app_context():
        accounts.register_buyer("comprador@example.test", password)

    client = empty_app.test_client()
    visitor = client.get("/gestao/")
    assert visitor.status_code == 302
    assert visitor.location == "/entrar"
    assert login(client, "comprador@example.test", password).location == "/"
    buyer = client.get("/gestao/")
    assert buyer.status_code == 403
    assert 'id="order-total"' not in buyer.get_data(as_text=True)


def test_gestao_de_catalogo_e_upload_real(app, client, password):
    with app.app_context():
        root = accounts.create_root("root@example.test", password)
        accounts.save_administrator(root, "admin@example.test", password)
    assert login(client, "admin@example.test", password).status_code == 303
    category = form(client, "/gestao/categorias/nova", nome="Dados", descricao="Acessórios de jogo", ativo="1")
    assert category.location == "/gestao/categorias"
    path = "/gestao/produtos/novo"
    fields = {"nome": "Dado verde", "categoria_id": "7", "preco": "3,80", "stock": "9", "ativo": "1"}
    invalid = form(client, path, imagem=(io.BytesIO(b"nao e uma imagem"), "foto.png"), **fields)
    assert invalid.status_code == 422
    assert 'id="imagem-erro"' in invalid.get_data(as_text=True)
    picture = io.BytesIO()
    Image.new("RGB", (12, 12), "olive").save(picture, "PNG")
    picture.seek(0)
    assert form(client, path, imagem=(picture, "../Dado.PNG"), **fields).location == "/gestao/produtos"
    with app.app_context():
        product = services.product(13)
        filename = product["imagem"]
        assert re.fullmatch(r"[0-9a-f]{32}\.webp", filename)
        assert (Path(app.config["UPLOAD_FOLDER"]) / filename).is_file()
        assert product["preco_centimos"] == 380

    assert client.get(f"/imagens/{filename}").mimetype == "image/webp"
    assert client.get("/catalogo?categoria=7").get_data(as_text=True).count('class="product-card"') == 1
    assert client.get("/gestao/produtos/13").status_code == 200
    change = fields | {"nome": "Dado de pedra", "preco": "4,50", "revisao": "0"}
    assert form(client, "/gestao/produtos/13", **change).location == "/gestao/produtos"
    assert "4,50 €" in client.get("/produtos/13").get_data(as_text=True)
    assert form(client, "/gestao/categorias/7", nome="Dados").status_code == 422
    assert form(client, "/gestao/categorias/7", nome="Dados", confirmar="1").status_code == 303
    assert client.get("/produtos/13").status_code == 404


def test_gestao_de_encomendas_requer_confirmacao_para_cancelar(app, client, password):
    with app.app_context():
        root = accounts.create_root("root@example.test", password)
        accounts.save_administrator(root, "admin@example.test", password)
    assert register(client, "comprador@example.test", password).status_code == 303
    assert login(client, "comprador@example.test", password).status_code == 303
    csrf = hidden(client.get("/produtos/1"))
    assert client.post("/carrinho/adicionar/1", data={"csrf_token": csrf, "quantidade": "2"}).status_code == 303
    review = client.get("/finalizar")
    assert client.post("/finalizar", data={
        "csrf_token": hidden(review), "confirmacao": hidden(review, "confirmacao"),
    }).status_code == 303

    admin = app.test_client()
    assert login(admin, "admin@example.test", password).status_code == 303
    path = "/gestao/encomendas/1"
    assert form(admin, path, estado="em_preparacao").status_code == 303
    assert "Em preparação" in admin.get(path).get_data(as_text=True)
    assert form(admin, path, estado="cancelada").status_code == 303
    assert "Confirme que pretende cancelar" in admin.get(path).get_data(as_text=True)
    assert form(admin, path, estado="cancelada", confirmar="1").status_code == 303
    assert "Cancelada" in client.get("/encomendas/1").get_data(as_text=True)
    assert form(admin, path, estado="cancelada", confirmar="1").status_code == 303
    with app.app_context():
        assert services.product(1)["stock"] == 18


def test_gestao_de_variantes(app, client, password):
    with app.app_context():
        root_id = accounts.create_root("root@example.test", password)
        accounts.save_administrator(root_id, "admin@example.test", password)
        accounts.register_buyer("comprador@example.test", password)
    path = "/gestao/produtos/1/variantes"
    assert client.get(path).location == "/entrar"
    buyer = app.test_client()
    assert login(buyer, "comprador@example.test", password).location == "/"
    assert buyer.get(path).status_code == 403
    root = app.test_client()
    assert login(root, "root@example.test", password).location == "/gestao/"
    assert root.get(path).status_code == 200

    assert login(client, "admin@example.test", password).location == "/gestao/"
    assert path in client.get("/gestao/produtos/1").get_data(as_text=True)
    create = f"{path}/nova"
    fields = {"tamanho": "M", "cor": "Preta", "stock": "6", "ativo": "1"}
    assert form(client, create, **(fields | {"stock": "-1"})).status_code == 422
    assert form(client, create, **fields).location == path
    assert form(client, create, **fields).status_code == 422
    edit = f"{path}/13"
    assert client.get("/gestao/produtos/2/variantes/13").status_code == 404
    assert "M / Preta" in client.get(path).get_data(as_text=True)
    update = {"tamanho": "L", "cor": "Branca", "stock": "7", "revisao": "0"}
    assert form(client, edit, **update).status_code == 422
    assert form(client, edit, **update, confirmar="1").location == path
    saved = client.get(path).get_data(as_text=True)
    assert "L / Branca" in saved
    assert "Stock total <strong>25</strong>" in saved
    assert "Stock de variantes ativas <strong>18</strong>" in saved
    assert form(client, edit, **(update | {"revisao": "1"}), ativo="1").location == path
    with app.app_context():
        assert repository.variant(13)["ativo"] == 1
        assert services.product(1)["stock"] == 25


def test_ficha_carrinho_e_encomenda_com_variantes(app, client, password):
    with app.app_context():
        medium = services.save_variant(1, "M", "Preta", 5, True)
        large = services.save_variant(1, "L", "Preta", 3, True)
        sold_out = services.save_variant(1, "XL", "Preta", 0, True)
        inactive = services.save_variant(1, "M", "Azul", 9, False)
    path = "/carrinho/adicionar/1"
    detail = client.get("/produtos/1")
    html = detail.get_data(as_text=True)
    assert "M / Preta · 5 em stock" in html
    assert f'<option value="{sold_out}" disabled>' in html
    assert "XL / Preta · Esgotada" in html
    assert "M / Azul" not in html
    csrf = hidden(detail)
    for selection in ("", "2", str(sold_out), str(inactive)):
        assert client.post(path, data={"csrf_token": csrf, "quantidade": "1", "variante_id": selection}).status_code == 422
    for variant_id, quantity in ((medium, "2"), (large, "1")):
        added = client.post(path, data={"csrf_token": csrf, "quantidade": quantity, "variante_id": variant_id})
        assert added.status_code == 303 and added.location == "/produtos/1"

    cart = client.get("/carrinho")
    assert cart.get_data(as_text=True).count('class="cart-line"') == 2
    assert "74,70 €" in cart.get_data(as_text=True)
    assert client.post(f"/carrinho/{large}", data={
        "csrf_token": hidden(cart), "acao": "atualizar", "quantidade": "2",
    }).status_code == 303
    assert "99,60 €" in client.get("/carrinho").get_data(as_text=True)

    assert register(client, "comprador@example.test", password).status_code == 303
    assert login(client, "comprador@example.test", password).status_code == 303
    review = client.get("/finalizar")
    assert "M / Preta" in review.get_data(as_text=True)
    assert "L / Preta" in review.get_data(as_text=True)
    order = client.post("/finalizar", data={"csrf_token": hidden(review), "confirmacao": hidden(review, "confirmacao")})
    assert order.location == "/encomendas/1"
    history = client.get(order.location).get_data(as_text=True)
    assert "M / Preta" in history and "L / Preta" in history and "99,60 €" in history


def test_adicao_regressa_a_ficha_com_filtros_e_atualizacao_sem_repetir_o_post(client):
    filters = {"q": "Lua", "categoria": "2", "ordem": "preco_desc"}
    product = "/produtos/4?q=Lua&categoria=2&ordem=preco_desc"
    redirect_target = "https://example.test/"
    response = client.post(
        "/carrinho/adicionar/4",
        query_string=filters | {"next": redirect_target},
        data={"csrf_token": hidden(client.get(product)), "quantidade": "2", "next": redirect_target},
    )
    assert response.status_code == 303
    assert response.location == product
    detail = client.get(response.location)
    assert detail.status_code == 200
    html = unescape(detail.get_data(as_text=True))
    assert 'role="status">2 unidades adicionadas ao carrinho.' in html
    assert 'href="/carrinho">Ver carrinho</a>' in html
    assert 'class="cart-link" href="/carrinho">Carrinho <span>2</span>' in html
    assert 'href="/catalogo?q=Lua&categoria=2&ordem=preco_desc">Catálogo</a>' in html

    refreshed = client.get(response.location).get_data(as_text=True)
    assert 'role="status">2 unidades adicionadas ao carrinho.' not in refreshed
    assert 'class="cart-link" href="/carrinho">Carrinho <span>2</span>' in refreshed
    assert "39,00 €" in client.get("/carrinho").get_data(as_text=True)


def test_adicao_sucessiva_de_variantes_na_mesma_ficha(app, client):
    with app.app_context():
        medium = services.save_variant(1, "M", "Preta", 5, True)
        large = services.save_variant(1, "L", "Branca", 3, True)

    product = "/produtos/1"
    detail = client.get(product)
    for variant_id, quantity, message, count in (
        (medium, 2, "2 unidades adicionadas ao carrinho.", 2),
        (large, 1, "1 unidade adicionada ao carrinho.", 3),
    ):
        detail = client.post(
            "/carrinho/adicionar/1",
            data={"csrf_token": hidden(detail), "quantidade": quantity, "variante_id": variant_id},
            follow_redirects=True,
        )
        assert detail.status_code == 200
        assert [response.status_code for response in detail.history] == [303]
        assert detail.request.method == "GET" and detail.request.path == product
        html = detail.get_data(as_text=True)
        assert f'role="status">{message}' in html
        assert f'class="cart-link" href="/carrinho">Carrinho <span>{count}</span>' in html

    cart = client.get("/carrinho").get_data(as_text=True)
    assert cart.count('class="cart-line"') == 2
    assert "M / Preta" in cart and "L / Branca" in cart
    assert "74,70 €" in cart


@pytest.mark.parametrize(("active", "stock", "message"), [(False, 10, "Indisponível"), (True, 0, "Esgotado")])
def test_ficha_sem_variantes_compraveis(app, client, active, stock, message):
    with app.app_context():
        services.save_variant(1, "M", "Preta", stock, active, variant_id=1, expected_revision=0)
    response = client.get("/produtos/1")
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert message in html
    assert "Adicionar ao carrinho" not in html
    assert ("M / Preta" in html) == active


def test_ficha_mostra_variantes_esgotadas_sem_permitir_selecao(app, client):
    with app.app_context():
        services.save_variant(1, "M", "Preta", 0, True, variant_id=1, expected_revision=0)
        services.save_variant(1, "L", "Branca", 0, True)
    html = client.get("/produtos/1").get_data(as_text=True)
    assert '<select id="variante_id" name="variante_id" required disabled>' in html
    assert "M / Preta · Esgotada" in html
    assert "L / Branca · Esgotada" in html
    assert "Adicionar ao carrinho" not in html


def test_ficha_associa_stock_e_erros_ao_seletor_de_variantes(app, client):
    with app.app_context():
        medium = services.save_variant(1, "M", "Preta", 3, True)
        services.save_variant(1, "L", "Branca", 2, False)

    standard = client.get("/produtos/2").get_data(as_text=True)
    assert 'type="hidden" name="variante_id" value="2"' in standard
    assert 'id="variante_id"' not in standard

    detail = client.get("/produtos/1")
    html = detail.get_data(as_text=True)
    assert '<label for="variante_id">Variante</label>' in html
    assert 'aria-describedby="variante-stock"' in html
    assert 'id="variante-stock" class="stock-feedback" role="status"' in html
    assert f'<option value="{medium}" data-stock="3">' in html
    assert "1 variante inativa indisponível para compra" in html

    invalid = client.post("/carrinho/adicionar/1", data={"csrf_token": hidden(detail), "quantidade": "1"})
    assert invalid.status_code == 422
    assert 'aria-invalid="true" aria-describedby="variante-stock variante_id-erro"' in invalid.get_data(as_text=True)


def test_carrinho_associa_aviso_de_stock_ao_campo_quantidade(app, client):
    detail = client.get("/produtos/1")
    assert client.post("/carrinho/adicionar/1", data={"csrf_token": hidden(detail), "quantidade": "2"}).status_code == 303
    with app.app_context():
        services.save_variant(1, "", "", 1, True, variant_id=1, expected_revision=0)

    html = client.get("/carrinho").get_data(as_text=True)
    assert "Preço unitário" in html and "Subtotal" in html
    assert 'id="problema-1" role="alert"' in html
    assert 'aria-invalid="true" aria-describedby="problema-1"' in html
    assert "Stock insuficiente" in html
    assert "Finalizar encomenda" not in html


def test_gestao_lista_produtos_com_acesso_direto_as_variantes(app, client, password):
    with app.app_context():
        accounts.create_root("root@example.test", password)
    assert login(client, "root@example.test", password).location == "/gestao/"
    html = client.get("/gestao/produtos").get_data(as_text=True)
    assert 'role="table" aria-label="Produtos"' in html
    assert '<th scope="col" role="columnheader">Stock ativo</th>' in html
    assert '<span class="cell-label" aria-hidden="true">Stock ativo</span>' in html
    assert 'href="/gestao/produtos/1/variantes"' in html


def test_carrinho_anterior_recupera_variante_padrao(client):
    with client.session_transaction() as session:
        session["cart"] = {"1": 2}
        session["checkout"] = {"token": "anterior"}
    cart = client.get("/carrinho")
    assert "49,80 €" in cart.get_data(as_text=True)
    with client.session_transaction() as session:
        assert "cart" not in session
        assert "checkout" not in session
        assert session["variant_cart"] == {"1": 2}
