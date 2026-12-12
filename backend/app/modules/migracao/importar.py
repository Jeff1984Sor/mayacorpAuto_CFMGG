"""Importador do sistema jurídico anterior: clientes, contratos, casos, regras de cobrança, faturas (NH) com os
números mantidos, notas fiscais, pagadores e despesas. Pode rodar de novo: nada é duplicado.

    uv run python -m app.modules.migracao.importar --escritorio <slug> --pasta <pasta> [--dry-run]
        [--emissora-cnpj <cnpj>] [--pagadores <nome;cnpj .csv>] [--tabela-preco <cargo;valor_hora .csv>]
        [--tabela-nome "<nome>"] [--creditar-conta] [--completar-demonstracao]

As planilhas da pasta são reconhecidas pelo conteúdo (`leitura.py`). Regras:
- só acrescenta: o que já existe na base e não veio desta migração nunca é alterado nem apagado. Número de contrato,
  caso, fatura ou nota já em uso por outro registro não é sobrescrito: vai para o relatório;
- o que é "da migração" está em `mig_referencia` (chave de origem → registro). É o que evita duplicar;
- tudo numa transação por escritório. Com --dry-run nada fica gravado e os relatórios saem com `_simulacao`;
- nada de e-mail, tribunal, prefeitura, Mercado Pago ou IA: os registros são gravados direto, sem as rotas;
- fatura paga NÃO vira crédito na conta bancária, a não ser com --creditar-conta;
- --completar-demonstracao preenche com dados FICTÍCIOS o que a origem não trouxe (`demonstracao.py`). Só para base
  de demonstração.

Os relatórios têm dados de clientes: ficam na pasta de arquivos do escritório (`migracao_legado/`), nunca no
repositório. Como exportar as planilhas: docs/migracao_do_sistema_anterior.md.
"""

import argparse
import csv
import hashlib
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core import audit, tenancy
from app.core.documentos import cnpj_valido, documento_valido, so_digitos
from app.core.models import Cargo, Tenant, Usuario
from app.modules.faturamento import casos as regras_caso
from app.modules.faturamento import listas, seeds_caso
from app.modules.faturamento import service as fat_service
from app.modules.faturamento.models import (
    AreaAtuacao,
    Caso,
    ConfigFaturamento,
    Contrato,
    ContratoPagador,
    Despesa,
    FaturaItem,
    FormaFaixa,
    RegraCobranca,
    RegraFaixa,
    StatusCaso,
    TabelaPreco,
    TabelaPrecoItem,
    TipoDespesa,
    TipoRegra,
)
from app.modules.faturamento.tipos_caso import CasoEquipe, ListaItem
from app.modules.migracao import leitura
from app.modules.migracao.leitura import Origem, chave_nome, norm
from app.modules.migracao.models import MigReferencia
from app.modules.rpa_nfse import service as nfse_service
from app.modules.rpa_nfse.models import (
    Emissora,
    Fatura,
    Lote,
    Nfse,
    Rps,
    StatusFatura,
    StatusLote,
    StatusNfse,
    StatusRps,
    TipoFatura,
    Tomador,
)

PASTA = "migracao_legado"
SERIE_RPS = "MIG"  # série própria dos RPS das notas migradas: não mexe na numeração real da emissora
OBS_MIGRADA = "Migrada do sistema anterior."
DIAS_CASAR_FIXO = 92  # distância máxima entre a data da parcela fixa e a data de faturamento da linha que a cobrou
ZERO = Decimal(0)


class MigracaoErro(RuntimeError):
    pass


@dataclass
class Opcoes:
    dry_run: bool = False
    emissora_cnpj: str | None = None
    pagadores: dict[str, str] = field(default_factory=dict)  # nome (chave_nome) → CNPJ
    tabela_preco: list[tuple[str, Decimal]] | None = None  # [(cargo, valor/hora)]
    tabela_nome: str | None = None
    creditar_conta: bool = False
    demonstracao: bool = False
    receita: bool = True  # completa endereço/telefone/e-mail dos clientes e pagadores pelo CNPJ (consulta pública)


@dataclass
class Relatorio:
    criados: Counter = field(default_factory=Counter)  # o que ESTA rodada gravou (2ª rodada = tudo zero)
    existentes: Counter = field(default_factory=Counter)  # já estava na base (da migração ou reaproveitado)
    ressalvas: list[dict] = field(default_factory=list)
    totais_origem: dict[str, Decimal] = field(default_factory=dict)
    totais_base: dict[str, Decimal] = field(default_factory=dict)
    pendentes: list[dict] = field(default_factory=list)  # Itens a faturar depois da migração
    ficticios: Counter = field(default_factory=Counter)
    numeros: dict[str, object] = field(default_factory=dict)
    linhas: list[str] = field(default_factory=list)  # o resumo, linha a linha
    arquivos: list[Path] = field(default_factory=list)

    @property
    def alteracoes(self) -> int:
        return sum(self.criados.values())

    def ressalva(self, tipo: str, referencia: object, motivo: str, valor: Decimal | None = None) -> None:
        self.ressalvas.append({"tipo": tipo, "referencia": str(referencia), "motivo": motivo,
                               "valor": f"{valor:.2f}".replace(".", ",") if valor is not None else ""})


def brl(v: Decimal | int | float | None) -> str:
    return "R$ " + f"{Decimal(v or 0):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


# ------------------------------------------------------------------------------------------------ parcelas fixas
def casar_fixas(regras: list[dict], linhas: list[dict]) -> tuple[dict[int, int], dict[int, int]]:
    """Casa cada parcela de valor fixo com a linha de fatura que a cobrou: mesmo contrato, mesmo valor, caso igual
    quando os dois lados informam, data de faturamento a até 92 dias da data da parcela (a mais próxima), e cada
    linha só serve uma vez. Devolve ({regra: linha de fatura em vigor}, {regra: linha só de fatura cancelada})."""
    def candidatas(canceladas: bool) -> dict[tuple[int, Decimal], list[int]]:
        livres: dict[tuple[int, Decimal], list[int]] = defaultdict(list)
        for i, ln in enumerate(linhas):
            eh_fixa = norm(ln["regra"]) in ("valor fixo", "")
            if (eh_fixa and ln["nota"] is not None and ln["tipo_nota"] != "ND" and ln["contrato"] is not None
                    and (ln["valor"] or ZERO) > 0 and (norm(ln["situacao"]) == "cancelada") == canceladas):
                livres[(ln["contrato"], ln["valor"])].append(i)
        return livres

    def rodada(livres, pular: set[int]) -> dict[int, int]:
        usadas: set[int] = set()
        pares: dict[int, int] = {}
        ordem = sorted((j for j, r in enumerate(regras) if j not in pular and r["valor"] > 0 and r["contrato"] is not None),
                       key=lambda j: (regras[j]["data"] or date.max, j))
        for j in ordem:
            r = regras[j]
            melhor, dist_melhor = None, None
            for i in livres.get((r["contrato"], r["valor"]), []):
                ln = linhas[i]
                if i in usadas or (r["caso"] and ln["caso"] and r["caso"] != ln["caso"]):
                    continue
                dist = abs((ln["data"] - r["data"]).days) if ln["data"] and r["data"] else 0
                if dist > DIAS_CASAR_FIXO:
                    continue
                # linha de fatura "Valor Fixo" vence a linha sem regra; depois, a data mais próxima
                ordem_linha = (0 if norm(ln["regra"]) == "valor fixo" else 1, dist, i)
                if dist_melhor is None or ordem_linha < dist_melhor:
                    melhor, dist_melhor = i, ordem_linha
            if melhor is not None:
                usadas.add(melhor)
                pares[j] = melhor
        return pares

    em_vigor = rodada(candidatas(False), set())
    so_cancelada = rodada(candidatas(True), set(em_vigor))
    return em_vigor, so_cancelada


