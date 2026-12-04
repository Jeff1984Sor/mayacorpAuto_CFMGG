"""Campos da fatura e da nota, por cliente (ex.: "Nº de autorização", o caso, o valor líquido).

O cliente (Tomador.campos_nota) tem uma lista de campos, cada um com:
- `rotulo`: o que aparece antes do valor ("Nº de autorização: 123");
- `fonte`: `livre` (digitado em cada fatura: na revisão ou na fatura sem NFS-e) ou um dado automático
  (título / número / processo do caso, campo adicional do caso, valor líquido, número do contrato);
- `saida`: `nh` (PDF da fatura), `nota` (corpo da NFS-e) ou `ambos`;
- `obrigatorio` (só no campo livre): sem ele preenchido a revisão não é aprovada e a NFS-e não é emitida.

Os valores digitados ficam na revisão (`Revisao.campos_valores`) e vão para a fatura (`Fatura.campos_valores`) ao
aprovar. Fatura que nasceu da nota do arquivo (robô da Lello, origem "nota") não tem campos.
"""

import re
from decimal import Decimal
from typing import Any

from sqlalchemy.orm import Session

FONTES = {
    "livre": "Digitado em cada fatura",
    "caso_titulo": "Título do caso",
    "caso_numero": "Número do caso",
    "caso_processo": "Nº do processo",
    "campo_caso": "Campo adicional do caso",
    "valor_liquido": "Valor líquido (total − retenções)",
    "contrato_numero": "Número do contrato",
}
SAIDAS = {"ambos": "Na fatura e na nota", "nh": "Só na fatura (PDF)", "nota": "Só na nota fiscal"}
MAX_CAMPOS = 15
MAX_VALOR = 200
LIMITE_NOTA = 2000  # Discriminacao (Prefeitura de SP) e xDescServ (Emissor Nacional): até 2.000 caracteres
FOLGA_SP = 150  # a Prefeitura de SP recebe no fim a linha "Valor liquido a pagar: ..." (xml_layout2)


class CampoInvalido(ValueError):
    pass


# ---------------------------------------------------------------- configuração do cliente
def config(tomador) -> list[dict[str, Any]]:
    return [c for c in (getattr(tomador, "campos_nota", None) or []) if isinstance(c, dict) and c.get("id")]


def normalizar(db: Session, tenant_id: int, itens: list[dict], atuais: list[dict] | None = None) -> list[dict]:
    """Confere e devolve a lista que será gravada. Campo que já existia mantém o id (e o valor já digitado)."""
    from app.modules.faturamento.models import CampoAdicional

    if len(itens) > MAX_CAMPOS:
        raise CampoInvalido(f"No máximo {MAX_CAMPOS} campos por cliente.")
    usados = {c["id"] for c in atuais or []}
    proximo = max([int(i[1:]) for i in usados if re.fullmatch(r"c\d+", i)] or [0]) + 1
    saida, ids, rotulos = [], set(), set()
    for n, c in enumerate(itens, start=1):
        rotulo = (c.get("rotulo") or "").strip()
        fonte, onde = c.get("fonte") or "livre", c.get("saida") or "ambos"
        if not rotulo:
            raise CampoInvalido(f"Campo {n}: informe o rótulo (ex.: “Nº de autorização”).")
        if rotulo.casefold() in rotulos:
            raise CampoInvalido(f"O rótulo “{rotulo}” aparece duas vezes.")
        if fonte not in FONTES:
            raise CampoInvalido(f"“{rotulo}”: origem do valor inválida.")
        if onde not in SAIDAS:
            raise CampoInvalido(f"“{rotulo}”: escolha onde o campo sai (fatura, nota ou os dois).")
        campo_id = c.get("campo_id") if fonte == "campo_caso" else None
        if fonte == "campo_caso":
            cp = db.get(CampoAdicional, campo_id) if campo_id else None
            if not cp or cp.tenant_id != tenant_id:
                raise CampoInvalido(f"“{rotulo}”: escolha o campo adicional do caso.")
        cid = c.get("id") if c.get("id") in usados and c.get("id") not in ids else None
        if not cid:
            cid = f"c{proximo}"
            proximo += 1
        ids.add(cid)
        rotulos.add(rotulo.casefold())
        saida.append({"id": cid, "rotulo": rotulo[:60], "fonte": fonte, "campo_id": campo_id, "saida": onde,
                      "obrigatorio": bool(c.get("obrigatorio")) and fonte == "livre"})
    return saida


def cliente_da_revisao(rev):
    return rev.contrato.tomador if rev.contrato else None


