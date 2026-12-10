import {
  ArrowLeftRight,
  Barcode,
  BadgeDollarSign,
  BadgePercent,
  BarChart3,
  Briefcase,
  Clock,
  ListTodo,
  Calculator,
  CalendarClock,
  ChartLine,
  Download,
  FilePlus2,
  FolderTree,
  GitCompareArrows,
  ListOrdered,
  PiggyBank,
  Plus,
  TrendingDown,
  Wallet,
  FileSearch,
  FileSignature,
  KanbanSquare,
  ListChecks,
  Building2,
  FileCheck2,
  FileText,
  FileUp,
  Fingerprint,
  Gauge,
  HandCoins,
  Inbox,
  Home,
  Handshake,
  Sun,
  KeyRound,
  Landmark,
  Layers,
  LayoutDashboard,
  Mail,
  MessagesSquare,
  Palette,
  Percent,
  ReceiptText,
  ScrollText,
  Sparkles,
  Truck,
  Users,
  UsersRound,
  Contact,
  ShieldCheck,
  Workflow,
  Scale,
  Gavel,
  ScanSearch,
  Stamp,
  BadgeCheck,
  ChartPie,
  GraduationCap,
  Gift,
  IdCard,
  Laptop,
  Network,
  Plane,
  Rocket,
  Target,
  Timer,
  UserPlus,
  type LucideIcon,
} from "lucide-react";

export interface NavItem {
  label: string;
  href: string;
  icone: LucideIcon;
  /** Permissão do perfil de acesso exigida ("recurso.acao"); sem ela, basta estar logado. */
  permissao?: string;
  emBreve?: boolean;
  /** Contador ao vivo exibido no item (ex.: mensagens não lidas). */
  badge?: "comunicador" | "revisoes" | "tarefas";
  atalho?: string;
  /** Só para a equipe MayaCorp (ex.: chave da IA). */
  equipe?: boolean;
  /** Só no admin MayaCorp (clientes, planos, contratos). */
  painel?: boolean;
  /** Robô feito sob medida: só aparece para o escritório que tem o robô liberado (Clientes › Ficha no admin). */
  robo?: string;
  /** Recurso do plano do escritório (lib/recursos.ts): sem ele o item some e a página mostra "não incluído no plano". */
  recurso?: string;
  /** Some no admin MayaCorp: item de advocacia, ou o equivalente fica no grupo MayaCorp (um menu só). */
  foraDoPainel?: boolean;
  exato?: boolean;
}

export interface NavGrupo {
  titulo: string;
  itens: NavItem[];
}

