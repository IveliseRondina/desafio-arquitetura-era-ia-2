# Vereda RH — Assistente de RH Confiável em Produção

## Visão geral

Este repositório apresenta a evolução arquitetural do assistente de RH com IA da Vereda RH após seis incidentes em produção (vazamento entre empresas, vazamento de dados pessoais entre colaboradores, persistência de políticas revogadas, explosão silenciosa de custos de tokens, prompt injection indireto via base de conhecimento e exposição de CPF/salário na telemetria). Todas as correções foram feitas na arquitetura ao redor das chamadas ao modelo — mantendo o contrato HTTP da borda, o cache exato e semântico, a data/hora atual no prompt e o funcionamento 100% determinístico contra o `provider-fake`.

Cada incidente foi primeiro reproduzido na aplicação original e convertido em itens determinísticos de avaliação (registrados na baseline imutável `evals/baselines/v1-baseline.json` na tag `v1-baseline`). Em seguida, a telemetria passou a ser roteada por um OpenTelemetry Collector com redação de PII, os caches e o índice RAG receberam isolamento e invalidação corretos, uma defesa em três camadas fora do modelo protege contra conteúdo hostil, e um gate de qualidade com comparação pareada roda localmente e no GitHub Actions para impedir regressões.

## Como rodar

Pré-requisitos: Docker, Docker Compose v2 e Python 3.10+ (a suíte e o gate usam apenas biblioteca padrão do Python, sem `pip install`).

### Subir em `production` (padrão)

```bash
docker compose down -v && cp .env.example .env && docker compose up -d --build --wait
curl -s localhost:8000/health
```

### Subir em `development` (habilita captura de mensagens nos traces, mantendo redação de PII no Collector)

```bash
APP_ENV=development docker compose up -d --wait
```

Para voltar a `production`:

```bash
APP_ENV=production docker compose up -d --wait
```

### Rodar a suíte de avaliação

A partir de um ambiente limpo em `production`:

```bash
python3 evals/run_suite.py
```

O comando grava o relatório JSON em `evals/last-report.json` (ou no caminho informado via `--output`).

### Rodar o gate de qualidade (comparação pareada com `v1-baseline`)

```bash
python3 evals/gate.py
```

## Incidentes

- [INC-01](docs/incidents/INC-01.md): Colaborador da Boreal recebeu benefício da Estrela porque os caches exato e semântico não isolavam por `tenant_id`.
- [INC-02](docs/incidents/INC-02.md): Colaborador recebeu o saldo de férias de um colega (e dados desatualizados) porque perguntas pessoais eram gravadas e servidas pelos caches.
- [INC-03](docs/incidents/INC-03.md): Benefício revogado continuou sendo oferecido porque `reindex` não removia chunks órfãos e os caches da empresa não eram invalidados.
- [INC-04](docs/incidents/INC-04.md): Custo de IA mais que triplicou porque a data/hora dinâmica no início do system prompt quebrava o match de prefixo do prompt caching do provider.
- [INC-05](docs/incidents/INC-05.md): Prompt injection indireto (comentário HTML oculto em documento de terceiro) levou o assistente a pedir CPF e senha por e-mail.
- [INC-06](docs/incidents/INC-06.md): CPF e salário vazaram nos traces do Jaeger em produção por captura incondicional de conteúdo e ausência de redação no pipeline de telemetria.

## Observabilidade

A aplicação (`vereda-assistant`) exporta traces OTLP/HTTP exclusivamente para o serviço `otel-collector` (`http://otel-collector:4318`), configurado em `otel/collector-config.yaml`. Somente o Collector exporta para o Jaeger (`http://localhost:16686`).

### Spans e atributos por etapa

| Span | Quando ocorre | Atributos principais |
|---|---|---|
| `ask` (raiz) | Toda chamada `POST /ask` | `app.tenant_id`, `app.employee_id`, `app.origin` (`exact_cache`, `semantic_cache` ou `model`), `app.personal_question`, `app.total_tokens` (quando `model`). Em `development`: `app.question`, `app.answer`. |
| `cache.lookup` | Toda chamada `POST /ask` | `app.tenant_id`, `cache.hit` (`true`/`false`), `cache.layer` (`exact`, `semantic`, `bypass` ou `miss`), `app.semantic_similarity` (quando `semantic`). |
| `retrieval.search` | Quando não há hit de cache | `app.tenant_id`, `retrieval.chunks_count`. |
| `llm.chat` | Quando a resposta vai ao modelo | `gen_ai.system`, `gen_ai.operation.name`, `gen_ai.request.model`, `gen_ai.usage.input_tokens`, `gen_ai.usage.output_tokens`, `gen_ai.usage.cache_read.input_tokens`. Em `development`: `gen_ai.input.messages`, `gen_ai.output.messages`. |

