"""De onde veio cada registro trazido de outro sistema (é o que torna a importação repetível sem duplicar nada)."""

from typing import Any

from sqlalchemy import JSON, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, Timestamped


class MigReferencia(Base, Timestamped):
    """Um registro da base (cliente, contrato, caso, fatura, nota, despesa...) e a chave que ele tinha na origem.

    Só o que está aqui "é da migração": número igual em uso por um registro que não está nesta tabela nunca é
    sobrescrito. `dados` guarda o que precisa ser lembrado na rodada seguinte (ex.: data estimada, CNPJ provisório)."""

    __tablename__ = "mig_referencia"

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenant.id"), index=True)
    entidade: Mapped[str] = mapped_column(String(20))
    chave: Mapped[str] = mapped_column(String(160))
    registro_id: Mapped[int] = mapped_column(Integer)
    dados: Mapped[dict[str, Any] | None] = mapped_column(JSON)

    __table_args__ = (UniqueConstraint("tenant_id", "entidade", "chave", name="uq_mig_referencia"),)
