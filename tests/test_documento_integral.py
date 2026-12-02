"""Documento original do DataJud: segue inteiro no registro (sem descarte de campos), dentro dos limites de tamanho."""
import pytest
from atlas_worker.collectors.normalize import DocumentoAcimaLimite, MAX_DOCUMENTO, record
from atlas_worker.worker import Worker

CNJ = "00000000000000000001"


def _hit(extra=None, movs=1):
    src = {"numeroProcesso": CNJ, "grau": "G1", "classe": {"codigo": 7, "nome": "Procedimento Comum", "campoNovo": "x"},
           "orgaoJulgador": {"codigo": 9161, "nome": "Vara", "codigoMunicipioIBGE": 4118204},
           "assuntos": [[{"codigo": 10, "nome": "A"}]], "formato": {"codigo": 1, "nome": "Eletrônico"}, "sistema": {"codigo": 1, "nome": "PJe"},
           "movimentos": [{"codigo": 26, "nome": "Distribuição", "dataHora": "2024-01-10T10:00:00.000Z",
                           "complementosTabelados": [{"codigo": 1, "valor": 2, "nome": "x", "descricao": "d"}]}] * movs,
           "campoQueNaoExistiaAntes": {"a": [1, 2]}}
    src.update(extra or {})
    return {"_id": "TJPR_G1_1", "_source": src}


def test_registro_leva_o_documento_original_completo():
    h = _hit()
    r = record(h)
    assert r["documento"] == h["_source"]                       # nenhum campo descartado
    assert r["documento"]["campoQueNaoExistiaAntes"] == {"a": [1, 2]}
    assert r["documento"]["movimentos"][0]["complementosTabelados"][0]["codigo"] == 1
    assert r["numero_cnj"] == CNJ and r["sistema"] == "PJe"     # o resumo reduzido continua para conferência


def test_documento_gigante_nao_segue_reduzido():
    with pytest.raises(DocumentoAcimaLimite):
        record(_hit({"texto": "x" * (MAX_DOCUMENTO + 10)}))


def test_limite_considera_bytes_utf8():
    with pytest.raises(DocumentoAcimaLimite):
        record(_hit({"texto": "á" * (MAX_DOCUMENTO // 2 + 10)}))


def test_lotes_respeitam_itens_e_bytes():
    regs = [{"numero_cnj": str(i).zfill(20), "documento": {"t": "y" * 1000}} for i in range(60)]
    lotes = Worker._lotes_datajud(regs, 25, 10**9)
    assert [len(l) for _, l in lotes] == [25, 25, 10] and [i for i, _ in lotes] == [0, 25, 50]
    por_bytes = Worker._lotes_datajud(regs, 25, 5000)
    assert all(len(l) <= 4 for _, l in por_bytes) and sum(len(l) for _, l in por_bytes) == 60     # nada se perde
    assert [x["numero_cnj"] for _, l in por_bytes for x in l] == [r["numero_cnj"] for r in regs]    # ordem preservada
    um = Worker._lotes_datajud([{"documento": {"t": "z" * 9000}}], 25, 5000)
    assert len(um) == 1 and len(um[0][1]) == 1                  # registro maior que o teto segue sozinho


def test_lotes_contam_bytes_unicode():
    regs = [{"documento": {"t": "á" * 1000}} for _ in range(3)]
    assert [len(l) for _, l in Worker._lotes_datajud(regs, 25, 4500)] == [2, 1]


def test_original_pendente_e_privado(tmp_path):
    from types import SimpleNamespace
    w = object.__new__(Worker)
    w.cfg = SimpleNamespace(state_dir=tmp_path)
    documento = _hit()["_source"]
    w._preservar_documento(documento)
    w._preservar_documento(documento)
    arquivos = list((tmp_path / "pre-importacao").glob("*.json"))
    assert len(arquivos) == 1
    import json, os
    assert json.loads(arquivos[0].read_text()) == documento
    if os.name != "nt":
        assert arquivos[0].stat().st_mode & 0o777 == 0o600
    with pytest.raises(ValueError):
        w._preservar_documento({"nivelSigilo": 1})


async def test_coletor_preserva_original_grande_sem_concluir_reduzido(monkeypatch):
    import httpx
    from atlas_worker.collectors.datajud import DataJud, LoteIncompleto
    from atlas_worker.tasks import ParamsDatajudLote
    from atlas_worker.collectors import normalize

    class Limite:
        async def requisitar(self, requisicao):
            return await requisicao()

    h = _hit()
    salvos = []
    monkeypatch.setattr(normalize, "MAX_DOCUMENTO", 10)
    def responder(request):
        return httpx.Response(200, json={"hits": {"total": {"value": 1, "relation": "eq"}, "hits": [h]}})
    async with httpx.AsyncClient(transport=httpx.MockTransport(responder)) as http:
        coletor = DataJud(Limite(), http, "teste", preservar=salvos.append)
        with pytest.raises(LoteIncompleto):
            await coletor.lote(ParamsDatajudLote(tribunal="TJPR", alias="api_publica_tjpr", cnjs=[CNJ]))
    assert salvos == [h["_source"]]


async def test_documento_restrito_nao_e_salvo_nem_enviado(monkeypatch):
    import httpx
    from atlas_worker.collectors.datajud import DataJud
    from atlas_worker.tasks import ParamsDatajudLote
    from atlas_worker.collectors import normalize

    class Limite:
        async def requisitar(self, requisicao):
            return await requisicao()

    h = _hit({"nivelSigilo": 1})
    salvos = []
    monkeypatch.setattr(normalize, "MAX_DOCUMENTO", 10)
    async with httpx.AsyncClient(transport=httpx.MockTransport(lambda r: httpx.Response(200, json={"hits": {"total": 1, "hits": [h]}}))) as http:
        coletor = DataJud(Limite(), http, "teste", preservar=salvos.append)
        assert await coletor.lote(ParamsDatajudLote(tribunal="TJPR", alias="api_publica_tjpr", cnjs=[CNJ])) == ([], [])
    assert salvos == []


@pytest.mark.parametrize("total", [None, "1", False, 0])
async def test_resposta_total_inconsistente_nao_confirma_documento(total):
    import httpx
    from atlas_worker.collectors.datajud import DataJud, LoteIncompleto
    from atlas_worker.tasks import ParamsDatajudLote

    class Limite:
        async def requisitar(self, requisicao):
            return await requisicao()

    resposta = {"hits": {"total": total, "hits": [_hit()]}}
    async with httpx.AsyncClient(transport=httpx.MockTransport(lambda r: httpx.Response(200, json=resposta))) as http:
        with pytest.raises(LoteIncompleto):
            await DataJud(Limite(), http, "teste").lote(ParamsDatajudLote(tribunal="TJPR", alias="api_publica_tjpr", cnjs=[CNJ]))
