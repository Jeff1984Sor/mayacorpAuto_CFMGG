"""Gestão dos treinamentos (RH › Treinamentos). Permissão `rh_treinamentos` (GET ver, demais editar), pelo mapa de rotas."""

import io
from collections import defaultdict
from datetime import date
from decimal import Decimal
from pathlib import Path

from fastapi import APIRouter, File, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse, Response, StreamingResponse
from sqlalchemy import or_, select

from app.core.deps import Ctx
from app.core.models import Cargo, Usuario
from app.core.schemas import Mensagem
from app.modules.rh_treinamentos import certificado as cert_mod
from app.modules.rh_treinamentos import comum, service
from app.modules.rh_treinamentos.models import (
    TrnAlternativa,
    TrnAula,
    TrnBloco,
    TrnCertificado,
    TrnCurso,
    TrnLiberacao,
    TrnMatricula,
    TrnModulo,
    TrnPergunta,
    TrnTentativa,
)
from app.modules.rh_treinamentos.painel import indicadores
from app.modules.rh_treinamentos.schemas import (
    AcertoOut,
    AulaIn,
    AulaOut,
    AulaPlayer,
    BlocoIn,
    BlocoOut,
    CargoOut,
    ConcluirManualIn,
    ConfigIn,
    ConfigOut,
    ConteudoOut,
    CursoIn,
    CursoOut,
    LiberacaoOut,
    LiberarIn,
    MatriculaDetalhe,
    MatriculaOut,
    MatricularIn,
    MatricularOut,
    ModuloIn,
    ModuloOut,
    MoverIn,
    PerguntaIn,
    PerguntaOut,
    PessoaOut,
    PrazoIn,
    QuestaoAcerto,
    ResponderIn,
    RespostaQuizOut,
    ResumoOut,
)

router = APIRouter(prefix="/rh/treinamentos", tags=["RH · treinamentos"])

ROTULO_STATUS = {"nao_iniciado": "Não iniciado", "em_andamento": "Em andamento", "aprovado": "Aprovado", "reprovado": "Reprovado",
                 "vencido": "Vencido"}
ROTULO_ORIGEM = {"obrigatorio": "Obrigatório", "atribuido": "Atribuído pelo RH", "voluntario": "Voluntário"}


def _curso(ctx, cid: int) -> TrnCurso:
    return comum.get_tenant(ctx.db, TrnCurso, cid, ctx.tenant_id, "Curso não encontrado.")


def _matricula(ctx, mid: int) -> TrnMatricula:
    return comum.get_tenant(ctx.db, TrnMatricula, mid, ctx.tenant_id, "Matrícula não encontrada.")


def _recusa(e: service.Recusado):
    return HTTPException(400, str(e))


def _cargos_validos(ctx, ids: list[int]) -> list[int]:
    validos = set(ctx.db.scalars(select(Cargo.id).where(Cargo.tenant_id == ctx.tenant_id, Cargo.id.in_(ids)))) if ids else set()
    return [i for i in dict.fromkeys(ids) if i in validos]


def _depois_de_salvar_curso(ctx, c: TrnCurso) -> int:
    """Curso obrigatório publicado matricula na hora quem precisa (e manda as boas-vindas)."""
    novas = service.matricular_obrigatorios(ctx.db, ctx.tenant_id, c) if c.ativo and c.obrigatorio else []
    if novas:
        service.avisar_novas(ctx.db, ctx.tenant_id)
    return len(novas)


# ================================================================ cursos
@router.get("/cursos", response_model=list[CursoOut])
def listar_cursos(ctx: Ctx, busca: str | None = None, situacao: str | None = Query(None, pattern="^(ativos|rascunhos)$")):
    q = select(TrnCurso).where(TrnCurso.tenant_id == ctx.tenant_id).order_by(TrnCurso.ativo.desc(), TrnCurso.ordem, TrnCurso.titulo)
    if busca:
        termo = f"%{busca.strip()}%"
        q = q.where(or_(TrnCurso.titulo.ilike(termo), TrnCurso.categoria.ilike(termo)))
    if situacao:
        q = q.where(TrnCurso.ativo.is_(situacao == "ativos"))
    cargos = {x.id: x.nome for x in ctx.db.scalars(select(Cargo).where(Cargo.tenant_id == ctx.tenant_id))}
    return [comum.curso_out(ctx.db, c, cargos) for c in ctx.db.scalars(q)]


@router.post("/cursos", response_model=CursoOut, status_code=201)
def criar_curso(body: CursoIn, ctx: Ctx):
    dados = body.model_dump()
    dados["obrigatorio_cargos"] = _cargos_validos(ctx, body.obrigatorio_cargos)
    c = TrnCurso(tenant_id=ctx.tenant_id, criado_por_id=ctx.usuario.id,
              ordem=service.proxima_ordem(ctx.db, TrnCurso.ordem, TrnCurso.tenant_id == ctx.tenant_id), **dados)
    ctx.db.add(c)
    ctx.db.flush()
    _depois_de_salvar_curso(ctx, c)
    ctx.auditar("rh_treinamentos.curso.criar", "trn_curso", c.id, descricao=c.titulo)
    ctx.db.commit()
    return comum.curso_out(ctx.db, c)


