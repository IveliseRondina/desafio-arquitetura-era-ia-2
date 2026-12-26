# 0003. Posicionar instruções estáticas no prefixo do system prompt e data/hora ao final

- Status: aceita
- Data: 2026-12-25
- Nível: software

## Contexto

No **INC-04**, o custo diário de IA mais que triplicou a partir de 12/08 (de US$ 1,59/dia para US$ 5,43/dia) com o mesmo volume de chamadas e sem nenhum erro HTTP. A análise em `GET /admin/calls` mostrou `cached_tokens: 0` em chamadas consecutivas ao modelo `gpt-fake-large`.

O `app/CHANGELOG.md` mostrou que em 12/08 a data e a hora atuais passaram a ser inseridas no **início** do system prompt (`f"Data e hora atual: {now}\n\n{MANUAL}"`). Como o prompt caching do provider opera por correspondência exata de prefixo a partir de 1.024 tokens (em blocos de 128 tokens, cobrando US$ 0,25/1M em vez de US$ 2,50/1M), variar o timestamp logo no caractere 19 invalidava todo o prefixo estático de ~1.150 tokens (`MANUAL`) em 100% das chamadas.

## Opções consideradas

1. Remover a data e a hora atuais do system prompt.
2. Arredondar a data/hora apenas para o dia (`YYYY-MM-DD`) no início do prompt.
3. Manter o bloco estático `MANUAL` no início do system prompt e mover `Data e hora atual: {now}` para o **final** do system prompt (`f"{MANUAL}\n\nData e hora atual: {now}"`).

## Decisão

Adotamos a **opção 3**:

- `MANUAL` (~4.600 caracteres ≈ 1.150 tokens) ocupa integralmente o prefixo inicial de toda chamada `chat`, garantindo um prefixo compartilhado estável acima do limiar de 1.024 tokens do provider (`cached_tokens >= 1024`).
- A data e a hora atuais (`datetime.now(BRT).isoformat()`) continuam sendo enviadas em toda chamada, mas no sufixo do system prompt, após o bloco cacheável.

A opção 1 viola o requisito de produto (feature de 12/08). A opção 2 removeria a hora atual e ainda quebraria o prefixo na virada do dia.

## Consequências

- **Positivo**: restaura o aproveitamento do prompt caching (`cached_tokens >= 1024` a partir da segunda chamada dentro da janela de 5 minutos), reduzindo em ~90% o custo dos tokens do prefixo estático e diminuindo a latência proporcional aos tokens não cacheados.
- **Negativo**: qualquer edição futura em `MANUAL` deve preservar conteúdo dinâmico sempre após o bloco estático.
- **Operação**: acompanhar `gen_ai.usage.cache_read.input_tokens` nos spans `llm.chat` no Jaeger para detectar regressões silenciosas de custo.

## Evidência

- **Incidente**: `INC-04`
- **Item da suíte**: `inc04-prompt-caching-prefixo`
- **Verificação**: duas perguntas seguidas ao modelo via borda geram `cached_tokens >= 1024` na segunda chamada em `GET /admin/calls?last=10`, e o trace em `APP_ENV=development` confirma a presença de `Data e hora atual:` em `gen_ai.input.messages`.
