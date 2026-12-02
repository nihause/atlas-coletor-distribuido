"""Regressões 0.2.8: envio incremental, persistência antes da rede e reutilização local."""
import json
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime

import httpx
import pytest

from atlas_worker.client import ServerUnavailable
from atlas_worker.collectors.datajud import DataJud
from atlas_worker.collectors.djen import Djen
from atlas_worker.collectors.limite import Limitador, retry_after
from atlas_worker.tasks import ParamsDatajudLote, Tarefa
from tests.conftest import novo_worker
from tests.fakes import doc, item


def test_chave_djen_considera_texto_integral_e_independe_indice():
    a = [{'q': 0, 'item': item(1)}]
    b = json.loads(json.dumps(a)); b[0]['item']['texto'] = 'Texto corrigido pela fonte'
    assert Djen._chave(0, a) != Djen._chave(0, b)
    assert Djen._chave(0, a) == Djen._chave(9, a)


def test_retry_after_data_http_e_segundos():
    assert retry_after('120') == 120
    assert 119 <= retry_after(format_datetime(datetime.now(timezone.utc) + timedelta(seconds=120))) <= 121
    assert retry_after('inválido') is None


async def test_vaga_futura_aguarda_todas_as_parcelas():
    class Client:
        async def vaga(self, fonte):
            return dict(espera_s=135, pausa=False)
    dormidas = []
    async def dormir(s): dormidas.append(s)
    await Limitador(Client(), 'djen', dormir)._aguardar_vaga()
    assert dormidas == [60, 60, 15]


async def test_cache_integral_evitar_nova_consulta_e_expirar(cfg, mundo):
    _, srv, f = mundo
    cnj = '0' * 19 + '1'; f.datajud = {cnj: doc(cnj)}
    w, cl = novo_worker(cfg, mundo)
    p = ParamsDatajudLote(tribunal='TJPR', alias='api_publica_tjpr', cnjs=[cnj])
    try:
        async def buscar(params):
            return await DataJud(Limitador(cl, 'datajud', w._sleep), w.http, 'teste', cache_dir=cfg.state_dir/'cache').lote(params)
        a = await buscar(p); b = await buscar(p)
        assert a == b and a[0][0]['documento'] == f.datajud[cnj]
        assert f.requisicoes['datajud'] == 1
        await buscar(p.model_copy(update={'cache_max_age_s': 0}))
        assert f.requisicoes['datajud'] == 2
    finally:
        await cl.aclose(); await w.http.aclose()


async def test_sigilo_nao_e_escrito_no_cache(cfg, mundo):
    _, _, f = mundo
    cnj = '0' * 19 + '1'; f.datajud = {cnj: doc(cnj, sigilo=3)}
    w, cl = novo_worker(cfg, mundo)
    try:
        d = DataJud(Limitador(cl, 'datajud', w._sleep), w.http, 'teste', cache_dir=cfg.state_dir/'cache')
        assert await d.lote(ParamsDatajudLote(tribunal='TJPR', alias='api_publica_tjpr', cnjs=[cnj])) == ([], [])
        assert not list((cfg.state_dir/'cache').glob('*.json'))
    finally:
        await cl.aclose(); await w.http.aclose()


async def test_offline_guarda_original_antes_envio_sem_avancar_checkpoint(cfg, mundo):
    _, srv, f = mundo
    srv.adicionar_djen(1); f.djen['Banco Exemplo'] = [item(1)]
    w, cl = novo_worker(cfg, mundo)
    await w.iniciar()
    t = Tarefa.model_validate((await cl.reservar(['djen_janela']))['tarefa'])
    async def falhar(*args):
        arquivos = list((cfg.state_dir/'envios-pendentes'/'1').glob('*.json'))
        assert len(arquivos) == 1 and json.loads(arquivos[0].read_text())[0]['item'] == item(1)
        raise ServerUnavailable('Offline simulado')
    real = cl.resultados; cl.resultados = falhar
    await w._executar(t)
    assert w.ck.pendentes() and not w.ck.carregar(1)
    cl.resultados = real
    await w._executar(t)
    assert srv.tarefas[1]['status'] == 'concluida' and not w.ck.pendentes()
    assert not list((cfg.state_dir/'envios-pendentes'/'1').glob('*.json'))
    await cl.aclose(); await w.http.aclose()


async def test_checkpoint_djen_antigo_nao_reconta_lote_confirmado(cfg, mundo):
    import hashlib
    _, srv, f = mundo
    f.djen['Banco Exemplo'] = [item(1)]; srv.adicionar_djen(1)
    w, cl = novo_worker(cfg, mundo)
    await w.iniciar()
    t = Tarefa.model_validate((await cl.reservar(['djen_janela']))['tarefa'])
    chave = '0-' + hashlib.sha1(b'1').hexdigest()[:10]
    await cl.resultados(1, t.lease_token, chave, [{'q': 0, 'item': item(1)}])
    w.ck.salvar(t.model_dump(mode='json'), [chave])
    await w._executar(t)
    assert srv.tarefas[1]['status'] == 'concluida' and srv.tarefas[1]['itens'] == 1
    await cl.aclose(); await w.http.aclose()


async def test_pausa_global_permite_so_cache_sem_declarar_ausente(cfg, mundo):
    _, _, f = mundo
    cnj = '0' * 19 + '1'; outro = '0' * 19 + '2'; f.datajud = {cnj: doc(cnj)}
    w, cl = novo_worker(cfg, mundo)
    try:
        p = ParamsDatajudLote(tribunal='TJPR', alias='api_publica_tjpr', cnjs=[cnj])
        d = DataJud(Limitador(cl, 'datajud', w._sleep), w.http, 'teste', cache_dir=cfg.state_dir/'cache')
        await d.lote(p)
        regs, nao = await d.lote(p.model_copy(update={'cnjs': [cnj, outro], 'somente_local': True}))
        assert len(regs) == 1 and nao == [] and d.pendentes_locais == {outro}
        assert f.requisicoes['datajud'] == 1
    finally:
        await cl.aclose(); await w.http.aclose()
