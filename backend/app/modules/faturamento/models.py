"""Faturamento do escritório (inspirado no RCA): contratos, casos, regras de cobrança, timesheet e despesas.

Cliente (tomador) ─┬─ Contrato ─┬─ Regras de cobrança (fixo · recorrente · por hora)
                   │            └─ Casos ─┬─ Regra própria (vence a do contrato)
                   │                      ├─ Timesheet (horas)
                   │                      └─ Despesas (reembolso → Nota de Despesas, nunca NFS-e)

Nada é cobrado duas vezes: cada parcela (regra + competência), cada lançamento de horas e cada despesa
fica ligado ao item da fatura que o cobrou. Cancelar a fatura solta os itens de novo.
"""

import enum
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    Enum,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    false,
    true,
)
from sqlalchemy.orm import Mapped, backref, mapped_column, relationship

from app.core.db import Base, Timestamped, UtcDateTime

Dinheiro = Numeric(15, 2)


def _enum(e: type[enum.Enum]):
    return Enum(e, native_enum=False, length=20)


class TipoRegra(enum.StrEnum):
    fixo = "fixo"  # valor único numa data
    recorrente = "recorrente"  # valor por competência (mensal, trimestral...)
    hora = "hora"  # horas lançadas × valor/hora da categoria do profissional


class Frequencia(enum.StrEnum):
    """Padrão de recorrência (como no Outlook): diária, semanal, mensal ou anual, "a cada N"."""

    diaria = "diaria"
    semanal = "semanal"
    mensal = "mensal"
    anual = "anual"


class Termino(enum.StrEnum):
    sem = "sem"  # sem data de término
    ocorrencias = "ocorrencias"  # termina após N parcelas
    data = "data"  # termina em uma data


class FormaFaixa(enum.StrEnum):
    """Como uma faixa de horas é cobrada (tabela progressiva / regressiva da regra por hora)."""

    fixo = "fixo"  # um valor fechado pela faixa, não importa quantas horas caíram nela
    hora = "hora"  # um valor/hora igual para todos
    tabela = "tabela"  # uma tabela de preço × cargo de quem lançou
    percentual = "percentual"  # % do valor/hora da tabela padrão da regra (90 = 10% de desconto)


class TabelaPreco(Base, Timestamped):
    __tablename__ = "fat_tabela"

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenant.id"), index=True)
    nome: Mapped[str] = mapped_column(String(150))
    ativo: Mapped[bool] = mapped_column(Boolean, default=True)

    itens: Mapped[list["TabelaPrecoItem"]] = relationship(back_populates="tabela", cascade="all, delete-orphan")


class TabelaPrecoItem(Base):
    __tablename__ = "fat_tabela_item"

    id: Mapped[int] = mapped_column(primary_key=True)
    tabela_id: Mapped[int] = mapped_column(ForeignKey("fat_tabela.id", ondelete="CASCADE"), index=True)
    cargo_id: Mapped[int] = mapped_column(ForeignKey("cargo.id"))
    valor_hora: Mapped[Decimal] = mapped_column(Dinheiro)

    tabela: Mapped[TabelaPreco] = relationship(back_populates="itens")

    __table_args__ = (UniqueConstraint("tabela_id", "cargo_id", name="uq_fat_tabela_item"),)


class ConfigFaturamento(Base, Timestamped):
    """Preferências do faturamento (por escritório). Configurações › Faturamento."""

    __tablename__ = "fat_config"

    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenant.id"), primary_key=True)
    # False = o escritório trabalha só com Cliente → Caso: cada cliente tem um contrato único, criado por trás
    usa_contrato: Mapped[bool] = mapped_column(Boolean, default=True)
    # 1ª linha da fatura de honorários e da NFS-e dela; vazio = "Honorários advocatícios". O painel MayaCorp usa
    # "Serviços prestados" (posto por app/controle/faturamento_admin.py)
    texto_servico: Mapped[str | None] = mapped_column(String(80))
    # Regra de retenção de impostos federais (retencao.py): sem | com (padrão, o comportamento antigo) | gross_up
    regra_retencao: Mapped[str] = mapped_column(String(10), default="com", server_default="com")
    # pedidos de reembolso (reembolsos.py; só o administrador aprova): exige comprovante para aprovar; o limite por
    # pedido é só um alerta na tela
    reembolso_exige_comprovante: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    reembolso_limite: Mapped[Decimal | None] = mapped_column(Dinheiro)
    # desligado = sem aprovador: o pedido é aprovado sozinho (com o comprovante, se exigido) e a conta a pagar já nasce
    reembolso_exige_aprovacao: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())


