# Exclusão de conversa sincronizada: contrato para próximo ciclo

**Situação nesta versão (4.0.31): não disponível pelo portal.** A Central
Windows é a autoridade do histórico. A exclusão local já usa
`ChatService.delete(id)`, que bloqueia conversas e operadores ativos,
remove a conversa e seus registros de operador vinculados, sem remover
missões independentes ou arquivos. O espelho online recebe a lista de IDs
removidos pelo `ChatMirror` e o servidor elimina somente os registros do
dispositivo/geração correspondente. O portal hoje pode ler o espelho e
enviar mensagens a uma conversa existente, mas `allow_history` **não**
autoriza apagar a conversa local. Não existe operação de exclusão,
arquivamento paralelo, nem botão fictício nesta entrega.

## Protocolo necessário

1. **Permissão local separada, desligada por padrão:** autorizar expressamente
   “Excluir conversas sincronizadas pelo portal”, nunca inferir de
   `allow_chat`, `allow_history`, permissões de configuração ou tarefas.
   Vincular ao ID estável da conta licenciada, à geração e à revisão
   aleatória da concessão. Revogar imediatamente ao desativar histórico,
   desconectar ou trocar geração; nova concessão invalida comandos antigos.
2. **Identidade do dispositivo:** o poll autenticado deve confirmar o
   `device_id` do token; o cliente verifica o mesmo proprietário estável
   já vinculado (não basta e-mail ou nome). Cada pedido inclui
   `owner_id, device_id, generation, grant_revision, chat_id, request_id`
   e metadados da conversa exibida (`updated_at,total`), sem texto extra.
   A Central aceita somente IDs efetivamente indexados e confirmados neste
   espelho/geração; reforçar o registro de catálogos ACKados no ChatMirror.
3. **Pedido individual e confirmado:** novo POST com CSRF, confirmação
   explícita e indicação de que a exclusão ocorre no Windows e no portal,
   não apenas na tela. Sob bloqueios de conta/dispositivo, conferir
   titularidade, licença, geração, autorização, estado e conversa exata.
   Inserir job próprio `chat_delete` com idempotência pelo ID e conteúdo
   exatos; rejeitar comando antigo, cruzado, sem concessão ou com chat ativo.
   Nenhum pedido de exclusão em massa.
4. **Execução local e recibo:** confirmar identidade e metadados atuais
   novamente sob os mesmos bloqueios usados pelo ChatService. Persistir
   intenção antes de chamar `ChatService.delete(chat_id)`; não repetir
   após crash/resultado incerto. Deduplicar pelo ID e conteúdo do comando;
   não transformar ausência sem recibo em prova de exclusão. Se conversa
   mudar durante a espera, solicitar nova confirmação. A operação não
   dispara IA, não lê anexos, não toca outras conversas/dispositivos.
5. **Confirmação online:** job aceito não equivale a excluído. Exibir pedido
   pendente, recusado, incerto ou confirmado somente conforme recibo real.
   Validar o ACK autenticado contra job, proprietário, dispositivo,
   geração e ID específico; remover o espelho e jobs de chat associados
   apenas após confirmação, ou pela sincronização normal da exclusão local.
   Preservar recibo da operação sem conteúdo; nenhuma ressurreição.
6. **Compatibilidade:** migração aditiva de capability/revisão/enum de job,
   flags ausentes tratadas como falsas, reinicialização e revogação
   testadas. Afirmar suporte somente quando portal e Windows o anunciaram.
   A UI desktop e móvel usa a mesma operação, sem revelar chaves ou IDs
   de outros clientes.

## Aceitação obrigatória

Testar permissão ausente, habilitação explícita, revogação antes de entrega,
revogação/reabilitação na mesma geração, troca de conta/token/dispositivo,
geração antiga, conversa concorrente/alterada, ID de conversa não
sincronizada, CSRF, duplicata idêntica e divergente, queda após intenção
ou execução, ACK forjado/incorreto, e isolamento de duas contas/dois
dispositivos. Verificar que arquivos e missões independentes permanecem
intactos. Validar o fluxo completo Windows–MySQL–portal antes de disponibilizar
o botão.