export const NAV: NavGrupo[] = [
  {
    titulo: "MayaCorp",
    itens: [
      { label: "Clientes", href: "/admin/clientes", icone: Building2, painel: true },
      { label: "Solicitações", href: "/admin/solicitacoes", icone: Inbox, painel: true },
      { label: "Contratos", href: "/admin/contratos", icone: ScrollText, painel: true },
      { label: "Cobranças", href: "/admin/cobrancas", icone: HandCoins, painel: true },
      { label: "Planos e indicação", href: "/admin/planos", icone: BadgeDollarSign, painel: true },
    ],
  },
  {
    titulo: "Geral",
    itens: [
      { label: "Início", href: "/", icone: Home, exato: true },
      { label: "Meus reembolsos", href: "/reembolsos", icone: HandCoins, foraDoPainel: true },
      { label: "Comunicador", href: "/comunicador", icone: MessagesSquare, permissao: "comunicador.usar", atalho: "G M", badge: "comunicador" },
      { label: "Relatórios", href: "/relatorios", icone: ChartPie, foraDoPainel: true, recurso: "relatorios" },
    ],
  },
  {
    // CRM: vale para os escritórios e para o admin da MayaCorp (prospects da própria MayaCorp)
    titulo: "Comercial",
    itens: [
      { label: "Hoje", href: "/comercial", icone: Sun, permissao: "crm_oportunidades.ver", exato: true, recurso: "crm" },
      { label: "Prospects", href: "/comercial/prospects", icone: Target, permissao: "crm_prospects.ver", recurso: "crm" },
      { label: "Funil", href: "/comercial/funil", icone: KanbanSquare, permissao: "crm_oportunidades.ver", recurso: "crm" },
      { label: "Dashboard comercial", href: "/comercial/dashboard", icone: Handshake, permissao: "crm_oportunidades.ver", recurso: "crm" },
    ],
  },
  {
    titulo: "Cadastros",
    itens: [
      { label: "Clientes", href: "/cadastros/clientes", icone: UsersRound, permissao: "clientes.ver", atalho: "G C", foraDoPainel: true },
      { label: "Pessoas", href: "/cadastros/pessoas", icone: Contact, permissao: "pessoas.ver", foraDoPainel: true },
      { label: "Contratos", href: "/faturamento/contratos", icone: FileSignature, permissao: "contratos.ver", foraDoPainel: true },
      { label: "Casos", href: "/faturamento/casos", icone: Briefcase, permissao: "casos.ver", foraDoPainel: true },
      { label: "Tarefas", href: "/faturamento/tarefas", icone: ListTodo, permissao: "tarefas.ver", badge: "tarefas", foraDoPainel: true },
      { label: "Timesheet", href: "/faturamento/timesheet", icone: Clock, permissao: "timesheet.ver", foraDoPainel: true },
    ],
  },
  {
    titulo: "Faturamento",
    itens: [
      { label: "Dashboard", href: "/dashboard", icone: LayoutDashboard, permissao: "dashboard.ver", atalho: "G D" },
      { label: "Itens a faturar", href: "/faturamento/itens", icone: ListChecks, permissao: "itens_faturar.ver", atalho: "G I" },
      { label: "Revisões", href: "/faturamento/revisoes", icone: FileSearch, permissao: "revisoes.ver", badge: "revisoes" },
      { label: "Fluxo de Faturamento", href: "/faturamento/fluxo", icone: KanbanSquare, permissao: "faturas.ver" },
      { label: "Faturas", href: "/nfse/faturas", icone: ReceiptText, permissao: "faturas.ver", atalho: "G F" },
      { label: "Boletos", href: "/boletos", icone: Barcode, permissao: "boletos.ver", recurso: "boletos" },
      { label: "Relatório de Faturamento", href: "/faturamento/relatorio", icone: BarChart3, permissao: "relatorio_faturamento.ver" },
      { label: "Projeção de Impostos", href: "/faturamento/impostos", icone: Calculator, permissao: "impostos.ver" },
    ],
  },
  {
    titulo: "Conta Bancária",
    itens: [
      { label: "Contas", href: "/financeiro/contas", icone: Wallet, permissao: "contas_bancarias.ver" },
      { label: "Nova conta", href: "/financeiro/nova-conta", icone: Plus, permissao: "contas_bancarias.editar" },
      { label: "Conciliação", href: "/financeiro/conciliacao", icone: GitCompareArrows, permissao: "conciliacao.ver", recurso: "conciliacao" },
      { label: "Previsão de Caixa", href: "/financeiro/previsao-caixa", icone: ChartLine, permissao: "relatorios_fin.ver" },
      { label: "Fluxo de Caixa", href: "/financeiro/fluxo-caixa", icone: ArrowLeftRight, permissao: "relatorios_fin.ver" },
      { label: "DRE", href: "/financeiro/dre", icone: ListOrdered, permissao: "relatorios_fin.ver" },
      { label: "Projeção de Despesas", href: "/financeiro/projecao-despesas", icone: TrendingDown, permissao: "relatorios_fin.ver" },
    ],
  },
  {
    titulo: "Contas a Pagar",
    itens: [
      { label: "Lançamentos", href: "/financeiro/pagar", icone: CalendarClock, permissao: "contas_pagar.ver", exato: true },
      { label: "Nova conta", href: "/financeiro/pagar/nova", icone: FilePlus2, permissao: "contas_pagar.editar" },
      { label: "Categorias e Subcategorias", href: "/financeiro/categorias", icone: FolderTree, permissao: "categorias_fin.ver" },
      { label: "Fornecedores", href: "/financeiro/fornecedores", icone: Truck, permissao: "fornecedores.ver" },
      { label: "Comissões", href: "/financeiro/comissoes", icone: BadgePercent, permissao: "comissoes.ver", recurso: "comissoes" },
      { label: "Reembolsos", href: "/financeiro/reembolsos", icone: HandCoins, permissao: "reembolsos.ver" },
      { label: "Baixar modelo (.xlsx)", href: "/financeiro/pagar/modelo", icone: Download, permissao: "contas_pagar.editar" },
    ],
  },
  {
    titulo: "RH",
    itens: [
      { label: "Painel de RH", href: "/rh", icone: LayoutDashboard, permissao: "rh_painel.ver", exato: true, foraDoPainel: true, recurso: "rh" },
      { label: "Colaboradores", href: "/rh/colaboradores", icone: UsersRound, permissao: "rh_colaboradores.ver", foraDoPainel: true, recurso: "rh" },
      { label: "Organograma", href: "/rh/organograma", icone: Network, permissao: "rh_colaboradores.ver", foraDoPainel: true, recurso: "rh" },
      { label: "Férias e ausências", href: "/rh/ferias", icone: Plane, permissao: "rh_ausencias.ver", foraDoPainel: true, recurso: "rh_ferias" },
      { label: "Ponto", href: "/rh/ponto", icone: Timer, permissao: "rh_ponto.ver", foraDoPainel: true, recurso: "rh_ponto" },
      { label: "Benefícios", href: "/rh/beneficios", icone: Gift, permissao: "rh_beneficios.ver", foraDoPainel: true, recurso: "rh_ferias" },
      { label: "Onboarding", href: "/rh/onboarding", icone: Rocket, permissao: "rh_onboarding.ver", foraDoPainel: true, recurso: "rh_ferias" },
      { label: "Desempenho", href: "/rh/desempenho", icone: Target, permissao: "rh_desempenho.ver", foraDoPainel: true, recurso: "rh_talentos" },
      { label: "Recrutamento", href: "/rh/recrutamento", icone: UserPlus, permissao: "rh_recrutamento.ver", foraDoPainel: true, recurso: "rh_talentos" },
      { label: "Treinamentos", href: "/rh/treinamentos", icone: GraduationCap, permissao: "rh_treinamentos.ver", foraDoPainel: true, recurso: "rh_talentos" },
      { label: "Equipamentos", href: "/rh/equipamentos", icone: Laptop, permissao: "equipamentos.ver", foraDoPainel: true, recurso: "equipamentos" },
      { label: "Configurações do RH", href: "/rh/configuracoes", icone: Contact, permissao: "rh_remuneracao.editar", foraDoPainel: true, recurso: "rh" },
      { label: "Meu RH", href: "/meu-rh", icone: IdCard, foraDoPainel: true, recurso: "rh" },
    ],
  },
  {
    titulo: "NFS-e · RPA 01",
    itens: [
      { label: "Painel", href: "/nfse", icone: Gauge, permissao: "nfse_notas.ver", exato: true, atalho: "G P", robo: "nfse_lote" },
      { label: "Nova emissão em lote", href: "/nfse/nova-emissao", icone: FileUp, permissao: "nfse_emissao.emitir", atalho: "N", robo: "nfse_lote" },
      { label: "Lotes", href: "/nfse/lotes", icone: Layers, permissao: "nfse_emissao.ver", atalho: "G L", robo: "nfse_lote" },
      { label: "Notas emitidas", href: "/nfse/notas", icone: FileCheck2, permissao: "nfse_notas.ver", atalho: "G N", robo: "nfse_lote" },
      { label: "Recebimentos", href: "/nfse/recebimentos", icone: HandCoins, permissao: "nfse_recebimentos.ver", atalho: "G R", robo: "nfse_lote" },
    ],
  },
  {
    titulo: "Tribunais",
    itens: [
      { label: "Painel", href: "/tribunais", icone: Scale, permissao: "trib_processos.ver", exato: true, atalho: "G T", foraDoPainel: true },
      { label: "Processos", href: "/tribunais/processos", icone: Gavel, permissao: "trib_processos.ver", foraDoPainel: true },
      { label: "Buscar pela OAB", href: "/tribunais/varredura", icone: ScanSearch, permissao: "trib_processos.importar", foraDoPainel: true },
      { label: "Protocolos", href: "/tribunais/protocolos", icone: Stamp, permissao: "trib_protocolos.ver", foraDoPainel: true },
      { label: "Meu certificado e OAB", href: "/tribunais/meu-certificado", icone: BadgeCheck, foraDoPainel: true },
    ],
  },
  {
    titulo: "Próximos robôs",
    itens: [{ label: "Porto Seguro", href: "#", icone: Truck, emBreve: true, foraDoPainel: true, robo: "porto_seguro" }],
  },
  {
    titulo: "Configurações",
    itens: [
      { label: "Identidade", href: "/configuracoes/identidade", icone: Palette, permissao: "cfg_identidade.ver" },
      { label: "Empresas emissoras", href: "/cadastros/emissoras", icone: Building2, permissao: "cfg_emissoras.ver" },
      { label: "Certificado digital", href: "/configuracoes/certificado", icone: KeyRound, permissao: "cfg_certificado.ver" },
      { label: "Profissionais", href: "/configuracoes/usuarios", icone: Users, permissao: "cfg_profissionais.ver" },
      { label: "Perfis de acesso", href: "/configuracoes/perfis", icone: ShieldCheck, permissao: "cfg_perfis.ver" },
      { label: "Inteligência Artificial", href: "/configuracoes/ia", icone: Sparkles, equipe: true },
      { label: "Automações", href: "/configuracoes/automacoes", icone: Workflow, permissao: "cfg_automacoes.ver" },
      { label: "Prefeitura", href: "/configuracoes/prefeitura", icone: Landmark, permissao: "cfg_prefeitura.ver" },
      { label: "Faturamento", href: "/configuracoes/faturamento", icone: BadgeDollarSign, permissao: "cfg_faturamento.ver" },
      { label: "Modelo de Notas", href: "/configuracoes/modelos-nota", icone: FileText, permissao: "cfg_faturamento.ver" },
      { label: "Financeiro", href: "/configuracoes/financeiro", icone: PiggyBank, permissao: "cfg_financeiro.ver" },
      { label: "Parâmetros fiscais", href: "/configuracoes/parametros-fiscais", icone: Percent, permissao: "cfg_parametros.ver" },
      { label: "Notificações e e-mail", href: "/configuracoes/notificacoes", icone: Mail, permissao: "cfg_notificacoes.ver" },
      { label: "Tribunais", href: "/configuracoes/tribunais", icone: Scale, permissao: "cfg_tribunais.ver" },
      { label: "Comercial", href: "/configuracoes/comercial", icone: Handshake, permissao: "crm_config.ver", recurso: "crm" },
      { label: "Auditoria", href: "/auditoria", icone: ScrollText, permissao: "auditoria.ver" },
    ],
  },
];

