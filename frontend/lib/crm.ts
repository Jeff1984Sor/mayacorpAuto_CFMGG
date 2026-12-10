"use client";

// Comercial (CRM): tipos que espelham backend/app/modules/crm/schemas.py e os ganchos das telas.

import { useQuery } from "@tanstack/react-query";

import { api } from "@/lib/api";
import type { Decimal } from "@/lib/types";

export interface Etapa {
  id: number;
  nome: string;
  ordem: number;
  probabilidade: number;
  cor: string | null;
  ativo: boolean;
}

export interface Motivo {
  id: number;
  nome: string;
  ordem: number;
  ativo: boolean;
}

export interface CrmConfig {
  etapas: Etapa[];
  motivos: Motivo[];
  origens: Record<string, string>;
  tipos_atividade: Record<string, string>;
  formas_cobranca: Record<string, string>;
  dias_parada: number;
}

export interface ProspectResumo {
  id: number;
  nome: string;
  tipo: "PF" | "PJ" | "EX";
  cpf_cnpj: string | null;
  email: string | null;
  telefone: string | null;
  cidade: string | null;
  uf: string | null;
  eh_prospect: boolean;
  ativo: boolean;
  origem: string | null;
  segmento: string | null;
  responsavel_id: number | null;
  responsavel_nome: string | null;
  prospect_desde: string | null;
  convertido_em: string | null;
  /** sem_oportunidade | etapa:<id> | perdido | convertido */
  estagio: string;
  oportunidade_principal_id: number | null;
  oportunidades_abertas: number;
  oportunidades_total: number;
  valor_aberto: Decimal;
  ponderado: Decimal;
  proxima_acao: string | null;
  proxima_acao_data: string | null;
  atrasada: boolean;
  dias_parado: number | null;
}

export interface Oportunidade {
  id: number;
  tomador_id: number;
  tomador_nome: string;
  eh_prospect: boolean;
  titulo: string;
  descricao: string | null;
  valor_estimado: Decimal;
  area_id: number | null;
  area_nome: string | null;
  tipo_servico: string | null;
  etapa_id: number | null;
  etapa_nome: string | null;
  etapa_cor: string | null;
  probabilidade: number;
  ponderado: Decimal;
  situacao: "aberta" | "ganha" | "perdida";
  previsao_fechamento: string | null;
  responsavel_id: number | null;
  responsavel_nome: string | null;
  origem: string | null;
  proxima_acao: string | null;
  proxima_acao_data: string | null;
  proxima_acao_feita: boolean;
  tarefa_id: number | null;
  aberta_em: string;
  entrou_etapa_em: string | null;
  ultima_movimentacao: string | null;
  dias_parada: number | null;
  fechada_em: string | null;
  valor_fechado: Decimal | null;
  motivo_perda_id: number | null;
  motivo_perda_nome: string | null;
  perda_observacao: string | null;
  contrato_id: number | null;
  caso_id: number | null;
  propostas: number;
}

export interface Atividade {
  id: number;
  tomador_id: number;
  tomador_nome: string;
  eh_prospect: boolean;
  oportunidade_id: number | null;
  oportunidade_titulo: string | null;
  tipo: string;
  assunto: string;
  descricao: string | null;
  data: string;
  hora_inicio: string | null;
  hora_fim: string | null;
  responsavel_id: number | null;
  responsavel_nome: string | null;
  feita: boolean;
  feita_em: string | null;
  resultado: string | null;
  atrasada: boolean;
}

export interface Evento {
  quando: string;
  tipo: string;
  texto: string;
  usuario_nome: string | null;
  oportunidade_id: number | null;
  oportunidade_titulo: string | null;
}

export interface Proposta {
  id: number;
  numero: number;
  oportunidade_id: number;
  titulo: string;
  escopo: string;
  forma_cobranca: string;
  valor: Decimal;
  valor_hora: Decimal | null;
  horas_estimadas: Decimal | null;
  percentual_exito: Decimal | null;
  parcelas: number | null;
  condicoes: string | null;
  validade: string | null;
  status: "rascunho" | "enviada" | "aceita" | "recusada";
  enviada_em: string | null;
  enviada_para: string | null;
  respondida_em: string | null;
  criado_em: string;
}

export interface Numeros {
  prospects_novos: number;
  convertidos: number;
  taxa_conversao_prospects: number | null;
  tempo_medio_conversao: number | null;
  oportunidades_criadas: number;
  ganhas: number;
  valor_ganho: number;
  perdidas: number;
  valor_perdido: number;
  abertas: number;
  valor_aberto: number;
  ponderado: number;
  taxa_ganho: number | null;
  ticket_medio: number | null;
  ciclo_medio: number | null;
  ciclo_mediano: number | null;
}

