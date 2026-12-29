# Atualização 3.1.1

O canal homologacao-3 tornou-se público por autorização do proprietário. A partir de 3.1.1, o botão Atualizar consulta automaticamente a publicação, sem token. Use a conversa única para pedidos explícitos ou perguntas. O guia histórico abaixo descreve a linha de homologação anterior.

# PatyHub Premium 3.1.0 · Guia de atualização

**Edição para homologação.** O ZIP contém o sistema completo derivado do 2.2.0. A instalação local pode ser testada agora. A arquitetura corporativa do PDF foi implementada parcialmente. Veja a tabela abaixo antes de conectar serviços ou dados sensíveis.

## Atualizar no Windows

1. Termine as missões em andamento e feche a Central pelo atalho **Encerrar PatyHub Premium**. Feche também os serviços opcionais, se já os estiver usando. Guarde uma cópia de `%LOCALAPPDATA%\PatyHubPremium` em local protegido. Não desinstale a versão anterior.
2. Extraia o ZIP inteiro em uma pasta nova. Mantenha **INSTALAR.vbs** ao lado da pasta **PatyHubPremium**. Execute **INSTALAR.vbs** na mesma conta Windows usada no 2.2.1. Ollama vem marcado (downloads podem ocupar vários GB). A instalação pode baixar Python e bibliotecas. Marque a opção de navegador de IA para pesquisar e monitorar páginas públicas.
3. O instalador solicita o encerramento da Central anterior, cria uma cópia verificada do SQLite existente em `%LOCALAPPDATA%\PatyHubPremium\backups` e testa a nova aplicação em banco temporário. O código anterior fica em uma pasta PatyHub-anterior no diretório de programas do usuário. As chaves DPAPI dependem da mesma conta Windows.
4. Abra a Central e confirme a versão 3.1.0 no rodapé. Confira as conversas, os provedores, os projetos e as permissões antes de voltar a usar a autonomia. As ferramentas novas estão diretamente no menu lateral da Central. Para conferir o funcionamento local, execute Diagnostico.cmd e Testar.cmd na instalação. O instalador Windows não foi executado no ambiente Linux de desenvolvimento.
5. Se precisar reverter, encerre a Central e preserve uma cópia dos dados atuais, inclusive os arquivos WAL e SHM. Use o instalador 2.2.0 original e restaure a cópia integral anterior com o aplicativo fechado, em pasta de dados limpa. Não misture arquivos WAL ou SHM antigos com uma cópia do SQLite. A reversão perde alterações feitas depois do backup se não forem preservadas separadamente.

## Canal de atualização

Esta edição de homologação usa o canal GitHub privado homologacao-3. O canal ArcMod preserva a versão 2.2.1. Após instalar o ZIP 3.1.0 e validar o Windows, as próximas versões da linha 3.x poderão ser instaladas pelo botão Atualizar sistema.

## Primeiro uso

- **Memórias** permite criar, fixar, pesquisar, editar e excluir fatos. Só marque **Usar no chat** quando puder enviar o texto aos provedores autorizados. A alteração vale para novas respostas. Mensagens anteriores, preferências antigas, cópias de segurança e dados já enviados continuam existindo.
- **Metas** usa a autorização de Trabalho autônomo. Cada verificação pode consumir créditos. A condição procura texto no resultado da missão. A Central precisa ficar em execução e o computador precisa estar ligado. Apagar uma meta não cancela uma tarefa já na fila.
- **Monitoramento** compara o início do texto público de uma página em intervalos de no mínimo 15 minutos. Mudanças e resumos da manhã e da noite aparecem na **Entrada**. Páginas com conteúdo variável podem gerar alertas sem mudança relevante.
- **Pesquisa e dados** aceita até 20 endereços públicos e tabelas separadas por ponto e vírgula. A pesquisa compara trechos das páginas informadas. O extrator cria um parser local de coluna e testa o resultado antes de registrá-lo. Confira a Entrada antes de enviar qualquer informação para a IA.
- **Espaços** organiza projetos, notas e tarefas. O compartilhamento requer serviço HTTPS separado. **Estúdio** cria versões com o mesmo título e formato. Use linhas com três hifens para separar seções. Um exemplo de tabela para Excel está abaixo.
- **Auditoria** exporta o registro em JSON. O painel da missão original conserva os controles para pausar, revisar ou cancelar. A seção **Aprovações** integra somente criações curtas de arquivos com o gateway opcional.
- **Voz** usa a conta OpenAI Realtime já prevista na Central. Compartilhar tela envia imagens periódicas da janela escolhida ao provedor e pode ter custo. Para digitar dados sensíveis, encerre o compartilhamento e aguarde a confirmação da pausa de visão do operador. A pausa não protege outras janelas, extensões ou gravações do sistema operacional.

