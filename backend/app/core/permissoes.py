"""Perfis de acesso: catálogo de permissões e o mapa rota → permissão aplicado no servidor.

Cada permissão é "recurso.acao". O perfil "administrador" pode tudo. A checagem acontece em deps.get_contexto
para toda chamada da API: o frontend só esconde o que o servidor já recusa.
"""

import re

ROTULO_ACAO = {
    "ver": "Ver", "editar": "Criar e editar", "excluir": "Excluir", "importar": "Importar planilha", "usar": "Usar",
    "ver_todas": "Ver as de todos", "lancar": "Lançar horas", "ver_todos": "Ver as horas de todos", "faturar": "Faturar",
    "aprovar": "Aprovar e faturar", "baixar": "Dar baixa (pagamento)", "cancelar": "Cancelar", "configurar": "Configurar",
    "pagar": "Pagar / reabrir", "emitir": "Emitir NFS-e", "enviar_email": "Enviar por e-mail", "reabrir": "Reabrir concluídas",
    "protocolar": "Aprovar e protocolar", "ver_sigilosos": "Ver processos sigilosos",
    "conciliar": "Conciliar (subir extrato, criar lançamentos, dar baixa e desfazer)",
    "converter": "Converter em cliente",
}

CATALOGO: list[dict] = [
    {"grupo": "Geral", "recursos": [
        {"id": "dashboard", "nome": "Dashboard de Faturamento", "acoes": ["ver"]},
        {"id": "comunicador", "nome": "Comunicador", "acoes": ["usar"]},
        {"id": "ia", "nome": "Inteligência Artificial (análises, assistente, preencher e enriquecer)", "acoes": ["usar"]},
    ]},
    {"grupo": "Cadastros", "recursos": [
        {"id": "clientes", "nome": "Clientes", "acoes": ["ver", "editar", "excluir", "importar"]},
        {"id": "pessoas", "nome": "Pessoas (cadastro único de partes e advogados)", "acoes": ["ver", "editar", "excluir"]},
        {"id": "contratos", "nome": "Contratos e regras de cobrança", "acoes": ["ver", "editar", "excluir", "importar"]},
        {"id": "casos", "nome": "Casos (ficha, andamentos, despesas, anexos)", "acoes": ["ver", "editar", "excluir", "importar"]},
        {"id": "tarefas", "nome": "Tarefas", "acoes": ["ver", "editar", "excluir", "ver_todas", "reabrir"]},
        {"id": "timesheet", "nome": "Timesheet", "acoes": ["ver", "lancar", "ver_todos"]},
    ]},
    {"grupo": "Comercial", "recursos": [
        {"id": "crm_prospects", "nome": "Prospects (cadastro, conversão em cliente)", "acoes": ["ver", "editar", "excluir", "converter"]},
        {"id": "crm_oportunidades", "nome": "Oportunidades, funil, atividades, propostas e indicadores", "acoes": ["ver", "editar"]},
        {"id": "crm_config", "nome": "Configurar o funil (etapas e motivos de perda)", "acoes": ["ver", "editar"]},
    ]},
    {"grupo": "Faturamento", "recursos": [
        {"id": "itens_faturar", "nome": "Itens a faturar", "acoes": ["ver", "faturar"]},
        {"id": "revisoes", "nome": "Revisões de fatura", "acoes": ["ver", "editar", "aprovar"]},
        {"id": "faturas", "nome": "Faturas e fluxo de faturamento", "acoes": ["ver", "editar", "baixar", "cancelar"]},
        {"id": "relatorio_faturamento", "nome": "Relatório de Faturamento", "acoes": ["ver"]},
        {"id": "impostos", "nome": "Projeção de Impostos", "acoes": ["ver", "configurar"]},
    ]},
    {"grupo": "Financeiro", "recursos": [
        {"id": "contas_bancarias", "nome": "Contas bancárias, extrato e transferências", "acoes": ["ver", "editar", "excluir"]},
        {"id": "contas_pagar", "nome": "Contas a pagar", "acoes": ["ver", "editar", "excluir", "pagar"]},
        {"id": "categorias_fin", "nome": "Categorias e subcategorias", "acoes": ["ver", "editar"]},
        {"id": "fornecedores", "nome": "Fornecedores", "acoes": ["ver", "editar", "excluir"]},
        {"id": "relatorios_fin", "nome": "Fluxo de caixa, DRE, previsão e projeção", "acoes": ["ver"]},
        {"id": "conciliacao", "nome": "Conciliação bancária (extrato do banco × contas a pagar e faturas)", "acoes": ["ver", "conciliar"]},
        {"id": "comissoes", "nome": "Comissões dos profissionais (apuração e geração da conta a pagar)", "acoes": ["ver", "editar"]},
        {"id": "reembolsos", "nome": "Reembolsos aos profissionais (ver todos os pedidos e pagar; aprovar é só do administrador)",
         "acoes": ["ver", "pagar"]},
        {"id": "boletos", "nome": "Boletos registrados (CNAB 240: emissão, remessa e retorno)", "acoes": ["ver", "editar", "excluir"]},
    ]},
    {"grupo": "RH", "recursos": [
        {"id": "rh_colaboradores", "nome": "Colaboradores (ficha de RH, documentos, contatos de emergência, organograma)", "acoes": ["ver", "editar", "excluir"]},
        {"id": "rh_remuneracao", "nome": "Remuneração (salário, itens de pagamento, recibos e e-mails de pagamento)", "acoes": ["ver", "editar"]},
        {"id": "rh_painel", "nome": "Painel e indicadores de RH", "acoes": ["ver"]},
        {"id": "equipamentos", "nome": "Equipamentos (inventário, posse e termo de responsabilidade)", "acoes": ["ver", "editar", "excluir"]},
        {"id": "rh_ausencias", "nome": "Férias e ausências (pedidos, aprovação, períodos aquisitivos)", "acoes": ["ver", "editar", "aprovar"]},
        {"id": "rh_beneficios", "nome": "Benefícios", "acoes": ["ver", "editar"]},
        {"id": "rh_onboarding", "nome": "Onboarding e desligamento (checklists)", "acoes": ["ver", "editar"]},
        {"id": "rh_ponto", "nome": "Ponto e jornada (batidas, ajustes, fechamento)", "acoes": ["ver", "editar", "aprovar"]},
        {"id": "rh_desempenho", "nome": "Avaliação de desempenho", "acoes": ["ver", "editar"]},
        {"id": "rh_recrutamento", "nome": "Recrutamento (vagas e candidatos)", "acoes": ["ver", "editar"]},
        {"id": "rh_treinamentos", "nome": "Treinamentos", "acoes": ["ver", "editar"]},
    ]},
    {"grupo": "NFS-e", "recursos": [
        {"id": "nfse_emissao", "nome": "Nova emissão em lote e lotes", "acoes": ["ver", "emitir"]},
        {"id": "nfse_notas", "nome": "Notas emitidas e painel", "acoes": ["ver", "cancelar", "enviar_email"]},
        {"id": "nfse_recebimentos", "nome": "Recebimentos (extratos e baixas)", "acoes": ["ver", "editar"]},
    ]},
    {"grupo": "Tribunais", "recursos": [
        {"id": "trib_processos", "nome": "Processos dos tribunais (varredura pela OAB, importação, intimações, vínculos)",
         "acoes": ["ver", "editar", "importar", "excluir", "ver_sigilosos"]},
        {"id": "trib_protocolos", "nome": "Protocolo de petições (inicial e intermediária)", "acoes": ["ver", "editar", "protocolar"]},
    ]},
    {"grupo": "Configurações", "recursos": [
        {"id": "cfg_identidade", "nome": "Identidade (nome, logo, cor)", "acoes": ["ver", "editar"]},
        {"id": "cfg_profissionais", "nome": "Profissionais e categorias", "acoes": ["ver", "editar"]},
        {"id": "cfg_perfis", "nome": "Perfis de acesso", "acoes": ["ver", "editar"]},
        {"id": "cfg_emissoras", "nome": "Empresas emissoras", "acoes": ["ver", "editar"]},
        {"id": "cfg_certificado", "nome": "Certificado digital", "acoes": ["ver", "editar"]},
        {"id": "cfg_prefeitura", "nome": "Prefeitura (modo de emissão)", "acoes": ["ver", "editar"]},
        {"id": "cfg_parametros", "nome": "Parâmetros fiscais", "acoes": ["ver", "editar"]},
        {"id": "cfg_faturamento", "nome": "Faturamento (tabelas de preço, áreas, campos)", "acoes": ["ver", "editar"]},
        {"id": "cfg_financeiro", "nome": "Financeiro (conta de recebimento etc.)", "acoes": ["ver", "editar"]},
        {"id": "cfg_notificacoes", "nome": "Notificações e e-mail", "acoes": ["ver", "editar"]},
        {"id": "cfg_automacoes", "nome": "Automações (baixa automática, relatórios)", "acoes": ["ver", "editar"]},
        {"id": "cfg_tribunais", "nome": "Tribunais (modo, advogados e OABs, avisos de protocolo, consumo)", "acoes": ["ver", "editar"]},
        {"id": "auditoria", "nome": "Auditoria", "acoes": ["ver"]},
    ]},
]

