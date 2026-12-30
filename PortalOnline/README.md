# PatyHub Portal
Portal PHP 8.1+ / MySQL para o domínio próprio (cPanel). A área pública e a administração mantêm seus ambientes próprios; todo cliente autenticado usa a mesma Central neural da interface local, adaptada de forma responsiva para navegador e celular. O seletor lista os computadores vinculados à conta pelo apelido e exige escolha explícita do destino. A conversa online apresenta tarefas remotas e retornos reais, sem simular conversa local, captura de tela ou métricas de hardware indisponíveis. Controles de conta, planos, downloads, atendimento e gerenciamento de computadores ficam no painel lateral.

## Configuração
- Configure Document Root para a pasta public. A pasta storage deve estar no mesmo diretório pai, fora da raiz web, com modo 0700.
- Ajuste PORTAL_ORIGIN, PORTAL_DB e PORTAL_USER em storage/portal.php. O arquivo contém valores genéricos, nunca senhas.
- Gere um token de configuração de 32 bytes, mantenha-o privado e crie storage/portal-setup.php (modo 0600), retornando PHP com o SHA-256 hexadecimal do token. Acesse ?view=setup e configure a instalação inicial. O bootstrap cria somente tabelas prefixadas ph_ sem apagar outras tabelas. Nunca publique portal-config.php, portal-setup.php, chaves, sessões ou dados.
- Em instalações existentes, execute a migração privada storage/migrate-account.php pelo PHP CLI antes de publicar o novo código, mantendo backup privado. A migração é idempotente.
- Clientes usam o login da conta por navegador para associar a instalação Windows; permissões locais continuam necessárias. As tarefas, resultados e o estado das conexões são segregados por conta e computador. A Central precisa ficar ligada, aberta, conectada e autorizada a receber tarefas.
- O acesso web não é controle remoto universal de tela/terminal; voz, visão e recursos do computador permanecem na Central local. Pausar o acesso impede novas entregas remotas, sem interromper tarefas já recebidas.
- Não há gateway de pagamento, emissão fiscal ou licenciamento comercial automático. Planos e solicitações são administrados manualmente.
- O relay legado permanece em public/relay.php; seu código de instalação privado não deve ser publicado. Se a hospedagem devolver HTTP 406 para requisições legítimas, peça revisão específica da regra de segurança ao suporte, sem desativar a proteção global.

## Atualização de instalação existente em cPanel

Preserve o arquivo `storage/portal-config.php`, as sessões, os dados e os
identificadores reais `PORTAL_DB` e `PORTAL_USER` do
`storage/portal.php` instalado. O código-fonte de distribuição usa nomes de
exemplo; não os sobreponha em uma instalação cujo cPanel aplicou prefixos.
Faça cópia de segurança privada dos arquivos afetados, valide o PHP, execute
a migração compatível e valide **a conexão MySQL usando o código instalado
após a publicação**, não apenas antes dela. Confira também a página de login
(HTTP 200) e que a API rejeita uma credencial de teste inválida (HTTP 403,
nunca HTTP 503). Não registre senhas nem credenciais de clientes.
