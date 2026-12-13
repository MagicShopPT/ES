# Testes e validação da aplicação

Este documento reúne os procedimentos de teste e validação da loja Premodern Portugal, incluindo os testes automatizados, os ensaios de migração da base de dados, as verificações de segurança e os testes funcionais realizados durante o desenvolvimento.

A suite automatizada é executada através do pytest, utilizando bases de dados SQLite temporárias para evitar alterações aos dados habituais da aplicação.

O histórico das execuções locais encontra-se em execucao-local.txt, enquanto os resultados das execuções automáticas podem ser consultados no GitHub Actions.

## Ambiente

| Componente | Versão ou configuração |
| --- | --- |
| Ambiente local | Windows 11 de 64 bits, ambiente virtual Python |
| Python | 3.13.17 |
| SQLite | 3.50.4 |
| Flask e Flask-WTF | 3.1.3 e 1.2.2 |
| Werkzeug e Jinja2 | 3.1.9 e 3.1.6 |
| Pillow e pytest | 13.0.0 e 9.2.0 |
| Validação estática do workflow | actionlint 1.7.12 |
| Ambiente previsto no GitHub | `ubuntu-latest`, Python 3.13, versões de `requirements.txt` |

As fixtures configuram uma base e uma pasta de imagens temporárias por teste e geram chaves de sessão e palavras-passe para dados fictícios. Os casos de migração criam bases com o esquema anterior em `tmp_path`. [Fixtures](../../tests/conftest.py)

## Comandos

Na raiz do repositório, com o ambiente virtual ativo:

```powershell
python -m pytest -q
python -m pytest -q --basetemp=".test_temp\pytest" -p no:cacheprovider
$lojaTempTestes = Join-Path ".test_temp" ("pytest-" + [guid]::NewGuid().ToString("N"))
python -m pytest -q --basetemp="$lojaTempTestes" -p no:cacheprovider
python -m pytest -q tests/test_migracao.py
python -m pip check
```