@router.get("/cursos/{cid}", response_model=CursoOut)
def ver_curso(cid: int, ctx: Ctx):
    return comum.curso_out(ctx.db, _curso(ctx, cid))


@router.put("/cursos/{cid}", response_model=CursoOut)
def editar_curso(cid: int, body: CursoIn, ctx: Ctx):
    c = _curso(ctx, cid)
    antes = {k: getattr(c, k) for k in CursoIn.model_fields}
    dados = body.model_dump()
    dados["obrigatorio_cargos"] = _cargos_validos(ctx, body.obrigatorio_cargos)
    for k, v in dados.items():
        setattr(c, k, v)
    ctx.db.flush()
    _depois_de_salvar_curso(ctx, c)
    ctx.auditar("rh_treinamentos.curso.editar", "trn_curso", c.id, descricao=c.titulo, antes=antes, depois=dados)
    ctx.db.commit()
    return comum.curso_out(ctx.db, c)


@router.delete("/cursos/{cid}", response_model=Mensagem)
def excluir_curso(cid: int, ctx: Ctx):
    c = _curso(ctx, cid)
    if ctx.db.scalar(select(TrnMatricula.id).where(TrnMatricula.curso_id == c.id).limit(1)):
        raise HTTPException(409, "O curso tem matrículas: tire-o do ar (despublicar) em vez de excluir, para guardar o histórico.")
    for b in ctx.db.scalars(select(TrnBloco).join(TrnAula).join(TrnModulo).where(TrnModulo.curso_id == c.id)):
        comum.apagar_arquivo(b)
    ctx.auditar("rh_treinamentos.curso.excluir", "trn_curso", c.id, descricao=c.titulo)
    ctx.db.delete(c)
    ctx.db.commit()
    return Mensagem(mensagem="Curso excluído.")


# ================================================================ conteúdo
def _pergunta_out(p: TrnPergunta) -> PerguntaOut:
    return PerguntaOut.model_validate(p)


@router.get("/cursos/{cid}/conteudo", response_model=ConteudoOut)
def conteudo(cid: int, ctx: Ctx):
    c = _curso(ctx, cid)
    modulos = []
    for mo in c.modulos:
        aulas = [AulaOut.model_validate(a).model_copy(update={
            "blocos": [BlocoOut.model_validate(b) for b in a.blocos],
            "quiz": [_pergunta_out(p) for p in ctx.db.scalars(select(TrnPergunta).where(TrnPergunta.aula_id == a.id)
                                                              .order_by(TrnPergunta.ordem, TrnPergunta.id))]}) for a in mo.aulas]
        modulos.append(ModuloOut.model_validate(mo).model_copy(update={"aulas": aulas}))
    banco = [_pergunta_out(p) for p in ctx.db.scalars(select(TrnPergunta).where(TrnPergunta.curso_id == c.id).order_by(TrnPergunta.ordem, TrnPergunta.id))]
    return ConteudoOut(curso=comum.curso_out(ctx.db, c), modulos=modulos, banco=banco)


def _recalcular_curso(ctx, c: TrnCurso) -> None:
    """Depois de mexer nas aulas, o progresso de quem está fazendo é refeito (aprovados ficam como estão)."""
    ctx.db.flush()
    for m in ctx.db.scalars(select(TrnMatricula).where(TrnMatricula.curso_id == c.id, TrnMatricula.status != "aprovado")):
        service.recalcular_progresso(ctx.db, m)


@router.post("/cursos/{cid}/modulos", response_model=ModuloOut, status_code=201)
def criar_modulo(cid: int, body: ModuloIn, ctx: Ctx):
    c = _curso(ctx, cid)
    mo = TrnModulo(tenant_id=ctx.tenant_id, curso_id=c.id, ordem=service.proxima_ordem(ctx.db, TrnModulo.ordem, TrnModulo.curso_id == c.id),
                **body.model_dump())
    ctx.db.add(mo)
    ctx.auditar("rh_treinamentos.conteudo", "trn_curso", c.id, descricao=f"Módulo criado: {mo.titulo}")
    ctx.db.commit()
    return ModuloOut.model_validate(mo)


@router.put("/modulos/{mid}", response_model=ModuloOut)
def editar_modulo(mid: int, body: ModuloIn, ctx: Ctx):
    mo = comum.get_tenant(ctx.db, TrnModulo, mid, ctx.tenant_id, "Módulo não encontrado.")
    for k, v in body.model_dump().items():
        setattr(mo, k, v)
    ctx.db.commit()
    return ModuloOut.model_validate(mo).model_copy(update={"aulas": []})


