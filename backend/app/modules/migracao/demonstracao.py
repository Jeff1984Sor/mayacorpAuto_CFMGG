"""Dados FICTÍCIOS para base de demonstração (`--completar-demonstracao`): o que o sistema anterior não exportou e
que as telas precisam para ter histórico. Nada daqui roda sem a opção.

- CNPJ fictício (dígito verificador válido, sempre o mesmo para o mesmo nome) para a emissora e para os pagadores
  que vieram sem documento;
- cargos para as pessoas internas criadas pela migração (o responsável de caso recebe o cargo mais caro da tabela
  de preço e o corresponsável o segundo), só para as horas fictícias terem valor/hora;
- horas trabalhadas: para cada linha "por hora" de fatura em vigor, lançamentos que somam aproximadamente o valor
  da linha, já ligados ao item da fatura (não aparecem em Itens a faturar). O valor do item não muda;
- uma conta bancária de demonstração como conta de recebimento, quando a base não tem nenhuma.

Tudo é identificável: observação no cadastro, "(demonstração)" na descrição das horas e no nome da conta.
"""

import calendar
import hashlib
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import select

from app.core.documentos import _dv
from app.core.models import Cargo, Usuario
from app.modules.faturamento.models import Caso, RegraCobranca, TabelaPrecoItem, Timesheet
from app.modules.migracao.leitura import chave_nome
from app.modules.rpa_nfse.models import Emissora, Tomador

QUARTO = Decimal("0.25")
ATIVIDADES = [
    "Análise de matrícula e certidões do imóvel", "Elaboração de minuta de compromisso de compra e venda",
    "Revisão de minuta de escritura", "Reunião com a área de incorporação", "Análise de documentação dos vendedores",
    "Acompanhamento de registro em cartório de imóveis", "Elaboração de relatório de auditoria imobiliária",
    "Revisão de contrato de permuta", "Diligência em cartório e prefeitura", "Análise de certidões forenses e fiscais",
    "Ajustes na minuta após comentários da contraparte", "Parecer sobre apontamentos na documentação",
    "Conferência de memorial de incorporação", "Tratativas com a contraparte e alinhamento interno",
]
BLOCOS = [Decimal("2"), Decimal("1.5"), Decimal("3"), Decimal("1"), Decimal("2.5"), Decimal("0.75"), Decimal("4")]


def _semente(*partes: object) -> int:
    return int(hashlib.sha256("|".join(map(str, partes)).encode()).hexdigest()[:12], 16)


def cnpj_ficticio(m, nome: str) -> str:
    """CNPJ de mentira para `nome`: raiz 00.000.NNN (NNN sai do nome), filial 0001, dígitos verificadores certos.
    Não repete documento que já esteja na base nem outro gerado nesta rodada."""
    from app.modules.tribunais.models import Pessoa

    if not hasattr(m, "_docs_usados"):
        db = m.db
        m._docs_usados = {d for d in db.scalars(select(Tomador.cpf_cnpj).where(Tomador.tenant_id == m.t)) if d}
        m._docs_usados |= {d for d in db.scalars(select(Emissora.cnpj).where(Emissora.tenant_id == m.t)) if d}
        m._docs_usados |= {d for d in db.scalars(select(Pessoa.cnpj).where(Pessoa.tenant_id == m.t)) if d}
    n = _semente("cnpj", chave_nome(nome)) % 999 + 1  # 001 a 999 (a raiz 00.000.000 é de empresa conhecida)
    for _ in range(999):
        base = f"00000{n:03d}0001"
        p1 = [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]
        d1 = _dv(base, p1)
        doc = f"{base}{d1}{_dv(base + str(d1), [6, *p1])}"
        if doc not in m._docs_usados:
            m._docs_usados.add(doc)
            return doc
        n = n % 999 + 1
    raise RuntimeError("Sem CNPJ fictício livre.")


def completar(m) -> None:
    _conta_bancaria(m)
    _cargos(m)
    _horas(m)


def _conta_bancaria(m) -> None:
    from app.modules.financas import service as fin
    from app.modules.financas.models import ContaBancaria

    db = m.db
    fin.garantir_categorias_padrao(db, m.t)
    cfg = fin.config(db, m.t)
    if db.scalar(select(ContaBancaria.id).where(ContaBancaria.tenant_id == m.t).limit(1)) is None:
        conta = ContaBancaria(tenant_id=m.t, nome="Conta principal (demonstração)", titular=m.emissora.razao_social[:200],
                              emissora_id=m.emissora.id, saldo_inicial=Decimal(0), ativo=True)
        db.add(conta)
        db.flush()
        m.marcar("conta_bancaria", "demonstracao", conta.id)
        m.r.ficticios["conta_bancaria"] += 1
        if not cfg.conta_recebimento_id:
            cfg.conta_recebimento_id = conta.id


def _tabela(m):
    """A tabela de preço das regras por hora migradas (a mais usada)."""
    usadas = [r.tabela_preco_id for r in m.regra_hora.values() if r.tabela_preco_id]
    if usadas:
        from collections import Counter

        from app.modules.faturamento.models import TabelaPreco

        return m.db.get(TabelaPreco, Counter(usadas).most_common(1)[0][0])
    x = next((x for k, x in m.refs.items() if k[0] == "tabela_preco"), None)
    if x is not None:
        from app.modules.faturamento.models import TabelaPreco

        return m.db.get(TabelaPreco, x.registro_id)
    return None


