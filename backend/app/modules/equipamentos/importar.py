"""Importa a planilha de ativos (.xlsx): uma linha por item.

O cabeçalho é achado pelo texto (não pela posição): "Nº do Item", "Tipo do Item", "Categoria", "Marca", "Modelo",
"Data da compra", "Local/Loja da compra", "Valor pago", "Pago por", "Telefone", "Status do item", "Posse".
A coluna "Posse" casa com alguém da equipe pelo nome completo ou, se for único, pelo primeiro nome; quem não casa
fica no texto de posse. Repetível: item com o mesmo "Nº do Item" é atualizado, não duplicado.
Mesma função para a prévia e para gravar (`gravar=False` não grava nada).
"""

import io
import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.models import Usuario
from app.modules.equipamentos import service
from app.modules.equipamentos.models import Equipamento

ABA_PREFERIDA = "ativos imobilizados"


def _s(v: Any) -> str:
    return re.sub(r"\s+", " ", str(v if v is not None else "").replace("\n", " ")).strip()


def _dinheiro(v: Any) -> Decimal | None:
    if v is None or v == "":
        return None
    if isinstance(v, (int, float, Decimal)):
        return Decimal(str(v)).quantize(Decimal("0.01"))
    s = str(v).replace("R$", "").strip()
    if "," in s:
        s = s.replace(".", "").replace(",", ".")
    try:
        return Decimal(s).quantize(Decimal("0.01"))
    except InvalidOperation:
        return None