export const ICONE_AUTOMACAO: Record<string, LucideIcon> = {
  nfse: FileCheck2,
  porto: Truck,
  tribunais: Scale,
  fingerprint: Fingerprint,
};

export function navPara(
  pode: ((permissao: string) => boolean) | undefined,
  equipeMayaCorp = false,
  painelMayaCorp = false,
  robos: string[] | null = null,
  /** Configurações › Faturamento: sem a figura do contrato, o item some do menu. */
  usaContrato = true,
  /** Recursos do plano do escritório (null = todos). */
  recursos: string[] | null = null,
): NavGrupo[] {
  if (!pode) return [];
  return NAV.map((g) => ({
    ...g,
    itens: g.itens.filter(
      (i) => (!i.permissao || pode(i.permissao)) && (!i.equipe || equipeMayaCorp) && (!i.painel || painelMayaCorp) && !(i.foraDoPainel && painelMayaCorp) &&
        (!i.robo || robos === null || robos.includes(i.robo)) && (!i.recurso || recursos === null || recursos.includes(i.recurso)) && (usaContrato || i.href !== "/faturamento/contratos"),
    ),
  })).filter((g) => g.itens.length > 0);
}

/** Item do menu que cobre o endereço (o mais específico), para o bloqueio de página. */
export function itemDaRota(pathname: string): NavItem | undefined {
  let melhor: NavItem | undefined;
  for (const g of NAV)
    for (const i of g.itens)
      if (i.href !== "#" && i.href !== "/" && (pathname === i.href || pathname.startsWith(`${i.href}/`)))
        if (!melhor || i.href.length > melhor.href.length) melhor = i;
  return melhor;
}

export function ativo(pathname: string, item: NavItem) {
  if (item.href === "#") return false;
  return item.exato ? pathname === item.href : pathname === item.href || pathname.startsWith(`${item.href}/`);
}
