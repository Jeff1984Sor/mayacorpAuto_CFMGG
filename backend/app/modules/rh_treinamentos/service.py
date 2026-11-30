"""Regras dos treinamentos: matrícula, liberação das aulas, quiz, aceite, prova, aprovação, validade e avisos.

Tudo o que decide se a pessoa pode avançar mora aqui; a tela só pede. Funções recebem a sessão e não fazem commit
(quem chama decide), salvo `rotina.rotina_diaria`.
"""

import calendar
import hashlib
import logging
import random
import secrets
from collections import defaultdict
from datetime import UTC, date, datetime, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.db import agora
from app.core.models import Usuario
from app.modules.rh_treinamentos.models import (
    STATUS_ABERTOS,
    TrnAceite,
    TrnAula,
    TrnBloco,
    TrnCertificado,
    TrnConfig,
    TrnCurso,
    TrnLiberacao,
    TrnMatricula,
    TrnModulo,
    TrnPergunta,
    TrnProgressoAula,
    TrnProgressoBloco,
    TrnRespostaQuiz,
    TrnTentativa,
)

log = logging.getLogger(__name__)
_BRT = timezone(timedelta(hours=-3))
FOLGA_PROVA = timedelta(seconds=15)  # o cronômetro tolera a demora da rede no envio


class Recusado(ValueError):
    """Pedido fora da regra (aula bloqueada, resposta inválida...). A mensagem vai para a pessoa."""


def hoje() -> date:
    return datetime.now(_BRT).date()


def somar_meses(d: date, meses: int) -> date:
    m = d.month - 1 + meses
    ano, mes = d.year + m // 12, m % 12 + 1
    return date(ano, mes, min(d.day, calendar.monthrange(ano, mes)[1]))


def config(db: Session, tenant_id: int) -> TrnConfig:
    cfg = db.get(TrnConfig, tenant_id)
    if cfg is None:
        cfg = TrnConfig(tenant_id=tenant_id, lembrete_dias=7, aviso_prazo_dias=3, avisar_matricula=True, emails_rh=[])
        db.add(cfg)
        db.flush()
    return cfg


# ---------------------------------------------------------------- conteúdo
def aulas_em_ordem(db: Session, curso: TrnCurso) -> list[TrnAula]:
    return list(db.scalars(
        select(TrnAula).join(TrnModulo, TrnModulo.id == TrnAula.modulo_id).where(TrnModulo.curso_id == curso.id)
        .order_by(TrnModulo.ordem, TrnModulo.id, TrnAula.ordem, TrnAula.id)))


def banco(db: Session, curso: TrnCurso) -> list[TrnPergunta]:
    return list(db.scalars(select(TrnPergunta).where(TrnPergunta.curso_id == curso.id, TrnPergunta.ativa.is_(True))
                           .order_by(TrnPergunta.ordem, TrnPergunta.id)))


def tem_prova(db: Session, curso: TrnCurso) -> bool:
    return bool(db.scalar(select(func.count(TrnPergunta.id)).where(TrnPergunta.curso_id == curso.id, TrnPergunta.ativa.is_(True))))


def quiz_da_aula(db: Session, aula: TrnAula) -> list[TrnPergunta]:
    return list(db.scalars(select(TrnPergunta).where(TrnPergunta.aula_id == aula.id, TrnPergunta.ativa.is_(True))
                           .order_by(TrnPergunta.ordem, TrnPergunta.id)))


def proxima_ordem(db: Session, coluna, filtro) -> int:
    return int(db.scalar(select(func.coalesce(func.max(coluna), 0)).where(filtro)) or 0) + 1


def validar_pergunta(tipo: str, alternativas: list[dict]) -> None:
    if len(alternativas) < 2:
        raise Recusado("A pergunta precisa de pelo menos duas alternativas.")
    if sum(1 for a in alternativas if a.get("correta")) != 1:
        raise Recusado("Marque exatamente uma alternativa correta.")
    if tipo == "vf" and len(alternativas) != 2:
        raise Recusado("Verdadeiro ou falso tem exatamente duas alternativas.")