@router.delete("/modulos/{mid}", response_model=Mensagem)
def excluir_modulo(mid: int, ctx: Ctx):
    mo = comum.get_tenant(ctx.db, TrnModulo, mid, ctx.tenant_id, "Módulo não encontrado.")
    c = mo.curso
    for a in mo.aulas:
        for b in a.blocos:
            comum.apagar_arquivo(b)
    ctx.auditar("rh_treinamentos.conteudo", "trn_curso", c.id, descricao=f"Módulo excluído: {mo.titulo}")
    ctx.db.delete(mo)
    _recalcular_curso(ctx, c)
    ctx.db.commit()
    return Mensagem(mensagem="Módulo excluído.")


@router.post("/modulos/{mid}/aulas", response_model=AulaOut, status_code=201)
def criar_aula(mid: int, body: AulaIn, ctx: Ctx):
    mo = comum.get_tenant(ctx.db, TrnModulo, mid, ctx.tenant_id, "Módulo não encontrado.")
    a = TrnAula(tenant_id=ctx.tenant_id, modulo_id=mo.id, ordem=service.proxima_ordem(ctx.db, TrnAula.ordem, TrnAula.modulo_id == mo.id),
             **body.model_dump())
    ctx.db.add(a)
    _recalcular_curso(ctx, mo.curso)
    ctx.auditar("rh_treinamentos.conteudo", "trn_curso", mo.curso_id, descricao=f"Aula criada: {a.titulo}")
    ctx.db.commit()
    return AulaOut.model_validate(a)


@router.put("/aulas/{aid}", response_model=AulaOut)
def editar_aula(aid: int, body: AulaIn, ctx: Ctx):
    a = comum.get_tenant(ctx.db, TrnAula, aid, ctx.tenant_id, "Aula não encontrada.")
    for k, v in body.model_dump().items():
        setattr(a, k, v)
    ctx.db.commit()
    return AulaOut.model_validate(a).model_copy(update={"blocos": [BlocoOut.model_validate(b) for b in a.blocos]})


@router.delete("/aulas/{aid}", response_model=Mensagem)
def excluir_aula(aid: int, ctx: Ctx):
    a = comum.get_tenant(ctx.db, TrnAula, aid, ctx.tenant_id, "Aula não encontrada.")
    c = comum.curso_de_aula(ctx.db, a)
    for b in a.blocos:
        comum.apagar_arquivo(b)
    ctx.auditar("rh_treinamentos.conteudo", "trn_curso", c.id, descricao=f"Aula excluída: {a.titulo}")
    ctx.db.delete(a)
    _recalcular_curso(ctx, c)
    ctx.db.commit()
    return Mensagem(mensagem="Aula excluída.")


@router.get("/cursos/{cid}/previa/aulas/{aid}", response_model=AulaPlayer)
def previa_aula(cid: int, aid: int, ctx: Ctx):
    a = comum.get_tenant(ctx.db, TrnAula, aid, ctx.tenant_id, "Aula não encontrada.")
    if comum.curso_de_aula(ctx.db, a).id != cid:
        raise HTTPException(404, "Aula não encontrada.")
    return comum.player(ctx.db, a, None)


@router.post("/aulas/{aid}/blocos", response_model=BlocoOut, status_code=201)
def criar_bloco(aid: int, body: BlocoIn, ctx: Ctx):
    a = comum.get_tenant(ctx.db, TrnAula, aid, ctx.tenant_id, "Aula não encontrada.")
    try:
        cfg = service.validar_bloco(body.tipo, body.config)
    except service.Recusado as e:
        raise _recusa(e) from None
    b = TrnBloco(tenant_id=ctx.tenant_id, aula_id=a.id, tipo=body.tipo, titulo=body.titulo, config=cfg,
              ordem=service.proxima_ordem(ctx.db, TrnBloco.ordem, TrnBloco.aula_id == a.id))
    ctx.db.add(b)
    ctx.db.commit()
    return BlocoOut.model_validate(b)


@router.put("/blocos/{bid}", response_model=BlocoOut)
def editar_bloco(bid: int, body: BlocoIn, ctx: Ctx):
    b = comum.get_tenant(ctx.db, TrnBloco, bid, ctx.tenant_id, "Bloco não encontrado.")
    try:
        cfg = service.validar_bloco(body.tipo, body.config)
    except service.Recusado as e:
        raise _recusa(e) from None
    if body.tipo not in ("video", "arquivo"):
        comum.apagar_arquivo(b)
    b.tipo, b.titulo, b.config = body.tipo, body.titulo, cfg
    ctx.db.commit()
    return BlocoOut.model_validate(b)