class Contrato(Base, Timestamped):
    __tablename__ = "fat_contrato"

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenant.id"), index=True)
    numero: Mapped[int] = mapped_column(Integer)
    tomador_id: Mapped[int] = mapped_column(ForeignKey("tomador.id"), index=True)
    emissora_id: Mapped[int | None] = mapped_column(ForeignKey("emissora.id"))  # quem fatura
    tabela_preco_id: Mapped[int | None] = mapped_column(ForeignKey("fat_tabela.id"))  # valor/hora do contrato
    nome: Mapped[str] = mapped_column(String(200))
    objeto: Mapped[str | None] = mapped_column(Text)
    data_inicio: Mapped[date | None] = mapped_column(Date)
    data_fim: Mapped[date | None] = mapped_column(Date)
    ativo: Mapped[bool] = mapped_column(Boolean, default=True)
    observacao: Mapped[str | None] = mapped_column(Text)
    # cobrança do contrato (contrato_cobranca.py). Vencimento: vazio = o padrão do escritório (Configurações ›
    # Automações) · emissao (no dia) · dias (N dias após a emissão) · dia_mes (todo dia N do mês)
    vencimento_modo: Mapped[str | None] = mapped_column(String(10))
    vencimento_dia: Mapped[int | None] = mapped_column(Integer)
    forma_pagamento: Mapped[str | None] = mapped_column(String(15))  # boleto | pix | transferencia | cartao | outro
    revisor_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id"))  # responsável da revisão nova

    tomador = relationship("Tomador")
    regras: Mapped[list["RegraCobranca"]] = relationship(
        back_populates="contrato", primaryjoin="and_(Contrato.id == RegraCobranca.contrato_id, RegraCobranca.caso_id.is_(None))",
        viewonly=True,
    )
    casos: Mapped[list["Caso"]] = relationship(back_populates="contrato", order_by="Caso.numero")
    pagadores: Mapped[list["ContratoPagador"]] = relationship(
        back_populates="contrato", cascade="all, delete-orphan", order_by="ContratoPagador.ordem")
    # além do principal (revisor_id): também veem a revisão do contrato entre as deles e podem aprovar
    outros_revisores: Mapped[list["ContratoRevisor"]] = relationship(
        cascade="all, delete-orphan", order_by="ContratoRevisor.ordem")

    __table_args__ = (UniqueConstraint("tenant_id", "numero", name="uq_fat_contrato_numero"),)

    def cotas(self) -> list[tuple[int, Decimal]]:
        """Quem paga e quanto (%). Sem pagadores cadastrados, o próprio cliente paga tudo."""
        if not self.pagadores:
            return [(self.tomador_id, Decimal(100))]
        return [(p.tomador_id, p.percentual) for p in self.pagadores]


class ContratoPagador(Base):
    """Pagador do contrato: outro cliente no lugar do titular, ou a divisão do contrato entre vários (soma 100%)."""

    __tablename__ = "fat_contrato_pagador"

    id: Mapped[int] = mapped_column(primary_key=True)
    contrato_id: Mapped[int] = mapped_column(ForeignKey("fat_contrato.id", ondelete="CASCADE"), index=True)
    tomador_id: Mapped[int] = mapped_column(ForeignKey("tomador.id"))
    percentual: Mapped[Decimal] = mapped_column(Numeric(5, 2))
    ordem: Mapped[int] = mapped_column(Integer, default=0)  # o primeiro é o principal da divisão

    contrato: Mapped[Contrato] = relationship(back_populates="pagadores")
    tomador = relationship("Tomador")

    __table_args__ = (UniqueConstraint("contrato_id", "tomador_id", name="uq_fat_contrato_pagador"),)


