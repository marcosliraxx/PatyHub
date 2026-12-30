# PatyHub Premium 4.0.0 — Central unificada

Projeto Windows em homologação, derivado da versão 3.0 do Codex. Este canal público preserva o canal anterior ArcMod.

## Uma única Central
A interface padrão no Windows usa janela de aplicativo própria; se o WebView2 não estiver disponível, a Central tenta uma janela de aplicativo Edge independente. O navegador padrão é preservado para as tarefas externas.
Conversas, missões, agentes, provedores, memória, metas, monitoramento, pesquisa e dados, espaços, Estúdio, entrada, aprovações e auditoria usam o mesmo menu e a mesma interface, sem a janela separada Painel 3.0.

## Uso
- A Central abre por padrão em http://127.0.0.1:8766. Reinícios e atualizações usam o mesmo endereço; conflitos não são desviados silenciosamente.
- Extraia o ZIP inteiro e execute somente INSTALAR.vbs. O instalador reutiliza Python e dependências, mantém backup dos dados locais e prepara Ollama por padrão (conforme solicitado pelo proprietário).
- Feche a Central anterior antes da instalação. O computador permanece com a mesma conta Windows para acesso às credenciais protegidas.
- Para futuras atualizações, basta clicar no botão Atualizar do cabeçalho. O código é público, não é necessário token. O canal desta edição é homologacao-3.
- Acompanhamento móvel: servidor próprio HTTPS no cPanel, pareamento local de uso único e fila com permissões existentes. Tailscale continua disponível como opção. A Central precisa ficar em execução.
- As funcionalidades locais e a arquitetura corporativa planejada estão detalhadas em PatyHubPremium/COMPARATIVO_PROJETO.txt e PatyHubPremium/LEIA-ME.txt. Integrações que exigem infraestrutura ou credenciais não são ativadas automaticamente.

## Validação
Na pasta PatyHubPremium, execute python app.py --check --no-browser e python -m unittest discover -s tests. A validação no computador Windows e no celular real continua necessária; serviços externos, VM corporativa e pagamentos reais não são provisionados pela instalação local.
