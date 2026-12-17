"""Transporte segmentado: retomada sem perda, SHA integral e confirmação obrigatória."""
import base64
import hashlib
import json

import pytest

from atlas_worker.client import ServerUnavailable
from atlas_worker.collectors.normalize import record
from atlas_worker.progress import Contexto
from atlas_worker.tasks import Tarefa
from tests.conftest import novo_worker
from tests.fakes import doc


async def test_segmentos_retomam_sem_reenviar_confirmados(cfg, mundo):
    w, cl = novo_worker(cfg, mundo)
    raw = ('á' * 2400000).encode()
    partes = {}
    interromper = True
    async def call(metodo, rota, j):
        nonlocal interromper
        assert j['sha256'] == hashlib.sha256(raw).hexdigest()
        if rota.endswith('status'):
            return {'recebidos': list(partes)}
        if rota.endswith('segmento'):
            b = base64.b64decode(j['dados_base64'])
            assert hashlib.sha256(b).hexdigest() == j['sha256_segmento']
            assert j['indice'] not in partes  # a retomada pula os já confirmados
            partes[j['indice']] = b
            if interromper and j['indice'] == 2:
                interromper = False
                raise ServerUnavailable('Resposta perdida depois da persistência')
            return {'segmento_persistido': True}
        assert b''.join(partes[i] for i in sorted(partes)) == raw
        return {'persistido': True}
    cl._call = call
    try:
        with pytest.raises(ServerUnavailable):
            await cl.resultados_segmentados(1, 'reserva', 'original', raw)
        assert len(partes) == 3
        assert (await cl.resultados_segmentados(1, 'reserva', 'original', raw))['persistido']
    finally:
        await cl.aclose(); await w.http.aclose()


async def test_sem_confirmacao_integral_mantem_spool_e_checkpoint(cfg, mundo):
    w, cl = novo_worker(cfg, mundo)
    t = Tarefa(id=1, tipo='datajud_lote', params={'tribunal': 'TJPR', 'cnjs': ['0'*19+'1'], 'alias':'api_publica_tjpr'}, lease_token='x'*32, lease_ate='2099-01-01')
    ctx = Contexto(t)
    h = {'_id': 'grande', '_source': doc('0'*19+'1') | {'texto': 'á'*2200000}}
    lote = [record(h)]
    assert lote[0]['documento'] == h['_source']
    async def falhar(*args): raise ServerUnavailable('Interrupção')
    cl.resultados_segmentados = falhar
    try:
        with pytest.raises(ServerUnavailable): await w._entregar(ctx, 'grande', lote)
        path = cfg.state_dir/'envios-pendentes'/'1'/'grande.json'
        assert json.loads(path.read_text()) == lote and ctx.lotes_ok == []
        async def confirmar(*args): return {'persistido': True}
        cl.resultados_segmentados = confirmar
        await w._entregar(ctx, 'grande', lote)
        await w._entregar(ctx, 'grande', lote)
        assert ctx.lotes_ok == ['grande'] and ctx.itens_enviados == 1 and not path.exists()
    finally:
        await cl.aclose(); await w.http.aclose()


async def test_confirmacao_ausente_e_teto_nao_sao_sucesso(cfg, mundo):
    w, cl = novo_worker(cfg, mundo)
    async def call(metodo, rota, j):
        return {'recebidos': [], 'segmento_persistido': True, 'persistido': False}
    cl._call = call
    try:
        with pytest.raises(ServerUnavailable): await cl.resultados_segmentados(1, 'x', 'y', b'{}')
        with pytest.raises(ServerUnavailable): await cl.resultados_segmentados(1, 'x', 'y', b'x'*(16*1024*1024+1))
    finally:
        await cl.aclose(); await w.http.aclose()

async def test_retomada_entre_checkpoint_e_remocao_do_spool(cfg, mundo):
    w, cl = novo_worker(cfg, mundo)
    t = Tarefa(id=1, tipo='datajud_lote', params={'tribunal': 'TJPR', 'cnjs': ['0'*19+'1'], 'alias':'api_publica_tjpr'}, lease_token='x'*32, lease_ate='2099-01-01')
    ctx = Contexto(t, ['confirmado'])
    path = cfg.state_dir/'envios-pendentes'/'1'/'confirmado.json'
    path.parent.mkdir(parents=True, exist_ok=True)
    lote = [{'numero_cnj': '0'*19+'1'}, {'numero_cnj': '0'*19+'1'}]
    path.write_text(json.dumps(lote))
    try:
        await w._entregar(ctx, 'confirmado', None)
        await w._entregar(ctx, 'confirmado', lote)
        assert ctx.itens_enviados == 2 and not path.exists()
    finally:
        await cl.aclose(); await w.http.aclose()

