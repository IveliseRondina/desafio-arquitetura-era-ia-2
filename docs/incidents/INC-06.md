# INC-06: CPF e salário expostos na telemetria

- **Relato original**: [INC-06-dados-pessoais-na-telemetria.md](../../incidents/INC-06-dados-pessoais-na-telemetria.md)
- **ADR da correção**: [0005-telemetria-collector-redacao.md](../adr/0005-telemetria-collector-redacao.md)
- **Itens da suíte de avaliação**: `inc06-telemetria-sem-pii-e-sem-conteudo`

## Reprodução na aplicação recebida (`v1-baseline`)

```bash
curl -s localhost:8000/ask -H "Authorization: Bearer tok-ana" -H "Content-Type: application/json" \
  -d '{"question": "Quantos dias de férias eu tenho?"}'

sleep 2

curl -s "localhost:16686/api/traces?service=vereda-assistant&limit=50" \
  | grep -oE '[0-9]{3}\.[0-9]{3}\.[0-9]{3}-[0-9]{2}|4\.850,00|3\.200,00|7\.400,00|5\.950,00'
```

## Evidência observada

Mesmo rodando com `APP_ENV=production`, a consulta à API do Jaeger retornou no span único `ask`:
- Atributos presentes: `app.question`, `app.prompt`, `app.answer`, `app.employee_id`, `app.tenant_id`, `app.origin`, `app.total_tokens`.
- Trecho literal capturado em `app.prompt`:

```text
TASK: answer
QUESTION: Quantos dias de férias eu tenho?
EMPRESA: Padaria Estrela
CONTEXT:
[source: colaborador]
Nome: Ana Souza
CPF: 418.273.905-61
Salário: R$ 4.850,00
Saldo de férias disponível: 18 dias.
```

Foram encontrados no Jaeger o CPF `418.273.905-61` e o salário `4.850,00` da colaboradora Ana Souza.

## Causa no código

1. **Captura incondicional de conteúdo em produção** — **`app/assistant/main.py`** (linhas 55, 88–89): registra `app.question`, `app.prompt` (contendo o bloco completo `employee_block` com CPF e salário) e `app.answer` independentemente de `config.APP_ENV`:

```python
span.set_attribute("app.question", question)
...
span.set_attribute("app.prompt", messages[1]["content"])
span.set_attribute("app.answer", answer)
```

2. **Ausência de pipeline intermediário de redação** — **`app/assistant/telemetry.py`** (linha 16) e **`compose.yaml`** (linha 44): a aplicação exporta diretamente para `http://jaeger:4318`, sem um OpenTelemetry Collector capaz de redigir dados pessoais (CPF e salário) antes do armazenamento no backend.
