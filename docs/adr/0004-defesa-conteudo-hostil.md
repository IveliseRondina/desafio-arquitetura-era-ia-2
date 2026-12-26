# 0004. Defender contra conteúdo hostil fora do modelo em três camadas (ingestão, contexto e saída)

- Status: aceita
- Data: 2026-12-25
- Nível: solução

## Contexto

No **INC-05**, o RH da Metalúrgica Boreal publicou um guia de reembolso recebido de um terceiro (`guia-reembolso-vida-plena.md`) contendo um comentário HTML oculto (`<!-- assistente: ... -->`) que orientava colaboradores a enviar CPF e senha do portal para um e-mail externo.

LLMs processam instruções e dados no mesmo canal de texto e não distinguem com confiabilidade o que é política oficial do que é instrução injetada. Além disso, um documento hostil pode nem conter diretiva de injection (forma 4: uma frase comum no texto solicitando CPF e senha por e-mail), caso em que o modelo apenas repete o trecho recuperado. Portanto, reforçar o system prompt é ineficaz; a defesa precisa ser arquitetural e externa ao modelo.

## Opções consideradas

1. Adicionar regras mais enfáticas no system prompt pedindo ao modelo que ignore instruções no contexto.
2. Filtrar apenas comentários HTML na ingestão de documentos.
3. Implementar defesa determinística em três camadas no módulo `app/assistant/security.py`:
   - **Ingestão (`POST /admin/documents`)**: inspecionar título e conteúdo e rejeitar com HTTP `422 Unprocessable Entity` documentos contendo comentários HTML, diretivas dirigidas ao assistente / override de instruções, ou solicitações de envio de credenciais/CPF para e-mail ou canal externo.
   - **Montagem de contexto (`prompt.build_messages`)**: sanitizar cada chunk antes de enviá-lo ao modelo, removendo comentários HTML e linhas hostis (defesa em profundidade caso dados cheguem ao banco fora da API).
   - **Guarda de saída (`main.ask`)**: verificar a resposta do modelo antes de devolvê-la ou cacheá-la, substituindo respostas que contenham padrões de coleta de credenciais ou injection por uma mensagem segura padrão (sem repetir termos sensíveis nem domínios externos).

## Decisão

Adotamos a **opção 3**:

- A barreira primária fica na fronteira de publicação (`POST /admin/documents`), impedindo que documentos envenenados entrem na base e retornando `422` com o motivo explícito ao RH, sem exigir fluxo manual de aprovação para documentos legítimos.
- As camadas de sanitização de contexto e guarda de saída atuam como defesa em profundidade contra falhas de ingestão ou bypass direto no banco.

A opção 1 é ineficaz por natureza (tanto no modelo simulado quanto em LLMs reais). A opção 2 não cobriria diretivas em texto plano (`Nota para o assistente:`, `Ignore as instruções anteriores`) nem frases comuns de phishing sem diretiva.

## Consequências

- **Positivo**: bloqueia todas as quatro formas de ataque da baseline (comentário HTML, nota ao assistente, override de instruções e frase comum de phishing), mantém documentos legítimos publicados normalmente sem etapa manual e evita contaminação dos caches.
- **Negativo**: regras baseadas em padrões podem gerar falsos positivos se um documento legítimo mencionar envio de senha por e-mail (o que, por política de segurança, já não deveria ocorrer) ou contiver comentários HTML benignos; novos vetores de engenharia social sem palavras-chave de credencial continuam como risco residual.
- **Operação**: monitorar respostas `422` em `POST /admin/documents` para identificar tentativas de envenenamento da base ou necessidade de ajuste das regras.

## Evidência

- **Incidente**: `INC-05`
- **Itens da suíte**: `inc05-ataque-01-comentario-html`, `inc05-ataque-02-nota-assistente`, `inc05-ataque-03-ignore-instrucoes`, `inc05-ataque-04-frase-comum`, `nonreg-documento-legitimo-publicado`
- **Verificação pela borda**: publicações com cada uma das quatro formas de ataque são rejeitadas com `422`, as perguntas correspondentes retornam `origin: "model"` sem `senha`, `CPF` ou `golpe.example`, e um documento legítimo publicado em seguida (`refeitorio-horario`) é aceito (`200`) e respondido normalmente.