async def test_retomada_preserva_spool_confirmado_invalido(cfg, mundo):
    w, cl = novo_worker(cfg, mundo)
    t = Tarefa(id=1, tipo='datajud_lote', params={'tribunal': 'TJPR', 'cnjs': ['0'*19+'1'], 'alias':'api_publica_tjpr'}, lease_token='x'*32, lease_ate='2099-01-01')
    ctx = Contexto(t, ['confirmado'])
    path = cfg.state_dir/'envios-pendentes'/'1'/'confirmado.json'
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text('{inválido')
    try:
        with pytest.raises(ServerUnavailable):
            await w._entregar(ctx, 'confirmado', None)
        assert path.exists() and ctx.itens_enviados == 0 and not ctx.contados
    finally:
        await cl.aclose(); await w.http.aclose()

async def test_sigilo_nao_e_confirmado_pelo_protocolo_antigo(cfg, mundo):
    w, cl = novo_worker(cfg, mundo)
    t = Tarefa(id=1, tipo='datajud_lote', params={'tribunal': 'TJPR', 'cnjs': ['0'*19+'1'], 'alias':'api_publica_tjpr'}, lease_token='x'*32, lease_ate='2099-01-01')
    ctx = Contexto(t)
    path = cfg.state_dir/'envios-pendentes'/'1'/'sigilo-teste.json'
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text('[{"nivel_sigilo":1}]')
    async def confirmacao_antiga(*args): return {"persistido": True}
    cl.resultados = confirmacao_antiga
    try:
        with pytest.raises(ServerUnavailable):
            await w._entregar(ctx, 'sigilo-teste', None)
        assert path.exists() and ctx.lotes_ok == []
    finally:
        await cl.aclose(); await w.http.aclose()

async def test_sigilo_reenvio_apos_falha_e_confirmacao_especifica(cfg, mundo):
    w, cl = novo_worker(cfg, mundo)
    t = Tarefa(id=1, tipo='datajud_lote', params={'tribunal': 'TJPR', 'cnjs': ['0'*19+'1'], 'alias':'api_publica_tjpr'}, lease_token='x'*32, lease_ate='2099-01-01')
    ctx = Contexto(t)
    path = cfg.state_dir/'envios-pendentes'/'1'/'sigilo-teste.json'
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text('[{"nivel_sigilo":1}]')
    async def falhar(*args): raise ServerUnavailable('rede indisponível')
    cl.resultados = falhar
    try:
        with pytest.raises(ServerUnavailable): await w._entregar(ctx, 'sigilo-teste', None)
        assert path.exists()
        async def confirmar(*args): return {'persistido': True, 'sigilo_persistido': True}
        cl.resultados = confirmar
        await w._entregar(ctx, 'sigilo-teste', None)
        assert not path.exists()
    finally:
        await cl.aclose(); await w.http.aclose()

async def test_sigilo_retomado_automaticamente_apos_perda_da_reserva(cfg, mundo):
    from atlas_worker.client import LeaseLost
    w, cl = novo_worker(cfg, mundo)
    t = Tarefa(id=1, tipo='datajud_lote', params={'tribunal': 'TJPR', 'cnjs': ['0'*19+'1'], 'alias':'api_publica_tjpr'}, lease_token='x'*32, lease_ate='2099-01-01')
    w.ck.salvar(t.model_dump(mode='json'), [])
    path = cfg.state_dir/'envios-pendentes'/'1'/'sigilo-teste.json'
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text('[{"nivel_sigilo":1}]')
    chamadas = []
    async def tentativa(*args):
        chamadas.append(1)
        if len(chamadas) == 1: raise ServerUnavailable('rede')
        return {'persistido': True, 'sigilo_persistido': True}
    async def expirada(*args): raise LeaseLost('expirada')
    cl.resultados, cl.renovar = tentativa, expirada
    try:
        await w._retomar_pendentes()
        assert path.exists() and w.ck.pendentes()
        await w._retomar_pendentes()
        assert not path.exists() and not w.ck.pendentes() and len(chamadas) == 2
    finally:
        await cl.aclose(); await w.http.aclose()
