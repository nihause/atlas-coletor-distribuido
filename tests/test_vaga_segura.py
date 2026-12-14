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