@router.delete("/blocos/{bid}", response_model=Mensagem)
def excluir_bloco(bid: int, ctx: Ctx):
    b = comum.get_tenant(ctx.db, TrnBloco, bid, ctx.tenant_id, "Bloco não encontrado.")
    comum.apagar_arquivo(b)
    ctx.db.delete(b)
    ctx.db.commit()
    return Mensagem(mensagem="Bloco excluído.")


@router.post("/blocos/{bid}/arquivo", response_model=BlocoOut)
async def enviar_arquivo(bid: int, ctx: Ctx, arquivo: UploadFile = File(...)):
    b = comum.get_tenant(ctx.db, TrnBloco, bid, ctx.tenant_id, "Bloco não encontrado.")
    if b.tipo not in ("video", "arquivo"):
        raise HTTPException(400, "Só blocos de vídeo ou de arquivo recebem arquivo.")
    await comum.salvar_arquivo(b, arquivo)
    ctx.auditar("rh_treinamentos.conteudo", "trn_bloco", b.id, descricao=f"Arquivo enviado: {b.arquivo_nome}")
    ctx.db.commit()
    return BlocoOut.model_validate(b)


@router.get("/blocos/{bid}/arquivo")
def baixar_arquivo(bid: int, ctx: Ctx):
    b = comum.get_tenant(ctx.db, TrnBloco, bid, ctx.tenant_id, "Bloco não encontrado.")
    if not b.arquivo_path or not Path(b.arquivo_path).exists():
        raise HTTPException(404, "Arquivo não encontrado.")
    return FileResponse(b.arquivo_path, filename=b.arquivo_nome, media_type=b.arquivo_mime or None)


# ---------------------------------------------------------------- perguntas
def _gravar_pergunta(ctx, p: TrnPergunta, body: PerguntaIn) -> None:
    try:
        service.validar_pergunta(body.tipo, [a.model_dump() for a in body.alternativas])
    except service.Recusado as e:
        raise _recusa(e) from None
    if body.modulo_id is not None:
        mo = ctx.db.get(TrnModulo, body.modulo_id)
        if mo is None or mo.curso_id != p.curso_id:
            raise HTTPException(400, "O módulo escolhido não é deste curso.")
    p.enunciado, p.tipo, p.explicacao, p.ativa = body.enunciado, body.tipo, body.explicacao, body.ativa
    p.modulo_id = body.modulo_id if p.curso_id else None
    p.alternativas.clear()
    ctx.db.flush()
    for i, a in enumerate(body.alternativas, 1):
        p.alternativas.append(TrnAlternativa(tenant_id=ctx.tenant_id, texto=a.texto, correta=a.correta, ordem=i))


@router.post("/cursos/{cid}/banco", response_model=PerguntaOut, status_code=201)
def criar_pergunta_banco(cid: int, body: PerguntaIn, ctx: Ctx):
    c = _curso(ctx, cid)
    p = TrnPergunta(tenant_id=ctx.tenant_id, curso_id=c.id, enunciado="", ordem=service.proxima_ordem(ctx.db, TrnPergunta.ordem, TrnPergunta.curso_id == c.id))
    ctx.db.add(p)
    _gravar_pergunta(ctx, p, body)
    ctx.db.commit()
    return _pergunta_out(p)


@router.post("/aulas/{aid}/quiz", response_model=PerguntaOut, status_code=201)
def criar_pergunta_quiz(aid: int, body: PerguntaIn, ctx: Ctx):
    a = comum.get_tenant(ctx.db, TrnAula, aid, ctx.tenant_id, "Aula não encontrada.")
    p = TrnPergunta(tenant_id=ctx.tenant_id, aula_id=a.id, enunciado="", ordem=service.proxima_ordem(ctx.db, TrnPergunta.ordem, TrnPergunta.aula_id == a.id))
    ctx.db.add(p)
    _gravar_pergunta(ctx, p, body)
    ctx.db.commit()
    return _pergunta_out(p)


@router.put("/perguntas/{pid}", response_model=PerguntaOut)
def editar_pergunta(pid: int, body: PerguntaIn, ctx: Ctx):
    p = comum.get_tenant(ctx.db, TrnPergunta, pid, ctx.tenant_id, "Pergunta não encontrada.")
    _gravar_pergunta(ctx, p, body)
    ctx.db.commit()
    return _pergunta_out(p)


@router.delete("/perguntas/{pid}", response_model=Mensagem)
def excluir_pergunta(pid: int, ctx: Ctx):
    """As provas já feitas guardam o retrato das questões: excluir daqui não muda nota de ninguém."""
    p = comum.get_tenant(ctx.db, TrnPergunta, pid, ctx.tenant_id, "Pergunta não encontrada.")
    ctx.db.delete(p)
    ctx.db.commit()
    return Mensagem(mensagem="Pergunta excluída.")


