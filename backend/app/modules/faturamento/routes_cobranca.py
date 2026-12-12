"""Cobrança do contrato em lote (aba Contratos do cliente) e "Alterar" do Fluxo de Faturamento.

- `POST /faturamento/contratos/alterar-lote`: muda só os campos ligados, em todos os contratos escolhidos, numa
  transação (permissão `contratos.editar`, pelo mapa de rotas), com auditoria antes/depois por contrato.
- `GET|PUT /faturamento/revisoes/{id}/cobranca` e `/faturamento/faturas/{id}/cobranca`: pagadores/tomador, revisor,
  vencimento, forma de pagamento e observação de uma revisão em andamento ou de uma fatura aberta. Com
  `aplicar_contrato` / `aplicar_caso` a mudança vai também para o contrato (e para o caso, no revisor).
"""

from datetime import date
from decimal import Decimal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.core.deps import Ctx, Operador
from app.core.models import Usuario
from app.modules.faturamento import contrato_cobranca as cc
from app.modules.faturamento.models import Caso, Contrato, Revisao, StatusRevisao, TabelaPreco
from app.modules.faturamento.schemas import PagadorIn
from app.modules.rpa_nfse.models import Emissora, Fatura, StatusFatura, Tomador

router = APIRouter(prefix="/faturamento", tags=["Faturamento · Cobrança do contrato"])

_PADRAO_FORMA = "^(boleto|pix|transferencia|cartao|outro)$"


# ================================================================ alteração em lote
class CamposLoteIn(BaseModel):
    """Só os campos enviados mudam (o interruptor "alterar este campo" da tela); o resto fica como está."""

    emissora_id: int | None = None
    tabela_preco_id: int | None = None
    vencimento_modo: str | None = Field(default=None, pattern="^(emissao|dias|dia_mes)$")  # vazio = padrão do escritório
    vencimento_dia: int | None = Field(default=None, ge=0, le=365)
    forma_pagamento: str | None = Field(default=None, pattern=_PADRAO_FORMA)
    revisor_id: int | None = None
    data_fim: date | None = None
    ativo: bool | None = None
    observacao: str | None = None
    pagadores: list[PagadorIn] | None = None  # substitui a lista de todos (vazio = o próprio cliente paga tudo)


class LoteContratosIn(BaseModel):
    ids: list[int] = Field(min_length=1, max_length=1000)
    campos: CamposLoteIn


class ContratoAlterado(BaseModel):
    id: int
    numero: int
    nome: str
    mudancas: list[str]


class LoteContratosOut(BaseModel):
    alterados: int
    sem_mudanca: int
    contratos: list[ContratoAlterado]
    mensagem: str


_ROTULOS = {"emissora_id": "Emissora", "tabela_preco_id": "Tabela de preço", "vencimento": "Vencimento",
            "forma_pagamento": "Forma de pagamento", "revisor_id": "Revisor", "data_fim": "Data de fim", "ativo": "Situação",
            "observacao": "Observação", "pagadores": "Pagadores"}


def _txt(v) -> str | None:
    if v is None:
        return None
    if isinstance(v, date):
        return v.isoformat()
    if isinstance(v, bool):
        return "ativo" if v else "encerrado"
    return str(v)


def _foto(c: Contrato) -> dict:
    return {"emissora_id": c.emissora_id, "tabela_preco_id": c.tabela_preco_id,
            "vencimento": cc.vencimento_txt(c.vencimento_modo, c.vencimento_dia), "forma_pagamento": c.forma_pagamento,
            "revisor_id": c.revisor_id, "data_fim": c.data_fim, "ativo": c.ativo, "observacao": c.observacao,
            "pagadores": [(p.tomador_id, f"{Decimal(p.percentual):.2f}") for p in c.pagadores]}


def _de_tenant(ctx, modelo, oid: int | None, nome: str):
    if oid is None:
        return None
    obj = ctx.db.get(modelo, oid)
    if not obj or obj.tenant_id != ctx.tenant_id:
        raise HTTPException(400, f"{nome} não encontrado(a).")
    return obj