def cliente_da_fatura(db: Session, fat):
    """O cliente do contrato (dono dos casos); sem contrato, quem paga. Igual ao texto da nota (discriminacao_nfse)."""
    from app.modules.faturamento.models import Contrato

    contrato = db.get(Contrato, fat.contrato_id) if fat.contrato_id else None
    return contrato.tomador if contrato and contrato.tomador else fat.tomador


def _vale_para(c: dict, documento: str | None) -> bool:
    """documento: "nh" (PDF da fatura), "nota" (NFS-e) ou None (qualquer um)."""
    return documento is None or c["saida"] in ("ambos", documento)


def faltando(campos: list[dict], valores: dict | None, documento: str | None = None) -> list[str]:
    valores = valores or {}
    return [c["rotulo"] for c in campos if c["fonte"] == "livre" and c.get("obrigatorio") and _vale_para(c, documento)
            and not str(valores.get(c["id"]) or "").strip()]


def limpar_valores(campos: list[dict], valores: dict[str, Any]) -> dict[str, str]:
    livres = {c["id"] for c in campos if c["fonte"] == "livre"}
    out = {}
    for k, v in (valores or {}).items():
        texto = re.sub(r"\s+", " ", str(v or "")).strip()
        if k in livres and texto:
            if len(texto) > MAX_VALOR:
                raise CampoInvalido(f"O valor de um campo pode ter no máximo {MAX_VALOR} caracteres.")
            out[k] = texto
    return out


# ---------------------------------------------------------------- regras (aprovar, emitir)
def exigir_na_revisao(db: Session, rev) -> None:
    from app.modules.faturamento.service import RegraFaturamento

    documento = "nh" if rev.aba == "despesas" else None  # ND nunca vira nota: só os campos da fatura
    falta = faltando(config(cliente_da_revisao(rev)), rev.campos_valores, documento)
    if falta:
        raise RegraFaturamento(f"Preencha antes de aprovar (campos da fatura deste cliente): {', '.join(falta)}.")


def copiar_para_faturas(db: Session, rev, fats: list) -> None:
    """Os valores digitados na revisão vão para a(s) fatura(s) geradas (contrato dividido: todas)."""
    if not rev.campos_valores or not fats:
        return
    from app.modules.rpa_nfse import fatura as faturas
    from app.modules.rpa_nfse.service import config_nfse

    cfg = config_nfse(db, rev.tenant_id)
    for f in fats:
        f.campos_valores = dict(rev.campos_valores)
        faturas.salvar_pdf(db, f, cfg)  # o PDF já foi gerado sem os valores


def exigir_na_emissao(db: Session, fats: list) -> None:
    from app.modules.faturamento.service import RegraFaturamento

    for f in fats:
        if f.origem != "faturamento":
            continue
        falta = faltando(config(cliente_da_fatura(db, f)), f.campos_valores, "nota")
        if falta:
            raise RegraFaturamento(f"{f.codigo}: preencha {', '.join(falta)} na fatura antes de emitir a NFS-e.")


# ---------------------------------------------------------------- valores (automáticos e digitados)
def _brl(v: Decimal) -> str:
    return "R$ " + f"{Decimal(v):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _juntar(valores: list) -> str:
    return ", ".join(dict.fromkeys(str(v) for v in valores if v not in (None, "", [])))


def _valor_campo_caso(caso, campo_id: int | None):
    v = (caso.campos or {}).get(str(campo_id))
    return ", ".join(map(str, v)) if isinstance(v, list) else v


def _automatico(c: dict, casos: list, contrato, liquido) -> str:
    f = c["fonte"]
    if f == "caso_titulo":
        return _juntar([k.titulo for k in casos])
    if f == "caso_numero":
        return _juntar([f"#{k.numero}" for k in casos])
    if f == "caso_processo":
        return _juntar([k.numero_processo for k in casos])
    if f == "campo_caso":
        return _juntar([_valor_campo_caso(k, c.get("campo_id")) for k in casos])
    if f == "contrato_numero":
        return f"#{contrato.numero}" if contrato else ""
    if f == "valor_liquido":
        return _brl(liquido) if liquido is not None else ""
    return ""


def _casos(itens) -> list:
    return sorted({i.caso.id: i.caso for i in itens if getattr(i, "caso", None)}.values(), key=lambda k: k.numero)


def valores_da_fatura(db: Session, fat, documento: str | None = None) -> list[dict]:
    """Cada campo do cliente com o valor desta fatura (o campo livre vazio vem com valor "")."""
    if fat.origem != "faturamento":
        return []
    campos = [c for c in config(cliente_da_fatura(db, fat)) if _vale_para(c, documento)]
    if not campos:
        return []
    from app.modules.faturamento.models import Contrato
    from app.modules.rpa_nfse import fatura as faturas

    casos = _casos(getattr(fat, "itens", None) or [])
    contrato = db.get(Contrato, fat.contrato_id) if fat.contrato_id else None
    liquido = faturas.valor_a_pagar(db, fat) if any(c["fonte"] == "valor_liquido" for c in campos) else None
    digitados = fat.campos_valores or {}
    return [{**c, "valor": digitados.get(c["id"], "") if c["fonte"] == "livre" else _automatico(c, casos, contrato, liquido)}
            for c in campos]