O pytest recebeu `WinError 5` ao tentar recriar a pasta fixa `.test_temp\pytest`. Com uma pasta nova, a suite completa passou. O [README do projeto](../../README.md#testes-automatizados) documenta as duas alternativas.

Para listar os identificadores originais do pytest por módulo e parâmetro, use `python -m pytest --collect-only -q`. As referências abaixo usam os nomes dos testes no código.

## Cobertura verificada

| Funcionalidade | Testes de referência |
| --- | --- |
| Pesquisa, ausência de resultados, combinação de filtros e ordenação | `test_pesquisa_catalogo_por_nome_sem_distinguir_maiusculas`, `test_pesquisa_catalogo_sem_resultados`, `test_pesquisa_com_categoria_e_preservacao_dos_filtros`, `test_ordenacao_catalogo`, `test_ordenacao_alfabetica_catalogo`, `test_catalogo_rejeita_parametros_invalidos`. [HTTP](../../tests/test_http.py) |
| Dashboard, limites do stock reduzido, dados vazios e permissões | `test_painel_root_sem_produtos_ou_encomendas`, `test_painel_administrador_conta_produtos_stock_e_encomendas`, `test_painel_recusa_acesso_ao_visitante_e_ao_comprador`. [HTTP](../../tests/test_http.py) |
| Registo, autenticação, sessões, permissões Root, Administrador e Comprador | `test_root_cli_e_permissoes_de_administracao`, `test_percurso_do_comprador_e_historico_privado`, `test_registo_perfis_e_persistencia`. [HTTP](../../tests/test_http.py) · [Serviços](../../tests/test_servicos.py) |
| Gestão de categorias, produtos, imagens e variantes | `test_gestao_de_catalogo_e_upload_real`, `test_gestao_de_variantes`, `test_gestao_lista_produtos_com_acesso_direto_as_variantes`. [HTTP](../../tests/test_http.py) |
| Tamanhos, cores, unicidade, variantes indisponíveis e stock no servidor | `test_variantes_normalizam_espacos_maiusculas_e_valores_opcionais`, `test_confirmacao_revalida_o_carrinho`, `test_confirmacao_recusa_variante_desativada_depois_da_revisao`, `test_ficha_sem_variantes_compraveis`. [Serviços](../../tests/test_servicos.py) · [HTTP](../../tests/test_http.py) |
| Carrinho com variantes diferentes, revisão e confirmação | `test_ficha_carrinho_e_encomenda_com_variantes`, `test_confirmacao_exige_rever_opcao_editada`, `test_carrinho_anterior_recupera_variante_padrao`. [HTTP](../../tests/test_http.py) · [Serviços](../../tests/test_servicos.py) |
| Confirmação duplicada, concorrência e rollback de confirmação | `test_total_preco_historico_e_confirmacao_repetida`, `test_confirmacao_concorrente_reutiliza_encomenda_com_o_mesmo_token`, `test_encomendas_concorrentes_nao_excedem_stock`, `test_falha_a_gravar_linha_anula_a_encomenda_e_stock`. [Serviços](../../tests/test_servicos.py) |
| Cancelamento, reposição, transições e histórico | `test_gestao_de_encomendas_requer_confirmacao_para_cancelar`, `test_compra_e_cancelamento_preservam_historico_e_stock_por_variante`, `test_cancelamento_restaura_stock_uma_vez_e_estados_validos`, `test_falha_ao_repor_stock_reverte_o_cancelamento`. [HTTP](../../tests/test_http.py) · [Serviços](../../tests/test_servicos.py) |
| Persistência, revisões, migração, segunda execução e integridade referencial | `test_registo_perfis_e_persistencia`, `test_edicao_antiga_nao_sobrescreve_stock`, `test_migracao_preserva_dados_e_permite_cancelar_encomenda_antiga`, `test_migracao_reverte_tabelas_e_dados_se_total_divergir`, `test_migracao_recusa_base_com_referencias_invalidas`, `test_migracao_recusa_versao_desconhecida_sem_alteracoes`, `test_sqlite_impede_variantes_invalidas_e_linhas_com_produto_incorreto`. [Serviços](../../tests/test_servicos.py) · [Migração](../../tests/test_migracao.py) |
| CSRF e operações essenciais sem JavaScript | `test_edicao_remocao_e_protecao_csrf`, `test_confirmacao_exige_csrf_mesmo_com_token_de_encomenda_valido` e o percurso de compra via cliente Flask, que usa GET e formulários POST. [HTTP](../../tests/test_http.py) |
| Validação de imagens | Upload e conversão para WebP no teste de gestão de catálogo. Formato incompatível, dimensão excessiva e animação em `test_upload_recusa_imagem_invalida_sem_criar_ficheiro`. [HTTP](../../tests/test_http.py) · [Imagens](../../tests/test_imagens.py) |

## Qualidade e segurança

- As rotas entregam os valores dos formulários aos serviços. As consultas em `repository.py` passam os valores externos como parâmetros SQLite, e as opções da ordenação vêm de uma lista fixa.
- A configuração lê `SECRET_KEY` do ambiente. A revisão dos ficheiros versionados e dos commits locais alcançáveis por assinaturas de chaves privadas e tokens conhecidos não encontrou correspondências. `git check-ignore` confirmou a exclusão de bases, cópias de segurança, ficheiros auxiliares SQLite e pastas temporárias.
- A confirmação volta a validar disponibilidade e stock no servidor. As operações de gestão aplicam os perfis de Root e Administrador. As encomendas históricas conservam nome, opções, preço e quantidade.
- Foram identificadas extensões de ficheiros auxiliares SQLite que podiam escapar ao ignore fora de `instance/` e `backups/`. As regras passaram a cobrir ficheiros `-wal`, `-shm` e `-journal`. O registo histórico de testes recebeu caminhos relativos.

## Resultados locais

| Execução | Resultado |
| --- | --- |
| Referência em `626ab14` | 70 aprovados em 23,93 s |
| Suite completa após as adições | 78 aprovados em 24,97 s |
| Suite completa com pasta temporária nova | 78 aprovados em 25,31 s |
| Suite de migração | 5 aprovados em 0,31 s |
| Edge com JavaScript desativado | Pesquisa, seleção de variantes, rejeição de quantidade acima do stock, compra, histórico, cancelamento e reposição verificados com dados fictícios |

As definições dos 70 casos anteriores, as suas fixtures e os auxiliares foram comparados com a referência. Foram acrescentados oito casos executáveis. Os SHA-256 da base real e do backup coincidiram antes e depois da etapa.

## Primeira execução no GitHub

Em 8 de dezembro de 2026, o push do commit `cb5428263dfcc0a6d04613a2f16306bf12631a2f` em `feature/melhorias-loja` iniciou a primeira execução do workflow **Testes**. O job usou Ubuntu 26.04 com Python 3.13.18, instalou as versões de `requirements.txt` e terminou com **78 testes aprovados em 6,89 s**. [Execução no GitHub Actions](https://github.com/MagicShopPT/ES/actions/runs/48129253252)

## Limitações da validação

- Na ETAPA 6, o workflow passou na análise estática com actionlint e os pacotes fixados foram obtidos para Linux x86-64 com CPython 3.13. Os resultados da execução remota são registados separadamente.
- O cliente de testes Flask valida a interação HTTP. O ensaio sem JavaScript no Edge foi executado separadamente numa instância temporária. Esta etapa incide sobre a validação técnica e o workflow.
- Os testes de concorrência exercitam duas operações simultâneas numa base temporária. Os ensaios de migração desta etapa usam bases antigas simuladas.

Os resultados detalhados e as durações estão no registo. [Execução local](execucao-local.txt)