def validar_bloco(tipo: str, cfg: dict) -> dict:
    """Confere e limpa o `config` do bloco conforme o tipo."""
    cfg = dict(cfg or {})
    if tipo == "texto":
        if not str(cfg.get("texto", "")).strip():
            raise Recusado("Escreva o texto do bloco.")
        return {"texto": str(cfg["texto"])}
    if tipo in ("video", "link"):
        url = str(cfg.get("url") or "").strip()
        if url and not url.lower().startswith(("http://", "https://")):
            raise Recusado("O link precisa começar com http:// ou https://.")
        if tipo == "link" and not url:
            raise Recusado("Informe o link.")
        return {"url": url, "rotulo": str(cfg.get("rotulo") or "").strip()}
    if tipo == "arquivo":
        return {"descricao": str(cfg.get("descricao") or "").strip()}
    if tipo == "flashcards":
        cartoes = [{"frente": str(c.get("frente", "")).strip(), "verso": str(c.get("verso", "")).strip()}
                   for c in cfg.get("cartoes") or [] if isinstance(c, dict)]
        cartoes = [c for c in cartoes if c["frente"] and c["verso"]]
        if not cartoes:
            raise Recusado("Cadastre pelo menos um cartão com frente e verso.")
        return {"cartoes": cartoes}
    if tipo == "checklist":
        itens = [str(i).strip() for i in cfg.get("itens") or [] if str(i).strip()]
        if not itens:
            raise Recusado("Cadastre pelo menos um item do checklist.")
        return {"itens": itens}
    if tipo == "aceite":
        texto = str(cfg.get("texto") or "").strip()
        if not texto:
            raise Recusado("Escreva o texto do termo que será aceito.")
        return {"texto": texto, "versao": str(cfg.get("versao") or "1").strip()[:20] or "1"}
    raise Recusado("Tipo de bloco desconhecido.")


def hash_texto(texto: str) -> str:
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------- matrícula
def pessoas_elegiveis(db: Session, tenant_id: int) -> list[Usuario]:
    """Quem faz treinamento: usuários ativos do escritório (a equipe da MayaCorp fica de fora)."""
    return list(db.scalars(select(Usuario).where(Usuario.tenant_id == tenant_id, Usuario.ativo.is_(True),
                                                 Usuario.equipe_mayacorp.is_(False)).order_by(Usuario.nome)))


def obrigatorio_para(curso: TrnCurso, usuario: Usuario) -> bool:
    if not (curso.ativo and curso.obrigatorio):
        return False
    cargos = curso.obrigatorio_cargos or []
    return not cargos or (usuario.cargo_id is not None and usuario.cargo_id in cargos)


def matricular(db: Session, curso: TrnCurso, usuario: Usuario, origem: str, por_id: int | None = None,
               prazo: date | None = None) -> tuple[TrnMatricula, bool]:
    """Idempotente: a pessoa já matriculada fica como está (devolve a matrícula que existe)."""
    m = db.scalar(select(TrnMatricula).where(TrnMatricula.usuario_id == usuario.id, TrnMatricula.curso_id == curso.id))
    if m:
        return m, False
    if prazo is None and curso.prazo_dias:
        prazo = hoje() + timedelta(days=curso.prazo_dias)
    m = TrnMatricula(tenant_id=curso.tenant_id, usuario_id=usuario.id, curso_id=curso.id, origem=origem, status="nao_iniciado",
                  ciclo=1, matriculado_em=agora(), matriculado_por_id=por_id, prazo=prazo, progresso_pct=0, tentativas_extras=0)
    db.add(m)
    db.flush()
    return m, True


def matricular_obrigatorios(db: Session, tenant_id: int, curso: TrnCurso | None = None) -> list[TrnMatricula]:
    """Garante a matrícula de quem precisa fazer os cursos obrigatórios. Chamar de novo não duplica nada."""
    cursos = [curso] if curso else list(db.scalars(select(TrnCurso).where(TrnCurso.tenant_id == tenant_id, TrnCurso.ativo.is_(True),
                                                                        TrnCurso.obrigatorio.is_(True))))
    criadas = []
    pessoas = pessoas_elegiveis(db, tenant_id)
    for c in cursos:
        for u in pessoas:
            if obrigatorio_para(c, u):
                m, novo = matricular(db, c, u, "obrigatorio")
                if novo:
                    criadas.append(m)
    return criadas


def atrasada(m: TrnMatricula, dia: date | None = None) -> bool:
    return m.aberta and m.prazo is not None and m.prazo < (dia or hoje())