```text
Mês;Valor
Janeiro;1200
Fevereiro;1500
Total;=SUM(B2:B3)
```

## Cobertura do PDF

| Área | Disponível nesta edição | Limite atual |
|---|---|---|
| Isolamento | Docker, gVisor, Xvfb, perfil AppArmor, cofre criptografado, processo Sentinel e saída de inferência por socket | Sem VM provisionada ou firewall eBPF instalado. O modo Windows continua local. A implantação completa com sockets e perfil AppArmor exige homologação. |
| Proteção | Filtros de OTP e links, envelopes de dados, classificação opcional por Ollama, registro de decisões | Cobertura parcial. Sem OCR de instruções ocultas ou interceptação universal de todo tráfego. |
| Acesso remoto | Transmissão WebRTC das prévias autorizadas do navegador público, pausa de observação, ponte mTLS para dois aplicativos | Sem controle remoto completo de mouse e teclado, login de sites ou terminal transmitido. Não digite senhas no operador. |
| Hatch e autonomia | Planejamento, especialistas em paralelo, compactação do histórico de ações, pesquisa, extração, metas, vigias e resumos | Orquestração parcial. Sem instalação autônoma de código arbitrário. O agendador depende da Central e o resumo não importa calendário externo. |
| Dados | SQLite WAL, PostgreSQL opcional, busca vetorial opcional, espaços por convite, registro protegido contra alterações comuns | Não há sincronização automática entre bancos, auditoria externa inviolável ou administração completa de usuários. |
| Criação | PDF, DOCX, XLSX com fórmulas permitidas, PPTX, HTML interativo simples, cartões PNG e vídeos MP4 sem áudio | Edição do texto-fonte e download por versão. Sem edição genérica de arquivos importados, geração de mídia por IA ou hospedagem pública. |
| Canais | Avatar animado por estado de fala, imagens de tela opcionais, entrada por webhook, PWA para links e texto | Exige configuração. Sem sincronização labial por fonemas, latência garantida, anexos de todos os canais ou caixa de e-mail provisionada. |
| Finanças e A2A | Simulador de compra com valor, comerciante e validade. Biblioteca de negociação de horários assinada | Sem Stripe Issuing real, checkout automático, rede pública de agentes ou integração completa com agendas. |

## Verificação

Na entrega do Codex, a suíte Linux passou em 271 testes, incluindo os 251 originais. A migração foi conferida com banco de exemplo gerado pelo código 2.2.0. O Chromium gerou e baixou os sete formatos do Estúdio. Foram verificados o núcleo com gVisor sem rede, os sockets com provedor simulado, PostgreSQL/pgvector e SQLite com vetores de teste e uma transmissão WebRTC local com imagem sintética. A imagem Docker com navegador foi compilada. O limite de disco impediu iniciar essa imagem completa. Nenhuma compra, chamada paga, mensagem externa ou implantação na conta do usuário foi feita.

A configuração e os limites dos serviços estão em **PatyHubPremium/deploy/README.md**. Guarde o ZIP e o guia mesmo depois de instalar.
