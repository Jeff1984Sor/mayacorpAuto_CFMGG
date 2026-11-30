"""Schemas das rotas de treinamentos (espelhados em frontend/lib/rh_treinamentos.ts)."""

from datetime import date, datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, Field

from app.core.schemas import Schema


class CursoIn(BaseModel):
    titulo: str = Field(min_length=2, max_length=160)
    descricao: str | None = None
    categoria: str | None = Field(None, max_length=80)
    carga_horaria_min: int = Field(60, ge=1, le=100_000)
    ativo: bool = False
    aberto_a_todos: bool = True
    obrigatorio: bool = False
    obrigatorio_cargos: list[int] = []
    prazo_dias: int = Field(0, ge=0, le=3650)
    validade_meses: int = Field(0, ge=0, le=120)
    nota_minima: int = Field(70, ge=0, le=100)
    max_tentativas: int = Field(3, ge=1, le=50)
    questoes_prova: int = Field(10, ge=0, le=500)
    tempo_prova_min: int = Field(0, ge=0, le=600)


class CursoOut(Schema):
    id: int
    titulo: str
    descricao: str | None
    categoria: str | None
    carga_horaria_min: int
    ativo: bool
    aberto_a_todos: bool
    obrigatorio: bool
    obrigatorio_cargos: list[int]
    prazo_dias: int
    validade_meses: int
    nota_minima: int
    max_tentativas: int
    questoes_prova: int
    tempo_prova_min: int
    ordem: int
    criado_em: datetime
    # calculados
    cargos_nomes: list[str] = []
    n_modulos: int = 0
    n_aulas: int = 0
    n_banco: int = 0
    matriculados: int = 0
    aprovados: int = 0
    pendentes: int = 0
    atrasados: int = 0
    reprovados: int = 0


class ModuloIn(BaseModel):
    titulo: str = Field(min_length=1, max_length=160)
    descricao: str | None = None


class AulaIn(BaseModel):
    titulo: str = Field(min_length=1, max_length=160)
    resumo: str | None = None
    duracao_min: int = Field(10, ge=1, le=1000)


class BlocoIn(BaseModel):
    tipo: str = Field(pattern="^(texto|video|arquivo|link|flashcards|checklist|aceite)$")
    titulo: str | None = Field(None, max_length=160)
    config: dict[str, Any] = {}


class BlocoOut(Schema):
    id: int
    aula_id: int
    tipo: str
    titulo: str | None
    config: dict[str, Any]
    arquivo_nome: str | None
    arquivo_mime: str | None
    arquivo_tamanho: int | None
    ordem: int
    interativo: bool


class AlternativaIn(BaseModel):
    texto: str = Field(min_length=1, max_length=400)
    correta: bool = False


class PerguntaIn(BaseModel):
    enunciado: str = Field(min_length=3)
    tipo: str = Field("multipla", pattern="^(multipla|vf)$")
    explicacao: str | None = None
    modulo_id: int | None = None
    ativa: bool = True
    alternativas: list[AlternativaIn]


class AlternativaOut(Schema):
    id: int
    texto: str
    correta: bool


class PerguntaOut(Schema):
    id: int
    aula_id: int | None
    curso_id: int | None
    modulo_id: int | None
    enunciado: str
    tipo: str
    explicacao: str | None
    ativa: bool
    ordem: int
    alternativas: list[AlternativaOut]


class AulaOut(Schema):
    id: int
    modulo_id: int
    titulo: str
    resumo: str | None
    duracao_min: int
    ordem: int
    blocos: list[BlocoOut] = []
    quiz: list[PerguntaOut] = []


class ModuloOut(Schema):
    id: int
    curso_id: int
    titulo: str
    descricao: str | None
    ordem: int
    aulas: list[AulaOut] = []


class ConteudoOut(BaseModel):
    curso: CursoOut
    modulos: list[ModuloOut]
    banco: list[PerguntaOut]


class MoverIn(BaseModel):
    tipo: str = Field(pattern="^(modulo|aula|bloco|pergunta)$")
    id: int
    direcao: int = Field(ge=-1, le=1)


class MatricularIn(BaseModel):
    usuario_ids: list[int] = Field(min_length=1)
    prazo: date | None = None


class MatricularOut(BaseModel):
    criadas: int
    ja_tinham: int


class MatriculaOut(BaseModel):
    id: int
    usuario_id: int
    usuario_nome: str
    usuario_ativo: bool
    acesso_sistema: bool
    cargo: str | None
    curso_id: int
    curso_titulo: str
    origem: str
    status: str
    atrasada: bool
    ciclo: int
    progresso_pct: int
    matriculado_em: datetime
    iniciada_em: datetime | None
    concluida_em: datetime | None
    prazo: date | None
    valido_ate: date | None
    tentativas_usadas: int
    tentativas_total: int
    melhor_nota: Decimal | None
    certificado_id: int | None
    conclusao_manual: str | None
    lembrete_em: datetime | None


class PrazoIn(BaseModel):
    prazo: date | None = None


class LiberarIn(BaseModel):
    motivo: str = Field("", max_length=300)
    quantidade: int = Field(1, ge=1, le=10)


class ConcluirManualIn(BaseModel):
    data: date
    nota: Decimal | None = Field(None, ge=0, le=100)
    observacao: str = Field("", max_length=300)


class TentativaResumo(BaseModel):
    id: int
    ciclo: int
    numero: int
    iniciada_em: datetime
    finalizada_em: datetime | None
    nota: Decimal | None
    aprovado: bool


