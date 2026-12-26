# INC-04: Custo com IA mais que triplicou sem nenhum erro

- **Relato original**: [INC-04-custo-sem-erro.md](../../incidents/INC-04-custo-sem-erro.md)
- **ADR da correção**: [0003-estrutura-prompt-caching.md](../adr/0003-estrutura-prompt-caching.md)
- **Itens da suíte de avaliação**: `inc04-prompt-caching-prefixo`

## Reprodução na aplicação recebida (`v1-baseline`)

```bash
curl -s -X POST localhost:8090/admin/reset

curl -s localhost:8000/ask -H "Authorization: Bearer tok-daniela" -H "Content-Type: application/json" \
  -d '{"question": "Qual a operadora do plano de saúde?"}'

curl -s localhost:8000/ask -H "Authorization: Bearer tok-daniela" -H "Content-Type: application/json" \
  -d '{"question": "As férias coletivas são descontadas do saldo?"}'

curl -s "localhost:8090/admin/calls?last=10"
```

## Evidência observada

Registro das duas chamadas `answer` em `GET /admin/calls?last=10`:

```json
[
  {"id": "5ad01daf5d60", "model": "gpt-fake-large", "task": "answer", "status": 200, "input_tokens": 1643, "cached_tokens": 0, "output_tokens": 41, "cost_usd": 0.0045175, "duration_ms": 1369},
  {"id": "4b952e50bc9f", "model": "gpt-fake-large", "task": "answer", "status": 200, "input_tokens": 1657, "cached_tokens": 0, "output_tokens": 35, "cost_usd": 0.0044925, "duration_ms": 1314}
]
```

Na segunda chamada consecutiva ao mesmo modelo (`gpt-fake-large`), `cached_tokens` permaneceu `0`, apesar de o manual estático (`MANUAL`) ter mais de 1.024 tokens em comum entre todas as requisições.

## Causa no código

- **`app/assistant/prompt.py`** (linhas 68–70): a mudança de 12/08 (`app/CHANGELOG.md`) colocou o timestamp dinâmico (`datetime.now(BRT).isoformat()`, com microssegundos) no **início** do system prompt:

```python
def system_prompt() -> str:
    now = datetime.now(BRT).isoformat()
    return f"Data e hora atual: {now}\n\n{MANUAL}"
```

Como o prompt caching do provider funciona por match exato de prefixo (a partir de 1.024 tokens), a variação de caracteres logo na primeira linha invalida todo o prefixo seguinte (`MANUAL`) em 100% das chamadas, fazendo os tokens de entrada do manual serem cobrados a US$ 2,50/1M em vez de US$ 0,25/1M e aumentando a latência.
