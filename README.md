# SME-SGP-Calendario-Microsservico

Microsserviço do Calendário Escolar da Rede Municipal de Ensino. É extraído
do monólito NOVO-SGP pelo padrão Strangler Fig e passa a ser o dono dos dados
de calendário.

## Estrutura dos apps

| App | Responsabilidade | Prefixo da API |
|-----|------------------|----------------|
| `apps.core` | Autenticação por API Key e health | `/api/v1/` |
| `apps.calendario` | Domínio do Calendário Escolar | `/api/v1/calendario/` |
| `apps.eventos` | Cadastro de eventos do calendário | `/api/v1/eventos/` |
| `apps.motor_dias_letivos` | Regras de dias letivos, usadas na validação de eventos | — |

Dentro de cada app, a requisição segue
`api/views.py → services.py → repository.py → models.py`, e os testes ficam
em `apps/<app>/tests/`.

## Pré-requisitos

- Docker e Docker Compose
- GNU Make
- Python 3.12, para rodar o pre-commit no host

## Configuração

Copie o exemplo e preencha os valores:

```bash
cp .env.example .env
```

| Variável | Descrição |
|----------|-----------|
| `DJANGO_SECRET_KEY` | Chave secreta do Django. Sem ela, o servidor não sobe. |
| `DJANGO_DEBUG` | `1` para desenvolvimento, `0` para produção. |
| `DJANGO_ALLOWED_HOSTS` | Hosts aceitos, separados por vírgula. |
| `CORS_ALLOWED_ORIGINS` | Origens autorizadas no navegador, separadas por vírgula. |
| `CORS_ALLOW_CREDENTIALS` | `true` para permitir credenciais nas origens autorizadas. |
| `API_KEY` | Chave exigida nas chamadas entre serviços. |
| `API_KEY_HEADER` | Nome do header da chave (padrão `X-API-Key`). |
| `URL_BANCO_CALENDARIO` | URL do PostgreSQL: `postgresql://usuario:senha@host:porta/banco`. |
| `DB_POOL_SIZE` | Tamanho do pool de conexões. |
| `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD` | Banco do container de desenvolvimento. |
| `PORT_WEB`, `PORT_DEBUGPY` | Portas expostas no host em desenvolvimento. |

No `docker-compose-dev.yml`, o host do banco é `banco` e a porta é `5432`.
O `.env` nunca é commitado.

## Executar com Docker

```bash
make build
make run
make migrate
```

A API fica em `http://localhost:<PORT_WEB>/api/v1/` e o debugpy escuta em
`<PORT_DEBUGPY>`. O código é montado no container, então as alterações
recarregam sozinhas. Para parar:

```bash
make stop
```

Para testar a imagem de produção (gunicorn, usuário não-root):

```bash
docker compose up -d --build
```

### Comandos do Makefile

| Comando | O que faz |
|---------|-----------|
| `make run` | Sobe a app e o banco em segundo plano |
| `make build` | Reconstrói a imagem de desenvolvimento |
| `make stop` | Para e remove os containers |
| `make test` | Roda os testes |
| `make lint` | Roda black, ruff e mypy |
| `make coverage` | Roda os testes com cobertura mínima de 80% |
| `make schema` | Valida e gera o schema OpenAPI em `schema.yml` |
| `make docs` | Gera a documentação Sphinx em `docs/_build/html/` |
| `make migrate` | Aplica as migrations |
| `make makemigrations` | Cria migrations a partir dos models |

Todos rodam dentro do container de desenvolvimento.

## Testes e qualidade

```bash
make coverage
./scripts/executar_testes_docker.sh
```

O script faz o mesmo que `make coverage` e serve para ambientes sem `make`,
como o pipeline de CI.

O pre-commit roda black, ruff e mypy a cada commit. Instale uma vez, após
clonar:

```bash
python -m venv .venv
pip install -r requirements/local.txt
pre-commit install
```

Para verificar todos os arquivos:

```bash
./scripts/executar_precommit.sh
```

Testes E2E (Cypress, Postman) ficam em `testes/`.

## Autenticação

Os endpoints exigem uma API Key no header definido em `API_KEY_HEADER`, com o
valor de `API_KEY`. Sem a chave, ou com uma chave inválida, a resposta é
`401`.

```bash
curl -H "X-API-Key: <sua-api-key>" http://localhost:<PORT_WEB>/api/v1/<rota>
```

O health, o schema e o Swagger são públicos.

As escritas de eventos (cadastro, alteração e exclusão) também exigem o
usuário que executa a ação, que fica gravado na auditoria:

| Header | Descrição |
|--------|-----------|
| `X-Usuario-Rf` | RF do usuário. Obrigatório; sem ele a resposta é `400` com o código `USUARIO_NAO_INFORMADO`. |
| `X-Usuario-Nome` | Nome do usuário. |

## Documentação da API

