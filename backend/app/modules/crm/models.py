"""Comercial (CRM). Ideias e regras do Flicsales, no padrão do MayaJus.

- O prospect é o próprio cadastro do cliente (`Tomador`) com `eh_prospect` ligado: mesmos dados, mesmo formulário.
- Oportunidade: N por prospect ou cliente. Anda pelas etapas do funil; "ganha" e "perdida" são resultados, não etapas
  (perdida exige motivo). Nada é excluído: só encerrado (e reaberto, se for o caso).
- Probabilidade é parâmetro da etapa (não previsão). Forecast ponderado = Σ valor estimado × probabilidade da etapa.
- Indicadores são calculados na leitura (service.indicadores), com a fórmula visível na tela.
"""

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import Boolean, Date, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint, false, true
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, Timestamped, UtcDateTime, agora

Dinheiro = Numeric(14, 2)

ORIGENS = {"indicacao": "Indicação", "site": "Site", "evento": "Evento", "linkedin": "LinkedIn",
           "redes_sociais": "Redes sociais", "cliente": "Cliente atual", "outro": "Outro"}
SITUACOES = ("aberta", "ganha", "perdida")
TIPOS_ATIVIDADE = {"ligacao": "Ligação", "reuniao": "Reunião", "email": "E-mail", "whatsapp": "WhatsApp",
                   "tarefa": "Tarefa", "nota": "Nota"}
FORMAS_COBRANCA = {"fixo": "Valor fixo", "mensal": "Mensal (partido)", "hora": "Por hora", "exito": "Êxito",
                   "misto": "Fixo + êxito"}
STATUS_PROPOSTA = ("rascunho", "enviada", "aceita", "recusada")


class CrmEtapa(Base, Timestamped):
    """Etapa do funil (Configurações › Comercial): nome, ordem, probabilidade (%) e cor. Pelo menos 2 ativas."""

    __tablename__ = "crm_etapa"

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenant.id"), index=True)
    nome: Mapped[str] = mapped_column(String(80))
    ordem: Mapped[int] = mapped_column(Integer, default=0)
    probabilidade: Mapped[int] = mapped_column(Integer, default=0)  # 0–100, parâmetro
    cor: Mapped[str | None] = mapped_column(String(7))
    ativo: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())


class CrmMotivoPerda(Base, Timestamped):
    __tablename__ = "crm_motivo_perda"

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenant.id"), index=True)
    nome: Mapped[str] = mapped_column(String(100))
    ordem: Mapped[int] = mapped_column(Integer, default=0)
    ativo: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())


class CrmOportunidade(Base, Timestamped):
    """Negócio em andamento com um prospect ou cliente (ex.: um caso novo). Datas próprias (aberta_em, fechada_em)
    são a base dos indicadores por período."""

    __tablename__ = "crm_oportunidade"

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenant.id"), index=True)
    tomador_id: Mapped[int] = mapped_column(ForeignKey("tomador.id", ondelete="CASCADE"), index=True)
    titulo: Mapped[str] = mapped_column(String(200))
    descricao: Mapped[str | None] = mapped_column(Text)
    valor_estimado: Mapped[Decimal] = mapped_column(Dinheiro, default=Decimal("0"), server_default="0")
    area_id: Mapped[int | None] = mapped_column(ForeignKey("fat_area.id", ondelete="SET NULL"))
    tipo_servico: Mapped[str | None] = mapped_column(String(100))
    etapa_id: Mapped[int | None] = mapped_column(ForeignKey("crm_etapa.id"), index=True)
    situacao: Mapped[str] = mapped_column(String(10), default="aberta", server_default="aberta", index=True)
    previsao_fechamento: Mapped[date | None] = mapped_column(Date)
    responsavel_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id"), index=True)
    origem: Mapped[str | None] = mapped_column(String(20))
    # próxima ação: vira uma Tarefa do responsável (aparece na agenda de Tarefas dele, etiqueta "Comercial")
    proxima_acao: Mapped[str | None] = mapped_column(String(300))
    proxima_acao_data: Mapped[date | None] = mapped_column(Date)
    tarefa_id: Mapped[int | None] = mapped_column(ForeignKey("fat_tarefa.id", ondelete="SET NULL"))
    aberta_em: Mapped[date] = mapped_column(Date, default=date.today)
    entrou_etapa_em: Mapped[date | None] = mapped_column(Date)
    ultima_movimentacao: Mapped[date | None] = mapped_column(Date)  # base de "parada há X dias"
    fechada_em: Mapped[date | None] = mapped_column(Date)  # ganha ou perdida
    valor_fechado: Mapped[Decimal | None] = mapped_column(Dinheiro)
    motivo_perda_id: Mapped[int | None] = mapped_column(ForeignKey("crm_motivo_perda.id"))
    perda_observacao: Mapped[str | None] = mapped_column(Text)
    # ao ganhar, o caso (e o contrato) criados a partir dela, se o usuário quiser
    contrato_id: Mapped[int | None] = mapped_column(ForeignKey("fat_contrato.id", ondelete="SET NULL"))
    caso_id: Mapped[int | None] = mapped_column(ForeignKey("fat_caso.id", ondelete="SET NULL"))
    criado_por_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id"))