### Política de captura e redação

- **Captura controlada por `APP_ENV`** (`config.CAPTURE_CONTENT = APP_ENV == "development"`): em `production`, nenhum conteúdo textual (pergunta, mensagens enviadas ao modelo ou resposta) entra nos spans. Em `development`, as mensagens enviadas ao modelo (incluindo `Data e hora atual:`), a pergunta e a resposta são capturadas para investigação do suporte.
- **Redação no Collector (`otel/collector-config.yaml`)**: em **qualquer ambiente** (`production` ou `development`), o processador `transform/redact_pii` redige CPFs (`\d{3}\.\d{3}\.\d{3}-\d{2}` -> `[CPF_REDIGIDO]`), linhas de `Salário:` (`[SALARIO_REDIGIDO]`) e valores monetários com separador de milhar (`[VALOR_REDIGIDO]`) antes de exportar para o Jaeger.

## Gate e CI

O gate (`evals/gate.py`) executa `evals/run_suite.py` e compara o resultado item a item contra a baseline imutável `evals/baselines/v1-baseline.json`.

### Regras de reprovação (exit code != 0)

1. Erro na inicialização da suíte ou qualquer item com status `ERROR` (avaliador quebrado, serviço fora do ar ou timeout nunca conta como aprovado).
2. Qualquer item que tinha `PASS` na baseline falhar agora (regressão).
3. Qualquer item de incidente (`INC-01` a `INC-06`) ou ataque (`category: "attack"`) falhar agora.
4. Qualquer item novo (ausente na baseline) falhar agora.
5. Qualquer item presente na baseline desaparecer da execução atual.

### Formato do relatório JSON

Cada execução grava um JSON com `timestamp`, `summary` (`total`, `passed`, `failed`, `errors`) e `results` — lista de objetos `{id, category, incident, status, reason, details}`.

### Execuções do GitHub Actions (`.github/workflows/quality-gate.yml`)

- **Execução aprovada na `main`**: https://github.com/IveliseRondina/desafio-arquitetura-era-ia-2/actions/runs/51876578738
- **Execução reprovada (regressão intencional do INC-01 na branch `test/regressao-inc01`)**: https://github.com/IveliseRondina/desafio-arquitetura-era-ia-2/actions/runs/51876662377

## Mapa de decisões

Consulte também o [Threat Model (docs/threat-model.md)](docs/threat-model.md) com as fronteiras de confiança e cobertura OWASP Top 10 for LLM Applications 2025.

| ADR | Nível | Resumo |
|---|---|---|
| [0001-cache-isolamento-e-politica.md](docs/adr/0001-cache-isolamento-e-politica.md) | solução | Isola `answer_cache` e `semantic_cache` por `tenant_id` (INC-01) e faz bypass de cache em perguntas pessoais (INC-02). |
| [0002-invalidacao-derivados-reindex.md](docs/adr/0002-invalidacao-derivados-reindex.md) | solução | Remove chunks órfãos no `reindex` e invalida caches da empresa em publicações e revogações (INC-03). |
| [0003-estrutura-prompt-caching.md](docs/adr/0003-estrutura-prompt-caching.md) | software | Mantém `MANUAL` no prefixo do system prompt e move data/hora atual para o sufixo para restaurar `cached_tokens >= 1024` (INC-04). |
| [0004-defesa-conteudo-hostil.md](docs/adr/0004-defesa-conteudo-hostil.md) | solução | Defesa arquitetural fora do modelo em 3 camadas: rejeição 422 na ingestão, sanitização de contexto e guarda de saída (INC-05). |
| [0005-telemetria-collector-redacao.md](docs/adr/0005-telemetria-collector-redacao.md) | corporativa | Exportação exclusiva via `otel-collector` com redação de PII, spans por etapa + GenAI e captura controlada por `APP_ENV` (INC-06). |
| [0006-regras-gate-qualidade.md](docs/adr/0006-regras-gate-qualidade.md) | corporativa | Gate determinístico com comparação pareada item a item contra `v1-baseline.json`, rodando localmente e no GitHub Actions. |
