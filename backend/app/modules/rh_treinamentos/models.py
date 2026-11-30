"""Treinamentos (cursos internos): conteúdo, matrículas, progresso, prova, certificado.

Conteúdo: Curso > Módulo > Aula > Bloco (texto, vídeo, arquivo, link, flashcards, checklist, aceite de termo) e as
perguntas (quiz de fixação da aula ou banco da prova final do curso). A pessoa é sempre o `usuario` do sistema.

Regras que valem em todo o pacote (detalhe em `service.py`):
- uma matrícula por pessoa × curso (UNIQUE); quando o curso vence (validade), a mesma matrícula abre um novo ciclo
  e o certificado do ciclo anterior continua guardado;
- as aulas abrem em sequência e só contam como feitas com o quiz respondido e os termos aceitos;
- a prova sorteia as questões e guarda o retrato delas na tentativa (editar o banco depois não muda nota de ninguém);
- curso sem banco de questões é aprovado ao concluir a última aula.
"""

from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import JSON, Boolean, Date, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base, Timestamped, UtcDateTime

TIPOS_BLOCO = ("texto", "video", "arquivo", "link", "flashcards", "checklist", "aceite")
BLOCOS_INTERATIVOS = {"aceite"}  # só contam como feitos depois da ação conferida no servidor
TIPOS_PERGUNTA = ("multipla", "vf")
ORIGENS = ("obrigatorio", "atribuido", "voluntario")
STATUS = ("nao_iniciado", "em_andamento", "aprovado", "reprovado", "vencido")
STATUS_ABERTOS = ("nao_iniciado", "em_andamento", "reprovado", "vencido")


class TrnConfig(Base, Timestamped):
    """Uma linha por escritório (criada na primeira leitura)."""

    __tablename__ = "trn_config"

    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenant.id"), primary_key=True)
    lembrete_dias: Mapped[int] = mapped_column(Integer, default=7)  # 0 = não lembra
    aviso_prazo_dias: Mapped[int] = mapped_column(Integer, default=3)  # avisa N dias antes do prazo; 0 = não avisa
    avisar_matricula: Mapped[bool] = mapped_column(Boolean, default=True)  # e-mail de boas-vindas ao matricular
    emails_rh: Mapped[list[str]] = mapped_column(JSON, default=list)  # quem recebe aprovação / tentativas esgotadas


class TrnCurso(Base, Timestamped):
    __tablename__ = "trn_curso"

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenant.id"), index=True)
    titulo: Mapped[str] = mapped_column(String(160))
    descricao: Mapped[str | None] = mapped_column(Text)
    categoria: Mapped[str | None] = mapped_column(String(80))
    carga_horaria_min: Mapped[int] = mapped_column(Integer, default=60)
    ativo: Mapped[bool] = mapped_column(Boolean, default=False)  # publicado: aparece e pode ser feito
    aberto_a_todos: Mapped[bool] = mapped_column(Boolean, default=True)  # qualquer um pode se matricular sozinho
    obrigatorio: Mapped[bool] = mapped_column(Boolean, default=False)
    obrigatorio_cargos: Mapped[list[int]] = mapped_column(JSON, default=list)  # vazio = todos
    prazo_dias: Mapped[int] = mapped_column(Integer, default=0)  # dias para concluir depois da matrícula; 0 = sem prazo
    validade_meses: Mapped[int] = mapped_column(Integer, default=0)  # 0 = não vence
    nota_minima: Mapped[int] = mapped_column(Integer, default=70)  # %
    max_tentativas: Mapped[int] = mapped_column(Integer, default=3)
    questoes_prova: Mapped[int] = mapped_column(Integer, default=10)  # sorteadas do banco; 0 = todas
    tempo_prova_min: Mapped[int] = mapped_column(Integer, default=0)  # 0 = sem cronômetro
    ordem: Mapped[int] = mapped_column(Integer, default=0)
    criado_por_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id", ondelete="SET NULL"))

    modulos: Mapped[list["TrnModulo"]] = relationship(
        back_populates="curso", cascade="all, delete-orphan", order_by="(TrnModulo.ordem, TrnModulo.id)")


