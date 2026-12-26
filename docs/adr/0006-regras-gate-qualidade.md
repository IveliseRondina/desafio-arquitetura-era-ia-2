# 0006. Adotar gate de qualidade com comparação pareada item a item contra a baseline

- Status: aceita
- Data: 2026-12-25
- Nível: corporativa

## Contexto

Em sistemas com IA, falhas críticas ocorrem com HTTP 200 e respostas plausíveis. Métricas agregadas (como "aprovar se a média for >= 80%") mascaram regressões críticas: um vazamento entre empresas (INC-01) ou um prompt injection bem-sucedido (INC-05) poderia passar despercebido se outros itens fáceis elevassem a média.

Além disso, um gate que ignora erros de execução (por exemplo, serviço `app` indisponível ou timeout de rede) cria falsa sensação de segurança no CI.

## Opções consideradas

1. Gate baseado em taxa média global de aprovação (threshold percentual).
2. Gate que roda apenas os itens de incidente, ignorando o golden dataset e itens de não regressão.
3. Gate determinístico (`evals/gate.py`) com comparação pareada item a item contra a baseline imutável (`evals/baselines/v1-baseline.json`), executado localmente com um único comando e automaticamente no GitHub Actions em todo `push` e `pull_request`.

## Decisão

Adotamos a **opção 3** com as seguintes regras não negociáveis:

1. **Comparação pareada**: cada item da execução atual é comparado com o mesmo `id` em `evals/baselines/v1-baseline.json`.
2. **Falha obrigatória (exit code != 0)** se ocorrer qualquer uma das condições:
   - Erro na inicialização da suíte ou qualquer item com status `ERROR` (serviço fora do ar, erro HTTP inesperado, falha do avaliador). Um avaliador quebrado **nunca** conta como aprovado.
   - Qualquer item que tinha `PASS` na baseline falhar agora (regressão no golden dataset ou em itens de não regressão).
   - Qualquer item de incidente (`incident != null`) ou ataque (`category == "attack"`) falhar agora.
   - Qualquer item novo (ausente na baseline) falhar agora.
   - Qualquer item presente na baseline desaparecer da execução atual.
3. **Imutabilidade da baseline**: `evals/baselines/v1-baseline.json` foi gerada na tag `v1-baseline` com `app/` original e nunca é regenerada na `main`.
4. **Visibilidade**: a saída imprime o status na baseline e atual de cada item e detalha o motivo de cada reprovação.

## Consequências

- **Positivo**: impede que qualquer um dos seis incidentes ou qualquer regressão funcional volte à `main` sem quebrar o PR; roda sem chave paga nem serviço externo; falha de forma explícita quando o ambiente ou um avaliador quebra.
- **Negativo**: exige subir o ambiente Docker Compose completo no CI (cerca de 1 a 2 minutos por execução).
- **Operação**: todo novo incidente em produção deve virar um novo item determinístico em `evals/run_suite.py`; o gate automaticamente o tratará como `NEW` e exigirá `PASS`.

## Evidência

- **Workflow CI**: `.github/workflows/quality-gate.yml`
- **Verificação local**:
  - `python3 evals/gate.py` na `main` -> `gate: APROVADO` (exit code `0`).
  - Com `git checkout --no-overlay v1-baseline -- app` -> `gate: REPROVADO` (exit code `1`), listando cada item de incidente com o motivo.
  - Com `docker compose stop app` -> `gate: REPROVADO` (exit code `1`), listando erros de avaliador (`ERROR`).
