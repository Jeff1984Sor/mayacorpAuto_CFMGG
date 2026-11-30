// Tipos do RH · férias, ausências, benefícios e onboarding: espelham app/modules/rh_ausencias (routes_*.py).

export type StatusAusencia = "pendente" | "aprovada" | "recusada" | "cancelada";
export type StatusPeriodo = "em_aquisicao" | "disponivel" | "vencendo" | "vencido" | "quitado";

export interface PessoaRH {
  id: number;
  nome: string;
  email: string;
  cargo_nome: string | null;
  data_admissao: string | null;
  ativo: boolean;
  acesso_sistema: boolean;
}

export interface AndamentoOut {
  id: number;
  tipo: "pedido" | "aprovado" | "recusado" | "cancelado" | "mensagem";
  autor_id: number | null;
  autor_nome: string | null;
  texto: string | null;
  anexo_nome: string | null;
  quando: string;
}

export interface AusenciaOut {
  id: number;
  usuario_id: number;
  usuario_nome: string;
  tipo_id: number;
  tipo_nome: string;
  tipo_cor: string;
  desconta_ferias: boolean;
  data_inicio: string;
  data_fim: string;
  meio_periodo: boolean;
  dias_corridos: number;
  dias_uteis: number;
  observacao: string | null;
  status: StatusAusencia;
  solicitado_por_id: number | null;
  solicitado_por_nome: string | null;
  decidido_por_id: number | null;
  decidido_por_nome: string | null;
  decidido_em: string | null;
  motivo_decisao: string | null;
  substituto_id: number | null;
  substituto_nome: string | null;
  criado_em: string;
}

export interface AusenciaDetalhe extends AusenciaOut {
  andamentos: AndamentoOut[];
  pode_decidir: boolean;
  pode_cancelar: boolean;
}

export interface TipoAusencia {
  id: number;
  nome: string;
  codigo: string;
  cor: string;
  desconta_ferias: boolean;
  exige_anexo: boolean;
  exige_aprovacao: boolean;
  reserva_de_ferias: boolean;
  dias_por_periodo: number;
  contagem: "corridos" | "uteis";
  aprovadores_ids: number[];
  ativo: boolean;
  sistema: boolean;
  em_uso: number;
}

export type TipoParaPedir = Pick<TipoAusencia, "id" | "nome" | "cor" | "desconta_ferias" | "exige_anexo" | "exige_aprovacao" | "reserva_de_ferias">;

export interface PeriodoOut {
  id: number;
  inicio: string;
  fim: string;
  dias_direito: number;
  dias_usados: number;
  saldo: number;
  limite: string;
  status: StatusPeriodo;
  status_rotulo: string;
}

export interface FeriasPessoa {
  usuario_id: number;
  nome: string;
  data_admissao: string | null;
  saldo: number;
  disponivel_para_pedir: number;
  proximo_vencimento: string | null;
  alerta: boolean;
  vencido: boolean;
  dias_por_periodo: number;
  contagem: "corridos" | "uteis";
  periodos: PeriodoOut[];
  ausencias: AusenciaOut[];
}

export interface MinhasFerias {
  ferias: FeriasPessoa;
  tipos: TipoParaPedir[];
  aprovacoes: number;
}

export interface ResumoFerias {
  pendentes: AusenciaOut[];
  fora_hoje: AusenciaOut[];
  proximas: AusenciaOut[];
  vencendo: { usuario_id: number; nome: string; saldo: number; limite: string; status: StatusPeriodo }[];
}

export interface SaldoLinha {
  usuario_id: number;
  nome: string;
  data_admissao: string | null;
  saldo: number;
  disponivel_para_pedir: number;
  proximo_vencimento: string | null;
  em_aquisicao_fim: string | null;
  alerta: boolean;
  vencido: boolean;
  meses: number[];
  total_ano: number;
}

export interface SaldosOut {
  ano: number;
  dias_por_periodo: number;
  contagem: "corridos" | "uteis";
  linhas: SaldoLinha[];
  totais: number[];
}

export interface CalendarioOut {
  eventos: { id: number; usuario_id: number; nome: string; tipo_nome: string; cor: string; data_inicio: string; data_fim: string; status: StatusAusencia; meio_periodo: boolean }[];
  feriados: { data: string; nome: string }[];
  aniversarios: { data: string; nome: string; usuario_id: number | null }[];
}

export interface FeriadoOut {
  id: number | null;
  data: string;
  nome: string;
  proprio: boolean;
}

export interface ConfigFerias {
  aprovadores_ids: number[];
  emails_avisos: string[];
  dias_alerta_vencimento: number;
}

// ------------------------------------------------------------------ benefícios
export type Periodicidade = "mensal" | "anual" | "unico";

