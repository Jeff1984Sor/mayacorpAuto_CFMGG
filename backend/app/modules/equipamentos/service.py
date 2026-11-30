"""Regras dos equipamentos: catálogos, numeração, fotos, filtros e "completar dados" pela descrição."""

import io
import re
import unicodedata
import uuid
from datetime import date, timedelta
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core import tenancy
from app.core.models import Usuario
from app.modules.equipamentos.models import CATALOGOS, EqpCatalogo, EqpConfig, EqpFoto, Equipamento

EXTENSOES_FOTO = (".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp")
MAX_FOTO = 20 * 1024 * 1024
LADO_MAX = 1600  # a foto é reduzida para no máximo 1600 px no maior lado
DIAS_GARANTIA = 60  # "garantia vencendo" = vence nos próximos 60 dias

ROTULO_PAGO_POR = {"escritorio": "Escritório", "socio": "Sócio", "reembolso": "Reembolso", "colaborador": "Colaborador"}
ROTULO_CATALOGO = {"tipo": "Tipo", "categoria": "Categoria", "marca": "Marca", "status": "Status"}

# valores de partida (o escritório edita em Equipamentos › Configurações)
SEED = {
    "tipo": ["Computador", "Periférico", "Telefonia", "Mobiliário", "Outro"],
    "categoria": ["Notebook", "Desktop", "Monitor", "Teclado", "Mouse", "Headset", "Celular", "Dock station"],
    "marca": ["Dell", "Lenovo", "HP", "Apple", "Logitech", "Samsung", "LG"],
    "status": ["Em uso", "Em estoque", "Em manutenção", "Descartado"],
}


class RegraNegocio(Exception):
    """Mensagem que vai para a tela (400)."""