# ---------------------------------------------------------------- liberação das aulas
def aulas_feitas(db: Session, m: TrnMatricula | None) -> set[int]:
    if m is None:
        return set()
    return set(db.scalars(select(TrnProgressoAula.aula_id).where(TrnProgressoAula.matricula_id == m.id, TrnProgressoAula.concluida.is_(True))))


def mapa_aulas(db: Session, curso: TrnCurso, m: TrnMatricula | None) -> list[tuple[TrnAula, str]]:
    """[(aula, estado)] na ordem do curso: concluida | disponivel | bloqueada (abre em sequência)."""
    feitas = aulas_feitas(db, m)
    saida, anterior_ok = [], True
    for a in aulas_em_ordem(db, curso):
        estado = "concluida" if a.id in feitas else ("disponivel" if anterior_ok else "bloqueada")
        anterior_ok = a.id in feitas
        saida.append((a, estado))
    return saida


def recalcular_progresso(db: Session, m: TrnMatricula) -> int:
    if m.status == "aprovado":
        return m.progresso_pct
    mapa = mapa_aulas(db, m.curso, m)
    feitas = sum(1 for _, e in mapa if e == "concluida")
    pct = int(feitas * 100 / len(mapa)) if mapa else 0
    if m.progresso_pct != pct:
        m.progresso_pct = pct
    return pct


def iniciar(m: TrnMatricula) -> None:
    if m.status in ("nao_iniciado", "vencido"):
        m.status, m.iniciada_em = "em_andamento", agora()


def _exigir_aberta(m: TrnMatricula) -> None:
    if not m.curso.ativo:
        raise Recusado("Este curso não está publicado no momento.")


def aceitar(db: Session, m: TrnMatricula, bloco: TrnBloco, nome: str, aceito: bool, ip: str | None) -> TrnAceite:
    """Assinatura do termo: precisa marcar que leu e digitar o nome. Vale para a versão atual do texto."""
    _exigir_aberta(m)
    if bloco.tipo != "aceite":
        raise Recusado("Este bloco não pede aceite.")
    if not aceito or not nome.strip():
        raise Recusado("Marque que leu e concorda e digite seu nome para assinar.")
    versao = bloco.config.get("versao") or "1"
    ac = db.scalar(select(TrnAceite).where(TrnAceite.usuario_id == m.usuario_id, TrnAceite.bloco_id == bloco.id, TrnAceite.versao == versao))
    if ac is None:
        ac = TrnAceite(tenant_id=m.tenant_id, usuario_id=m.usuario_id, bloco_id=bloco.id, curso_id=m.curso_id, versao=versao,
                    texto_hash=hash_texto(bloco.config.get("texto", "")), nome_assinado=nome.strip()[:150], ip=ip, aceito_em=agora())
        db.add(ac)
    pb = db.scalar(select(TrnProgressoBloco).where(TrnProgressoBloco.matricula_id == m.id, TrnProgressoBloco.bloco_id == bloco.id))
    if pb is None:
        pb = TrnProgressoBloco(matricula_id=m.id, bloco_id=bloco.id, resultado={})
        db.add(pb)
    pb.resultado = {"versao": versao, "aceito_em": (ac.aceito_em or agora()).isoformat(), "nome": ac.nome_assinado}
    pb.cumprido, pb.cumprido_em = True, pb.cumprido_em or agora()
    iniciar(m)
    db.flush()
    return ac


def aceite_vigente(pb: TrnProgressoBloco | None, bloco: TrnBloco) -> bool:
    """O termo mudou de versão depois da assinatura? Então precisa assinar de novo."""
    return bool(pb and pb.cumprido and pb.resultado.get("versao") == (bloco.config.get("versao") or "1"))