@router.post("/perguntas/{pid}/conferir", response_model=RespostaQuizOut)
def conferir_pergunta(pid: int, body: ResponderIn, ctx: Ctx):
    """Prévia do RH: confere a resposta sem gravar nada."""
    p = comum.get_tenant(ctx.db, TrnPergunta, pid, ctx.tenant_id, "Pergunta não encontrada.")
    try:
        return RespostaQuizOut(**service.responder_quiz(ctx.db, None, p, body.alternativa_id))
    except service.Recusado as e:
        raise _recusa(e) from None


@router.post("/mover", response_model=Mensagem)
def mover(body: MoverIn, ctx: Ctx):
    """Sobe ou desce um módulo, aula, bloco ou pergunta entre os irmãos."""
    modelo, pai = {"modulo": (TrnModulo, "curso_id"), "aula": (TrnAula, "modulo_id"), "bloco": (TrnBloco, "aula_id"),
                   "pergunta": (TrnPergunta, None)}[body.tipo]
    obj = comum.get_tenant(ctx.db, modelo, body.id, ctx.tenant_id, "Item não encontrado.")
    if pai is None:
        pai = "aula_id" if obj.aula_id else "curso_id"
    irmaos = list(ctx.db.scalars(select(modelo).where(getattr(modelo, pai) == getattr(obj, pai)).order_by(modelo.ordem, modelo.id)))
    i = irmaos.index(obj)
    j = i + body.direcao
    if 0 <= j < len(irmaos):
        irmaos[i], irmaos[j] = irmaos[j], irmaos[i]
        for n, x in enumerate(irmaos, 1):
            x.ordem = n
        if body.tipo in ("modulo", "aula"):
            c = obj.curso if body.tipo == "modulo" else comum.curso_de_aula(ctx.db, obj)
            _recalcular_curso(ctx, c)
        ctx.db.commit()
    return Mensagem(mensagem="Ordem atualizada.")


# ================================================================ matrículas
@router.get("/pessoas", response_model=list[PessoaOut])
def pessoas(ctx: Ctx):
    cargos = {c.id: c.nome for c in ctx.db.scalars(select(Cargo).where(Cargo.tenant_id == ctx.tenant_id))}
    return [PessoaOut(id=u.id, nome=u.nome, email=u.email, cargo_id=u.cargo_id, cargo=cargos.get(u.cargo_id),
                      acesso_sistema=u.acesso_sistema) for u in service.pessoas_elegiveis(ctx.db, ctx.tenant_id)]


@router.get("/cargos", response_model=list[CargoOut])
def cargos(ctx: Ctx):
    return [CargoOut(id=c.id, nome=c.nome) for c in ctx.db.scalars(
        select(Cargo).where(Cargo.tenant_id == ctx.tenant_id, Cargo.ativo.is_(True)).order_by(Cargo.ordem, Cargo.nome))]


def _filtrar(q, status: str | None, situacao: str | None):
    dia = service.hoje()
    if status:
        q = q.where(TrnMatricula.status == status)
    if situacao == "pendente":
        q = q.where(TrnMatricula.status.in_(("nao_iniciado", "em_andamento", "reprovado", "vencido")))
    elif situacao == "atrasado":
        q = q.where(TrnMatricula.status.in_(("nao_iniciado", "em_andamento", "reprovado", "vencido")), TrnMatricula.prazo < dia)
    elif situacao == "concluido":
        q = q.where(TrnMatricula.status == "aprovado")
    elif situacao == "vencendo":
        from datetime import timedelta

        q = q.where(TrnMatricula.status == "aprovado", TrnMatricula.valido_ate >= dia, TrnMatricula.valido_ate <= dia + timedelta(days=30))
    return q


SITUACAO = "^(pendente|atrasado|concluido|vencendo)$"
STATUS = "^(nao_iniciado|em_andamento|aprovado|reprovado|vencido)$"


@router.get("/cursos/{cid}/matriculas", response_model=list[MatriculaOut])
def matriculas_do_curso(cid: int, ctx: Ctx, status: str | None = Query(None, pattern=STATUS),
                        situacao: str | None = Query(None, pattern=SITUACAO)):
    c = _curso(ctx, cid)
    q = select(TrnMatricula).join(Usuario, Usuario.id == TrnMatricula.usuario_id).where(TrnMatricula.curso_id == c.id).order_by(Usuario.nome)
    return comum.matriculas_out(ctx.db, list(ctx.db.scalars(_filtrar(q, status, situacao))))


