"""Configurações › Modelo de Notas: CRUD dos modelos do PDF da NH/ND, padrão por tipo e prévia (modelos_nota.py).

Ler é livre para quem está logado (o formulário do cliente escolhe o modelo); gravar exige cfg_faturamento.editar e
a prévia, cfg_faturamento.ver (core/permissoes.py).
"""

import re

from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select

from app.core.deps import Ctx
from app.core.schemas import Mensagem, Schema
from app.modules.faturamento import modelos_nota as mn
from app.modules.faturamento.models import ModeloNota

router = APIRouter(prefix="/faturamento/modelos-nota", tags=["Faturamento · Modelos de nota"])


class Instrucao(BaseModel):
    titulo: str = Field(default="", max_length=150)
    texto: str = Field(default="", max_length=2000)


class ModeloNotaIn(BaseModel):
    nome: str = Field(min_length=1, max_length=100)
    tipo: str = Field(pattern="^(honorarios|despesas)$")
    ativo: bool = True
    idioma: str = Field(default="pt", pattern="^(pt|en)$")
    titulo: str = Field(min_length=1, max_length=150)
    subtitulo: str | None = Field(default=None, max_length=200)
    observacao: str | None = Field(default=None, max_length=3000)
    texto_final: str | None = Field(default=None, max_length=3000)
    instrucoes_pagamento: str | None = Field(default=None, max_length=2000)
    instrucoes: list[Instrucao] = Field(default_factory=list, max_length=20)
    mostrar_instrucoes: bool = True
    rodape: str | None = Field(default=None, max_length=600)
    cor_destaque: str | None = None
    mostrar_logo: bool = True
    mostrar_emitente: bool = True
    mostrar_endereco_cliente: bool = True
    mostrar_contrato: bool = True
    mostrar_casos: bool = True
    mostrar_rps: bool = True
    mostrar_campos_cliente: bool = True
    mostrar_total_horas: bool = True
    mostrar_tributos: bool = True
    mostrar_pagamento: bool = True
    mostrar_pix: bool = True
    itens_modo: str = Field(default="detalhado", pattern="^(detalhado|total)$")
    agrupamento: str = Field(default="nenhum", pattern="^(nenhum|contrato_caso|contrato_caso_profissional)$")
    col_data: bool = True
    col_integrante: bool = True
    col_categoria: bool = True
    col_valor_hora: bool = True
    col_horas: bool = True
    col_valor: bool = True
    col_descricao: bool = True

    @field_validator("cor_destaque")
    @classmethod
    def _cor(cls, v: str | None) -> str | None:
        v = (v or "").strip()
        if not v:
            return None
        if not re.fullmatch(r"#[0-9a-fA-F]{6}", v):
            raise ValueError("Cor no formato #RRGGBB.")
        return v.upper()

    @field_validator("subtitulo", "observacao", "texto_final", "instrucoes_pagamento", "rodape")
    @classmethod
    def _vazio(cls, v: str | None) -> str | None:
        return v.strip() or None if v else None


class ModeloNotaOut(Schema):
    id: int
    nome: str
    tipo: str
    sistema: bool
    padrao: bool
    ativo: bool
    idioma: str
    titulo: str
    subtitulo: str | None
    observacao: str | None
    texto_final: str | None
    instrucoes_pagamento: str | None
    instrucoes: list[Instrucao] | None
    mostrar_instrucoes: bool
    rodape: str | None
    cor_destaque: str | None
    mostrar_logo: bool
    mostrar_emitente: bool
    mostrar_endereco_cliente: bool
    mostrar_contrato: bool
    mostrar_casos: bool
    mostrar_rps: bool
    mostrar_campos_cliente: bool
    mostrar_total_horas: bool
    mostrar_tributos: bool
    mostrar_pagamento: bool
    mostrar_pix: bool
    itens_modo: str
    agrupamento: str
    col_data: bool
    col_integrante: bool
    col_categoria: bool
    col_valor_hora: bool
    col_horas: bool
    col_valor: bool
    col_descricao: bool
    clientes: int = 0  # quantos clientes escolheram este modelo


def _garantir(ctx) -> None:
    if mn.garantir_modelos(ctx.db, ctx.tenant_id) or ctx.db.dirty:
        ctx.db.commit()


def _modelo(ctx, mid: int) -> ModeloNota:
    m = ctx.db.get(ModeloNota, mid)
    if not m or m.tenant_id != ctx.tenant_id:
        raise HTTPException(404, "Modelo de nota não encontrado.")
    return m