export interface Indicadores {
  de: string;
  ate: string;
  anterior_de: string;
  anterior_ate: string;
  atual: Numeros;
  anterior: Numeros;
  variacao: Partial<Record<keyof Numeros, number | null>>;
  formulas: Record<string, string>;
  serie: { mes: string; novos: number; convertidos: number; ganhas: number; perdidas: number; valor_ganho: number }[];
  perdas_por_motivo: { nome: string; qtd: number; valor: number }[];
  por_origem: { origem: string; nome: string; prospects: number; convertidos: number }[];
  por_etapa: { etapa_id: number; nome: string; cor: string | null; probabilidade: number; qtd: number; valor: number; ponderado: number }[];
  por_responsavel: { responsavel_id: number | null; nome: string; qtd: number; valor: number; ponderado: number }[];
  ganhas_por_area: { area_id: number | null; nome: string; qtd: number; valor: number }[];
  convertidos_lista: { id: number; nome: string; convertido_em: string; origem: string | null; responsavel: string | null }[];
  ganhas_lista: {
    id: number;
    tomador_id: number;
    titulo: string;
    cliente: string | null;
    fechada_em: string;
    valor_fechado: number;
    responsavel: string | null;
  }[];
}

export const ROTULO_SITUACAO: Record<Oportunidade["situacao"], string> = { aberta: "Aberta", ganha: "Ganha", perdida: "Perdida" };
export const TOM_SITUACAO = { aberta: "info", ganha: "success", perdida: "danger" } as const;
export const ROTULO_PROPOSTA: Record<Proposta["status"], string> = {
  rascunho: "Rascunho",
  enviada: "Enviada",
  aceita: "Aceita",
  recusada: "Recusada",
};
export const TOM_PROPOSTA = { rascunho: "neutral", enviada: "info", aceita: "success", recusada: "danger" } as const;

export function useCrmConfig() {
  return useQuery({ queryKey: ["crm", "config"], queryFn: () => api.get<CrmConfig>("/crm/config"), staleTime: 60_000 });
}

export interface Profissional {
  id: number;
  nome: string;
  ativo: boolean;
  acesso_sistema: boolean;
}

export function useProfissionais() {
  return useQuery({
    queryKey: ["faturamento", "profissionais"],
    queryFn: () => api.get<Profissional[]>("/faturamento/profissionais"),
    staleTime: 60_000,
  });
}

export interface Area {
  id: number;
  nome: string;
  ativo: boolean;
}

export function useAreas() {
  return useQuery({ queryKey: ["faturamento", "areas"], queryFn: () => api.get<Area[]>("/faturamento/areas"), staleTime: 60_000 });
}

// ---------------------------------------------------------------------------------------------- período
export type Preset = "mes" | "mes_anterior" | "trimestre" | "semestre" | "ano" | "12m" | "personalizado";
export interface Periodo {
  preset: Preset;
  de?: string;
  ate?: string;
}
export const PRESETS: { value: Preset; label: string }[] = [
  { value: "mes", label: "Este mês" },
  { value: "mes_anterior", label: "Mês anterior" },
  { value: "trimestre", label: "Trimestre" },
  { value: "semestre", label: "Semestre" },
  { value: "ano", label: "Este ano" },
  { value: "12m", label: "Últimos 12 meses" },
  { value: "personalizado", label: "Período personalizado" },
];

export function queryPeriodo(p: Periodo): Record<string, string> {
  return p.preset === "personalizado" && p.de && p.ate ? { preset: p.preset, de: p.de, ate: p.ate } : { preset: p.preset === "personalizado" ? "mes" : p.preset };
}

export function useIndicadores(p: Periodo, filtros: Record<string, string | number | undefined> = {}) {
  const q = { ...queryPeriodo(p), ...Object.fromEntries(Object.entries(filtros).filter(([, v]) => v != null && v !== "")) } as Record<
    string,
    string
  >;
  return useQuery({ queryKey: ["crm", "indicadores", q], queryFn: () => api.get<Indicadores>("/crm/indicadores", q) });
}

export const nomeMes = (m: string) => {
  const [a, mm] = m.split("-").map(Number);
  return new Date(a, mm - 1, 1).toLocaleDateString("pt-BR", { month: "short", year: "2-digit" }).replace(".", "");
};

export const hojeIso = () => {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
};
