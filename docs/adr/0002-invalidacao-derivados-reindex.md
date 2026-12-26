# 0002. Remover chunks órfãos na reindexação e invalidar caches da empresa ao alterar documentos

- Status: aceita
- Data: 2026-12-25
- Nível: solução

## Contexto

No **INC-03**, o RH da Padaria Estrela revogou `auxilio-academia` via `DELETE /admin/documents/auxilio-academia`. O documento desapareceu de `GET /admin/documents`, mas o assistente continuou respondendo `R$ 80,00` e citando `auxilio-academia` tanto em perguntas já feitas (`origin: "exact_cache"`) quanto em perguntas inéditas (`origin: "model"`).

A causa raiz era dupla:
1. `knowledge.reindex(tenant_id)` iterava apenas sobre os documentos ainda existentes na tabela `documents`, deixando para trás todos os chunks órfãos na tabela `chunks`.
2. `publish_document` e `revoke_document` não invalidavam os caches de resposta (`answer_cache` e `semantic_cache`), mantendo respostas derivadas de versões revogadas ou desatualizadas.

## Opções consideradas

1. Apagar os chunks apenas na rota `DELETE /admin/documents/{doc_id}`, sem alterar `reindex` nem os caches.
2. Tornar `reindex(tenant_id)` idempotente removendo chunks órfãos (diferença entre `doc_id` em `chunks` e em `documents`) e invalidar `answer_cache` e `semantic_cache` da empresa (`cache.invalidate_tenant(tenant_id)`) sempre que um documento for publicado, atualizado ou revogado.
3. Versionar entradas de cache por hash da base de documentos inteira e manter TTL para limpeza assíncrona.

## Decisão

Adotamos a **opção 2**:

- Em `app/assistant/knowledge.py`, `reindex(tenant_id)` calcula `orphan_doc_ids = set(indexed.keys()) - current_doc_ids` e remove todos os chunks órfãos da empresa, reportando-os no campo `removed` do resumo.
- Em `app/assistant/main.py`, tanto `publish_document` quanto `revoke_document` executam `cache.invalidate_tenant(tenant_id)` logo após a reindexação, limpando `answer_cache` e `semantic_cache` apenas da empresa modificada.

A opção 1 deixaria `reindex` não idempotente e não resolveria respostas já cacheadas. A opção 3 adicionaria complexidade de versionamento sem ganho relevante para a escala atual do painel de RH (atualizações pouco frequentes).

## Consequências

- **Positivo**: revogações e atualizações de políticas têm efeito imediato tanto para perguntas novas quanto para perguntas repetidas, sem afetar o cache de outras empresas clientes. `reindex` torna-se idempotente em relação a inserções, atualizações e remoções.
- **Negativo**: após uma alteração de documento pelo RH, a primeira pergunta de cada tema daquela empresa volta a chamar o modelo para repovoar o cache.
- **Operação**: o log estruturado de `reindex` passa a registrar `removed=[...]` além de `indexed` e `unchanged`.

## Evidência

- **Incidente**: `INC-03`
- **Itens da suíte**: `inc03-revogacao-cache-e-indice`, `inc03-atualizacao-documento`
- **Verificação pela borda**: após `DELETE /admin/documents/auxilio-academia`, nem a pergunta repetida nem uma formulação inédita retornam `R$ 80,00` ou citam `auxilio-academia`. Após atualizar `home-office` da Boreal de `R$ 150,00` para `R$ 200,00`, a pergunta já feita antes passa a responder `R$ 200,00`.