| URL | Descrição |
|-----|-----------|
| `/api/v1/docs/` | Swagger UI |
| `/api/v1/schema/` | Schema OpenAPI 3 |

## Endpoints implementados

| Método | Rota | Autenticação | Descrição |
|--------|------|--------------|-----------|
| GET | `/api/v1/calendarios/tipos` | Aberta (provisório) | Lista paginada de tipos de calendário (`pagina_atual`, `tamanho_pagina`) |
| POST | `/api/v1/calendarios/tipos` | Aberta (provisório) | Cadastra um tipo de calendário e responde 201 com o registro criado |
| GET | `/api/v1/calendarios/tipos/{codigo_uuid}` | Aberta (provisório) | Consulta um tipo de calendário pelo código |
| PUT | `/api/v1/calendarios/tipos/{codigo_uuid}` | Aberta (provisório) | Altera um tipo de calendário e responde 200 com o registro alterado |
| DELETE | `/api/v1/calendarios/tipos/{codigo_uuid}` | Aberta (provisório) | Exclui logicamente um tipo de calendário sem eventos e responde 204 sem corpo |
| GET | `/api/v1/calendarios/modalidades` | Aberta (provisório) | Lista paginada de modalidades (`pagina_atual`, `tamanho_pagina`) |
| GET | `/api/v1/calendarios/tipos-feriado` | Aberta (provisório) | Lista paginada dos tipos de feriado ativos, com filtros `nome`, `abrangencia` e `tipo` |
| POST | `/api/v1/calendarios/tipos-feriado` | Aberta (provisório) | Cadastra um tipo de feriado e responde 201 com o registro criado |
| GET | `/api/v1/calendarios/tipos-feriado/{codigo_uuid}` | Aberta (provisório) | Consulta um tipo de feriado, com vínculo e auditoria |
| PUT | `/api/v1/calendarios/tipos-feriado/{codigo_uuid}` | Aberta (provisório) | Altera um tipo de feriado sem evento vinculado |
| DELETE | `/api/v1/calendarios/tipos-feriado/{codigo_uuid}` | Aberta (provisório) | Exclui logicamente um tipo de feriado sem evento vinculado e responde 204 |
| DELETE | `/api/v1/calendarios/tipos-feriado/excluir` | Aberta (provisório) | Exclui logicamente vários tipos de feriado pelos `codigos_uuid` enviados no corpo, tudo ou nada, e responde 204 |
| GET | `/api/v1/health/` | Pública | Retorna `{"status": "ok"}` para liveness e readiness |
| GET | `/api/v1/eventos/` | API Key | Lista eventos de um calendário, com filtros e paginação |
| POST | `/api/v1/eventos/` | API Key + usuário | Cadastra um evento, com repetição e cópia para outros calendários |
| DELETE | `/api/v1/eventos/` | API Key + usuário | Exclui eventos em lote |
| GET | `/api/v1/eventos/<id>/` | API Key | Consulta um evento |
| PUT | `/api/v1/eventos/<id>/` | API Key + usuário | Altera um evento, com opção de repassar à série |
| GET | `/api/v1/tipos-de-evento/` | Aberta (provisório) | Lista paginada de tipos de evento (`pagina_atual`, `tamanho_pagina`) |
| POST | `/api/v1/tipos-de-evento/` | Aberta (provisório) | Cadastra um tipo de evento e responde 201 com o registro criado |
| GET | `/api/v1/tipos-de-evento/{codigo_uuid}/` | Aberta (provisório) | Consulta um tipo de evento pelo código |
| PUT | `/api/v1/tipos-de-evento/{codigo_uuid}/` | Aberta (provisório) | Altera um tipo de evento e responde 200 com o registro alterado |
| DELETE | `/api/v1/tipos-de-evento/` | Aberta (provisório) | Exclui logicamente um ou mais tipos de evento sem eventos por uuids enviados no corpo e responde 204 sem corpo |


Os erros seguem o formato `{"codigo", "mensagem", "erros": [...]}`. Quando a data do evento precisa de confirmação, a resposta é `602`; repita o envio com `data_confirmada: true`.

A coleção Postman dos tipos de feriado está em `testes/postman/`.

## Documentação de domínio

Regras de negócio, arquitetura e ADRs ficam em `docs/`, em Sphinx:

```bash
make docs
```

Abra `docs/_build/html/index.html` no navegador.

## Observações por sistema operacional

- **Windows:** rode os scripts `.sh` pelo Git Bash
  (`& "C:\Program Files\Git\bin\bash.exe" scripts/<script>.sh`). O comando
  `bash` do PowerShell costuma ser o do WSL.
- **Mac com Apple Silicon:** os composes fixam `linux/amd64`. Ative em
  Docker Desktop → Settings → General a opção
  *Use Rosetta for x86_64/amd64 emulation on Apple Silicon*.
