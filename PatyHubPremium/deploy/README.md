# PatyHub 3.0.0 · Guia técnico de homologação

O instalador Windows mantém a instalação pessoal. A célula Linux e os serviços no host são uma implantação separada. Antes de qualquer uso com dados reais, valide as fronteiras de rede, a segregação de contas, os consentimentos e a recuperação de backups. Não publique a porta da Central na internet.

## Instalação local para desenvolvimento

Na raiz de PatyHubPremium, com Python 3.11 ou 3.12 e ambiente virtual ativo, use os comandos abaixo. O diagnóstico e a suíte principal funcionam sem provedores. As bibliotecas de integração têm testes opcionais.

```sh
python -m pip install -r deploy/requirements.txt
python -m playwright install chromium
python app.py --check
python -m unittest discover -s tests -v
python app.py --no-browser --port 8787
```

Abra http://127.0.0.1:8787 no mesmo computador. A autenticação local confia no usuário da máquina. O painel móvel tem autenticação própria com Tailscale e pareamento. A Central continua ativa em segundo plano com a janela fechada. O agendador usa a mesma instância para não disputar a fila nem reiniciar trabalhos em andamento. Mantenha o processo sob supervisão para operação contínua. Um serviço sem sessão gráfica não deve operar janelas do Windows.

## Segurança e célula Linux

O modo pessoal guarda chaves pelo DPAPI no Windows e conserva as verificações originais de consentimento. O Sentinel pode avaliar as ações no processo local ou via socket. A composição em deploy/compose.yaml requer uma VM Linux administrada, Docker rootless, runtime runsc, perfil AppArmor paty-cell carregado no host, diretórios próprios e permissões de socket. O host não foi provisionado pelo instalador. Não reutilize os dados ou chaves de uma instalação pessoal dentro da célula.

1. Prepare uma conta paty-sentinel sem privilégios de administração. Reserve um diretório 0700 para PATY_VAULT fora dos volumes. Reserve deploy/edge para sockets e deploy/ui e deploy/workspace para o UID 10001 do contêiner. Ajuste ACLs considerando o mapeamento de IDs do Docker rootless. A conta do agente precisa apenas de acesso aos sockets no diretório edge. Garanta que o runtime suporte os sockets de host necessários, incluindo bind para a UI. Não compartilhe o socket do Docker.
2. Na conta do Sentinel, defina PATY_SENTINEL_SOCKET e PATY_HOST_SOCKET como caminhos absolutos de edge/sentinel.sock e edge/egress.sock. Defina PATY_ENDPOINTS com a lista de URLs HTTPS completas aprovadas, separadas por vírgula. Não configure PATY_EGRESS_SOCKET no host. Use apenas endpoints oficiais de confiança. O endereço final inclui o caminho de geração, por exemplo https://api.openai.com/v1/chat/completions.
3. Execute os comandos abaixo nessa conta a partir de PatyHubPremium. O primeiro solicita uma chave sem eco e exibe uma referência. Proteja a referência. Os dois últimos devem rodar em processos separados sob supervisão. Em reinícios, o supervisor deve garantir que o socket anterior foi liberado. Faça backup protegido do cofre.
   
   ```sh
   python -m patyhub.sentinel_security.authd_vault https://api.openai.com/v1/chat/completions
   python -m patyhub.sentinel_security.sentinel_daemon
   python -m patyhub.sentinel_security.egress_proxy
   ```
4. Valide o perfil e os mapeamentos antes de executar `docker compose -f deploy/compose.yaml up --build`. A célula usa network_mode none, sistema de arquivos somente leitura e Xvfb. Na máquina do proprietário, um encaminhador restrito a loopback pode usar `socat TCP-LISTEN:8787,bind=127.0.0.1,reuseaddr,fork UNIX-CONNECT:deploy/ui/central.sock`. Use túnel privado na mesma porta se a VM for remota. No provedor de texto, selecione modelo manual e use somente a referência do cofre.
5. Para reproduzir o teste do núcleo, use `docker build --target core -f deploy/Dockerfile.cell -t paty-core:3 .` e `docker run --rm --runtime=runsc --network none --read-only --tmpfs /tmp --cap-drop ALL --security-opt no-new-privileges paty-core:3 python app.py --check`. O teste cobre o núcleo. Uma inicialização ponta a ponta com AppArmor, sockets e navegador ainda é necessária na VM alvo.

O proxy usa RPC em socket Unix com lista explícita de destinos de inferência. Ele não implementa um proxy transparente HTTP/MCP. Navegação externa, descoberta automática de modelos e recursos que exigem rede direta ficam indisponíveis na célula. A marca de leitura privada é conservadora, por processo de saída, e reinicia com o serviço. A autorização final por hash das ações de arquivo permanece na Central. A política independente não impede que um processo comprometido use os direitos já concedidos à célula. Não há garantia de isolamento completo do PDF. O cofre e sua chave residem na conta do serviço, sem HSM.

## Banco e buscas

