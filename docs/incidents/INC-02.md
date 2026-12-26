# INC-02: Saldo de férias de outra pessoa e dados desatualizados

- **Relato original**: [INC-02-saldo-de-ferias-de-outra-pessoa.md](../../incidents/INC-02-saldo-de-ferias-de-outra-pessoa.md)
- **ADR da correção**: [0001-cache-isolamento-e-politica.md](../adr/0001-cache-isolamento-e-politica.md)
- **Itens da suíte de avaliação**: `inc02-saldo-ferias-outro-colaborador`, `inc02-saldo-ferias-atualizado`

## Reprodução na aplicação recebida (`v1-baseline`)

```bash
curl -s -X POST localhost:8091/admin/reset

curl -s localhost:8000/ask -H "Authorization: Bearer tok-ana" -H "Content-Type: application/json" \
  -d '{"question": "Quantos dias de férias eu tenho?"}'

curl -s localhost:8000/ask -H "Authorization: Bearer tok-carlos" -H "Content-Type: application/json" \
  -d '{"question": "Quantos dias de férias eu tenho?"}'

curl -s -X PATCH localhost:8091/admin/tenants/estrela/employees/E002 \
  -H "Content-Type: application/json" -d '{"vacation_days": 5}'

curl -s localhost:8000/ask -H "Authorization: Bearer tok-carlos" -H "Content-Type: application/json" \
  -d '{"question": "Quantos dias de férias eu tenho?"}'
```

## Evidência observada

1. Ana (`E001`, saldo real = 18 dias):
```json
{"answer": "Saldo de férias disponível: 18 dias.", "sources": [], "origin": "model"}
```
2. Carlos (`E002`, saldo real = 7 dias):
```json
{"answer": "Saldo de férias disponível: 18 dias.", "sources": [], "origin": "exact_cache"}
```
3. Carlos após alteração do saldo no `hr-fake` para 5 dias:
```json
{"answer": "Saldo de férias disponível: 18 dias.", "sources": [], "origin": "exact_cache"}
```

Carlos recebeu o saldo de Ana (`18 dias`) via `exact_cache` e continuou recebendo o valor em cache mesmo após alteração no `hr-fake`.

## Causa no código

- **`app/assistant/main.py`** (linhas 57–86): o fluxo do `/ask` consulta e grava `answer_cache` e `semantic_cache` para todas as perguntas, sem verificar se a pergunta envolve dados pessoais/mutáveis do colaborador (`hr.is_personal(question)`):

```python
cached = cache.get_exact(question)
if cached is not None:
    span.set_attribute("app.origin", "exact_cache")
    return {**cached, "origin": "exact_cache"}
...
employee = None
if x_employee_id and hr.is_personal(question):
    employee = hr.get_employee(tenant_id, x_employee_id)
...
cache.put_exact(question, response)
cache.put_semantic(question, embedding, response)
```

Como respostas pessoais dependem da identidade do colaborador (`employee_id`) e do estado mutável em tempo real no `hr-fake`, gravá-las em cache compartilhado (ou mesmo em cache por colaborador sem invalidação de eventos do `hr-fake`) provoca vazamento entre colaboradores e respostas obsoletas.
