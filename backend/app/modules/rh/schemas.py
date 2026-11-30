"""Schemas da API do RH núcleo (espelhados em frontend/lib/rh.ts)."""

from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, EmailStr, Field, field_validator

from app.core.schemas import Schema
from app.modules.rh.models import ESTADOS_CIVIS, RECORRENCIAS, SEXOS, TIPOS_CONTRATO


def _digitos(v):
    return "".join(c for c in v or "" if c.isdigit()) or None


def _vazio_none(v):
    return v.strip() or None if isinstance(v, str) else v


def _opcao(validas):
    def _v(v):
        v = _vazio_none(v)
        if v is not None and v not in validas:
            raise ValueError(f"Valor inválido. Use: {', '.join(validas)}.")
        return v

    return _v


USUARIO_CAMPOS = ("nome", "email", "cpf", "oab", "telefone", "cargo_id", "data_admissao", "cep", "logradouro", "numero_endereco",
                  "complemento", "bairro", "cidade", "uf")
FICHA_CAMPOS = ("sexo", "nacionalidade", "profissao", "rg", "rg_orgao", "data_nascimento", "estado_civil", "departamento",
                "tipo_contrato", "data_demissao", "salario", "jornada", "gestor_id", "pix", "banco", "agencia", "conta",
                "alergias", "reside_sozinho", "observacao", "nome_documentos", "cargo_documentos", "endereco_documentos")


class ContatoEmergenciaIn(BaseModel):
    nome: str = Field(min_length=1, max_length=150)
    parentesco: str | None = Field(None, max_length=60)
    telefone: str | None = Field(None, max_length=40)


class ContatoEmergenciaOut(Schema):
    id: int
    nome: str
    parentesco: str | None
    telefone: str | None
    ordem: int


class ColaboradorIn(BaseModel):
    """Criação (nome e e-mail obrigatórios) e alteração parcial (PATCH: só o que vier)."""

    # cadastro (Usuario)
    nome: str | None = Field(None, min_length=2, max_length=150)
    email: EmailStr | None = None
    cpf: str | None = None
    oab: str | None = Field(None, max_length=20)
    telefone: str | None = Field(None, max_length=20)
    cargo_id: int | None = None
    data_admissao: date | None = None
    cep: str | None = None
    logradouro: str | None = Field(None, max_length=150)
    numero_endereco: str | None = Field(None, max_length=10)
    complemento: str | None = Field(None, max_length=60)
    bairro: str | None = Field(None, max_length=80)
    cidade: str | None = Field(None, max_length=80)
    uf: str | None = Field(None, max_length=2)
    # ficha de RH
    sexo: str | None = None
    nacionalidade: str | None = Field(None, max_length=60)
    profissao: str | None = Field(None, max_length=120)
    rg: str | None = Field(None, max_length=20)
    rg_orgao: str | None = Field(None, max_length=20)
    data_nascimento: date | None = None
    estado_civil: str | None = None
    departamento: str | None = Field(None, max_length=120)
    tipo_contrato: str | None = None
    data_demissao: date | None = None
    salario: Decimal | None = Field(None, ge=0, max_digits=14, decimal_places=2)
    jornada: str | None = Field(None, max_length=80)
    gestor_id: int | None = None
    pix: str | None = Field(None, max_length=140)
    banco: str | None = Field(None, max_length=140)
    agencia: str | None = Field(None, max_length=20)
    conta: str | None = Field(None, max_length=30)
    alergias: str | None = None
    reside_sozinho: str | None = None
    observacao: str | None = None
    nome_documentos: str | None = Field(None, max_length=200)
    cargo_documentos: str | None = Field(None, max_length=160)
    endereco_documentos: str | None = Field(None, max_length=300)
    contatos: list[ContatoEmergenciaIn] | None = None

    _cpf = field_validator("cpf")(_digitos)
    _cep = field_validator("cep")(_digitos)
    _sexo = field_validator("sexo")(_opcao(list(SEXOS)))
    _ec = field_validator("estado_civil")(_opcao(list(ESTADOS_CIVIS)))
    _tc = field_validator("tipo_contrato")(_opcao(list(TIPOS_CONTRATO)))
    _rs = field_validator("reside_sozinho")(_opcao(["sim", "nao"]))
    _txt = field_validator("nacionalidade", "profissao", "rg", "rg_orgao", "departamento", "jornada", "pix", "banco", "agencia",
                           "conta", "alergias", "observacao", "nome_documentos", "cargo_documentos", "endereco_documentos",
                           "oab", "telefone", "logradouro", "numero_endereco", "complemento", "bairro", "cidade", "uf")(_vazio_none)