# ------------------------------------------------------------------------------------------------ o migrador
class Migrador:
    def __init__(self, db: Session, tenant_id: int, origem: Origem, op: Opcoes, progresso=None):
        self.db, self.t, self.o, self.op = db, tenant_id, origem, op
        self.progresso = progresso or (lambda _texto: None)
        self.r = Relatorio()
        self.hoje = date.today()
        self.refs: dict[tuple[str, str], MigReferencia] = {
            (x.entidade, x.chave): x for x in db.scalars(select(MigReferencia).where(MigReferencia.tenant_id == tenant_id))}
        self.clientes: dict[str, Tomador] = {}  # chave_nome → cliente
        self.pagadores: dict[str, Tomador] = {}
        self.reaproveitados: set[int] = set()  # cadastros que já estavam na base: a migração não mexe
        self.usuarios: dict[str, Usuario] = {}
        self.areas: dict[str, AreaAtuacao] = {}
        self.contratos: dict[int, Contrato] = {}  # nº de origem → contrato da migração
        self.casos: dict[tuple[int, str], Caso] = {}  # (nº de origem, título) → caso
        self.vencedor: dict[int, str] = {}  # nº de origem → título da identidade que ficou com o número
        self.identidades: dict[int, dict[str, dict]] = {}
        self.tabelas: dict[str, TabelaPreco] = {}
        self.regra_hora: dict[tuple[int, int | None], RegraCobranca] = {}  # (contrato, caso) → regra por hora
        self.regras_fixas: dict[int, RegraCobranca] = {}  # índice em origem.regras_fixo → regra
        self.emissora: Emissora | None = None
        self.itens_hora: list[tuple[FaturaItem, dict, Fatura]] = []  # para as horas de demonstração
        self.nh: dict[int, Fatura] = {}
        self.fora: dict[str, Decimal] = defaultdict(Decimal)  # situação → valor de notas que não entraram
        self.fixas_em_vigor: dict[int, int] = {}
        self.nd_reais: dict[int, list[dict]] = defaultdict(list)

    # ---------------------------------------------------------------- referência de origem
    @staticmethod
    def _chave(chave: object) -> str:
        """A chave cabe em 160 caracteres: a que passar disso é encurtada sempre do mesmo jeito."""
        c = str(chave)
        return c if len(c) <= 160 else c[:119] + "#" + hashlib.sha256(c.encode()).hexdigest()[:40]

    def ref(self, entidade: str, chave: object) -> MigReferencia | None:
        return self.refs.get((entidade, self._chave(chave)))

    def obj(self, modelo, entidade: str, chave: object):
        """O registro que esta chave de origem já virou (None se ainda não veio, ou se foi apagado depois)."""
        x = self.ref(entidade, chave)
        return self.db.get(modelo, x.registro_id) if x else None

    def marcar(self, entidade: str, chave: object, registro_id: int, dados: dict | None = None, novo: bool = True) -> None:
        x = MigReferencia(tenant_id=self.t, entidade=entidade, chave=self._chave(chave), registro_id=registro_id, dados=dados)
        self.db.add(x)
        self.refs[(entidade, self._chave(chave))] = x
        if novo:
            self.r.criados[entidade] += 1
        else:
            self.r.existentes[entidade] += 1

    def apagado(self, entidade: str, chave: object, rotulo: str) -> bool:
        """Veio numa rodada anterior e foi excluído depois pelo escritório: não volta."""
        if self.ref(entidade, chave) is None:
            return False
        self.r.ressalva("excluido_depois", rotulo, "Veio na migração e foi excluído depois na base: não foi recriado.")
        return True

    # ---------------------------------------------------------------- execução
    def executar(self) -> Relatorio:
        db = self.db
        if self.o.vazia:
            raise MigracaoErro("Nenhuma planilha reconhecida na pasta. Veja docs/migracao_do_sistema_anterior.md.")
        seeds_caso.garantir(db, self.t)
        cfg = db.get(ConfigFaturamento, self.t)
        if cfg is not None and not cfg.usa_contrato:
            self.r.ressalva("configuracao", "Configurações › Faturamento", "A base está no modo sem contratos e a origem tem "
                            "contratos: os contratos entram, mas as telas só mostram Cliente → Caso. Ligue “usa contrato”.")
        o = self.o
        for texto, passo in (
                ("Clientes", self._clientes), ("Tabela de preço", self._tabela_de_preco), ("Pessoas internas", self._usuarios),
                ("Áreas", self._areas), (f"Contratos ({len(o.contratos)})", self._contratos), (f"Casos ({len(o.casos)})", self._casos),
                (f"Regras de cobrança ({len(o.regras_hora) + len(o.regras_fixo)})", self._regras), ("Empresa emissora", self._emissora),
                (f"Faturas e notas fiscais ({len(o.faturas)} linhas)", self._faturas), ("Pagadores dos contratos", self._pagadores_dos_contratos),
                ("Dados da Receita (CNPJ)", self._dados_da_receita),
                (f"Despesas ({len(o.despesas)})", self._despesas)):
            self.progresso(texto)
            passo()
        if self.op.demonstracao:
            from app.modules.migracao import demonstracao

            self.progresso("Dados de demonstração (horas, cargos, conta)")
            demonstracao.completar(self)
        if self.op.creditar_conta:
            self.progresso("Recebimentos na conta bancária")
            self._creditar()
        self.progresso("Conferindo os totais")
        db.flush()
        self._conferir()
        self._resumo()
        audit.registrar(db, tenant_id=self.t, usuario=None, acao="migracao.importar", entidade="migracao",
                        descricao=("Importação do sistema anterior: " + ", ".join(f"{k} {v}" for k, v in sorted(self.r.criados.items())))[:500])
        return self.r

    # ---------------------------------------------------------------- clientes
    def _clientes(self) -> None:
        info: dict[str, dict] = {}
        for ln in self.o.faturas:
            d = info.setdefault(chave_nome(ln["cliente"]), {"nome": ln["cliente"]})
            d.setdefault("doc", ln["cliente_doc"] or None)
        for c in self.o.casos:
            if not c["cliente"]:
                continue
            d = info.setdefault(chave_nome(c["cliente"]), {"nome": c["cliente"]})
            for campo, origem in (("doc", "cliente_doc"), ("email", "cliente_email"), ("telefone", "cliente_telefone"),
                                  ("cidade", "cliente_cidade"), ("uf", "cliente_uf"), ("ramo", "cliente_ramo"),
                                  ("codigo", "cliente_codigo")):
                if c[origem] and not d.get(campo):
                    d[campo] = c[origem]
        for lista in (self.o.contratos, self.o.despesas, self.o.regras_hora, self.o.regras_fixo):
            for x in lista:
                if x.get("cliente"):
                    info.setdefault(chave_nome(x["cliente"]), {"nome": x["cliente"]})
        for chave, d in sorted(info.items()):
            doc = so_digitos(d.get("doc"))
            if doc and not documento_valido(doc):
                self.r.ressalva("cliente", d["nome"], f"CPF/CNPJ inválido na origem ({doc}): cadastrado sem documento.")
                doc = ""
            ident = doc or f"nome:{chave}"
            t = self.obj(Tomador, "cliente", ident)
            if t is None and self.apagado("cliente", ident, d["nome"]):
                continue
            if t is None:
                t = self._tomador_existente(doc, chave)
                if t is not None:
                    self.marcar("cliente", ident, t.id, {"existente": True}, novo=False)
                    self.reaproveitados.add(t.id)
                    self.r.ressalva("cliente", d["nome"], "Já estava cadastrado na base: reaproveitado sem alterar nada.")
            else:
                self.r.existentes["cliente"] += 1
            if t is None:
                uf = (d.get("uf") or "").strip().upper()
                obs = ["Migrado do sistema anterior" + (f" (código do cliente {d['codigo']})." if d.get("codigo") else ".")]
                if d.get("ramo"):
                    obs.insert(0, f"Ramo de atividade: {d['ramo']}.")
                email = (d.get("email") or "").strip().lower()
                t = Tomador(tenant_id=self.t, tipo="PF" if len(doc) == 11 else "PJ", nome=d["nome"][:200], cpf_cnpj=doc or None,
                            emails=[email] if "@" in email else [], telefone=(d.get("telefone") or "")[:20] or None,
                            telefones=[], enderecos=[], contatos=[], cidade=(d.get("cidade") or "")[:80] or None,
                            uf=uf if len(uf) == 2 else None, observacoes="\n".join(obs))
                self.db.add(t)
                self.db.flush()
                self.marcar("cliente", ident, t.id)
                if not doc:
                    self.r.ressalva("cliente", d["nome"], "A origem não trouxe o CPF/CNPJ: cadastrado sem documento.")
            self.clientes[chave] = t

    def _tomador_existente(self, doc: str, chave: str) -> Tomador | None:
        if doc:
            t = self.db.scalar(select(Tomador).where(Tomador.tenant_id == self.t, Tomador.cpf_cnpj == doc))
            if t is not None:
                # o sistema anterior já faturava para ele: o prospect do Comercial vira cliente (nunca duplica)
                from app.modules.crm import service as crm

                crm.converter_automatico(self.db, t, "migração do sistema anterior")
                return t
        for t in self.db.scalars(select(Tomador).where(Tomador.tenant_id == self.t, Tomador.so_clientes()).order_by(Tomador.id)):
            if chave_nome(t.nome) == chave and (not doc or not t.cpf_cnpj):
                return t
        return None

    # ---------------------------------------------------------------- tabela de preço e cargos
    def _tabela_de_preco(self) -> None:
        for tab in self.db.scalars(select(TabelaPreco).where(TabelaPreco.tenant_id == self.t).order_by(TabelaPreco.id)):
            self.tabelas.setdefault(chave_nome(tab.nome), tab)
        if not self.op.tabela_preco:
            return
        nomes = {r["tabela"] for r in self.o.regras_hora if r["tabela"]} | {
            f["tabela"] for r in self.o.regras_hora for f in r["faixas"] if f["tabela"] and chave_nome(f["tabela"]) != "zerada"}
        nome = self.op.tabela_nome or (next(iter(nomes)) if len(nomes) == 1 else None) or "Tabela do sistema anterior"
        if chave_nome(nome) in self.tabelas:
            self.r.existentes["tabela_preco"] += 1
            if self.ref("tabela_preco", chave_nome(nome)) is None:
                self.r.ressalva("tabela_preco", nome, "Já existe uma tabela de preço com este nome: usada como está, sem alterar os valores.")
            return
        cargos = {chave_nome(c.nome): c for c in self.db.scalars(select(Cargo).where(Cargo.tenant_id == self.t).order_by(Cargo.id))}
        ordem = self.db.scalar(select(func.max(Cargo.ordem)).where(Cargo.tenant_id == self.t)) or 0
        tab = TabelaPreco(tenant_id=self.t, nome=nome[:150], ativo=True)
        self.db.add(tab)
        for cargo_nome, valor in self.op.tabela_preco:
            cargo = cargos.get(chave_nome(cargo_nome))
            if cargo is None:
                ordem += 1
                cargo = Cargo(tenant_id=self.t, nome=cargo_nome[:100], ordem=ordem, ativo=True)
                self.db.add(cargo)
                self.db.flush()
                cargos[chave_nome(cargo_nome)] = cargo
                self.r.criados["cargo"] += 1
            tab.itens.append(TabelaPrecoItem(cargo_id=cargo.id, valor_hora=valor))
        self.db.flush()
        self.marcar("tabela_preco", chave_nome(nome), tab.id)
        self.tabelas[chave_nome(nome)] = tab

    # ---------------------------------------------------------------- pessoas internas
    def _usuarios(self) -> None:
        nomes: dict[str, str] = {}
        for c in self.o.casos:
            for n in (c["responsavel"], *c["corresponsaveis"]):
                if n and n != "-":
                    nomes.setdefault(chave_nome(n), n)
        for d in self.o.despesas:
            if d["lancador"]:
                nomes.setdefault(chave_nome(d["lancador"]), d["lancador"])
        existentes: dict[str, Usuario] = {}
        for u in self.db.scalars(select(Usuario).where(Usuario.tenant_id == self.t).order_by(Usuario.id)):
            existentes.setdefault(chave_nome(u.nome), u)
        for chave, nome in sorted(nomes.items()):
            # pelo nome no cadastro ou pelo nome que a pessoa tinha na origem (cadastros.py)
            u = existentes.get(chave) or self.obj(Usuario, "usuario", chave)
            if u is None:
                u = Usuario(tenant_id=self.t, nome=nome[:150], email=self._email_sem_acesso(chave), acesso_sistema=False,
                            ativo=True, convite_pendente=False, senha_hash=None, preferencias={})
                self.db.add(u)
                self.db.flush()
                self.marcar("usuario", chave, u.id)
            elif self.ref("usuario", chave) is None:
                self.marcar("usuario", chave, u.id, {"existente": True}, novo=False)
            else:
                self.r.existentes["usuario"] += 1
            self.usuarios[chave] = u
        sem_cargo = sum(1 for u in self.usuarios.values() if not u.cargo_id)
        if sem_cargo:
            self.r.numeros["usuarios_sem_cargo"] = sem_cargo

    def _email_sem_acesso(self, chave: str) -> str:
        """Funcionário sem login precisa de um e-mail único no cadastro: um endereço que não recebe nada."""
        base = chave.replace(" ", ".")[:40] or "profissional"
        n = 0
        while True:
            email = f"{base}.{hashlib.sha256(f'{self.t}:{chave}:{n}'.encode()).hexdigest()[:6]}@sem-email.mayajus.com.br"
            if self.db.scalar(select(Usuario.id).where(Usuario.email == email)) is None:
                return email
            n += 1

    # ---------------------------------------------------------------- áreas
    def _areas(self) -> None:
        for a in self.db.scalars(select(AreaAtuacao).where(AreaAtuacao.tenant_id == self.t).order_by(AreaAtuacao.id)):
            self.areas.setdefault(listas.slug(a.nome), a)
        ordem = self.db.scalar(select(func.max(AreaAtuacao.ordem)).where(AreaAtuacao.tenant_id == self.t)) or 0
        nomes = {c["area"] for c in self.o.casos if c["area"]} | {ln["area"] for ln in self.o.faturas if ln["area"]}
        for nome in sorted(nomes):
            if listas.slug(nome) in self.areas:
                continue
            ordem += 1
            a = AreaAtuacao(tenant_id=self.t, nome=nome[:100], ordem=ordem)
            self.db.add(a)
            self.db.flush()
            self.areas[listas.slug(nome)] = a
            self.r.criados["area"] += 1

    # ---------------------------------------------------------------- contratos
    def _contratos(self) -> None:
        do_arquivo = {c["numero"]: c for c in self.o.contratos}
        citados: dict[int, dict] = {}
        for lista, campo_nome in ((self.o.faturas, "contrato_nome"), (self.o.casos, "contrato_nome"), (self.o.despesas, "contrato_nome"),
                                  (self.o.regras_hora, None), (self.o.regras_fixo, None)):
            for x in lista:
                if x["contrato"] is None or x["contrato"] in do_arquivo:
                    continue
                d = citados.setdefault(x["contrato"], {"numero": x["contrato"], "nome": "", "cliente": x.get("cliente") or ""})
                if campo_nome and x.get(campo_nome) and not d["nome"]:
                    d["nome"] = x[campo_nome]
                d["cliente"] = d["cliente"] or x.get("cliente") or ""
        unico = next(iter(self.clientes.values())) if len(self.clientes) == 1 else None
        for numero, c in sorted({**do_arquivo, **citados}.items()):
            ausente = numero not in do_arquivo
            nome = c["nome"] or f"Contrato {numero}"
            k = self.obj(Contrato, "contrato", numero)
            if k is not None:
                self.contratos[numero] = k
                self.r.existentes["contrato"] += 1
                continue
            if self.apagado("contrato", numero, f"Contrato {numero}"):
                continue
            if self.db.scalar(select(Contrato.id).where(Contrato.tenant_id == self.t, Contrato.numero == numero)):
                self.r.ressalva("contrato", f"Contrato {numero} — {nome}", "O número já está em uso na base por um contrato que não "
                                "veio da migração: não importado (nem os casos, regras e despesas dele).")
                continue
            cliente = self.clientes.get(chave_nome(c["cliente"])) or unico
            if cliente is None:
                self.r.ressalva("contrato", f"Contrato {numero} — {nome}", "Não deu para saber de qual cliente é: não importado.")
                continue
            ativo = norm(c.get("situacao") or "ativo").startswith("ativ")
            k = Contrato(tenant_id=self.t, numero=numero, tomador_id=cliente.id, nome=nome[:200], data_inicio=c.get("data_inicio"),
                         data_fim=c.get("data_fim"), ativo=ativo,
                         observacao="Não constava na lista de contratos do sistema anterior." if ausente else None)
            self.db.add(k)
            self.db.flush()
            self.marcar("contrato", numero, k.id)
            self.contratos[numero] = k
            if ausente:
                self.r.ressalva("contrato", f"Contrato {numero} — {nome}", "Citado em faturas, casos, despesas ou regras, mas ausente "
                                "da lista de contratos: criado com o nome que apareceu nos outros arquivos.")

    # ---------------------------------------------------------------- casos
    def _montar_identidades(self) -> None:
        for c in self.o.casos:
            ident = self.identidades.setdefault(c["numero"], {}).setdefault(chave_nome(c["titulo"]) + f"|{c['contrato']}", {
                **c, "corresponsaveis": [], "situacoes": set()})
            ident["situacoes"].add(norm(c["situacao"]))
            for n in c["corresponsaveis"]:
                if n not in ident["corresponsaveis"]:
                    ident["corresponsaveis"].append(n)
            for campo in ("data_encerramento", "motivo_encerramento", "responsavel"):
                ident[campo] = ident[campo] or c[campo]
        for numero, ids in self.identidades.items():
            for ident in ids.values():
                vivas = ident["situacoes"] - {"excluido"}
                ident["excluido"] = not vivas
                ident["situacao_final"] = next(iter(sorted(vivas)), "excluido")
            ordem = sorted(ids, key=lambda k: (ids[k]["excluido"], k))
            self.vencedor[numero] = ordem[0]
            for k in ordem:
                ids[k]["perdeu_numero"] = k != ordem[0]

    def identidade(self, numero: int | None, contrato: int | None, titulo: str | None) -> tuple[int, str] | None:
        """De qual caso da origem é este número (o mesmo número pode ter sido de dois casos: um deles excluído)."""
        ids = self.identidades.get(numero or 0)
        if not ids:
            return None
        t = chave_nome(titulo)
        exato = f"{t}|{contrato}"
        if exato in ids:
            return numero, exato
        do_contrato = [k for k in ids if k.endswith(f"|{contrato}")]
        if len(ids) > 1 and len(do_contrato) == 1:
            return numero, do_contrato[0]
        do_titulo = [k for k in ids if t and k.split("|")[0] == t]
        if len(do_titulo) == 1:
            return numero, do_titulo[0]
        return numero, self.vencedor[numero]

    def caso_de(self, numero: int | None, contrato: int | None = None, titulo: str | None = None) -> Caso | None:
        ident = self.identidade(numero, contrato, titulo)
        return self.casos.get(ident) if ident else None

    def _casos(self) -> None:
        self._montar_identidades()
        ligados: Counter = Counter()  # identidades com fatura, despesa ou regra
        for ln in self.o.faturas:
            if ln["caso"] is not None and (i := self.identidade(ln["caso"], ln["contrato"], ln["caso_titulo"])):
                ligados[i] += 1
        for d in self.o.despesas:
            if d["caso"] is not None and (i := self.identidade(d["caso"], d["contrato"], d["caso_titulo"])):
                ligados[i] += 1
        motivos = {listas.slug(m.nome): m for m in self.db.scalars(select(ListaItem).where(
            ListaItem.tenant_id == self.t, ListaItem.lista == "motivo_encerramento").order_by(ListaItem.id))}
        maior = max([*self.identidades, self.db.scalar(select(func.max(Caso.numero)).where(Caso.tenant_id == self.t)) or 0, 0])
        depois: list[tuple[int, str]] = []  # perderam o número mas têm fatura/despesa: entram com número novo
        for numero in sorted(self.identidades):
            for chave, ident in sorted(self.identidades[numero].items()):
                rotulo = f"Caso {numero} — {ident['titulo']}"
                if ident["perdeu_numero"]:
                    if ligados[(numero, chave)]:
                        depois.append((numero, chave))
                    else:
                        self.r.ressalva("caso", rotulo, "O número é o mesmo de outro caso que não está excluído: este "
                                        f"({ident['situacao']}) não foi importado.")
                    continue
                if ident["excluido"] and not ligados[(numero, chave)]:
                    self.r.numeros["casos_excluidos_fora"] = int(self.r.numeros.get("casos_excluidos_fora", 0)) + 1
                    self.r.ressalva("caso", rotulo, "Excluído no sistema anterior, sem fatura nem despesa: não importado.")
                    continue
                self._caso(numero, chave, ident, numero, motivos, rotulo)
        for numero, chave in depois:
            ident = self.identidades[numero][chave]
            ja = self.obj(Caso, "caso", f"{numero}|{chave}")
            if ja is None:
                maior += 1
            self._caso(numero, chave, ident, ja.numero if ja else maior, motivos, f"Caso {numero} — {ident['titulo']}")

    def _caso(self, numero: int, chave: str, ident: dict, numero_novo: int, motivos: dict, rotulo: str) -> None:
        db = self.db
        ref = str(numero) if numero_novo == numero else f"{numero}|{chave}"
        c = self.obj(Caso, "caso", ref)
        if c is not None:
            self.casos[(numero, chave)] = c
            self.r.existentes["caso"] += 1
            return
        if self.apagado("caso", ref, rotulo):
            return
        contrato = self.contratos.get(ident["contrato"])
        if contrato is None:
            self.r.ressalva("caso", rotulo, f"O contrato {ident['contrato']} não foi importado: o caso também não.")
            return
        if db.scalar(select(Caso.id).where(Caso.tenant_id == self.t, Caso.numero == numero_novo)):
            self.r.ressalva("caso", rotulo, "O número já está em uso na base por um caso que não veio da migração: não importado.")
            return
        situacao = ident["situacao_final"].replace(" ", "")
        obs = [ident["observacoes"]] if ident.get("observacoes") else []
        status = {"emtramitacao": StatusCaso.aberto, "ativo": StatusCaso.aberto, "aberto": StatusCaso.aberto,
                  "encerrado": StatusCaso.encerrado, "suspenso": StatusCaso.suspenso, "arquivado": StatusCaso.arquivado,
                  "excluido": StatusCaso.arquivado}.get(situacao)
        if status is None:
            status = StatusCaso.aberto
            self.r.ressalva("caso", rotulo, f"Situação “{ident['situacao']}” desconhecida: entrou como ativo.")
        if ident["excluido"]:
            obs.append("Excluído no sistema anterior (mantido arquivado porque tem fatura ou despesa).")
        if numero_novo != numero:
            obs.append(f"No sistema anterior tinha o nº {numero}, que também é o de outro caso: aqui recebeu o nº {numero_novo}.")
            self.r.ressalva("caso", rotulo, f"Excluído na origem, com o mesmo número de outro caso e com fatura ou despesa: "
                                            f"importado arquivado com o nº {numero_novo}.")
        encerramento = ident["data_encerramento"] if status == StatusCaso.encerrado else None
        if status == StatusCaso.encerrado and not encerramento:
            self.r.ressalva("caso", rotulo, "Encerrado sem data de encerramento na origem: informe a data na ficha.")
        if encerramento and ident["data_criacao"] and encerramento < ident["data_criacao"]:
            encerramento = ident["data_criacao"]
        motivo = None
        if status == StatusCaso.encerrado and ident["motivo_encerramento"]:
            nome = _separar_palavras(ident["motivo_encerramento"])
            motivo = motivos.get(listas.slug(nome)) or motivos.get(listas.slug(ident["motivo_encerramento"]))
            if motivo is None:
                ordem = (db.scalar(select(func.max(ListaItem.ordem)).where(ListaItem.tenant_id == self.t,
                                                                           ListaItem.lista == "motivo_encerramento")) or 0) + 1
                motivo = ListaItem(tenant_id=self.t, lista="motivo_encerramento", nome=nome[:150], ordem=ordem)
                db.add(motivo)
                db.flush()
                motivos[listas.slug(nome)] = motivo
                self.r.criados["motivo_encerramento"] += 1
        tipo = norm(ident.get("tipo"))
        resp = self.usuarios.get(chave_nome(ident["responsavel"]))
        area = self.areas.get(listas.slug(ident["area"])) if ident["area"] else None
        c = Caso(tenant_id=self.t, numero=numero_novo, contrato_id=contrato.id, titulo=ident["titulo"][:250] or f"Caso {numero}",
                 area_id=area.id if area else None, responsavel_id=resp.id if resp else None, status=status,
                 data_abertura=ident["data_criacao"], data_encerramento=encerramento,
                 tipo_caso="administrativo" if "administrativo" in tipo else "contencioso" if ("contencioso" in tipo or "judicial" in tipo) else "consultivo",
                 motivo_encerramento_id=motivo.id if motivo else None, observacoes="\n".join(obs) or None)
        equipe = [u for n in ident["corresponsaveis"] if (u := self.usuarios.get(chave_nome(n))) and (not resp or u.id != resp.id)]
        c.equipe = [CasoEquipe(usuario_id=uid) for uid in dict.fromkeys(u.id for u in equipe)]
        db.add(c)
        regras_caso.ao_criar(db, c)  # o caminho das importações: extensão do tipo e o cliente entre as partes
        db.flush()
        self.marcar("caso", ref, c.id)
        self.casos[(numero, chave)] = c

    # ---------------------------------------------------------------- regras de cobrança
    def _tabela(self, nome: str | None) -> TabelaPreco | None:
        return self.tabelas.get(chave_nome(nome)) if nome else None

    def _regras(self) -> None:
        db = self.db
        o = self.o
        sem_tabela: set[str] = set()
        vistos: Counter = Counter()
        for r in o.regras_hora:
            assinatura = f"{'prog' if r['faixas'] else 'hora'}:{r['contrato']}:{r['caso'] or '-'}"
            vistos[assinatura] += 1
            chave = f"{assinatura}:{vistos[assinatura]}"
            rotulo = f"Contrato {r['contrato']}" + (f", caso {r['caso']}" if r["caso"] else "") + " — por hora"
            regra = self.obj(RegraCobranca, "regra", chave)
            if regra is None and not self.apagado("regra", chave, rotulo):
                contrato = self.contratos.get(r["contrato"])
                caso = self.caso_de(r["caso"], r["contrato"], r["caso_titulo"]) if r["caso"] else None
                if contrato is None or (r["caso"] and caso is None):
                    self.r.ressalva("regra", rotulo, "O contrato ou o caso da regra não foi importado: a regra também não.")
                    continue
                tabela = self._tabela(r["tabela"])
                obs = []
                if r["limite"] > 0:
                    obs.append(f"Teto de {brl(r['limite'])} no sistema anterior (o MayaJus não tem teto por regra: acompanhe por fora).")
                    self.r.ressalva("regra", rotulo, f"A regra tinha “Limite da regra” de {brl(r['limite'])}. O MayaJus não tem "
                                    "teto de valor por regra: ficou anotado na observação da regra.", r["limite"])
                regra = RegraCobranca(tenant_id=self.t, contrato_id=contrato.id, caso_id=caso.id if caso else None, tipo=TipoRegra.hora,
                                      descricao="Honorários por hora trabalhada", data_inicio=r["data_inicio"], data_fim=r["data_fim"],
                                      tabela_preco_id=tabela.id if tabela else None, ativo=r["ativa"], faixas_modo="escalonada")
                faixas = self._faixas(r, rotulo, sem_tabela)
                if r["faixas"] and faixas:
                    regra.faixas = faixas
                    regra.tabela_preco_id = regra.tabela_preco_id or next((f.tabela_preco_id for f in reversed(faixas) if f.tabela_preco_id), None)
                    obs.append("Tabela progressiva do sistema anterior: " + "; ".join(
                        f"de {f['de']:g} a {f['ate']:g} h" if f["ate"] is not None else f"a partir de {f['de']:g} h" for f in
                        [{"de": float(x["de"]), "ate": float(x["ate"]) if x["ate"] is not None else None} for x in r["faixas"]])
                        + ". A origem não diz se a franquia é por mês; aqui as faixas contam as horas do mês do lançamento.")
                if r["tabela"] and tabela is None and not r["faixas"]:
                    sem_tabela.add(r["tabela"])
                regra.observacao = "\n".join(obs) or None
                db.add(regra)
                db.flush()
                self.marcar("regra", chave, regra.id)
                self.r.criados["regra_hora_faixas" if r["faixas"] else "regra_hora"] += 1
            elif regra is not None:
                self.r.existentes["regra"] += 1
            if regra is not None and (regra.ativo or (r["contrato"], r["caso"]) not in self.regra_hora):
                self.regra_hora[(r["contrato"], r["caso"])] = regra
        for nome in sorted(sem_tabela):
            self.r.ressalva("tabela_preco", nome, "As regras por hora usam esta tabela de preço, que não existe na base: entraram "
                            "sem tabela (hora lançada sai com aviso). Informe --tabela-preco ou cadastre a tabela.")
        ativas = Counter(r["contrato"] for r in o.regras_hora if r["ativa"] and not r["caso"])
        for contrato, n in sorted(ativas.items()):
            if n > 1:
                self.r.ressalva("regra", f"Contrato {contrato}", f"A origem tem {n} regras por hora ATIVAS no contrato: entraram "
                                "todas, mas o MayaJus usa uma só por contrato. Desative as que sobram.")

        em_vigor, so_cancelada = casar_fixas(o.regras_fixo, o.faturas)
        self.fixas_em_vigor = em_vigor
        vistos.clear()
        quadro: Counter = Counter()
        for j, r in enumerate(o.regras_fixo):
            assinatura = f"fixo:{r['contrato']}:{r['caso'] or '-'}:{r['data']}:{r['valor']}"
            vistos[assinatura] += 1
            chave = f"{assinatura}:{vistos[assinatura]}"
            rotulo = f"Contrato {r['contrato']}" + (f", caso {r['caso']}" if r["caso"] else "") + f" — parcela fixa de {r['data']:%d/%m/%Y}" \
                if r["data"] else f"Contrato {r['contrato']} — parcela fixa sem data"
            status = "ativa" if r["ativa"] else "inativa"
            if r["valor"] <= 0:
                destino = "valor zero"
            elif j in em_vigor:
                destino = "faturada (" + norm(o.faturas[em_vigor[j]]["situacao"]) + ")"
            elif j in so_cancelada:
                destino = "só em fatura cancelada"
            else:
                destino = "sem fatura"
            quadro[(status, destino)] += 1
            regra = self.obj(RegraCobranca, "regra", chave)
            if regra is None and not self.apagado("regra", chave, rotulo):
                contrato = self.contratos.get(r["contrato"])
                caso = self.caso_de(r["caso"], r["contrato"], r["caso_titulo"]) if r["caso"] else None
                if contrato is None or (r["caso"] and caso is None):
                    self.r.ressalva("regra", rotulo, "O contrato ou o caso da regra não foi importado (ex.: caso excluído sem "
                                    f"fatura nem despesa): a regra ({status}, {destino}) também não.", r["valor"])
                    continue
                obs = []
                if r["valor"] <= 0:
                    obs.append("Valor zero no sistema anterior: entrou inativa (defina o valor e ative, se for cobrar).")
                elif not r["ativa"]:
                    obs.append("Inativa no sistema anterior.")
                elif j in em_vigor:
                    obs.append(f"Já faturada no sistema anterior (NH {o.faturas[em_vigor[j]]['nota']}).")
                regra = RegraCobranca(tenant_id=self.t, contrato_id=contrato.id, caso_id=caso.id if caso else None, tipo=TipoRegra.fixo,
                                      descricao=r["observacao"] or "Honorários — valor fixo", valor=r["valor"], data_pagamento=r["data"],
                                      ativo=bool(r["ativa"] and r["valor"] > 0 and r["data"]), observacao="\n".join(obs) or None)
                db.add(regra)
                db.flush()
                self.marcar("regra", chave, regra.id)
                self.r.criados["regra_fixa"] += 1
            elif regra is not None:
                self.r.existentes["regra"] += 1
            if regra is None:
                continue
            self.regras_fixas[j] = regra
            if r["ativa"] and r["valor"] > 0 and j not in em_vigor:
                atrasada = bool(r["data"] and r["data"] < self.hoje)
                extra = " A única fatura com este valor foi cancelada: a cobrança continua em aberto." if j in so_cancelada else ""
                self.r.ressalva("parcela_a_cobrar", rotulo, "Parcela fixa ATIVA sem fatura em vigor: fica em Itens a faturar na data dela"
                                + (" (data já passada: confira se está mesmo em aberto ou se foi cobrada por fora)." if atrasada else ".") + extra,
                                r["valor"])
        self.r.numeros["quadro_fixas"] = dict(sorted(quadro.items()))
        usadas = set(em_vigor.values())
        sobra = [ln for i, ln in enumerate(o.faturas) if norm(ln["regra"]) == "valor fixo" and ln["nota"] is not None
                 and i not in usadas and norm(ln["situacao"]) != "cancelada" and (ln["valor"] or ZERO) > 0]
        if o.regras_fixo and sobra:
            self.r.numeros["linhas_fixas_sem_parcela"] = (len(sobra), sum((ln["valor"] for ln in sobra), ZERO))
        if o.regras_evento:
            self.r.numeros["regras_evento"] = (len(o.regras_evento), sum(1 for r in o.regras_evento if r["ativa"]),
                                               sum((r["valor"] for r in o.regras_evento), ZERO))
            for r in o.regras_evento:
                if r["ativa"] or r["valor"] > 0:
                    self.r.ressalva("regra_evento", f"Contrato {r['contrato']}" + (f", caso {r['caso']}" if r["caso"] else ""),
                                    f"Cobrança por evento ({r['evento'] or 'evento'}, {'ativa' if r['ativa'] else 'inativa'}): o MayaJus "
                                    "não tem cobrança por evento. Não importada.", r["valor"])
        if not (o.regras_hora or o.regras_fixo):
            fixos = [c for c in o.contratos if any(norm(x) == "valor fixo" for x in c["regras"])]
            hora = [c for c in o.contratos if any("hora" in norm(x) for x in c["regras"])]
            if fixos or hora:
                self.r.ressalva("regra", f"{len(hora)} contrato(s) por hora e {len(fixos)} com valor fixo",
                                "A planilha de Regras de Cobrança não veio: nenhuma regra foi criada. Exporte o relatório de regras "
                                "ou recadastre as regras nos contratos.")

    def _faixas(self, r: dict, rotulo: str, sem_tabela: set[str]) -> list[RegraFaixa]:
        origem = r["faixas"]
        if not origem:
            return []
        if any(f["ate"] is None for f in origem[:-1]):
            self.r.ressalva("regra", rotulo, "Tabela progressiva com faixa intermediária sem fim: entrou como regra por hora simples.")
            return []
        saida = []
        for n, f in enumerate(origem, start=1):
            ultima = n == len(origem)
            de = ZERO if n == 1 else origem[n - 2]["ate"]
            faixa = RegraFaixa(ordem=n, de=de, ate=None if ultima else f["ate"])
            tabela = self._tabela(f["tabela"])
            if f["valor_fixo"] > 0:
                faixa.forma, faixa.valor = FormaFaixa.fixo, f["valor_fixo"]
            elif tabela is not None:
                faixa.forma, faixa.tabela_preco_id = FormaFaixa.tabela, tabela.id
            elif f["percentual"] > 0:
                faixa.forma, faixa.percentual = FormaFaixa.percentual, f["percentual"]
            elif chave_nome(f["tabela"]) in ("zerada", "zero", "zerado", ""):
                # horas sem cobrança: valor/hora zero (valor fixo zero criaria um item de R$ 0,00 todo mês)
                faixa.forma, faixa.valor = FormaFaixa.hora, ZERO
            else:
                faixa.forma, faixa.percentual = FormaFaixa.percentual, Decimal(100)  # 100% da tabela padrão da regra
                sem_tabela.add(f["tabela"])
            saida.append(faixa)
        return saida

    # ---------------------------------------------------------------- emissora
    def _emissora(self) -> None:
        db = self.db
        nome = (self.o.escritorio or db.get(Tenant, self.t).nome or "Escritório")[:200]
        pedido = so_digitos(self.op.emissora_cnpj)
        if pedido and not cnpj_valido(pedido):
            raise MigracaoErro(f"--emissora-cnpj: {self.op.emissora_cnpj} não é um CNPJ válido.")
        x = self.ref("emissora", "principal")
        e = db.get(Emissora, x.registro_id) if x else None
        if e is not None:
            provisoria = bool((x.dados or {}).get("provisoria"))
            if pedido and provisoria and e.cnpj != pedido:
                if db.scalar(select(Emissora.id).where(Emissora.tenant_id == self.t, Emissora.cnpj == pedido, Emissora.id != e.id)):
                    self.r.ressalva("emissora", nome, "O CNPJ informado já é de outra empresa emissora da base: a provisória ficou como estava.")
                else:
                    e.cnpj, e.nome_fantasia = pedido, None
                    x.dados = {"provisoria": False}
                    self.r.criados["emissora_cnpj_completado"] += 1
            self.r.existentes["emissora"] += 1
        elif pedido:
            e = db.scalar(select(Emissora).where(Emissora.tenant_id == self.t, Emissora.cnpj == pedido).order_by(Emissora.id))
            if e is not None:
                self.marcar("emissora", "principal", e.id, {"existente": True}, novo=False)
            else:
                e = Emissora(tenant_id=self.t, razao_social=nome, cnpj=pedido, ccm="", ativa=True)
                db.add(e)
                db.flush()
                self.marcar("emissora", "principal", e.id, {"provisoria": False})
                self.r.ressalva("emissora", nome, "Empresa emissora criada só com nome e CNPJ: complete inscrição municipal, endereço, "
                                "dados bancários e certificado em Cadastros › Emissoras antes de emitir.")
        else:
            ativas = list(db.scalars(select(Emissora).where(Emissora.tenant_id == self.t, Emissora.ativa).order_by(Emissora.id)))
            if len(ativas) > 1:
                raise MigracaoErro("A base tem mais de uma empresa emissora ativa: diga qual com --emissora-cnpj.")
            if ativas:
                e = ativas[0]
                self.marcar("emissora", "principal", e.id, {"existente": True}, novo=False)
            else:
                cnpj, fantasia = "", None
                if self.op.demonstracao:
                    from app.modules.migracao import demonstracao

                    cnpj = demonstracao.cnpj_ficticio(self, nome)
                    fantasia = "Demonstração — CNPJ fictício"
                    self.r.ficticios["cnpj"] += 1
                e = Emissora(tenant_id=self.t, razao_social=nome, nome_fantasia=fantasia, cnpj=cnpj, ccm="", ativa=True)
                db.add(e)
                db.flush()
                self.marcar("emissora", "principal", e.id, {"provisoria": True, "ficticio": bool(cnpj)})
                self.r.ressalva("emissora", nome, ("Empresa emissora criada com CNPJ FICTÍCIO para demonstração" if cnpj else
                                                   "Empresa emissora PROVISÓRIA, sem CNPJ (a origem não informa)")
                                + ": complete o cadastro em Cadastros › Emissoras (ou rode de novo com --emissora-cnpj) antes de emitir.")
        self.emissora = e
        if self.op.demonstracao and (self.ref("emissora", "principal").dados or {}).get("ficticio"):
            cfg = nfse_service.config_nfse(db, self.t)
            if cfg.prefeitura_modo == "producao":
                cfg.prefeitura_modo = "teste"
                self.r.criados["prefeitura_modo_teste"] += 1
                self.r.ressalva("configuracao", "Configurações › Prefeitura", "Passou de Produção para Teste: a emissora tem CNPJ fictício.")

    # ---------------------------------------------------------------- pagadores
    def _pagador(self, nome: str, doc_da_linha: str, cliente: Tomador | None) -> Tomador | None:
        chave = chave_nome(nome)
        if cliente is not None and chave == chave_nome(cliente.nome):
            return cliente
        if chave in self.clientes:
            return self.clientes[chave]
        if chave in self.pagadores:
            return self.pagadores[chave]
        db = self.db
        doc = self.op.pagadores.get(chave, "")
        # a exportação repete o CNPJ do cliente na coluna do pagador: só vale quando é um documento diferente
        if not doc and doc_da_linha and cnpj_valido(doc_da_linha) and (cliente is None or doc_da_linha != cliente.cpf_cnpj):
            doc = doc_da_linha
        x = self.ref("pagador", chave)
        t = db.get(Tomador, x.registro_id) if x else None
        if t is None and x is not None:
            self.r.ressalva("excluido_depois", nome, "Pagador veio na migração e foi excluído depois: a fatura ficou no nome do cliente.")
            self.pagadores[chave] = cliente
            return cliente
        if t is None:
            t = self._tomador_existente(doc, chave)
            if t is not None:
                self.marcar("pagador", chave, t.id, {"existente": True}, novo=False)
                self.reaproveitados.add(t.id)
        else:
            self.r.existentes["pagador"] += 1
        ficticio = False
        if t is None or (not t.cpf_cnpj and not (x and (x.dados or {}).get("existente"))):
            # pagador sem CNPJ fica sem documento mesmo na demonstração: um CNPJ inventado pode ser de uma empresa real
            if doc and db.scalar(select(Tomador.id).where(Tomador.tenant_id == self.t, Tomador.cpf_cnpj == doc,
                                                         Tomador.id != (t.id if t else 0))):
                self.r.ressalva("pagador", nome, f"O CNPJ informado ({doc}) já é de outro cliente da base: pagador ficou sem documento.")
                doc, ficticio = "", False
        if t is None:
            obs = "Pagador de faturas no sistema anterior (migração)." + (" CNPJ fictício para demonstração." if ficticio else "")
            t = Tomador(tenant_id=self.t, tipo="PJ", nome=nome[:200], cpf_cnpj=doc or None, emails=[], telefones=[], enderecos=[],
                        contatos=[], observacoes=obs)
            db.add(t)
            db.flush()
            self.marcar("pagador", chave, t.id, {"ficticio": ficticio})
            if ficticio:
                self.r.ficticios["cnpj"] += 1
        elif not t.cpf_cnpj and doc and not (x and (x.dados or {}).get("existente")):
            t.cpf_cnpj = doc
            if ficticio:
                t.observacoes = ((t.observacoes or "") + " CNPJ fictício para demonstração.").strip()
                self.r.ficticios["cnpj"] += 1
            self.ref("pagador", chave).dados = {"ficticio": ficticio}
            db.flush()
            self.r.criados["pagador_cnpj_completado"] += 1
        if not t.cpf_cnpj:
            self.r.ressalva("pagador", nome, "A origem não traz o CNPJ deste pagador (a coluna repete o do cliente): cadastrado sem "
                            "documento. Informe em --pagadores ou complete o cadastro antes de emitir nota para ele.")
        self.pagadores[chave] = t
        return t

    def _dados_da_receita(self) -> None:
        """Completa pelo CNPJ (consulta pública da Receita, a mesma do campo CNPJ das telas) o que a origem não trouxe:
        endereço, telefone e e-mail. Só preenche campo vazio, só grava se a razão social bater com o nome e nunca mexe
        em cadastro que já estava na base. Falha de consulta vira ressalva: a migração segue."""
        if not self.op.receita:
            return
        vistos: set[int] = set()
        for t in [*self.clientes.values(), *self.pagadores.values()]:
            if t is None or t.id in vistos or t.id in self.reaproveitados:
                continue
            vistos.add(t.id)
            doc = so_digitos(t.cpf_cnpj)
            if len(doc) != 14:
                continue
            try:
                d = consultar_receita(doc)
            except Exception as e:  # sem internet, CNPJ inexistente, serviço fora
                self.r.ressalva("receita", t.nome, f"Não deu para consultar o CNPJ {doc} na Receita ({e}): endereço não completado.")
                continue
            if not d:
                continue
            if not razao_bate(t.nome, d.get("razao_social") or ""):
                self.r.ressalva("receita", t.nome, f"O CNPJ {doc} é de “{d.get('razao_social')}” na Receita, nome diferente do "
                                "cadastro: nada foi completado. Confira o documento.")
                continue
            if d.get("situacao") and d["situacao"] != "ATIVA":
                self.r.ressalva("receita", t.nome, f"CNPJ {doc} está {d['situacao']} na Receita.")
            mudou = False
            limites = {"cep": 8, "logradouro": 150, "numero": 10, "complemento": 60, "bairro": 80, "cidade": 80, "uf": 2, "telefone": 20}
            for k, n in limites.items():
                if not getattr(t, k) and d.get(k):
                    setattr(t, k, str(d[k])[:n])
                    mudou = True
            if not t.emails and "@" in (d.get("email") or ""):
                t.emails = [d["email"]]
                mudou = True
            if mudou:
                self.r.criados["cadastro_completado_pela_receita"] += 1
        self.db.flush()

    def _pagadores_dos_contratos(self) -> None:
        """Contrato em que TODAS as notas saíram para o mesmo pagador, diferente do cliente: ele vira o pagador do contrato."""
        por_contrato: dict[int, set[str]] = defaultdict(set)
        for ln in self.o.faturas:
            if ln["nota"] is not None and ln["contrato"] is not None:
                por_contrato[ln["contrato"]].add(chave_nome(ln["pagador"]))
        for numero, nomes in sorted(por_contrato.items()):
            contrato = self.contratos.get(numero)
            if contrato is None or len(nomes) != 1:
                if contrato is not None and any(n in self.pagadores for n in nomes):
                    self.r.ressalva("pagador", f"Contrato {numero} — {contrato.nome}", "As notas do contrato saíram para pagadores "
                                    "diferentes: o contrato ficou com o padrão (o cliente) e cada fatura guarda o pagador da época.")
                continue
            pagador = self.pagadores.get(next(iter(nomes)))
            if pagador is None or pagador.id == contrato.tomador_id or contrato.pagadores:
                continue
            if self.ref("contrato_pagador", numero) is not None:
                continue
            contrato.pagadores.append(ContratoPagador(tomador_id=pagador.id, percentual=Decimal(100), ordem=0))
            self.db.flush()
            self.marcar("contrato_pagador", numero, contrato.pagadores[-1].id)

    # ---------------------------------------------------------------- faturas (NH) e notas fiscais
    def _lote(self) -> Lote:
        e = self.emissora
        lote = self.obj(Lote, "lote", e.id)
        if lote is None:
            lote = Lote(tenant_id=self.t, numero=nfse_service.proximo_numero_lote(self.db, self.t), emissora_id=e.id,
                        arquivo_origem="Migração do sistema anterior", hash_arquivo=hashlib.sha256(f"migracao:{self.t}:{e.id}".encode()).hexdigest(),
                        status=StatusLote.concluido, eventos=[], qtd=0, valor_total=ZERO, iss_total=ZERO,
                        mensagem="Notas emitidas no sistema anterior: sem XML nem PDF.", concluido_em=datetime.now(UTC))
            lote.evento("migracao", "Notas fiscais trazidas do sistema anterior (só os números e os valores).")
            self.db.add(lote)
            self.db.flush()
            self.marcar("lote", e.id, lote.id)
        return lote

    def _faturas(self) -> None:
        db, o, e = self.db, self.o, self.emissora
        cfg = nfse_service.config_nfse(db, self.t)
        prazo = 0 if cfg.fatura_vencimento_modo == "emissao" else (cfg.fatura_dias_vencimento if cfg.fatura_dias_vencimento is not None else 10)
        servico = fat_service.texto_servico(db, self.t)
        fixa_da_linha = {i: j for j, i in self.fixas_em_vigor.items()}
        indice = {id(ln): i for i, ln in enumerate(o.faturas)}
        totais: dict[str, Decimal] = defaultdict(Decimal)
        por_nota: dict[int, list[dict]] = defaultdict(list)
        sem_numero = []
        for ln in o.faturas:
            if ln["tipo_nota"] == "ND":
                if ln["nota"] is not None:
                    self.nd_reais[ln["nota"]].append(ln)
                continue
            totais[norm(ln["situacao"]) or "sem situação"] += ln["valor"] or ZERO
            if ln["moeda"] and norm(ln["moeda"]) not in ("r$", "real", "brl"):
                self.r.ressalva("fatura", f"NH {ln['nota']}", f"Linha em moeda {ln['moeda']}: entrou pelo “Valor em real”.", ln["valor"])
            (por_nota[ln["nota"]] if ln["nota"] is not None else sem_numero).append(ln)
        self.r.totais_origem = dict(totais)
        if sem_numero:
            total = sum((ln["valor"] or ZERO for ln in sem_numero), ZERO)
            self.r.numeros["linhas_sem_numero"] = (len(sem_numero), total)
            for ln in sem_numero:
                self.r.ressalva("fatura_sem_numero", f"Contrato {ln['contrato']} — {ln['contrato_nome']}",
                                f"Linha {norm(ln['situacao'])} de {ln['data']:%d/%m/%Y} sem número de nota: não virou fatura."
                                if ln["data"] else "Linha sem número de nota: não virou fatura.", ln["valor"])
        lote = None
        notas_do_lote = 0
        for numero in sorted(por_nota):
            linhas = por_nota[numero]
            p = linhas[0]
            rotulo = f"NH {numero}"
            for campo, nome in (("pagador", "pagador"), ("situacao", "situação"), ("data", "data de faturamento"), ("nfse", "NFS-e")):
                if len({ln[campo] for ln in linhas}) > 1:
                    self.r.ressalva("fatura", rotulo, f"As linhas da nota trazem mais de um(a) {nome}: valeu o da primeira linha.")
            fat = self.obj(Fatura, "NH", numero)
            if fat is not None:
                self._pagador(p["pagador"], p["pagador_doc"], self.clientes.get(chave_nome(p["cliente"])))  # CNPJ que chegou depois
                self.nh[numero] = fat
                self.r.existentes["NH"] += 1
                self._religar_itens(fat, numero, linhas, fixa_da_linha, indice)
                continue
            valor = sum((ln["valor"] or ZERO for ln in linhas), ZERO)
            if self.apagado("NH", numero, rotulo):
                self.fora[norm(p["situacao"])] += valor
                continue
            if db.scalar(select(Fatura.id).where(Fatura.emissora_id == e.id, Fatura.tipo == TipoFatura.honorarios, Fatura.numero == numero)):
                self.r.ressalva("fatura", rotulo, "O número já está em uso na base por uma fatura que não veio da migração: não importada.", valor)
                self.fora[norm(p["situacao"])] += valor
                continue
            if p["data"] is None:
                self.r.ressalva("fatura", rotulo, "Sem data de faturamento na origem: não importada.", valor)
                self.fora[norm(p["situacao"])] += valor
                continue
            situacao = norm(p["situacao"])
            status = {"quitada": StatusFatura.paga, "paga": StatusFatura.paga, "cancelada": StatusFatura.cancelada,
                      "emitida": StatusFatura.aberta, "aberta": StatusFatura.aberta}.get(situacao)
            if status is None:
                status = StatusFatura.aberta
                self.r.ressalva("fatura", rotulo, f"Situação “{p['situacao']}” desconhecida: entrou em aberto.", valor)
            pago_em = None
            if status == StatusFatura.paga:
                pago_em = p["recebido_em"] or p["data"]
                if not p["recebido_em"]:
                    self.r.ressalva("fatura", rotulo, "Quitada sem data de recebimento: usei a data de faturamento.", valor)
            contratos_num = list(dict.fromkeys(ln["contrato"] for ln in linhas if ln["contrato"] is not None))
            unico = self.contratos.get(contratos_num[0]) if len(contratos_num) == 1 else None
            cliente = self.clientes.get(chave_nome(p["cliente"]))
            pagador = self._pagador(p["pagador"], p["pagador_doc"], cliente)
            desc = [f"{servico} — {unico.nome}" if unico is not None else servico]
            rotulos_itens = []
            for ln in linhas:
                regra = {"por hora trabalhada": "Por hora trabalhada", "valor fixo": "Valor fixo"}.get(norm(ln["regra"]), ln["regra"])
                rotulos_itens.append(" — ".join(x for x in (ln["contrato_nome"] or (f"Contrato {ln['contrato']}" if ln["contrato"] else ""), regra) if x)
                                     or "Honorários")
            desc += [f"- {x}" for x in dict.fromkeys(rotulos_itens)] if unico is None else []
            fat = Fatura(tenant_id=self.t, emissora_id=e.id, tipo=TipoFatura.honorarios, origem="faturamento",
                         contrato_id=unico.id if unico is not None else None, tomador_id=pagador.id if pagador else None,
                         numero=numero, ano=p["data"].year, data_emissao=p["data"],
                         data_vencimento=pago_em or p["data"] + timedelta(days=prazo), descricao="\n".join(desc), valor=valor,
                         status=status, pago_em=pago_em, observacao=OBS_MIGRADA + " Vencimento estimado (a origem não informa).")
            db.add(fat)
            db.flush()
            cancelada = status == StatusFatura.cancelada
            for k, (ln, texto_item) in enumerate(zip(linhas, rotulos_itens, strict=True), start=1):
                tipo = "hora" if "hora" in norm(ln["regra"]) else "fixo"
                caso = self.caso_de(ln["caso"], ln["contrato"], ln["caso_titulo"]) if ln["caso"] is not None else None
                if ln["caso"] is not None and caso is None:
                    self.r.ressalva("fatura", rotulo, f"Item do caso {ln['caso']} ({ln['caso_titulo']}), que não foi importado: o item entrou sem caso.", ln["valor"])
                regra, chave = None, f"mig:{self.t}:NH:{numero}:{k}"
                j = fixa_da_linha.get(indice[id(ln)])
                if not cancelada and j is not None and j in self.regras_fixas:
                    # a parcela fixa fica cobrada com a mesma chave que o sistema usa: não reaparece em Itens a faturar
                    regra = self.regras_fixas[j]
                    chave = fat_service.chave_parcela(regra.id, regra.data_pagamento)
                elif not cancelada and tipo == "hora" and ln["contrato"] is not None:
                    regra = self.regra_hora.get((ln["contrato"], ln["caso"])) or self.regra_hora.get((ln["contrato"], None))
                item = FaturaItem(fatura_id=fat.id, tipo=tipo, regra_id=regra.id if regra else None, caso_id=caso.id if caso else None,
                                  competencia=ln["competencia"], chave_cobranca=chave, data=p["data"], descricao=texto_item,
                                  valor=ln["valor"] or ZERO)
                db.add(item)
                if tipo == "hora" and not cancelada:
                    self.itens_hora.append((item, ln, fat))
            db.flush()
            self.marcar("NH", numero, fat.id)
            self.nh[numero] = fat
            if p["nfse"] is not None:
                if lote is None:
                    lote = self._lote()
                if self._nota_fiscal(fat, p, pagador, lote, notas_do_lote + 1, valor):
                    notas_do_lote += 1
        if lote is not None and notas_do_lote:
            lote.qtd = (lote.qtd or 0) + notas_do_lote
            lote.qtd_emitidas = (lote.qtd_emitidas or 0) + notas_do_lote
            lote.valor_total = db.scalar(select(func.coalesce(func.sum(Rps.valor), 0)).where(Rps.lote_id == lote.id)) or ZERO
        # horas de demonstração também para as faturas que já estavam na base (a opção pode vir numa 2ª rodada)
        if self.op.demonstracao:
            ja = {i.id for i, _, _ in self.itens_hora}
            for numero, fat in self.nh.items():
                if fat.status == StatusFatura.cancelada:
                    continue
                por_chave = {i.chave_cobranca: i for i in fat.itens}
                for k, ln in enumerate(por_nota.get(numero, []), start=1):
                    item = por_chave.get(f"mig:{self.t}:NH:{numero}:{k}")
                    if item is not None and item.tipo == "hora" and item.id not in ja:
                        self.itens_hora.append((item, ln, fat))

    def _religar_itens(self, fat: Fatura, numero: int, linhas: list[dict], fixa_da_linha: dict, indice: dict) -> None:
        """Fatura que já tinha vindo: se as regras chegaram depois, liga os itens às parcelas fixas e à regra por hora."""
        if fat.status == StatusFatura.cancelada:
            return
        por_chave = {i.chave_cobranca: i for i in fat.itens}
        for k, ln in enumerate(linhas, start=1):
            item = por_chave.get(f"mig:{self.t}:NH:{numero}:{k}")
            if item is None:
                continue
            j = fixa_da_linha.get(indice[id(ln)])
            if j is not None and j in self.regras_fixas:
                regra = self.regras_fixas[j]
                chave = fat_service.chave_parcela(regra.id, regra.data_pagamento)
                if self.db.scalar(select(FaturaItem.id).where(FaturaItem.chave_cobranca == chave)) is None:
                    item.regra_id, item.chave_cobranca = regra.id, chave
                    self.r.criados["item_ligado_a_regra"] += 1
            elif item.tipo == "hora" and item.regra_id is None and ln["contrato"] is not None:
                regra = self.regra_hora.get((ln["contrato"], ln["caso"])) or self.regra_hora.get((ln["contrato"], None))
                if regra is not None:
                    item.regra_id = regra.id
                    self.r.criados["item_ligado_a_regra"] += 1

    def _nota_fiscal(self, fat: Fatura, p: dict, pagador: Tomador | None, lote: Lote, linha: int, valor: Decimal) -> bool:
        db, e, numero = self.db, self.emissora, p["nfse"]
        rotulo = f"NFS-e {numero} (NH {fat.numero})"
        if self.obj(Nfse, "nfse", numero) is not None or self.ref("nfse", numero) is not None:
            self.r.ressalva("nota", rotulo, "Este número de NFS-e já veio na migração ligado a outra fatura: a fatura ficou sem nota.", valor)
            return False
        if db.scalar(select(Nfse.id).where(Nfse.emissora_id == e.id, Nfse.numero == numero)):
            self.r.ressalva("nota", rotulo, "O número já está em uso na base por uma nota que não veio da migração: a fatura ficou sem nota.", valor)
            return False
        serie = SERIE_RPS if e.serie_rps != SERIE_RPS else "MIGR"
        chave = f"{e.id}:{serie}:{numero}"
        if db.scalar(select(Rps.id).where(Rps.chave_emissao == chave)):
            self.r.ressalva("nota", rotulo, "Já existe um RPS de migração com este número: a fatura ficou sem nota.", valor)
            return False
        cancelada = fat.status == StatusFatura.cancelada
        tom = {"tipo": pagador.tipo, "nome": pagador.nome, "cpf_cnpj": pagador.cpf_cnpj, "logradouro": pagador.logradouro,
               "numero": pagador.numero, "bairro": pagador.bairro, "cidade": pagador.cidade, "uf": pagador.uf, "cep": pagador.cep,
               "email": (pagador.emails or [None])[0]} if pagador else {}
        rps = Rps(lote_id=lote.id, emissora_id=e.id, linha=(lote.qtd or 0) + linha, tipo_rps="RPS", serie=serie, numero=numero,
                  data_emissao=p["data"], situacao="C" if cancelada else "T", tomador_id=pagador.id if pagador else None,
                  tomador_novo=False, cod_servico="", aliquota=ZERO, valor=valor, deducoes=ZERO, iss=ZERO, iss_retido=False,
                  discriminacao=fat.descricao, dados_json={"tomador": tom, "migrada": True, "fatura_id": fat.id},
                  status=StatusRps.emitido, erros_json=[], chave_emissao=chave)
        db.add(rps)
        db.flush()
        pago = fat.status == StatusFatura.paga
        recebido = p["recebido"] if pago and p["recebido"] and p["recebido"] > 0 else None
        nota = Nfse(tenant_id=self.t, rps_id=rps.id, emissora_id=e.id, tomador_id=pagador.id if pagador else None, numero=numero,
                    cod_verificacao="", data_emissao=datetime.combine(p["data"], time(12, 0), tzinfo=UTC), valor=valor, iss=ZERO,
                    status=StatusNfse.cancelada if cancelada else StatusNfse.emitida,
                    motivo_cancelamento="Cancelada no sistema anterior." if cancelada else None, simulada=False,
                    pago_em=fat.pago_em if pago else None, valor_pago=(recebido or valor) if pago else None,
                    baixa_origem="manual" if pago else None)
        db.add(nota)
        db.flush()
        fat.nfse_id = nota.id
        self.marcar("nfse", numero, nota.id)
        if pago and recebido is None:
            self.r.ressalva("nota", rotulo, "Quitada sem valor recebido na origem: o recebido ficou igual ao valor da nota.", valor)
        if pago and recebido is not None and recebido > valor:
            self.r.ressalva("nota", rotulo, f"O valor recebido ({brl(recebido)}) é MAIOR que a soma das linhas ({brl(valor)}): confira.", valor)
        return True

    # ---------------------------------------------------------------- despesas e notas de despesa (ND)
    TIPOS_DESPESA = (("custas", TipoDespesa.custas), ("guia", TipoDespesa.custas), ("cartorio", TipoDespesa.custas),
                     ("certid", TipoDespesa.custas), ("registrador", TipoDespesa.custas), ("matricula", TipoDespesa.custas),
                     ("autentic", TipoDespesa.custas), ("emolumento", TipoDespesa.custas), ("copia", TipoDespesa.copias),
                     ("xerox", TipoDespesa.copias), ("correio", TipoDespesa.correio), ("sedex", TipoDespesa.correio),
                     ("motoboy", TipoDespesa.deslocamento), ("taxi", TipoDespesa.deslocamento), ("uber", TipoDespesa.deslocamento),
                     ("metro", TipoDespesa.deslocamento), ("onibus", TipoDespesa.deslocamento), ("transporte", TipoDespesa.deslocamento),
                     ("estacionamento", TipoDespesa.deslocamento), ("viagem", TipoDespesa.deslocamento), ("km", TipoDespesa.deslocamento),
                     ("correspondente", TipoDespesa.diligencia), ("diligencia", TipoDespesa.diligencia), ("perito", TipoDespesa.honorario_perito),
                     ("pericia", TipoDespesa.honorario_perito))

    def _despesas(self) -> None:
        db, o = self.db, self.o
        if not o.despesas:
            return
        por_nota: dict[int, list[tuple[Despesa, dict]]] = defaultdict(list)
        total = com_nota = sem_nota = ZERO
        cortadas = 0
        for d in o.despesas:
            chave = f"{d['numero']}:{d['parte']}"
            rotulo = f"Despesa {d['numero']}" + (f" (parte {d['parte']})" if d["parte"] > 1 else "")
            valor = d["valor"] if d["valor"] is not None else d["valor_total"]
            total += valor or ZERO
            desp = self.obj(Despesa, "despesa", chave)
            if desp is None:
                if self.apagado("despesa", chave, rotulo):
                    continue
                caso = self.caso_de(d["caso"], d["contrato"], d["caso_titulo"])
                if caso is None:
                    self.r.ressalva("despesa", rotulo, f"O caso {d['caso']} ({d['caso_titulo']}) não existe na base nem veio na "
                                    "migração: despesa não importada.", valor)
                    continue
                if not valor or valor <= 0 or d["data"] is None:
                    self.r.ressalva("despesa", rotulo, "Sem valor ou sem data na origem: não importada.", valor)
                    continue
                categoria = norm(d["categoria"])
                tipo = next((t for trecho, t in self.TIPOS_DESPESA if trecho in categoria), TipoDespesa.outros)
                texto = " — ".join(x for x in (d["categoria"], d["descricao"]) if x)
                if d["fornecedor"] and chave_nome(d["fornecedor"]) not in chave_nome(texto):
                    texto += f" · Fornecedor: {d['fornecedor']}"
                if len(texto) > 300:
                    cortadas += 1
                lancador = self.usuarios.get(chave_nome(d["lancador"]))
                desp = Despesa(tenant_id=self.t, caso_id=caso.id, data=d["data"], tipo=tipo, descricao=texto[:300] or "Despesa",
                               valor=valor, reembolsavel=True, lancado_por_id=lancador.id if lancador else None)
                db.add(desp)
                db.flush()
                self.marcar("despesa", chave, desp.id)
            else:
                self.r.existentes["despesa"] += 1
            if d["nota"] is not None:
                com_nota += valor or ZERO
                por_nota[d["nota"]].append((desp, d))
            else:
                sem_nota += valor or ZERO
        if cortadas:
            self.r.ressalva("despesa", f"{cortadas} despesa(s)", "Descrição com mais de 300 caracteres: cortada (o MayaJus guarda 300).")
        self.r.numeros["despesas"] = {"total": total, "com_nota": com_nota, "sem_nota": sem_nota}
        nh_origem = {ln["nota"] for ln in o.faturas if ln["nota"] is not None and ln["tipo_nota"] != "ND"}
        self.r.numeros["nd_que_coincidem_com_nh"] = (len(set(por_nota) & nh_origem), len(por_nota))
        cfg = nfse_service.config_nfse(db, self.t)
        prazo = 0 if cfg.fatura_vencimento_modo == "emissao" else (cfg.fatura_dias_vencimento if cfg.fatura_dias_vencimento is not None else 10)
        e = self.emissora
        for numero in sorted(por_nota):
            pares = por_nota[numero]
            rotulo = f"ND {numero}"
            valor = sum((x.valor for x, _ in pares), ZERO)
            real = self.nd_reais.get(numero)
            x = self.ref("ND", numero)
            fat = db.get(Fatura, x.registro_id) if x else None
            if fat is None and x is not None:
                self.r.ressalva("excluido_depois", rotulo, "Veio na migração e foi excluída depois na base: não foi recriada.")
                continue
            if fat is not None:
                self.r.existentes["ND"] += 1
                if real and (x.dados or {}).get("estimada"):
                    self._nd_com_dados_reais(fat, real, x)
                self._itens_da_nd(fat, pares, ja_existia=True)
                continue
            if db.scalar(select(Fatura.id).where(Fatura.emissora_id == e.id, Fatura.tipo == TipoFatura.despesas, Fatura.numero == numero)):
                self.r.ressalva("nota_despesa", rotulo, "O número já está em uso na base por uma ND que não veio da migração: não importada. "
                                "ATENÇÃO: as despesas dela ficaram sem nota e aparecem em Itens a faturar › Despesas.", valor)
                continue
            casos_ids = {x.caso_id for x, _ in pares}
            contratos_ids = {c.contrato_id for c in db.scalars(select(Caso).where(Caso.id.in_(casos_ids)))}
            contrato = db.get(Contrato, next(iter(contratos_ids))) if len(contratos_ids) == 1 else None
            clientes_ids = {db.get(Contrato, k).tomador_id for k in contratos_ids}
            emissao = max(x.data for x, _ in pares)
            fat = Fatura(tenant_id=self.t, emissora_id=e.id, tipo=TipoFatura.despesas, origem="faturamento",
                         contrato_id=contrato.id if contrato is not None else None, tomador_id=min(clientes_ids), numero=numero,
                         ano=emissao.year, data_emissao=emissao, data_vencimento=emissao + timedelta(days=prazo),
                         descricao=(f"Reembolso de despesas — contrato #{contrato.numero} {contrato.nome}" if contrato is not None
                                    else "Reembolso de despesas"), valor=valor, status=StatusFatura.aberta)
            dados = {"estimada": True}
            if real:
                db.add(fat)
                self._nd_com_dados_reais(fat, real, None)
                dados = {"estimada": False}
            elif self.op.demonstracao:
                pago = emissao + timedelta(days=30)
                if pago <= self.hoje:
                    fat.status, fat.pago_em, fat.data_vencimento = StatusFatura.paga, pago, pago
                fat.observacao = OBS_MIGRADA + " Datas estimadas para demonstração (a origem não trouxe as notas de despesa)."
                self.r.ficticios["nd_com_datas_estimadas"] += 1
            else:
                fat.observacao = (OBS_MIGRADA + " A origem só informa o número desta nota de despesa: data de emissão estimada pela "
                                  "despesa mais recente; situação e pagamento A CONFIRMAR (entrou em aberto).")
            db.add(fat)
            db.flush()
            self.marcar("ND", numero, fat.id, dados)
            self._itens_da_nd(fat, pares)

    def _itens_da_nd(self, fat: Fatura, pares: list[tuple[Despesa, dict]], ja_existia: bool = False) -> None:
        novos = ZERO
        for desp, _ in pares:
            if desp.fatura_item_id:
                continue
            caso = self.db.get(Caso, desp.caso_id)
            item = FaturaItem(fatura_id=fat.id, tipo="despesa", caso_id=desp.caso_id, data=desp.data,
                              descricao=f"{desp.tipo.value.replace('_', ' ').capitalize()} — {desp.descricao}"
                              + (f" · Caso #{caso.numero}" if caso else ""), valor=desp.valor)
            self.db.add(item)
            self.db.flush()
            desp.fatura_item_id = item.id
            novos += desp.valor
        if novos and ja_existia:  # despesa da mesma nota que só chegou numa rodada posterior
            fat.valor = (fat.valor or ZERO) + novos
            self.r.criados["nd_com_despesa_nova"] += 1

    def _nd_com_dados_reais(self, fat: Fatura, linhas: list[dict], x: MigReferencia | None) -> None:
        """A planilha de faturas trouxe a nota de despesa (Tipo da Nota = ND): valem a data, a situação e o pagamento dela."""
        p = linhas[0]
        situacao = norm(p["situacao"])
        if p["data"]:
            fat.data_emissao, fat.ano = p["data"], p["data"].year
            fat.data_vencimento = p["data"]
        fat.status = {"quitada": StatusFatura.paga, "paga": StatusFatura.paga, "cancelada": StatusFatura.cancelada}.get(situacao, StatusFatura.aberta)
        fat.pago_em = (p["recebido_em"] or fat.data_emissao) if fat.status == StatusFatura.paga else None
        if fat.pago_em:
            fat.data_vencimento = fat.pago_em
        fat.observacao = OBS_MIGRADA
        if x is not None:
            x.dados = {"estimada": False}
            self.r.criados["nd_atualizada_com_dados_reais"] += 1
        if fat.status == StatusFatura.cancelada:
            self.r.ressalva("nota_despesa", f"ND {fat.numero}", "Cancelada na origem: as despesas dela continuam ligadas à nota "
                            "(não voltam a Itens a faturar). Solte-as pela tela se forem ser cobradas de novo.", fat.valor)

    # ---------------------------------------------------------------- financeiro (só com --creditar-conta)
    def _creditar(self) -> None:
        from app.modules.financas import service as fin
        from app.modules.financas.models import ContaBancaria, Lancamento

        db = self.db
        fin.garantir_categorias_padrao(db, self.t)
        cfg = fin.config(db, self.t)
        conta = db.get(ContaBancaria, cfg.conta_recebimento_id) if cfg.conta_recebimento_id else None
        if conta is None:
            self.r.ressalva("financeiro", "--creditar-conta", "A base não tem conta de recebimento (Financeiro › Configurações): "
                            "nenhum crédito foi lançado.")
            return
        if not cfg.categoria_honorarios_id:
            self.r.ressalva("financeiro", "--creditar-conta", "Sem categoria de honorários configurada no financeiro: os créditos "
                            "entraram sem categoria (o DRE não agrupa).")
        ja = set(db.scalars(select(Lancamento.fatura_id).where(Lancamento.tenant_id == self.t, Lancamento.origem == "fatura",
                                                               Lancamento.fatura_id.is_not(None))))
        total = ZERO
        estimadas = {int(k[1]) for k, x in self.refs.items() if k[0] == "ND" and (x.dados or {}).get("estimada")}
        faturas = [*self.nh.values(), *(f for k, x in self.refs.items() if k[0] == "ND" and int(k[1]) not in estimadas
                                        and (f := db.get(Fatura, x.registro_id)) is not None)]
        for fat in faturas:
            if fat.status != StatusFatura.paga or fat.id in ja:
                continue
            fin.espelhar_recebimento(db, fat, conta.id)
            self.r.criados["credito_bancario"] += 1
            total += fat.nfse.valor_pago if fat.nfse and fat.nfse.valor_pago else fat.total
        self.r.numeros["creditos"] = (self.r.criados["credito_bancario"], total, conta.nome)

    # ---------------------------------------------------------------- conferência e resumo
    def _conferir(self) -> None:
        db = self.db
        ids = [x.registro_id for k, x in self.refs.items() if k[0] == "NH"]
        base: dict[str, Decimal] = defaultdict(Decimal)
        for fat in db.scalars(select(Fatura).where(Fatura.id.in_(ids))) if ids else []:
            base[fat.status.value] += fat.valor
        self.r.totais_base = dict(base)
        clientes = [t.id for t in self.clientes.values()]
        if not clientes:
            return
        de, ate = date(1900, 1, 1), date(2100, 12, 31)
        casos = {c.id: c for c in db.scalars(select(Caso).where(Caso.tenant_id == self.t))}
        contratos = {c.id: c for c in db.scalars(select(Contrato).where(Contrato.tenant_id == self.t))}
        for aba in ("honorarios", "despesas"):
            for cp in fat_service.pendencias(db, self.t, aba=aba, de=de, ate=ate, cliente_ids=clientes):
                for contrato_id, itens in cp.contratos.items():
                    k = contratos.get(contrato_id)
                    for p in itens:
                        c = casos.get(p.caso_id) if p.caso_id else None
                        self.r.pendentes.append({"aba": aba, "cliente": cp.tomador.nome, "contrato": k.numero if k else "",
                                                 "contrato_nome": k.nome if k else "", "caso": c.numero if c else "", "tipo": p.tipo,
                                                 "data": p.data.isoformat(), "descricao": p.descricao[:200],
                                                 "valor": f"{p.valor:.2f}".replace(".", ","), "_valor": p.valor,
                                                 "atrasada": "sim" if aba == "honorarios" and p.data < self.hoje else ""})

    def _resumo(self) -> None:
        r, o, L = self.r, self.o, self.r.linhas.append
        db = self.db
        def conta(entidade: str) -> int:
            return sum(1 for k in self.refs if k[0] == entidade)
        L(f"Escritório exportador: {o.escritorio or '(não informado nas planilhas)'}")
        L("Planilhas reconhecidas:")
        for nome, tipo, linhas in o.arquivos:
            L(f"  - {nome}: {tipo} ({linhas} linha(s))")
        for aviso in o.avisos:
            L(f"  ! {aviso}")
        for nome, motivo in o.nao_reconhecidos:
            L(f"  - {nome}: NÃO RECONHECIDA ({motivo})")
        faltam = [rot for rot, lista in (("faturas", o.faturas), ("contratos", o.contratos), ("casos", o.casos), ("despesas", o.despesas),
                                        ("regras de cobrança", o.regras_hora or o.regras_fixo)) if not lista]
        if faltam:
            L("  Não vieram: " + ", ".join(faltam) + ".")
        L("")
        L("Na base depois desta rodada (entre parênteses: gravados nesta rodada):")
        for rotulo, ent, extra in (
                ("Clientes", "cliente", ""), ("Pagadores (outras empresas)", "pagador", ""), ("Contratos", "contrato", ""),
                ("Casos", "caso", ""), ("Regras de cobrança", "regra", ""), ("Pessoas internas (sem login)", "usuario", ""),
                ("Faturas de honorários (NH)", "NH", ""), ("Notas fiscais (NFS-e)", "nfse", ""),
                ("Despesas", "despesa", ""), ("Notas de despesa (ND)", "ND", "")):
            L(f"  {rotulo}: {conta(ent)} ({r.criados[ent]}){extra}")
        if r.criados["regra_hora"] or r.criados["regra_hora_faixas"] or r.criados["regra_fixa"]:
            L(f"    regras gravadas: por hora {r.criados['regra_hora']}, por hora com faixas {r.criados['regra_hora_faixas']}, "
              f"parcelas de valor fixo {r.criados['regra_fixa']}")
        outros = {k: v for k, v in r.criados.items() if k not in ("cliente", "pagador", "contrato", "caso", "regra", "usuario", "NH", "nfse",
                                                                 "despesa", "ND", "regra_hora", "regra_hora_faixas", "regra_fixa")}
        if outros:
            L("  Outros gravados nesta rodada: " + ", ".join(f"{k} {v}" for k, v in sorted(outros.items())))
        L(f"  TOTAL de registros gravados nesta rodada: {r.alteracoes}")
        e = self.emissora
        L(f"  Empresa emissora: {e.razao_social} · CNPJ {e.cnpj or '(sem CNPJ)'}")
        maior = max(self.nh, default=0)
        if maior:
            from app.modules.rpa_nfse import fatura as faturas

            L(f"  Maior NH migrada: {maior} · próxima NH do sistema: {faturas.proximo_numero(db, e.id)}"
              f" · próxima ND: {faturas.proximo_numero(db, e.id, TipoFatura.despesas)}")
        L("")
        L("Faturamento por situação (planilha × base):")
        sem_n = r.numeros.get("linhas_sem_numero", (0, ZERO))
        mapa = {"quitada": "paga", "paga": "paga", "cancelada": "cancelada", "emitida": "aberta", "aberta": "aberta"}
        confere = True
        for sit, valor in sorted(r.totais_origem.items()):
            na_base = r.totais_base.get(mapa.get(sit, "aberta"), ZERO)
            fora = sem_n[1] if sit == "cancelada" else ZERO
            recusado = self.fora.get(sit, ZERO)
            ok = na_base + fora + recusado == valor
            confere = confere and ok
            L(f"  {sit.capitalize()}: planilha {brl(valor)} · base {brl(na_base)}"
              + (f" + {brl(fora)} em {sem_n[0]} linha(s) sem número de nota (não viram fatura)" if fora else "")
              + (f" + {brl(recusado)} em nota(s) não importada(s)" if recusado else "")
              + ("  ✔ confere" if ok else "  ✘ NÃO CONFERE (veja as ressalvas de fatura)"))
        r.numeros["confere"] = confere
        por_cliente: dict[str, list] = defaultdict(lambda: [set(), ZERO])
        for ln in o.faturas:
            if ln["tipo_nota"] != "ND":
                if ln["nota"] is not None:
                    por_cliente[ln["cliente"]][0].add(ln["nota"])
                por_cliente[ln["cliente"]][1] += ln["valor"] or ZERO
        r.numeros["por_cliente"] = [{"cliente": nome, "notas": len(v[0]), "faturado": v[1]} for nome, v in sorted(por_cliente.items())]
        if len(por_cliente) > 1:
            L("  Por cliente:")
            for nome, v in sorted(por_cliente.items()):
                L(f"    {nome}: {len(v[0])} nota(s), {brl(v[1])}")
        notas = Counter(ln["nota"] for ln in o.faturas if ln["nota"] is not None and ln["tipo_nota"] != "ND")
        nfs = {ln["nfse"] for ln in o.faturas if ln["nfse"] is not None and ln["tipo_nota"] != "ND"}
        L(f"  Planilha: {len(o.faturas)} linhas, {len(notas)} notas (NH) distintas, {len(nfs)} NFS-e distintas.")
        retencao = [(f.valor, f.nfse.valor_pago) for f in self.nh.values() if f.status == StatusFatura.paga and f.nfse and f.nfse.valor_pago]
        if retencao:
            fat_total, rec_total = sum((a for a, _ in retencao), ZERO), sum((b for _, b in retencao), ZERO)
            L(f"  Quitadas com nota: faturado {brl(fat_total)} · recebido {brl(rec_total)} · diferença (retenções na fonte) "
              f"{brl(fat_total - rec_total)} em {sum(1 for a, b in retencao if b < a)} nota(s).")
        if "despesas" in r.numeros:
            d = r.numeros["despesas"]
            iguais, nds = r.numeros["nd_que_coincidem_com_nh"]
            L("")
            L(f"Despesas (valor alocado): planilha {brl(d['total'])} · com nota {brl(d['com_nota'])} · sem nota {brl(d['sem_nota'])}")
            L(f"  Notas de despesa: {nds} números distintos; {iguais} coincidem com número de NH (são sequências diferentes: "
              "cada ND entrou como fatura de despesas com o seu número).")
            if not self.nd_reais:
                L("  A planilha de faturas não traz as ND: data de emissão = a despesa mais recente da nota; "
                  + ("pagamento estimado em emissão + 30 dias (demonstração)." if self.op.demonstracao
                     else "situação e pagamento A CONFIRMAR (entraram em aberto)."))
        if "quadro_fixas" in r.numeros:
            L("")
            L("Parcelas de valor fixo (status na origem × o que aconteceu com elas):")
            for (status, destino), n in r.numeros["quadro_fixas"].items():
                L(f"  {status}, {destino}: {n}")
            if "linhas_fixas_sem_parcela" in r.numeros:
                n, v = r.numeros["linhas_fixas_sem_parcela"]
                L(f"  Linhas de fatura “Valor Fixo” em vigor sem parcela correspondente nas regras: {n} ({brl(v)}). Entraram só como histórico.")
        if "regras_evento" in r.numeros:
            n, ativas, v = r.numeros["regras_evento"]
            L(f"  Cobrança por evento: {n} regra(s) ({ativas} ativa(s), {brl(v)}) NÃO importadas: o MayaJus não tem cobrança por evento.")
        if r.numeros.get("usuarios_sem_cargo"):
            L(f"  Pessoas internas sem cargo: {r.numeros['usuarios_sem_cargo']} (a origem não informa o cargo: hora lançada por quem não "
              "tem cargo sai com aviso até o cargo ser definido).")
        L("")
        L("Itens a faturar depois da migração:")
        for aba, rot in (("honorarios", "Honorários"), ("despesas", "Despesas")):
            itens = [p for p in r.pendentes if p["aba"] == aba]
            total = sum((p["_valor"] for p in itens), ZERO)
            atrasadas = [p for p in itens if p["atrasada"]]
            L(f"  {rot}: {len(itens)} item(ns), {brl(total)}"
              + (f" · {len(atrasadas)} com data já passada ({brl(sum((p['_valor'] for p in atrasadas), ZERO))})" if atrasadas else ""))
            for tipo, n in sorted(Counter(p["tipo"] for p in itens).items()):
                L(f"    {tipo}: {n}")
        if "creditos" in r.numeros:
            n, v, nome = r.numeros["creditos"]
            L("")
            L(f"Financeiro: {n} crédito(s) lançado(s) nesta rodada na conta “{nome}”, {brl(v)} (um por fatura quitada, na data do "
              "recebimento, pelo valor recebido).")
        elif not self.op.creditar_conta:
            L("")
            L("Financeiro: nenhum crédito bancário lançado (use --creditar-conta para lançar os recebimentos das faturas quitadas).")
        if self.op.demonstracao:
            f = r.ficticios
            L("")
            L("DADOS FICTÍCIOS DE DEMONSTRAÇÃO (--completar-demonstracao) gravados nesta rodada:")
            L(f"  CNPJs fictícios (emissora e pagadores): {f['cnpj']}")
            L(f"  Notas de despesa com datas e pagamento estimados: {f['nd_com_datas_estimadas']}")
            L(f"  Lançamentos de horas fictícios: {f['horas_lancamentos']} · total {Decimal(f['horas_minutos']) / 60:.2f} h"
              + (f" · horas × tabela = {brl(r.numeros['horas_valor'])} para {brl(r.numeros['horas_faturado'])} faturados por hora"
                 if "horas_valor" in r.numeros else ""))
            L(f"  Cargos atribuídos a pessoas internas: {f['cargo_atribuido']} · conta bancária de demonstração: {f['conta_bancaria']}")
            L("  ATENÇÃO: esta base NÃO deve virar a base de produção do escritório sem antes limpar esses dados fictícios.")
        L("")
        tipos = Counter(x["tipo"] for x in r.ressalvas)
        L(f"Ressalvas: {len(r.ressalvas)}" + (" (" + ", ".join(f"{k} {v}" for k, v in sorted(tipos.items())) + ")" if tipos else ""))


