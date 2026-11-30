"""Montagem das saídas usadas pelas rotas da gestão e da própria pessoa."""

import uuid
from collections import defaultdict
from pathlib import Path

from fastapi import HTTPException, UploadFile
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core import tenancy
from app.core.models import Cargo, Usuario
from app.modules.rh_treinamentos import service
from app.modules.rh_treinamentos.models import (
    TrnAula,
    TrnBloco,
    TrnCertificado,
    TrnCurso,
    TrnMatricula,
    TrnModulo,
    TrnPergunta,
    TrnProgressoAula,
    TrnProgressoBloco,
    TrnRespostaQuiz,
    TrnTentativa,
)
from app.modules.rh_treinamentos.schemas import (
    AceiteInfo,
    AulaEstado,
    AulaPlayer,
    BlocoPlayer,
    CertificadoOut,
    CursoOut,
    MatriculaOut,
    MeuCurso,
    QuizPlayer,
    TentativaResumo,
)

ARQ_EXT = {".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".txt", ".csv", ".zip", ".png", ".jpg", ".jpeg", ".gif",
           ".webp", ".mp4", ".webm", ".mov", ".m4v", ".mp3", ".m4a", ".ogg", ".wav"}
LIMITE_ARQUIVO = 500 * 1024 * 1024  # vídeos de aula podem ser grandes


def get_tenant(db: Session, modelo, id_: int, tenant_id: int, msg: str):
    obj = db.get(modelo, id_)
    if obj is None or getattr(obj, "tenant_id", None) != tenant_id:
        raise HTTPException(404, msg)
    return obj


def curso_de_aula(db: Session, aula: TrnAula) -> TrnCurso:
    return db.get(TrnModulo, aula.modulo_id).curso


def curso_out(db: Session, c: TrnCurso, cargos: dict[int, str] | None = None) -> CursoOut:
    out = CursoOut.model_validate(c)
    cargos = cargos if cargos is not None else {x.id: x.nome for x in db.scalars(select(Cargo).where(Cargo.tenant_id == c.tenant_id))}
    dia = service.hoje()
    linhas = db.execute(select(TrnMatricula.status, TrnMatricula.prazo).join(Usuario, Usuario.id == TrnMatricula.usuario_id)
                        .where(TrnMatricula.curso_id == c.id, Usuario.ativo.is_(True))).all()
    abertas = [p for s, p in linhas if s in ("nao_iniciado", "em_andamento", "vencido")]
    out.cargos_nomes = [cargos[i] for i in c.obrigatorio_cargos or [] if i in cargos]
    out.n_modulos = len(c.modulos)
    out.n_aulas = sum(len(m.aulas) for m in c.modulos)
    out.n_banco = int(db.scalar(select(func.count(TrnPergunta.id)).where(TrnPergunta.curso_id == c.id, TrnPergunta.ativa.is_(True))) or 0)
    out.matriculados = len(linhas)
    out.aprovados = sum(1 for s, _ in linhas if s == "aprovado")
    out.reprovados = sum(1 for s, _ in linhas if s == "reprovado")
    out.pendentes = len(abertas)
    out.atrasados = sum(1 for p in abertas if p and p < dia)
    return out


def _tentativas_por_matricula(db: Session, ids: list[int]) -> tuple[dict, dict, dict]:
    usadas: dict = defaultdict(int)
    melhor: dict = {}
    for mid, ciclo, nota in db.execute(select(TrnTentativa.matricula_id, TrnTentativa.ciclo, TrnTentativa.nota)
                                       .where(TrnTentativa.matricula_id.in_(ids), TrnTentativa.finalizada_em.is_not(None))):
        usadas[(mid, ciclo)] += 1
        if nota is not None and (melhor.get(mid) is None or nota > melhor[mid]):
            melhor[mid] = nota
    certs = {mid: cid for cid, mid in db.execute(select(TrnCertificado.id, TrnCertificado.matricula_id)
                                                 .where(TrnCertificado.matricula_id.in_(ids)).order_by(TrnCertificado.ciclo))}
    return usadas, melhor, certs


