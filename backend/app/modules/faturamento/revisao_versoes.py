"""Histórico de versões da revisão (pré-fatura): o retrato dos itens a cada alteração salva.

Regras:
- Versão 1 = "original": exatamente o que veio de Itens a faturar, gravada ao criar a revisão. Revisão antiga (de antes do
  histórico) ganha a original na primeira leitura, reconstruída dos itens que não foram incluídos à mão e do
  `valor_original` (textos e horas são os de hoje); fica marcada `reconstruida`.
- Toda alteração salva (editar, excluir, reincluir, incluir avulso/hora/parcela, mudar a observação, aplicar sugestão
  da IA) chama `registrar`. Nada mudou nos itens nem na observação = nenhuma versão.
- Agrupamento: se a última versão é uma "edicao" do MESMO usuário atualizada há no máximo `JANELA_MINUTOS`, a alteração
  entra nela (o retrato é trocado e a linha vai para o resumo). Outro usuário, uma pausa maior, uma restauração ou a
  aprovação abrem versão nova. Original, restaurada e aprovada nunca são alteradas.
- "restaurada": a revisão voltou a ser igual a uma versão anterior (`restaurar`), sempre versão nova.
- "aprovada": o retrato final ao aprovar, ligado à fatura gerada.
"""

from datetime import timedelta
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.db import agora
from app.core.models import Usuario
from app.modules.faturamento.models import Revisao, RevisaoItem, RevisaoVersao, StatusRevisao

JANELA_MINUTOS = 10
ROTULOS = {"original": "Original", "edicao": "Edição", "restaurada": "Restaurada", "aprovada": "Aprovada"}
# campos comparados entre versões (o que a tela mostra)
CAMPOS = ("data", "descricao", "profissional", "quantidade", "valor_unitario", "valor", "excluido", "caso_id")


def _txt(v) -> str | None:
    return None if v is None else str(v)


def _item(i: RevisaoItem) -> dict:
    return {"id": i.id, "chave": i.chave, "tipo": i.tipo, "data": i.data.isoformat() if i.data else None,
            "descricao": i.descricao, "profissional": i.profissional, "caso_id": i.caso_id,
            "caso_numero": i.caso.numero if i.caso else None, "caso_titulo": i.caso.titulo if i.caso else None,
            "parcela": i.parcela, "quantidade": _txt(i.quantidade), "valor_unitario": _txt(i.valor_unitario),
            "valor": _txt(i.valor), "valor_original": _txt(i.valor_original), "excluido": bool(i.excluido),
            "manual": bool(i.manual), "detalhe": i.detalhe}


def _itens_atuais(db: Session, rev: Revisao) -> list[RevisaoItem]:
    db.flush()
    db.expire(rev, ["itens"])  # recarrega: item apagado nesta requisição sai do retrato
    return list(rev.itens)


def _retrato(db: Session, rev: Revisao) -> dict:
    itens = [_item(i) for i in _itens_atuais(db, rev)]
    ativos = [i for i in itens if not i["excluido"]]
    return {"itens": itens, "observacao": rev.observacao or None,
            "total": sum((Decimal(i["valor"]) for i in ativos), Decimal(0)), "qtd_itens": len(ativos)}


def _mesmo(v: RevisaoVersao, r: dict) -> bool:
    return (v.itens or []) == r["itens"] and (v.observacao or None) == r["observacao"]


def versoes(db: Session, rev: Revisao) -> list[RevisaoVersao]:
    return list(db.scalars(select(RevisaoVersao).where(RevisaoVersao.revisao_id == rev.id).order_by(RevisaoVersao.numero)))


def ultima(db: Session, rev: Revisao) -> RevisaoVersao | None:
    return db.scalar(select(RevisaoVersao).where(RevisaoVersao.revisao_id == rev.id)
                     .order_by(RevisaoVersao.numero.desc()).limit(1))