export interface TipoBeneficio {
  id: number;
  nome: string;
  descricao: string | null;
  periodicidade: Periodicidade;
  valor_padrao: string;
  gera_conta_pagar: boolean;
  categoria_id: number | null;
  subcategoria_id: number | null;
  ativo: boolean;
  em_uso: number;
  custo_mensal: string;
}

export interface BeneficioOut {
  id: number;
  usuario_id: number;
  usuario_nome: string;
  tipo_id: number;
  tipo_nome: string;
  periodicidade: Periodicidade;
  valor: string;
  desconto_colaborador: string;
  custo_mensal: string;
  inicio: string;
  fim: string | null;
  ativo: boolean;
  vigente: boolean;
  observacao: string | null;
  contas_abertas: number;
  contas_pagas: number;
}

export interface ResumoBeneficios {
  custo_mensal: string;
  beneficiados: number;
  concessoes: number;
  por_tipo: { tipo_id: number; nome: string; qtd: number; custo_mensal: string }[];
}

export interface CategoriaDespesa {
  id: number;
  nome: string;
  subcategorias: { id: number; nome: string }[];
}

// ------------------------------------------------------------------ onboarding
export type TipoProcesso = "onboarding" | "desligamento";
export type ResponsavelTipo = "rh" | "gestor" | "ti" | "colaborador" | "outro";

export interface ItemModelo {
  id?: number | null;
  titulo: string;
  descricao: string | null;
  responsavel_tipo: ResponsavelTipo;
  responsavel_id: number | null;
  prazo_dias: number;
  obrigatorio: boolean;
}

export interface ModeloChecklist {
  id: number;
  nome: string;
  tipo: TipoProcesso;
  cargo_id: number | null;
  cargo_nome: string | null;
  ativo: boolean;
  itens: ItemModelo[];
  em_uso: number;
}

export interface ItemChecklist {
  id: number;
  processo_id: number;
  ordem: number;
  titulo: string;
  descricao: string | null;
  responsavel_id: number | null;
  responsavel_nome: string | null;
  prazo: string;
  obrigatorio: boolean;
  status: "pendente" | "concluido" | "nao_aplica";
  concluido_por_nome: string | null;
  concluido_em: string | null;
  observacao: string | null;
  atrasado: boolean;
  colaborador_id: number | null;
  colaborador_nome: string | null;
  processo_tipo: TipoProcesso | null;
}

export interface ProcessoOut {
  id: number;
  usuario_id: number;
  usuario_nome: string;
  tipo: TipoProcesso;
  nome: string;
  data_referencia: string;
  status: "andamento" | "concluido" | "cancelado";
  progresso: number;
  pode_concluir: boolean;
  atrasados: number;
  total_itens: number;
  iniciado_por_nome: string | null;
  criado_em: string;
  concluido_em: string | null;
  itens: ItemChecklist[];
}

export const ROTULO_STATUS: Record<StatusAusencia, string> = {
  pendente: "Pendente",
  aprovada: "Aprovada",
  recusada: "Recusada",
  cancelada: "Cancelada",
};
export const TOM_STATUS: Record<StatusAusencia, "warning" | "success" | "danger" | "neutral"> = {
  pendente: "warning",
  aprovada: "success",
  recusada: "danger",
  cancelada: "neutral",
};
export const TOM_PERIODO: Record<StatusPeriodo, "info" | "success" | "warning" | "danger" | "neutral"> = {
  em_aquisicao: "info",
  disponivel: "success",
  vencendo: "warning",
  vencido: "danger",
  quitado: "neutral",
};
export const ROTULO_PERIODICIDADE: Record<Periodicidade, string> = { mensal: "Mensal", anual: "Anual", unico: "Único" };
export const ROTULO_PROCESSO: Record<TipoProcesso, string> = { onboarding: "Onboarding (admissão)", desligamento: "Desligamento" };
export const ROTULO_RESPONSAVEL: Record<ResponsavelTipo, string> = {
  rh: "RH",
  gestor: "Gestor direto",
  ti: "TI",
  colaborador: "O próprio colaborador",
  outro: "Outra pessoa",
};

/** "05/01 a 14/01/2027" ou "05/01/2027 (meio período)". */
export function periodoTexto(a: { data_inicio: string; data_fim: string; meio_periodo?: boolean }) {
  const f = (s: string, ano = true) => {
    const [y, m, d] = s.slice(0, 10).split("-");
    return ano ? `${d}/${m}/${y}` : `${d}/${m}`;
  };
  if (a.data_inicio === a.data_fim) return f(a.data_inicio) + (a.meio_periodo ? " (meio período)" : "");
  return `${f(a.data_inicio, a.data_inicio.slice(0, 4) !== a.data_fim.slice(0, 4))} a ${f(a.data_fim)}`;
}

export const unidadeDias = (contagem: "corridos" | "uteis") => (contagem === "uteis" ? "dias úteis" : "dias");
