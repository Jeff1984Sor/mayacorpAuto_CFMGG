"""Meu RH › Treinamentos: a própria pessoa (ctx.usuario) faz os cursos. Rota livre no mapa de permissões."""

from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse, Response
from sqlalchemy import select

from app.core.db import agora
from app.core.deps import Ctx
from app.modules.rh_treinamentos import certificado as cert_mod
from app.modules.rh_treinamentos import comum, service
from app.modules.rh_treinamentos.models import (
    TrnAula,
    TrnBloco,
    TrnCertificado,
    TrnCurso,
    TrnMatricula,
    TrnPergunta,
    TrnTentativa,
)
from app.modules.rh_treinamentos.schemas import (
    AceiteIn,
    AulaPlayer,
    ConcluirAulaOut,
    MeuCursoDetalhe,
    MeusOut,
    ModuloEstado,
    ProvaInfo,
    ProvaOut,
    ResponderIn,
    ResponderProvaIn,
    RespostaQuizOut,
    ResultadoOut,
)

router = APIRouter(prefix="/rh/eu/treinamentos", tags=["RH · treinamentos"])


def _recusa(e: service.Recusado):
    return HTTPException(400, str(e))


def _minha(ctx, curso_id: int) -> TrnMatricula | None:
    return ctx.db.scalar(select(TrnMatricula).where(TrnMatricula.usuario_id == ctx.usuario.id, TrnMatricula.curso_id == curso_id))


def _curso(ctx, cid: int) -> TrnCurso:
    return comum.get_tenant(ctx.db, TrnCurso, cid, ctx.tenant_id, "Curso não encontrado.")


def _matricula_da_aula(ctx, aula: TrnAula) -> tuple[TrnCurso, TrnMatricula]:
    curso = comum.curso_de_aula(ctx.db, aula)
    m = _minha(ctx, curso.id)
    if m is None:
        raise HTTPException(403, "Você não está matriculado neste curso.")
    if not curso.ativo:
        raise HTTPException(400, "Este curso não está publicado no momento.")
    return curso, m


def _aula(ctx, aid: int) -> TrnAula:
    return comum.get_tenant(ctx.db, TrnAula, aid, ctx.tenant_id, "Aula não encontrada.")


@router.get("", response_model=MeusOut)
def meus(ctx: Ctx):
    ms = list(ctx.db.scalars(select(TrnMatricula).join(TrnCurso).where(TrnMatricula.usuario_id == ctx.usuario.id)
                             .order_by(TrnCurso.obrigatorio.desc(), TrnCurso.titulo)))
    matriculados = {m.curso_id for m in ms}
    disponiveis = [comum.meu_curso(ctx.db, c, None) for c in ctx.db.scalars(
        select(TrnCurso).where(TrnCurso.tenant_id == ctx.tenant_id, TrnCurso.ativo.is_(True), TrnCurso.aberto_a_todos.is_(True))
        .order_by(TrnCurso.ordem, TrnCurso.titulo)) if c.id not in matriculados]
    return MeusOut(matriculas=[comum.meu_curso(ctx.db, m.curso, m) for m in ms if m.curso.ativo or m.status == "aprovado"],
                   disponiveis=disponiveis, certificados=comum.certificados_da_pessoa(ctx.db, ctx.usuario.id))


@router.post("/cursos/{cid}/matricular", response_model=MeuCursoDetalhe)
def matricular_me(cid: int, ctx: Ctx):
    c = _curso(ctx, cid)
    if not c.ativo or not (c.aberto_a_todos or service.obrigatorio_para(c, ctx.usuario)):
        raise HTTPException(400, "Este curso não está aberto para inscrição.")
    service.matricular(ctx.db, c, ctx.usuario, "obrigatorio" if service.obrigatorio_para(c, ctx.usuario) else "voluntario",
                       por_id=ctx.usuario.id)
    ctx.db.commit()
    return curso(cid, ctx)