class CrmAtividade(Base, Timestamped):
    """Follow-up: ligação, reunião, e-mail, WhatsApp, tarefa ou nota, do prospect (e opcionalmente da oportunidade)."""

    __tablename__ = "crm_atividade"

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenant.id"), index=True)
    tomador_id: Mapped[int] = mapped_column(ForeignKey("tomador.id", ondelete="CASCADE"), index=True)
    oportunidade_id: Mapped[int | None] = mapped_column(ForeignKey("crm_oportunidade.id", ondelete="CASCADE"), index=True)
    tipo: Mapped[str] = mapped_column(String(10))
    assunto: Mapped[str] = mapped_column(String(200))
    descricao: Mapped[str | None] = mapped_column(Text)
    data: Mapped[date] = mapped_column(Date, index=True)
    hora_inicio: Mapped[str | None] = mapped_column(String(5))  # HH:MM
    hora_fim: Mapped[str | None] = mapped_column(String(5))
    responsavel_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id"), index=True)
    feita: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    feita_em: Mapped[datetime | None] = mapped_column(UtcDateTime())
    resultado: Mapped[str | None] = mapped_column(Text)
    criado_por_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id"))


class CrmProposta(Base, Timestamped):
    """Proposta de honorários gerada a partir da oportunidade (PDF com a identidade do escritório).

    "Aceita" não fecha a oportunidade sozinha: quem decide é o usuário (ganhar)."""

    __tablename__ = "crm_proposta"

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenant.id"), index=True)
    numero: Mapped[int] = mapped_column(Integer)
    oportunidade_id: Mapped[int] = mapped_column(ForeignKey("crm_oportunidade.id", ondelete="CASCADE"), index=True)
    titulo: Mapped[str] = mapped_column(String(200))
    escopo: Mapped[str] = mapped_column(Text)
    forma_cobranca: Mapped[str] = mapped_column(String(10), default="fixo")
    valor: Mapped[Decimal] = mapped_column(Dinheiro, default=Decimal("0"), server_default="0")
    valor_hora: Mapped[Decimal | None] = mapped_column(Dinheiro)
    horas_estimadas: Mapped[Decimal | None] = mapped_column(Numeric(8, 1))
    percentual_exito: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    parcelas: Mapped[int | None] = mapped_column(Integer)  # mensal: nº de meses
    condicoes: Mapped[str | None] = mapped_column(Text)
    validade: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(10), default="rascunho", server_default="rascunho")
    enviada_em: Mapped[datetime | None] = mapped_column(UtcDateTime())
    enviada_para: Mapped[str | None] = mapped_column(String(500))
    respondida_em: Mapped[date | None] = mapped_column(Date)
    criado_por_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id"))

    __table_args__ = (UniqueConstraint("tenant_id", "numero", name="uq_crm_proposta_numero"),)


class CrmEvento(Base):
    """Linha do tempo do prospect/oportunidade (criada, etapa, ganha, perdida, reaberta, convertido, proposta...).
    Só acrescenta."""

    __tablename__ = "crm_evento"

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenant.id"), index=True)
    tomador_id: Mapped[int] = mapped_column(ForeignKey("tomador.id", ondelete="CASCADE"), index=True)
    oportunidade_id: Mapped[int | None] = mapped_column(ForeignKey("crm_oportunidade.id", ondelete="CASCADE"), index=True)
    quando: Mapped[datetime] = mapped_column(UtcDateTime(), default=agora)
    tipo: Mapped[str] = mapped_column(String(20))
    texto: Mapped[str] = mapped_column(Text)
    usuario_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id"))