@router.post("/cursos/{cid}/matriculas", response_model=MatricularOut)
def matricular(cid: int, body: MatricularIn, ctx: Ctx):
    c = _curso(ctx, cid)
    criadas = ja = 0
    for uid in dict.fromkeys(body.usuario_ids):
        u = ctx.db.get(Usuario, uid)
        if not u or u.tenant_id != ctx.tenant_id or not u.ativo:
            raise HTTPException(400, "Escolha pessoas ativas do escritório.")
        m, novo = service.matricular(ctx.db, c, u, "obrigatorio" if service.obrigatorio_para(c, u) else "atribuido",
                                     por_id=ctx.usuario.id, prazo=body.prazo)
        if novo:
            criadas += 1
        else:
            ja += 1
            if body.prazo and m.aberta:
                m.prazo = body.prazo
    if c.ativo:
        service.avisar_novas(ctx.db, ctx.tenant_id)
    ctx.auditar("rh_treinamentos.matricular", "trn_curso", c.id, descricao=f"{criadas} matrícula(s) em {c.titulo}",
                depois={"usuario_ids": body.usuario_ids, "prazo": body.prazo.isoformat() if body.prazo else None})
    ctx.db.commit()
    return MatricularOut(criadas=criadas, ja_tinham=ja)


@router.post("/cursos/{cid}/obrigatorios", response_model=MatricularOut)
def matricular_obrigatorios(cid: int, ctx: Ctx):
    c = _curso(ctx, cid)
    if not (c.ativo and c.obrigatorio):
        raise HTTPException(400, "Só curso obrigatório e publicado matricula sozinho.")
    n = _depois_de_salvar_curso(ctx, c)
    ctx.auditar("rh_treinamentos.matricular", "trn_curso", c.id, descricao=f"{n} matrícula(s) obrigatória(s) em {c.titulo}")
    ctx.db.commit()
    return MatricularOut(criadas=n, ja_tinham=0)


@router.get("/matriculas/{mid}", response_model=MatriculaDetalhe)
def detalhe_matricula(mid: int, ctx: Ctx):
    m = _matricula(ctx, mid)
    libs = []
    for lib in ctx.db.scalars(select(TrnLiberacao).where(TrnLiberacao.matricula_id == m.id).order_by(TrnLiberacao.criado_em.desc())):
        quem = ctx.db.get(Usuario, lib.liberado_por_id) if lib.liberado_por_id else None
        libs.append(LiberacaoOut(criado_em=lib.criado_em, quantidade=lib.quantidade, motivo=lib.motivo, liberado_por=quem.nome if quem else None))
    certs = list(ctx.db.scalars(select(TrnCertificado).where(TrnCertificado.matricula_id == m.id).order_by(TrnCertificado.ciclo.desc())))
    return MatriculaDetalhe(matricula=comum.matriculas_out(ctx.db, [m])[0], aulas=comum.aulas_estado(ctx.db, m.curso, m),
                            tentativas=comum.tentativas_out(ctx.db, m), liberacoes=libs, certificados=comum.certificados_out(ctx.db, certs))


@router.put("/matriculas/{mid}", response_model=MatriculaOut)
def alterar_prazo(mid: int, body: PrazoIn, ctx: Ctx):
    m = _matricula(ctx, mid)
    antes = m.prazo.isoformat() if m.prazo else None
    m.prazo = body.prazo
    ctx.auditar("rh_treinamentos.prazo", "trn_matricula", m.id, antes={"prazo": antes},
                depois={"prazo": body.prazo.isoformat() if body.prazo else None})
    ctx.db.commit()
    return comum.matriculas_out(ctx.db, [m])[0]


@router.delete("/matriculas/{mid}", response_model=Mensagem)
def cancelar_matricula(mid: int, ctx: Ctx):
    m = _matricula(ctx, mid)
    if ctx.db.scalar(select(TrnCertificado.id).where(TrnCertificado.matricula_id == m.id).limit(1)):
        raise HTTPException(409, "Esta matrícula já tem certificado emitido e não pode ser cancelada.")
    u = ctx.db.get(Usuario, m.usuario_id)
    if m.origem == "obrigatorio" and u and u.ativo and service.obrigatorio_para(m.curso, u):
        raise HTTPException(409, "O curso é obrigatório para esta pessoa: a rotina diária a matricularia de novo. "
                                 "Mude o curso (categorias ou obrigatoriedade) antes de cancelar.")
    ctx.auditar("rh_treinamentos.desmatricular", "trn_matricula", m.id, descricao=f"{u.nome if u else m.usuario_id} · {m.curso.titulo}")
    ctx.db.delete(m)
    ctx.db.commit()
    return Mensagem(mensagem="Matrícula cancelada.")


@router.post("/matriculas/{mid}/liberar-tentativa", response_model=MatriculaOut)
def liberar(mid: int, body: LiberarIn, ctx: Ctx):
    m = _matricula(ctx, mid)
    try:
        service.liberar_tentativa(ctx.db, m, ctx.usuario.id, body.motivo, body.quantidade)
    except service.Recusado as e:
        raise _recusa(e) from None
    ctx.auditar("rh_treinamentos.liberar_tentativa", "trn_matricula", m.id, descricao=body.motivo or None,
                depois={"quantidade": body.quantidade})
    ctx.db.commit()
    return comum.matriculas_out(ctx.db, [m])[0]


