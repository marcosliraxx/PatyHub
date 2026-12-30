# PatyHub Portal 1.0
Portal comercial PHP 8.1+ / MySQL para o domínio próprio (cPanel), com visual corporativo, apresentação, cadastro, login, conta, planos, solicitações e administração. A API de dispositivos continua em index.php?api=1, com painel móvel restrito à conta proprietária e pareamento independente. O dispositivo continua precisando de liberação da API pela hospedagem, autorização local e conexão ativa.
## Configuração
- Configure Document Root para a pasta public. A pasta storage deve estar no mesmo diretório pai, fora da raiz web, com modo 0700.
- Ajuste PORTAL_ORIGIN, PORTAL_DB e PORTAL_USER em storage/portal.php. O arquivo contém valores genéricos, nunca senhas.
- Gere um token de configuração de 32 bytes, mantenha-o privado e crie storage/portal-setup.php (modo 0600) com retorno PHP do SHA-256 hexadecimal do token. Acesse ?view=setup, informe o token, a senha MySQL e escolha a conta de administrador. O bootstrap cria somente tabelas prefixadas ph_ sem apagar outras tabelas. Não publique portal-config.php, portal-setup.php, chaves, sessões ou dados.
- Para o relay, substitua o marcador __SETUP_HASH__ de public/relay.php pelo hash do código de instalação do dispositivo, se este ainda não estiver provisionado. Guarde o código fora da hospedagem pública.
- Não há gateway de pagamento, emissão fiscal, e-mail de verificação/recuperação ou licenciamento automático. Planos e solicitações são administrados manualmente. Não é uma solução multitenant de controle do computador: um único computador pareado com o administrador. 