def _out(ctx, m: ModeloNota, usos: dict[int, int] | None = None) -> ModeloNotaOut:
    n = (usos or {}).get(m.id, 0) if usos is not None else mn.em_uso(ctx.db, m.id)
    return ModeloNotaOut.model_validate(m).model_copy(update={"clientes": n})


def _nome_livre(ctx, nome: str, exceto: int | None = None) -> None:
    q = select(ModeloNota.id).where(ModeloNota.tenant_id == ctx.tenant_id,
                                    func.lower(ModeloNota.nome) == nome.strip().lower())
    if exceto:
        q = q.where(ModeloNota.id != exceto)
    if ctx.db.scalar(q.limit(1)):
        raise HTTPException(409, "Já existe um modelo de nota com este nome.")


def _aplicar(m: ModeloNota, dados: ModeloNotaIn) -> None:
    for k, v in dados.model_dump(exclude={"tipo", "instrucoes"}).items():
        setattr(m, k, v.strip() if isinstance(v, str) and k in ("nome", "titulo") else v)
    m.instrucoes = [i.model_dump() for i in dados.instrucoes if i.titulo.strip() or i.texto.strip()]


def _validar(dados: ModeloNotaIn) -> None:
    if dados.itens_modo == "detalhado" and not any(
            getattr(dados, c) for c in ("col_data", "col_integrante", "col_categoria", "col_valor_hora", "col_horas",
                                        "col_valor", "col_descricao")):
        raise HTTPException(400, "Escolha ao menos uma coluna para os itens.")


@router.get("", response_model=list[ModeloNotaOut])
def listar(ctx: Ctx, tipo: str | None = None, ativos: bool | None = None):
    """Modelos do escritório (os dois padrões nascem aqui, na primeira leitura): padrão primeiro, depois por nome."""
    _garantir(ctx)
    q = select(ModeloNota).where(ModeloNota.tenant_id == ctx.tenant_id)
    if tipo:
        q = q.where(ModeloNota.tipo == tipo)
    if ativos is not None:
        q = q.where(ModeloNota.ativo == ativos)
    usos = mn.usos(ctx.db, ctx.tenant_id)
    modelos = ctx.db.scalars(q.order_by(ModeloNota.tipo.desc(), ModeloNota.padrao.desc(), ModeloNota.nome)).all()
    return [_out(ctx, m, usos) for m in modelos]


@router.get("/{mid}", response_model=ModeloNotaOut)
def ler(mid: int, ctx: Ctx):
    return _out(ctx, _modelo(ctx, mid))


@router.post("", response_model=ModeloNotaOut, status_code=201)
def criar(dados: ModeloNotaIn, ctx: Ctx):
    _garantir(ctx)
    _validar(dados)
    _nome_livre(ctx, dados.nome)
    m = ModeloNota(tenant_id=ctx.tenant_id, tipo=dados.tipo, sistema=False, padrao=False)
    _aplicar(m, dados)
    ctx.db.add(m)
    ctx.db.flush()
    ctx.auditar("faturamento.modelo_nota.criar", "fat_modelo_nota", m.id, descricao=f"{mn.TIPOS[m.tipo]}: {m.nome}")
    ctx.db.commit()
    return _out(ctx, m)


@router.put("/{mid}", response_model=ModeloNotaOut)
def alterar(mid: int, dados: ModeloNotaIn, ctx: Ctx):
    m = _modelo(ctx, mid)
    if dados.tipo != m.tipo:
        raise HTTPException(400, "O tipo do modelo (NH ou ND) não muda. Duplique e crie um do outro tipo.")
    if m.padrao and not dados.ativo:
        raise HTTPException(400, "Este é o modelo padrão: defina outro como padrão antes de desativá-lo.")
    _validar(dados)
    _nome_livre(ctx, dados.nome, exceto=m.id)
    antes = ModeloNotaOut.model_validate(m).model_dump(exclude={"clientes"})
    _aplicar(m, dados)
    depois = ModeloNotaOut.model_validate(m).model_dump(exclude={"clientes"})
    mudou = {k: depois[k] for k in depois if depois[k] != antes[k]}
    ctx.auditar("faturamento.modelo_nota.alterar", "fat_modelo_nota", m.id, descricao=f"{mn.TIPOS[m.tipo]}: {m.nome}",
                antes={k: antes[k] for k in mudou}, depois=mudou)
    ctx.db.commit()
    return _out(ctx, m)