@router.post("/contratos/alterar-lote", response_model=LoteContratosOut)
def alterar_lote(dados: LoteContratosIn, ctx: Operador):
    campos, ligados = dados.campos, dados.campos.model_fields_set
    if not ligados:
        raise HTTPException(400, "Ligue ao menos um campo para alterar.")
    ids = list(dict.fromkeys(dados.ids))
    contratos = list(ctx.db.scalars(select(Contrato).where(Contrato.id.in_(ids), Contrato.tenant_id == ctx.tenant_id)))
    if len(contratos) != len(ids):
        raise HTTPException(404, "Algum contrato escolhido não foi encontrado. Atualize a tela.")
    # valida tudo antes de mexer em qualquer um
    _de_tenant(ctx, Emissora, campos.emissora_id if "emissora_id" in ligados else None, "Emissora")
    _de_tenant(ctx, TabelaPreco, campos.tabela_preco_id if "tabela_preco_id" in ligados else None, "Tabela de preço")
    _de_tenant(ctx, Usuario, campos.revisor_id if "revisor_id" in ligados else None, "Revisor")
    if "ativo" in ligados and campos.ativo is None:
        raise HTTPException(400, "Escolha ativo ou encerrado.")
    vencimento = bool({"vencimento_modo", "vencimento_dia"} & ligados)
    pags = None
    try:
        if vencimento:
            cc.validar_vencimento(campos.vencimento_modo, campos.vencimento_dia)
        if "pagadores" in ligados:
            pags = cc.validar_pagadores(ctx.db, ctx.tenant_id, campos.pagadores or [])
    except cc.CobrancaInvalida as e:
        raise HTTPException(400, str(e)) from e
    if "data_fim" in ligados and campos.data_fim:
        antes_do_inicio = [c for c in contratos if c.data_inicio and campos.data_fim < c.data_inicio]
        if antes_do_inicio:
            c = antes_do_inicio[0]
            raise HTTPException(400, f"O fim informado é antes do início do contrato #{c.numero} {c.nome}.")

    saida, alterados = [], 0
    for c in sorted(contratos, key=lambda x: x.numero):
        antes = _foto(c)
        for k in ("emissora_id", "tabela_preco_id", "forma_pagamento", "revisor_id", "data_fim", "ativo", "observacao"):
            if k in ligados:
                setattr(c, k, getattr(campos, k))
        cc.definir_revisores(c)
        if vencimento:
            c.vencimento_modo = campos.vencimento_modo or None
            c.vencimento_dia = campos.vencimento_dia if c.vencimento_modo in ("dias", "dia_mes") else None
        if pags is not None:
            cc.salvar_pagadores(c, pags)
        ctx.db.flush()
        depois = _foto(c)
        mudou = [k for k in antes if antes[k] != depois[k]]
        if mudou:
            alterados += 1
            ctx.auditar("faturamento.contrato.alterar_lote", "fat_contrato", c.id,
                        descricao=f"#{c.numero} {c.nome} (em lote): {', '.join(_ROTULOS[k] for k in mudou)}",
                        antes={k: _txt(antes[k]) if k != "pagadores" else antes[k] for k in mudou},
                        depois={k: _txt(depois[k]) if k != "pagadores" else depois[k] for k in mudou})
        saida.append(ContratoAlterado(id=c.id, numero=c.numero, nome=c.nome, mudancas=[_ROTULOS[k] for k in mudou]))
    ctx.db.commit()
    sem = len(contratos) - alterados
    msg = f"{alterados} contrato(s) alterado(s)" + (f"; {sem} já estava(m) assim" if sem else "") + "."
    return LoteContratosOut(alterados=alterados, sem_mudanca=sem, contratos=saida, mensagem=msg)


# ================================================================ Fluxo › Alterar
class PagadorNome(BaseModel):
    tomador_id: int
    tomador_nome: str
    percentual: Decimal


