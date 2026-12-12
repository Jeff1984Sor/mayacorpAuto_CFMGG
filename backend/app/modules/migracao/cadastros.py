"""Cadastros do sistema anterior que vêm com código próprio (hoje: categorias do profissional).

    uv run python -m app.modules.migracao.cadastros --escritorio <slug> --categorias <arquivo> [--dry-run]

O código de origem fica em `mig_referencia` (entidade `cargo`, chave = código): é por ele que os próximos arquivos
(profissionais, tabelas, horas) acham a categoria. Pode rodar de novo: só acrescenta, e nunca troca um valor que o
escritório já tenha definido."""

import argparse
import csv
import io
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core import tenancy
from app.core.models import Cargo
from app.modules.migracao.leitura import chave_nome, decimal
from app.modules.migracao.models import MigReferencia


class CadastroInvalido(ValueError):
    pass


@dataclass
class Resultado:
    novas: int = 0
    ligadas: int = 0
    iguais: int = 0
    linhas: list[str] = field(default_factory=list)


def ler_categorias(conteudo: str) -> list[tuple[str, str, Decimal | None]]:
    """Linhas `código, nome, valor/hora` com cabeçalho, separadas por tabulação ou ponto e vírgula."""
    conteudo = conteudo.lstrip("\ufeff").strip()
    primeira = conteudo.splitlines()[0] if conteudo else ""
    linhas = list(csv.reader(io.StringIO(conteudo), delimiter="\t" if "\t" in primeira else ";"))
    saida: list[tuple[str, str, Decimal | None]] = []
    vistos: set[str] = set()
    nomes: set[str] = set()
    for n, ln in enumerate(linhas[1:], start=2):
        cel = [c.strip() for c in ln]
        if not any(cel):
            continue
        if len(cel) != 3 or not cel[0] or len(cel[1]) < 2:
            raise CadastroInvalido(f"Linha {n}: esperava código, nome e valor.")
        valor = decimal(cel[2]) if cel[2] else None
        if cel[2] and (valor is None or valor < 0):
            raise CadastroInvalido(f"Linha {n}: valor “{cel[2]}” inválido.")
        if cel[0] in vistos or chave_nome(cel[1]) in nomes:
            raise CadastroInvalido(f"Linha {n}: código ou nome repetido ({cel[0]} {cel[1]}).")
        vistos.add(cel[0])
        nomes.add(chave_nome(cel[1]))
        saida.append((cel[0], cel[1][:100], valor))
    if not saida:
        raise CadastroInvalido("Nenhuma categoria no arquivo.")
    return saida


def importar_categorias(db: Session, tenant_id: int, linhas: list[tuple[str, str, Decimal | None]]) -> Resultado:
    """Não dá commit: quem chama decide (na simulação, desfaz)."""
    r = Resultado()
    cargos = list(db.scalars(select(Cargo).where(Cargo.tenant_id == tenant_id).order_by(Cargo.id)))
    por_id = {c.id: c for c in cargos}
    por_nome = {chave_nome(c.nome): c for c in reversed(cargos)}
    refs = {x.chave: x for x in db.scalars(select(MigReferencia).where(MigReferencia.tenant_id == tenant_id,
                                                                     MigReferencia.entidade == "cargo"))}
    ordem = db.scalar(select(func.max(Cargo.ordem)).where(Cargo.tenant_id == tenant_id)) or 0
    for codigo, nome, valor in linhas:
        ref = refs.get(codigo)
        if ref is not None:
            c = por_id.get(ref.registro_id)
            r.iguais += 1
            r.linhas.append(f"{codigo} → {c.nome if c else 'excluída no MayaJus'}: já importada, nada muda")
            continue
        c = por_nome.get(chave_nome(nome))
        if c is None:
            ordem += 1
            c = Cargo(tenant_id=tenant_id, nome=nome, valor_referencia=valor, ordem=ordem, ativo=True)
            db.add(c)
            db.flush()
            r.novas += 1
            r.linhas.append(f"{codigo} → {nome}: criada, referência {valor if valor is not None else 'vazia'}")
        else:
            if c.valor_referencia is None:
                c.valor_referencia = valor
            r.ligadas += 1
            r.linhas.append(f"{codigo} → {c.nome}: já existia, ligada ao código; referência {c.valor_referencia}")
        db.add(MigReferencia(tenant_id=tenant_id, entidade="cargo", chave=codigo, registro_id=c.id,
                             dados={"nome": nome, "valor_hora": str(valor) if valor is not None else None}))
    db.flush()
    return r


def main(argv: list[str] | None = None) -> Resultado:
    from app.core.db import SessionLocal
    from app.modules.migracao.importar import _tenant

    ap = argparse.ArgumentParser(prog="app.modules.migracao.cadastros", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--escritorio", required=True)
    ap.add_argument("--categorias", required=True, help="código, nome e valor/hora (com cabeçalho; tabulação ou “;”)")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    try:
        linhas = ler_categorias(Path(a.categorias).read_text(encoding="utf-8"))
    except CadastroInvalido as e:
        raise SystemExit(f"Nada foi gravado. {e}") from e
    esc = None
    if tenancy.multi():
        from app.controle import service as controle

        esc = controle.por_slug(a.escritorio)
        if esc is None:
            raise SystemExit(f"Escritório {a.escritorio} não encontrado (ou inativo).")
    with tenancy.usando(esc), SessionLocal() as db:
        r = importar_categorias(db, _tenant(db, a.escritorio).id, linhas)
        if a.dry_run:
            db.rollback()
        else:
            db.commit()
    print(f"[{a.escritorio}] {'SIMULAÇÃO (nada foi gravado)' if a.dry_run else 'GRAVADO'}: "
          f"{r.novas} criadas, {r.ligadas} ligadas, {r.iguais} já importadas")
    print("\n".join(r.linhas))
    return r


if __name__ == "__main__":
    main()
