// Tipos do RH · ponto, desempenho e recrutamento: espelham app/modules/rh_ponto (routes_ponto.py,
// desempenho/routes.py, recrutamento/routes.py).

export type TipoBatida = "entrada" | "saida_intervalo" | "volta_intervalo" | "saida";
export const TIPOS_BATIDA: TipoBatida[] = ["entrada", "saida_intervalo", "volta_intervalo", "saida"];
export const ROTULO_BATIDA: Record<TipoBatida, string> = {
  entrada: "Entrada",
  saida_intervalo: "Saída p/ intervalo",
  volta_intervalo: "Volta do intervalo",
  saida: "Saída",
};
export const DIAS_SEMANA = ["", "Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom"];
export const MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"];

/** Minutos → "HH:MM" (com sinal para o banco de horas). */
export function hhmm(min: number | null | undefined, sinal = false) {
  const m = Math.round(min ?? 0);
  const a = Math.abs(m);
  const txt = `${String(Math.floor(a / 60)).padStart(2, "0")}:${String(a % 60).padStart(2, "0")}`;
  if (sinal) return (m < 0 ? "-" : "+") + txt;
  return (m < 0 ? "-" : "") + txt;
}

export type StatusDia = "ok" | "atraso" | "falta" | "incompleto" | "folga" | "extra" | "ausente" | "sem_registro" | "futuro";
export const TOM_DIA: Record<StatusDia, "success" | "warning" | "danger" | "neutral" | "info" | "brand"> = {
  ok: "success",
  atraso: "warning",
  falta: "danger",
  incompleto: "warning",
  folga: "neutral",
  extra: "info",
  ausente: "brand",
  sem_registro: "neutral",
  futuro: "neutral",
};

export interface DiaPonto {
  data: string;
  dia_semana: string;
  entrada: string | null;
  saida_intervalo: string | null;
  volta_intervalo: string | null;
  saida: string | null;
  previsto_min: number;
  trabalhado_min: number;
  saldo_min: number;
  atraso_min: number;
  status: StatusDia;
  status_rotulo: string;
  ausencia: string | null;
  escala: string | null;
}

export interface MesPonto {
  ano: number;
  mes: number;
  competencia: string;
  dias: DiaPonto[];
  previsto_min: number;
  trabalhado_min: number;
  saldo_min: number;
  extras_min: number;
  faltas: number;
  atrasos_min: number;
  fechado: boolean;
  fechado_em: string | null;
}

export interface BatidaOut {
  id: number;
  usuario_id: number;
  data: string;
  tipo: TipoBatida;
  tipo_rotulo: string;
  hora: string;
  origem: "web" | "manual" | "ajuste";
  origem_rotulo: string;
  ip: string | null;
  observacao: string | null;
}

export interface EspelhoOut extends MesPonto {
  usuario_id: number;
  nome: string;
  banco_min: number;
  batidas: BatidaOut[];
}

export interface EscalaOut {
  id: number;
  nome: string;
  entrada: string;
  saida: string;
  intervalo_minutos: number;
  dias_semana: number[];
  tolerancia_minutos: number;
  ativa: boolean;
  minutos_dia: number;
  minutos_semana: number;
  colaboradores: number;
}

export interface VinculoOut {
  id: number;
  usuario_id: number;
  usuario: string;
  escala_id: number;
  escala: string;
  vigente_desde: string;
  vigente: boolean;
}

export interface AjusteOut {
  id: number;
  usuario_id: number;
  usuario: string;
  data: string;
  registros: { tipo: TipoBatida; hora: string }[];
  atuais: Record<TipoBatida, string | null>;
  justificativa: string;
  status: "pendente" | "aprovado" | "recusado";
  decidido_por: string | null;
  decidido_em: string | null;
  motivo_decisao: string | null;
  criado_em: string;
}

export interface FechamentoOut {
  id: number;
  usuario_id: number;
  usuario: string;
  competencia: string;
  previsto_min: number;
  trabalhado_min: number;
  saldo_min: number;
  extras_min: number;
  atrasos_min: number;
  faltas: number;
  fechado_por: string | null;
  criado_em: string;
}