class TrnModulo(Base, Timestamped):
    __tablename__ = "trn_modulo"

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenant.id"), index=True)
    curso_id: Mapped[int] = mapped_column(ForeignKey("trn_curso.id", ondelete="CASCADE"), index=True)
    titulo: Mapped[str] = mapped_column(String(160))
    descricao: Mapped[str | None] = mapped_column(Text)
    ordem: Mapped[int] = mapped_column(Integer, default=0)

    curso: Mapped[TrnCurso] = relationship(back_populates="modulos")
    aulas: Mapped[list["TrnAula"]] = relationship(
        back_populates="modulo", cascade="all, delete-orphan", order_by="(TrnAula.ordem, TrnAula.id)")


class TrnAula(Base, Timestamped):
    __tablename__ = "trn_aula"

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenant.id"), index=True)
    modulo_id: Mapped[int] = mapped_column(ForeignKey("trn_modulo.id", ondelete="CASCADE"), index=True)
    titulo: Mapped[str] = mapped_column(String(160))
    resumo: Mapped[str | None] = mapped_column(Text)
    duracao_min: Mapped[int] = mapped_column(Integer, default=10)
    ordem: Mapped[int] = mapped_column(Integer, default=0)

    modulo: Mapped[TrnModulo] = relationship(back_populates="aulas")
    blocos: Mapped[list["TrnBloco"]] = relationship(
        back_populates="aula", cascade="all, delete-orphan", order_by="(TrnBloco.ordem, TrnBloco.id)")


class TrnBloco(Base, Timestamped):
    """Um pedaço da aula. `config` depende do tipo:

    texto {texto} · video {url} (ou arquivo enviado) · arquivo (só o arquivo) · link {url, rotulo}
    flashcards {cartoes: [{frente, verso}]} · checklist {itens: [str]} · aceite {texto, versao}
    """

    __tablename__ = "trn_bloco"

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenant.id"), index=True)
    aula_id: Mapped[int] = mapped_column(ForeignKey("trn_aula.id", ondelete="CASCADE"), index=True)
    tipo: Mapped[str] = mapped_column(String(20))
    titulo: Mapped[str | None] = mapped_column(String(160))
    config: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    arquivo_path: Mapped[str | None] = mapped_column(String(500))  # na pasta do escritório
    arquivo_nome: Mapped[str | None] = mapped_column(String(255))
    arquivo_mime: Mapped[str | None] = mapped_column(String(120))
    arquivo_tamanho: Mapped[int | None] = mapped_column(Integer)
    ordem: Mapped[int] = mapped_column(Integer, default=0)

    aula: Mapped[TrnAula] = relationship(back_populates="blocos")

    @property
    def interativo(self) -> bool:
        return self.tipo in BLOCOS_INTERATIVOS


class TrnPergunta(Base, Timestamped):
    """Quiz de fixação de uma aula (`aula_id`) OU banco da prova final do curso (`curso_id`): exatamente um dos dois."""

    __tablename__ = "trn_pergunta"

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenant.id"), index=True)
    aula_id: Mapped[int | None] = mapped_column(ForeignKey("trn_aula.id", ondelete="CASCADE"), index=True)
    curso_id: Mapped[int | None] = mapped_column(ForeignKey("trn_curso.id", ondelete="CASCADE"), index=True)
    modulo_id: Mapped[int | None] = mapped_column(ForeignKey("trn_modulo.id", ondelete="SET NULL"))  # banco: sorteio proporcional
    enunciado: Mapped[str] = mapped_column(Text)
    tipo: Mapped[str] = mapped_column(String(10), default="multipla")
    explicacao: Mapped[str | None] = mapped_column(Text)
    ativa: Mapped[bool] = mapped_column(Boolean, default=True)
    ordem: Mapped[int] = mapped_column(Integer, default=0)

    alternativas: Mapped[list["TrnAlternativa"]] = relationship(
        back_populates="pergunta", cascade="all, delete-orphan", order_by="(TrnAlternativa.ordem, TrnAlternativa.id)")


