-- Esquema original. Em instalações novas, init_db aplica a migração de variantes
-- dentro desta transação antes de confirmar a inicialização.
BEGIN IMMEDIATE;

CREATE TABLE IF NOT EXISTS utilizadores (
    id INTEGER PRIMARY KEY,
    email TEXT NOT NULL UNIQUE COLLATE NOCASE,
    password_hash TEXT NOT NULL,
    perfil TEXT NOT NULL CHECK (perfil IN ('root', 'administrador', 'comprador')),
    ativo INTEGER NOT NULL DEFAULT 1 CHECK (ativo IN (0, 1)),
    versao_sessao INTEGER NOT NULL DEFAULT 0 CHECK (versao_sessao >= 0)
) STRICT;

CREATE UNIQUE INDEX IF NOT EXISTS uma_conta_root ON utilizadores (perfil) WHERE perfil = 'root';

CREATE TABLE IF NOT EXISTS categorias (
    id INTEGER PRIMARY KEY,
    nome TEXT NOT NULL UNIQUE COLLATE NOCASE CHECK (length(trim(nome)) > 0),
    descricao TEXT NOT NULL,
    ativo INTEGER NOT NULL DEFAULT 1 CHECK (ativo IN (0, 1))
) STRICT;

CREATE TABLE IF NOT EXISTS produtos (
    id INTEGER PRIMARY KEY,
    nome TEXT NOT NULL COLLATE NOCASE CHECK (length(trim(nome)) > 0),
    descricao TEXT NOT NULL,
    categoria_id INTEGER NOT NULL REFERENCES categorias (id),
    preco_centimos INTEGER NOT NULL CHECK (preco_centimos BETWEEN 0 AND 99999999),
    stock INTEGER NOT NULL CHECK (stock >= 0),
    imagem TEXT,
    ativo INTEGER NOT NULL DEFAULT 1 CHECK (ativo IN (0, 1)),
    revisao INTEGER NOT NULL DEFAULT 0 CHECK (revisao >= 0),
    UNIQUE (categoria_id, nome)
) STRICT;

CREATE TABLE IF NOT EXISTS encomendas (
    id INTEGER PRIMARY KEY,
    comprador_id INTEGER NOT NULL REFERENCES utilizadores (id),
    criada_em TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    estado TEXT NOT NULL DEFAULT 'pendente'
        CHECK (estado IN ('pendente', 'em_preparacao', 'enviada', 'cancelada')),
    total_centimos INTEGER NOT NULL CHECK (total_centimos >= 0),
    token_confirmacao TEXT NOT NULL,
    UNIQUE (comprador_id, token_confirmacao)
) STRICT;

CREATE TABLE IF NOT EXISTS linhas_encomenda (
    encomenda_id INTEGER NOT NULL REFERENCES encomendas (id),
    produto_id INTEGER NOT NULL REFERENCES produtos (id),
    nome_produto TEXT NOT NULL,
    quantidade INTEGER NOT NULL CHECK (quantidade > 0),
    preco_unitario_centimos INTEGER NOT NULL CHECK (preco_unitario_centimos >= 0),
    subtotal_centimos INTEGER GENERATED ALWAYS AS (quantidade * preco_unitario_centimos) STORED,
    PRIMARY KEY (encomenda_id, produto_id)
) STRICT;

CREATE TABLE IF NOT EXISTS cargas_demo (
    versao INTEGER PRIMARY KEY
) STRICT;
