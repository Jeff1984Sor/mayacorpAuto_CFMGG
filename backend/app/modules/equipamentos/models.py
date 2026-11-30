"""Equipamentos do escritório: inventário, posse (com quem está), fotos e termo de responsabilidade.

A pessoa é sempre o `Usuario` (colaborador = profissional). `posse` em texto guarda o nome que veio da planilha
quando ninguém da equipe casou.
"""

from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import JSON, Boolean, Date, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base, Timestamped, UtcDateTime, agora

CATALOGOS = ("tipo", "categoria", "marca", "status")
PAGO_POR = ("escritorio", "socio", "reembolso", "colaborador")
STATUS_TERMO = ("rascunho", "enviado", "aceito", "recusado")


class EqpCatalogo(Base, Timestamped):
    """Listas editáveis do escritório: tipo, categoria, marca e status do item (uma tabela, uma coluna diz qual)."""

    __tablename__ = "eqp_catalogo"

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenant.id"), index=True)
    catalogo: Mapped[str] = mapped_column(String(12))  # tipo | categoria | marca | status
    nome: Mapped[str] = mapped_column(String(100))
    ativo: Mapped[bool] = mapped_column(Boolean, default=True)

    __table_args__ = (UniqueConstraint("tenant_id", "catalogo", "nome", name="uq_eqp_catalogo_nome"),)


class Equipamento(Base, Timestamped):
    __tablename__ = "eqp_equipamento"

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenant.id"), index=True)
    # identificação
    numero_item: Mapped[str | None] = mapped_column(String(50), index=True)
    nome: Mapped[str] = mapped_column(String(200))
    tipo_id: Mapped[int | None] = mapped_column(ForeignKey("eqp_catalogo.id", ondelete="SET NULL"))
    categoria_id: Mapped[int | None] = mapped_column(ForeignKey("eqp_catalogo.id", ondelete="SET NULL"))
    marca_id: Mapped[int | None] = mapped_column(ForeignKey("eqp_catalogo.id", ondelete="SET NULL"))
    status_id: Mapped[int | None] = mapped_column(ForeignKey("eqp_catalogo.id", ondelete="SET NULL"))
    modelo: Mapped[str | None] = mapped_column(String(100))
    numero_serie: Mapped[str | None] = mapped_column(String(50))  # etiqueta de serviço / S/N
    hostname: Mapped[str | None] = mapped_column(String(100))
    # compra
    data_compra: Mapped[date | None] = mapped_column(Date)
    loja_compra: Mapped[str | None] = mapped_column(String(100))
    valor_pago: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    pago_por: Mapped[str | None] = mapped_column(String(12))  # escritorio | socio | reembolso | colaborador
    # posse e uso
    usuario_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id", ondelete="SET NULL"), index=True)
    posse: Mapped[str | None] = mapped_column(String(120))  # nome do detentor quando não é alguém da equipe
    telefone: Mapped[str | None] = mapped_column(String(20))
    anydesk: Mapped[str | None] = mapped_column(String(50))
    observacao: Mapped[str | None] = mapped_column(Text)  # estado e observações
    # configuração
    sistema_operacional: Mapped[str | None] = mapped_column(String(150))
    processador: Mapped[str | None] = mapped_column(String(150))
    memoria_ram: Mapped[str | None] = mapped_column(String(100))
    espaco_disco: Mapped[str | None] = mapped_column(String(100))
    tela: Mapped[str | None] = mapped_column(String(150))
    garantia_ate: Mapped[date | None] = mapped_column(Date)
    ficha_tecnica: Mapped[str | None] = mapped_column(Text)
    softwares_instalados: Mapped[str | None] = mapped_column(Text)
    ultima_leitura: Mapped[datetime | None] = mapped_column(UtcDateTime())

    tipo: Mapped[EqpCatalogo | None] = relationship(foreign_keys=[tipo_id])
    categoria: Mapped[EqpCatalogo | None] = relationship(foreign_keys=[categoria_id])
    marca: Mapped[EqpCatalogo | None] = relationship(foreign_keys=[marca_id])
    status: Mapped[EqpCatalogo | None] = relationship(foreign_keys=[status_id])
    fotos: Mapped[list["EqpFoto"]] = relationship(
        back_populates="equipamento", cascade="all, delete-orphan", order_by="(EqpFoto.ordem, EqpFoto.id)"
    )