def _nova(db: Session, rev: Revisao, tipo: str, usuario: Usuario | None, resumo: list[str], r: dict, *,
          reconstruida: bool = False, fatura_id: int | None = None) -> RevisaoVersao:
    numero = (db.scalar(select(func.max(RevisaoVersao.numero)).where(RevisaoVersao.revisao_id == rev.id)) or 0) + 1
    v = RevisaoVersao(revisao_id=rev.id, numero=numero, tipo=tipo, usuario_id=usuario.id if usuario else None,
                      usuario_nome=usuario.nome if usuario else None, resumo=resumo, itens=r["itens"],
                      observacao=r["observacao"], total=r["total"], qtd_itens=r["qtd_itens"], fatura_id=fatura_id,
                      reconstruida=reconstruida)
    db.add(v)
    db.flush()
    return v


def original(db: Session, rev: Revisao, usuario: Usuario) -> RevisaoVersao:
    """Versão 1, ao criar a revisão."""
    return _nova(db, rev, "original", usuario, ["Enviada para revisão (o que veio de Itens a faturar)."], _retrato(db, rev))


def garantir_original(db: Session, rev: Revisao, *, com_atual: bool = False) -> None:
    """Revisão de antes do histórico: reconstrói a original (e, com `com_atual`, o estado de hoje como versão 2)."""
    if ultima(db, rev):
        return
    atual = _retrato(db, rev)
    itens = []
    for i in atual["itens"]:
        if i["manual"]:
            continue
        o = {**i, "valor": i["valor_original"], "excluido": False}
        if o["quantidade"] and o["valor_unitario"] and Decimal(o["valor_unitario"]):
            o["quantidade"] = _txt((Decimal(o["valor_original"]) / Decimal(o["valor_unitario"])).quantize(Decimal("0.01")))
        itens.append(o)
    orig = {"itens": itens, "observacao": None, "total": sum((Decimal(i["valor"]) for i in itens), Decimal(0)),
            "qtd_itens": len(itens)}
    criador = db.get(Usuario, rev.criado_por_id) if rev.criado_por_id else None
    v1 = _nova(db, rev, "original", criador,
               ["Reconstruída: a revisão é anterior ao histórico. Os valores são os originais; os textos são os de hoje."],
               orig, reconstruida=True)
    v1.criado_em = v1.atualizado_em = rev.criado_em
    if com_atual and not _mesmo(v1, atual):
        aprovada = rev.status == StatusRevisao.faturada
        v = _nova(db, rev, "aprovada" if aprovada else "edicao", None,
                  ["Reconstruída: o estado " + ("na aprovação" if aprovada else "atual")
                   + ". As edições anteriores ao histórico não ficaram guardadas uma a uma."],
                  atual, reconstruida=True, fatura_id=rev.fatura_id if aprovada else None)
        v.criado_em = v.atualizado_em = rev.atualizado_em or rev.criado_em


def registrar(db: Session, rev: Revisao, usuario: Usuario, resumo: str, *, tipo: str = "edicao",
              fatura_id: int | None = None) -> RevisaoVersao | None:
    """Grava o estado atual depois de uma alteração. Devolve a versão gravada (ou None se nada mudou)."""
    garantir_original(db, rev)
    r = _retrato(db, rev)
    u = ultima(db, rev)
    if tipo == "edicao" and u and _mesmo(u, r):
        return None
    momento = agora()
    if (tipo == "edicao" and u and u.tipo == "edicao" and not u.reconstruida and u.usuario_id == usuario.id
            and u.atualizado_em and momento - u.atualizado_em <= timedelta(minutes=JANELA_MINUTOS)):
        u.itens, u.observacao, u.total, u.qtd_itens = r["itens"], r["observacao"], r["total"], r["qtd_itens"]
        u.resumo = [*(u.resumo or []), resumo]
        u.atualizado_em = momento
        db.flush()
        return u
    return _nova(db, rev, tipo, usuario, [resumo], r, fatura_id=fatura_id)


# ---------------------------------------------------------------- comparação
def comparar(antes: list[dict] | None, depois: list[dict]) -> list[dict]:
    """Os itens de `depois` com a mudança em relação a `antes` (pela chave), mais os que sumiram ("removido")."""
    if antes is None:
        return [{**i, "mudanca": None, "campos": [], "anterior": {}} for i in depois]
    por_chave = {i["chave"]: i for i in antes}
    saida = []
    for i in depois:
        a = por_chave.get(i["chave"])
        if a is None:
            mudanca, campos = "novo", []
        else:
            campos = [c for c in CAMPOS if c != "excluido" and a.get(c) != i.get(c)
                      and not (c in ("quantidade", "valor_unitario", "valor") and _num(a.get(c)) == _num(i.get(c)))]
            if i["excluido"] and not a["excluido"]:
                mudanca = "excluido"
            elif a["excluido"] and not i["excluido"]:
                mudanca = "reincluido"
            else:
                mudanca = "alterado" if campos else None
        saida.append({**i, "mudanca": mudanca, "campos": campos, "anterior": {c: a.get(c) for c in campos} if a else {}})
    chaves = {i["chave"] for i in depois}
    saida += [{**a, "mudanca": "removido", "campos": [], "anterior": {}} for a in antes if a["chave"] not in chaves]
    return saida


