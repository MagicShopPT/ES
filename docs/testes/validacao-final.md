# Validação final no Edge

Este ensaio usa uma instância com dados fictícios e três contas criadas para o teste. Feche os servidores Flask que estiverem a usar a porta 5000 antes de começar.

## Preparar a instância

No PowerShell, na raiz do projeto e com o ambiente virtual ativo:

```powershell
New-Item -ItemType Directory -Force -Path ".test_temp" | Out-Null
$lojaManual = New-Item -ItemType Directory -Path (Join-Path ".test_temp" ("loja-edge-" + [guid]::NewGuid()))
$env:LOJA_INSTANCE_PATH = $lojaManual.FullName
$env:SECRET_KEY = (python -c "from secrets import token_urlsafe; print(token_urlsafe(48))").Trim()
python -m flask --app app init-db
python -m flask --app app seed-demo
python -m flask --app app create-root --email root-validacao@example.test
python -m flask --app app run --port 5000
```

Escolha uma palavra-passe exclusiva para cada conta. Mantenha abertas sessões distintas no Edge, usando perfis separados ou terminando a sessão antes de trocar de conta. A instância de ensaio usa `loja.sqlite3` na pasta indicada por `LOJA_INSTANCE_PATH`.

## Percurso e resultados esperados

| Passo | Ação no Edge | Resultado esperado |
| --- | --- | --- |
| 1. Catálogo | Abra `http://127.0.0.1:5000/catalogo`, escolha **Bonés** e pesquise por **BONÉ**. Pesquise também por **Lua** em **Todos** e alterne entre preço crescente e decrescente. | Em **Bonés**, aparecem os dois bonés. Em **Todos**, os resultados incluem categorias e preços diferentes, e a ordem muda ao alternar entre as opções. Mudar de categoria conserva o texto e a ordenação. |
| 2. Painel Root | Entre como `root-validacao@example.test` e abra **Gestão**. Em **Administradores**, crie `admin-validacao@example.test`. | O painel tem quatro indicadores e a área **Administradores**. Numa demonstração nova, apresenta 12 produtos ativos, 0 encomendas pendentes, 0 variantes com stock reduzido e 0,00 €. |
| 3. Painel Administrador | Entre com a conta Administrador. Abra **Gestão**, depois tente aceder diretamente a `/gestao/administradores`. | Os quatro indicadores correspondem aos do Root. O acesso à gestão de administradores é recusado. |
| 4. Variantes | Em **Gestão → Produtos → Variantes e stock**, abra a **T-shirt Lua de Ferro**. Edite a variante padrão para **M / Preta**, stock 5. Crie **L / Preta**, stock 2, e **XL / Branca**, stock 0, todas ativas. | A listagem mostra 7 unidades ativas, a variante XL está esgotada e o painel conta três variantes com stock reduzido. Uma combinação repetida ou um stock negativo são recusados. |
| 5. Compra | Registe `comprador-validacao@example.test`. Na ficha, adicione duas unidades de **M / Preta**, atualize a página e adicione uma de **L / Preta**. Clique em **Ver carrinho** e finalize a encomenda pela conta Comprador. | Após cada adição, a ficha apresenta uma confirmação e o contador passa de 0 para 2 e depois para 3. Atualizar a página mantém a quantidade. **XL / Branca** aparece desativada no seletor. O carrinho tem duas linhas distintas e total de 74,70 €. Após confirmar, a encomenda está **Pendente**, o histórico conserva as opções e o stock passa a 3 unidades M e 1 unidade L. |
| 6. Cancelamento | No backoffice, abra a encomenda e confirme o cancelamento. Volte ao histórico do Comprador. | A encomenda passa a **Cancelada**. O stock volta a 5 unidades M e 2 unidades L. No painel, o número de pendentes e o total não cancelado voltam a zero. |
| 7. Acessos | Como Comprador, abra `/gestao/`. Termine sessão e abra o mesmo endereço como visitante. | O Comprador recebe uma recusa de acesso. O visitante é encaminhado para iniciar sessão. |

Para repetir a verificação de apresentação, experimente 360, 768 e 1280 px no modo responsivo do Edge. Ao terminar, pare o Flask com **Ctrl+C**. Se quiser abrir uma cópia migrada para consulta, use o procedimento de instância isolada do README. [Ensaiar a migração de uma base existente](../../README.md#ensaiar-a-migração-de-uma-base-existente)
