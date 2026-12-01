# Histórico de versões

## 0.2.6-dev — em desenvolvimento (branch `feat/documento-integral`, não publicada)

- Cada registro do DataJud agora leva `documento`: o `_source` original completo, sem descarte de campos (até 4 MB; acima disso só o resumo segue). O resumo reduzido continua para conferência. O Radar usa o original quando ele confere com o número do processo e mantém a regra de sigilo.
- Lotes de resultados limitados por itens (25) e por tamanho (~3 MB), para caber no limite de 8 MB por requisição do Radar. Chaves de lote passam a usar o índice inicial (`d<início>-<qtd>`); checkpoints de versões anteriores não são reaproveitados para lotes já enviados.
- Requer o Radar com `ingestao_doc_de_atlas` atualizado (campo `documento` ignorado por servidores antigos, sem erro).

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