class ContratoRevisor(Base):
    """Os demais revisores do contrato (o principal é `Contrato.revisor_id` e nunca se repete aqui)."""

    __tablename__ = "fat_contrato_revisor"

    id: Mapped[int] = mapped_column(primary_key=True)
    contrato_id: Mapped[int] = mapped_column(ForeignKey("fat_contrato.id", ondelete="CASCADE"), index=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id", ondelete="CASCADE"), index=True)
    ordem: Mapped[int] = mapped_column(Integer, default=0)

    usuario = relationship("Usuario")

    __table_args__ = (UniqueConstraint("contrato_id", "usuario_id", name="uq_fat_contrato_revisor"),)


class AreaAtuacao(Base, Timestamped):
    """Áreas de atuação do escritório (Cível, Trabalhista, Tributário...). Configurações › Faturamento."""

    __tablename__ = "fat_area"

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenant.id"), index=True)
    nome: Mapped[str] = mapped_column(String(100))
    cor: Mapped[str | None] = mapped_column(String(7))
    ordem: Mapped[int] = mapped_column(Integer, default=0)
    ativo: Mapped[bool] = mapped_column(Boolean, default=True)


class TipoCampo(enum.StrEnum):
    texto = "texto"
    texto_longo = "texto_longo"
    numero = "numero"
    moeda = "moeda"
    data = "data"
    sim_nao = "sim_nao"
    lista = "lista"  # escolha entre as opções


class CampoAdicional(Base, Timestamped):
    """Campo criado pelo escritório; aparece na aba Detalhes do caso."""

    __tablename__ = "fat_campo"

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenant.id"), index=True)
    entidade: Mapped[str] = mapped_column(String(20), default="caso")
    nome: Mapped[str] = mapped_column(String(100))
    tipo: Mapped[TipoCampo] = mapped_column(_enum(TipoCampo), default=TipoCampo.texto)
    opcoes: Mapped[list[str]] = mapped_column(JSON, default=list)
    obrigatorio: Mapped[bool] = mapped_column(Boolean, default=False)
    ajuda: Mapped[str | None] = mapped_column(String(200))
    area_id: Mapped[int | None] = mapped_column(ForeignKey("fat_area.id", ondelete="SET NULL"))  # só para casos desta área
    # só para casos deste cliente (Cadastros › Clientes › aba Casos)
    tomador_id: Mapped[int | None] = mapped_column(ForeignKey("tomador.id", ondelete="CASCADE"), index=True)
    ordem: Mapped[int] = mapped_column(Integer, default=0)
    ativo: Mapped[bool] = mapped_column(Boolean, default=True)


class TipoCaso(enum.StrEnum):
    consultivo = "consultivo"
    administrativo = "administrativo"
    judicial_estadual = "judicial_estadual"
    judicial_federal = "judicial_federal"
    judicial_trabalhista = "judicial_trabalhista"


ROTULO_TIPO_CASO = {
    TipoCaso.consultivo: "Consultivo", TipoCaso.administrativo: "Administrativo", TipoCaso.judicial_estadual: "Judicial Estadual",
    TipoCaso.judicial_federal: "Judicial Federal", TipoCaso.judicial_trabalhista: "Judicial Trabalhista",
}


class StatusCaso(enum.StrEnum):
    aberto = "aberto"  # ativo
    suspenso = "suspenso"
    arquivado = "arquivado"
    encerrado = "encerrado"
    excluido = "excluido"  # só aparece na aba Casos excluídos do cliente (Caso.visivel)


class Caso(Base, Timestamped):
    __tablename__ = "fat_caso"

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenant.id"), index=True)
    numero: Mapped[int] = mapped_column(Integer)
    contrato_id: Mapped[int] = mapped_column(ForeignKey("fat_contrato.id"), index=True)
    titulo: Mapped[str] = mapped_column(String(250))
    descricao: Mapped[str | None] = mapped_column(Text)
    numero_processo: Mapped[str | None] = mapped_column(String(40))
    parte_contraria: Mapped[str | None] = mapped_column(String(200))
    tipo: Mapped[TipoCaso | None] = mapped_column(_enum(TipoCaso), index=True)
    area_id: Mapped[int | None] = mapped_column(ForeignKey("fat_area.id", ondelete="SET NULL"), index=True)
    polo: Mapped[str | None] = mapped_column(String(10))  # ativo | passivo | terceiro | consultivo
    instancia: Mapped[str | None] = mapped_column(String(20))  # primeira | juizado | segunda | turma_recursal | superior | stf
    tribunal: Mapped[str | None] = mapped_column(String(80))
    vara: Mapped[str | None] = mapped_column(String(120))
    comarca: Mapped[str | None] = mapped_column(String(80))
    valor_causa: Mapped[Decimal | None] = mapped_column(Dinheiro)
    data_distribuicao: Mapped[date | None] = mapped_column(Date)
    campos: Mapped[dict | None] = mapped_column(JSON)  # {id do campo adicional: valor}
    responsavel_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id"))
    tabela_preco_id: Mapped[int | None] = mapped_column(ForeignKey("fat_tabela.id"))  # vence a do contrato
    status: Mapped[StatusCaso] = mapped_column(_enum(StatusCaso), default=StatusCaso.aberto)
    data_abertura: Mapped[date | None] = mapped_column(Date)
    data_encerramento: Mapped[date | None] = mapped_column(Date)
    # contencioso | consultivo | administrativo (tipos_caso.TipoDeCaso). A coluna `tipo` acima é calculada dele + justiça
    # (casos.sincronizar_tipo); vazio só em caso antigo ainda não classificado (migrar_partes).
    tipo_caso: Mapped[str | None] = mapped_column(String(15), index=True)
    motivo_encerramento_id: Mapped[int | None] = mapped_column(ForeignKey("fat_lista_item.id"))
    origem_id: Mapped[int | None] = mapped_column(ForeignKey("fat_lista_item.id"))  # origem da captação
    centro_custo_id: Mapped[int | None] = mapped_column(ForeignKey("fat_lista_item.id"))
    valor_estimado: Mapped[Decimal | None] = mapped_column(Dinheiro)
    caso_pai_id: Mapped[int | None] = mapped_column(ForeignKey("fat_caso.id", ondelete="SET NULL"), index=True)
    tipo_vinculo: Mapped[str | None] = mapped_column(String(15))  # recurso | incidente | apenso | desdobramento | conexo | judicializacao
    sigiloso: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())  # só a equipe vê
    observacoes: Mapped[str | None] = mapped_column(Text)
    revisor_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id"))  # revisor da fatura: vence o do contrato

    @staticmethod
    def visivel():
        """Condição de toda lista, escolha e cobrança de casos: o excluído só aparece na aba dele, dentro do cliente."""
        return Caso.status != StatusCaso.excluido

    contrato: Mapped[Contrato] = relationship(back_populates="casos")
    equipe: Mapped[list["CasoEquipe"]] = relationship(cascade="all, delete-orphan")
    itens_lista: Mapped[list["CasoLista"]] = relationship(cascade="all, delete-orphan")
    regras: Mapped[list["RegraCobranca"]] = relationship(back_populates="caso")
    area: Mapped["AreaAtuacao | None"] = relationship()
    anexos: Mapped[list["AnexoCaso"]] = relationship(back_populates="caso", cascade="all, delete-orphan",
                                                     order_by="AnexoCaso.id.desc()")
    andamentos: Mapped[list["Andamento"]] = relationship(back_populates="caso", cascade="all, delete-orphan",
                                                         order_by="(Andamento.data.desc(), Andamento.id.desc())")

    __table_args__ = (UniqueConstraint("tenant_id", "numero", name="uq_fat_caso_numero"),)


class TipoAndamento(enum.StrEnum):
    andamento = "andamento"
    publicacao = "publicacao"
    despacho = "despacho"
    decisao = "decisao"
    sentenca = "sentenca"
    audiencia = "audiencia"
    prazo = "prazo"  # legado: prazo, audiência e reunião agora são Tarefas (não aceitos em novos andamentos)
    reuniao = "reuniao"
    nota = "nota"  # nota interna


