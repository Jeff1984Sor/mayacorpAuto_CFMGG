"""O que férias, benefícios e onboarding usam juntos: a pessoa, a ficha de RH (se existir), a configuração e o e-mail."""

import logging
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.db import Base
from app.core.models import ConfigNotificacao, Usuario
from app.modules.rh_ausencias.models import ConfigAusencias

log = logging.getLogger(__name__)


class RegraRH(ValueError):
    """Regra de negócio violada: a rota devolve 400 com a mensagem."""


def config(db: Session, tenant_id: int) -> ConfigAusencias:
    cfg = db.get(ConfigAusencias, tenant_id)
    if cfg is None:
        cfg = ConfigAusencias(tenant_id=tenant_id, aprovadores_ids=[], emails_avisos=[], dias_alerta_vencimento=60)
        db.add(cfg)
        db.flush()
    return cfg


def usuario(db: Session, tenant_id: int, uid: int | None) -> Usuario | None:
    u = db.get(Usuario, uid) if uid else None
    return u if u and u.tenant_id == tenant_id else None


def nomes(db: Session, ids) -> dict[int, str]:
    ids = {i for i in ids if i}
    if not ids:
        return {}
    return dict(db.execute(select(Usuario.id, Usuario.nome).where(Usuario.id.in_(ids))).all())


def colaboradores(db: Session, tenant_id: int, *, so_ativos: bool = True) -> list[Usuario]:
    q = select(Usuario).where(Usuario.tenant_id == tenant_id, Usuario.equipe_mayacorp.is_(False))
    if so_ativos:
        q = q.where(Usuario.ativo.is_(True))
    return list(db.scalars(q.order_by(Usuario.nome)))


# ------------------------------------------------------------------ ficha de RH (pacote app.modules.rh, opcional)
def _classe_ficha():
    for m in Base.registry.mappers:
        if getattr(m.class_, "__tablename__", None) == "rh_ficha":
            return m.class_
    return None


def ficha(db: Session, uid: int):
    """A ficha complementar do colaborador (gestor, nascimento, demissão...), quando o pacote de RH a tiver."""
    cls = _classe_ficha()
    if cls is None or not hasattr(cls, "usuario_id"):
        return None
    try:
        return db.scalar(select(cls).where(cls.usuario_id == uid))
    except Exception:  # noqa: BLE001 - a ficha é complemento: nunca derruba férias/onboarding
        log.debug("RH: ficha indisponível", exc_info=True)
        return None


def da_ficha(db: Session, uid: int, campo: str):
    f = ficha(db, uid)
    return getattr(f, campo, None) if f is not None else None


def gestor_id(db: Session, uid: int) -> int | None:
    return da_ficha(db, uid, "gestor_id")


def data_demissao(db: Session, uid: int) -> date | None:
    return da_ficha(db, uid, "data_demissao")


def nascimento(db: Session, uid: int) -> date | None:
    return da_ficha(db, uid, "data_nascimento")


# ------------------------------------------------------------------ e-mail (best-effort: nunca derruba a ação)
def link(caminho: str) -> str:
    return f"{settings.frontend_url.rstrip('/')}{caminho}"


def emails_de(db: Session, ids) -> list[str]:
    ids = {i for i in ids if i}
    if not ids:
        return []
    return sorted({e for (e,) in db.execute(select(Usuario.email).where(Usuario.id.in_(ids), Usuario.ativo.is_(True),
                                                         Usuario.equipe_mayacorp.is_(False))) if e})


def avisar(db: Session, tenant_id: int, para: list[str], assunto: str, corpo: str) -> bool:
    from app.core import email as mail

    para = sorted({p.strip() for p in para if p and p.strip()})
    if not para:
        return False
    cfg = db.get(ConfigNotificacao, tenant_id)
    try:
        mail.enviar(para, f"RH: {assunto}", corpo, config=cfg if cfg and cfg.smtp_host else None)
        return True
    except Exception:  # noqa: BLE001
        log.warning("RH: não consegui avisar %s (%s)", para, assunto, exc_info=True)
        return False
