"""Laço principal: registra, mantém heartbeat, pede tarefas (até MAX_CONCURRENCY ao mesmo tempo), executa, entrega em lotes e conclui.
Regras: o servidor decide o que cada computador faz; uma tarefa só termina quando o servidor confirma que persistiu tudo; ao pausar, a tarefa
atual é devolvida sem penalidade; ao perder a reserva (409) ela é abandonada sem reportar; reinício retoma pelo que o servidor confirmou."""
from __future__ import annotations

import asyncio
import hashlib
import re
import json
import logging
import time
from collections import deque

import httpx

from . import CONTRATO, __version__
from .checkpoint import Checkpoint
from .client import ClientError, LeaseLost, NotFound, RadarClient, Rejected, ServerUnavailable, Unauthorized
from .collectors.datajud import DataJud, LoteIncompleto
from .collectors.djen import Djen, ErroDjen
from .collectors.limite import FonteIndisponivel, Limitador
from .config import Settings
from .heartbeat import Heartbeat
from .metrics import Metrics, identidade_maquina
from .tasks import Tarefa
from .progress import Contexto

log = logging.getLogger("atlas_worker")


class Devolver(Exception):
    """O servidor pausou/desativou este coletor: devolver a tarefa atual."""




class Worker:
    def __init__(self, cfg: Settings, client: RadarClient, *, http_fontes: httpx.AsyncClient | None = None, sleep=asyncio.sleep, ocioso_max: float = 60.0, escala_tempo: float = 1.0):
        self.cfg, self.client, self._sleep = cfg, client, sleep
        self.metrics = Metrics()
        self.ck = Checkpoint(cfg.state_dir)
        self.parar = asyncio.Event()
        self.erro_fatal: ClientError | None = None
        self.drenando = False
        self.atualizacao = {}
        self.pausado = False
        self.max_conc = cfg.max_concurrency
        self.ativas: dict[int, asyncio.Task] = {}
        self.contextos: dict[int, Contexto] = {}
        self.recentes = deque(maxlen=4)
        self.espera = "Aguardando tarefas do Radar"
        self.lote_itens = cfg.batch_items
        self.ocioso_max = ocioso_max
        self.escala = escala_tempo   # só os testes mudam (acelera esperas e renovações)
        self.http = http_fontes or httpx.AsyncClient(timeout=cfg.datajud_timeout, follow_redirects=False)
        self._http_proprio = http_fontes is None
        self.lim_djen = Limitador(client, "djen", sleep)
        self.lim_dj = Limitador(client, "datajud", sleep)
        self.hb = Heartbeat(client, self.metrics, cfg.heartbeat_interval, lambda: next(iter(self.ativas), None), self._receber_config, self._perdeu_acesso, self.progresso_heartbeat, lambda: self.atualizacao)

    def progresso_heartbeat(self) -> list[dict]:
        return [{"id": ctx.tarefa.id, "progresso": ctx.progresso} for ctx in self.contextos.values()][:8]

    def atualizar_progresso(self, ctx: Contexto, **dados):
        ctx.fase = dados.get("fase", ctx.fase)
        ctx.paginas = max(ctx.paginas, int(dados.get("paginas", ctx.paginas)))
        for key, metric in [("lidos", "itens_lidos"), ("encontrados", "itens_encontrados")]:
            delta = max(0, int(dados.get(key, 0)))
            setattr(ctx, key, getattr(ctx, key) + delta)
            setattr(self.metrics, metric, getattr(self.metrics, metric) + delta)
        ctx.progresso = f"{ctx.fase} · {ctx.paginas} pág./consultas · {ctx.lidos} lidos · {ctx.encontrados} selecionados · {ctx.itens_enviados} confirmados"
        if dados.get("lidos"):
            log.info("tarefa %s: %s", ctx.tarefa.id, ctx.progresso)

    # ---- controle -----------------------------------------------------------------------------------------------------
    def _receber_config(self, c: dict) -> None:
        cmd = c.get("comando", "continuar")
        if cmd == "parar" and not self.parar.is_set():
            log.warning("servidor desativou este coletor: encerrando")
            self.parar.set()
        novo = cmd == "pausar"
        if novo != self.pausado:
            log.warning("servidor %s este coletor", "pausou" if novo else "retomou")
        self.pausado = novo
        self.max_conc = max(1, min(self.cfg.max_concurrency, int(c.get("max_concorrencia", self.cfg.max_concurrency))))
        self.lote_itens = max(10, min(self.cfg.batch_items, int(c.get("lote_itens", self.cfg.batch_items))))

    def _perdeu_acesso(self) -> None:
        self.erro_fatal = self.erro_fatal or Unauthorized("A chave não é mais aceita pelo Radar.")
        self.parar.set()
        for t in self.ativas.values():
            t.cancel()

    # ---- ciclo de vida ------------------------------------------------------------------------------------------------
    async def iniciar(self) -> None:
        cfg = await self.client.registrar({**identidade_maquina(), "versao": __version__, "nome": self.cfg.worker_name, "max_concorrencia": self.cfg.max_concurrency})
        if cfg.get("contrato") != CONTRATO:
            raise Rejected("Contrato da API incompatível. Atualize o coletor.", error_code="contrato_incompativel")
        self._receber_config(cfg)
        log.info("registrado como %s; comando do servidor: %s; até %d tarefas", self.cfg.worker_name, cfg.get("comando"), self.max_conc)

    async def rodar(self, uma_rodada: bool = False) -> None:
        try:
            await self.iniciar()
        except Unauthorized as e:
            self.erro_fatal = e
            log.error("chave recusada pelo servidor (%s); encerrando. Confira WORKER_TOKEN ou peça uma nova chave", e)
            self.parar.set()
            if self._http_proprio:
                await self.http.aclose()
            return
        hb = asyncio.create_task(self.hb.rodar(self.parar))
        try:
            await self._retomar_pendentes()
            ocioso = 0
            proxima_retomada = time.monotonic() + 60
            while not self.parar.is_set():
                if self.drenando:
                    if not self.ativas:
                        self.parar.set()
                        break
                    await self._dormir(0.5)
                    continue
                if self.pausado or len(self.ativas) >= self.max_conc:
                    await self._dormir(2)
                    if uma_rodada and not self.ativas:
                        break
                    continue
                if time.monotonic() >= proxima_retomada:
                    await self._retomar_pendentes()
                    proxima_retomada = time.monotonic() + 60
                    if len(self.ativas) >= self.max_conc:
                        continue
                try:
                    r = await self.client.reservar(self.cfg.types)
                except Unauthorized as e:
                    self.erro_fatal = e
                    log.error("chave não aceita; encerrando")
                    break
                except ClientError as e:
                    self.espera = "Aguardando nova tentativa de comunicação com o Radar"
                    log.warning("não foi possível pedir tarefa: %s", e)
                    await self._dormir(min(120, 5 * 2 ** min(ocioso, 4)))
                    ocioso += 1
                    continue
                if r.get("comando") in ("pausar", "parar"):
                    self._receber_config({"comando": r["comando"]})
                t = r.get("tarefa")
                if not t:
                    self.espera = str(r.get("motivo") or "Aguardando tarefas do Radar")[:200]
                    if uma_rodada and not self.ativas:
                        break
                    ocioso = min(ocioso + 1, 6)
                    await self._dormir(min(self.ocioso_max, 5 * ocioso))
                    continue
                ocioso = 0
                tarefa = Tarefa.model_validate(t)
                self.metrics.tarefas_recebidas += 1
                self.ativas[tarefa.id] = asyncio.create_task(self._executar(tarefa))
            await self._esperar_ativas()
        finally:
            self.parar.set()
            await hb
            if self._http_proprio:
                await self.http.aclose()

    async def _dormir(self, s: float) -> None:
        try:
            await asyncio.wait_for(self.parar.wait(), s * self.escala)
        except asyncio.TimeoutError:
            pass

    async def _esperar_ativas(self) -> None:
        if self.ativas:
            _, pend = await asyncio.wait(list(self.ativas.values()), timeout=30)
            for t in pend:
                t.cancel()   # a reserva expira no servidor e a tarefa volta à fila do último checkpoint
            await asyncio.gather(*pend, return_exceptions=True)

    async def _retomar_pendentes(self) -> None:
        """Computador reiniciou no meio de uma tarefa: se a reserva ainda é nossa, continua; senão, descarta."""
        for t in self.ck.pendentes():
            if len(self.ativas) >= self.max_conc:
                break
            if t["id"] in self.ativas:
                continue
            try:
                # O receptor aceita apenas o evento da tarefa original, mesmo
                # depois de vencida a reserva; nunca retoma os dados da tarefa.
                ctx = Contexto(Tarefa.model_validate(t), self.ck.carregar(t["id"]))
                for arquivo in sorted((self.cfg.state_dir / "envios-pendentes" / str(t["id"])).glob("sigilo-*.json")):
                    await self._entregar(ctx, arquivo.stem, None)
                await self.client.renovar(t["id"], t["lease_token"], "retomada após reinício")
            except (LeaseLost, NotFound):
                log.info("tarefa %s não é mais deste coletor; descartada", t["id"])
                self.ck.remover(t["id"])
                continue
            except ClientError as e:
                log.warning("não foi possível retomar a tarefa %s agora: %s", t["id"], e)
                continue
            log.info("retomando a tarefa %s depois do reinício", t["id"])
            self.metrics.tarefas_recebidas += 1
            self.ativas[t["id"]] = asyncio.create_task(self._executar(Tarefa.model_validate(t)))

    # ---- execução de uma tarefa -------------------------------------------------------------------------------------------
    async def _executar(self, tarefa: Tarefa) -> None:
        ctx = Contexto(tarefa, self.ck.carregar(tarefa.id))
        self.contextos[tarefa.id] = ctx
        self.atualizar_progresso(ctx)
        self.ck.salvar(tarefa.model_dump(mode="json"), ctx.lotes_ok)
        renovador = asyncio.create_task(self._renovar_enquanto(ctx))
        try:
            log.info("tarefa %s (%s) iniciada", tarefa.id, tarefa.tipo)
            # Reenvia o spool durável antes de depender novamente da fonte/cache.
            for pendente in sorted((self.cfg.state_dir / "envios-pendentes" / str(tarefa.id)).glob("*.json")):
                self._checar_pausa()
                await self._entregar(ctx, pendente.stem, None)
            resumo = await (self._djen(ctx) if tarefa.tipo == "djen_janela" else self._datajud(ctx))
            self.atualizar_progresso(ctx, fase="Confirmando conclusão no Radar")
            await self.client.concluir(tarefa.id, tarefa.lease_token, resumo)
            self.atualizar_progresso(ctx, fase="Concluída")
            self.metrics.tarefas_concluidas += 1
            self.ck.remover(tarefa.id)
            log.info("tarefa %s concluída: %s", tarefa.id, {k: v for k, v in resumo.items() if isinstance(v, (int, float))})
        except (LeaseLost, NotFound) as e:
            log.warning("tarefa %s abandonada (reserva perdida): %s", tarefa.id, e)
            if not any((self.cfg.state_dir / "envios-pendentes" / str(tarefa.id)).glob("sigilo-*.json")):
                self.ck.remover(tarefa.id)
        except Unauthorized:
            self._perdeu_acesso()
        except Devolver:
            await self._reportar(ctx, "devolvida por pausa/desativação do servidor", sem_penalidade=True)
            self.ck.remover(tarefa.id)
        except asyncio.CancelledError:
            log.warning("tarefa %s interrompida; o servidor recupera a reserva ao vencer", tarefa.id)   # checkpoint local fica para a retomada
            raise
        except (FonteIndisponivel, LoteIncompleto, ErroDjen) as e:
            self.metrics.erros += 1
            await self._reportar(ctx, f"fonte: {e}", retentavel=True)
            self.ck.remover(tarefa.id)
        except Rejected as e:
            self.metrics.erros += 1
            await self._reportar(ctx, f"servidor: {e}", retentavel=True)
            self.ck.remover(tarefa.id)
        except (ServerUnavailable, ClientError) as e:
            self.metrics.erros += 1
            # Sem confirmação do Radar, preserva tarefa e lotes integrais para retomada.
            log.warning("tarefa %s: comunicação sem conclusão (%s)", tarefa.id, type(e).__name__)
        except Exception as e:  # noqa: BLE001 — um erro numa tarefa nunca derruba o coletor
            self.metrics.erros += 1
            log.exception("erro inesperado na tarefa %s", tarefa.id)
            await self._reportar(ctx, f"{type(e).__name__}: {e}", retentavel=True)
            self.ck.remover(tarefa.id)
        finally:
            if ctx.fase != "Concluída":
                self.atualizar_progresso(ctx, fase="Encerrada sem conclusão")
            self.recentes.appendleft(ctx.snapshot())
            self.contextos.pop(tarefa.id, None)
            renovador.cancel()
            self.ativas.pop(tarefa.id, None)

    async def _reportar(self, ctx: Contexto, erro: str, *, retentavel: bool = True, sem_penalidade: bool = False) -> None:
        if not sem_penalidade:
            log.error("tarefa %s falhou (%s): %s", ctx.tarefa.id, ctx.tarefa.tipo, erro)
        try:
            await self.client.falhar(ctx.tarefa.id, ctx.tarefa.lease_token, erro, retentavel=retentavel, sem_penalidade=sem_penalidade)
        except ClientError as e:
            log.warning("não foi possível reportar a falha da tarefa %s: %s (a reserva expira sozinha)", ctx.tarefa.id, e)

    async def _renovar_enquanto(self, ctx: Contexto) -> None:
        """Renova a reserva a cada 2 min (e a cada heartbeat do servidor); perder a reserva cancela a tarefa; pausa é anotada."""
        t = ctx.tarefa
        while True:
            await asyncio.sleep(120 * self.escala)
            try:
                r = await self.client.renovar(t.id, t.lease_token, ctx.progresso or None)
                if r.get("comando") == "pausar":
                    self.pausado = True
            except (LeaseLost, NotFound):
                alvo = self.ativas.get(t.id)
                if alvo:
                    alvo.cancel()
                return
            except ClientError as e:
                log.warning("renovação da tarefa %s falhou: %s", t.id, e)

    def _checar_pausa(self) -> None:
        if self.pausado or self.parar.is_set():
            raise Devolver()

    # ---- tipos de tarefa ---------------------------------------------------------------------------------------------------
    async def _entregar(self, ctx: Contexto, chave: str, lote: list[dict] | None) -> None:
        from .config_store import atomic_private_json
        path = self.cfg.state_dir / "envios-pendentes" / str(ctx.tarefa.id) / f"{chave}.json"
        if chave.startswith("sigilo-"):
            # Confirmação genérica de servidores antigos não comprova a gravação do evento.
            dados = json.loads(path.read_text(encoding="utf-8")) if lote is None else lote
            resposta = await self.client.resultados(ctx.tarefa.id, ctx.tarefa.lease_token, chave, dados)
            if resposta.get("sigilo_persistido") is not True:
                raise ServerUnavailable("Radar não confirmou o evento de sigilo; metadados preservados.")
            path.unlink(missing_ok=True)
            return
        quantidade = len(lote) if lote is not None else 0
        if lote is None and chave in ctx.lotes_ok and chave not in ctx.contados:
            # A confirmação pode ter sido registrada antes da remoção do spool.
            # Recupera a contagem antes de remover o arquivo, inclusive após reinício.
            try:
                recuperado = json.loads(path.read_text(encoding="utf-8"))
                if not isinstance(recuperado, list):
                    raise ValueError("Lote pendente não é uma lista")
                quantidade = len(recuperado)
            except (OSError, ValueError) as e:
                raise ServerUnavailable("Lote confirmado sem contagem recuperável; spool preservado.") from e
        if chave not in ctx.lotes_ok:
            # Na retomada, transmite o arquivo existente sem reconstruir o lote inteiro.
            if lote is not None:
                atomic_private_json(path, lote)
            if path.stat().st_size > 3 * 1024 * 1024:
                resposta = await self.client.resultados_segmentados(ctx.tarefa.id, ctx.tarefa.lease_token, chave, path)
                if lote is None:
                    quantidade = resposta.get("itens")
                    if not isinstance(quantidade, int) or quantidade < 0:
                        raise ServerUnavailable("Confirmação sem contagem; spool preservado para retomada.")
            else:
                if lote is None:
                    lote = json.loads(path.read_text(encoding="utf-8"))
                    quantidade = len(lote)
                await self.client.resultados(ctx.tarefa.id, ctx.tarefa.lease_token, chave, lote)
            ctx.lotes_ok.append(chave)
            self.ck.salvar(ctx.tarefa.model_dump(mode="json"), ctx.lotes_ok)
            self.metrics.itens_enviados += quantidade
        path.unlink(missing_ok=True)
        if chave not in ctx.contados:
            ctx.itens_enviados += quantidade
            ctx.contados.add(chave)
        self.atualizar_progresso(ctx, fase="Lote confirmado pelo Radar")

    async def _djen(self, ctx: Contexto) -> dict:
        p = ctx.tarefa.djen()
        progresso = lambda **dados: self.atualizar_progresso(ctx, **dados)
        limite = Limitador(self.client, "djen", self._sleep, progresso=progresso)
        d = Djen(limite, self.http, self.lote_itens, progresso=progresso)
        indice_legado = 0
        legado = any(re.fullmatch(r"[0-9]+-[a-f0-9]{10}", k) for k in ctx.lotes_ok)
        async for chave, lote in d.janela(p):
            self._checar_pausa()
            if legado:
                # Preserva a identidade dos lotes já confirmados pela versão anterior.
                h = hashlib.sha1(",".join(str(x["item"]["id"]) for x in lote).encode()).hexdigest()[:10]
                await self._entregar(ctx, f"{indice_legado}-{h}", lote)
                indice_legado += 1
                continue
            for indice, parte in self._lotes_datajud(lote, max_itens=self.lote_itens):
                await self._entregar(ctx, Djen._chave(indice, parte), parte)
        self.metrics.requisicoes["djen"] += limite.requisicoes
        return {"particoes_verificadas": True, "itens_enviados": ctx.itens_enviados, "total_itens": d.total_itens, "paginas": d.paginas, "dividida": d.dividida, "publicacoes_distintas": d.publicacoes_distintas, "processos_distintos": len(d.cnjs), "duracao_s": int(time.monotonic() - ctx.inicio)}

    @staticmethod
    def _lotes_datajud(regs: list[dict], max_itens: int = 25, max_bytes: int = 3 * 1024 * 1024):
        """Lotes de até 25 registros e ~3 MB (o Radar aceita 8 MB por requisição). @return [(índice inicial, registros)]"""
        lotes, atual, ini, tam = [], [], 0, 0
        for i, r in enumerate(regs):
            t = len(json.dumps(r, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
            if atual and (len(atual) >= max_itens or tam + t > max_bytes):
                lotes.append((ini, atual)); atual, ini, tam = [], i, 0
            atual.append(r); tam += t
        if atual:
            lotes.append((ini, atual))
        return lotes

    def _preservar_documento(self, documento: dict) -> None:
        """Somente públicos; arquivo privado e idempotente, fora de logs e checkpoints de confirmação."""
        from .config_store import atomic_private
        if int(documento.get("nivelSigilo") or 0) > 0:
            raise ValueError("Documento restrito não pode ser preservado pelo coletor.")
        conteudo = json.dumps(documento, ensure_ascii=False, separators=(",", ":"))
        chave = hashlib.sha256(conteudo.encode("utf-8")).hexdigest()
        atomic_private(self.cfg.state_dir / "pre-importacao" / f"{chave}.json", conteudo)

    async def _datajud(self, ctx: Contexto) -> dict:
        p = ctx.tarefa.datajud()
        if not self.cfg.datajud_api_key.get_secret_value() and not p.somente_local:
            raise Rejected("DATAJUD_API_KEY não configurada neste computador")
        progresso = lambda **dados: self.atualizar_progresso(ctx, **dados)
        limite = Limitador(self.client, "datajud", self._sleep, progresso=progresso, seguranca=(ctx.tarefa.id, ctx.tarefa.lease_token, hashlib.sha256(self.cfg.datajud_api_key.get_secret_value().encode()).hexdigest()))
        def preservar_sigilo(meta):
            from .config_store import atomic_private_json
            # Usa o spool durável existente, com prefixo não enviado pelo protocolo antigo.
            meta["tribunal"] = p.tribunal
            chave = "sigilo-" + hashlib.sha256(json.dumps(meta, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
            path = self.cfg.state_dir / "envios-pendentes" / str(ctx.tarefa.id) / f"{chave}.json"
            if not path.exists():
                atomic_private_json(path, [meta])
        coletor = DataJud(limite, self.http, self.cfg.datajud_api_key.get_secret_value(), progresso=progresso, preservar=self._preservar_documento, cache_dir=self.cfg.state_dir / "datajud-cache", preservar_sigilo=preservar_sigilo)
        regs, nao = await coletor.lote(p)
        for i, lote in self._lotes_datajud(regs):
            self._checar_pausa()
            conteudo = json.dumps(lote, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
            chave = "integral-v2-" + hashlib.sha256(conteudo.encode()).hexdigest()[:24]
            await self._entregar(ctx, chave, lote)
        for pendente in sorted((self.cfg.state_dir / "envios-pendentes" / str(ctx.tarefa.id)).glob("sigilo-*.json")):
            await self._entregar(ctx, pendente.stem, None)
        self.metrics.requisicoes["datajud"] += limite.requisicoes
        return {"encontrados": sorted({r["numero_cnj"] for r in regs}), "nao_localizados": nao, "itens_enviados": ctx.itens_enviados, "consultas_externas": coletor.consultas, "cnjs_cache_local": coletor.consultas_evitadas, "documentos_completos": len(regs)}
