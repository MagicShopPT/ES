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

- `init-db` cria o esquema atual numa base de dados nova. Para uma base anterior às variantes, use o procedimento de migração abaixo.
- `seed-demo` carrega T-shirts, bonés, gorros, patches, playmats e pins, com dois produtos fictícios por categoria numa base de dados nova. A carga pode ser repetida sem duplicar o catálogo nem repor o stock. Este comando pode ser omitido para começar com uma loja vazia.
- `create-root` solicita um e-mail e pede a palavra-passe duas vezes sem a mostrar no terminal. Use uma palavra-passe de 12 a 128 caracteres e um e-mail fictício, por exemplo `root@example.test`. O comando aceita uma única conta Root. Entre na loja com essa conta e abra **Gestão → Administradores** para criar as restantes contas de gestão.

### Ensaiar a migração de uma base existente

Com o Flask parado, crie uma cópia de ensaio a partir da cópia de segurança. A opção `--database` indica o ficheiro a atualizar.

```powershell
New-Item -ItemType Directory -Force -Path ".test_temp" | Out-Null
$lojaOrigem = Read-Host "Caminho da cópia de segurança SQLite"
$lojaEnsaio = New-Item -ItemType Directory -Path (Join-Path ".test_temp" ("migracao-" + [guid]::NewGuid()))
$lojaCopia = Join-Path $lojaEnsaio.FullName "loja.sqlite3"
Copy-Item -LiteralPath $lojaOrigem -Destination $lojaCopia
python -m loja.migrations --database $lojaCopia
```

O comando atualiza a versão SQLite de 0 para 1. Cria uma variante padrão por produto com o stock original, liga as linhas históricas a essa variante e confere o stock por produto, os totais das encomendas e as chaves estrangeiras. A coluna antiga de stock é removida dentro da mesma transação. Se uma verificação falhar, o SQLite reverte as alterações. A segunda execução mantém os dados de um esquema já atualizado.

Para validar o ensaio, execute o mesmo comando duas vezes sobre `$lojaCopia`. Confirme que a primeira execução conclui a migração e que a segunda indica que o esquema já está atualizado. A suite de migração usa dados simulados do esquema anterior e verifica a preservação das linhas, dos totais e do stock, a integridade referencial e o rollback em caso de falha.

```powershell
python -m pytest -q tests/test_migracao.py
```

Para abrir a cópia com a aplicação, siga o procedimento de verificação visual abaixo. As imagens locais da instância ficam na subpasta `imagens`. Para testar com dados fictícios, aponte `LOJA_INSTANCE_PATH` para uma pasta vazia e execute os comandos da secção de inicialização.

Para recuperar um ensaio, recomece com uma cópia nova da base original. A migração da base real exige autorização e uma cópia consistente imediatamente anterior à alteração. Caso seja necessário voltar ao esquema anterior após uma implantação, preserve a base migrada separadamente antes de restaurar a cópia pré-migração e o código anterior. Encomendas registadas após a migração devem ser reconciliadas a partir da base preservada.

## Executar

```powershell
python -m flask --app app run --debug
```

