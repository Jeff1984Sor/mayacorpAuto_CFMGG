"""Planos do MayaJus e os recursos que cada um libera. Toda funcionalidade nova entra em RECURSOS (e no admin)."""

from decimal import Decimal

from sqlalchemy import select

from app.controle.models import Plano

# chave → rótulo exibido no admin e no "Meu plano"
RECURSOS: dict[str, str] = {
    "gestao": "Gestão de processos e financeiro",
    "automacoes": "Automações padrão",
    "contador": "Integração com contador",
    "boletos": "Boletos registrados (CNAB 240, remessa e retorno)",
    "relatorios": "Relatórios com gráficos, gerador de relatórios e Excel",
    "partes": "Tipos de caso (contencioso, consultivo, administrativo) e cadastro único de partes e advogados",
    "comissoes": "Comissões dos profissionais (regras por cliente, contrato ou caso e conta a pagar)",
    "conciliacao": "Conciliação bancária (extrato do banco × contas a pagar e faturas, com revisão em lote)",
    "claude": "Conector do Claude (MCP): consultar e operar o sistema conversando",
    "rh": "RH: colaboradores, documentos, remuneração e recibos, organograma, painel e portal do colaborador",
    "equipamentos": "Equipamentos: inventário, posse e termo de responsabilidade com aceite",
    "rh_ferias": "Férias e ausências, benefícios e onboarding",
    "rh_ponto": "Ponto e jornada",
    "rh_talentos": "Desempenho, recrutamento e treinamentos",
    "crm": "Comercial (CRM): prospects, funil de oportunidades, atividades, propostas de honorários e indicadores",
}

# o núcleo do MayaJus: sempre liberado, em qualquer plano (nunca bloqueado no servidor)
RECURSOS_BASE: tuple[str, ...] = ("gestao", "partes")


def efetivos(c) -> list[str] | None:
    """Recursos que o escritório usa de verdade: os do plano ∪ liberados na ficha − retirados na ficha, mais os da
    base. None = tudo (o admin da MayaCorp, ou a ficha com "Liberar todos os recursos"). O mapa recurso → rotas
    está em core/permissoes.py (`recurso_da_rota`)."""
    if c.tipo == "mayacorp" or c.recursos_todos:
        return None
    do_plano = set(c.plano.recursos or []) if c.plano else set()
    ligados = (do_plano | set(c.recursos_extras or [])) - set(c.recursos_retirados or []) | set(RECURSOS_BASE)
    return [k for k in RECURSOS if k in ligados]


# robôs feitos sob medida, liberados cliente a cliente na ficha do admin (Clientes › Ficha › Robôs liberados)
ROBOS: dict[str, str] = {
    "nfse_lote": "Emissor de NFS-e em lote (arquivo da Lello)",
    "porto_seguro": "Upload Porto Seguro (em breve)",
}

PADRAO = [
    # nome, mensal, anual (2 meses grátis), usuários, notas/mês, recursos
    ("Solo", "119", "1190", 1, 20, ["gestao", "partes", "relatorios", "claude"]),
    ("Escritório", "279", "2790", 5, 100, ["gestao", "partes", "boletos", "relatorios", "comissoes", "conciliacao", "claude", "rh", "equipamentos", "crm"]),
    ("Pro", "549", "5490", 15, 500, ["gestao", "partes", "automacoes", "contador", "boletos", "relatorios", "comissoes", "conciliacao", "claude",
                                       "rh", "equipamentos", "rh_ferias", "rh_ponto", "rh_talentos", "crm"]),
    ("Ilimitado", "990", "9900", 30, None, ["gestao", "partes", "automacoes", "contador", "boletos", "relatorios", "comissoes", "conciliacao",
                                             "claude", "rh", "equipamentos", "rh_ferias", "rh_ponto", "rh_talentos", "crm"]),
]


def garantir_padrao(db) -> None:
    """Na primeira vez cria a tabela de planos da MayaCorp (depois é editada no admin)."""
    if db.scalar(select(Plano.id).limit(1)):
        return
    for ordem, (nome, mensal, anual, usuarios, notas, recursos) in enumerate(PADRAO):
        db.add(Plano(nome=nome, preco_mensal=Decimal(mensal), preco_anual=Decimal(anual), usuarios=usuarios,
                     notas_mes=notas, preco_nota_excedente=Decimal("0.50"), preco_usuario_adicional=Decimal("49.90"),
                     recursos=recursos, ordem=ordem))
    db.commit()