@router.post("/matriculas/{mid}/lembrete", response_model=Mensagem)
def lembrete(mid: int, ctx: Ctx):
    m = _matricula(ctx, mid)
    if m.status == "aprovado":
        raise HTTPException(400, "Esta pessoa já concluiu o curso.")
    u = ctx.db.get(Usuario, m.usuario_id)
    if not (u and u.ativo and u.acesso_sistema and u.email):
        raise HTTPException(400, "Esta pessoa não entra no sistema ou está sem e-mail.")
    ok = service.lembrar(ctx.db, m)
    ctx.db.commit()
    if not ok:
        raise HTTPException(502, "Não foi possível enviar o e-mail. Confira o SMTP em Configurações.")
    return Mensagem(mensagem=f"Lembrete enviado para {u.nome}.")


@router.post("/matriculas/{mid}/concluir", response_model=MatriculaOut)
def concluir_manual(mid: int, body: ConcluirManualIn, ctx: Ctx):
    m = _matricula(ctx, mid)
    try:
        cert = service.concluir_manual(ctx.db, m, body.data, body.nota, body.observacao)
    except service.Recusado as e:
        raise _recusa(e) from None
    ctx.auditar("rh_treinamentos.concluir_manual", "trn_matricula", m.id, descricao=m.conclusao_manual,
                depois={"data": body.data.isoformat(), "nota": str(body.nota) if body.nota is not None else None, "certificado": cert.codigo})
    ctx.db.commit()
    return comum.matriculas_out(ctx.db, [m])[0]


@router.get("/certificados/{cert_id}/pdf")
def certificado_pdf(cert_id: int, ctx: Ctx):
    cert = comum.get_tenant(ctx.db, TrnCertificado, cert_id, ctx.tenant_id, "Certificado não encontrado.")
    dados, nome = cert_mod.pdf(ctx.db, cert)
    return Response(dados, media_type="application/pdf", headers={"Content-Disposition": f'inline; filename="{nome}"'})


@router.get("/pessoa/{usuario_id}", response_model=list[MatriculaOut])
def da_pessoa(usuario_id: int, ctx: Ctx):
    """Aba Treinamentos da ficha do colaborador."""
    comum.get_tenant(ctx.db, Usuario, usuario_id, ctx.tenant_id, "Colaborador não encontrado.")
    ms = list(ctx.db.scalars(select(TrnMatricula).join(TrnCurso).where(TrnMatricula.usuario_id == usuario_id).order_by(TrnCurso.titulo)))
    return comum.matriculas_out(ctx.db, ms)


# ================================================================ relatórios
def _relatorio(ctx, curso_id, usuario_id, status, situacao, origem, busca) -> list[MatriculaOut]:
    q = (select(TrnMatricula).join(TrnCurso).join(Usuario, Usuario.id == TrnMatricula.usuario_id)
         .where(TrnMatricula.tenant_id == ctx.tenant_id).order_by(Usuario.nome, TrnCurso.titulo))
    if curso_id:
        q = q.where(TrnMatricula.curso_id == curso_id)
    if usuario_id:
        q = q.where(TrnMatricula.usuario_id == usuario_id)
    if origem:
        q = q.where(TrnMatricula.origem == origem)
    if busca:
        termo = f"%{busca.strip()}%"
        q = q.where(or_(Usuario.nome.ilike(termo), TrnCurso.titulo.ilike(termo)))
    return comum.matriculas_out(ctx.db, list(ctx.db.scalars(_filtrar(q, status, situacao))))


@router.get("/relatorio", response_model=list[MatriculaOut])
def relatorio(ctx: Ctx, curso_id: int | None = None, usuario_id: int | None = None, status: str | None = Query(None, pattern=STATUS),
              situacao: str | None = Query(None, pattern=SITUACAO), origem: str | None = Query(None, pattern="^(obrigatorio|atribuido|voluntario)$"),
              busca: str | None = None):
    return _relatorio(ctx, curso_id, usuario_id, status, situacao, origem, busca)


