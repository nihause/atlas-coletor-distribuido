## Situação atual — pré-lançamento 0.2.6 publicado

[Release 0.2.6](https://github.com/nihause/atlas-coletor-distribuido/releases/tag/v0.2.6), commit ddc4a2c, PR #2 integrado. [CI de publicação](https://github.com/nihause/atlas-coletor-distribuido/actions/runs/46933320172) aprovado, incluindo upgrade 0.2.5 real nos runners Windows/Ubuntu. Assinaturas e integridade dos instaladores publicados conferidas. A estável continua 0.2.5; instalação do pré-lançamento é manual, preservando os caminhos existentes conforme ATUALIZACOES.md. Nenhum PC físico foi atualizado. Registros anteriores abaixo são histórico.

# Documento integral e admissão no Radar

O coletor envia dados públicos originais; somente o Radar decide a admissão definitiva. A resposta HTTP de recepção não deve ser apresentada como aprovação de processo novo. O resumo compatível permanece, mas não prova documento completo nem assunto confirmado.

A partir desta preparação 0.2.6, documento acima de 4 MB (bytes UTF-8) não é reduzido silenciosamente. Fica em arquivo JSON privado, de nome SHA-256, no subdiretório `pre-importacao` de `state_dir`; repetição é idempotente. A tarefa permanece falha/retomável, sem confirmação falsa de conclusão. Não existe ainda fragmentação para transmitir esse arquivo. Monitorar espaço e tratar os arquivos grandes por evolução de transporte autorizada. Não copiar documentos privados ao GitHub.

A coleta passa pelos limites globais do Radar e preserva a regra de sigilo. O servidor confere novamente os dados. Sem assunto oficial validado, o CNJ novo fica na preparação do Radar; não entra em filtros comuns ou Office. Recepção de documentos completos já disponíveis permite promoção automática sem outra consulta ao DataJud.

No Radar foram implantados fila, admissão transacional, gatilhos de proteção, painel e histórico de eventos com complementos. O repositório próprio do Radar não foi identificado; código preparado localmente para versionamento seguro. A documentação de operação fica em `/var/www/html/docs/pre-importacao-assunto.md` e `docs/inteligencia-processual-fontes.md` nesse servidor. Não reaplicar mudanças de integração antigas sobre a instalação atual.

Esta branch não publica atualização nos PCs. Instaladores e manifestos assinados exigem a homologação de Windows/Ubuntu e o fluxo de Release descrito em `docs/ATUALIZACOES.md`. O contrato HTTP local não comprova instalação física nem comportamento do Office externo.

## Publicação verificada em 02/12/2026

Código preparado 0.2.6: commit `3588a9a`, [PR #2](https://github.com/nihause/atlas-coletor-distribuido/pull/2). [CI Linux/Windows](https://github.com/nihause/atlas-coletor-distribuido/actions/runs/46887912936) aprovado, incluindo segurança/pacotes. Não há Release 0.2.6; a estável continua 0.2.5. O teste HTTP Radar agora também comprova que a promoção conserva o executor Atlas autenticado (13 verificações). Isso não comprova consumo pelo aplicativo Office externo nem instalação física.
