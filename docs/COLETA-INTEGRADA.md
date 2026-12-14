## Vaga segura em desenvolvimento (0.2.11, não publicada)

Para consultas DataJud, o cliente preparado pede vaga por tarefa e confirma após a espera, antes de chamar a fonte. O Radar compara a impressão da chave pública com sua configuração e confere reserva e pausas; falha de confirmação impede a consulta. Não há fallback ao protocolo antigo. As rotas e o cliente foram testados por HTTP isolado; duas reservas concorrentes usaram o orçamento compartilhado e perdas simuladas antes ou depois da autorização impediram chamada externa. Falhas de comunicação não repetem o pedido automaticamente. A solução ainda depende de deduplicação entre tarefas, empacotamento e teste físico, e não garante atomicidade com a fonte ou deduplicação entre tarefas diferentes. A versão 0.2.10 já publicada permanece disponível.

# Coleta integrada DJEN + DataJud — 0.2.8

O DJEN é a descoberta principal dentro das tarefas autorizadas pelo Radar. A versão não liga descoberta geral por vara nem cadernos desativados. Cada tarefa mantém favorito, parâmetros e período autorizados. O servidor distribui simultaneamente DJEN e DataJud; pausa DataJud não interrompe DJEN.

## Entrega e complementação

Cada página DJEN pode gerar lotes antes de terminar o dia. O dia só é confirmado depois de validar todas as páginas/partições, inclusive o teto de 10 mil publicações. Tribunal/meio mantêm o filtro original; saturação sem partição segura falha sem avançar o checkpoint. Os 10 mil são publicações, não CNJs distintos. Republicações são preservadas por identificador; repetição do mesmo identificador é deduplicada. JSON completo permanece no lote, sem descartar campos não projetados. Não inferir vínculo advogado/parte apenas por coexistirem na publicação.

O Radar persiste cada lote antes de confirmar. Desconhecidos ficam na pré-importação. Coletores 0.2.8 podem receber esses CNJs, agrupados por tribunal (até 50), usando o mesmo arrendamento do promotor local. Outros trabalhadores pulam a reserva. Renovação, expiração, falha e conclusão usam cerca; resposta antiga não toma uma nova reserva. Recepção oficial válida disponibiliza a promoção pelo trabalhador existente e o motor universal; sentença/laudo não são requisitos de admissão.

Antes do DataJud, o Atlas procura resposta completa no cache privado por tribunal/CNJ, válida por uma hora (servidor pode exigir zero ou até 24 horas). Cache exclui sigilosos; corrupção/expiração consulta a fonte. Apenas consulta com total exato, sem timeout/erro/shards falhos, alimenta o cache. Resposta incompleta divide o lote; 429/504 não provocam tempestade de lotes menores. Durante pausa global, o Radar pode reservar tarefa somente_local aos clientes 0.2.8: reaproveita cache e mantém faltantes pendentes, sem pedir vaga nem consultar a fonte. Limite global e Retry-After (segundos ou data HTTP) são respeitados. O Radar usa o controle de revisita dos conhecidos e não envia itens da pré-importação que já têm prova pronta.

## Persistência e atualização

Lote público vai a arquivo privado antes do envio, com gravação atômica e fsync. Só depois de persistido=true grava checkpoint confirmado e remove o envio pendente. Falha de comunicação conserva tarefa/original e tenta retomada a cada minuto; reserva perdida conserva o arquivo pendente para recuperação, sem concluir sob credencial/reserva alheia. Esses arquivos órfãos não são automaticamente reenviados sob outra tarefa: a nova coleta autorizada redescobre os itens. Não apagar a pasta para resolver falhas.

Cache DataJud conserva o original completo e evita nova consulta ao retomar. Chaves novas incluem conteúdo completo; checkpoint de DJEN antigo mantém sua chave na retomada para não recontar lotes já confirmados. Lotes novos são limitados também por bytes. Originais DataJud acima do limite de transporte de 4 MB continuam preservados na pasta pre-importacao, sem envio reduzido ou conclusão falsa. Transporte segmentado ainda pendente.

Configurações, identidade, credenciais locais, preferências, filas, checkpoints e logs continuam fora do pacote. Nenhuma migração destrutiva foi adicionada. O CI verifica upgrade Ubuntu 0.2.2/0.2.3/0.2.4/0.2.5/0.2.6 e Windows 0.2.4/0.2.5/0.2.6, as versões com instaladores publicados; 0.2.1 não tem Release oficial disponível. Diagnóstico nunca inicia coleta. Não representa instalação nos PCs do escritório.

## Evidências, indicadores e limites

Resumo distingue publicações selecionadas distintas, CNJs distintos, requisições DataJud e CNJs reutilizados do cache. Radar guarda indicadores declarados separadamente de seus contadores de persistência. A soma entre tarefas não equivale a CNJs globais distintos. Acontecimentos/assuntos continuam no motor universal do Radar, com origem/evidência/grau; desconhecido não significa inexistente. Não foi implementada interpretação jurídica completa de valores, conclusões periciais ou resultado vigente de cadeias complexas de recursos.

Pré-lançamento: indisponibilidade real do DataJud impede validar nova admissão ponta a ponta em produção; falta homologação nos computadores físicos, transporte de originais grandes e acesso direto ao Atlas servidor separado. Não promover automaticamente ao canal estável enquanto esses impedimentos não forem tratados. Office permanece intacto. Instalar o pré-lançamento manualmente sobre o mesmo usuário/local, preservando --env; canal /releases/latest continua estável anterior.

## Transporte 0.2.9

Lotes maiores que 3 MiB usam o transporte segmentado do [contrato](CONTRATO-API.md). O original permanece no spool privado até a confirmação integral; os segmentos já persistidos são retomados. Teto inicial de 16 MiB por lote completo. Os limites anteriores descritos para 0.2.8 ficam substituídos somente nesta versão; excedentes continuam preservados/pendentes.