class CobrancaContratoOut(BaseModel):
    pagadores: list[PagadorNome]
    revisor_id: int | None
    revisor_nome: str | None
    vencimento_modo: str | None
    vencimento_dia: int | None
    vencimento_texto: str
    forma_pagamento: str | None


class CobrancaOut(BaseModel):
    tipo: str  # revisao | fatura
    id: int
    titulo: str
    editavel: bool
    motivo: str | None = None  # por que não dá para alterar
    tomador_travado: bool = False  # fatura com NFS-e emitida: valores e tomador ficam
    motivo_tomador: str | None = None
    pagadores: list[PagadorNome]
    pagadores_proprios: bool = False  # revisão: mudados só nesta fatura
    responsavel_id: int | None = None
    responsavel_nome: str | None = None
    vencimento_modo: str | None  # revisão: vazio = o do contrato · fatura: "data"
    vencimento_dia: int | None
    vencimento_data: date | None
    vencimento_previsto: date
    forma_pagamento: str | None
    observacao: str | None
    contrato_id: int | None
    contrato_titulo: str | None
    contrato: CobrancaContratoOut | None
    cliente_id: int | None = None  # cliente do contrato (o "próprio cliente" dos pagadores)
    cliente_nome: str | None = None
    caso_id: int | None = None  # revisão com um caso só: o revisor também pode ir para o caso
    caso_titulo: str | None = None
    caso_revisor_id: int | None = None
    pode_contrato: bool
    pode_caso: bool


class CobrancaIn(BaseModel):
    """Só os campos enviados mudam."""

    pagadores: list[PagadorIn] | None = None  # revisão (vazio = volta ao do contrato)
    tomador_id: int | None = None  # fatura
    responsavel_id: int | None = None  # revisão (revisor)
    vencimento_modo: str | None = Field(default=None, pattern="^(padrao|emissao|dias|dia_mes|data)$")
    vencimento_dia: int | None = Field(default=None, ge=0, le=365)
    vencimento_data: date | None = None
    forma_pagamento: str | None = Field(default=None, pattern=_PADRAO_FORMA)
    observacao: str | None = None
    aplicar_contrato: bool = False
    aplicar_caso: bool = False


class CobrancaSalvaOut(BaseModel):
    mensagem: str
    cobranca: CobrancaOut


def _nomes(ctx, lista: list[tuple[int, Decimal]]) -> list[PagadorNome]:
    ids = [t for t, _ in lista]
    nomes = {t.id: t.nome for t in ctx.db.scalars(select(Tomador).where(Tomador.id.in_(ids)))} if ids else {}
    return [PagadorNome(tomador_id=t, tomador_nome=nomes.get(t, ""), percentual=Decimal(p)) for t, p in lista]


def _usuario_nome(ctx, uid: int | None) -> str | None:
    u = ctx.db.get(Usuario, uid) if uid else None
    return u.nome if u else None


def _padrao(ctx) -> dict:
    from app.modules.rpa_nfse.service import config_nfse

    cfg = config_nfse(ctx.db, ctx.tenant_id)
    return {"padrao_dias": cfg.fatura_dias_vencimento if cfg.fatura_dias_vencimento is not None else 10,
            "padrao_emissao": cfg.fatura_vencimento_modo == "emissao"}


def _contrato_out(ctx, c: Contrato | None) -> CobrancaContratoOut | None:
    if not c:
        return None
    return CobrancaContratoOut(pagadores=_nomes(ctx, c.cotas()), revisor_id=c.revisor_id,
                               revisor_nome=_usuario_nome(ctx, c.revisor_id), vencimento_modo=c.vencimento_modo,
                               vencimento_dia=c.vencimento_dia, vencimento_texto=cc.vencimento_txt(c.vencimento_modo, c.vencimento_dia),
                               forma_pagamento=c.forma_pagamento)


def _rev(ctx, rid: int) -> Revisao:
    r = ctx.db.get(Revisao, rid)
    if not r or r.tenant_id != ctx.tenant_id:
        raise HTTPException(404, "Revisão não encontrada.")
    return r