def responder_quiz(db: Session, m: TrnMatricula | None, pergunta: TrnPergunta, alternativa_id: int) -> dict:
    """Confere a resposta do quiz de fixação. `m=None` é a prévia do RH (confere sem gravar)."""
    alt = next((a for a in pergunta.alternativas if a.id == alternativa_id), None)
    if alt is None:
        raise Recusado("Escolha uma das alternativas.")
    certa = next((a for a in pergunta.alternativas if a.correta), None)
    resp = {"correta": alt.correta, "correta_id": certa.id if certa else None, "explicacao": pergunta.explicacao}
    if m is None:
        return resp
    _exigir_aberta(m)
    r = db.scalar(select(TrnRespostaQuiz).where(TrnRespostaQuiz.matricula_id == m.id, TrnRespostaQuiz.pergunta_id == pergunta.id))
    if r is None:
        db.add(TrnRespostaQuiz(matricula_id=m.id, pergunta_id=pergunta.id, alternativa_id=alt.id, correta=alt.correta,
                            acertou_de_primeira=alt.correta, tentativas=1, respondida_em=agora()))
    else:
        r.alternativa_id, r.correta, r.tentativas, r.respondida_em = alt.id, alt.correta, r.tentativas + 1, agora()
    iniciar(m)
    db.flush()
    return resp


def pendencias(db: Session, m: TrnMatricula, aula: TrnAula) -> list[str]:
    """O que falta para concluir a aula. Lista vazia = pode concluir."""
    faltam = []
    pbs = {pb.bloco_id: pb for pb in db.scalars(select(TrnProgressoBloco).where(TrnProgressoBloco.matricula_id == m.id))}
    for b in aula.blocos:
        if b.interativo and not aceite_vigente(pbs.get(b.id), b):
            faltam.append(f'Assine o termo "{b.titulo or "Aceite"}".')
    perguntas = [p.id for p in quiz_da_aula(db, aula)]
    if perguntas:
        respondidas = set(db.scalars(select(TrnRespostaQuiz.pergunta_id).where(TrnRespostaQuiz.matricula_id == m.id,
                                                                           TrnRespostaQuiz.pergunta_id.in_(perguntas))))
        if len(respondidas) < len(perguntas):
            faltam.append(f"Responda o quiz de fixação ({len(respondidas)} de {len(perguntas)}).")
    return faltam


def concluir_aula(db: Session, m: TrnMatricula, aula: TrnAula) -> bool:
    """Conclui a aula (uma vez só). Curso sem prova é aprovado ao concluir a última aula. Devolve se aprovou agora."""
    _exigir_aberta(m)
    if m.status == "aprovado":
        return False
    mapa = mapa_aulas(db, m.curso, m)
    estado = next((e for a, e in mapa if a.id == aula.id), None)
    if estado is None:
        raise Recusado("Esta aula não é deste curso.")
    if estado == "bloqueada":
        raise Recusado("Conclua a aula anterior antes desta.")
    faltam = pendencias(db, m, aula)
    if faltam:
        raise Recusado(" ".join(faltam))
    pa = db.scalar(select(TrnProgressoAula).where(TrnProgressoAula.matricula_id == m.id, TrnProgressoAula.aula_id == aula.id))
    if pa is None:
        pa = TrnProgressoAula(matricula_id=m.id, aula_id=aula.id)
        db.add(pa)
    if not pa.concluida:
        pa.concluida, pa.concluida_em = True, agora()
    iniciar(m)
    db.flush()
    pct = recalcular_progresso(db, m)
    if pct == 100 and not tem_prova(db, m.curso):
        aprovar(db, m, None)
        return True
    return False


# ---------------------------------------------------------------- prova final
def tentativas_usadas(db: Session, m: TrnMatricula) -> int:
    return int(db.scalar(select(func.count(TrnTentativa.id)).where(TrnTentativa.matricula_id == m.id, TrnTentativa.ciclo == m.ciclo,
                                                                TrnTentativa.finalizada_em.is_not(None))) or 0)


def tentativas_restantes(db: Session, m: TrnMatricula) -> int:
    return max(0, m.curso.max_tentativas + m.tentativas_extras - tentativas_usadas(db, m))


def prazo_da_tentativa(t: TrnTentativa, curso: TrnCurso) -> datetime | None:
    return t.iniciada_em + timedelta(minutes=curso.tempo_prova_min) if curso.tempo_prova_min else None


def expirou(t: TrnTentativa, curso: TrnCurso) -> bool:
    p = prazo_da_tentativa(t, curso)
    return bool(p and agora() > p + FOLGA_PROVA)


