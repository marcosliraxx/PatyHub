# PatyHub Premium · Empresa Digital

Central de agentes e operações locais para Windows. Versão estável: **2.2.0**.

## Instalar ou migrar
Na primeira instalação desta versão, extraia o pacote completo e clique somente em `INSTALAR.vbs`. A Central mantém as conversas, credenciais, preferências e histórico de missões no perfil Windows existente.

## Novidades
- Trabalho autônomo: fila persistente, autorização prévia e revogável, agendamento, acompanhamento, pausa e parada.
- Acesso pelo celular: painel privado HTTPS via Tailscale, pareamento com código temporário; tarefas, progresso, resultados e controles, mesmo em outra rede quando ambos os dispositivos estiverem conectados.
- Atualização pelo botão do cabeçalho: canal privado GitHub, credencial de leitura única protegida pelo Windows; publicação verificada por commit e hashes, instalação em uma área temporária, backup e recuperação.
- Ollama local: preparação gráfica opcional, reutilização do ambiente e dos modelos existentes, progresso e cancelamento.
- Comandos, rotinas, missões, documentos Word e provedores automáticos da 2.1.0 preservados.

## Funcionamento
O computador precisa estar ligado e a Central em execução. A fila pode continuar com o navegador fechado; tarefas que dependam da interface Windows aguardam uma sessão interativa desbloqueada. A Central não desbloqueia o Windows, não contorna controles do sistema, e não realiza ações irreversíveis ou sensíveis sem autorização adequada. É possível configurar o início junto com o login e evitar suspensão enquanto houver trabalho.

Para o celular, instale o Tailscale nos dois aparelhos, entre com a mesma conta e use **Acesso pelo celular** no PatyHub. Não use Funnel nem abra portas do roteador. O painel acompanha atividade e resultados. Opcionalmente, permite prévias temporárias de páginas públicas no navegador isolado do operador. Não transmite a tela completa do Windows.

Para o atualizador, use uma credencial fine-grained do GitHub com acesso somente a este repositório e permissão **Contents: Read-only**. Não compartilhe a credencial. O programa não guarda tokens no repositório.

## Desenvolvimento
O código fica em `PatyHubPremium/`. Execute `python -m unittest discover -s tests` nessa pasta. A publicação é identificada por `patyhub-release.json` na raiz, com versão e SHA-256 de cada arquivo da aplicação no mesmo commit. Uma versão nova só deve ser publicada após testes e atualização conjunta do manifesto.