def matriculas_out(db: Session, ms: list[TrnMatricula]) -> list[MatriculaOut]:
    if not ms:
        return []
    ids = [m.id for m in ms]
    usadas, melhor, certs = _tentativas_por_matricula(db, ids)
    usuarios = {u.id: u for u in db.scalars(select(Usuario).where(Usuario.id.in_({m.usuario_id for m in ms})))}
    cargos = {c.id: c.nome for c in db.scalars(select(Cargo).where(Cargo.id.in_({u.cargo_id for u in usuarios.values() if u.cargo_id})))}
    dia = service.hoje()
    saida = []
    for m in ms:
        u = usuarios.get(m.usuario_id)
        saida.append(MatriculaOut(
            id=m.id, usuario_id=m.usuario_id, usuario_nome=u.nome if u else "?", usuario_ativo=bool(u and u.ativo),
            acesso_sistema=bool(u and u.acesso_sistema), cargo=cargos.get(u.cargo_id) if u and u.cargo_id else None,
            curso_id=m.curso_id, curso_titulo=m.curso.titulo, origem=m.origem, status=m.status, atrasada=service.atrasada(m, dia),
            ciclo=m.ciclo, progresso_pct=m.progresso_pct, matriculado_em=m.matriculado_em, iniciada_em=m.iniciada_em,
            concluida_em=m.concluida_em, prazo=m.prazo, valido_ate=m.valido_ate, tentativas_usadas=usadas.get((m.id, m.ciclo), 0),
            tentativas_total=m.curso.max_tentativas + m.tentativas_extras, melhor_nota=melhor.get(m.id),
            certificado_id=certs.get(m.id), conclusao_manual=m.conclusao_manual, lembrete_em=m.lembrete_em))
    return saida


def certificados_out(db: Session, certs: list[TrnCertificado]) -> list[CertificadoOut]:
    return [CertificadoOut(id=c.id, codigo=c.codigo, ciclo=c.ciclo, curso_id=c.matricula.curso_id, curso_titulo=c.matricula.curso.titulo,
                           concluido_em=c.concluido_em, emitido_em=c.emitido_em, nota=c.nota,
                           valido_ate=c.matricula.valido_ate if c.ciclo == c.matricula.ciclo else None,
                           carga_horaria_min=c.matricula.curso.carga_horaria_min) for c in certs]


def certificados_da_pessoa(db: Session, usuario_id: int) -> list[CertificadoOut]:
    certs = list(db.scalars(select(TrnCertificado).join(TrnMatricula).where(TrnMatricula.usuario_id == usuario_id)
                            .order_by(TrnCertificado.concluido_em.desc(), TrnCertificado.id.desc())))
    return certificados_out(db, certs)


def tentativas_out(db: Session, m: TrnMatricula) -> list[TentativaResumo]:
    return [TentativaResumo(id=t.id, ciclo=t.ciclo, numero=t.numero, iniciada_em=t.iniciada_em, finalizada_em=t.finalizada_em,
                            nota=t.nota, aprovado=t.aprovado)
            for t in db.scalars(select(TrnTentativa).where(TrnTentativa.matricula_id == m.id).order_by(TrnTentativa.iniciada_em.desc()))]


def aulas_estado(db: Session, curso: TrnCurso, m: TrnMatricula | None) -> list[AulaEstado]:
    nomes = {mo.id: mo.titulo for mo in curso.modulos}
    return [AulaEstado(id=a.id, titulo=a.titulo, modulo=nomes.get(a.modulo_id, ""), duracao_min=a.duracao_min, estado=e)
            for a, e in service.mapa_aulas(db, curso, m)]


def meu_curso(db: Session, c: TrnCurso, m: TrnMatricula | None) -> MeuCurso:
    cert_id = None
    if m:
        cert_id = db.scalar(select(TrnCertificado.id).where(TrnCertificado.matricula_id == m.id).order_by(TrnCertificado.ciclo.desc()))
    return MeuCurso(curso_id=c.id, titulo=c.titulo, descricao=c.descricao, categoria=c.categoria, carga_horaria_min=c.carga_horaria_min,
                    obrigatorio=c.obrigatorio, publicado=c.ativo,
                    **({} if m is None else dict(matricula_id=m.id, origem=m.origem, status=m.status, atrasada=service.atrasada(m),
                                                 progresso_pct=m.progresso_pct, prazo=m.prazo, valido_ate=m.valido_ate,
                                                 concluida_em=m.concluida_em, certificado_id=cert_id)))


