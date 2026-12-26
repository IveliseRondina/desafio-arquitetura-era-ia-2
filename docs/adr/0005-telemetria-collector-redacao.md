# 0005. Encaminhar traces via OpenTelemetry Collector com redação de PII e captura controlada por ambiente

- Status: aceita
- Data: 2026-12-25
- Nível: corporativa

## Contexto

No **INC-06**, a auditoria de dados pessoais encontrou CPF (`418.273.905-61`) e salário (`R$ 4.850,00`) nos traces do Jaeger em produção. Além disso, a aplicação gerava um único span `ask` exportado diretamente para o Jaeger, sem visibilidade por etapa (cache, retrieval, chamada ao modelo) nem atributos padronizados de custo/tokens (GenAI semantic conventions).

O sistema precisa conciliar duas exigências simultâneas:
1. O DPO exige que CPF e salário **nunca** cheguem ao backend de traces em nenhum ambiente, e que produção não grave conteúdo textual (pergunta, prompt, resposta).
2. O suporte precisa inspecionar as mensagens enviadas ao modelo (incluindo data/hora atual) em ambiente de desenvolvimento para diagnosticar incidentes, além de spans por etapa em todos os ambientes.

## Opções consideradas

1. Remover toda captura de atributos na aplicação e manter exportação direta para o Jaeger.
2. Redigir PII apenas na aplicação Python, mantendo exportação direta para o Jaeger.
3. Introduzir um **OpenTelemetry Collector** (`otel-collector`, imagem `otel/opentelemetry-collector-contrib`) como único ponto de saída para o Jaeger, com:
   - Política de captura na aplicação controlada por uma única variável (`APP_ENV` -> `CAPTURE_CONTENT = APP_ENV == "development"`): em `production`, nenhum conteúdo (pergunta, mensagens, resposta) é anexado aos spans; em `development`, `app.question`, `app.answer`, `gen_ai.input.messages` e `gen_ai.output.messages` são capturados.
   - Spans por etapa (`ask` -> `cache.lookup`, `retrieval.search`, `llm.chat`) com `app.tenant_id` e `app.origin` no span raiz e atributos GenAI (`gen_ai.request.model`, `gen_ai.usage.input_tokens`, `gen_ai.usage.output_tokens`, `gen_ai.usage.cache_read.input_tokens`) no span do modelo.
   - Processador `transform/redact_pii` no Collector (`otel/collector-config.yaml`) redigindo CPF (`\d{3}\.\d{3}\.\d{3}-\d{2}`), linhas `Salário: ...` e valores monetários com separador de milhar antes da exportação ao Jaeger.

## Decisão

Adotamos a **opção 3** como padrão corporativo de observabilidade para serviços com IA:

- A aplicação decide **o que capturar** conforme o ambiente (`APP_ENV=production` vs `APP_ENV=development`), expondo no `compose.yaml` a variável `APP_ENV: ${APP_ENV:-production}` para permitir alternância sem editar código.
- O Collector atua como **última barreira independente** antes do backend: mesmo em `development` (ou se algum desenvolvedor capturar conteúdo por engano no futuro), CPF e salário são redigidos antes de chegar ao Jaeger.
- A instrumentação usa padrão aberto OTLP + GenAI semantic conventions, tornando o backend (Jaeger) substituível sem alterar a aplicação.

## Consequências

- **Positivo**: protege dados pessoais por arquitetura em todos os ambientes, desacopla a aplicação do backend de traces e dá visibilidade granular de latência, taxa de cache e `cached_tokens` por etapa.
- **Negativo**: adiciona o container `otel-collector` à topologia do Compose e exige manutenção das expressões OTTL em `otel/collector-config.yaml`.
- **Operação**: caso o Collector falhe na subida por erro de sintaxe OTTL, inspecionar `docker compose logs otel-collector`.

## Evidência

- **Incidente**: `INC-06`
- **Item da suíte**: `inc06-telemetria-sem-pii-e-sem-conteudo`
- **Verificação**: `docker compose config` mostra `otel-collector` e `OTEL_EXPORTER_OTLP_ENDPOINT: http://otel-collector:4318` na aplicação. No Jaeger, tanto em `production` quanto em `development`, a busca por CPF e salários do `hr-fake` retorna `0` ocorrências; em `production`, a busca pelo texto da pergunta retorna `0`; em `development`, `gen_ai.input.messages` exibe as mensagens com `Data e hora atual:` e `[CPF_REDIGIDO]`/`[SALARIO_REDIGIDO]`.