def _cargos(m) -> None:
    """Responsável de caso → cargo mais caro da tabela; corresponsável → o segundo. Só em quem a migração criou."""
    tabela = _tabela(m)
    if tabela is None:
        return
    itens = sorted(tabela.itens, key=lambda i: (-i.valor_hora, i.id))
    if not itens:
        return
    responsaveis = {chave_nome(c["responsavel"]) for c in m.o.casos if c["responsavel"]}
    corresponsaveis = {chave_nome(n) for c in m.o.casos for n in c["corresponsaveis"]} - responsaveis
    for chaves, item in ((responsaveis, itens[0]), (corresponsaveis, itens[min(1, len(itens) - 1)])):
        for chave in sorted(chaves):
            u = m.usuarios.get(chave)
            x = m.ref("usuario", chave)
            if u is None or u.cargo_id or x is None or (x.dados or {}).get("existente"):
                continue
            u.cargo_id = item.cargo_id
            m.r.ficticios["cargo_atribuido"] += 1
            m.r.criados["cargo_atribuido"] += 1
    m.db.flush()
    m.r.numeros["usuarios_sem_cargo"] = sum(1 for u in m.usuarios.values() if not u.cargo_id)


def _dias_uteis(antes_de: date) -> list[date]:
    """Dias úteis (segunda a sexta) do mês anterior a `antes_de`."""
    fim = antes_de.replace(day=1) - timedelta(days=1)
    return [d for n in range(1, calendar.monthrange(fim.year, fim.month)[1] + 1)
            if (d := date(fim.year, fim.month, n)).weekday() < 5]


def _horas(m) -> None:
    db = m.db
    tabela_padrao = _tabela(m)
    if tabela_padrao is None:
        if m.itens_hora:
            m.r.ressalva("demonstracao", "Horas fictícias", "Sem tabela de preço (informe --tabela-preco): nenhuma hora de demonstração foi gerada.")
        return
    taxas: dict[tuple[int, int], Decimal] = {(i.tabela_id, i.cargo_id): i.valor_hora for i in db.scalars(
        select(TabelaPrecoItem).join(Cargo, Cargo.id == TabelaPrecoItem.cargo_id).where(Cargo.tenant_id == m.t))}
    ja = set(db.scalars(select(Timesheet.fatura_item_id).where(Timesheet.tenant_id == m.t, Timesheet.fatura_item_id.is_not(None))))
    total_valor = faturado = Decimal(0)
    sem_equipe = 0
    for item, _ln, fat in m.itens_hora:
        if item.id in ja or item.caso_id is None or (item.valor or 0) <= 0:
            continue
        caso = db.get(Caso, item.caso_id)
        regra = db.get(RegraCobranca, item.regra_id) if item.regra_id else None
        tabela_id = (regra.tabela_preco_id if regra else None) or tabela_padrao.id
        equipe = [u for uid in dict.fromkeys([caso.responsavel_id, *(e.usuario_id for e in caso.equipe)])
                  if uid and (u := db.get(Usuario, uid)) and u.cargo_id and taxas.get((tabela_id, u.cargo_id), 0) > 0]
        if not equipe:
            sem_equipe += 1
            continue
        valor = Decimal(item.valor)
        faturado += valor
        # o responsável fica com 30% do valor e o resto da equipe divide os 70% (sozinho, fica com tudo)
        pesos = [Decimal(1)] if len(equipe) == 1 else [Decimal("0.3"), *([Decimal("0.7") / (len(equipe) - 1)] * (len(equipe) - 1))]
        horas = [((valor * p / taxas[(tabela_id, u.cargo_id)]) / QUARTO).quantize(Decimal(1), rounding=ROUND_HALF_UP) * QUARTO
                 for u, p in zip(equipe, pesos, strict=True)]
        barato = min(range(len(equipe)), key=lambda i: taxas[(tabela_id, equipe[i].cargo_id)])
        taxa_barato = taxas[(tabela_id, equipe[barato].cargo_id)]
        resto = valor - sum((h * taxas[(tabela_id, u.cargo_id)] for u, h in zip(equipe, horas, strict=True)), Decimal(0))
        ajuste = (resto / taxa_barato / QUARTO).quantize(Decimal(1), rounding=ROUND_HALF_UP) * QUARTO  # acerta no mais barato
        horas[barato] = max(horas[barato] + ajuste, Decimal(0))
        if not any(horas):
            horas[barato] = QUARTO
        dias = _dias_uteis(fat.data_emissao)
        semente = _semente("horas", fat.numero, item.chave_cobranca or item.id)
        k = 0
        total_item = Decimal(0)
        for u, h in zip(equipe, horas, strict=True):
            restante = h
            while restante > 0:
                bloco = min(BLOCOS[(semente + k) % len(BLOCOS)], restante)
                db.add(Timesheet(tenant_id=m.t, caso_id=caso.id, profissional_id=u.id, data=dias[(semente + k * 7) % len(dias)],
                                 minutos=int(bloco * 60), descricao=f"{ATIVIDADES[(semente + k * 3) % len(ATIVIDADES)]} (demonstração)",
                                 faturavel=True, fatura_item_id=item.id))
                restante -= bloco
                k += 1
                m.r.ficticios["horas_lancamentos"] += 1
                m.r.ficticios["horas_minutos"] += int(bloco * 60)
                m.r.criados["hora_demonstracao"] += 1
            total_item += h
            total_valor += h * taxas[(tabela_id, u.cargo_id)]
        if item.quantidade is None:
            item.quantidade = total_item
    db.flush()
    if faturado:
        m.r.numeros["horas_valor"], m.r.numeros["horas_faturado"] = total_valor, faturado
    if sem_equipe:
        m.r.ressalva("demonstracao", f"{sem_equipe} linha(s) por hora", "O caso não tem responsável/equipe com cargo na tabela de "
                     "preço: sem horas de demonstração para estas linhas.")