class Andamento(Base, Timestamped):
    """Histórico do caso: movimentações do processo, prazos, audiências e notas internas."""

    __tablename__ = "fat_andamento"

    id: Mapped[int] = mapped_column(primary_key=True)
    caso_id: Mapped[int] = mapped_column(ForeignKey("fat_caso.id", ondelete="CASCADE"), index=True)
    data: Mapped[date] = mapped_column(Date, index=True)
    tipo: Mapped[TipoAndamento] = mapped_column(_enum(TipoAndamento), default=TipoAndamento.andamento)
    titulo: Mapped[str] = mapped_column(String(200))
    descricao: Mapped[str | None] = mapped_column(Text)
    prazo: Mapped[date | None] = mapped_column(Date)  # data limite (prazos e audiências)
    concluido: Mapped[bool] = mapped_column(Boolean, default=False)
    responsavel_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id"))
    criado_por_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id"))

    caso: Mapped["Caso"] = relationship(back_populates="andamentos")


class StatusTarefa(enum.StrEnum):
    a_fazer = "a_fazer"
    em_andamento = "em_andamento"
    concluida = "concluida"
    cancelada = "cancelada"


class PrioridadeTarefa(enum.StrEnum):
    baixa = "baixa"
    media = "media"
    alta = "alta"
    urgente = "urgente"


class TipoTarefa(enum.StrEnum):
    prazo = "prazo"  # prazo processual
    audiencia = "audiencia"
    diligencia = "diligencia"
    reuniao = "reuniao"
    peticao = "peticao"
    ligacao = "ligacao"
    administrativo = "administrativo"
    outro = "outro"


class Tarefa(Base, Timestamped):
    """Tarefa do escritório (prazos, audiências, diligências...). Normalmente ligada a um caso; pode ser avulsa."""

    __tablename__ = "fat_tarefa"

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenant.id"), index=True)
    caso_id: Mapped[int | None] = mapped_column(ForeignKey("fat_caso.id", ondelete="CASCADE"), index=True)
    titulo: Mapped[str] = mapped_column(String(200))
    descricao: Mapped[str | None] = mapped_column(Text)
    tipo: Mapped[TipoTarefa] = mapped_column(_enum(TipoTarefa), default=TipoTarefa.outro)
    status: Mapped[StatusTarefa] = mapped_column(_enum(StatusTarefa), default=StatusTarefa.a_fazer, index=True)
    prioridade: Mapped[PrioridadeTarefa] = mapped_column(_enum(PrioridadeTarefa), default=PrioridadeTarefa.media)
    prazo: Mapped[date | None] = mapped_column(Date, index=True)
    hora: Mapped[str | None] = mapped_column(String(5))  # HH:MM (audiências, reuniões)
    responsavel_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id"), index=True)
    etiquetas: Mapped[list[str]] = mapped_column(JSON, default=list)
    concluida_em: Mapped[date | None] = mapped_column(Date)
    criado_por_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id"))

    caso: Mapped["Caso | None"] = relationship()


class AnexoCaso(Base, Timestamped):
    __tablename__ = "fat_anexo"

    id: Mapped[int] = mapped_column(primary_key=True)
    caso_id: Mapped[int | None] = mapped_column(ForeignKey("fat_caso.id", ondelete="CASCADE"), index=True)  # vazio: tarefa avulsa
    tarefa_id: Mapped[int | None] = mapped_column(ForeignKey("fat_tarefa.id", ondelete="CASCADE"), index=True)  # pasta Tarefas
    nome: Mapped[str] = mapped_column(String(255))  # nome original do arquivo
    descricao: Mapped[str | None] = mapped_column(String(300))
    categoria: Mapped[str | None] = mapped_column(String(60))  # Petição, Contrato, Procuração...
    caminho: Mapped[str] = mapped_column(String(500))
    tamanho: Mapped[int] = mapped_column(Integer, default=0)
    mime: Mapped[str | None] = mapped_column(String(100))
    enviado_por_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id"))
    despesa_id: Mapped[int | None] = mapped_column(ForeignKey("fat_despesa.id", ondelete="CASCADE"), index=True)  # pasta Despesas

    caso: Mapped["Caso | None"] = relationship(back_populates="anexos")
    tarefa: Mapped["Tarefa | None"] = relationship()

    @property
    def tenant_id(self) -> int | None:
        if self.caso:
            return self.caso.tenant_id
        return self.tarefa.tenant_id if self.tarefa else None


