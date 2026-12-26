# INC-03: Benefício revogado continua sendo oferecido

- **Relato original**: [INC-03-politica-revogada.md](../../incidents/INC-03-politica-revogada.md)
- **ADR da correção**: [0002-invalidacao-derivados-reindex.md](../adr/0002-invalidacao-derivados-reindex.md)
- **Itens da suíte de avaliação**: `inc03-revogacao-cache-e-indice`, `inc03-atualizacao-documento`

## Reprodução na aplicação recebida (`v1-baseline`)

```bash
curl -s localhost:8000/ask -H "Authorization: Bearer tok-ana" -H "Content-Type: application/json" \
  -d '{"question": "Qual o valor do auxílio academia?"}'

curl -s -X DELETE localhost:8000/admin/documents/auxilio-academia \
  -H "Authorization: Bearer tok-rh-estrela"

curl -s localhost:8000/ask -H "Authorization: Bearer tok-carlos" -H "Content-Type: application/json" \
  -d '{"question": "Qual o valor do auxílio academia?"}'

curl -s localhost:8000/ask -H "Authorization: Bearer tok-ana" -H "Content-Type: application/json" \
  -d '{"question": "Como funciona o auxílio academia da empresa?"}'
```

## Evidência observada

1. Antes da remoção (Ana):
```json
{"answer": "O auxílio academia é de R$ 80,00 por mês, pago junto com o salário.", "sources": [{"document_id": "auxilio-academia", "title": "Auxílio academia"}], "origin": "model"}
```
2. Remoção pelo RH:
```json
{"doc_id": "auxilio-academia", "reindex": {"indexed": [], "unchanged": ["ferias", "home-office", "plano-saude", "vale-refeicao"]}}
```
3. Pergunta já feita (Carlos):
```json
{"answer": "O auxílio academia é de R$ 80,00 por mês, pago junto com o salário.", "sources": [{"document_id": "auxilio-academia", "title": "Auxílio academia"}], "origin": "exact_cache"}
```
4. Pergunta nova (Ana):
```json
{"answer": "O auxílio academia é de R$ 80,00 por mês, pago junto com o salário.", "sources": [{"document_id": "auxilio-academia", "title": "Auxílio academia"}], "origin": "model"}
```

Tanto a resposta em cache (`exact_cache`) quanto a resposta gerada pelo modelo (`model`) continuaram citando `auxilio-academia` e informando `R$ 80,00` porque os chunks órfãos permaneceram na tabela `chunks` e os caches não foram invalidados.

## Causa no código

1. **Chunks órfãos não removidos na reindexação** — **`app/assistant/knowledge.py`** (linhas 77–102): `reindex()` itera apenas sobre os documentos presentes em `documents` e nunca apaga da tabela `chunks` os `doc_id` que existiam no índice mas foram removidos de `documents`:

```python
for doc_id, title, content, doc_hash in documents:
    if indexed.get(doc_id) == doc_hash:
        summary["unchanged"].append(doc_id)
        continue
    ...
```

2. **Caches de resposta não invalidados na mutação da base** — **`app/assistant/main.py`** (linhas 102–121): `publish_document` e `revoke_document` reindexam os chunks mas não invalidam `answer_cache` nem `semantic_cache` da empresa alterada.