@router.post("/{mid}/duplicar", response_model=ModeloNotaOut, status_code=201)
def duplicar(mid: int, ctx: Ctx):
    m = _modelo(ctx, mid)
    nomes = {n.lower() for n in ctx.db.scalars(select(ModeloNota.nome).where(ModeloNota.tenant_id == ctx.tenant_id))}
    nome, k = f"Cópia de {m.nome}"[:100], 2
    while nome.lower() in nomes:
        nome, k = f"Cópia {k} de {m.nome}"[:100], k + 1
    dados = ModeloNotaIn.model_validate({**ModeloNotaOut.model_validate(m).model_dump(), "nome": nome, "ativo": True,
                                         "instrucoes": m.instrucoes or []})
    novo = ModeloNota(tenant_id=ctx.tenant_id, tipo=m.tipo, sistema=False, padrao=False)
    _aplicar(novo, dados)
    ctx.db.add(novo)
    ctx.db.flush()
    ctx.auditar("faturamento.modelo_nota.criar", "fat_modelo_nota", novo.id,
                descricao=f"{mn.TIPOS[novo.tipo]}: {novo.nome} (cópia de {m.nome})")
    ctx.db.commit()
    return _out(ctx, novo)


@router.post("/{mid}/padrao", response_model=ModeloNotaOut)
def definir_padrao(mid: int, ctx: Ctx):
    """Passa a ser o padrão do tipo (vale para todo cliente sem modelo próprio)."""
    m = _modelo(ctx, mid)
    if not m.padrao:
        anterior = mn.padrao_do_tipo(ctx.db, ctx.tenant_id, m.tipo)
        for outro in ctx.db.scalars(select(ModeloNota).where(ModeloNota.tenant_id == ctx.tenant_id,
                                                             ModeloNota.tipo == m.tipo, ModeloNota.padrao)):
            outro.padrao = False
        m.padrao, m.ativo = True, True
        ctx.auditar("faturamento.modelo_nota.padrao", "fat_modelo_nota", m.id,
                    descricao=f"Padrão da {mn.TIPOS[m.tipo]}: {m.nome}",
                    antes={"padrao": anterior.nome if anterior else None}, depois={"padrao": m.nome})
        ctx.db.commit()
    return _out(ctx, m)


@router.delete("/{mid}", response_model=Mensagem)
def excluir(mid: int, ctx: Ctx):
    m = _modelo(ctx, mid)
    if m.sistema:
        raise HTTPException(400, "Os modelos padrão do sistema não são excluídos (dá para editar ou desativar).")
    if m.padrao:
        raise HTTPException(400, "Este é o modelo padrão: defina outro como padrão antes de excluí-lo.")
    n = mn.em_uso(ctx.db, m.id)
    if n:
        raise HTTPException(409, f"Este modelo é usado por {n} cliente(s). Troque o modelo desses clientes "
                                 "(no cadastro do cliente) ou desative o modelo.")
    ctx.auditar("faturamento.modelo_nota.excluir", "fat_modelo_nota", m.id, descricao=f"{mn.TIPOS[m.tipo]}: {m.nome}")
    ctx.db.delete(m)
    ctx.db.commit()
    return Mensagem(mensagem="Modelo excluído.")


# ------------------------------------------------------------------------------------------------- prévia
def _pdf_da_previa(ctx, modelo: ModeloNota) -> Response:
    """PDF de exemplo com o modelo: a fatura mais recente do tipo (ou uma fictícia em memória). Nada é gravado."""
    from app.core.models import Identidade
    from app.modules.rpa_nfse import fatura as faturas
    from app.modules.rpa_nfse.service import config_nfse

    try:
        with ctx.db.no_autoflush:
            fat = mn.fatura_para_previa(ctx.db, ctx.tenant_id, modelo.tipo)
            conteudo = faturas.gerar_pdf(fat, ctx.db.get(Identidade, ctx.tenant_id), config_nfse(ctx.db, ctx.tenant_id),
                                         modelo=modelo)
    finally:
        ctx.db.rollback()  # garantia: a prévia nunca grava
    return Response(conteudo, media_type="application/pdf",
                    headers={"Content-Disposition": 'inline; filename="previa-modelo-nota.pdf"'})


@router.get("/{mid}/previa.pdf")
def previa(mid: int, ctx: Ctx):
    return _pdf_da_previa(ctx, _modelo(ctx, mid))


@router.post("/previa")
def previa_do_formulario(dados: ModeloNotaIn, ctx: Ctx):
    """Prévia do que está no formulário, antes de salvar."""
    _validar(dados)
    m = ModeloNota(tipo=dados.tipo)  # em memória: nunca entra na sessão
    _aplicar(m, dados)
    return _pdf_da_previa(ctx, m)