class EqpFoto(Base):
    """Um item pode ter várias fotos (o aparelho, a etiqueta, um dano)."""

    __tablename__ = "eqp_foto"

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenant.id"), index=True)
    equipamento_id: Mapped[int] = mapped_column(ForeignKey("eqp_equipamento.id", ondelete="CASCADE"), index=True)
    caminho: Mapped[str] = mapped_column(String(500))
    legenda: Mapped[str | None] = mapped_column(String(150))
    ordem: Mapped[int] = mapped_column(Integer, default=0)
    enviado_por_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id", ondelete="SET NULL"))
    criado_em: Mapped[datetime] = mapped_column(UtcDateTime(), default=agora)

    equipamento: Mapped[Equipamento] = relationship(back_populates="fotos")


class EqpConfig(Base, Timestamped):
    """Texto do termo (com marcadores entre chaves) e para quem vai o aviso ao financeiro."""

    __tablename__ = "eqp_config"

    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenant.id"), primary_key=True)
    texto_termo: Mapped[str | None] = mapped_column(Text)  # vazio = texto padrão
    emails_financeiro: Mapped[list[str]] = mapped_column(JSON, default=list)


class EqpTermo(Base):
    """Termo de responsabilidade de UMA pessoa pelos equipamentos que estão com ela, numa data.

    Guarda a lista como estava (`itens`) e a impressão digital dela (`assinatura_itens`): quando a lista de hoje
    tem outra impressão, a tela avisa "a lista mudou depois do termo". `token` identifica o termo no link público.
    """

    __tablename__ = "eqp_termo"

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenant.id"), index=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id", ondelete="CASCADE"), index=True)
    status: Mapped[str] = mapped_column(String(10), default="rascunho")  # rascunho | enviado | aceito | recusado
    itens: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    assinatura_itens: Mapped[str] = mapped_column(String(64), default="")
    texto: Mapped[str] = mapped_column(Text, default="")
    token: Mapped[str] = mapped_column(String(32), unique=True)
    criado_por_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id", ondelete="SET NULL"))
    criado_em: Mapped[datetime] = mapped_column(UtcDateTime(), default=agora)
    enviado_em: Mapped[datetime | None] = mapped_column(UtcDateTime())
    enviado_para: Mapped[str | None] = mapped_column(String(255))
    respondido_em: Mapped[datetime | None] = mapped_column(UtcDateTime())  # aceite ou recusa
    aceito_por_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id", ondelete="SET NULL"))
    aceito_nome: Mapped[str | None] = mapped_column(String(150))  # quem respondeu (nome digitado no link)
    aceito_ip: Mapped[str | None] = mapped_column(String(45))
    aceito_via: Mapped[str | None] = mapped_column(String(10))  # link | sistema
    observacao: Mapped[str | None] = mapped_column(Text)  # o que a pessoa escreveu


class EqpEnvio(Base):
    """Histórico do que foi enviado por e-mail (o termo à pessoa, o aviso ao financeiro)."""

    __tablename__ = "eqp_envio"

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenant.id"), index=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id", ondelete="CASCADE"), index=True)
    termo_id: Mapped[int | None] = mapped_column(ForeignKey("eqp_termo.id", ondelete="SET NULL"))
    tipo: Mapped[str] = mapped_column(String(12))  # termo | financeiro
    para: Mapped[str] = mapped_column(String(500))
    assunto: Mapped[str] = mapped_column(String(255))
    sucesso: Mapped[bool] = mapped_column(Boolean, default=True)
    erro: Mapped[str | None] = mapped_column(Text)
    enviado_por_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id", ondelete="SET NULL"))
    enviado_em: Mapped[datetime] = mapped_column(UtcDateTime(), default=agora)
