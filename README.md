# PatyHub Premium 3.1.0 — Central unificada

Projeto Windows em homologação, derivado da versão 3.0 do Codex. Este canal privado preserva o canal anterior ArcMod.

## Uma única Central
Conversas, missões, agentes, provedores, memória, metas, monitoramento, pesquisa e dados, espaços, Estúdio, entrada, aprovações e auditoria usam o mesmo menu e a mesma interface, sem a janela separada Painel 3.0.

## Uso
- Extraia o ZIP inteiro e execute somente INSTALAR.vbs. O instalador reutiliza Python e dependências, mantém backup dos dados locais e prepara Ollama por padrão (conforme solicitado pelo proprietário).
- Feche a Central anterior antes da instalação. O computador permanece com a mesma conta Windows para acesso às credenciais protegidas.
- Para futuras atualizações pelo botão do cabeçalho, configure uma credencial GitHub Contents: Read-only apenas deste repositório privado. O canal desta edição é homologacao-3.
- Acompanhamento móvel privado exige Tailscale nos dois aparelhos, HTTPS habilitado e código de pareamento. A Central precisa ficar em execução.
- As funcionalidades locais e a arquitetura corporativa planejada estão detalhadas em PatyHubPremium/COMPARATIVO_PROJETO.txt e PatyHubPremium/LEIA-ME.txt. Integrações que exigem infraestrutura ou credenciais não são ativadas automaticamente.

## Validação
Na pasta PatyHubPremium, execute python app.py --check --no-browser e python -m unittest discover -s tests. A validação no computador Windows e no celular real continua necessária; serviços externos, VM corporativa e pagamentos reais não são provisionados pela instalação local.
