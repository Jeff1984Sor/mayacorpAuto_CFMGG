"""RH · colaboradores (inspirado no RCA_Final/rh).

A pessoa é sempre o `Usuario` (colaborador = profissional = usuário). Aqui ficam só os complementos de RH, todos
pela `usuario_id`: a ficha 1:1 (`rh_ficha`), contatos de emergência, pastas e documentos, itens de pagamento (que
geram as contas a pagar do Financeiro com `funcionario_id` = o colaborador), recibos, modelos de e-mail e de recibo,
o histórico de e-mails, a configuração do RH (agendamento do e-mail de pagamento, avisos de comemoração) e a trava
dos avisos de aniversário (`rh_aviso_comemoracao`, UNIQUE: o mesmo aviso nunca sai duas vezes).
"""

from datetime import date
from decimal import Decimal
from typing import Any

from sqlalchemy import JSON, Boolean, Date, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, Timestamped

Dinheiro = Numeric(14, 2)

SEXOS = {"M": "Masculino", "F": "Feminino"}
ESTADOS_CIVIS = {"solteiro": "Solteiro(a)", "casado": "Casado(a)", "divorciado": "Divorciado(a)", "viuvo": "Viúvo(a)",
                 "uniao": "União estável"}
TIPOS_CONTRATO = {"clt": "CLT", "pj": "PJ", "estagio": "Estágio", "socio": "Sócio", "associado": "Associado",
                  "autonomo": "Autônomo", "temporario": "Temporário", "aprendiz": "Aprendiz"}
# recorrência do item de pagamento → intervalo em meses (0 = pagamento único)
RECORRENCIAS = {"mensal": 1, "bimestral": 2, "trimestral": 3, "semestral": 6, "anual": 12, "unica": 0}
ROTULO_RECORRENCIA = {"mensal": "Mensal", "bimestral": "Bimestral", "trimestral": "Trimestral", "semestral": "Semestral",
                      "anual": "Anual", "unica": "Única"}


class FichaRH(Base, Timestamped):
    """O que o RH sabe da pessoa além do cadastro de usuário (nome, e-mail, CPF, cargo, admissão, endereço)."""

    __tablename__ = "rh_ficha"

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenant.id"), index=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id", ondelete="CASCADE"), unique=True)
    # pessoais
    sexo: Mapped[str | None] = mapped_column(String(1))  # M | F | vazio ("Prezado(a)" nos e-mails)
    nacionalidade: Mapped[str | None] = mapped_column(String(60))
    profissao: Mapped[str | None] = mapped_column(String(120))
    rg: Mapped[str | None] = mapped_column(String(20))
    rg_orgao: Mapped[str | None] = mapped_column(String(20))
    data_nascimento: Mapped[date | None] = mapped_column(Date)
    estado_civil: Mapped[str | None] = mapped_column(String(20))
    # contrato
    departamento: Mapped[str | None] = mapped_column(String(120), index=True)
    tipo_contrato: Mapped[str | None] = mapped_column(String(20))
    data_demissao: Mapped[date | None] = mapped_column(Date)
    salario: Mapped[Decimal | None] = mapped_column(Dinheiro)  # só vale sem item de pagamento mensal (ver service)
    jornada: Mapped[str | None] = mapped_column(String(80))
    gestor_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id", ondelete="SET NULL"), index=True)
    # bancário
    pix: Mapped[str | None] = mapped_column(String(140))
    banco: Mapped[str | None] = mapped_column(String(140))
    agencia: Mapped[str | None] = mapped_column(String(20))
    conta: Mapped[str | None] = mapped_column(String(30))
    # saúde e emergência (a própria pessoa mantém no Meu RH)
    alergias: Mapped[str | None] = mapped_column(Text)
    reside_sozinho: Mapped[str | None] = mapped_column(String(3))  # sim | nao | vazio
    observacao: Mapped[str | None] = mapped_column(Text)
    # como sai nos documentos (recibo): em branco, usa o cadastro
    nome_documentos: Mapped[str | None] = mapped_column(String(200))
    cargo_documentos: Mapped[str | None] = mapped_column(String(160))
    endereco_documentos: Mapped[str | None] = mapped_column(String(300))