def _separar_palavras(texto: str) -> str:
    """"TransitoEmJulgado" → "Transito em julgado"."""
    import re

    s = re.sub(r"(?<=[a-zà-ú])(?=[A-ZÀ-Ú])", " ", texto.strip())
    return s[:1].upper() + s[1:].lower() if " " in s and s != texto.strip() else texto.strip()


# ------------------------------------------------------------------------------------------------ relatórios
def pasta_dos_relatorios() -> Path:
    return tenancy.pasta_base() / PASTA


def _gravar(r: Relatorio, simulacao: bool) -> list[Path]:
    pasta = pasta_dos_relatorios()
    pasta.mkdir(parents=True, exist_ok=True)
    # a simulação sobrescreve a anterior; cada gravação guarda os seus relatórios (a 1ª rodada é a que tem as ressalvas)
    sufixo = "_simulacao" if simulacao else f"_{datetime.now():%Y%m%d_%H%M%S}"
    resumo = pasta / f"migracao_resumo{sufixo}.txt"
    resumo.write_text(("SIMULAÇÃO: nada foi gravado no banco.\n\n" if simulacao else "") + "\n".join(r.linhas) + "\n", encoding="utf-8-sig")
    arquivos = [resumo]
    for nome, cab, linhas in (("migracao_ressalvas", ["tipo", "referencia", "motivo", "valor"], r.ressalvas),
                              ("migracao_itens_a_faturar", ["aba", "cliente", "contrato", "contrato_nome", "caso", "tipo", "data",
                                                            "descricao", "valor", "atrasada"], r.pendentes)):
        arq = pasta / f"{nome}{sufixo}.csv"
        with arq.open("w", newline="", encoding="utf-8-sig") as f:
            w = csv.DictWriter(f, fieldnames=cab, delimiter=";", extrasaction="ignore")
            w.writeheader()
            w.writerows(linhas)
        arquivos.append(arq)
    return arquivos


