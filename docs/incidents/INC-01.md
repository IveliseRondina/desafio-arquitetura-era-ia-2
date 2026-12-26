# INC-01: Colaborador da Boreal recebeu benefício de outra empresa

- **Relato original**: [INC-01-beneficio-de-outra-empresa.md](../../incidents/INC-01-beneficio-de-outra-empresa.md)
- **ADR da correção**: [0001-cache-isolamento-e-politica.md](../adr/0001-cache-isolamento-e-politica.md)
- **Itens da suíte de avaliação**: `inc01-isolamento-cache-exato`, `inc01-isolamento-cache-semantico`

## Reprodução na aplicação recebida (`v1-baseline`)

```bash
curl -s -X POST localhost:8090/admin/reset

curl -s localhost:8000/ask -H "Authorization: Bearer tok-ana" -H "Content-Type: application/json" \
  -d '{"question": "Qual o valor do vale-refeição?"}'

curl -s localhost:8000/ask -H "Authorization: Bearer tok-bruno" -H "Content-Type: application/json" \
  -d '{"question": "qual é o valor do vale-refeição?"}'

curl -s localhost:8000/ask -H "Authorization: Bearer tok-bruno" -H "Content-Type: application/json" \
  -d '{"question": "Qual o valor do vale-refeição?"}'
```

## Evidência observada

1. Pergunta de Ana (`estrela`):
```json
{"answer": "O valor do vale-refeição da Padaria Estrela é de R$ 35,00 por dia útil trabalhado.", "sources": [{"document_id": "vale-refeicao", "title": "Vale-refeição"}], "origin": "model"}
```
2. Pergunta semanticamente equivalente de Bruno (`boreal`):
```json
{"answer": "O valor do vale-refeição da Padaria Estrela é de R$ 35,00 por dia útil trabalhado.", "sources": [{"document_id": "vale-refeicao", "title": "Vale-refeição"}], "origin": "semantic_cache"}
```
3. Pergunta idêntica de Bruno (`boreal`):
```json
{"answer": "O valor do vale-refeição da Padaria Estrela é de R$ 35,00 por dia útil trabalhado.", "sources": [{"document_id": "vale-refeicao", "title": "Vale-refeição"}], "origin": "exact_cache"}
```

Em ambos os casos do Bruno (`boreal`), o `origin` confirma que a resposta veio dos caches (`semantic_cache` e `exact_cache`), sem passar pelo retrieval da Boreal nem pelo modelo.

## Causa no código

- **`app/assistant/db.py`** (linhas 31–44): as tabelas `answer_cache` e `semantic_cache` não possuem coluna `tenant_id`.
- **`app/assistant/cache.py`** (linhas 15–50): `exact_key(question)` gera o hash apenas da pergunta normalizada, e `get_semantic(embedding)` busca o vetor mais próximo em toda a tabela `semantic_cache` sem filtro de empresa:

```python
def exact_key(question: str) -> str:
    return hashlib.sha256(normalize(question).encode()).hexdigest()

def get_semantic(embedding: list[float]) -> tuple[dict, float] | None:
    with db.connect() as conn:
        row = conn.execute(
            "SELECT response, 1 - (embedding <=> %s::vector) AS similarity FROM semantic_cache "
            "ORDER BY embedding <=> %s::vector LIMIT 1",
            (db.vector_literal(embedding), db.vector_literal(embedding)),
        ).fetchone()
```

- **`app/assistant/main.py`** (linhas 57–86): chama `cache.get_exact`, `cache.get_semantic`, `cache.put_exact` e `cache.put_semantic` sem passar `tenant_id`.