@router.get("/cursos/{cid}", response_model=MeuCursoDetalhe)
def curso(cid: int, ctx: Ctx):
    c = _curso(ctx, cid)
    m = _minha(ctx, c.id)
    if m is None and not (c.ativo and c.aberto_a_todos):
        raise HTTPException(403, "Você não está matriculado neste curso.")
    if m is not None:
        service.recalcular_progresso(ctx.db, m)
    estados = comum.aulas_estado(ctx.db, c, m)
    por_id = {a.id: a for a in estados}
    modulos = [ModuloEstado(id=mo.id, titulo=mo.titulo, descricao=mo.descricao, aulas=[por_id[a.id] for a in mo.aulas if a.id in por_id])
               for mo in c.modulos]
    prova = None
    tentativas = []
    if m is not None:
        tem = service.tem_prova(ctx.db, c)
        cod, msg = service.situacao_prova(ctx.db, m)
        aberta = service.tentativa_aberta(ctx.db, m) if cod == "em_andamento" else None
        prova = ProvaInfo(tem_prova=tem, situacao=cod, mensagem=msg,
                          questoes=min(c.questoes_prova or 10**6, len(service.banco(ctx.db, c))) if tem else 0,
                          nota_minima=c.nota_minima, tempo_min=c.tempo_prova_min, tentativas_usadas=service.tentativas_usadas(ctx.db, m),
                          tentativas_total=c.max_tentativas + m.tentativas_extras, tentativa_aberta_id=aberta.id if aberta else None,
                          melhor_nota=service.melhor_nota(ctx.db, m))
        tentativas = comum.tentativas_out(ctx.db, m)
    certs = []
    if m is not None:
        certs = comum.certificados_out(ctx.db, list(ctx.db.scalars(select(TrnCertificado).where(TrnCertificado.matricula_id == m.id)
                                                                   .order_by(TrnCertificado.ciclo.desc()))))
    ctx.db.commit()
    proxima = next((a.id for a in estados if a.estado == "disponivel"), None)
    return MeuCursoDetalhe(curso=comum.meu_curso(ctx.db, c, m), modulos=modulos, proxima_aula_id=proxima if m else None,
                           prova=prova, tentativas=tentativas, certificados=certs)


@router.get("/aulas/{aid}", response_model=AulaPlayer)
def aula(aid: int, ctx: Ctx):
    a = _aula(ctx, aid)
    curso_, m = _matricula_da_aula(ctx, a)
    estado = next((e for x, e in service.mapa_aulas(ctx.db, curso_, m) if x.id == a.id), "bloqueada")
    if estado == "bloqueada":
        raise HTTPException(400, "Esta aula abre quando você concluir a anterior.")
    return comum.player(ctx.db, a, m)


@router.get("/blocos/{bid}/arquivo")
def arquivo(bid: int, ctx: Ctx):
    b = comum.get_tenant(ctx.db, TrnBloco, bid, ctx.tenant_id, "Arquivo não encontrado.")
    _matricula_da_aula(ctx, b.aula)
    if not b.arquivo_path or not Path(b.arquivo_path).exists():
        raise HTTPException(404, "Arquivo não encontrado.")
    return FileResponse(b.arquivo_path, filename=b.arquivo_nome, media_type=b.arquivo_mime or None)


@router.post("/blocos/{bid}/aceite", response_model=AulaPlayer)
def aceitar(bid: int, body: AceiteIn, ctx: Ctx):
    b = comum.get_tenant(ctx.db, TrnBloco, bid, ctx.tenant_id, "Bloco não encontrado.")
    _, m = _matricula_da_aula(ctx, b.aula)
    try:
        ac = service.aceitar(ctx.db, m, b, body.nome, body.aceito, ctx.ip)
    except service.Recusado as e:
        raise _recusa(e) from None
    ctx.auditar("rh_treinamentos.aceite", "trn_aceite", ac.id, descricao=f"{b.titulo or 'Termo'} (versão {ac.versao})")
    ctx.db.commit()
    return comum.player(ctx.db, b.aula, m)


@router.post("/perguntas/{pid}/responder", response_model=RespostaQuizOut)
def responder(pid: int, body: ResponderIn, ctx: Ctx):
    p = comum.get_tenant(ctx.db, TrnPergunta, pid, ctx.tenant_id, "Pergunta não encontrada.")
    if p.aula_id is None:
        raise HTTPException(400, "Esta questão é da prova final.")
    _, m = _matricula_da_aula(ctx, ctx.db.get(TrnAula, p.aula_id))
    try:
        resp = service.responder_quiz(ctx.db, m, p, body.alternativa_id)
    except service.Recusado as e:
        raise _recusa(e) from None
    ctx.db.commit()
    return RespostaQuizOut(**resp)


@router.post("/aulas/{aid}/concluir", response_model=ConcluirAulaOut)
def concluir(aid: int, ctx: Ctx):
    a = _aula(ctx, aid)
    curso_, m = _matricula_da_aula(ctx, a)
    try:
        aprovado = service.concluir_aula(ctx.db, m, a)
    except service.Recusado as e:
        raise _recusa(e) from None
    ctx.db.commit()
    proxima = next((x.id for x, e in service.mapa_aulas(ctx.db, curso_, m) if e == "disponivel"), None)
    return ConcluirAulaOut(aprovado=aprovado, progresso_pct=m.progresso_pct, proxima_id=proxima)