def tentativa_aberta(db: Session, m: TrnMatricula) -> TrnTentativa | None:
    t = db.scalar(select(TrnTentativa).where(TrnTentativa.matricula_id == m.id, TrnTentativa.ciclo == m.ciclo,
                                          TrnTentativa.finalizada_em.is_(None)))
    if t and expirou(t, m.curso):
        finalizar(db, t)
        return None
    return t


def situacao_prova(db: Session, m: TrnMatricula) -> tuple[str, str]:
    """(código, mensagem) do que a pessoa pode fazer com a prova agora."""
    if m.status == "aprovado":
        return "aprovado", "Você já foi aprovado neste curso."
    if not tem_prova(db, m.curso):
        return "sem_prova", "Este curso não tem prova: conclua as aulas para receber o certificado."
    mapa = mapa_aulas(db, m.curso, m)
    feitas = sum(1 for _, e in mapa if e == "concluida")
    if feitas < len(mapa):
        return "aulas", f"A prova libera quando você concluir todas as aulas ({feitas} de {len(mapa)})."
    if tentativa_aberta(db, m):
        return "em_andamento", "Você tem uma tentativa em andamento."
    if tentativas_restantes(db, m) <= 0:
        return "esgotado", "Suas tentativas acabaram. O RH pode liberar uma nova."
    return "liberada", f"Você tem {tentativas_restantes(db, m)} tentativa(s)."


def _cotas(por_modulo: dict, n: int) -> dict:
    """Divide n questões entre os módulos na proporção do banco de cada um (maiores restos)."""
    total = sum(len(v) for v in por_modulo.values())
    brutas = {k: n * len(v) / total for k, v in por_modulo.items()}
    cotas = {k: min(int(b), len(por_modulo[k])) for k, b in brutas.items()}
    for k in sorted(brutas, key=lambda k: brutas[k] - int(brutas[k]), reverse=True):
        if sum(cotas.values()) >= n:
            break
        if cotas[k] < len(por_modulo[k]):
            cotas[k] += 1
    while sum(cotas.values()) < n:
        k = next(k for k in por_modulo if cotas[k] < len(por_modulo[k]))
        cotas[k] += 1
    return cotas


def sortear(db: Session, curso: TrnCurso, rng: random.Random | None = None) -> list[dict]:
    rng = rng or random.Random()
    perguntas = banco(db, curso)
    if not perguntas:
        raise Recusado("Este curso não tem questões de prova.")
    n = min(curso.questoes_prova or len(perguntas), len(perguntas))
    por_modulo: dict = defaultdict(list)
    for p in perguntas:
        por_modulo[p.modulo_id].append(p)
    escolhidas: list[TrnPergunta] = []
    for k, cota in _cotas(por_modulo, n).items():
        escolhidas += rng.sample(por_modulo[k], cota)
    rng.shuffle(escolhidas)
    questoes = []
    for p in escolhidas:
        alts = [{"id": a.id, "texto": a.texto, "correta": a.correta} for a in p.alternativas]
        if p.tipo != "vf":  # verdadeiro/falso fica na ordem natural
            rng.shuffle(alts)
        questoes.append({"pergunta": p.id, "enunciado": p.enunciado, "tipo": p.tipo, "explicacao": p.explicacao or "",
                         "modulo": p.modulo_id, "alternativas": alts})
    return questoes


def iniciar_prova(db: Session, m: TrnMatricula, rng: random.Random | None = None) -> TrnTentativa:
    _exigir_aberta(m)
    cod, msg = situacao_prova(db, m)
    if cod == "em_andamento":
        return tentativa_aberta(db, m)  # type: ignore[return-value]
    if cod != "liberada":
        raise Recusado(msg)
    numero = int(db.scalar(select(func.count(TrnTentativa.id)).where(TrnTentativa.matricula_id == m.id, TrnTentativa.ciclo == m.ciclo)) or 0) + 1
    t = TrnTentativa(tenant_id=m.tenant_id, matricula_id=m.id, ciclo=m.ciclo, numero=numero, iniciada_em=agora(),
                  questoes=sortear(db, m.curso, rng), respostas={})
    db.add(t)
    db.flush()
    return t


def questoes_publicas(t: TrnTentativa) -> list[dict]:
    """O que vai para a tela da prova: sem a indicação da correta."""
    return [{"idx": i, "enunciado": q["enunciado"], "tipo": q["tipo"],
             "alternativas": [{"id": a["id"], "texto": a["texto"]} for a in q["alternativas"]],
             "marcada": t.respostas.get(str(i))}
            for i, q in enumerate(t.questoes)]