TODAS = {f"{r['id']}.{a}" for g in CATALOGO for r in g["recursos"] for a in r["acoes"]}


def _todas_de(*recursos: str, acoes: tuple[str, ...] | None = None) -> set[str]:
    return {p for p in TODAS if p.split(".")[0] in recursos and (acoes is None or p.split(".")[1] in acoes)}


_CADASTROS = ("clientes", "pessoas", "contratos", "casos", "tarefas", "timesheet")
_FATURAMENTO = ("itens_faturar", "revisoes", "faturas", "relatorio_faturamento", "impostos", "dashboard")
_FINANCEIRO = ("contas_bancarias", "contas_pagar", "categorias_fin", "fornecedores", "relatorios_fin", "boletos", "comissoes", "conciliacao",
               "reembolsos")
_NFSE = ("nfse_emissao", "nfse_notas", "nfse_recebimentos")
_TRIBUNAIS = ("trib_processos", "trib_protocolos")
_CONFIG = tuple(r["id"] for g in CATALOGO if g["grupo"] == "Configurações" for r in g["recursos"])
# RH (fichas, salários, ponto, avaliações) é dado pessoal: nenhum perfil padrão além do Administrador vê; o administrador
# cria um perfil "RH" com o que quiser liberar. O portal "Meu RH" (/rh/eu) é livre para cada um ver o que é seu.
_RH = tuple(r["id"] for g in CATALOGO if g["grupo"] == "RH" for r in g["recursos"])