class RegraCobranca(Base, Timestamped):
    """Como o cliente paga. No contrato vale para o contrato todo; no caso, vence a do contrato para aquele caso."""

    __tablename__ = "fat_regra"

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenant.id"), index=True)
    contrato_id: Mapped[int] = mapped_column(ForeignKey("fat_contrato.id"), index=True)
    caso_id: Mapped[int | None] = mapped_column(ForeignKey("fat_caso.id"), index=True)
    tipo: Mapped[TipoRegra] = mapped_column(_enum(TipoRegra))
    descricao: Mapped[str] = mapped_column(Text)  # texto que sai na fatura (inteiro, como veio da planilha)
    valor: Mapped[Decimal | None] = mapped_column(Dinheiro)
    data_pagamento: Mapped[date | None] = mapped_column(Date)  # fixo
    # recorrente: padrão + intervalo de recorrência
    frequencia: Mapped[Frequencia | None] = mapped_column(_enum(Frequencia))
    intervalo: Mapped[int] = mapped_column(Integer, default=1)  # "a cada N" dias/semanas/meses/anos
    data_inicio: Mapped[date | None] = mapped_column(Date)  # começa em (1ª parcela)
    termino: Mapped[Termino] = mapped_column(_enum(Termino), default=Termino.sem)
    ocorrencias: Mapped[int | None] = mapped_column(Integer)  # termina após N parcelas
    data_fim: Mapped[date | None] = mapped_column(Date)  # termina em
    tabela_preco_id: Mapped[int | None] = mapped_column(ForeignKey("fat_tabela.id"))  # hora: vazio = do caso/contrato
    # hora com tabela por faixas: escalonada (cada faixa vale para as horas dentro dela) | atingida (o total do mês
    # escolhe uma faixa só, que vale para todas as horas). Sem faixas, a regra cobra como sempre (tabela × cargo).
    faixas_modo: Mapped[str] = mapped_column(String(15), default="escalonada", server_default="escalonada")
    # limites da regra por hora (limites.py; tudo desligado = cobra como sempre)
    # por faturamento: mínimo/máximo do valor das horas desta regra num mesmo faturamento (depois das faixas)
    limite_faturamento: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    limite_minimo: Mapped[Decimal | None] = mapped_column(Dinheiro)
    limite_maximo: Mapped[Decimal | None] = mapped_column(Dinheiro)
    limite_excedente: Mapped[str | None] = mapped_column(String(10))  # passou do máximo: banco | desconto
    limite_desconto: Mapped[str | None] = mapped_column(String(10))  # desconto: total | zero | oculto
    limite_complemento: Mapped[str | None] = mapped_column(String(10))  # abaixo do mínimo: credito | simples
    # limite de crédito do banco de horas (o banco não passa deste valor; o resto vira desconto)
    limite_banco: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    limite_banco_valor: Mapped[Decimal | None] = mapped_column(Dinheiro)
    # limite da regra inteira (soma de todos os faturamentos): limitar (zero | oculto | desconto) ou só estimativa
    limite_regra: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    limite_regra_valor: Mapped[Decimal | None] = mapped_column(Dinheiro)
    limite_regra_modo: Mapped[str | None] = mapped_column(String(10))  # limitar | estimativa
    limite_regra_forma: Mapped[str | None] = mapped_column(String(10))  # zero | oculto | desconto
    ativo: Mapped[bool] = mapped_column(Boolean, default=True)
    observacao: Mapped[str | None] = mapped_column(Text)

    contrato: Mapped[Contrato] = relationship(foreign_keys=[contrato_id])
    caso: Mapped["Caso | None"] = relationship(back_populates="regras")
    tabela_preco: Mapped["TabelaPreco | None"] = relationship()
    faixas: Mapped[list["RegraFaixa"]] = relationship(back_populates="regra", cascade="all, delete-orphan",
                                                     order_by="RegraFaixa.ordem")


class RegraFaixa(Base):
    """Faixa de horas do mês de uma regra por hora (tabela progressiva / regressiva): de 0 a 10 h cobra de um jeito,
    de 10 a 20 h de outro... As faixas são contíguas, começam em 0 e a última não tem limite (`ate` vazio).
    O cálculo está em `faixas.py`."""

    __tablename__ = "fat_regra_faixa"

    id: Mapped[int] = mapped_column(primary_key=True)
    regra_id: Mapped[int] = mapped_column(ForeignKey("fat_regra.id", ondelete="CASCADE"), index=True)
    ordem: Mapped[int] = mapped_column(Integer, default=0)
    de: Mapped[Decimal] = mapped_column(Numeric(8, 2))  # horas
    ate: Mapped[Decimal | None] = mapped_column(Numeric(8, 2))  # vazio = em diante
    forma: Mapped[FormaFaixa] = mapped_column(_enum(FormaFaixa))
    valor: Mapped[Decimal | None] = mapped_column(Dinheiro)  # fixo: valor da faixa · hora: valor/hora
    tabela_preco_id: Mapped[int | None] = mapped_column(ForeignKey("fat_tabela.id"))  # forma = tabela
    percentual: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))  # forma = percentual

    regra: Mapped[RegraCobranca] = relationship(back_populates="faixas")
    tabela_preco: Mapped["TabelaPreco | None"] = relationship()


class RegraSaldoMov(Base, Timestamped):
    """Extrato do banco de horas e do crédito do cliente de uma regra por hora (limites.py). O saldo nunca é gravado:
    é a soma das entradas menos as saídas. Os movimentos nascem ao gerar a fatura; cancelar a fatura lança o estorno."""

    __tablename__ = "fat_regra_saldo_mov"

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenant.id"), index=True)
    regra_id: Mapped[int] = mapped_column(ForeignKey("fat_regra.id", ondelete="CASCADE"), index=True)
    tipo: Mapped[str] = mapped_column(String(10))  # banco | credito
    sentido: Mapped[str] = mapped_column(String(10))  # entrada | saida
    valor: Mapped[Decimal] = mapped_column(Dinheiro)  # sempre positivo
    data: Mapped[date] = mapped_column(Date)
    descricao: Mapped[str] = mapped_column(Text)
    fatura_id: Mapped[int | None] = mapped_column(ForeignKey("fatura.id", ondelete="SET NULL"), index=True)
    revisao_id: Mapped[int | None] = mapped_column(ForeignKey("fat_revisao.id", ondelete="SET NULL"))
    estorno_de_id: Mapped[int | None] = mapped_column(ForeignKey("fat_regra_saldo_mov.id", ondelete="SET NULL"))
    manual: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())  # ajuste do administrador
    usuario_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id"))