Abra [a loja local](http://127.0.0.1:5000). Para experimentar uma encomenda, use **Entrar → Crie uma conta de comprador**. Pode também adicionar artigos primeiro e autenticar-se ao finalizar. Use contas e dados fictícios durante a demonstração.

### Verificar a apresentação com a cópia migrada

No PowerShell em que preparou `$lojaEnsaio` na secção de migração, inicie o Flask com essa pasta de instância e uma chave própria para o ensaio.

```powershell
$env:LOJA_INSTANCE_PATH = $lojaEnsaio.FullName
$env:SECRET_KEY = (python -c "from secrets import token_urlsafe; print(token_urlsafe(48))").Trim()
python -m flask --app app run --debug
```

Abra a loja e use as larguras de 360, 768 e 1280 px no modo responsivo do navegador. Experimente pesquisar e ordenar pelo catálogo, escolher variantes com stocks distintos e rever duas variantes do mesmo produto no carrinho. Em **Gestão → Produtos**, use a ligação **Variantes e stock** na linha de cada produto. Nas tabelas em ecrãs estreitos, os rótulos aparecem junto dos respetivos valores.

Para repetir o percurso completo com contas e dados fictícios, consulte os passos de preparação e os resultados esperados por perfil. [Guião de validação no Edge](docs/testes/validacao-final.md)

## Funcionalidades implementadas

| Perfil | Operações |
| --- | --- |
| Visitante | Consultar a página inicial e cada produto. Pesquisar no catálogo por nome, filtrar por categoria e ordenar os resultados. Adicionar artigos ao carrinho, alterar quantidades e remover artigos. Registar-se como comprador ou iniciar sessão. |
| Comprador | Confirmar encomendas sem pagamento online e consultar apenas o histórico e o detalhe das próprias encomendas. |
| Administrador | Consultar os indicadores de gestão. Criar, consultar, editar, ativar e desativar categorias, produtos e variantes. Gerir stock por variante, preços por produto e imagens. Consultar encomendas e avançar o estado ou cancelar quando permitido. |
| Root | Efetuar as operações de gestão comercial e criar, consultar, editar, ativar e desativar contas de administrador. Pode redefinir a palavra-passe dessas contas. |

### Pesquisa no catálogo

O catálogo aceita parâmetros GET que podem ser combinados no mesmo URL, como em `/catalogo?q=lua&categoria=2&ordem=preco_asc`.

| Parâmetro | Valor |
| --- | --- |
| `q` | Parte do nome do produto, até 120 caracteres. A pesquisa ignora diferenças de maiúsculas e minúsculas e distingue acentos. |
| `categoria` | Identificador da categoria. Omita o parâmetro para pesquisar em todas as categorias ativas. |
| `ordem` | `nome` (A–Z e opção por omissão), `preco_asc`, `preco_desc` ou `recentes` (identificador decrescente). |

### Painel de gestão

Em **Gestão**, Root e Administrador podem consultar o número de produtos ativos e de encomendas pendentes. **Variantes com stock reduzido** conta variantes ativas de produtos e categorias ativos com 0 a 5 unidades. O total em euros soma os valores registados das encomendas não canceladas.

### Tamanhos, cores e stock

Em **Gestão → Produtos → Editar → Gerir variantes e stock**, pode editar a variante padrão ou criar combinações de tamanho e cor. Deixe os dois campos vazios para uma variante padrão. A página mostra o stock individual, a soma de todas as variantes e a soma das variantes ativas.

Para ensaiar uma compra, altere a variante padrão de uma T-shirt para **M / Preta** e crie **L / Preta** com stock. Adicione ambas a partir da ficha e confirme a encomenda como comprador. No backoffice, cancele a encomenda e confira a reposição do stock nas duas variantes.

### Regras principais

- O preço em cêntimos pertence ao produto e é comum às variantes. Cada linha da encomenda conserva o nome, o tamanho, a cor e o preço unitário registados na compra.
- O carrinho pertence à sessão e aceita até 30 variantes distintas. Só se pode encomendar uma variante ativa com stock suficiente de um produto e categoria ativos. O stock disponível no catálogo soma as variantes ativas.
- A confirmação cria uma encomenda **Pendente** e desconta stock por variante na mesma transação SQLite. Uma confirmação repetida com o mesmo token devolve a encomenda já criada. As revisões do produto e da variante protegem edições de gestão contra alterações concorrentes.
- Uma encomenda **Pendente** pode passar a **Em preparação** ou **Cancelada**. Uma encomenda **Em preparação** pode passar a **Enviada** ou **Cancelada**. **Enviada** e **Cancelada** são estados finais. A confirmação do cancelamento repõe o stock uma única vez.
- Todos os formulários POST exigem um token CSRF. O servidor verifica os perfis nas operações de gestão e a propriedade das encomendas do comprador. As palavras-passe são guardadas como hashes do Werkzeug.
- O formulário de produto aceita uma imagem JPEG, PNG ou WebP, com dimensões até 4096 × 4096 e um limite de 5 MB para o pedido. As imagens carregadas são convertidas para WebP com um nome gerado e guardadas em `instance/imagens/`. A origem das imagens iniciais está descrita em [docs/imagens.md](docs/imagens.md).

## Testes automatizados

```powershell
python -m pytest -q
```

Se o Windows bloquear a escrita na pasta temporária padrão, execute o comando abaixo na raiz do projeto. Consulte o relatório para ver os casos cobertos e o registo da execução local. [Documentação de testes](docs/testes/README.md)

```powershell
New-Item -ItemType Directory -Force -Path ".test_temp" | Out-Null
python -m pytest -q --basetemp=".test_temp\pytest" -p no:cacheprovider
```

Se o pytest receber `WinError 5` ao recriar a pasta fixa, escolha uma pasta nova dentro de `.test_temp`. Esta alternativa evita precisar de remover a pasta bloqueada.

```powershell
$lojaTempTestes = Join-Path ".test_temp" ("pytest-" + [guid]::NewGuid().ToString("N"))
python -m pytest -q --basetemp="$lojaTempTestes" -p no:cacheprovider
```

A suite usa bases de dados e pastas de imagens temporárias. Cobre catálogo, permissões, variantes, carrinho, histórico, confirmação, cancelamento e concorrência de stock. Os testes de migração criam uma base com o esquema anterior para verificar a conservação dos dados, a repetição do comando e o rollback em caso de falha.

### GitHub Actions

O projeto utiliza GitHub Actions para executar automaticamente os testes sempre que são publicadas alterações nas branches configuradas ou submetidos pull requests destinados à branch main.

O workflow utiliza Ubuntu e Python 3.13, instala as dependências definidas em requirements.txt e executa a suite completa através do comando python -m pytest -q -ra.

A integração das funcionalidades desenvolvidas foi concluída na branch main, após a aprovação dos 80 testes automatizados. Os resultados podem ser consultados no separador Actions do repositório.

O ficheiro de configuração do workflow encontra-se em .github/workflows/tests.yml.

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
│   ├── schema.sql          Esquema SQLite de base
│   ├── migrations.py       Migração SQLite para stock por variante
│   ├── templates/          Páginas Jinja, incluindo gestao/
│   └── static/             CSS e imagens originais de demonstração
├── tests/                  Fixtures, testes de serviço e testes HTTP
├── docs/                   Origem das imagens e cinco diagramas PlantUML
└── instance/               Chave, base de dados e imagens locais, ignoradas pelo Git
```

### Como comunicam as três camadas

1. **Apresentação.** A rota Flask lê os campos do formulário e identifica o utilizador da sessão. Chama os serviços e depois apresenta a resposta num template Jinja ou redireciona o utilizador.
2. **Lógica da aplicação.** Os serviços aplicam as regras. Ao confirmar uma encomenda, verificam que o comprador está ativo, conferem as variantes, o stock e os preços revistos e pedem ao repositório para gravar a encomenda e baixar o stock por variante.
3. **Persistência.** O repositório executa SQL parametrizado. `database.py` fornece a ligação SQLite com chaves estrangeiras ativadas e empacota as escritas numa transação. A rota só recebe o identificador da encomenda se a operação concluir.

## Documentação académica

[Ver o diagrama de casos de uso](docs/diagramas/casos-de-uso.svg).

A documentação do projeto inclui os requisitos funcionais e não funcionais, os casos de uso, as user stories, os modelos de domínio e de dados, a arquitetura da aplicação, as decisões técnicas e os resultados dos testes.

Os diagramas foram desenvolvidos em PlantUML e os respetivos ficheiros-fonte encontram-se na pasta docs/diagramas/.

O relatório de Engenharia de Software apresenta a análise, o desenvolvimento e a validação da aplicação, estabelecendo a correspondência entre os requisitos definidos e as funcionalidades implementadas.

## Limitações desta versão

- O fluxo é local e académico. Não integra pagamentos, faturação, moradas de entrega ou transportadoras. O estado de envio é atualizado manualmente pela gestão.
- O e-mail identifica a conta. Não existe verificação por e-mail nem recuperação automática de palavras-passe.
- O carrinho usa o cookie da sessão do navegador. Não é sincronizado entre dispositivos, não reserva stock e é limpo ao terminar sessão. As encomendas confirmadas ficam na base de dados.
- As datas das encomendas são apresentadas em UTC.
- Os testes HTTP usam o cliente Flask. A apresentação e a interação no navegador são verificadas num ensaio separado.