def _num(v):
    return None if v is None else Decimal(str(v))


# ---------------------------------------------------------------- restaurar
def restaurar(db: Session, rev: Revisao, versao: RevisaoVersao, usuario: Usuario) -> tuple[RevisaoVersao | None, list[str]]:
    """Deixa a revisão (em andamento) como estava na versão. Respeita as travas: item que voltou a Itens a faturar e já
    entrou em outra revisão ou fatura não volta; lançamento apagado do caso não é recriado. Itens que não existiam na
    versão ficam excluídos (não apagados). Devolve a nova versão ("restaurada") e os avisos."""
    from app.modules.faturamento import service

    if rev.status != StatusRevisao.em_revisao:
        raise service.RegraFaturamento("Esta revisão já foi concluída: o histórico fica só para consulta.")
    avisos: list[str] = []
    atuais = {i.chave: i for i in _itens_atuais(db, rev)}
    livres = None  # chaves que ainda podem voltar (pendentes e não reservadas por outra revisão)
    alvo = {i["chave"]: i for i in versao.itens or []}
    for chave, v in alvo.items():
        cur = atuais.get(chave)
        nome = (v.get("descricao") or "")[:60]
        if cur is None:
            if v["tipo"] == "avulso":
                rev.itens.append(RevisaoItem(chave=chave, tipo="avulso", caso_id=v.get("caso_id"),
                                             data=_data(v["data"]), descricao=v["descricao"], valor=Decimal(v["valor"]),
                                             valor_original=Decimal(v.get("valor_original") or v["valor"]),
                                             excluido=v["excluido"], manual=True))
            elif v["tipo"] == "limite":
                pass  # linha automática dos limites da regra: o cálculo abaixo refaz (ou não, se não couber mais)
            elif not v["excluido"]:
                avisos.append(f"“{nome}” não voltou: o lançamento foi apagado do caso.")
            continue
        if not v["excluido"] and cur.excluido:
            if cur.tipo not in ("avulso", "limite"):
                if livres is None:
                    livres = {p.chave for p in service.disponiveis_para_revisao(db, rev)}
                if chave not in livres:
                    avisos.append(f"“{nome}” não voltou: já está em outra revisão ou fatura.")
                    continue
            cur.excluido = False
        elif v["excluido"] and not cur.excluido:
            cur.excluido = True
        if cur.excluido:
            continue  # só mexe nos textos e valores do que vai para a fatura
        kw = {}
        if (cur.descricao or "") != (v.get("descricao") or ""):
            kw["descricao"] = v["descricao"]
        if cur.tipo == "hora" and v.get("quantidade") is not None and _num(cur.quantidade) != _num(v["quantidade"]):
            kw["quantidade"] = Decimal(v["quantidade"])
        if kw:
            service.alterar_item(db, cur, **kw)
        if _num(cur.valor) != _num(v["valor"]):
            cur.valor = Decimal(v["valor"])
    for chave, cur in atuais.items():
        if chave not in alvo and not cur.excluido:
            cur.excluido = True
    rev.observacao = versao.observacao
    from app.modules.faturamento import limites

    limites.recalcular_revisao(db, rev)  # limites da regra por hora: refeitos sobre as horas restauradas
    texto = f"Restaurada a versão {versao.numero} ({ROTULOS.get(versao.tipo, versao.tipo)})."
    r = _retrato(db, rev)
    u = ultima(db, rev)
    if u and _mesmo(u, r):
        return None, avisos
    return _nova(db, rev, "restaurada", usuario, [texto, *avisos], r), avisos


def _data(s):
    from datetime import date

    return date.fromisoformat(s) if s else date.today()
