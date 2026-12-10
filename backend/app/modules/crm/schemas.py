"""Entrada e saída do Comercial (espelhadas em frontend/lib/crm.ts)."""

from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, Field

from app.core.schemas import Schema
from app.modules.rpa_nfse.schemas import TomadorIn, TomadorOut

ORIGEM = "^(indicacao|site|evento|linkedin|redes_sociais|cliente|outro)$"


# ------------------------------------------------------------------------------------------------ config
class EtapaIn(BaseModel):
    id: int | None = None
    nome: str = Field(min_length=2, max_length=80)
    probabilidade: int = Field(ge=0, le=100)
    cor: str | None = Field(default=None, pattern="^#[0-9A-Fa-f]{6}$")
    ativo: bool = True


class EtapaOut(Schema):
    id: int
    nome: str
    ordem: int
    probabilidade: int
    cor: str | None
    ativo: bool


class MotivoIn(BaseModel):
    id: int | None = None
    nome: str = Field(min_length=2, max_length=100)
    ativo: bool = True


class MotivoOut(Schema):
    id: int
    nome: str
    ordem: int
    ativo: bool


class ConfigOut(BaseModel):
    etapas: list[EtapaOut]
    motivos: list[MotivoOut]
    origens: dict[str, str]
    tipos_atividade: dict[str, str]
    formas_cobranca: dict[str, str]
    dias_parada: int


# ------------------------------------------------------------------------------------------------ prospects
class ProspectIn(TomadorIn):
    """O mesmo cadastro do cliente (Cadastros › Clientes) mais os dados comerciais."""

    prospect_origem: str | None = Field(default=None, pattern=ORIGEM)
    prospect_responsavel_id: int | None = None
    prospect_segmento: str | None = Field(default=None, max_length=100)


class ProspectOut(TomadorOut):
    prospect_origem: str | None = None
    prospect_responsavel_id: int | None = None
    prospect_responsavel_nome: str | None = None
    prospect_segmento: str | None = None
    prospect_desde: date | None = None
    convertido_por_nome: str | None = None


class ProspectResumo(BaseModel):
    """Linha da lista e cartão do kanban (tudo calculado na leitura)."""

    id: int
    nome: str
    tipo: str
    cpf_cnpj: str | None
    email: str | None
    telefone: str | None
    cidade: str | None
    uf: str | None
    eh_prospect: bool
    ativo: bool
    origem: str | None
    segmento: str | None
    responsavel_id: int | None
    responsavel_nome: str | None
    prospect_desde: date | None
    convertido_em: date | None
    estagio: str  # sem_oportunidade | etapa:<id> | perdido | convertido
    oportunidade_principal_id: int | None
    oportunidades_abertas: int
    oportunidades_total: int
    valor_aberto: Decimal
    ponderado: Decimal
    proxima_acao: str | None
    proxima_acao_data: date | None
    atrasada: bool
    dias_parado: int | None


class ConverterIn(BaseModel):
    data: date | None = None  # vazio = hoje


# ------------------------------------------------------------------------------------------------ oportunidades
class OportunidadeIn(BaseModel):
    tomador_id: int
    titulo: str = Field(min_length=2, max_length=200)
    descricao: str | None = None
    valor_estimado: Decimal = Field(default=Decimal("0"), ge=0, max_digits=14, decimal_places=2)
    area_id: int | None = None
    tipo_servico: str | None = Field(default=None, max_length=100)
    etapa_id: int | None = None  # vazio = a primeira do funil
    previsao_fechamento: date | None = None
    responsavel_id: int | None = None
    origem: str | None = Field(default=None, pattern=ORIGEM)
    proxima_acao: str | None = Field(default=None, max_length=300)
    proxima_acao_data: date | None = None
    aberta_em: date | None = None  # vazio = hoje


class OportunidadeOut(Schema):
    id: int
    tomador_id: int
    tomador_nome: str = ""
    eh_prospect: bool = False
    titulo: str
    descricao: str | None
    valor_estimado: Decimal
    area_id: int | None
    area_nome: str | None = None
    tipo_servico: str | None
    etapa_id: int | None
    etapa_nome: str | None = None
    etapa_cor: str | None = None
    probabilidade: int = 0
    ponderado: Decimal = Decimal("0")
    situacao: str
    previsao_fechamento: date | None
    responsavel_id: int | None
    responsavel_nome: str | None = None
    origem: str | None
    proxima_acao: str | None
    proxima_acao_data: date | None
    proxima_acao_feita: bool = False
    tarefa_id: int | None
    aberta_em: date
    entrou_etapa_em: date | None
    ultima_movimentacao: date | None
    dias_parada: int | None = None
    fechada_em: date | None
    valor_fechado: Decimal | None
    motivo_perda_id: int | None
    motivo_perda_nome: str | None = None
    perda_observacao: str | None
    contrato_id: int | None
    caso_id: int | None
    propostas: int = 0