class TrnAlternativa(Base):
    __tablename__ = "trn_alternativa"

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenant.id"), index=True)
    pergunta_id: Mapped[int] = mapped_column(ForeignKey("trn_pergunta.id", ondelete="CASCADE"), index=True)
    texto: Mapped[str] = mapped_column(String(400))
    correta: Mapped[bool] = mapped_column(Boolean, default=False)
    ordem: Mapped[int] = mapped_column(Integer, default=0)

    pergunta: Mapped[TrnPergunta] = relationship(back_populates="alternativas")


# ---------------------------------------------------------------- progresso
class TrnMatricula(Base, Timestamped):
    __tablename__ = "trn_matricula"

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenant.id"), index=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id", ondelete="CASCADE"), index=True)
    curso_id: Mapped[int] = mapped_column(ForeignKey("trn_curso.id"), index=True)
    origem: Mapped[str] = mapped_column(String(12), default="voluntario")
    status: Mapped[str] = mapped_column(String(14), default="nao_iniciado", index=True)
    ciclo: Mapped[int] = mapped_column(Integer, default=1)  # sobe quando o curso vence e precisa ser refeito
    matriculado_em: Mapped[datetime] = mapped_column(UtcDateTime())
    matriculado_por_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id", ondelete="SET NULL"))
    iniciada_em: Mapped[datetime | None] = mapped_column(UtcDateTime())
    concluida_em: Mapped[datetime | None] = mapped_column(UtcDateTime())
    prazo: Mapped[date | None] = mapped_column(Date)
    valido_ate: Mapped[date | None] = mapped_column(Date)
    progresso_pct: Mapped[int] = mapped_column(Integer, default=0)
    tentativas_extras: Mapped[int] = mapped_column(Integer, default=0)
    conclusao_manual: Mapped[str | None] = mapped_column(String(300))  # concluído pelo RH (ex.: turma presencial)
    avisada_em: Mapped[datetime | None] = mapped_column(UtcDateTime())  # e-mail de boas-vindas
    lembrete_em: Mapped[datetime | None] = mapped_column(UtcDateTime())

    curso: Mapped[TrnCurso] = relationship()

    __table_args__ = (UniqueConstraint("usuario_id", "curso_id", name="uq_trn_matricula_usuario_curso"),)

    @property
    def aberta(self) -> bool:
        return self.status in STATUS_ABERTOS


class TrnProgressoAula(Base):
    __tablename__ = "trn_progresso_aula"

    id: Mapped[int] = mapped_column(primary_key=True)
    matricula_id: Mapped[int] = mapped_column(ForeignKey("trn_matricula.id", ondelete="CASCADE"), index=True)
    aula_id: Mapped[int] = mapped_column(ForeignKey("trn_aula.id", ondelete="CASCADE"), index=True)
    concluida: Mapped[bool] = mapped_column(Boolean, default=False)
    concluida_em: Mapped[datetime | None] = mapped_column(UtcDateTime())

    __table_args__ = (UniqueConstraint("matricula_id", "aula_id", name="uq_trn_progresso_aula_matricula_aula"),)


class TrnProgressoBloco(Base):
    __tablename__ = "trn_progresso_bloco"

    id: Mapped[int] = mapped_column(primary_key=True)
    matricula_id: Mapped[int] = mapped_column(ForeignKey("trn_matricula.id", ondelete="CASCADE"), index=True)
    bloco_id: Mapped[int] = mapped_column(ForeignKey("trn_bloco.id", ondelete="CASCADE"), index=True)
    resultado: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    cumprido: Mapped[bool] = mapped_column(Boolean, default=False)
    cumprido_em: Mapped[datetime | None] = mapped_column(UtcDateTime())

    __table_args__ = (UniqueConstraint("matricula_id", "bloco_id", name="uq_trn_progresso_bloco_matricula_bloco"),)


class TrnRespostaQuiz(Base):
    """Quiz de fixação: não vale nota, mas precisa ser respondido para concluir a aula."""

    __tablename__ = "trn_resposta_quiz"

    id: Mapped[int] = mapped_column(primary_key=True)
    matricula_id: Mapped[int] = mapped_column(ForeignKey("trn_matricula.id", ondelete="CASCADE"), index=True)
    pergunta_id: Mapped[int] = mapped_column(ForeignKey("trn_pergunta.id", ondelete="CASCADE"), index=True)
    alternativa_id: Mapped[int | None] = mapped_column(ForeignKey("trn_alternativa.id", ondelete="SET NULL"))
    correta: Mapped[bool] = mapped_column(Boolean, default=False)
    acertou_de_primeira: Mapped[bool] = mapped_column(Boolean, default=False)
    tentativas: Mapped[int] = mapped_column(Integer, default=1)
    respondida_em: Mapped[datetime | None] = mapped_column(UtcDateTime())

    __table_args__ = (UniqueConstraint("matricula_id", "pergunta_id", name="uq_trn_resposta_quiz_matricula_pergunta"),)