export interface LinhaHoje extends DiaPonto {
  usuario_id: number;
  nome: string;
  cargo: string | null;
  banco_min: number;
}

export interface PainelHoje {
  data: string;
  linhas: LinhaHoje[];
  bateram: number;
  atrasados: number;
  sem_registro: number;
  ajustes_pendentes: number;
}

export interface MeuPontoOut {
  hoje: DiaPonto;
  proximo: TipoBatida | null;
  proximo_rotulo: string | null;
  escala: string | null;
  banco_min: number;
  mes: MesPonto;
  ajustes: AjusteOut[];
}

// ---------------------------------------------------------------- desempenho
export type StatusAvaliacao = "pendente_auto" | "pendente_gestor" | "concluida";
export const TOM_AVALIACAO: Record<StatusAvaliacao, "warning" | "info" | "success"> = {
  pendente_auto: "warning",
  pendente_gestor: "info",
  concluida: "success",
};

export interface CompetenciaOut {
  id: number;
  nome: string;
  descricao: string | null;
  ativo: boolean;
}

export interface CicloOut {
  id: number;
  nome: string;
  inicio: string;
  fim: string;
  prazo_auto: string;
  prazo_gestor: string;
  status: "rascunho" | "aberto" | "encerrado";
  competencia_ids: number[];
  incluir_metas: boolean;
  total: number;
  autoavaliadas: number;
  concluidas: number;
  media: string | number | null;
}

export interface AvaliacaoResumo {
  id: number;
  ciclo_id: number;
  ciclo: string;
  ciclo_status: CicloOut["status"];
  prazo_auto: string;
  prazo_gestor: string;
  avaliado_id: number;
  avaliado: string | null;
  avaliador_id: number | null;
  avaliador: string | null;
  status: StatusAvaliacao;
  status_rotulo: string;
  nota_final: string | number | null;
  travada: boolean;
  autoavaliada_em: string | null;
  concluida_em: string | null;
}

export interface NotaOut {
  id: number;
  competencia_id: number;
  competencia: string;
  descricao: string | null;
  nota_auto: number | null;
  comentario_auto: string | null;
  nota_gestor: number | null;
  comentario_gestor: string | null;
}

export interface MetaOut {
  id: number;
  usuario_id: number;
  usuario: string | null;
  ciclo_id: number | null;
  titulo: string;
  descricao: string | null;
  prazo: string | null;
  peso: number;
  progresso: number;
  status: "andamento" | "concluida" | "cancelada";
  avaliacao_gestor: string | null;
}

export interface AvaliacaoOut extends AvaliacaoResumo {
  notas: NotaOut[];
  comentario_avaliado: string | null;
  comentario_gestor: string | null;
  pontos_fortes: string | null;
  pontos_melhoria: string | null;
  plano_desenvolvimento: string | null;
  metas: MetaOut[];
  escala: Record<string, string>;
}

export interface FeedbackOut {
  id: number;
  de_id: number;
  de: string | null;
  para_id: number;
  para: string | null;
  data: string;
  tipo: "reconhecimento" | "construtivo";
  texto: string;
  visivel: boolean;
}

export interface MeuDesempenho {
  aberta: AvaliacaoOut | null;
  historico: AvaliacaoResumo[];
  a_avaliar: AvaliacaoResumo[];
  metas: MetaOut[];
  equipe: { id: number; nome: string }[];
  metas_equipe: MetaOut[];
  feedbacks_recebidos: FeedbackOut[];
  feedbacks_dados: FeedbackOut[];
}

export const PESO_META: Record<number, string> = { 1: "Normal", 2: "Importante", 3: "Crítica" };

// ---------------------------------------------------------------- recrutamento
export type StatusVaga = "rascunho" | "aberta" | "pausada" | "encerrada";
export type StatusCandidatura = "em_processo" | "aprovado" | "reprovado" | "desistiu";
export const TOM_VAGA: Record<StatusVaga, "neutral" | "success" | "warning" | "info"> = {
  rascunho: "neutral",
  aberta: "success",
  pausada: "warning",
  encerrada: "info",
};