class CertificadoOut(BaseModel):
    id: int
    codigo: str
    ciclo: int
    curso_id: int
    curso_titulo: str
    concluido_em: date
    emitido_em: datetime
    nota: Decimal | None
    valido_ate: date | None
    carga_horaria_min: int


class LiberacaoOut(BaseModel):
    criado_em: datetime
    quantidade: int
    motivo: str | None
    liberado_por: str | None


class AulaEstado(BaseModel):
    id: int
    titulo: str
    modulo: str
    duracao_min: int
    estado: str  # concluida | disponivel | bloqueada


class MatriculaDetalhe(BaseModel):
    matricula: MatriculaOut
    aulas: list[AulaEstado]
    tentativas: list[TentativaResumo]
    liberacoes: list[LiberacaoOut]
    certificados: list[CertificadoOut]


class QuestaoAcerto(BaseModel):
    pergunta_id: int
    enunciado: str
    modulo: str | None
    respostas: int
    acertos: int
    pct: int


class AcertoOut(BaseModel):
    banco: int
    tentativas: int
    media: Decimal | None
    questoes: list[QuestaoAcerto]


class PessoaOut(BaseModel):
    id: int
    nome: str
    email: str | None
    cargo_id: int | None
    cargo: str | None
    acesso_sistema: bool


class CargoOut(BaseModel):
    id: int
    nome: str


class ConfigIn(BaseModel):
    lembrete_dias: int = Field(7, ge=0, le=365)
    aviso_prazo_dias: int = Field(3, ge=0, le=90)
    avisar_matricula: bool = True
    emails_rh: list[str] = []


class ConfigOut(Schema):
    lembrete_dias: int
    aviso_prazo_dias: int
    avisar_matricula: bool
    emails_rh: list[str]


class ResumoOut(BaseModel):
    indicadores: dict[str, int]
    por_status: dict[str, int]


# ---------------------------------------------------------------- a pessoa fazendo o curso
class MeuCurso(BaseModel):
    curso_id: int
    titulo: str
    descricao: str | None
    categoria: str | None
    carga_horaria_min: int
    obrigatorio: bool
    matricula_id: int | None = None
    origem: str | None = None
    status: str | None = None
    atrasada: bool = False
    progresso_pct: int = 0
    prazo: date | None = None
    valido_ate: date | None = None
    concluida_em: datetime | None = None
    certificado_id: int | None = None
    publicado: bool = True


class MeusOut(BaseModel):
    matriculas: list[MeuCurso]
    disponiveis: list[MeuCurso]
    certificados: list[CertificadoOut]


class ModuloEstado(BaseModel):
    id: int
    titulo: str
    descricao: str | None
    aulas: list[AulaEstado]


class ProvaInfo(BaseModel):
    tem_prova: bool
    situacao: str
    mensagem: str
    questoes: int
    nota_minima: int
    tempo_min: int
    tentativas_usadas: int
    tentativas_total: int
    tentativa_aberta_id: int | None
    melhor_nota: Decimal | None


class MeuCursoDetalhe(BaseModel):
    curso: MeuCurso
    modulos: list[ModuloEstado]
    proxima_aula_id: int | None
    prova: ProvaInfo | None
    tentativas: list[TentativaResumo]
    certificados: list[CertificadoOut]


class AceiteInfo(BaseModel):
    nome: str
    aceito_em: str
    versao: str


class BlocoPlayer(BaseModel):
    id: int
    tipo: str
    titulo: str | None
    config: dict[str, Any]
    arquivo_nome: str | None
    arquivo_mime: str | None
    tem_arquivo: bool
    interativo: bool
    cumprido: bool
    aceite: AceiteInfo | None = None


class QuizPlayer(BaseModel):
    id: int
    enunciado: str
    tipo: str
    alternativas: list[dict[str, Any]]
    respondida: bool = False
    alternativa_id: int | None = None
    correta: bool | None = None
    correta_id: int | None = None
    explicacao: str | None = None


class AulaPlayer(BaseModel):
    id: int
    titulo: str
    resumo: str | None
    duracao_min: int
    modulo: str
    curso_id: int
    curso_titulo: str
    numero: int
    total: int
    concluida: bool
    previa: bool
    anterior_id: int | None
    proxima_id: int | None
    blocos: list[BlocoPlayer]
    quiz: list[QuizPlayer]
    pendencias: list[str]


class AceiteIn(BaseModel):
    nome: str = Field(max_length=150)
    aceito: bool


class ResponderIn(BaseModel):
    alternativa_id: int


class RespostaQuizOut(BaseModel):
    correta: bool
    correta_id: int | None
    explicacao: str | None


class ConcluirAulaOut(BaseModel):
    aprovado: bool
    progresso_pct: int
    proxima_id: int | None


class ProvaOut(BaseModel):
    id: int
    curso_id: int
    curso_titulo: str
    numero: int
    finalizada: bool
    prazo: datetime | None
    segundos_restantes: int | None
    questoes: list[dict[str, Any]]


class ResponderProvaIn(BaseModel):
    idx: int = Field(ge=0)
    alternativa_id: int


class ResultadoOut(BaseModel):
    id: int
    curso_id: int
    curso_titulo: str
    nota: Decimal | None
    aprovado: bool
    nota_minima: int
    acertos: int
    total: int
    erradas: list[dict[str, Any]]
    tentativas_restantes: int
    certificado_id: int | None