class MoverIn(BaseModel):
    etapa_id: int


class GanharIn(BaseModel):
    valor_fechado: Decimal | None = Field(default=None, ge=0, max_digits=14, decimal_places=2)
    data: date | None = None
    converter: bool = False  # prospect: converter em cliente agora


class PerderIn(BaseModel):
    motivo_id: int | None = None
    observacao: str | None = None
    data: date | None = None


class CriarCasoIn(BaseModel):
    """Depois de ganhar: abre o caso (e o contrato, com a figura do contrato) já com o título e a área. Não cobra nada."""

    contrato_id: int | None = None  # contrato existente do cliente; vazio = cria um (ou usa o único, sem contrato)
    nome_contrato: str | None = Field(default=None, max_length=200)
    tipo_caso: str = Field(default="consultivo", pattern="^(contencioso|consultivo|administrativo)$")


# ------------------------------------------------------------------------------------------------ atividades
class AtividadeIn(BaseModel):
    tomador_id: int
    oportunidade_id: int | None = None
    tipo: str = Field(pattern="^(ligacao|reuniao|email|whatsapp|tarefa|nota)$")
    assunto: str = Field(min_length=2, max_length=200)
    descricao: str | None = None
    data: date
    hora_inicio: str | None = Field(default=None, pattern=r"^\d{2}:\d{2}$")
    hora_fim: str | None = Field(default=None, pattern=r"^\d{2}:\d{2}$")
    responsavel_id: int | None = None
    feita: bool = False
    resultado: str | None = None


class AtividadeOut(Schema):
    id: int
    tomador_id: int
    tomador_nome: str = ""
    eh_prospect: bool = False
    oportunidade_id: int | None
    oportunidade_titulo: str | None = None
    tipo: str
    assunto: str
    descricao: str | None
    data: date
    hora_inicio: str | None
    hora_fim: str | None
    responsavel_id: int | None
    responsavel_nome: str | None = None
    feita: bool
    feita_em: datetime | None
    resultado: str | None
    atrasada: bool = False


class ConcluirIn(BaseModel):
    resultado: str | None = None


class EventoOut(BaseModel):
    quando: datetime
    tipo: str
    texto: str
    usuario_nome: str | None
    oportunidade_id: int | None
    oportunidade_titulo: str | None = None


# ------------------------------------------------------------------------------------------------ propostas
class PropostaIn(BaseModel):
    titulo: str = Field(min_length=2, max_length=200)
    escopo: str = Field(min_length=2)
    forma_cobranca: str = Field(default="fixo", pattern="^(fixo|mensal|hora|exito|misto)$")
    valor: Decimal = Field(default=Decimal("0"), ge=0, max_digits=14, decimal_places=2)
    valor_hora: Decimal | None = Field(default=None, ge=0, max_digits=14, decimal_places=2)
    horas_estimadas: Decimal | None = Field(default=None, ge=0, max_digits=8, decimal_places=1)
    percentual_exito: Decimal | None = Field(default=None, ge=0, le=100, max_digits=5, decimal_places=2)
    parcelas: int | None = Field(default=None, ge=1, le=120)
    condicoes: str | None = None
    validade: date | None = None


class PropostaOut(Schema):
    id: int
    numero: int
    oportunidade_id: int
    titulo: str
    escopo: str
    forma_cobranca: str
    valor: Decimal
    valor_hora: Decimal | None
    horas_estimadas: Decimal | None
    percentual_exito: Decimal | None
    parcelas: int | None
    condicoes: str | None
    validade: date | None
    status: str
    enviada_em: datetime | None
    enviada_para: str | None
    respondida_em: date | None
    criado_em: datetime


class StatusPropostaIn(BaseModel):
    status: str = Field(pattern="^(rascunho|enviada|aceita|recusada)$")


class EnviarPropostaIn(BaseModel):
    para: list[str] = Field(min_length=1)
    assunto: str | None = None
    mensagem: str | None = None