@router.get("/relatorio.xlsx")
def relatorio_excel(ctx: Ctx, curso_id: int | None = None, usuario_id: int | None = None, status: str | None = Query(None, pattern=STATUS),
                    situacao: str | None = Query(None, pattern=SITUACAO), origem: str | None = Query(None, pattern="^(obrigatorio|atribuido|voluntario)$"),
                    busca: str | None = None):
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill

    linhas = _relatorio(ctx, curso_id, usuario_id, status, situacao, origem, busca)
    wb = Workbook()
    ws = wb.active
    ws.title = "Treinamentos"
    ws.append(["Colaborador", "Categoria", "Curso", "Origem", "Situação", "Atrasado", "Progresso (%)", "Tentativas", "Melhor nota",
               "Matriculado em", "Prazo", "Concluído em", "Válido até"])

    def dia(d):
        return d.date() if hasattr(d, "date") and d is not None else d

    for x in linhas:
        ws.append([x.usuario_nome, x.cargo, x.curso_titulo, ROTULO_ORIGEM.get(x.origem, x.origem), ROTULO_STATUS.get(x.status, x.status),
                   "Sim" if x.atrasada else "", x.progresso_pct, f"{x.tentativas_usadas}/{x.tentativas_total}",
                   float(x.melhor_nota) if x.melhor_nota is not None else None, dia(x.matriculado_em), x.prazo, dia(x.concluida_em),
                   x.valido_ate])
    for cel in ws[1]:
        cel.font, cel.fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="1E2D6B")
    for col, larg in zip("ABCDEFGHIJKLM", (32, 20, 36, 18, 14, 10, 13, 11, 12, 14, 12, 14, 12), strict=True):
        ws.column_dimensions[col].width = larg
    for row in ws.iter_rows(min_row=2):
        for cel in (row[9], row[10], row[11], row[12]):
            cel.number_format = "DD/MM/YYYY"
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return StreamingResponse(buf, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                             headers={"Content-Disposition": f'attachment; filename="treinamentos_{date.today().isoformat()}.xlsx"'})


@router.get("/resumo", response_model=ResumoOut)
def resumo(ctx: Ctx):
    por_status: dict[str, int] = defaultdict(int)
    for (s,) in ctx.db.execute(select(TrnMatricula.status).join(Usuario, Usuario.id == TrnMatricula.usuario_id)
                               .where(TrnMatricula.tenant_id == ctx.tenant_id, Usuario.ativo.is_(True))):
        por_status[s] += 1
    return ResumoOut(indicadores=indicadores(ctx.db, ctx.tenant_id), por_status=dict(por_status))


@router.get("/cursos/{cid}/questoes", response_model=AcertoOut)
def acerto_por_questao(cid: int, ctx: Ctx):
    """Acerto por questão da prova: as primeiras (menos acertos) mostram onde a equipe tem lacuna."""
    c = _curso(ctx, cid)
    tentativas = list(ctx.db.scalars(select(TrnTentativa).join(TrnMatricula).where(TrnMatricula.curso_id == c.id, TrnTentativa.finalizada_em.is_not(None))))
    total: dict[int, int] = defaultdict(int)
    certas: dict[int, int] = defaultdict(int)
    enunciado: dict[int, str] = {}
    modulo: dict[int, int | None] = {}
    for t in tentativas:
        for i, q in enumerate(t.questoes):
            pid = q["pergunta"]
            total[pid] += 1
            certas[pid] += int(service.acertou(q, (t.respostas or {}).get(str(i))))
            enunciado[pid], modulo[pid] = q["enunciado"], q.get("modulo")
    nomes = {mo.id: mo.titulo for mo in c.modulos}
    linhas = [QuestaoAcerto(pergunta_id=pid, enunciado=enunciado[pid], modulo=nomes.get(modulo[pid]), respostas=total[pid],
                            acertos=certas[pid], pct=round(certas[pid] * 100 / total[pid])) for pid in total]
    linhas.sort(key=lambda x: (x.pct, -x.respostas))
    notas = [t.nota for t in tentativas if t.nota is not None]
    media = (sum(notas, Decimal(0)) / len(notas)).quantize(Decimal("0.1")) if notas else None
    banco = len(service.banco(ctx.db, c))
    return AcertoOut(banco=banco, tentativas=len(tentativas), media=media, questoes=linhas)


# ================================================================ configuração
@router.get("/config", response_model=ConfigOut)
def ver_config(ctx: Ctx):
    cfg = service.config(ctx.db, ctx.tenant_id)
    ctx.db.commit()
    return ConfigOut.model_validate(cfg)


@router.put("/config", response_model=ConfigOut)
def salvar_config(body: ConfigIn, ctx: Ctx):
    cfg = service.config(ctx.db, ctx.tenant_id)
    emails = [e.strip().lower() for e in body.emails_rh if e.strip()]
    if any("@" not in e for e in emails):
        raise HTTPException(400, "Confira os e-mails do RH.")
    antes = ConfigOut.model_validate(cfg).model_dump()
    cfg.lembrete_dias, cfg.aviso_prazo_dias, cfg.avisar_matricula = body.lembrete_dias, body.aviso_prazo_dias, body.avisar_matricula
    cfg.emails_rh = list(dict.fromkeys(emails))
    ctx.auditar("rh_treinamentos.config", "trn_config", ctx.tenant_id, antes=antes, depois=ConfigOut.model_validate(cfg).model_dump())
    ctx.db.commit()
    return ConfigOut.model_validate(cfg)