def responder_prova(db: Session, t: TrnTentativa, m: TrnMatricula, idx: int, alternativa_id: int) -> None:
    if t.finalizada_em:
        raise Recusado("Esta tentativa já foi enviada.")
    if expirou(t, m.curso):
        finalizar(db, t)
        raise Recusado("O tempo da prova acabou; ela foi enviada com as respostas salvas.")
    if not 0 <= idx < len(t.questoes):
        raise Recusado("Questão inválida.")
    if not any(a["id"] == alternativa_id for a in t.questoes[idx]["alternativas"]):
        raise Recusado("Escolha uma das alternativas.")
    t.respostas = {**(t.respostas or {}), str(idx): alternativa_id}  # novo dict: o JSON é regravado
    db.flush()


def acertou(q: dict, marcada: int | None) -> bool:
    return marcada is not None and any(a["id"] == marcada and a["correta"] for a in q["alternativas"])


def finalizar(db: Session, t: TrnTentativa) -> TrnTentativa:
    """Corrige pelo retrato da tentativa (em branco conta como errada)."""
    if t.finalizada_em:
        return t
    m = db.get(TrnMatricula, t.matricula_id)
    acertos = sum(1 for i, q in enumerate(t.questoes) if acertou(q, (t.respostas or {}).get(str(i))))
    total = len(t.questoes) or 1
    t.nota = (Decimal(acertos * 100) / Decimal(total)).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
    t.aprovado = t.nota >= m.curso.nota_minima
    t.finalizada_em = agora()
    db.flush()
    if t.aprovado:
        aprovar(db, m, t.nota)
    elif tentativas_restantes(db, m) <= 0:
        m.status = "reprovado"
        db.flush()
        avisar_rh(db, m, f"Tentativas esgotadas: {nome_de(db, m.usuario_id)} · {m.curso.titulo}",
                  f"{nome_de(db, m.usuario_id)} usou todas as tentativas da prova do curso \"{m.curso.titulo}\" "
                  f"(última nota {fmt_nota(t.nota)}%).\n\nVocê pode liberar uma nova tentativa em RH › Treinamentos.")
    return t


def erradas(t: TrnTentativa) -> list[dict]:
    """Só as questões desta tentativa que a pessoa errou, com a certa e a explicação."""
    saida = []
    for i, q in enumerate(t.questoes):
        marcada = (t.respostas or {}).get(str(i))
        if acertou(q, marcada):
            continue
        saida.append({"numero": i + 1, "enunciado": q["enunciado"],
                      "marcada": next((a["texto"] for a in q["alternativas"] if a["id"] == marcada), None),
                      "certa": next((a["texto"] for a in q["alternativas"] if a["correta"]), ""),
                      "explicacao": q.get("explicacao") or ""})
    return saida


def melhor_nota(db: Session, m: TrnMatricula) -> Decimal | None:
    return db.scalar(select(func.max(TrnTentativa.nota)).where(TrnTentativa.matricula_id == m.id, TrnTentativa.finalizada_em.is_not(None)))


# ---------------------------------------------------------------- aprovação e certificado
def fmt_nota(n: Decimal | None) -> str:
    if n is None:
        return "-"
    return f"{n:.1f}".replace(".", ",").removesuffix(",0")


def nome_de(db: Session, usuario_id: int) -> str:
    u = db.get(Usuario, usuario_id)
    return u.nome if u else "Colaborador"


def _codigo_novo(db: Session) -> str:
    while True:
        cod = secrets.token_hex(5).upper()
        if not db.scalar(select(TrnCertificado.id).where(TrnCertificado.codigo == cod)):
            return cod