# perfis criados de saída em todo escritório (o administrador edita/duplica à vontade)
PERFIS_PADRAO: list[dict] = [
    {"nome": "Administrador", "descricao": "Acesso total, inclusive configurações e perfis.", "cor": "#1E2D6B",
     "administrador": True, "sistema": True, "permissoes": []},
    {"nome": "Operador", "descricao": "Usa todo o sistema; não altera configurações.", "cor": "#7C8FFF", "administrador": False,
     "sistema": False, "permissoes": sorted(TODAS - _todas_de(*_CONFIG) - _todas_de(*_RH) - {"crm_config.editar"} | _todas_de(*_CONFIG, acoes=("ver",))
                                            - {"auditoria.ver", "tarefas.reabrir", "trib_processos.ver_sigilosos"})},
    {"nome": "Advogado", "descricao": "Casos, tarefas e timesheet; sem financeiro.", "cor": "#1A8F5E", "administrador": False,
     "sistema": False, "permissoes": sorted(
         _todas_de(*_CADASTROS) - {"clientes.excluir", "pessoas.excluir", "contratos.excluir", "casos.excluir", "tarefas.ver_todas", "timesheet.ver_todos",
                                   "tarefas.reabrir"}
         | _todas_de(*_TRIBUNAIS) - {"trib_processos.excluir", "trib_processos.ver_sigilosos"}
         | {"comunicador.usar", "ia.usar", "clientes.ver", "contratos.ver"})},
    {"nome": "Financeiro", "descricao": "Faturamento, financeiro e NFS-e; cadastros só para consulta.", "cor": "#F5A623",
     "administrador": False, "sistema": False, "permissoes": sorted(
         _todas_de(*_FATURAMENTO, *_FINANCEIRO, *_NFSE) | _todas_de(*_CADASTROS, acoes=("ver", "ver_todas", "ver_todos"))
         | {"comunicador.usar", "ia.usar", "cfg_financeiro.ver", "cfg_financeiro.editar"})},
    {"nome": "Visualizador", "descricao": "Só consulta, sem alterar nada.", "cor": "#64748B", "administrador": False,
     "sistema": False, "permissoes": sorted({p for p in TODAS if p.endswith(".ver")} - _todas_de(*_CONFIG) - _todas_de(*_RH) | {"comunicador.usar"})},
]

