"""Consulta em lote ao DataJud (até 50 processos por requisição), no ritmo global. Resposta incompleta divide o lote; 429, 5xx e tempo
esgotado NÃO reduzem o lote (a lentidão é do servidor do CNJ, não do tamanho do pedido)."""
from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path

import logging
import re

import httpx

from ..tasks import ParamsDatajudLote
from .limite import Limitador, Resposta, retry_after
from .normalize import DocumentoAcimaLimite, record

log = logging.getLogger("atlas_worker.datajud")
BASE = "https://api-publica.datajud.cnj.jus.br"


class LoteIncompleto(Exception):
    """A fonte respondeu, mas a resposta não cobre o pedido (timed_out, shards com falha, total maior que o recebido)."""


class DataJud:
    def __init__(self, limitador: Limitador, http: httpx.AsyncClient, api_key: str, progresso=None, preservar=None, cache_dir: Path | None = None, preservar_sigilo=None):
        self.lim, self.http, self.api_key = limitador, http, api_key
        self.progresso = progresso
        self.preservar = preservar
        self.preservar_sigilo = preservar_sigilo
        self.consultas = 0
        self.cache_dir = cache_dir
        self.consultas_evitadas = 0
        self.pendentes_locais: set[str] = set()

    async def _buscar(self, alias: str, cnjs: list[str]) -> list[dict]:
        body = {"size": 3000, "track_total_hits": True, "query": {"terms": {"numeroProcesso": cnjs}}}

        async def fazer() -> Resposta:
            try:
                r = await self.http.post(f"{BASE}/{alias}/_search", json=body, headers={"Authorization": f"APIKey {self.api_key}", "Accept": "application/json"})
            except (httpx.TimeoutException, httpx.TransportError):
                return Resposta(0, None)
            ra = r.headers.get("Retry-After")
            try:
                corpo = r.json() if r.status_code == 200 else None
            except ValueError:
                corpo = None
            return Resposta(r.status_code if (r.status_code != 200 or corpo is not None) else 502, corpo, retry_after(ra))

        r = await self.lim.requisitar(fazer)
        self.consultas += 1
        j = r.corpo or {}
        hits = (j.get("hits") or {}).get("hits")
        total = (j.get("hits") or {}).get("total")
        if not isinstance(hits, list) or total is None or j.get("error") or j.get("timed_out") or (j.get("_shards") or {}).get("failed"):
            raise LoteIncompleto("resposta do DataJud incompleta")
        if self.progresso:
            self.progresso(fase="Lendo registros do DataJud", paginas=self.consultas, lidos=len(hits))
        esperado = total.get("value") if isinstance(total, dict) else total
        if not isinstance(esperado, int) or isinstance(esperado, bool) or esperado < len(hits):
            raise LoteIncompleto("total de documentos do DataJud inconsistente")
        incompleto = (esperado > len(hits)) or (isinstance(total, dict) and total.get("relation", "eq") != "eq")
        if incompleto:
            if len(cnjs) < 2:
                raise LoteIncompleto("resposta incompleta para um único processo")
            m = (len(cnjs) + 1) // 2
            return await self._buscar(alias, cnjs[:m]) + await self._buscar(alias, cnjs[m:])
        return hits

    def _cache_path(self, alias: str, cnj: str) -> Path:
        return self.cache_dir / (hashlib.sha256(f"{alias}|{cnj}".encode()).hexdigest() + ".json")

    async def _local_ou_fonte(self, p: ParamsDatajudLote) -> list[dict]:
        hits, faltam = [], []
        for cnj in p.cnjs:
            try:
                if self.cache_dir is None:
                    raise FileNotFoundError
                cache = json.loads(self._cache_path(p.alias, cnj).read_text(encoding="utf-8"))
                idade = time.time() - cache["consultado_em"]
                if not 0 <= idade < p.cache_max_age_s or cache["cnj"] != cnj:
                    raise ValueError
                docs = cache["hits"]
                if not isinstance(docs, list) or any(
                    not isinstance(h, dict) or h.get("_source", {}).get("numeroProcesso") != cnj
                    or int(h.get("_source", {}).get("nivelSigilo") or 0) > 0 for h in docs
                ):
                    raise ValueError
                hits.extend(docs)
                self.consultas_evitadas += 1
            except (OSError, ValueError, KeyError, TypeError, AttributeError):
                faltam.append(cnj)
        if faltam and p.somente_local:
            self.pendentes_locais = set(faltam)
            return hits
        if faltam:
            novos = await self._buscar(p.alias, faltam)
            if self.cache_dir is not None:
                from ..config_store import atomic_private
                for cnj in faltam:
                    docs = [h for h in novos if h.get("_source", {}).get("numeroProcesso") == cnj]
                    # Nem o cache local recebe sigilosos; a resposta restrita só existe em memória.
                    if any(int(h.get("_source", {}).get("nivelSigilo") or 0) > 0 for h in docs):
                        continue
                    atomic_private(self._cache_path(p.alias, cnj), json.dumps(
                        {"cnj": cnj, "consultado_em": time.time(), "hits": docs}, ensure_ascii=False))
            hits.extend(novos)
        return hits

    async def lote(self, p: ParamsDatajudLote) -> tuple[list[dict], list[str]]:
        """@return (registros normalizados, CNJs não localizados). Só aceita documentos dos processos pedidos."""
        pedidos = set(p.cnjs)
        regs: list[dict] = []
        achados: set[str] = set()
        for h in await self._local_ou_fonte(p):
            original = h.get("_source") or {}
            numero = re.sub(r"\D", "", str(original.get("numeroProcesso", "")))
            if numero not in pedidos:
                continue
            nivel = original.get("nivelSigilo")
            nivel_explicito = (type(nivel) is int or (isinstance(nivel, str) and nivel.isascii() and nivel.isdigit()))
            if nivel_explicito and int(nivel) > 0:
                if self.preservar_sigilo is not None:
                    # Apenas metadados explícitos; nunca passar o documento à persistência.
                    atualizado = str(original.get("dataHoraUltimaAtualizacao") or "")
                    if len(atualizado) > 40 or not re.fullmatch(r"[0-9TZ:.+\-]*", atualizado):
                        atualizado = ""
                    self.preservar_sigilo({"numero_cnj": numero, "nivel_sigilo": int(nivel),
                        "documento_hash": hashlib.sha256(str(original.get("id") or h.get("_id") or "").encode()).hexdigest(),
                        "atualizado_fonte": atualizado})
                achados.add(numero)  # não salva nem envia documento restrito
                continue
            try:
                rec = record(h)
            except DocumentoAcimaLimite as e:
                if self.preservar:
                    self.preservar(original)
                raise LoteIncompleto("Documento integral excede o transporte; tarefa pendente, sem envio reduzido.") from e
            if rec and rec["numero_cnj"] in pedidos and rec["nivel_sigilo"] == 0:
                regs.append(rec)
                achados.add(rec["numero_cnj"])
            elif rec and rec["numero_cnj"] in pedidos:
                achados.add(rec["numero_cnj"])   # sigiloso: existe, mas não sai da máquina e não conta como "não localizado"
        if self.progresso:
            self.progresso(fase="Selecionando registros públicos", encontrados=len(regs))
        return regs, [c for c in p.cnjs if c not in achados and c not in self.pendentes_locais]