class ContatoEmergencia(Base, Timestamped):
    __tablename__ = "rh_contato_emergencia"

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenant.id"), index=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id", ondelete="CASCADE"), index=True)
    nome: Mapped[str] = mapped_column(String(150))
    parentesco: Mapped[str | None] = mapped_column(String(60))
    telefone: Mapped[str | None] = mapped_column(String(40))
    ordem: Mapped[int] = mapped_column(Integer, default=0)


class RhPasta(Base, Timestamped):
    """Pasta (um nível) para organizar os documentos de um colaborador."""

    __tablename__ = "rh_pasta"

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenant.id"), index=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id", ondelete="CASCADE"), index=True)
    nome: Mapped[str] = mapped_column(String(120))

    __table_args__ = (UniqueConstraint("usuario_id", "nome", name="uq_rh_pasta_usuario_nome"),)


class DocumentoRH(Base, Timestamped):
    __tablename__ = "rh_documento"

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenant.id"), index=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id", ondelete="CASCADE"), index=True)
    pasta_id: Mapped[int | None] = mapped_column(ForeignKey("rh_pasta.id", ondelete="SET NULL"), index=True)
    tipo: Mapped[str | None] = mapped_column(String(120))  # RG, CPF, Contrato, CTPS, Comprovante de endereço...
    descricao: Mapped[str | None] = mapped_column(String(200))
    data: Mapped[date | None] = mapped_column(Date)
    nome: Mapped[str] = mapped_column(String(255))  # nome original do arquivo
    caminho: Mapped[str] = mapped_column(String(500))
    tamanho: Mapped[int] = mapped_column(Integer, default=0)
    mime: Mapped[str | None] = mapped_column(String(120))
    enviado_por_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id", ondelete="SET NULL"))


class RhItemPagamento(Base, Timestamped):
    """Verba recorrente do colaborador (salário, vale, bônus...). Gera a série de contas a pagar no Financeiro.

    Todas as contas geradas levam o `grupo_recorrencia` do item: editar ou excluir o item mexe só nas que ainda não
    foram pagas (o que já foi pago é histórico e fica).
    """

    __tablename__ = "rh_item_pagamento"

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenant.id"), index=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id", ondelete="CASCADE"), index=True)
    descricao: Mapped[str] = mapped_column(String(200))
    valor: Mapped[Decimal] = mapped_column(Dinheiro)  # soma do rateio
    data_vencimento: Mapped[date] = mapped_column(Date)  # 1º vencimento
    recorrencia: Mapped[str] = mapped_column(String(12), default="mensal")  # chave de RECORRENCIAS
    indeterminada: Mapped[bool] = mapped_column(Boolean, default=True)
    repeticoes: Mapped[int] = mapped_column(Integer, default=12)
    # [{categoria_id, subcategoria_id, valor}] na ordem em que o RH lançou (é a ordem das verbas no recibo)
    rateio: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    grupo_recorrencia: Mapped[str] = mapped_column(String(32), index=True)
    ativo: Mapped[bool] = mapped_column(Boolean, default=True)


class RhModeloEmail(Base, Timestamped):
    """Modelo de e-mail com marcadores ({nome}, {competencia}, {tabela_pagamentos}...)."""

    __tablename__ = "rh_modelo_email"

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenant.id"), index=True)
    nome: Mapped[str] = mapped_column(String(120))
    assunto: Mapped[str] = mapped_column(String(255))
    corpo: Mapped[str] = mapped_column(Text)
    anexar_recibo: Mapped[bool] = mapped_column(Boolean, default=False)
    ativo: Mapped[bool] = mapped_column(Boolean, default=True)


class RhEmailEnviado(Base, Timestamped):
    """Histórico (aba E-mails da ficha): o que saiu, para quem, e se deu erro."""

    __tablename__ = "rh_email_enviado"

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenant.id"), index=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id", ondelete="CASCADE"), index=True)
    modelo_id: Mapped[int | None] = mapped_column(ForeignKey("rh_modelo_email.id", ondelete="SET NULL"))
    destinatario: Mapped[str] = mapped_column(String(255))
    copia: Mapped[list[str]] = mapped_column(JSON, default=list)
    assunto: Mapped[str] = mapped_column(String(255))
    corpo: Mapped[str] = mapped_column(Text)  # texto enviado (marcadores já trocados)
    competencia: Mapped[date | None] = mapped_column(Date)
    sucesso: Mapped[bool] = mapped_column(Boolean, default=False)
    erro: Mapped[str | None] = mapped_column(Text)
    automatico: Mapped[bool] = mapped_column(Boolean, default=False)  # saiu pelo agendamento
    enviado_por_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id", ondelete="SET NULL"))