def consultar_receita(cnpj: str) -> dict | None:
    """Consulta pública do CNPJ (BrasilAPI / minhareceita, com cache). Separada para os testes trocarem."""
    from app.core.cnpj import buscar

    return buscar(cnpj)


def razao_bate(nome: str, razao: str) -> bool:
    """Mesmo nome, ignorando acento, pontuação e a forma da sociedade (S/A, S.A., Ltda, ME...)."""
    fora = {"sa", "s", "a", "ltda", "me", "epp", "eireli", "ss"}

    def k(v: str) -> str:
        return " ".join(p for p in chave_nome(v).split() if p not in fora)
    a, b = k(nome), k(razao)
    return bool(a) and (a == b or a.startswith(b) or b.startswith(a))


def migrar(db: Session, tenant_id: int, origem: Origem, op: Opcoes, progresso=None) -> Relatorio:
    """Roda a importação de um escritório nesta sessão. Com dry_run (ou em qualquer erro), desfaz tudo.
    É o mesmo caminho para o comando de terminal e para a tela do painel (simulação e gravação)."""
    try:
        r = Migrador(db, tenant_id, origem, op, progresso).executar()
    except Exception:
        db.rollback()
        raise
    r.arquivos = _gravar(r, op.dry_run)
    if op.dry_run:
        db.rollback()
    else:
        db.commit()
    return r