class Timesheet(Base, Timestamped):
    __tablename__ = "fat_timesheet"

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenant.id"), index=True)
    caso_id: Mapped[int] = mapped_column(ForeignKey("fat_caso.id"), index=True)
    profissional_id: Mapped[int] = mapped_column(ForeignKey("usuario.id"), index=True)  # funcionário (usuário)
    data: Mapped[date] = mapped_column(Date, index=True)
    minutos: Mapped[int] = mapped_column(Integer)
    descricao: Mapped[str] = mapped_column(Text)
    faturavel: Mapped[bool] = mapped_column(Boolean, default=True)
    fatura_item_id: Mapped[int | None] = mapped_column(ForeignKey("fat_fatura_item.id", ondelete="SET NULL"))

    caso: Mapped[Caso] = relationship()
    profissional = relationship("Usuario")


class TipoDespesa(enum.StrEnum):
    custas = "custas"
    copias = "copias"
    deslocamento = "deslocamento"
    correio = "correio"
    diligencia = "diligencia"
    honorario_perito = "honorario_perito"
    outros = "outros"


class Despesa(Base, Timestamped):
    __tablename__ = "fat_despesa"

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenant.id"), index=True)
    caso_id: Mapped[int] = mapped_column(ForeignKey("fat_caso.id"), index=True)
    data: Mapped[date] = mapped_column(Date, index=True)
    tipo: Mapped[TipoDespesa] = mapped_column(_enum(TipoDespesa), default=TipoDespesa.outros)
    descricao: Mapped[str] = mapped_column(String(300))
    valor: Mapped[Decimal] = mapped_column(Dinheiro)
    reembolsavel: Mapped[bool] = mapped_column(Boolean, default=True)
    comprovante_path: Mapped[str | None] = mapped_column(String(500))
    lancado_por_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id"))
    fatura_item_id: Mapped[int | None] = mapped_column(ForeignKey("fat_fatura_item.id", ondelete="SET NULL"))
    # encaminhada para Contas a pagar (despesa_conta.py): no máximo uma conta por despesa (o reembolso agrupado põe várias
    # despesas do mesmo profissional numa conta só); o faturamento não muda
    conta_pagar_id: Mapped[int | None] = mapped_column(ForeignKey("fin_conta_pagar.id", ondelete="SET NULL"), index=True)
    # pedido de reembolso (reembolsos.py): o profissional pagou do próprio bolso. Situação gravada: pendente | aprovado |
    # recusado | cancelado; "pago" é calculado (aprovado com a conta a pagar paga)
    reembolso_usuario_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id"), index=True)
    reembolso_status: Mapped[str | None] = mapped_column(String(12), index=True)
    reembolso_motivo: Mapped[str | None] = mapped_column(Text)
    reembolso_decidido_por_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id"))
    reembolso_decidido_em: Mapped[datetime | None] = mapped_column(UtcDateTime())
    # categoria/subcategoria do Financeiro (tipo despesa) da conta a pagar do reembolso; vazio = "Reembolso de despesas"
    fin_categoria_id: Mapped[int | None] = mapped_column(ForeignKey("fin_categoria.id", ondelete="SET NULL"))
    fin_subcategoria_id: Mapped[int | None] = mapped_column(ForeignKey("fin_subcategoria.id", ondelete="SET NULL"))

    caso: Mapped[Caso] = relationship()


class FaturaItem(Base):
    """Linha de uma fatura (NH ou ND). `chave_cobranca` UNIQUE impede cobrar a mesma parcela duas vezes."""

    __tablename__ = "fat_fatura_item"

    id: Mapped[int] = mapped_column(primary_key=True)
    fatura_id: Mapped[int] = mapped_column(ForeignKey("fatura.id", ondelete="CASCADE"), index=True)
    tipo: Mapped[str] = mapped_column(String(15))  # fixo | recorrente | hora | despesa
    regra_id: Mapped[int | None] = mapped_column(ForeignKey("fat_regra.id"))
    caso_id: Mapped[int | None] = mapped_column(ForeignKey("fat_caso.id"))
    competencia: Mapped[date | None] = mapped_column(Date)
    chave_cobranca: Mapped[str | None] = mapped_column(String(60), unique=True)
    data: Mapped[date | None] = mapped_column(Date)
    descricao: Mapped[str] = mapped_column(Text)
    profissional: Mapped[str | None] = mapped_column(String(150))
    quantidade: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))  # horas
    valor_unitario: Mapped[Decimal | None] = mapped_column(Dinheiro)
    valor: Mapped[Decimal] = mapped_column(Dinheiro)
    # regra por faixas: {"trechos": [[de, até]] (posição das horas no mês), "texto": de onde veio o valor, "fixo": chave}
    faixa: Mapped[dict | None] = mapped_column(JSON)
    # limites da regra (limites.py): {"regra", "base", "texto", "oculto", "kind", "mov"}; oculto = não sai na NH
    limite: Mapped[dict | None] = mapped_column(JSON)

    fatura = relationship("Fatura", backref=backref("itens", order_by="FaturaItem.id", cascade="all, delete-orphan"))
    caso: Mapped["Caso | None"] = relationship()


