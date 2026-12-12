"""Peças comuns do ponto, do desempenho e do recrutamento: data local, equipe, gestor, e-mail e arquivos de resposta."""

import logging
import unicodedata
from datetime import date, datetime, timedelta, timezone
from urllib.parse import quote

from fastapi import HTTPException, Response
from sqlalchemy import inspect, select, text
from sqlalchemy.orm import Session

from app.core.models import ConfigNotificacao, Identidade, Usuario

log = logging.getLogger(__name__)

# O Brasil não tem horário de verão desde 2019: o horário de Brasília é sempre UTC-3 (não depende do tzdata do Windows)
BRASILIA = timezone(timedelta(hours=-3), "BRT")
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def agora_local() -> datetime:
    return datetime.now(BRASILIA)


def hoje() -> date:
    return agora_local().date()


def equipe(db: Session, tenant_id: int, *, so_ativos: bool = True) -> list[Usuario]:
    """Os colaboradores do escritório (todo funcionário é um Usuario; o usuário de suporte da MayaCorp fica de fora)."""
    q = select(Usuario).where(Usuario.tenant_id == tenant_id, Usuario.equipe_mayacorp.is_(False))
    if so_ativos:
        q = q.where(Usuario.ativo.is_(True))
    return list(db.scalars(q.order_by(Usuario.nome)))


def usuario_do_escritorio(db: Session, tenant_id: int, uid: int | None, *, rotulo: str = "Colaborador") -> Usuario:
    u = db.get(Usuario, uid) if uid else None
    if not u or u.tenant_id != tenant_id:
        raise HTTPException(404, f"{rotulo} não encontrado.")
    return u


def obter(db: Session, tenant_id: int, modelo, oid: int, nome: str):
    obj = db.get(modelo, oid)
    if not obj or obj.tenant_id != tenant_id:
        raise HTTPException(404, f"{nome} não encontrad{'a' if nome.startswith('Categoria') else 'o'}.")
    return obj


# ------------------------------------------------------------------ gestor (ficha do RH núcleo, quando existir)
_tem_gestor: dict[str, bool] = {}


def _ficha_tem_gestor(db: Session) -> bool:
    """A ficha complementar do RH (`rh_ficha`, do pacote `rh`) guarda o gestor. Sem ela, ninguém tem gestor."""
    chave = str(db.get_bind().url)
    if chave not in _tem_gestor:
        try:
            insp = inspect(db.get_bind())
            _tem_gestor[chave] = insp.has_table("rh_ficha") and {"usuario_id", "gestor_id"} <= {
                c["name"] for c in insp.get_columns("rh_ficha")}
        except Exception:  # noqa: BLE001 — sem a ficha, sem gestor
            _tem_gestor[chave] = False
    return _tem_gestor[chave]


def gestor_de(db: Session, usuario_id: int) -> int | None:
    if not _ficha_tem_gestor(db):
        return None
    return db.execute(text("SELECT gestor_id FROM rh_ficha WHERE usuario_id = :u"), {"u": usuario_id}).scalar()


def equipe_de(db: Session, gestor_id: int) -> set[int]:
    """Quem tem este usuário como gestor direto."""
    if not _ficha_tem_gestor(db):
        return set()
    return {r[0] for r in db.execute(text("SELECT usuario_id FROM rh_ficha WHERE gestor_id = :g"), {"g": gestor_id})}


# ------------------------------------------------------------------ e-mail e arquivos
def nome_escritorio(db: Session, tenant_id: int) -> str:
    ident = db.get(Identidade, tenant_id)
    return ident.nome_exibicao if ident else "Escritório"


def avisar(db: Session, tenant_id: int, para: list[str | None], assunto: str, corpo: str) -> bool:
    """Aviso por e-mail que nunca derruba a ação (sem SMTP o e-mail vai para a pasta outbox)."""
    emails = [e for e in dict.fromkeys(para) if e]
    if not emails:
        return False
    try:
        from app.core import email

        email.enviar(emails, assunto, corpo, config=db.get(ConfigNotificacao, tenant_id))
        return True
    except Exception:  # noqa: BLE001
        log.warning("RH: não consegui enviar o aviso '%s' para %s", assunto, emails, exc_info=True)
        return False


def arquivo(conteudo: bytes, nome: str, tipo: str = XLSX, *, inline: bool = False) -> Response:
    ascii_ = unicodedata.normalize("NFKD", nome).encode("ascii", "ignore").decode()
    modo = "inline" if inline else "attachment"
    return Response(conteudo, media_type=tipo, headers={
        "Content-Disposition": f"{modo}; filename=\"{ascii_}\"; filename*=UTF-8''{quote(nome)}"})


def hhmm(minutos: int, *, sinal: bool = False) -> str:
    neg = minutos < 0
    m = abs(int(minutos))
    txt = f"{m // 60:02d}:{m % 60:02d}"
    if sinal:
        return ("-" if neg else "+") + txt
    return ("-" if neg else "") + txt