# ------------------------------------------------------------------------------------------------- rota → permissão
LIVRE = None  # basta estar logado (listas usadas em formulários, dados públicos, a própria conta)
A = "/api"
# (métodos, regex do caminho, permissão) — a primeira regra que casa vale. "VER" vira ".ver" e "*" usa a ação por método.
_REGRAS: list[tuple[str, str, str | None]] = [
    ("POST", r"/auth/usuarios/\d+/foto$", "cfg_profissionais.editar"),
    ("DELETE", r"/auth/usuarios/\d+/foto$", "cfg_profissionais.editar"),
    ("*", r"/(auth|public|health|hub)(/|$)", LIVRE),
    ("*", r"/mcp(/|$)", LIVRE),  # conector do Claude: cada chamada volta à API com o usuário da conexão
    ("*", r"/relatorios(/|$)", LIVRE),  # cada fonte exige a permissão do seu dado (relatorios/fontes.py)
    ("GET", r"/cadastros/(cidades|cnpj)/", LIVRE),
    ("GET", r"/faturamento/(judiciario|profissionais)(/|$)", LIVRE),
    ("GET", r"/faturamento/(areas|campos|tabelas|config)$", LIVRE),
    ("GET", r"/faturamento/(listas|envolvimento)(/|$)", LIVRE),
    # modelos do PDF da NH/ND: ler é livre (o cadastro do cliente escolhe o modelo); prévia e gravação pela permissão
    ("GET", r"/faturamento/modelos-nota/\d+/previa", "cfg_faturamento.ver"),
    ("POST", r"/faturamento/modelos-nota/previa$", "cfg_faturamento.ver"),
    ("GET", r"/faturamento/modelos-nota(/|$)", LIVRE),
    ("*", r"/faturamento/modelos-nota(/|$)", "cfg_faturamento.editar"),
    ("GET", r"/financeiro/(categorias|favorecidos|config)$", LIVRE),
    ("GET", r"/config/(cargos|identidade|ia)$", LIVRE),
    ("GET", r"/crm/config$", LIVRE),  # etapas, motivos e listas do comercial (formulários)
    ("GET", r"/nfse/emissoras$", LIVRE),
    # RH: o próprio colaborador (portal "Meu RH": recibos, férias, ponto, treinamentos dele) é livre; o resto pela permissão
    ("*", r"/rh/eu(/|$)", LIVRE),
    ("POST", r"/rh/ausencias/\d+/(aprovar|recusar)$", "rh_ausencias.aprovar"),
    ("POST", r"/rh/ponto/ajustes/\d+/(aprovar|recusar)$", "rh_ponto.aprovar"),
    ("*", r"/rh/colaboradores/\d+/(pagamentos|recibos|emails)(/|$)", "rh_remuneracao.*e"),
    ("*", r"/rh/(pagamentos|recibos|modelos-recibo|modelos-email|agendamento-email)(/|$)", "rh_remuneracao.*e"),
    ("*", r"/rh/painel(/|$)", "rh_painel.ver"),
    ("*", r"/rh/(ausencias|ferias|tipos-ausencia|periodos)(/|$)", "rh_ausencias.*e"),
    ("*", r"/rh/beneficios(/|$)", "rh_beneficios.*e"),
    ("*", r"/rh/onboarding(/|$)", "rh_onboarding.*e"),
    ("*", r"/rh/ponto(/|$)", "rh_ponto.*e"),
    ("*", r"/rh/desempenho(/|$)", "rh_desempenho.*e"),
    ("*", r"/rh/recrutamento(/|$)", "rh_recrutamento.*e"),
    ("*", r"/rh/treinamentos(/|$)", "rh_treinamentos.*e"),
    ("*", r"/rh(/|$)", "rh_colaboradores.*"),
    ("*", r"/equipamentos(/|$)", "equipamentos.*"),
    ("*", r"/dashboard/", "dashboard.ver"),
    ("*", r"/comunicador(/|$)", "comunicador.usar"),
    ("*", r"/ia/", "ia.usar"),
    ("*", r"/faturamento/ia/", "ia.usar"),
    ("*", r"/faturamento/casos/(\d+/)?ia(/|$)", "ia.usar"),
    ("*", r"/faturamento/revisoes/\d+/ia", "ia.usar"),
    # comercial (CRM)
    ("*", r"/crm/(etapas|motivos)(/|$)", "crm_config.editar"),
    ("POST", r"/crm/prospects/\d+/(converter|voltar-a-prospect)$", "crm_prospects.converter"),  # voltar: + administrador
    ("GET", r"/crm/prospects/\d+/(linha-do-tempo|propostas)$", "crm_prospects.ver"),
    ("*", r"/crm/prospects", "crm_prospects.*"),
    ("*", r"/crm/(oportunidades|atividades|propostas|clientes|hoje|indicadores)(/|$)", "crm_oportunidades.*e"),
    # cadastros
    ("POST", r"/nfse/tomadores/importar$", "clientes.importar"),
    ("*", r"/nfse/tomadores", "clientes.*"),
    ("POST", r"/pessoas/\d+/mesclar$", "pessoas.editar"),  # + administrador na rota
    ("*", r"/(pessoas|advogados)(/|$)", "pessoas.*"),
    ("GET", r"/faturamento/clientes/\d+/contrato$", "casos.ver"),  # o contrato único do cliente (sem a figura do contrato)
    ("POST", r"/faturamento/clientes/\d+/contrato$", "casos.editar"),
    ("POST", r"/faturamento/contratos/importar$", "contratos.importar"),
    ("POST", r"/faturamento/contratos/\d+/casos$", "casos.editar"),
    ("*", r"/faturamento/contratos/\d+/regras", "contratos.editar"),
    ("*", r"/faturamento/regras", "contratos.*e"),
    ("*", r"/faturamento/contratos", "contratos.*"),
    ("POST", r"/faturamento/casos/importar$", "casos.importar"),
    # período de lançamento de timesheet: quem lança consulta o que está aberto; o cadastro é de Configurações › Faturamento
    ("GET", r"/faturamento/timesheet/periodo-aberto$", LIVRE),
    ("GET", r"/faturamento/timesheet/(periodos|excecoes)(/|$)", "cfg_faturamento.ver"),
    ("*", r"/faturamento/timesheet/(periodos|excecoes)(/|$)", "cfg_faturamento.editar"),
    ("GET", r"/faturamento/casos/\d+/timesheet$", "timesheet.ver"),
    ("POST", r"/faturamento/casos/\d+/timesheet$", "timesheet.lancar"),
    ("*", r"/faturamento/timesheet/\d+$", "timesheet.lancar"),
    ("*", r"/faturamento/timesheet", "timesheet.ver"),
    ("POST", r"/faturamento/casos/\d+/partes-do-tribunal$", "casos.editar"),
    # despesa do caso → Contas a pagar: a rota exige também contas_pagar.editar (e .pagar para a baixa "já paga")
    ("GET", r"/faturamento/despesas/conta-pagar/opcoes$", "contas_pagar.editar"),
    ("POST", r"/faturamento/despesas/conta-pagar$", "casos.editar"),
    ("GET", r"/faturamento/(casos|anexos|andamentos|despesas)", "casos.ver"),
    ("DELETE", r"/faturamento/casos/\d+$", "casos.excluir"),
    ("*", r"/faturamento/(casos|anexos|andamentos|despesas)", "casos.editar"),
    ("*", r"/faturamento/tarefas", "tarefas.*"),
    # tribunais
    ("*", r"/tribunais/eu(/|$)", LIVRE),  # o próprio advogado: OAB, certificado, termo, preferências
    ("GET", r"/tribunais/(tribunais|tabelas|protocolos/tipos-documento)(/|$)", LIVRE),
    ("*", r"/tribunais/(plataforma|sistemas|tabelas|planos|pesos|faixas-setup|rotina-diaria|config/plano)(/|$)", LIVRE),  # EquipeMayaCorp na rota
    ("*", r"/tribunais/(tribunais/\d+/sistemas)$", LIVRE),
    ("GET", r"/tribunais/capa$", "casos.editar"),
    ("GET", r"/tribunais/advogados/candidatos$", LIVRE),  # só nome e OAB: quem protocola escolhe o advogado
    ("GET", r"/tribunais/advogados$", "trib_processos.ver"),
    ("POST", r"/tribunais/cobranca/ajuste$", LIVRE),  # EquipeMayaCorp na rota
    ("POST", r"/tribunais/cobranca/estorno$", "cfg_tribunais.editar"),  # + administrador na rota
    ("*", r"/tribunais/cobranca", "cfg_tribunais.ver"),
    ("*", r"/tribunais/(config|notificacoes|advogados|uso-certificado)(/|$)", "cfg_tribunais.*e"),
    ("POST", r"/tribunais/protocolos/\d+/(aprovar|enviar|registrar-retorno)$", "trib_protocolos.protocolar"),
    ("POST", r"/tribunais/protocolos/\d+/ia-redigir$", "ia.usar"),
    ("*", r"/tribunais/(protocolos|retornos)(/|$)", "trib_protocolos.*e"),
    ("GET", r"/tribunais/casos/\d+/processo$", "casos.ver"),
    ("GET", r"/tribunais/varreduras", "trib_processos.ver"),
    ("*", r"/tribunais/(varreduras|processos/importar$)", "trib_processos.importar"),
    ("DELETE", r"/tribunais/processos/\d+$", "trib_processos.excluir"),
    ("*", r"/tribunais/(processos|movimentacoes|vinculos|documentos|alertas|painel|jobs)(/|$)", "trib_processos.*e"),
    # faturamento
    ("GET", r"/faturamento/itens-a-faturar$", "itens_faturar.ver"),
    ("*", r"/faturamento/faturar$", "itens_faturar.faturar"),
    ("*", r"/faturamento/emitir-nfse$", "nfse_emissao.emitir"),
    ("*", r"/faturamento/faturas/\d+/cancelar$", "faturas.cancelar"),
    ("*", r"/faturamento/faturas/\d+/cobranca$", "faturas.*e"),  # Fluxo › Alterar (propagar ao contrato: + contratos.editar)
    ("*", r"/faturamento/faturas/\d+/campos-nota$", "faturas.*e"),  # campos livres da fatura (nº de autorização...)
    ("*", r"/faturamento/clientes/\d+/campos-nota$", "clientes.*e"),  # quais campos o cliente pede na fatura/nota
    ("*", r"/faturamento/clientes/\d+/regra-retencao$", "clientes.*e"),  # sem / com retenção / gross up do cliente
    ("*", r"/faturamento/fluxo$", "faturas.ver"),
    ("POST", r"/faturamento/revisoes/\d+/aprovar$", "revisoes.aprovar"),
    ("*", r"/faturamento/revisoes", "revisoes.*e"),
    ("*", r"/faturamento/(areas|campos|tabelas|config|listas|envolvimento/|migracao-partes)", "cfg_faturamento.editar"),  # migração: + administrador na rota
    ("*", r"/nfse/faturas/(\d+/baixa|baixa-lote)$", "faturas.baixar"),
    ("POST", r"/nfse/faturas/\d+/enviar-email$", "nfse_notas.enviar_email"),  # o mesmo envio das notas
    ("POST", r"/nfse/faturas/zip$", "faturas.ver"),
    ("*", r"/nfse/faturas", "faturas.*e"),
    ("*", r"/financeiro/relatorio-faturamento", "relatorio_faturamento.ver"),
    ("GET", r"/financeiro/impostos$", "impostos.ver"),
    ("POST", r"/financeiro/impostos/(recalcular|\d+/simular)$", "impostos.ver"),
    ("*", r"/financeiro/impostos", "impostos.configurar"),
    # boletos (CNAB 240)
    ("GET", r"/boletos/(convenios|bancos)$", LIVRE),
    ("*", r"/boletos/convenios", "cfg_financeiro.editar"),
    ("*", r"/boletos", "boletos.*"),
    # financeiro
    # reembolsos: pedir, ver os seus, cancelar e anexar comprovante são de todo usuário (a rota confere se é o dono);
    # aprovar, recusar e gerar a conta: só o administrador (conferido na rota, 403 "Só administradores aprovam reembolsos.")
    ("GET", r"/reembolsos/(regras|meus)$", LIVRE),
    ("POST", r"/reembolsos/(pedidos|ler-recibo)$", LIVRE),
    ("*", r"/reembolsos/\d+/(cancelar|comprovante)$", LIVRE),
    ("POST", r"/reembolsos/(aprovar|recusar|gerar-conta)$", LIVRE),
    ("POST", r"/reembolsos/pagar$", "reembolsos.pagar"),
    ("*", r"/reembolsos(/|$)", "reembolsos.ver"),
    ("*", r"/financeiro/comissoes(/|$)", "comissoes.*e"),  # "editar" = gerar a conta a pagar
    ("GET", r"/financeiro/conciliacao(/|$)", "conciliacao.ver"),
    ("*", r"/financeiro/conciliacao(/|$)", "conciliacao.conciliar"),  # subir extrato, criar, dar baixa, desfazer
    ("*", r"/financeiro/contas-pagar/(\d+/(pagar|reabrir)|pagar-lote)$", "contas_pagar.pagar"),
    ("*", r"/financeiro/contas-pagar", "contas_pagar.*"),
    ("*", r"/financeiro/(contas|lancamentos|transferencias)", "contas_bancarias.*"),
    ("*", r"/financeiro/(categorias|subcategorias)", "categorias_fin.*e"),
    ("*", r"/financeiro/fornecedores", "fornecedores.*"),
    ("*", r"/financeiro/(fluxo-caixa|dre|previsao-caixa|projecao-despesas)", "relatorios_fin.ver"),
    ("*", r"/financeiro/config$", "cfg_financeiro.editar"),
    # NFS-e
    ("*", r"/nfse/notas/\d+/baixa$", "faturas.baixar"),
    ("POST", r"/nfse/lotes/\d+/enviar-emails$", "nfse_notas.enviar_email"),
    ("*", r"/nfse/(importacoes|lotes)(/\d+)?/emitir", "nfse_emissao.emitir"),
    ("*", r"/nfse/(importacoes|lotes)", "nfse_emissao.*e"),
    ("*", r"/nfse/notas/\d+/cancelar$", "nfse_notas.cancelar"),
    ("*", r"/nfse/notas/(\d+/)?(email|enviar|enviar-emails)", "nfse_notas.enviar_email"),
    ("*", r"/nfse/(notas|painel)", "nfse_notas.ver"),
    ("*", r"/nfse/extratos", "nfse_recebimentos.*e"),
    ("*", r"/nfse/emissoras", "cfg_emissoras.*e"),
    # configurações
    ("*", r"/config/perfis", "cfg_perfis.*e"),
    ("*", r"/config/(usuarios|cargos)", "cfg_profissionais.*e"),
    ("*", r"/config/identidade", "cfg_identidade.editar"),
    ("*", r"/config/certificados", "cfg_certificado.*e"),
    ("*", r"/config/prefeitura", "cfg_prefeitura.*e"),
    ("*", r"/config/parametros-fiscais", "cfg_parametros.*e"),
    ("*", r"/config/notificacoes", "cfg_notificacoes.*e"),
    ("*", r"/config/automacoes", "cfg_automacoes.*e"),
    ("*", r"/auditoria", "auditoria.ver"),
]
_COMPILADAS = [(m, re.compile(A + rx), p) for m, rx, p in _REGRAS]