# ---------------------------------------------------------------- prova
def _prova_out(ctx, t: TrnTentativa, c: TrnCurso) -> ProvaOut:
    prazo = service.prazo_da_tentativa(t, c)
    restante = max(0, int((prazo - agora()).total_seconds())) if prazo and not t.finalizada_em else None
    return ProvaOut(id=t.id, curso_id=c.id, curso_titulo=c.titulo, numero=t.numero, finalizada=bool(t.finalizada_em), prazo=prazo,
                    segundos_restantes=restante, questoes=service.questoes_publicas(t))


def _minha_tentativa(ctx, tid: int) -> tuple[TrnTentativa, TrnMatricula]:
    t = comum.get_tenant(ctx.db, TrnTentativa, tid, ctx.tenant_id, "Prova não encontrada.")
    m = ctx.db.get(TrnMatricula, t.matricula_id)
    if m.usuario_id != ctx.usuario.id:
        raise HTTPException(404, "Prova não encontrada.")
    return t, m


@router.post("/cursos/{cid}/prova", response_model=ProvaOut)
def iniciar_prova(cid: int, ctx: Ctx):
    c = _curso(ctx, cid)
    m = _minha(ctx, c.id)
    if m is None:
        raise HTTPException(403, "Você não está matriculado neste curso.")
    try:
        t = service.iniciar_prova(ctx.db, m)
    except service.Recusado as e:
        ctx.db.commit()  # uma tentativa expirada pode ter sido encerrada na conferência
        raise _recusa(e) from None
    ctx.db.commit()
    return _prova_out(ctx, t, c)


@router.get("/provas/{tid}", response_model=ProvaOut)
def ver_prova(tid: int, ctx: Ctx):
    t, m = _minha_tentativa(ctx, tid)
    if not t.finalizada_em and service.expirou(t, m.curso):
        service.finalizar(ctx.db, t)
        ctx.db.commit()
    return _prova_out(ctx, t, m.curso)


@router.post("/provas/{tid}/responder", response_model=ProvaOut)
def responder_prova(tid: int, body: ResponderProvaIn, ctx: Ctx):
    t, m = _minha_tentativa(ctx, tid)
    try:
        service.responder_prova(ctx.db, t, m, body.idx, body.alternativa_id)
    except service.Recusado as e:
        ctx.db.commit()
        raise _recusa(e) from None
    ctx.db.commit()
    return _prova_out(ctx, t, m.curso)


def _resultado(ctx, t: TrnTentativa, m: TrnMatricula) -> ResultadoOut:
    acertos = sum(1 for i, q in enumerate(t.questoes) if service.acertou(q, (t.respostas or {}).get(str(i))))
    cert = ctx.db.scalar(select(TrnCertificado).where(TrnCertificado.matricula_id == m.id, TrnCertificado.ciclo == t.ciclo)) if t.aprovado else None
    return ResultadoOut(id=t.id, curso_id=m.curso_id, curso_titulo=m.curso.titulo, nota=t.nota, aprovado=t.aprovado,
                        nota_minima=m.curso.nota_minima, acertos=acertos, total=len(t.questoes), erradas=service.erradas(t),
                        tentativas_restantes=service.tentativas_restantes(ctx.db, m) if m.status != "aprovado" else 0,
                        certificado_id=cert.id if cert else None)


@router.post("/provas/{tid}/finalizar", response_model=ResultadoOut)
def finalizar_prova(tid: int, ctx: Ctx):
    t, m = _minha_tentativa(ctx, tid)
    service.finalizar(ctx.db, t)
    ctx.db.commit()
    return _resultado(ctx, t, m)


@router.get("/provas/{tid}/resultado", response_model=ResultadoOut)
def resultado(tid: int, ctx: Ctx):
    t, m = _minha_tentativa(ctx, tid)
    if not t.finalizada_em:
        raise HTTPException(400, "Esta prova ainda não foi enviada.")
    return _resultado(ctx, t, m)


@router.get("/certificados/{cert_id}/pdf")
def meu_certificado(cert_id: int, ctx: Ctx):
    cert = comum.get_tenant(ctx.db, TrnCertificado, cert_id, ctx.tenant_id, "Certificado não encontrado.")
    if cert.matricula.usuario_id != ctx.usuario.id:
        raise HTTPException(404, "Certificado não encontrado.")
    dados, nome = cert_mod.pdf(ctx.db, cert)
    return Response(dados, media_type="application/pdf", headers={"Content-Disposition": f'inline; filename="{nome}"'})
