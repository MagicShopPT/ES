# Premodern Portugal

Loja de demonstração de merchandising para a comunidade portuguesa de Premodern, um formato de Magic: The Gathering. Projeto do 2.º ano da Licenciatura em Informática do Instituto Superior Miguel Torga, na unidade curricular de Engenharia de Software.

A interface em português europeu funciona num monólito modular com Python 3.13, Flask 3.1, SQLite, Jinja2, HTML e CSS. As imagens dos produtos fictícios são ilustrações fotográficas originais de demonstração.

## Instalação no Windows 11

É necessário ter Python 3.13. No terminal PowerShell do Visual Studio Code, aberto na raiz do projeto, crie o ambiente virtual se ainda não existir. Depois ative-o e instale as versões fixadas no ficheiro de dependências.

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
python --version
python -m pip install -r requirements.txt
```

Se o PowerShell bloquear a ativação do ambiente virtual, substitua `python` nos comandos seguintes por `.\.venv\Scripts\python.exe`.

## Configurar a chave de desenvolvimento

Na primeira execução, gere uma chave aleatória e guarde-a em `instance/secret.key`. O comando final carrega a chave para a variável de ambiente `SECRET_KEY`, que o Flask lê ao arrancar. A pasta `instance/` está excluída do Git.

```powershell
New-Item -ItemType Directory -Force -Path instance | Out-Null
if (-not (Test-Path -LiteralPath instance\secret.key)) {
    python -c "from pathlib import Path; from secrets import token_urlsafe; Path('instance/secret.key').write_text(token_urlsafe(48), encoding='utf-8')"
}
$env:SECRET_KEY = (Get-Content -Raw -LiteralPath instance\secret.key).Trim()
```

Num novo terminal, volte a ativar o ambiente virtual e execute a última linha para reutilizar a chave. Se mudar de chave, as sessões existentes expiram.

## Inicializar a loja

```powershell
python -m flask --app app init-db
python -m flask --app app seed-demo
python -m flask --app app create-root
```

- `init-db` cria as tabelas em `instance/loja.sqlite3` e preserva os dados existentes.
- `seed-demo` carrega T-shirts, bonés, gorros, patches, playmats e pins, com dois produtos fictícios por categoria numa base de dados nova. A carga pode ser repetida sem duplicar o catálogo nem repor o stock. Este comando pode ser omitido para começar com uma loja vazia.
- `create-root` solicita um e-mail e pede a palavra-passe duas vezes sem a mostrar no terminal. Use uma palavra-passe de 12 a 128 caracteres e um e-mail fictício, por exemplo `root@example.test`. O comando aceita uma única conta Root. Entre na loja com essa conta e abra **Gestão → Administradores** para criar as restantes contas de gestão.

## Executar

```powershell
python -m flask --app app run --debug
```

Abra [a loja local](http://127.0.0.1:5000). Para experimentar uma encomenda, use **Entrar → Crie uma conta de comprador**. Pode também adicionar artigos primeiro e autenticar-se ao finalizar. Use contas e dados fictícios durante a demonstração.

## Funcionalidades implementadas

| Perfil | Operações |
| --- | --- |
| Visitante | Consultar a página inicial e cada produto. Pesquisar no catálogo por nome, filtrar por categoria e ordenar os resultados. Adicionar artigos ao carrinho, alterar quantidades e remover artigos. Registar-se como comprador ou iniciar sessão. |
| Comprador | Confirmar encomendas sem pagamento online e consultar apenas o histórico e o detalhe das próprias encomendas. |
| Administrador | Consultar os indicadores de gestão. Criar, consultar, editar, ativar e desativar categorias e produtos. Gerir stock, preços e imagens. Consultar encomendas e avançar o estado ou cancelar quando permitido. |
| Root | Efetuar as operações de gestão comercial e criar, consultar, editar, ativar e desativar contas de administrador. Pode redefinir a palavra-passe dessas contas. |

### Pesquisa no catálogo

O catálogo aceita parâmetros GET que podem ser combinados no mesmo URL, como em `/catalogo?q=lua&categoria=2&ordem=preco_asc`.

| Parâmetro | Valor |
| --- | --- |
| `q` | Parte do nome do produto, até 120 caracteres. A pesquisa ignora diferenças de maiúsculas e minúsculas e distingue acentos. |
| `categoria` | Identificador da categoria. Omita o parâmetro para pesquisar em todas as categorias ativas. |
| `ordem` | `nome` (A–Z e opção por omissão), `preco_asc`, `preco_desc` ou `recentes` (identificador decrescente). |

### Painel de gestão

Em **Gestão**, Root e Administrador podem consultar o número de produtos ativos, de encomendas pendentes e de produtos com 0 a 5 unidades em stock, incluindo os esgotados e os inativos. O total em euros corresponde à soma dos valores registados das encomendas não canceladas.

### Regras principais

- Preços e totais são inteiros em cêntimos. Cada linha da encomenda conserva o preço unitário e o nome do produto na data da compra.
- O carrinho pertence à sessão. Pode ter até 30 artigos distintos. Uma categoria inativa oculta os seus produtos. As disponibilidades e os preços são revistos na finalização e verificados de novo na confirmação.
- A confirmação cria uma encomenda **Pendente** e desconta stock na mesma transação SQLite. Uma confirmação repetida com o mesmo token devolve a encomenda já criada. A edição de um produto em gestão verifica a revisão atual para evitar sobrescrever alterações de stock entretanto registadas.
- Uma encomenda **Pendente** pode passar a **Em preparação** ou **Cancelada**. Uma encomenda **Em preparação** pode passar a **Enviada** ou **Cancelada**. **Enviada** e **Cancelada** são estados finais. A confirmação do cancelamento repõe o stock uma única vez.
- Todos os formulários POST exigem um token CSRF. O servidor verifica os perfis nas operações de gestão e a propriedade das encomendas do comprador. As palavras-passe são guardadas como hashes do Werkzeug.
- O formulário de produto aceita uma imagem JPEG, PNG ou WebP, com dimensões até 4096 × 4096 e um limite de 5 MB para o pedido. As imagens carregadas são convertidas para WebP com um nome gerado e guardadas em `instance/imagens/`. A origem das imagens iniciais está descrita em [docs/imagens.md](docs/imagens.md).

## Testes automatizados

```powershell
python -m pytest -q
```

A suite usa uma base de dados e uma pasta de imagens temporárias por teste. Os testes de serviço cobrem preços, quantidades, disponibilidade, totais, preço histórico, registo, permissões, persistência, transações e concorrência de stock. Os testes HTTP usam o cliente Flask para percorrer o catálogo, o carrinho, a autenticação, as encomendas, a gestão e o carregamento de imagens. Exercitam também a proteção CSRF e os acessos proibidos.

## Estrutura do projeto

```text
ES/
├── app.py                  Ponto de entrada da CLI e do servidor Flask
├── config.py               Configuração e variável SECRET_KEY
├── requirements.txt
├── README.md
├── .gitignore
├── loja/
│   ├── __init__.py          Fábrica da aplicação
│   ├── routes.py            Loja pública, conta, carrinho e encomendas do comprador
│   ├── admin_routes.py      Operações de gestão
│   ├── auth.py              Sessão e proteção das rotas
│   ├── cli.py               Criação do Root e dados de demonstração
│   ├── services.py          Catálogo, carrinho e regras das encomendas
│   ├── accounts.py          Registo, autenticação e contas de gestão
│   ├── validation.py        Validações de dados
│   ├── images.py            Validação e armazenamento local de imagens
│   ├── demo.py              Dados fictícios
│   ├── repository.py        Consultas SQL parametrizadas
│   ├── database.py          Ligações, transações e comando init-db
│   ├── schema.sql          Esquema SQLite
│   ├── templates/          Páginas Jinja, incluindo gestao/
│   └── static/             CSS e imagens originais de demonstração
├── tests/                  Fixtures, testes de serviço e testes HTTP
├── docs/                   Origem das imagens e cinco diagramas PlantUML
└── instance/               Chave, base de dados e imagens locais, ignoradas pelo Git
```

### Como comunicam as três camadas

1. **Apresentação.** A rota Flask lê os campos do formulário e identifica o utilizador da sessão. Chama os serviços e depois apresenta a resposta num template Jinja ou redireciona o utilizador.
2. **Lógica da aplicação.** Os serviços aplicam as regras. Ao confirmar uma encomenda, verificam que o comprador está ativo, conferem os produtos, o stock e os preços revistos e pedem ao repositório para gravar a encomenda e baixar o stock.
3. **Persistência.** O repositório executa SQL parametrizado. `database.py` fornece a ligação SQLite com chaves estrangeiras ativadas e empacota as escritas numa transação. A rota só recebe o identificador da encomenda se a operação concluir.

## Documentação académica

[Ver o diagrama de casos de uso](docs/diagramas/casos-de-uso.svg).

O [diretório de diagramas](docs/diagramas/) contém casos de uso, modelo de domínio, modelo entidade-relação, arquitetura e sequência da confirmação de encomenda. A tabela de funcionalidades acima pode ser cruzada com os requisitos do relatório `ModeloSWE-2627.docx` quando a versão 0.1 estiver disponível no projeto.

## Limitações desta versão

- O fluxo é local e académico. Não integra pagamentos, faturação, moradas de entrega ou transportadoras. O estado de envio é atualizado manualmente pela gestão.
- O e-mail identifica a conta. Não existe verificação por e-mail nem recuperação automática de palavras-passe.
- O carrinho usa o cookie da sessão do navegador. Não é sincronizado entre dispositivos, não reserva stock e é limpo ao terminar sessão. As encomendas confirmadas ficam na base de dados.
- O catálogo trabalha com um preço e um stock por produto, sem seleção de tamanhos ou variantes na mesma ficha. As datas das encomendas são apresentadas em UTC.