class TrnTentativa(Base):
    """Uma tentativa da prova final. `questoes` é o retrato do sorteio (com a correta): a correção usa só ele."""

    __tablename__ = "trn_tentativa"

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenant.id"), index=True)
    matricula_id: Mapped[int] = mapped_column(ForeignKey("trn_matricula.id", ondelete="CASCADE"), index=True)
    ciclo: Mapped[int] = mapped_column(Integer, default=1)
    numero: Mapped[int] = mapped_column(Integer)
    iniciada_em: Mapped[datetime] = mapped_column(UtcDateTime())
    finalizada_em: Mapped[datetime | None] = mapped_column(UtcDateTime())
    nota: Mapped[Decimal | None] = mapped_column(Numeric(5, 1))
    aprovado: Mapped[bool] = mapped_column(Boolean, default=False)
    questoes: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    respostas: Mapped[dict[str, int]] = mapped_column(JSON, default=dict)  # índice da questão -> id da alternativa

    __table_args__ = (UniqueConstraint("matricula_id", "ciclo", "numero", name="uq_trn_tentativa_matricula_ciclo_numero"),)


class TrnLiberacao(Base):
    """Registro de quando o RH deu tentativa extra a quem esgotou as da prova."""

    __tablename__ = "trn_liberacao"

    id: Mapped[int] = mapped_column(primary_key=True)
    matricula_id: Mapped[int] = mapped_column(ForeignKey("trn_matricula.id", ondelete="CASCADE"), index=True)
    quantidade: Mapped[int] = mapped_column(Integer, default=1)
    motivo: Mapped[str | None] = mapped_column(String(300))
    liberado_por_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id", ondelete="SET NULL"))
    criado_em: Mapped[datetime] = mapped_column(UtcDateTime())


class TrnCertificado(Base):
    __tablename__ = "trn_certificado"

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenant.id"), index=True)
    matricula_id: Mapped[int] = mapped_column(ForeignKey("trn_matricula.id", ondelete="CASCADE"), index=True)
    ciclo: Mapped[int] = mapped_column(Integer, default=1)
    codigo: Mapped[str] = mapped_column(String(12), unique=True)
    emitido_em: Mapped[datetime] = mapped_column(UtcDateTime())
    concluido_em: Mapped[date] = mapped_column(Date)
    nota: Mapped[Decimal | None] = mapped_column(Numeric(5, 1))
    pdf_path: Mapped[str | None] = mapped_column(String(500))

    matricula: Mapped[TrnMatricula] = relationship()

    __table_args__ = (UniqueConstraint("matricula_id", "ciclo", name="uq_trn_certificado_matricula_ciclo"),)


class TrnAceite(Base):
    """Assinatura de um termo (bloco "aceite"): quem, quando, de onde, qual versão e o hash do texto."""

    __tablename__ = "trn_aceite"

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenant.id"), index=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id", ondelete="CASCADE"), index=True)
    bloco_id: Mapped[int | None] = mapped_column(ForeignKey("trn_bloco.id", ondelete="SET NULL"))
    curso_id: Mapped[int] = mapped_column(ForeignKey("trn_curso.id", ondelete="CASCADE"), index=True)
    versao: Mapped[str] = mapped_column(String(20))
    texto_hash: Mapped[str] = mapped_column(String(64))
    nome_assinado: Mapped[str] = mapped_column(String(150))
    ip: Mapped[str | None] = mapped_column(String(64))
    aceito_em: Mapped[datetime] = mapped_column(UtcDateTime())

    __table_args__ = (UniqueConstraint("usuario_id", "bloco_id", "versao", name="uq_trn_aceite_usuario_bloco_versao"),)
