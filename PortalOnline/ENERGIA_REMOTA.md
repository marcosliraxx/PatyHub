# Energia e sessão pelo portal

No Windows vinculado, abra Configurações → Permissões → Portal e autorize **Energia e sessão**. A permissão é local, desativada por padrão e exclusiva à geração atual da vinculação. Não é concedida por sincronização ou pelos ajustes remotos existentes. Revogue nessa mesma tela.

No portal, Painel ou Computadores, veja a comunicação do computador e abra **Bloquear**, **Desligar** ou **Reiniciar**. Confira o nome, marque a confirmação específica e envie. Desligamento/reinício são solicitações normais do Windows: aplicativos podem impedir o encerramento para salvar trabalho; nunca se usa /f, elevação ou timeout positivo. A Central recusa se detectar trabalho ou atualização em andamento, inclusive fila pendente. Um comando é entregue apenas uma vez e expira em 12 segundos; não é agendado para quando o dispositivo voltar online. O resultado de aceitação do Windows não comprova que o computador efetivamente bloqueou/desligou/reiniciou; a conexão pode cair antes do recibo. Em caso de falta de confirmação, confira o computador antes de repetir.

A implantação do portal requer primeiro a migração de conta idempotente existente (storage/migrate-account.php pelo CLI), que passa a criar duas tabelas independentes de energia. Não altera as colunas/tabelas existentes. Clientes antigos não anunciam nem recebem comandos de energia. O protocolo permanece autenticado por dispositivo/conta, vinculado à geração e revisão, e cada comando tem recibo/auditoria local. O servidor não recebe credenciais do Windows, caminhos privados nem comandos arbitrários.

Validação automatizada usa adaptadores simulados e fixtures locais, sem execução de bloqueio, desligamento ou reinício reais. Testes físicos no Windows conectado continuam necessários.
