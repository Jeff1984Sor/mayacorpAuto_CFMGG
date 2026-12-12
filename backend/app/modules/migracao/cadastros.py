"""Cadastros do sistema anterior que vêm com código próprio (categorias do profissional e tabelas de preço).

    uv run python -m app.modules.migracao.cadastros --escritorio <slug> [--categorias <arq>] [--tabelas <arq>] [--dry-run]

O código de origem fica em `mig_referencia` (entidades `cargo` e `tabela_preco`, chave = código): é por ele que os próximos arquivos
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
from app.modules.faturamento.models import TabelaPreco, TabelaPrecoItem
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


def _celulas(conteudo: str) -> list[list[str]]:
    """Todas as linhas (a 1ª é o cabeçalho), separadas por tabulação ou ponto e vírgula."""
    conteudo = conteudo.lstrip("\ufeff").strip()
    primeira = conteudo.splitlines()[0] if conteudo else ""
    return list(csv.reader(io.StringIO(conteudo), delimiter="\t" if "\t" in primeira else ";"))


def ler_categorias(conteudo: str) -> list[tuple[str, str, Decimal | None]]:
    """Linhas `código, nome, valor/hora`, com cabeçalho."""
    linhas = _celulas(conteudo)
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


@dataclass
class TabelaOrigem:
    codigo: str
    nome: str
    valores: dict[str, Decimal] = field(default_factory=dict)  # nome da categoria → R$/hora

    @property
    def ativa(self) -> bool:
        """O sistema anterior não tinha "desativar": o escritório marcava no nome ("Não utilizar ...")."""
        return not chave_nome(self.nome).startswith("nao utilizar")


def ler_tabelas(conteudo: str) -> list[TabelaOrigem]:
    """Linhas `código da tabela, nome da tabela, categoria, valor/hora, moeda` (1 = real), com cabeçalho."""
    tabelas: dict[str, TabelaOrigem] = {}
    for n, ln in enumerate(_celulas(conteudo)[1:], start=2):
        cel = [c.strip() for c in ln]
        if not any(cel):
            continue
        if len(cel) != 5 or not all(cel):
            raise CadastroInvalido(f"Linha {n}: esperava código, tabela, categoria, valor e moeda.")
        codigo, nome, categoria, bruto, moeda = cel
        valor = decimal(bruto)
        if valor is None or valor < 0:
            raise CadastroInvalido(f"Linha {n}: valor “{bruto}” inválido.")
        if moeda != "1":
            raise CadastroInvalido(f"Linha {n}: moeda {moeda}; o MayaJus só tem tabela em real (1).")
        tab = tabelas.setdefault(codigo, TabelaOrigem(codigo, nome[:150]))
        if tab.nome != nome[:150]:
            raise CadastroInvalido(f"Linha {n}: a tabela {codigo} aparece com dois nomes ({tab.nome} / {nome}).")
        if chave_nome(categoria) in {chave_nome(c) for c in tab.valores}:
            raise CadastroInvalido(f"Linha {n}: categoria {categoria} repetida na tabela {nome}.")
        tab.valores[categoria] = valor
    if not tabelas:
        raise CadastroInvalido("Nenhuma tabela no arquivo.")
    if len({chave_nome(x.nome) for x in tabelas.values()}) != len(tabelas):
        raise CadastroInvalido("Há duas tabelas com o mesmo nome e códigos diferentes.")
    return list(tabelas.values())


def importar_tabelas(db: Session, tenant_id: int, origem: list[TabelaOrigem]) -> Resultado:
    """Não dá commit. Tabela que já existe (mesmo nome) só ganha o código: os valores dela não mudam."""
    r = Resultado()
    cargos = {chave_nome(c.nome): c for c in db.scalars(select(Cargo).where(Cargo.tenant_id == tenant_id).order_by(Cargo.id.desc()))}
    faltam = sorted({c for x in origem for c in x.valores if chave_nome(c) not in cargos})
    if faltam:
        raise CadastroInvalido(f"Categorias que ainda não existem: {', '.join(faltam)}.")
    por_nome = {chave_nome(x.nome): x for x in db.scalars(select(TabelaPreco).where(TabelaPreco.tenant_id == tenant_id)
                                                         .order_by(TabelaPreco.id.desc()))}
    refs = {x.chave for x in db.scalars(select(MigReferencia).where(MigReferencia.tenant_id == tenant_id,
                                                                  MigReferencia.entidade == "tabela_preco"))}
    for o in origem:
        if o.codigo in refs:
            r.iguais += 1
            r.linhas.append(f"{o.codigo} → {o.nome}: já importada, nada muda")
            continue
        tab = por_nome.get(chave_nome(o.nome))
        if tab is None:
            tab = TabelaPreco(tenant_id=tenant_id, nome=o.nome, ativo=o.ativa)
            tab.itens = [TabelaPrecoItem(cargo_id=cargos[chave_nome(c)].id, valor_hora=v) for c, v in o.valores.items()]
            db.add(tab)
            db.flush()
            r.novas += 1
            r.linhas.append(f"{o.codigo} → {o.nome}: criada com {len(o.valores)} categorias{'' if o.ativa else ' (desativada)'}")
        else:
            r.ligadas += 1
            r.linhas.append(f"{o.codigo} → {tab.nome}: já existia, ligada ao código; valores não foram alterados")
        dados = {"nome": o.nome, "valores": {c: str(v) for c, v in o.valores.items()}}
        db.add(MigReferencia(tenant_id=tenant_id, entidade="tabela_preco", chave=o.codigo, registro_id=tab.id, dados=dados))
    db.flush()
    return r


def main(argv: list[str] | None = None) -> list[tuple[str, Resultado]]:
    from app.core.db import SessionLocal
    from app.modules.migracao.importar import _tenant

    ap = argparse.ArgumentParser(prog="app.modules.migracao.cadastros", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--escritorio", required=True)
    ap.add_argument("--categorias", help="código, nome e valor/hora (com cabeçalho; tabulação ou “;”)")
    ap.add_argument("--tabelas", help="código, tabela, categoria, valor/hora e moeda (com cabeçalho; tabulação ou “;”)")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    if not (a.categorias or a.tabelas):
        ap.error("informe --categorias e/ou --tabelas")
    esc = None
    if tenancy.multi():
        from app.controle import service as controle

        esc = controle.por_slug(a.escritorio)
        if esc is None:
            raise SystemExit(f"Escritório {a.escritorio} não encontrado (ou inativo).")
    feitos: list[tuple[str, Resultado]] = []
    with tenancy.usando(esc), SessionLocal() as db:
        t = _tenant(db, a.escritorio).id
        try:  # tudo ou nada: um erro em qualquer arquivo desfaz os dois
            if a.categorias:
                linhas = ler_categorias(Path(a.categorias).read_text(encoding="utf-8"))
                feitos.append(("categorias", importar_categorias(db, t, linhas)))
            if a.tabelas:
                feitos.append(("tabelas de preço", importar_tabelas(db, t, ler_tabelas(Path(a.tabelas).read_text(encoding="utf-8")))))
        except CadastroInvalido as e:
            db.rollback()
            raise SystemExit(f"Nada foi gravado. {e}") from e
        if a.dry_run:
            db.rollback()
        else:
            db.commit()
    for nome, r in feitos:
        print(f"[{a.escritorio}] {'SIMULAÇÃO (nada foi gravado)' if a.dry_run else 'GRAVADO'} · {nome}: "
              f"{r.novas} criadas, {r.ligadas} ligadas, {r.iguais} já importadas")
        print("\n".join(r.linhas))
    return feitos


if __name__ == "__main__":
    main()