def aprovar(db: Session, m: TrnMatricula, nota: Decimal | None, quando: date | None = None) -> TrnCertificado:
    """Aprova a matrícula (ciclo atual), calcula a validade e emite o certificado (um por ciclo)."""
    dia = quando or hoje()
    m.status = "aprovado"
    m.concluida_em = agora() if quando is None else datetime.combine(quando, datetime.min.time(), tzinfo=UTC)
    m.progresso_pct = 100
    m.valido_ate = somar_meses(dia, m.curso.validade_meses) if m.curso.validade_meses else None
    cert = db.scalar(select(TrnCertificado).where(TrnCertificado.matricula_id == m.id, TrnCertificado.ciclo == m.ciclo))
    if cert is None:
        cert = TrnCertificado(tenant_id=m.tenant_id, matricula_id=m.id, ciclo=m.ciclo, codigo=_codigo_novo(db), emitido_em=agora(),
                           concluido_em=dia, nota=nota)
        db.add(cert)
    else:
        cert.nota, cert.concluido_em, cert.pdf_path = nota, dia, None  # o PDF é refeito no próximo download
    db.flush()
    avisar_rh(db, m, f"Treinamento concluído: {nome_de(db, m.usuario_id)} · {m.curso.titulo}",
              f"{nome_de(db, m.usuario_id)} concluiu o curso \"{m.curso.titulo}\""
              + (f" com nota {fmt_nota(nota)}%." if nota is not None else ".") + f"\n\nCertificado: {cert.codigo}")
    return cert


def concluir_manual(db: Session, m: TrnMatricula, dia: date, nota: Decimal | None, observacao: str) -> TrnCertificado:
    """O RH registra a conclusão (turma presencial, curso externo...). Fica anotado na matrícula."""
    if m.status == "aprovado":
        raise Recusado("Esta matrícula já está aprovada.")
    if nota is not None and not 0 <= nota <= 100:
        raise Recusado("A nota vai de 0 a 100.")
    m.conclusao_manual = (observacao.strip() or "Concluído pelo RH")[:300]
    return aprovar(db, m, nota, quando=dia)


def liberar_tentativa(db: Session, m: TrnMatricula, por_id: int, motivo: str, quantidade: int = 1) -> None:
    if m.status == "aprovado":
        raise Recusado("Quem já foi aprovado não precisa de nova tentativa.")
    db.add(TrnLiberacao(matricula_id=m.id, quantidade=quantidade, motivo=motivo.strip()[:300] or None, liberado_por_id=por_id,
                     criado_em=agora()))
    m.tentativas_extras += quantidade
    if m.status == "reprovado":
        m.status = "em_andamento"
    db.flush()


def vencer(db: Session, tenant_id: int, dia: date | None = None) -> int:
    """Curso com validade expirada: abre um novo ciclo (o certificado e as tentativas antigas ficam; o progresso recomeça)."""
    dia = dia or hoje()
    n = 0
    for m in db.scalars(select(TrnMatricula).where(TrnMatricula.tenant_id == tenant_id, TrnMatricula.status == "aprovado",
                                                TrnMatricula.valido_ate.is_not(None), TrnMatricula.valido_ate < dia)):
        for modelo in (TrnProgressoAula, TrnProgressoBloco, TrnRespostaQuiz):
            for x in db.scalars(select(modelo).where(modelo.matricula_id == m.id)):
                db.delete(x)
        m.status, m.ciclo, m.progresso_pct, m.tentativas_extras = "vencido", m.ciclo + 1, 0, 0
        m.iniciada_em = m.concluida_em = None
        m.conclusao_manual = None
        m.prazo = dia + timedelta(days=m.curso.prazo_dias) if m.curso.prazo_dias else None
        m.lembrete_em = None
        n += 1
    db.flush()
    return n


# ---------------------------------------------------------------- e-mails
def _link_curso(curso_id: int) -> str:
    from app.core.config import settings

    return f"{settings.frontend_url.rstrip('/')}/meu-rh/treinamentos/{curso_id}"


def enviar_email(db: Session, tenant_id: int, para: list[str], assunto: str, corpo: str) -> bool:
    """Falha de envio nunca derruba a ação: vira log."""
    para = [p for p in dict.fromkeys(para) if p and "@" in p]
    if not para:
        return False
    from app.core import email as email_mod
    from app.core.models import ConfigNotificacao

    try:
        email_mod.enviar(para, assunto, corpo, config=db.get(ConfigNotificacao, tenant_id))
        return True
    except Exception:  # noqa: BLE001
        log.warning("Treinamentos: falha ao enviar \"%s\" para %s", assunto, para, exc_info=True)
        return False


def avisar_rh(db: Session, m: TrnMatricula, assunto: str, corpo: str) -> bool:
    return enviar_email(db, m.tenant_id, list(config(db, m.tenant_id).emails_rh or []), assunto, corpo)