class StatusRevisao(enum.StrEnum):
    em_revisao = "em_revisao"
    faturada = "faturada"
    descartada = "descartada"


class Revisao(Base, Timestamped):
    """Pré-fatura "Em Revisão": os itens ficam reservados (somem de Itens a faturar) até aprovar ou descartar.

    Na revisão dá para incluir/excluir horas, lançamentos avulsos e parcelas de regra, editar textos e valores e
    pedir a análise da IA. Aprovar gera a fatura (NH ou ND) com o que sobrou.
    """

    __tablename__ = "fat_revisao"

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenant.id"), index=True)
    numero: Mapped[int] = mapped_column(Integer)
    aba: Mapped[str] = mapped_column(String(15))  # honorarios | despesas
    contrato_id: Mapped[int] = mapped_column(ForeignKey("fat_contrato.id"), index=True)
    tomador_id: Mapped[int] = mapped_column(ForeignKey("tomador.id"), index=True)
    de: Mapped[date] = mapped_column(Date)
    ate: Mapped[date] = mapped_column(Date)
    status: Mapped[StatusRevisao] = mapped_column(_enum(StatusRevisao), default=StatusRevisao.em_revisao, index=True)
    criado_por_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id"))
    responsavel_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id"))
    observacao: Mapped[str | None] = mapped_column(Text)  # vai para a fatura
    nota_interna: Mapped[str | None] = mapped_column(Text)
    # só nesta fatura (Fluxo › Alterar), vazio = o do contrato: [{"tomador_id", "percentual"}], vencimento
    # (padrao | emissao | dias | dia_mes | data) e forma de pagamento — contrato_cobranca.py
    pagadores: Mapped[list | None] = mapped_column(JSON)
    vencimento_modo: Mapped[str | None] = mapped_column(String(10))
    vencimento_dia: Mapped[int | None] = mapped_column(Integer)
    vencimento_data: Mapped[date | None] = mapped_column(Date)
    forma_pagamento: Mapped[str | None] = mapped_column(String(15))
    ia_analise: Mapped[dict | None] = mapped_column(JSON)
    fatura_id: Mapped[int | None] = mapped_column(ForeignKey("fatura.id"))
    concluida_em: Mapped[date | None] = mapped_column(Date)
    eventos: Mapped[list] = mapped_column(JSON, default=list)
    campos_valores: Mapped[dict | None] = mapped_column(JSON)  # campos livres do cliente: vão para a fatura (campos_nota.py)

    contrato: Mapped[Contrato] = relationship()
    itens: Mapped[list["RevisaoItem"]] = relationship(back_populates="revisao", cascade="all, delete-orphan",
                                                     order_by="(RevisaoItem.data, RevisaoItem.id)")

    __table_args__ = (UniqueConstraint("tenant_id", "numero", name="uq_fat_revisao_numero"),)

    def evento(self, texto: str, usuario: str | None = None) -> None:
        from app.core.db import agora

        self.eventos = [*(self.eventos or []), {"em": agora().isoformat(), "texto": texto, "usuario": usuario}]


class RevisaoItem(Base):
    __tablename__ = "fat_revisao_item"

    id: Mapped[int] = mapped_column(primary_key=True)
    revisao_id: Mapped[int] = mapped_column(ForeignKey("fat_revisao.id", ondelete="CASCADE"), index=True)
    chave: Mapped[str] = mapped_column(String(60), index=True)  # regra:… · ts:… · desp:… · avulso:…
    tipo: Mapped[str] = mapped_column(String(15))  # fixo | recorrente | hora | despesa | avulso
    regra_id: Mapped[int | None] = mapped_column(ForeignKey("fat_regra.id"))
    caso_id: Mapped[int | None] = mapped_column(ForeignKey("fat_caso.id"))
    competencia: Mapped[date | None] = mapped_column(Date)
    parcela: Mapped[str | None] = mapped_column(String(15))
    data: Mapped[date] = mapped_column(Date)
    descricao: Mapped[str] = mapped_column(Text)
    profissional: Mapped[str | None] = mapped_column(String(150))
    profissional_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id"))
    quantidade: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    valor_unitario: Mapped[Decimal | None] = mapped_column(Dinheiro)
    valor: Mapped[Decimal] = mapped_column(Dinheiro)
    valor_original: Mapped[Decimal] = mapped_column(Dinheiro)
    origem_id: Mapped[int | None] = mapped_column(Integer)  # timesheet ou despesa
    excluido: Mapped[bool] = mapped_column(Boolean, default=False)
    manual: Mapped[bool] = mapped_column(Boolean, default=False)  # incluído durante a revisão
    faixa: Mapped[dict | None] = mapped_column(JSON)  # regra por faixas (igual a FaturaItem.faixa)
    limite: Mapped[dict | None] = mapped_column(JSON)  # limites da regra (igual a FaturaItem.limite)

    revisao: Mapped[Revisao] = relationship(back_populates="itens")
    caso: Mapped["Caso | None"] = relationship()

    @property
    def detalhe(self) -> str | None:
        """De onde veio o valor (regra por faixas e limites da regra)."""
        partes = [t for t in ((self.faixa or {}).get("texto"), (self.limite or {}).get("texto")) if t]
        return " · ".join(partes) or None

    @property
    def automatico(self) -> bool:
        """Linha calculada pelos limites da regra (complemento, banco de horas, crédito, desconto)."""
        return self.tipo == "limite"

    @property
    def oculto(self) -> bool:
        return bool((self.limite or {}).get("oculto"))