def _fat(ctx, fid: int) -> Fatura:
    f = ctx.db.get(Fatura, fid)
    if not f or f.tenant_id != ctx.tenant_id:
        raise HTTPException(404, "Fatura não encontrada.")
    return f


def _caso_unico(ctx, r: Revisao) -> Caso | None:
    ids = {i.caso_id for i in r.itens if i.caso_id and not i.excluido}
    return ctx.db.get(Caso, ids.pop()) if len(ids) == 1 else None


def _titulo_contrato(c: Contrato | None) -> str | None:
    return f"#{c.numero} {c.nome}" if c else None


def _out_revisao(ctx, r: Revisao) -> CobrancaOut:
    c, caso = r.contrato, _caso_unico(ctx, r)
    modo, dia, data = cc.regra(c, r)
    previsto = cc.calcular(date.today(), modo, dia, data, **_padrao(ctx))
    return CobrancaOut(
        tipo="revisao", id=r.id, titulo=f"Revisão #{r.numero}", editavel=r.status == StatusRevisao.em_revisao,
        motivo=None if r.status == StatusRevisao.em_revisao else "Esta revisão já foi concluída.",
        pagadores=_nomes(ctx, cc.cotas(c, r)), pagadores_proprios=bool(r.pagadores),
        responsavel_id=r.responsavel_id, responsavel_nome=_usuario_nome(ctx, r.responsavel_id),
        vencimento_modo=r.vencimento_modo, vencimento_dia=r.vencimento_dia, vencimento_data=r.vencimento_data,
        vencimento_previsto=previsto, forma_pagamento=r.forma_pagamento, observacao=r.observacao,
        contrato_id=c.id, contrato_titulo=_titulo_contrato(c), contrato=_contrato_out(ctx, c),
        cliente_id=c.tomador_id, cliente_nome=c.tomador.nome if c.tomador else None,
        caso_id=caso.id if caso else None, caso_titulo=f"#{caso.numero} {caso.titulo}" if caso else None,
        caso_revisor_id=caso.revisor_id if caso else None,
        pode_contrato=ctx.pode("contratos.editar"), pode_caso=ctx.pode("casos.editar"))


def _nfse_valida(f: Fatura) -> bool:
    return bool(f.nfse_id and f.nfse and f.nfse.status.value != "cancelada")


def _out_fatura(ctx, f: Fatura) -> CobrancaOut:
    c = ctx.db.get(Contrato, f.contrato_id) if f.contrato_id else None
    motivo = None
    if f.status == StatusFatura.paga:
        motivo = "Fatura paga não muda. Desfaça a baixa antes, se precisar."
    elif f.status == StatusFatura.cancelada:
        motivo = "Fatura cancelada não muda."
    travado = _nfse_valida(f)
    return CobrancaOut(
        tipo="fatura", id=f.id, titulo=f.codigo, editavel=motivo is None, motivo=motivo, tomador_travado=travado,
        motivo_tomador=(f"A NFS-e {f.nfse.numero} já foi emitida para este tomador: valores e tomador não mudam. "
                        "Para trocar, cancele a nota e a fatura e fature de novo.") if travado else None,
        pagadores=_nomes(ctx, [(f.tomador_id, Decimal(100))] if f.tomador_id else []),
        vencimento_modo="data", vencimento_dia=None, vencimento_data=f.data_vencimento,
        vencimento_previsto=f.data_vencimento, forma_pagamento=f.forma_pagamento, observacao=f.observacao,
        contrato_id=c.id if c else None, contrato_titulo=_titulo_contrato(c), contrato=_contrato_out(ctx, c),
        cliente_id=c.tomador_id if c else f.tomador_id, cliente_nome=(c.tomador.nome if c and c.tomador else None),
        pode_contrato=ctx.pode("contratos.editar"), pode_caso=ctx.pode("casos.editar"))


@router.get("/revisoes/{rid}/cobranca", response_model=CobrancaOut)
def ler_cobranca_revisao(rid: int, ctx: Ctx):
    return _out_revisao(ctx, _rev(ctx, rid))