export interface VagaOut {
  id: number;
  titulo: string;
  cargo_id: number | null;
  cargo: string | null;
  departamento: string | null;
  descricao: string;
  requisitos: string | null;
  tipo_contrato: string;
  modalidade: string;
  cidade: string | null;
  salario_min: string | number | null;
  salario_max: string | number | null;
  exibir_salario: boolean;
  quantidade: number;
  gestor_id: number | null;
  gestor: string | null;
  status: StatusVaga;
  publica: boolean;
  aberta_em: string | null;
  encerrada_em: string | null;
  dias_aberta: number;
  em_processo: number;
  total_candidaturas: number;
  contratados: number;
  etapas: { id: number; nome: string; ordem: number }[];
}

export interface OpcoesRecrutamento {
  modalidades: Record<string, string>;
  tipos_contrato: Record<string, string>;
  origens: Record<string, string>;
  status_vaga: Record<StatusVaga, string>;
  status_candidatura: Record<StatusCandidatura, string>;
  tipos_entrevista: Record<string, string>;
}

export interface CandidaturaResumo {
  id: number;
  vaga_id: number;
  candidato_id: number;
  nome: string;
  email: string;
  telefone: string | null;
  cidade: string | null;
  oab: string | null;
  origem: string;
  etapa_id: number | null;
  etapa: string | null;
  status: StatusCandidatura;
  status_rotulo: string;
  avaliacao_interna: number | null;
  criado_em: string;
  atualizado_em: string;
  tem_curriculo: boolean;
}

export interface CandidatoOut {
  id: number;
  nome: string;
  email: string;
  telefone: string | null;
  cidade: string | null;
  linkedin: string | null;
  oab: string | null;
  origem: string;
  consentimento_lgpd: boolean;
  observacoes: string | null;
  tem_curriculo: boolean;
  curriculo_nome: string | null;
  criado_em: string;
  candidaturas: { id: number; vaga_id: number; vaga: string; status: StatusCandidatura; status_rotulo: string }[];
}

export interface CandidaturaOut extends CandidaturaResumo {
  vaga: string;
  vaga_status: StatusVaga;
  etapas: { id: number; nome: string }[];
  observacoes: string | null;
  responsavel_id: number | null;
  responsavel: string | null;
  contratado_em: string | null;
  candidato: CandidatoOut;
  entrevistas: {
    id: number;
    data_hora: string;
    tipo: string;
    tipo_rotulo: string;
    entrevistador_id: number | null;
    entrevistador: string | null;
    local_ou_link: string | null;
    feedback: string | null;
    nota: number | null;
    realizada: boolean;
  }[];
  historico: { id: number; quando: string; quem: string; de_etapa: string | null; para_etapa: string | null; comentario: string | null }[];
  novo_colaborador?: Record<string, string | number | null>;
}

export interface FunilOut {
  vaga: VagaOut;
  colunas: { etapa: { id: number; nome: string; ordem: number }; candidaturas: CandidaturaResumo[] }[];
  sem_etapa: CandidaturaResumo[];
  fora: CandidaturaResumo[];
}

export interface ResumoRecrutamento {
  abertas: number;
  no_funil: number;
  tempo_medio_dias: number | null;
  entrevistas: { id: number; candidatura_id: number; data_hora: string; tipo: string; candidato: string; vaga: string; entrevistador: string | null; local_ou_link: string | null }[];
}

export interface VagaPublica {
  id: number;
  titulo: string;
  cargo: string | null;
  departamento: string | null;
  descricao: string;
  requisitos: string | null;
  tipo_contrato: string;
  modalidade: string;
  cidade: string | null;
  salario_min: string | number | null;
  salario_max: string | number | null;
  aberta_em: string | null;
}

/** Lista simples de colaboradores para selects (o "Meu RH" usa /rh/eu/desempenho/colegas). */
export interface PessoaSimples {
  id: number;
  nome: string;
}

export function mesAnterior(ano: number, mes: number) {
  return mes === 1 ? { ano: ano - 1, mes: 12 } : { ano, mes: mes - 1 };
}
export function mesSeguinte(ano: number, mes: number) {
  return mes === 12 ? { ano: ano + 1, mes: 1 } : { ano, mes: mes + 1 };
}