def normalizar(texto: str | None) -> str:
    s = unicodedata.normalize("NFKD", texto or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+", " ", s).strip()


def so_letras_e_numeros(texto: str | None) -> str:
    return re.sub(r"[^a-z0-9]", "", (texto or "").lower())


# ------------------------------------------------------------------ configuração e catálogos
def config(db: Session, tenant_id: int) -> EqpConfig:
    cfg = db.get(EqpConfig, tenant_id)
    if cfg is None:
        cfg = EqpConfig(tenant_id=tenant_id, emails_financeiro=[])
        db.add(cfg)
        db.flush()
    return cfg


def garantir_catalogos(db: Session, tenant_id: int) -> None:
    """Os valores de partida entram uma vez só (na primeira leitura): o que o escritório apagou não volta."""
    tem = db.scalar(select(func.count()).select_from(EqpCatalogo).where(EqpCatalogo.tenant_id == tenant_id))
    if tem:
        return
    for cat, nomes in SEED.items():
        for nome in nomes:
            db.add(EqpCatalogo(tenant_id=tenant_id, catalogo=cat, nome=nome, ativo=True))
    db.flush()


def catalogo_por_nome(db: Session, tenant_id: int, catalogo: str, nome: str | None, criar: bool = True) -> EqpCatalogo | None:
    """O item do catálogo com esse nome (sem diferenciar acento/maiúscula); cria quando não existe."""
    nome = (nome or "").strip()[:100]
    if not nome or catalogo not in CATALOGOS:
        return None
    alvo = normalizar(nome)
    for c in db.scalars(select(EqpCatalogo).where(EqpCatalogo.tenant_id == tenant_id, EqpCatalogo.catalogo == catalogo)):
        if normalizar(c.nome) == alvo:
            return c
    if not criar:
        return None
    c = EqpCatalogo(tenant_id=tenant_id, catalogo=catalogo, nome=nome, ativo=True)
    db.add(c)
    db.flush()
    return c


def catalogo_em_uso(db: Session, item: EqpCatalogo) -> int:
    col = {"tipo": Equipamento.tipo_id, "categoria": Equipamento.categoria_id, "marca": Equipamento.marca_id,
           "status": Equipamento.status_id}[item.catalogo]
    return db.scalar(select(func.count()).select_from(Equipamento).where(col == item.id)) or 0


# ------------------------------------------------------------------ numeração
def proximo_numero(db: Session, tenant_id: int) -> str:
    """O próximo "TI-0050": continua a numeração que já existe (prefixo e casas do maior número)."""
    maior, prefixo, casas = 0, "TI-", 4
    for numero in db.scalars(select(Equipamento.numero_item).where(Equipamento.tenant_id == tenant_id,
                                                                     Equipamento.numero_item.is_not(None))):
        m = re.match(r"^(.*?)(\d+)\s*$", numero or "")
        if m and int(m.group(2)) >= maior:
            maior, prefixo, casas = int(m.group(2)), m.group(1), len(m.group(2))
    return f"{prefixo}{str(maior + 1).zfill(casas)}"


def numero_repetido(db: Session, tenant_id: int, numero: str | None, ignorar_id: int | None = None) -> bool:
    if not (numero or "").strip():
        return False
    q = select(Equipamento.id).where(Equipamento.tenant_id == tenant_id,
                                     func.lower(Equipamento.numero_item) == numero.strip().lower())
    if ignorar_id:
        q = q.where(Equipamento.id != ignorar_id)
    return db.scalar(q.limit(1)) is not None


# ------------------------------------------------------------------ pessoas
def pessoa(db: Session, tenant_id: int, uid: int) -> Usuario | None:
    u = db.get(Usuario, uid)
    return u if u is not None and u.tenant_id == tenant_id else None


def itens_da_pessoa(db: Session, tenant_id: int, uid: int) -> list[Equipamento]:
    return list(db.scalars(select(Equipamento).where(Equipamento.tenant_id == tenant_id, Equipamento.usuario_id == uid)
                           .order_by(Equipamento.numero_item, Equipamento.nome, Equipamento.id)))


# ------------------------------------------------------------------ garantia
def situacao_garantia(garantia_ate: date | None, hoje: date | None = None) -> str | None:
    """None (sem data) | vencida | vencendo | ok."""
    if garantia_ate is None:
        return None
    hoje = hoje or date.today()
    if garantia_ate < hoje:
        return "vencida"
    if garantia_ate <= hoje + timedelta(days=DIAS_GARANTIA):
        return "vencendo"
    return "ok"


# ------------------------------------------------------------------ fotos
def pasta_fotos(equipamento_id: int) -> Path:
    pasta = tenancy.pasta_base() / "equipamentos" / "fotos" / str(equipamento_id)
    pasta.mkdir(parents=True, exist_ok=True)
    return pasta


def reduzir(conteudo: bytes) -> bytes:
    """A foto em JPEG com no máximo LADO_MAX px, girada conforme o EXIF. Erro = não é imagem."""
    from PIL import Image, ImageOps

    with Image.open(io.BytesIO(conteudo)) as img:
        img = ImageOps.exif_transpose(img)
        img.thumbnail((LADO_MAX, LADO_MAX))
        if img.mode not in ("RGB", "L"):
            img = img.convert("RGB")
        saida = io.BytesIO()
        img.save(saida, "JPEG", quality=82, optimize=True)
        return saida.getvalue()


def gravar_foto(db: Session, eq: Equipamento, nome: str, conteudo: bytes, usuario_id: int | None,
                legenda: str | None = None) -> EqpFoto:
    if not (nome or "").lower().endswith(EXTENSOES_FOTO):
        raise RegraNegocio(f"{nome}: envie imagem JPG, PNG, WEBP, GIF ou BMP.")
    if len(conteudo) > MAX_FOTO:
        raise RegraNegocio(f"{nome}: a foto passa de 20 MB.")
    try:
        jpeg = reduzir(conteudo)
    except Exception as e:  # noqa: BLE001 — arquivo que não abre como imagem
        raise RegraNegocio(f"{nome}: não consegui abrir como imagem.") from e
    destino = pasta_fotos(eq.id) / f"{uuid.uuid4().hex}.jpg"
    destino.write_bytes(jpeg)
    ordem = max((f.ordem for f in eq.fotos), default=-1) + 1
    foto = EqpFoto(tenant_id=eq.tenant_id, equipamento_id=eq.id, caminho=str(destino), ordem=ordem,
                   legenda=(legenda or "").strip()[:150] or None, enviado_por_id=usuario_id)
    db.add(foto)
    eq.fotos.append(foto)
    db.flush()
    return foto


def apagar_arquivo(caminho: str | None) -> None:
    if caminho and Path(caminho).exists():
        try:
            Path(caminho).unlink()
        except OSError:
            pass


# ------------------------------------------------------------------ completar pela descrição
def da_descricao(texto: str | None) -> dict[str, str]:
    """Processador, memória, disco e tela lidos de um texto como
    "Dell Latitude 15 3550 (Core i5-1345U, RAM 16GB, SSD 512GB, tela 15,6")". Só o que estiver escrito."""
    t = " " + (texto or "") + " "
    achado: dict[str, str] = {}
    m = re.search(r"((?:intel\s*(?:®|\(r\))?\s*)?core\s*(?:™|\(tm\))?\s*(?:ultra\s*)?(?:i[3579]|[3579])[\s-]*\d{3,5}[a-z]{0,2}\d?"
                  r"|ryzen\s*[3579]\s*(?:pro\s*)?\d{4}[a-z]{0,2}|celeron\s*\w+|pentium\s*\w+|apple\s*m[1-4](?:\s*(?:pro|max))?)", t, re.I)
    if m:
        cpu = re.sub(r"\s+", " ", re.sub(r"®|™|\(r\)|\(tm\)", "", m.group(1), flags=re.I)).strip()
        if not cpu.lower().startswith(("intel", "ryzen", "amd", "apple", "celeron", "pentium")):
            cpu = "Intel " + cpu
        achado["processador"] = cpu
    m = (re.search(r"(?:ram|mem[oó]ria)\D{0,12}(\d{1,3})\s*gb", t, re.I)
         or re.search(r"\b(\d{1,2})\s*gb\s*(?:de\s*)?(?:ram|ddr\d?|mem[oó]ria)", t, re.I))
    if m:
        achado["memoria_ram"] = f"{m.group(1)} GB"
    m = (re.search(r"(?:ssd|hd|hdd|nvme|armazenamento)\D{0,14}(\d{2,4})\s*(gb|tb)", t, re.I)
         or re.search(r"\b(\d{1,4})\s*(gb|tb)\s*(?:de\s*)?(?:ssd|hd|hdd|nvme|m\.2)", t, re.I))
    if m:
        hd = re.search(r"\bhdd?\b", m.group(0), re.I) and not re.search(r"ssd|nvme|m\.2", m.group(0), re.I)
        achado["espaco_disco"] = f"{'HD' if hd else 'SSD'} {m.group(1)} {m.group(2).upper()}"
    m = (re.search(r"(\d{2}(?:[.,]\d)?)\s*(?:\"|”|''|pol(?:egadas)?\b)", t, re.I)
         or re.search(r"(?:latitude|vostro|inspiron|precision|xps)\s+(1[3-7])\b", t, re.I))
    if m and 10 <= float(m.group(1).replace(",", ".")) <= 55:
        achado["tela"] = m.group(1).replace(".", ",") + " polegadas"
    return achado


ROTULO_CAMPO = {"processador": "processador", "memoria_ram": "memória", "espaco_disco": "disco", "tela": "tela"}


def completar(eq: Equipamento) -> list[str]:
    """Preenche o que estiver VAZIO a partir do que já está escrito no item (nome, modelo, ficha, observações).
    Nada é inventado e o que alguém digitou não é trocado. Devolve o que foi preenchido."""
    texto = " ".join(p for p in (eq.nome, eq.modelo, eq.ficha_tecnica, eq.observacao) if p)
    feito = []
    for campo, valor in da_descricao(texto).items():
        if not (getattr(eq, campo) or "").strip():
            setattr(eq, campo, valor[:150])
            feito.append(ROTULO_CAMPO[campo])
    return feito