class RhModeloRecibo(Base, Timestamped):
    __tablename__ = "rh_modelo_recibo"

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenant.id"), index=True)
    nome: Mapped[str] = mapped_column(String(120))
    titulo: Mapped[str] = mapped_column(String(200), default="RECIBO DE PAGAMENTO")
    corpo: Mapped[str] = mapped_column(Text)
    incluir_tabela: Mapped[bool] = mapped_column(Boolean, default=True)  # tabela de verbas + TOTAL no fim
    padrao: Mapped[bool] = mapped_column(Boolean, default=False)
    ativo: Mapped[bool] = mapped_column(Boolean, default=True)


class RhRecibo(Base, Timestamped):
    """Recibo do mês de um colaborador: o PDF gerado pelo sistema e/ou o assinado que o RH sobe. Um por competência."""

    __tablename__ = "rh_recibo"

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenant.id"), index=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id", ondelete="CASCADE"), index=True)
    competencia: Mapped[date] = mapped_column(Date, index=True)  # dia 1 do mês de referência
    descricao: Mapped[str] = mapped_column(String(200), default="Recibo de pagamento")
    valor: Mapped[Decimal] = mapped_column(Dinheiro, default=Decimal(0))
    modelo_id: Mapped[int | None] = mapped_column(ForeignKey("rh_modelo_recibo.id", ondelete="SET NULL"))
    caminho: Mapped[str | None] = mapped_column(String(500))  # PDF gerado
    assinado_caminho: Mapped[str | None] = mapped_column(String(500))  # recibo assinado enviado pelo RH
    assinado_nome: Mapped[str | None] = mapped_column(String(255))
    enviado: Mapped[bool] = mapped_column(Boolean, default=False)  # entregue ao colaborador
    data_envio: Mapped[date | None] = mapped_column(Date)
    criado_por_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id", ondelete="SET NULL"))

    __table_args__ = (UniqueConstraint("usuario_id", "competencia", name="uq_rh_recibo_usuario_competencia"),)


class RhConfig(Base, Timestamped):
    """Configurações do RH do escritório (uma linha por tenant)."""

    __tablename__ = "rh_config"

    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenant.id"), primary_key=True)
    # e-mail de pagamento automático (rotina diária)
    email_ativo: Mapped[bool] = mapped_column(Boolean, default=False)
    email_dia: Mapped[int] = mapped_column(Integer, default=5)  # 1 a 28
    email_hora: Mapped[int] = mapped_column(Integer, default=9)
    email_modelo_id: Mapped[int | None] = mapped_column(ForeignKey("rh_modelo_email.id", ondelete="SET NULL"))
    email_copia: Mapped[list[str]] = mapped_column(JSON, default=list)  # vale também para o envio manual
    email_ultima_competencia: Mapped[date | None] = mapped_column(Date)  # trava contra envio repetido
    # avisos de comemoração para a equipe
    aviso_aniversario: Mapped[bool] = mapped_column(Boolean, default=False)
    aviso_tempo_casa: Mapped[bool] = mapped_column(Boolean, default=False)
    aviso_mensagem: Mapped[str | None] = mapped_column(Text)  # texto do e-mail de aniversário (vazio = o padrão)
    # listas e documentos
    departamentos: Mapped[list[str]] = mapped_column(JSON, default=list)
    cidade_documentos: Mapped[str | None] = mapped_column(String(80))  # "São Paulo, 05 de junho de 2026" no recibo


class AvisoComemoracao(Base):
    """O e-mail de aniversário (de vida ou de casa) daquele dia já saiu: nunca sai duas vezes."""

    __tablename__ = "rh_aviso_comemoracao"

    id: Mapped[int] = mapped_column(primary_key=True)
    tenant_id: Mapped[int] = mapped_column(ForeignKey("tenant.id"), index=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id", ondelete="CASCADE"), index=True)
    tipo: Mapped[str] = mapped_column(String(12))  # nascimento | casa
    data: Mapped[date] = mapped_column(Date)

    __table_args__ = (UniqueConstraint("usuario_id", "tipo", "data", name="uq_rh_aviso_comemoracao"),)
