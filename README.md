# PatyHub Premium 4.0.7 — Central unificada

Projeto Windows em homologação, derivado da versão 3.0 do Codex. Este canal público preserva o canal anterior ArcMod.

## Uma única Central
A interface padrão no Windows usa janela de aplicativo própria; se o WebView2 não estiver disponível, a Central tenta uma janela de aplicativo Edge independente. O navegador padrão é preservado para as tarefas externas.
Conversas, missões, agentes, provedores, memória, metas, monitoramento, pesquisa e dados, espaços, Estúdio, entrada, aprovações e auditoria usam o mesmo menu e a mesma interface, sem a janela separada Painel 3.0.

## Uso
- A Central abre por padrão em http://127.0.0.1:8766. Reinícios e atualizações usam o mesmo endereço; conflitos não são desviados silenciosamente.
- Extraia o ZIP inteiro e execute somente INSTALAR.vbs. O instalador reutiliza Python e dependências, mantém backup dos dados locais e reutiliza o Ollama já disponível, ou prepara o modelo leve conforme a opção do instalador. Após confirmar a conta, a IA local é detectada e testada automaticamente. Recursos extras permanecem opcionais.
- Feche a Central anterior antes da instalação. O computador permanece com a mesma conta Windows para acesso às credenciais protegidas.
- Para futuras atualizações, basta clicar no botão Atualizar do cabeçalho. O código é público, não é necessário token. O canal desta edição é homologacao-3.
- Acompanhamento móvel: servidor próprio HTTPS no cPanel, pareamento local de uso único e fila com permissões existentes. Tailscale continua disponível como opção. A Central precisa ficar em execução.
- As funcionalidades locais e a arquitetura corporativa planejada estão detalhadas em PatyHubPremium/COMPARATIVO_PROJETO.txt e PatyHubPremium/LEIA-ME.txt. Integrações que exigem infraestrutura ou credenciais não são ativadas automaticamente.

## Assistente expansível
- Assistente animada é a primeira tela. Todas as configurações e ferramentas abrem no painel lateral da própria assistente. O widget flutuante do Windows aparece ao lado da janela e pode ser ocultado.
- Central de Recursos verifica hardware e prepara Ollama, transcrição local e biblioteca de imagens mediante confirmação.
- Visão da tela exige seleção, revisão e consentimento; o modo operador mantém autorizações existentes.
- Transcrição offline e voz local dependem do modelo instalado e das vozes do Windows.

## Validação
Na pasta PatyHubPremium, execute python app.py --check --no-browser e python -m unittest discover -s tests. A validação no computador Windows e no celular real continua necessária; serviços externos, VM corporativa e pagamentos reais não são provisionados pela instalação local.


### Referências visuais e licenças
A nuvem neural e o humanoide (incluindo os quadros do atalho flutuante) são adaptações do projeto [OpenUltron](https://github.com/codeWithNitish01/OpenUltron), revisão `b17508f0b3a995313b14b2f9684f09e6c69dfcac`, Apache-2.0, com avisos preservados nos arquivos `web/neural-orb.js` e `web/neural-humanoid.js`. A Paty adapta as cores, os estados reais e a apresentação, com renderização local e sem dependências de CDN. A cabeça tridimensional é derivada de *Infinite 3D Head Scan*, de Lee Perry-Smith / Infinite Realities, CC BY 3.0, distribuída com three.js r170 (MIT); foi remodelada por OpenUltron e empacotada localmente. Licenças e créditos completos nos arquivos de renderização. O projeto não é afiliado a OpenUltron ou aos autores de OpenJarvis.