@router.get("/faturas/{fid}/cobranca", response_model=CobrancaOut)
def ler_cobranca_fatura(fid: int, ctx: Ctx):
    return _out_fatura(ctx, _fat(ctx, fid))


def _exigir_propagacao(ctx, dados: CobrancaIn) -> None:
    if dados.aplicar_contrato and not ctx.pode("contratos.editar"):
        raise HTTPException(403, "Seu perfil não pode alterar contratos: salve só nesta fatura.")
    if dados.aplicar_caso and not ctx.pode("casos.editar"):
        raise HTTPException(403, "Seu perfil não pode alterar casos: salve só nesta fatura.")


def _validar(dados: CobrancaIn, enviados: set[str]) -> None:
    try:
        if "vencimento_modo" in enviados:
            cc.validar_vencimento(dados.vencimento_modo, dados.vencimento_dia, fatura=True, data=dados.vencimento_data)
        cc.validar_forma(dados.forma_pagamento)
    except cc.CobrancaInvalida as e:
        raise HTTPException(400, str(e)) from e


def _vencimento_no_contrato(c: Contrato, dados: CobrancaIn, notas: list[str]) -> bool:
    """Leva a regra de vencimento ao contrato. Data fixa vale só para esta fatura."""
    if dados.vencimento_modo is None:  # revisão voltando a seguir o contrato: o contrato fica como está
        return False
    if dados.vencimento_modo == "data":
        notas.append("a data fixa de vencimento vale só para esta fatura (o contrato guarda uma regra)")
        return False
    c.vencimento_modo = None if dados.vencimento_modo in (None, "padrao") else dados.vencimento_modo
    c.vencimento_dia = dados.vencimento_dia if c.vencimento_modo in ("dias", "dia_mes") else None
    return True


@router.put("/revisoes/{rid}/cobranca", response_model=CobrancaSalvaOut)
def alterar_cobranca_revisao(rid: int, dados: CobrancaIn, ctx: Operador):
    r = _rev(ctx, rid)
    if r.status != StatusRevisao.em_revisao:
        raise HTTPException(400, "Esta revisão já foi concluída.")
    _exigir_propagacao(ctx, dados)
    enviados = dados.model_fields_set - {"aplicar_contrato", "aplicar_caso", "tomador_id"}
    _validar(dados, enviados)
    c = r.contrato
    caso = _caso_unico(ctx, r) if dados.aplicar_caso else None
    if dados.aplicar_caso and (not caso or "responsavel_id" not in enviados):
        raise HTTPException(400, "Só o revisor de uma revisão com um caso só vai para o caso.")
    if "responsavel_id" in enviados and dados.responsavel_id:
        _de_tenant(ctx, Usuario, dados.responsavel_id, "Revisor")
    pags = None
    if "pagadores" in enviados:
        try:
            pags = cc.validar_pagadores(ctx.db, ctx.tenant_id, dados.pagadores or [])
        except cc.CobrancaInvalida as e:
            raise HTTPException(400, str(e)) from e

    antes_contrato = _foto(c)
    mudou: list[str] = []
    no_contrato: list[str] = []
    notas: list[str] = []
    if pags is not None:
        mudou.append("pagadores")
        if dados.aplicar_contrato:
            cc.salvar_pagadores(c, pags)
            r.pagadores = None  # segue o contrato
            no_contrato.append("pagadores")
        else:
            r.pagadores = [{"tomador_id": p.tomador_id, "percentual": f"{p.percentual:f}"} for p in pags] or None
    if "responsavel_id" in enviados:
        mudou.append("revisor")
        r.responsavel_id = dados.responsavel_id
        if dados.aplicar_contrato:
            c.revisor_id = dados.responsavel_id
            cc.definir_revisores(c)
            no_contrato.append("revisor")
        if caso:
            antes_caso = caso.revisor_id
            caso.revisor_id = dados.responsavel_id
            ctx.auditar("faturamento.caso.alterar", "fat_caso", caso.id, descricao=f"#{caso.numero} {caso.titulo}: revisor da fatura",
                        antes={"revisor_id": antes_caso}, depois={"revisor_id": caso.revisor_id})
    if "vencimento_modo" in enviados:
        mudou.append("vencimento")
        if dados.aplicar_contrato and _vencimento_no_contrato(c, dados, notas):
            r.vencimento_modo = r.vencimento_dia = r.vencimento_data = None
            no_contrato.append("vencimento")
        else:
            r.vencimento_modo = dados.vencimento_modo
            r.vencimento_dia = dados.vencimento_dia if dados.vencimento_modo in ("dias", "dia_mes") else None
            r.vencimento_data = dados.vencimento_data if dados.vencimento_modo == "data" else None
    if "forma_pagamento" in enviados:
        mudou.append("forma de pagamento")
        if dados.aplicar_contrato:
            c.forma_pagamento = dados.forma_pagamento
            r.forma_pagamento = None
            no_contrato.append("forma de pagamento")
        else:
            r.forma_pagamento = dados.forma_pagamento
    if "observacao" in enviados:
        mudou.append("observação")
        r.observacao = dados.observacao
    if not mudou:
        raise HTTPException(400, "Nada para alterar.")
    ctx.db.flush()
    r.evento("Cobrança alterada: " + ", ".join(mudou) + (f" (também no contrato: {', '.join(no_contrato)})" if no_contrato else "")
             + (" (revisor também no caso)" if caso else ""), ctx.usuario.nome)
    ctx.auditar("faturamento.revisao.alterar_cobranca", "fat_revisao", r.id, descricao=f"Revisão #{r.numero}: {', '.join(mudou)}")
    if no_contrato:
        _auditar_contrato(ctx, c, antes_contrato, "Fluxo de Faturamento, revisão #" + str(r.numero))
    ctx.db.commit()
    ctx.db.refresh(r)
    return CobrancaSalvaOut(mensagem=_mensagem(mudou, no_contrato, caso is not None, notas), cobranca=_out_revisao(ctx, r))


