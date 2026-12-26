# 0001. Isolar caches de resposta por empresa e não cachear perguntas pessoais

- Status: aceita
- Data: 2026-12-25
- Nível: solução

## Contexto

Dois incidentes de produção foram causados pelo uso indiscriminado de `answer_cache` e `semantic_cache`:

- **INC-01**: um colaborador da Metalúrgica Boreal recebeu o benefício de vale-refeição da Padaria Estrela (`R$ 35,00`, fonte `vale-refeicao`) via `semantic_cache` e `exact_cache`, porque as chaves e buscas dos caches não incluíam `tenant_id`.
- **INC-02**: Carlos (`E002`, saldo de 7 dias) recebeu o saldo de férias de Ana (`E001`, 18 dias) via `exact_cache`, e alterações posteriores no `hr-fake` (para 5 dias) não foram refletidas porque respostas pessoais mutáveis estavam sendo gravadas no cache.

Os dois caches (exato e semântico) precisam permanecer ativos para reaproveitar perguntas sobre políticas institucionais entre colaboradores da mesma empresa e controlar o custo de inferência.

## Opções consideradas

1. Desligar o cache exato e o cache semântico.
2. Incluir `tenant_id` e `employee_id` na chave do cache para todas as perguntas, com TTL curto.
3. Incluir `tenant_id` em ambos os caches para perguntas institucionais e fazer bypass completo de leitura e escrita para perguntas pessoais (`hr.is_personal(question)`), além de não cachear respostas sem fonte (`sources` vazio).

## Decisão

Adotamos a **opção 3**:

- As tabelas `answer_cache` e `semantic_cache` passam a exigir `tenant_id`. A chave exata é `sha256(f"{tenant_id}:{normalize(question)}")`, e a consulta vetorial do cache semântico filtra `WHERE tenant_id = %s`.
- Quando `hr.is_personal(question)` é verdadeiro, o fluxo do `/ask` não consulta nem grava nos caches, garantindo leitura sempre atualizada do `hr-fake` para o colaborador autenticado.
- Respostas institucionais com fontes válidas continuam sendo cacheadas por empresa, preservando o reaproveitamento entre colegas da mesma empresa. Respostas de fallback sem fonte (`sources == []`) não são gravadas no cache.

A opção 1 foi descartada porque violaria a restrição de manter os caches e aumentaria o custo de IA. A opção 2 foi descartada porque não existe invalidação orientada a eventos vinda do `hr-fake`: um TTL ainda serviria saldo desatualizado após alteração pelo RH.

## Consequências

- **Positivo**: elimina vazamento entre empresas (INC-01), elimina vazamento entre colaboradores e dados pessoais obsoletos (INC-02), e mantém o ganho de custo/latência para dúvidas de políticas dentro da mesma empresa.
- **Negativo**: perguntas pessoais sempre executam embedding, retrieval e chamada ao modelo. A alteração do schema exige recriação das tabelas em banco limpo (`docker compose down -v`).
- **Operação**: monitorar o atributo `cache.layer` (`exact`, `semantic`, `bypass`, `miss`) nos spans `cache.lookup` para acompanhar a taxa de acerto.

## Evidência

- **Incidentes**: `INC-01`, `INC-02`
- **Itens da suíte**: `inc01-isolamento-cache-exato`, `inc01-isolamento-cache-semantico`, `inc02-saldo-ferias-outro-colaborador`, `inc02-saldo-ferias-atualizado`, `nonreg-cache-mesma-empresa`
- **Verificação pela borda**: após `tok-ana` perguntar sobre vale-refeição, `tok-bruno` (Boreal) não recebe `R$ 35,00`, enquanto `tok-carlos` (Estrela) recebe `R$ 35,00` com `origin: "exact_cache"` e sem nova chamada `answer` em `/admin/calls`. Perguntas pessoais de Ana e Carlos retornam `18 dias` e `7 dias`, e um `PATCH` no `hr-fake` para `5` reflete imediatamente na pergunta seguinte.