O padrão é SQLite WAL. A primeira abertura anexa a tabela de auditoria ao banco existente. Os gatilhos rejeitam UPDATE e DELETE no log. Um administrador do banco ainda pode modificar o esquema. Os dados dos projetos, memórias, mensagens e arquivos podem conter conteúdo privado em disco. Use criptografia de volume e backups protegidos.

Para uma instalação PostgreSQL separada, configure um banco dedicado PostgreSQL 16 com pgvector, instale psycopg e configure um perfil de serviço libpq. Defina PATY_PG_SERVICE com o nome do perfil. Use autenticação de sistema ou serviço protegido e não passe a senha na linha de comando. Na primeira abertura, o usuário precisa criar o esquema, a função e os gatilhos de auditoria. Use uma única Central por banco. A configuração inicia um banco separado, sem importar automaticamente o SQLite. O instalador e o atualizador local não fazem backup do PostgreSQL. Não alterne bancos esperando sincronização.

Sem PATY_EMBED_MODEL a pesquisa usa trechos literais. Se desejar busca vetorial, configure esse nome para um modelo de embeddings instalado no Ollama local. A consulta calcula os vetores temporariamente com pgvector ou sqlite-vec. Os textos pesquisados incluem as memórias locais desativadas para o chat. O classificador opcional PATY_GUARD_MODEL usa outro modelo de texto instalado no Ollama, na porta 11434. Em caso de falha do classificador configurado o trecho externo é bloqueado. O filtro heurístico pode mascarar números comuns e não detecta toda instrução disfarçada.

## Integrações opcionais do host

Não coloque arquivos de credenciais no pacote. Configure somente serviços que deseja usar. Separe a conta de serviços, utilize TLS, limite o acesso aos webhooks e proteja os segredos de cada processo.

- O gateway e o serviço de espaços usam o SQLite local. Aponte PATY_DATA para a pasta de dados se usar caminho personalizado. Inicie a Central primeiro. O gateway é iniciado com `python -m patyhub.channels.gateway` em 127.0.0.1 na porta 8789. Publique apenas as rotas necessárias por um proxy HTTPS, com limites de tamanho e frequência.
- Para /telegram, defina PATY_TELEGRAM_OWNER com o identificador do usuário e PATY_TELEGRAM_SECRET com o segredo do webhook. Somente textos de chats privados desse usuário entram na fila de revisão.
- Para /whatsapp, defina PATY_WHATSAPP_SECRET com o App Secret, PATY_WHATSAPP_OWNER com o número do proprietário em dígitos e PATY_VERIFY_TOKEN com o segredo do desafio. Para envio, adicione PATY_WHATSAPP_PHONE com o ID do telefone Business e PATY_WHATSAPP_TOKEN com a credencial de API. Confira a versão Graph API em channels/approvals.py e as regras de janela de atendimento do provedor. O botão no painel enfileira o pedido. Somente criação de arquivo novo com resumo integral de até 900 caracteres é elegível. O cartão oferece aprovar uma vez ou negar. Confira o estado na missão antes de repetir. Não há permissão permanente por mensagem.
- Para /email, configure PATY_EMAIL_SECRET. Um adaptador do domínio deve autenticar a origem e entregar os bytes RFC 822 por POST com X-Paty-Signature igual ao HMAC-SHA256 hexadecimal do corpo usando o segredo. O PatyHub gera uma entrada para revisão e uma sugestão de resposta simples. A rota não configura DNS, caixa postal nem SMTP. Não envia e-mails.
- Para compartilhar notas e tarefas, configure um host HTTPS exclusivo cujo proxy aponta apenas para 127.0.0.1 na porta 8791. Execute `python -m patyhub.channels.spaces`. Na Central, PATY_SPACES_URL deve ser a origem HTTPS sem caminho. Gere convites de leitura ou edição em Espaços. Qualquer possuidor do link recebe a função correspondente até revogação. Os links contêm um segredo após #. O servidor guarda seu resumo. Revogue convites expostos.
- Execute `python -m patyhub.mcp_connectors.server gmail` por stdio sob conta isolada com PATY_OAUTH de leitura. Também aceita calendar, drive, notion, slack ou github. Separe processos e permissões. Os conectores oferecem listagem e exigem cliente MCP. Não há OAuth interativo, escrita nem integração automática com o chat.
- Companion requer certificados mTLS próprios, uma CA exclusiva, PATY_CA, PATY_CERT e PATY_KEY em cada extremidade. Execute `python -m patyhub.desktop_companion.host calculator` ou substitua calculator por editor. O servidor escuta no loopback 8790. Use túnel privado com certificado válido para o nome de destino. No Windows ou macOS, configure PATY_BRIDGE com a URL wss e execute `python -m patyhub.desktop_companion.windows_bridge`. O usuário confirma a abertura no próprio PC. Tk e websockets são necessários.
- A2A em channels/a2a_protocol.py é uma biblioteca Ed25519 com pareamento de chaves públicas e horários em comum. Use o teste test_a2a para entender o fluxo. Transporte, agenda, cadastro de contatos e confirmação bilateral de reunião em produção ainda exigem integração. O módulo de pagamentos é apenas um simulador local em centavos BRL. Nenhum meio de pagamento real é emitido ou cobrado.