def _auditar_contrato(ctx, c: Contrato, antes: dict, origem: str) -> None:
    depois = _foto(c)
    mudou = [k for k in antes if antes[k] != depois[k]]
    if mudou:
        ctx.auditar("faturamento.contrato.alterar", "fat_contrato", c.id,
                    descricao=f"#{c.numero} {c.nome} ({origem}): {', '.join(_ROTULOS[k] for k in mudou)}",
                    antes={k: _txt(antes[k]) if k != "pagadores" else antes[k] for k in mudou},
                    depois={k: _txt(depois[k]) if k != "pagadores" else depois[k] for k in mudou})


def _mensagem(mudou: list[str], no_contrato: list[str], no_caso: bool, notas: list[str]) -> str:
    msg = "Alterado: " + ", ".join(mudou) + "."
    if no_contrato:
        msg += " Também no contrato: " + ", ".join(no_contrato) + "."
    if no_caso:
        msg += " O revisor também foi gravado no caso."
    if notas:
        msg += " Obs.: " + "; ".join(notas) + "."
    return msg


@router.put("/faturas/{fid}/cobranca", response_model=CobrancaSalvaOut)
def alterar_cobranca_fatura(fid: int, dados: CobrancaIn, ctx: Operador):
    f = _fat(ctx, fid)
    if f.status != StatusFatura.aberta:
        raise HTTPException(400, _out_fatura(ctx, f).motivo or "Esta fatura não pode ser alterada.")
    if dados.aplicar_caso or dados.responsavel_id or dados.pagadores is not None:
        raise HTTPException(400, "Na fatura já gerada mudam o tomador, o vencimento, a forma de pagamento e a observação.")
    _exigir_propagacao(ctx, dados)
    enviados = dados.model_fields_set - {"aplicar_contrato", "aplicar_caso", "pagadores", "responsavel_id"}
    _validar(dados, enviados)
    c = ctx.db.get(Contrato, f.contrato_id) if f.contrato_id else None
    if dados.aplicar_contrato and not c:
        raise HTTPException(400, "Esta fatura não veio de um contrato.")
    antes = {"tomador_id": f.tomador_id, "data_vencimento": f.data_vencimento, "forma_pagamento": f.forma_pagamento,
             "observacao": f.observacao}
    antes_contrato = _foto(c) if c else {}
    mudou: list[str] = []
    no_contrato: list[str] = []
    notas: list[str] = []
    if "tomador_id" in enviados and dados.tomador_id != f.tomador_id:
        if _nfse_valida(f):
            raise HTTPException(400, "A NFS-e desta fatura já foi emitida: o tomador não muda. Cancele a nota antes.")
        if not dados.tomador_id:
            raise HTTPException(400, "Escolha o tomador.")
        _de_tenant(ctx, Tomador, dados.tomador_id, "Tomador")
        velho, f.tomador_id = f.tomador_id, dados.tomador_id
        mudou.append("tomador")
        if dados.aplicar_contrato:
            _trocar_pagador(c, velho, dados.tomador_id)
            no_contrato.append("pagadores")
    if "vencimento_modo" in enviados:
        venc = cc.calcular(f.data_emissao, dados.vencimento_modo, dados.vencimento_dia, dados.vencimento_data, **_padrao(ctx))
        if venc < f.data_emissao:
            raise HTTPException(400, "O vencimento não pode ser antes da emissão.")
        if venc != f.data_vencimento:
            f.data_vencimento = venc
            mudou.append("vencimento")
        if dados.aplicar_contrato and _vencimento_no_contrato(c, dados, notas):
            no_contrato.append("vencimento")
    if "forma_pagamento" in enviados and dados.forma_pagamento != f.forma_pagamento:
        f.forma_pagamento = dados.forma_pagamento
        mudou.append("forma de pagamento")
        if dados.aplicar_contrato:
            c.forma_pagamento = dados.forma_pagamento
            no_contrato.append("forma de pagamento")
    if "observacao" in enviados and dados.observacao != f.observacao:
        f.observacao = dados.observacao
        mudou.append("observação")
    if not mudou and not no_contrato:
        raise HTTPException(400, "Nada para alterar.")
    ctx.db.flush()
    depois = {"tomador_id": f.tomador_id, "data_vencimento": f.data_vencimento, "forma_pagamento": f.forma_pagamento,
              "observacao": f.observacao}
    ctx.auditar("faturamento.fatura.alterar", "fatura", f.id, descricao=f"{f.codigo}: {', '.join(mudou) or 'só o contrato'}",
                antes={k: _txt(v) for k, v in antes.items() if v != depois[k]},
                depois={k: _txt(v) for k, v in depois.items() if v != antes[k]})
    if c and no_contrato:
        _auditar_contrato(ctx, c, antes_contrato, f"Fluxo de Faturamento, {f.codigo}")
    if mudou:  # o PDF da NH/ND sai de novo com os dados novos
        from app.modules.rpa_nfse import fatura as faturas
        from app.modules.rpa_nfse.service import config_nfse

        ctx.db.refresh(f)
        faturas.salvar_pdf(ctx.db, f, config_nfse(ctx.db, ctx.tenant_id))
    ctx.db.commit()
    return CobrancaSalvaOut(mensagem=_mensagem(mudou or ["nada nesta fatura"], no_contrato, False, notas),
                            cobranca=_out_fatura(ctx, f))


def _trocar_pagador(c: Contrato, velho: int | None, novo: int) -> None:
    """No contrato, o pagador desta fatura passa a ser o novo (mesma cota). Sem pagadores cadastrados, o novo paga tudo."""
    atuais = [cc.Pagador(p.tomador_id, p.percentual) for p in c.pagadores]
    if not atuais:
        atuais = [cc.Pagador(novo, Decimal(100))]
    elif any(p.tomador_id == novo for p in atuais):
        return  # já é pagador do contrato
    else:
        for p in atuais:
            if p.tomador_id == velho:
                p.tomador_id = novo
                break
        else:
            return
    cc.salvar_pagadores(c, atuais)