def _pode_receber(u: Usuario | None) -> bool:
    return bool(u and u.ativo and u.acesso_sistema and u.email)


def boas_vindas(db: Session, m: TrnMatricula) -> bool:
    u = db.get(Usuario, m.usuario_id)
    m.avisada_em = agora()
    if not _pode_receber(u):
        return False
    prazo = f"\nPrazo para concluir: {m.prazo.strftime('%d/%m/%Y')}." if m.prazo else ""
    tipo = "obrigatório" if m.origem == "obrigatorio" else "indicado pelo RH" if m.origem == "atribuido" else ""
    return enviar_email(db, m.tenant_id, [u.email], f"Treinamento: você foi matriculado em \"{m.curso.titulo}\"",
                        f"Olá, {u.nome.split()[0]}.\n\nVocê foi matriculado no curso \"{m.curso.titulo}\""
                        + (f" ({tipo})" if tipo else "") + f".{prazo}\n\nPara começar, acesse: {_link_curso(m.curso_id)}")


def avisar_novas(db: Session, tenant_id: int) -> int:
    """Boas-vindas de quem foi matriculado (obrigatório ou pelo RH) e ainda não recebeu. Idempotente."""
    if not config(db, tenant_id).avisar_matricula:
        return 0
    pendentes = db.scalars(select(TrnMatricula).join(TrnCurso).where(
        TrnMatricula.tenant_id == tenant_id, TrnMatricula.avisada_em.is_(None), TrnMatricula.origem != "voluntario",
        TrnMatricula.status.in_(STATUS_ABERTOS), TrnCurso.ativo.is_(True)))
    return sum(1 for m in list(pendentes) if boas_vindas(db, m))


def lembrar(db: Session, m: TrnMatricula, motivo: str = "") -> bool:
    u = db.get(Usuario, m.usuario_id)
    m.lembrete_em = agora()
    if not _pode_receber(u):
        return False
    if atrasada(m):
        situacao = f"O prazo para concluir era {m.prazo.strftime('%d/%m/%Y')}."
    elif m.prazo:
        situacao = f"O prazo para concluir é {m.prazo.strftime('%d/%m/%Y')}."
    else:
        situacao = f"Você está com {m.progresso_pct}% do curso feito."
    return enviar_email(db, m.tenant_id, [u.email], f"Treinamento: continue o curso \"{m.curso.titulo}\"",
                        f"Olá, {u.nome.split()[0]}.\n\n{motivo or 'Lembrete do curso'} \"{m.curso.titulo}\". {situacao}\n\n"
                        f"Continue de onde parou: {_link_curso(m.curso_id)}")


def lembretes(db: Session, tenant_id: int, dia: date | None = None) -> dict:
    """Rotina: avisa quem tem curso obrigatório/atribuído aberto. Uma mensagem por pessoa e curso a cada N dias;
    o aviso do prazo (N dias antes e no dia seguinte ao vencimento) passa na frente do lembrete comum."""
    dia = dia or hoje()
    cfg = config(db, tenant_id)
    corte = agora() - timedelta(days=max(cfg.lembrete_dias, 1))
    enviados = {"lembretes": 0, "prazos": 0}
    abertas = db.scalars(select(TrnMatricula).join(TrnCurso).where(
        TrnMatricula.tenant_id == tenant_id, TrnMatricula.origem != "voluntario", TrnMatricula.status.in_(("nao_iniciado", "em_andamento", "vencido")),
        TrnCurso.ativo.is_(True)))
    for m in list(abertas):
        ultimo = m.lembrete_em
        if m.prazo and cfg.aviso_prazo_dias and (m.prazo - dia).days in (cfg.aviso_prazo_dias, -1):
            if ultimo is None or ultimo.astimezone(_BRT).date() < dia:
                motivo = "Seu prazo está acabando no curso" if m.prazo >= dia else "O prazo terminou e falta concluir o curso"
                enviados["prazos"] += int(lembrar(db, m, motivo))
            continue
        if not cfg.lembrete_dias or m.matriculado_em > corte or (ultimo is not None and ultimo > corte):
            continue
        enviados["lembretes"] += int(lembrar(db, m))
    db.flush()
    return enviados
