"""Documento original do DataJud: segue inteiro no registro (sem descarte de campos), dentro dos limites de tamanho."""
from atlas_worker.collectors.normalize import MAX_DOCUMENTO, record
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


def test_documento_gigante_nao_vai_mas_o_resumo_sim():
    r = record(_hit({"texto": "x" * (MAX_DOCUMENTO + 10)}))
    assert r["documento"] is None and r["numero_cnj"] == CNJ and r["movimentos"]


def test_lotes_respeitam_itens_e_bytes():
    regs = [{"numero_cnj": str(i).zfill(20), "documento": {"t": "y" * 1000}} for i in range(60)]
    lotes = Worker._lotes_datajud(regs, 25, 10**9)
    assert [len(l) for _, l in lotes] == [25, 25, 10] and [i for i, _ in lotes] == [0, 25, 50]
    por_bytes = Worker._lotes_datajud(regs, 25, 5000)
    assert all(len(l) <= 4 for _, l in por_bytes) and sum(len(l) for _, l in por_bytes) == 60     # nada se perde
    assert [x["numero_cnj"] for _, l in por_bytes for x in l] == [r["numero_cnj"] for r in regs]    # ordem preservada
    um = Worker._lotes_datajud([{"documento": {"t": "z" * 9000}}], 25, 5000)
    assert len(um) == 1 and len(um[0][1]) == 1                  # registro maior que o teto segue sozinho