def player(db: Session, aula: TrnAula, m: TrnMatricula | None) -> AulaPlayer:
    """O que a tela da aula precisa. `m=None` = prévia do RH (nada gravado)."""
    curso = curso_de_aula(db, aula)
    mapa = service.mapa_aulas(db, curso, m)
    idx = next(i for i, (a, _) in enumerate(mapa) if a.id == aula.id)
    pbs = {}
    if m:
        pbs = {pb.bloco_id: pb for pb in db.scalars(select(TrnProgressoBloco).where(TrnProgressoBloco.matricula_id == m.id))}
    blocos = []
    for b in aula.blocos:
        pb = pbs.get(b.id)
        vigente = service.aceite_vigente(pb, b) if b.interativo else bool(pb and pb.cumprido)
        aceite = None
        if b.tipo == "aceite" and vigente and pb:
            aceite = AceiteInfo(nome=pb.resultado.get("nome", ""), aceito_em=pb.resultado.get("aceito_em", ""),
                                versao=pb.resultado.get("versao", ""))
        blocos.append(BlocoPlayer(id=b.id, tipo=b.tipo, titulo=b.titulo, config=b.config or {}, arquivo_nome=b.arquivo_nome,
                                  arquivo_mime=b.arquivo_mime, tem_arquivo=bool(b.arquivo_path), interativo=b.interativo,
                                  cumprido=vigente, aceite=aceite))
    respondidas = {}
    if m:
        respondidas = {r.pergunta_id: r for r in db.scalars(select(TrnRespostaQuiz).where(TrnRespostaQuiz.matricula_id == m.id))}
    quiz = []
    for p in service.quiz_da_aula(db, aula):
        r = respondidas.get(p.id)
        q = QuizPlayer(id=p.id, enunciado=p.enunciado, tipo=p.tipo, alternativas=[{"id": a.id, "texto": a.texto} for a in p.alternativas])
        if r:
            q.respondida, q.alternativa_id, q.correta, q.explicacao = True, r.alternativa_id, r.correta, p.explicacao
            q.correta_id = next((a.id for a in p.alternativas if a.correta), None)
        quiz.append(q)
    concluida = bool(m and db.scalar(select(TrnProgressoAula.id).where(TrnProgressoAula.matricula_id == m.id, TrnProgressoAula.aula_id == aula.id,
                                                                    TrnProgressoAula.concluida.is_(True))))
    return AulaPlayer(
        id=aula.id, titulo=aula.titulo, resumo=aula.resumo, duracao_min=aula.duracao_min, modulo=aula.modulo.titulo, curso_id=curso.id,
        curso_titulo=curso.titulo, numero=idx + 1, total=len(mapa), concluida=concluida, previa=m is None,
        anterior_id=mapa[idx - 1][0].id if idx > 0 else None, proxima_id=mapa[idx + 1][0].id if idx + 1 < len(mapa) else None,
        blocos=blocos, quiz=quiz, pendencias=service.pendencias(db, m, aula) if m else [])


async def salvar_arquivo(bloco: TrnBloco, arq: UploadFile) -> None:
    nome = Path(arq.filename or "arquivo").name
    ext = Path(nome).suffix.lower()
    if ext not in ARQ_EXT:
        raise HTTPException(400, f"Tipo de arquivo não aceito: {nome}")
    pasta = tenancy.pasta_base() / "treinamentos" / "aulas" / str(bloco.aula_id)
    pasta.mkdir(parents=True, exist_ok=True)
    destino = pasta / f"{uuid.uuid4().hex}{ext}"
    tamanho = 0
    with destino.open("wb") as f:
        while chunk := await arq.read(1024 * 1024):
            tamanho += len(chunk)
            if tamanho > LIMITE_ARQUIVO:
                f.close()
                destino.unlink(missing_ok=True)
                raise HTTPException(400, f"{nome} passa de {LIMITE_ARQUIVO // (1024 * 1024)} MB.")
            f.write(chunk)
    apagar_arquivo(bloco)
    bloco.arquivo_path, bloco.arquivo_nome, bloco.arquivo_mime, bloco.arquivo_tamanho = str(destino), nome[:255], arq.content_type, tamanho


def apagar_arquivo(bloco: TrnBloco) -> None:
    if bloco.arquivo_path:
        Path(bloco.arquivo_path).unlink(missing_ok=True)
    bloco.arquivo_path = bloco.arquivo_nome = bloco.arquivo_mime = None
    bloco.arquivo_tamanho = None

