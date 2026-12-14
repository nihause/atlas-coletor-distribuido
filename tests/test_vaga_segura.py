import pytest

from atlas_worker.collectors.limite import FonteIndisponivel, Limitador, Resposta


class Servidor:
    def __init__(self, autorizada=True, permissao='permissao'):
        self.autorizada, self.permissao = autorizada, permissao
        self.confirmacoes = 0

    async def vaga_segura(self, *args):
        return {'pausa': False, 'espera_s': 0, 'permissao': self.permissao}

    async def confirmar_vaga(self, *args):
        self.confirmacoes += 1
        return {'autorizada': self.autorizada}


@pytest.mark.asyncio
@pytest.mark.parametrize('autorizada,permissao,executa', [(True, 'p', True), (False, 'p', False), (True, '', False)])
async def test_consulta_exige_confirmacao(autorizada, permissao, executa):
    servidor = Servidor(autorizada, permissao)
    limite = Limitador(servidor, 'datajud', seguranca=(1, 'reserva', 'impressao'))
    chamadas = []

    async def consulta():
        chamadas.append(True)
        return Resposta(200, {})

    if executa:
        await limite.requisitar(consulta)
    else:
        with pytest.raises(FonteIndisponivel):
            await limite.requisitar(consulta)
    assert bool(chamadas) is executa
    assert servidor.confirmacoes == int(bool(permissao))

@pytest.mark.asyncio
@pytest.mark.parametrize('perda_em', ['vaga-segura', 'confirmar-vaga'])
async def test_perda_de_comunicacao_nao_repete_nem_chama_fonte(cfg, perda_em):
    import httpx
    from atlas_worker.client import RadarClient, ServerUnavailable

    rotas = []
    def servidor(req):
        rota = req.url.path.rsplit('/', 1)[-1]
        rotas.append(rota)
        if rota == perda_em:
            # Simula também resposta perdida depois de o Radar processar o pedido.
            raise httpx.ReadError('conexão interrompida', request=req)
        return httpx.Response(200, json={'dados': {'pausa': False, 'espera_s': 0, 'permissao': 'p'}})

    client = RadarClient(cfg, transport=httpx.MockTransport(servidor))
    limite = Limitador(client, 'datajud', seguranca=(1, 'reserva', 'impressao'))
    chamadas = []
    async def fonte():
        chamadas.append(True)
        return Resposta(200, {})
    try:
        with pytest.raises(ServerUnavailable):
            await limite.requisitar(fonte)
        assert rotas.count(perda_em) == 1
        assert not chamadas
    finally:
        await client.aclose()