# ------------------------------------------------------------------------------------------------ terminal
def _opcoes(a) -> Opcoes:
    op = Opcoes(dry_run=a.dry_run, emissora_cnpj=a.emissora_cnpj, creditar_conta=a.creditar_conta,
                demonstracao=a.completar_demonstracao, tabela_nome=a.tabela_nome, receita=not a.sem_receita)
    if a.pagadores:
        for nome, doc in leitura.ler_csv_pares(Path(a.pagadores)):
            doc = so_digitos(doc)
            if not doc:
                continue  # cabeçalho
            if not cnpj_valido(doc) and not documento_valido(doc):
                raise SystemExit(f"--pagadores: o documento de “{nome}” ({doc}) é inválido.")
            op.pagadores[chave_nome(nome)] = doc
    if a.tabela_preco:
        itens = []
        for cargo, valor in leitura.ler_csv_pares(Path(a.tabela_preco)):
            v = leitura.decimal(valor)
            if v is None:
                continue  # cabeçalho
            itens.append((cargo, v))
        if not itens:
            raise SystemExit("--tabela-preco: nenhuma linha “cargo;valor_hora” no arquivo.")
        op.tabela_preco = itens
        if not op.tabela_nome and not a.tabela_nome:
            op.tabela_nome = None
    return op