def valores_da_revisao(db: Session, rev) -> list[dict]:
    """Os mesmos campos na revisão: o automático mostra o que vai sair (o valor líquido é estimado)."""
    campos = config(cliente_da_revisao(rev))
    if not campos:
        return []
    ativos = [i for i in rev.itens if not i.excluido]
    liquido = None
    if any(c["fonte"] == "valor_liquido" for c in campos):
        liquido = _liquido_estimado(db, rev, sum((i.valor for i in ativos), Decimal(0)))
    digitados = rev.campos_valores or {}
    casos = _casos(ativos)
    return [{**c, "valor": digitados.get(c["id"], "") if c["fonte"] == "livre" else _automatico(c, casos, rev.contrato, liquido)}
            for c in campos]


def _liquido_estimado(db: Session, rev, total: Decimal) -> Decimal:
    """Total − retenções que a nota vai ter (pela regra fiscal do cliente). ND não retém."""
    from sqlalchemy import select

    from app.modules.rpa_nfse import fatura as faturas
    from app.modules.rpa_nfse.models import Emissora, Fatura, TipoFatura

    if rev.aba == "despesas":
        return total
    from app.modules.faturamento import retencao  # sem retenção / gross up: o líquido vem da regra do cliente

    resumo = retencao.resumo_da_revisao(db, rev)
    if resumo is not None and resumo["regra"] != retencao.COM:
        return resumo["liquido"]
    emissora_id = rev.contrato.emissora_id or db.scalar(
        select(Emissora.id).where(Emissora.tenant_id == rev.tenant_id, Emissora.ativa).order_by(Emissora.id))
    if not emissora_id:
        return total
    # fatura de mentira, fora da sessão: só para a conta das retenções
    rascunho = Fatura(tenant_id=rev.tenant_id, tipo=TipoFatura.honorarios, valor=total, desconto=Decimal(0),
                      juros=Decimal(0), tomador_id=rev.contrato.tomador_id, emissora_id=emissora_id)
    rascunho.tomador, rascunho.emissora, rascunho.nfse = rev.contrato.tomador, db.get(Emissora, emissora_id), None
    try:
        return total - faturas.retencoes(db, rascunho)
    finally:
        if rascunho in db:
            db.expunge(rascunho)


def linhas(db: Session, fat, documento: str) -> list[tuple[str, str]]:
    """(rótulo, valor) que saem no documento ("nh" = PDF da fatura, "nota" = NFS-e); vazio não sai."""
    return [(c["rotulo"], str(c["valor"])) for c in valores_da_fatura(db, fat, documento) if str(c["valor"]).strip()]


# ---------------------------------------------------------------- texto da NFS-e
def discriminacao(db: Session, fat) -> tuple[str, str | None]:
    """Texto da NFS-e da fatura com os campos do cliente no fim. Nunca passa do limite da Prefeitura / do Emissor
    Nacional: o que não cabe é cortado do texto dos itens (os campos ficam) e volta um aviso claro."""
    from app.modules.faturamento.service import discriminacao_nfse

    base = discriminacao_nfse(db, fat)
    extras = [f"{r}: {v}" for r, v in linhas(db, fat, "nota")]
    nacional = bool(getattr(fat.emissora, "nacional", False))
    return encaixar(base, extras, LIMITE_NOTA if nacional else LIMITE_NOTA - FOLGA_SP)


def encaixar(base: str, extras: list[str], limite: int) -> tuple[str, str | None]:
    bloco = "\n".join(extras)
    if len(bloco) > limite:
        bloco = bloco[: limite - 3].rstrip() + "..."
    if not bloco:
        if len(base) <= limite:
            return base, None
        return base[: limite - 3].rstrip() + "...", (f"O texto da nota passava de {limite} caracteres e foi cortado. "
                                                    "Confira a discriminação antes de emitir.")
    cabe = limite - len(bloco) - 1
    if len(base) <= cabe:
        return (f"{base}\n{bloco}" if base else bloco), None
    texto = (base[: max(cabe - 3, 0)].rstrip() + "...") if cabe > 3 else ""
    aviso = (f"O texto da nota passava de {limite} caracteres: a descrição dos itens foi cortada para caber "
             "os campos do cliente. Confira a discriminação antes de emitir.")
    return (f"{texto}\n{bloco}" if texto else bloco), aviso