def _data(v: Any) -> date | None:
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    s = _s(v)
    for fmt in ("%d/%m/%Y", "%Y-%m-%d", "%d/%m/%y"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    return None


def _pago_por(v: Any) -> str | None:
    s = service.normalizar(_s(v))
    if not s:
        return None
    if "reembols" in s:
        return "reembolso"
    if "socio" in s:
        return "socio"
    if any(p in s for p in ("colaborador", "pessoal", "proprio", "funcionario")):
        return "colaborador"
    return "escritorio"


def _cabecalho(linhas: list[list[Any]]) -> int:
    for i, row in enumerate(linhas[:15]):
        vals = [service.normalizar(_s(c)) for c in row]
        if any("item" in v and any(p in v for p in ("no do", "n do", "numero", "n°", "no.")) for v in vals):
            return i
        if any("tipo do item" in v for v in vals) and any("marca" in v for v in vals):
            return i
    raise service.RegraNegocio("Não achei o cabeçalho da planilha (esperava uma coluna \"Nº do Item\").")


def _equipe(db: Session, tenant_id: int) -> tuple[dict[str, Usuario], dict[str, Usuario]]:
    """({nome completo normalizado: usuário}, {primeiro nome: usuário, só quando é único})."""
    completo: dict[str, Usuario] = {}
    primeiros: dict[str, list[Usuario]] = {}
    for u in db.scalars(select(Usuario).where(Usuario.tenant_id == tenant_id).order_by(Usuario.ativo.desc(), Usuario.id)):
        n = service.normalizar(u.nome)
        if not n:
            continue
        completo.setdefault(n, u)
        primeiros.setdefault(n.split(" ")[0], []).append(u)
    return completo, {k: v[0] for k, v in primeiros.items() if len(v) == 1}


def processar(db: Session, tenant_id: int, conteudo: bytes, *, gravar: bool = False) -> dict[str, Any]:
    import openpyxl

    try:
        wb = openpyxl.load_workbook(io.BytesIO(conteudo), data_only=True, read_only=True)
    except Exception as e:  # noqa: BLE001
        raise service.RegraNegocio("Não consegui abrir o arquivo. Envie a planilha em .xlsx.") from e
    ws = next((wb[n] for n in wb.sheetnames if ABA_PREFERIDA in service.normalizar(n)), wb.worksheets[0])
    linhas = [list(r) for r in ws.iter_rows(values_only=True)]
    if not linhas:
        raise service.RegraNegocio("A planilha está vazia.")
    ih = _cabecalho(linhas)
    cab = [service.normalizar(_s(c)) for c in linhas[ih]]

    def col(*subs: str, evitar: tuple[str, ...] = ()) -> int | None:
        for idx, h in enumerate(cab):
            if any(s in h for s in subs) and not any(x in h for x in evitar):
                return idx
        return None

    c_num = col("no do item", "n do item", "numero do item", "n° do item", "no. do item")
    if c_num is None:
        c_num = col("item", evitar=("tipo", "categoria", "status", "posse", "nome"))
    c = {
        "tipo": col("tipo do item", "tipo"), "categoria": col("categoria"), "marca": col("marca"),
        "modelo": col("modelo"), "nome": col("nome do item", "descricao"),
        "serie": col("serie", "service tag", "etiqueta"), "data": col("data da compra", "data compra"),
        "loja": col("local da compra", "loja"), "valor": col("valor pago", "valor"), "pago_por": col("pago por"),
        "telefone": col("telefone"), "status": col("status"), "posse": col("posse", "responsavel", "com quem"),
    }

    def get(row: list[Any], idx: int | None) -> Any:
        return row[idx] if idx is not None and idx < len(row) else None

    completo, primeiro = _equipe(db, tenant_id)
    itens: list[dict[str, Any]] = []
    nao_vinculados: set[str] = set()
    vinculados = 0
    soma = Decimal("0")
    for row in linhas[ih + 1:]:
        num = _s(get(row, c_num))
        categoria, modelo, nome = _s(get(row, c["categoria"])), _s(get(row, c["modelo"])), _s(get(row, c["nome"]))
        if not (num or categoria or modelo or nome):
            continue
        if service.normalizar(num).startswith("tota"):
            continue
        posse = _s(get(row, c["posse"]))
        dono = None
        if posse:
            n = service.normalizar(posse)
            dono = completo.get(n) or primeiro.get(n.split(" ")[0])
            if dono:
                vinculados += 1
            else:
                nao_vinculados.add(posse)
        valor = _dinheiro(get(row, c["valor"]))
        if valor:
            soma += valor
        itens.append({
            "numero_item": num[:50], "nome": (nome or categoria or modelo or num or "Equipamento")[:200],
            "tipo": _s(get(row, c["tipo"])), "categoria": categoria, "marca": _s(get(row, c["marca"])),
            "modelo": modelo[:100], "serie": _s(get(row, c["serie"]))[:50], "data_compra": _data(get(row, c["data"])),
            "loja": _s(get(row, c["loja"]))[:100], "valor": valor, "pago_por": _pago_por(get(row, c["pago_por"])),
            "telefone": _s(get(row, c["telefone"]))[:20], "status": _s(get(row, c["status"])),
            "posse": posse[:120], "usuario_id": dono.id if dono else None, "usuario_nome": dono.nome if dono else None,
        })

    existentes = {
        (n or "").strip().lower(): i for i, n in db.execute(select(Equipamento.id, Equipamento.numero_item).where(
            Equipamento.tenant_id == tenant_id, Equipamento.numero_item.is_not(None), func.length(Equipamento.numero_item) > 0))
    }
    vistos = set(existentes)
    for it in itens:
        chave = it["numero_item"].lower()
        it["acao"] = "atualizar" if chave and chave in vistos else "criar"
        if chave:
            vistos.add(chave)  # o mesmo número duas vezes na planilha: a segunda linha atualiza a primeira

    resultado: dict[str, Any] = {
        "qtd": len(itens), "novos": sum(1 for i in itens if i["acao"] == "criar"),
        "atualizados": sum(1 for i in itens if i["acao"] == "atualizar"),
        "vinculados": vinculados, "nao_vinculados": sorted(nao_vinculados), "total_valor": soma,
        "amostra": [{k: v for k, v in i.items()} for i in itens[:30]], "gravados": 0,
    }
    if not gravar:
        return resultado

    def cat(nome_cat: str, valor: str) -> int | None:
        item = service.catalogo_por_nome(db, tenant_id, nome_cat, valor)
        return item.id if item else None

    for it in itens:
        dados = dict(
            nome=it["nome"], tipo_id=cat("tipo", it["tipo"]), categoria_id=cat("categoria", it["categoria"]),
            marca_id=cat("marca", it["marca"]), status_id=cat("status", it["status"]), modelo=it["modelo"] or None,
            data_compra=it["data_compra"], loja_compra=it["loja"] or None, valor_pago=it["valor"],
            pago_por=it["pago_por"], telefone=it["telefone"] or None, usuario_id=it["usuario_id"],
            posse=None if it["usuario_id"] else (it["posse"] or None),
        )
        if it["serie"]:
            dados["numero_serie"] = it["serie"]
        chave = it["numero_item"].lower()
        eq = db.get(Equipamento, existentes[chave]) if chave and chave in existentes else None
        if eq is None:
            eq = Equipamento(tenant_id=tenant_id, numero_item=it["numero_item"] or None)
            db.add(eq)
        for k, v in dados.items():
            # na atualização, célula vazia não apaga o que já estava preenchido
            if v is not None or eq.id is None:
                setattr(eq, k, v)
        db.flush()
        if chave:
            existentes[chave] = eq.id
        resultado["gravados"] += 1
    return resultado