class ColaboradorResumo(Schema):
    id: int
    nome: str
    email: str
    foto_url: str | None = None
    ativo: bool
    acesso_sistema: bool
    telefone: str | None = None
    cargo_id: int | None = None
    cargo_nome: str | None = None
    departamento: str | None = None
    tipo_contrato: str | None = None
    gestor_id: int | None = None
    gestor_nome: str | None = None
    data_admissao: date | None = None
    data_demissao: date | None = None
    data_nascimento: date | None = None


class ColaboradorOut(ColaboradorResumo):
    cpf: str | None = None
    oab: str | None = None
    cep: str | None = None
    logradouro: str | None = None
    numero_endereco: str | None = None
    complemento: str | None = None
    bairro: str | None = None
    cidade: str | None = None
    uf: str | None = None
    sexo: str | None = None
    nacionalidade: str | None = None
    profissao: str | None = None
    rg: str | None = None
    rg_orgao: str | None = None
    estado_civil: str | None = None
    jornada: str | None = None
    pix: str | None = None
    banco: str | None = None
    agencia: str | None = None
    conta: str | None = None
    alergias: str | None = None
    reside_sozinho: str | None = None
    observacao: str | None = None
    nome_documentos: str | None = None
    cargo_documentos: str | None = None
    endereco_documentos: str | None = None
    contatos: list[ContatoEmergenciaOut] = []
    equipe: list[ColaboradorResumo] = []  # quem reporta a esta pessoa
    # remuneração: só com rh_remuneracao.ver
    salario: Decimal | None = None
    salario_atual: Decimal | None = None
    custo_mensal: Decimal | None = None
    ve_remuneracao: bool = False
    pode_alterar_email: bool = True  # quem tem acesso ao sistema: só o administrador troca o e-mail (é o login)


class DesligarIn(BaseModel):
    data_demissao: date
    encerrar_pagamentos: bool = True  # inativa os itens e tira do Financeiro as contas em aberto que vencem depois


class PastaIn(BaseModel):
    nome: str = Field(min_length=1, max_length=120)


class PastaOut(Schema):
    id: int
    nome: str
    qtd: int = 0


class DocumentoOut(Schema):
    id: int
    usuario_id: int
    pasta_id: int | None
    tipo: str | None
    descricao: str | None
    data: date | None
    nome: str
    tamanho: int
    mime: str | None
    enviado_por: str | None = None
    criado_em: datetime


class DocumentoPatch(BaseModel):
    pasta_id: int | None = None
    tipo: str | None = Field(None, max_length=120)
    descricao: str | None = Field(None, max_length=200)
    data: date | None = None


class DocumentosOut(BaseModel):
    pastas: list[PastaOut]
    documentos: list[DocumentoOut]


# ---------------------------------------------------------------- remuneração
class RateioIn(BaseModel):
    categoria_id: int
    subcategoria_id: int | None = None
    valor: Decimal = Field(gt=0, max_digits=14, decimal_places=2)


class ItemPagamentoIn(BaseModel):
    descricao: str = Field(min_length=1, max_length=200)
    data_vencimento: date
    recorrencia: str = "mensal"
    indeterminada: bool = True
    repeticoes: int = Field(12, ge=1, le=240)
    rateio: list[RateioIn] = Field(min_length=1)

    @field_validator("recorrencia")
    @classmethod
    def _rec(cls, v):
        if v not in RECORRENCIAS:
            raise ValueError(f"Recorrência inválida. Use: {', '.join(RECORRENCIAS)}.")
        return v


class RateioOut(BaseModel):
    categoria_id: int
    categoria: str | None = None
    subcategoria_id: int | None = None
    subcategoria: str | None = None
    valor: Decimal


class ItemPagamentoOut(Schema):
    id: int
    usuario_id: int
    descricao: str
    valor: Decimal
    data_vencimento: date
    recorrencia: str
    indeterminada: bool
    repeticoes: int
    ativo: bool
    rateio: list[RateioOut] = []
    custo_mensal: Decimal = Decimal(0)
    contas_abertas: int = 0
    contas_pagas: int = 0
    proximo_vencimento: date | None = None