def _acao_por_metodo(metodo: str, so_editar: bool) -> str:
    if metodo in ("GET", "HEAD", "OPTIONS"):
        return "ver"
    if metodo == "DELETE" and not so_editar:
        return "excluir"
    return "editar"


def permissao_da_rota(metodo: str, caminho: str) -> tuple[bool, str | None]:
    """(mapeada?, permissão exigida). Permissão None = livre para quem está logado."""
    for m, rx, p in _COMPILADAS:
        if (m == "*" or m == metodo) and rx.search(caminho):
            if p is None:
                return True, None
            rec, acao = p.split(".")
            if acao in ("*", "*e"):  # pela ação do método ("*e": DELETE conta como editar)
                acao = _acao_por_metodo(metodo, acao == "*e")
            return True, f"{rec}.{acao}"
    return False, None


def normalizar(permissoes: list[str]) -> list[str]:
    """Só permissões conhecidas; quem pode editar/excluir/etc. também pode ver."""
    ok = {p for p in permissoes if p in TODAS}
    ok |= {f"{p.split('.')[0]}.ver" for p in ok if f"{p.split('.')[0]}.ver" in TODAS}
    return sorted(ok)


# ------------------------------------------------------------------------------------------------- rota → recurso do plano
# Cada recurso do plano (app/controle/planos.py · RECURSOS) libera um módulo. Sem o recurso, o servidor recusa a rota com
# 403 e o código abaixo (a tela troca o erro por "Recurso não incluído no seu plano"); nas rotas públicas, 404.
# Vale só com um banco por escritório; o admin da MayaCorp e a instalação de banco único têm tudo (tenancy.recursos_de).
# A primeira regra que casa vence. "gestao" e "partes" são a base: nunca aparecem aqui. "automacoes" e "contador" ainda
# não têm rotas próprias (ficam sem bloqueio).
RECURSO_FORA_DO_PLANO = "recurso_fora_do_plano"
MSG_FORA_DO_PLANO = "Este recurso não está incluído no plano do escritório."