def _tenant(db: Session, slug: str) -> Tenant:
    todos = list(db.scalars(select(Tenant).order_by(Tenant.id)))
    if tenancy.multi() and len(todos) == 1:
        return todos[0]
    achado = [t for t in todos if t.slug == slug]
    if not achado:
        raise SystemExit(f"Escritório {slug} não encontrado neste banco (existem: {', '.join(t.slug for t in todos) or 'nenhum'}).")
    return achado[0]


def main(argv: list[str] | None = None) -> Relatorio:
    import app.controle.sincronia  # noqa: F401  (logins novos entram no catálogo do controle)
    from app.core.db import SessionLocal

    ap = argparse.ArgumentParser(prog="app.modules.migracao.importar", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--escritorio", required=True, help="slug do escritório que recebe os dados")
    ap.add_argument("--pasta", required=True, help="pasta com as planilhas exportadas do sistema anterior")
    ap.add_argument("--dry-run", action="store_true", help="simula: mostra o que faria, sem gravar no banco")
    ap.add_argument("--emissora-cnpj", help="CNPJ da empresa emissora (o escritório); reaproveita a que existir ou cria")
    ap.add_argument("--pagadores", help="CSV “nome;cnpj” com o CNPJ dos pagadores que não são o cliente")
    ap.add_argument("--tabela-preco", help="CSV “cargo;valor_hora” com a tabela de preço das regras por hora")
    ap.add_argument("--tabela-nome", help="nome da tabela de preço (padrão: o nome que as regras por hora citam)")
    ap.add_argument("--creditar-conta", action="store_true", help="lança um crédito na conta de recebimento por fatura quitada")
    ap.add_argument("--sem-receita", action="store_true",
                    help="não consulta o CNPJ na Receita para completar endereço, telefone e e-mail dos clientes")
    ap.add_argument("--completar-demonstracao", action="store_true",
                    help="preenche com dados FICTÍCIOS o que a origem não trouxe (só para base de demonstração)")
    a = ap.parse_args(argv)
    try:
        origem = leitura.ler_pasta(Path(a.pasta))
    except leitura.ArquivoInvalido as e:
        raise SystemExit(str(e)) from e
    op = _opcoes(a)
    esc = None
    if tenancy.multi():
        from app.controle import service as controle

        esc = controle.por_slug(a.escritorio)
        if esc is None:
            raise SystemExit(f"Escritório {a.escritorio} não encontrado (ou inativo).")
    with tenancy.usando(esc), SessionLocal() as db:
        t = _tenant(db, a.escritorio)
        try:
            r = migrar(db, t.id, origem, op)
        except MigracaoErro as e:
            raise SystemExit(f"Nada foi gravado. {e}") from e
    print(f"[{a.escritorio}] {'SIMULAÇÃO (nada foi gravado no banco)' if a.dry_run else 'IMPORTAÇÃO GRAVADA'}")
    print("\n".join(r.linhas))
    for arq in r.arquivos:
        print(f"relatório: {arq}")
    return r


if __name__ == "__main__":
    main()
