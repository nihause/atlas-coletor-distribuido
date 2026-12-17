## 0.2.12 — 2026-12-17 — pré-lançamento

- Corrige contagem na retomada de lote confirmado antes da exclusão do arquivo local; preserva arquivos inválidos. Veja [v0.2.12](releases/v0.2.12.md). CI Linux e Windows aprovado; manifestos assinados e pacotes conferidos. Instalação física ainda não testada.

## 0.2.11 — em desenvolvimento, não publicada

- Preparada confirmação da vaga DataJud por tarefa após a espera, com comparação da configuração de autenticação e recusa conservadora.
- Em perda de comunicação, pedidos de vaga não são repetidos automaticamente e não se consulta a fonte sem confirmação.
- Homologação física e deduplicação entre tarefas pendentes.

## 0.2.10 — 2026-12-03 — pré-lançamento

- Atualização pública sem token GitHub, canal estável/pré-lançamento, spool de lotes em blocos e preservação de preferências. Detalhes: [v0.2.10](releases/v0.2.10.md).

## 0.2.8 — 2026-12-02 — pré-lançamento

- DJEN entrega páginas incrementalmente, preservando validação das partições e checkpoint final.
- Lotes privados duráveis antes do envio; retomada sem nova consulta DataJud quando há original completo recente no cache.
- Chaves por conteúdo, compatibilidade com checkpoint DJEN antigo, controle por bytes e Retry-After em data HTTP.
- Complementação da pré-importação pelo Radar, por tribunal e reserva compartilhada, sem alterar contrato 1.
- Indicadores distinguem publicações, CNJs, requisições e reaproveitamento local.
- CI de upgrades ampliado para todas as versões com pacotes publicados nas duas plataformas.
- Limitações e impedimentos de estabilidade: [coleta integrada](COLETA-INTEGRADA.md).

# Histórico de versões

## 0.2.6 — pré-lançamento

- Original DataJud completo até 4 MB, inclusive complementos e campos novos, acompanha o resumo compatível; não informa aprovação definitiva. O Radar revalida número, origem integral e assunto oficial antes de admitir CNJ novo.
- Documento público acima do transporte fica preservado, privado e deduplicado em `state_dir/pre-importacao/`; a tarefa falha sem envio reduzido e sem confirmação de conclusão. Documentos restritos não são salvos nesse diretório nem enviados. Não há ainda envio fragmentado/reprocessamento automático do arquivo grande.
- O tamanho dos documentos e lotes considera bytes UTF-8. Metadados de completude inconsistentes interrompem a tarefa.
- Radar homologado por HTTP local com o contrato gerado por este normalizador: original idêntico, repetição, promoção sem nova consulta, exclusão de pendentes do Office, paginação e restrição de evidências por filtro. Isso não equivale a instalar nos computadores ou confirmar persistência no Office externo.
- Atualização de checkpoints antigos reenvia o original por chave de lote própria, sem descartar confirmações anteriores. Instaladores preservam configuração, preferências, checkpoints, pendências e logs; upgrade 0.2.5 é verificado nos runners.
- Compatível com contrato 1 e preserva a branch anterior `feat/documento-integral`/`bba760d`. Não altera limites de fontes nem amplia descoberta.

## 0.2.5 — preparada, ainda não publicada

- Início da coleta dez segundos após abrir, cancelável por interação na janela.
- Quatro tarefas como padrão de novas configurações, respeitando os limites do Radar; configurações existentes permanecem intactas.
- Registro de erros sanitizados em JSONL local, com versão e tarefa.
- Coleta diária DJEN com divisão de consultas saturadas por tribunal e meio, sem avançar o checkpoint em caso de falha.
- A complementação adicional de processos e a centralização de erros no Radar não fazem parte desta versão preparada.

## 0.2.4

Instalador Windows x64 autônomo, atalhos, autostart opcional e atualizador assinado por plataforma. Pacote Ubuntu mantido e manifesto compatível com instalações Linux anteriores. Workflow compila e homologa os dois sistemas antes de publicar. Radar detecta plataforma e oferece os dois downloads.

## 0.2.3 — publicada em 15/11/2026

Preenchimento automático da chave pública oficial do CNJ para valores ausentes/vazios, preservando chaves próprias. Mesma regra na GUI e CLI; sem mudança na autenticação Radar ou contrato.

## 0.2.2 — publicada em 15/11/2026

Janela adaptada ao monitor, painel compacto, atualizador automático com assinatura Ed25519, download com progresso, espera cancelável da coleta, instalação gráfica autorizada e reinício coordenado. Telemetria informativa de atualização no Radar. Workflow de tags com auditoria e manifesto assinado. Release oficial: https://github.com/nihause/atlas-coletor-distribuido/releases/tag/v0.2.2. Pacote público e assinatura verificados após publicação.

## 0.2.1

Progresso por tarefa, alvos, contadores e identificação do executor na fila Radar.

## 0.2.0

Primeiro aplicativo gráfico Linux com configuração, logs, bandeja, autostart e empacotamento .deb.