_REGRAS_RECURSO: list[tuple[str, str]] = [
    # Meu RH (/rh/eu): cada seção é do módulo dela; o resto (ficha, recibos, documentos) é do RH núcleo
    (r"/rh/eu/equipamentos(/|$)", "equipamentos"),
    (r"/rh/eu/(ferias|ausencias|andamentos|aprovacoes|beneficios|onboarding)(/|$)", "rh_ferias"),
    (r"/rh/eu/(ponto|equipe)(/|$)", "rh_ponto"),
    (r"/rh/eu/(desempenho|treinamentos)(/|$)", "rh_talentos"),
    (r"/rh/(ausencias|ferias|tipos-ausencia|periodos|beneficios|onboarding)(/|$)", "rh_ferias"),
    (r"/rh/ponto(/|$)", "rh_ponto"),
    (r"/rh/(desempenho|recrutamento|treinamentos)(/|$)", "rh_talentos"),
    (r"/rh(/|$)", "rh"),
    (r"/equipamentos(/|$)", "equipamentos"),
    (r"/public/termo-equipamento(/|$)", "equipamentos"),
    (r"/public/vagas(/|$)", "rh_talentos"),
    (r"/public/treinamentos(/|$)", "rh_talentos"),
    (r"/boletos(/|$)", "boletos"),
    (r"/relatorios(/|$)", "relatorios"),
    (r"/financeiro/comissoes(/|$)", "comissoes"),
    (r"/config/usuarios/(\d+/)?comissoes(/|$)", "comissoes"),  # regras de comissão na ficha do profissional
    (r"/financeiro/conciliacao(/|$)", "conciliacao"),
    (r"/mcp(/|$)", "claude"),  # conector MCP, OAuth dele e Minha conta › Claude (conexões)
    (r"/crm(/|$)", "crm"),
]
_COMPILADAS_RECURSO = [(re.compile(A + rx), r) for rx, r in _REGRAS_RECURSO]


def recurso_da_rota(caminho: str) -> str | None:
    """Recurso do plano que a rota exige (None = base, sempre liberada)."""
    for rx, recurso in _COMPILADAS_RECURSO:
        if rx.match(caminho):
            return recurso
    return None