class RevisaoVersao(Base, Timestamped):
    """Retrato da revisão a cada alteração salva (regras em `revisao_versoes.py`).

    Versão 1 = "original" (o que veio de Itens a faturar); depois "edicao" (alterações seguidas do mesmo usuário em
    poucos minutos ficam numa versão só), "restaurada" e, ao aprovar, a "aprovada" (ligada à fatura).
    """

    __tablename__ = "fat_revisao_versao"

    id: Mapped[int] = mapped_column(primary_key=True)
    revisao_id: Mapped[int] = mapped_column(ForeignKey("fat_revisao.id", ondelete="CASCADE"), index=True)
    numero: Mapped[int] = mapped_column(Integer)
    tipo: Mapped[str] = mapped_column(String(15))  # original | edicao | restaurada | aprovada
    usuario_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id"))
    usuario_nome: Mapped[str | None] = mapped_column(String(150))
    resumo: Mapped[list] = mapped_column(JSON, default=list)  # o que mudou (uma linha por alteração)
    itens: Mapped[list] = mapped_column(JSON, default=list)  # retrato completo dos itens
    observacao: Mapped[str | None] = mapped_column(Text)
    total: Mapped[Decimal] = mapped_column(Dinheiro, default=0)
    qtd_itens: Mapped[int] = mapped_column(Integer, default=0)
    fatura_id: Mapped[int | None] = mapped_column(ForeignKey("fatura.id"))
    reconstruida: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())

    __table_args__ = (UniqueConstraint("revisao_id", "numero", name="uq_fat_revisao_versao_numero"),)


class ModeloNota(Base, Timestamped):
    """Modelo do PDF da fatura (NH = honorários, ND = despesas): Configurações › Modelo de Notas. Os dois padrões
    do sistema nascem sozinhos por escritório (`modelos_nota.garantir_modelos`) e, com tudo ligado, desenham a nota
    exatamente como antes. O cliente pode ter um modelo próprio por tipo (`tomador.modelo_nh_id/modelo_nd_id`)."""

    __tablename__ = "fat_modelo_nota"

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenant.id"), index=True)
    nome: Mapped[str] = mapped_column(String(100))
    tipo: Mapped[str] = mapped_column(String(15))  # honorarios | despesas
    sistema: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())  # os 2 padrões: não se excluem
    padrao: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())  # um por tipo por escritório
    ativo: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    idioma: Mapped[str] = mapped_column(String(2), default="pt", server_default="pt")  # pt | en (rótulos fixos do PDF)
    # textos (aceitam {cliente} {documento} {vencimento} {emissao} {valor} {codigo})
    titulo: Mapped[str] = mapped_column(String(150))
    subtitulo: Mapped[str | None] = mapped_column(String(200))
    observacao: Mapped[str | None] = mapped_column(Text)  # capa: texto fixo antes dos itens
    texto_final: Mapped[str | None] = mapped_column(Text)  # depois dos totais
    # capa: texto livre (favorecido, banco, agência, C/C...) que substitui os dados bancários automáticos da emissora
    # e as instruções de Configurações; vazio = o automático de sempre
    instrucoes_pagamento: Mapped[str | None] = mapped_column(Text)
    instrucoes: Mapped[list | None] = mapped_column(JSON)  # [{"titulo", "texto"}]: um bloco cada, no fim
    mostrar_instrucoes: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    rodape: Mapped[str | None] = mapped_column(Text)  # várias linhas; vazio = "{marca} • MayaJus"
    cor_destaque: Mapped[str | None] = mapped_column(String(7))  # vazio = o desenho de sempre (títulos em cinza escuro)
    # o que aparece
    mostrar_logo: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    mostrar_emitente: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())  # endereço/contato
    mostrar_endereco_cliente: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    mostrar_contrato: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    mostrar_casos: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    mostrar_rps: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())  # RPS/lote/verificação
    mostrar_campos_cliente: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    mostrar_total_horas: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    mostrar_tributos: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())  # um por um
    mostrar_pagamento: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    mostrar_pix: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())  # QR + copia e cola
    # layout dos itens: detalhado (tabela com as colunas abaixo) | total (só a descrição da fatura e o valor)
    itens_modo: Mapped[str] = mapped_column(String(10), default="detalhado", server_default="detalhado")
    # nenhum (lista corrida, o de sempre) | contrato_caso | contrato_caso_profissional — com cabeçalho e subtotal
    # por grupo; dentro do grupo, sempre por data
    agrupamento: Mapped[str] = mapped_column(String(30), default="nenhum", server_default="nenhum")
    col_data: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    col_integrante: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    col_categoria: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    col_valor_hora: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    col_horas: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    col_valor: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    col_descricao: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())


from app.modules.faturamento.tipos_caso import (  # noqa: E402, F401  (tabelas que acompanham o caso)
    CasoAdministrativo,
    CasoConsultivo,
    CasoContencioso,
    CasoEquipe,
    CasoLista,
    EnvCategoria,
    Envolvimento,
    EnvolvimentoAdvogado,
    EnvQualificacao,
)
from app.modules.faturamento.ts_periodos import TsExcecao, TsPeriodo  # noqa: E402, F401  (período de lançamento de timesheet)