class RemuneracaoOut(BaseModel):
    itens: list[ItemPagamentoOut]
    custo_mensal: Decimal
    salario_atual: Decimal | None
    salario_ficha: Decimal | None


class PagamentoRealizadoOut(BaseModel):
    conta_id: int
    descricao: str
    vencimento: date
    pago_em: date
    valor: Decimal
    categoria: str | None = None


class PagamentosRealizadosOut(BaseModel):
    anos: list[int]
    ano: int | None
    total: Decimal
    pagamentos: list[PagamentoRealizadoOut]


# ---------------------------------------------------------------- recibos
class ReciboOut(Schema):
    id: int
    usuario_id: int
    competencia: date
    descricao: str
    valor: Decimal
    modelo_id: int | None
    tem_pdf: bool = False
    tem_assinado: bool = False
    assinado_nome: str | None = None
    enviado: bool
    data_envio: date | None
    criado_em: datetime


class GerarReciboIn(BaseModel):
    competencia: date
    modelo_id: int | None = None


class GerarTodosIn(GerarReciboIn):
    usuario_ids: list[int] | None = None  # vazio = todo ativo com verba no mês


class EnviadoIn(BaseModel):
    enviado: bool = True
    data_envio: date | None = None


class ModeloReciboIn(BaseModel):
    nome: str = Field(min_length=1, max_length=120)
    titulo: str = Field("RECIBO DE PAGAMENTO", min_length=1, max_length=200)
    corpo: str = Field(min_length=1)
    incluir_tabela: bool = True
    padrao: bool = False
    ativo: bool = True


class ModeloReciboOut(Schema):
    id: int
    nome: str
    titulo: str
    corpo: str
    incluir_tabela: bool
    padrao: bool
    ativo: bool


# ---------------------------------------------------------------- e-mails
class ModeloEmailIn(BaseModel):
    nome: str = Field(min_length=1, max_length=120)
    assunto: str = Field(min_length=1, max_length=255)
    corpo: str = Field(min_length=1)
    anexar_recibo: bool = False
    ativo: bool = True


class ModeloEmailOut(Schema):
    id: int
    nome: str
    assunto: str
    corpo: str
    anexar_recibo: bool
    ativo: bool


class MarcadorOut(BaseModel):
    marcador: str
    descricao: str
    grupo: str


class EmailIn(BaseModel):
    modelo_id: int | None = None
    assunto: str = Field(min_length=1, max_length=255)
    corpo: str = Field(min_length=1)
    competencia: date
    anexar_recibo: bool = False


class PreviaIn(BaseModel):
    modelo_id: int | None = None
    assunto: str | None = None
    corpo: str | None = None
    competencia: date


class PreviaOut(BaseModel):
    assunto: str
    html: str
    texto: str
    destinatario: str | None
    copia: list[str]
    total: Decimal
    qtd_verbas: int


class EmailEnviadoOut(Schema):
    id: int
    destinatario: str
    copia: list[str]
    assunto: str
    corpo: str
    competencia: date | None
    sucesso: bool
    erro: str | None
    automatico: bool
    enviado_por: str | None = None
    modelo: str | None = None
    criado_em: datetime


class AgendamentoIn(BaseModel):
    ativo: bool
    dia: int = Field(ge=1, le=28)
    hora: int = Field(ge=0, le=23)
    modelo_id: int | None = None
    copia: list[EmailStr] = []


class AgendamentoOut(BaseModel):
    ativo: bool
    dia: int
    hora: int
    modelo_id: int | None
    copia: list[str]
    ultima_competencia: date | None
    proxima_competencia: date


class ConfigRHIn(BaseModel):
    aviso_aniversario: bool = False
    aviso_tempo_casa: bool = False
    aviso_mensagem: str | None = None
    departamentos: list[str] = []
    cidade_documentos: str | None = Field(None, max_length=80)


class ConfigRHOut(ConfigRHIn):
    pass


# ---------------------------------------------------------------- Meu RH
class EmergenciaIn(BaseModel):
    contatos: list[ContatoEmergenciaIn] = []
    alergias: str | None = None
    reside_sozinho: str | None = None

    _rs = field_validator("reside_sozinho")(_opcao(["sim", "nao"]))
