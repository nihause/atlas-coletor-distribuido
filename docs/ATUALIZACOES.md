## Windows e Linux a partir de 0.2.4

Veja [instalação Windows/Linux](windows-linux.md). O instalador Windows x64 inclui Python/Qt, cria atalho no menu Iniciar e usa instalação por usuário. Atualizações Windows usam `manifest-windows.json` e `manifest-windows.sig`; Linux mantém `manifest.json`/`manifest.sig`, sem quebrar Atlas 0.2.2/0.2.3. Ambos verificam assinatura Ed25519 e pacote/plataforma antes de instalar. No Windows, o instalador aguarda a saída do aplicativo e preserva AppData. Não requer sudo nem instalação externa de Python. O certificado Authenticode não está disponível; o instalador inicial pode mostrar aviso de editor desconhecido.

## Distribuição oficial 0.2.2

Repositório público: https://github.com/nihause/atlas-coletor-distribuido.

A publicação oficial usa a tag `v0.2.2` na `main`, com testes, auditoria, empacotamento e assinatura pelo GitHub Actions. O Release inclui `.deb`, SHA-256, `manifest.json` e `manifest.sig`. Consulte as [notas da versão](releases/v0.2.2.md) e o registro de publicação no LOG-IA para os detalhes da validação. A versão 0.2.2 foi publicada e validada em 15/11/2026, pelo Actions 43727933187.

# Atualização gráfica e publicação oficial — Atlas 0.2.2

## Uso no computador coletor

A janela ocupa 94% da altura útil e respeita o monitor, sem maximizar. O painel foi reorganizado em duas linhas de indicadores e conexão compacta. Em 1100×700 e 1180×970, a coleta simples cabe sem rolagem e todos os indicadores ficam visíveis. Em conteúdo excepcionalmente grande, fontes ampliadas ou várias tarefas longas, a rolagem de segurança continua disponível para não cortar informações.

A aba Atualizações consulta automaticamente ao abrir e a cada seis horas. Mostra versão instalada, última publicada, horário, novidades, download e instalação. O repositório oficial agora é público e dispensa token. O campo opcional continua disponível para instalações que usem repositório privado, somente em memória. Nunca usar a chave Radar nesse campo. Não existe instalação automática sem consentimento.

Use Verificar atualizações → Baixar atualização → Atualizar agora. Atualizar agora também baixa, caso necessário. A autenticidade é verificada por Ed25519 com chave pública incorporada, manifesto oficial e SHA-256. Somente Ubuntu 24.04 e arquitetura publicada são aceitos; downgrade é recusado. Sem manifesto assinado, a atualização fica bloqueada, mesmo com checksum válido.

Se estiver coletando, o Atlas suspende novas reservas, mantém heartbeat/renovação e aguarda todas as tarefas atuais concluírem. Não usa o encerramento com prazo de 30 segundos para atualizar. Cancelar atualização libera novas reservas. O usuário pode cancelar enquanto aguarda a coleta. Desativação pelo Radar ou perda de reserva continuam respeitando o contrato 1, sem conclusões inventadas.

Após a coleta, o pkexec pede autorização gráfica do Ubuntu. O executável instalado de propriedade de root faz uma cópia privada do pacote e verifica novamente assinatura, versão, arquitetura, tamanho, SHA e metadados Debian. Só então chama apt-get para instalar o pacote oficial e resolver dependências, sem permitir remoções. Não lê .env nem salva senha. A confirmação da versão vem de dpkg-query. Em caso de erro, a interface informa e mantém os arquivos de configuração; não há promessa de rollback transacional do apt/dpkg.

O reinício aguarda a saída do processo anterior antes de abrir a nova janela, e mantém as travas de instância. Reutiliza o mesmo --env e reconecta se a coleta estava ativa. WORKER_NAME, WORKER_TOKEN, RADAR_API_URL, concorrência, heartbeat, nível de log, logs, checkpoints, preferências e autostart ficam fora do pacote. Uma instalação por usuário não altera as configurações de outro.

### Primeira atualização da versão 0.2.1

O atualizador 0.2.1 não possui verificação de assinatura nem instalação integrada. Para entrar no fluxo novo, pare a coleta, feche o Atlas e instale manualmente o .deb 0.2.2 oficial. Depois, as próximas versões poderão ser instaladas pela aba Atualizações. Não executar serviço/CLI antigo junto da GUI.

## Publicar versões futuras

1. Revisar código e documentação; atualizar pyproject.toml e atlas_worker.__version__ juntos.
2. Abrir PR e aguardar todos os testes, Gitleaks (histórico completo), pip check, pip-audit e empacotamento passarem. Integrar à main.
3. Confirmar que não existem tag/Release para a versão. A primeira publicação pública 0.2.2 foi autorizada e concluída em 15/11/2026. Não sobrescrever versões existentes. O commit da tag não pode conter [skip ci] ou instruções equivalentes, que podem impedir o workflow.
4. Criar e enviar tag vX.Y.Z apontando para o commit validado da main. Commits normais geram artifacts; só tags publicam Releases.
5. O workflow testa, verifica segredos/dependências, confere tag versus versão, gera .deb/checksum, assina manifest.json com ATLAS_RELEASE_SIGNING_KEY e produz manifest.sig. A verificação local do manifesto garante que a chave corresponde à pública incorporada.
6. O job de publicação, dependente do sucesso anterior, tem contents:write e anexa pacote, checksum, manifesto e assinatura. Não sobrescreve Release existente. As demais etapas têm somente contents:read. Actions são fixadas por SHA.
7. Conferir o Release, baixar e testar em uma máquina Ubuntu de homologação antes de recomendar atualização dos demais coletores.

A chave privada Ed25519 foi gerada com permissão 600 fora do repositório e armazenada no secret GitHub Actions ATLAS_RELEASE_SIGNING_KEY. Nunca colocar seu conteúdo em argumentos, logs, docs, artifacts ou commits. A cópia local fica na área privada de publicação do mantenedor; protegê-la e manter backup seguro. Apenas release_trust.py, com a chave pública, entra no aplicativo. Rotação exige distribuir primeiro uma versão com confiança atualizada; não trocar silenciosamente a chave e invalidar instalações antigas.

Para gerar manifesto local: executar scripts/assinar-release.py com diretório dos pacotes e chave recebida pelo ambiente ATLAS_RELEASE_SIGNING_KEY, sem imprimi-la. Artefatos sem assinatura não são instaláveis pelo novo atualizador.

## Integração com Radar

O heartbeat já enviava a versão instalada. Agora envia atualizacao opcional com estado e última versão consultada, sem comandos executáveis. O servidor aceita uma lista fechada de estados e versão numérica, guarda em coleta_rotina_config com chave derivada do ID autenticado e mostra no cartão administrativo. Clientes antigos continuam aceitos. Campo desconhecido vira Não informado; não há URL, comando de shell ou instalação remota autorizada pelo Radar.

## Limites da validação

Testes automatizados cobrem GitHub simulado, versão atual/nova, token separado, download interrompido, assinatura/checksum/tamanho inválidos, pacote incompatível, downgrade, instalação simulada com falha, .env preservado, reinício, travas de instância, espera e cancelamento durante coleta, painel sem rolagem e periodicidade automática. Assinatura local do pacote e abertura do binário extraído são conferidas separadamente no LOG-IA.

Não foi executada instalação elevada real, atualização entre dois Releases reais, reinício/reconexão real no PC1, bandeja/autostart GNOME nem teste Windows. Não declarar o fluxo completo homologado antes desses testes. A configuração do PC1 não foi lida nem alterada.

Referências técnicas: [Ed25519 / cryptography](https://cryptography.io/en/latest/hazmat/primitives/asymmetric/ed25519/) e [segurança do GitHub Actions](https://docs.github.com/en/actions/how-tos/secure-your-work).

## Pré-lançamento 0.2.6

A publicação de tags passa a criar **pré-lançamentos**, com `--latest=false`. A estável 0.2.5 continua no canal automático; os clientes antigos usam `/releases/latest` e não oferecem pré-lançamentos. Promover uma versão para estável exige uma decisão posterior, sem sobrescrever tag ou pacote.

Para testar 0.2.6: concluir as tarefas e fechar o Atlas; baixar o instalador da página oficial do pré-lançamento, verificar os manifestos assinados/checksums e instalar sobre a versão anterior no mesmo local. Windows usa o mesmo AppId e instalação por usuário; Ubuntu 24.04 usa o pacote `atlas-coletor` pelo instalador de pacotes (com autorização local). Manter o mesmo usuário, `--env` e diretório de instalação. Não apagar nem recriar a configuração. Preferências, logs, checkpoints e pendências ficam fora dos pacotes. A versão 0.2.1 exige instalação manual para entrar no fluxo assinado; não executar dois coletores simultâneos.

O CI instala a 0.2.5 oficial antes da nova versão e compara arquivos sentinela de configuração, preferências, checkpoint, documento pendente e log; abre somente diagnóstico sem coleta. Não representa teste em todos os PCs ou homologação de backup/restauração de dados reais.

## Pré-lançamento 0.2.8

Mantém o canal estável separado. Veja [coleta integrada](COLETA-INTEGRADA.md) para cache, filas privadas, retomada e limites. O CI cobre todas as versões publicadas com pacote compatível. Instalação em PCs físicos continua uma ação local autorizada pelo usuário, sem apagar configuração/dados.

## Pré-lançamento 0.2.9

[Release oficial](https://github.com/nihause/atlas-coletor-distribuido/releases/tag/v0.2.9) com transporte segmentado e retomada; oito arquivos, CI Windows/Linux e assinaturas verificados. Mantém instalação manual do pré-lançamento, aplicativo fechado, mesmo usuário/local/`--env` e dados externos ao pacote. O canal estável continua 0.2.5. Instalação física ainda não realizada nesta entrega.
