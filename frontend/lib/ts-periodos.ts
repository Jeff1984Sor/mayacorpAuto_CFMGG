/**
 * Período de lançamento de timesheet (espelho de backend/app/modules/faturamento/routes_ts_periodos.py).
 * Sem nenhum período cadastrado o lançamento é livre; com períodos, só as datas abertas hoje (período vigente ou
 * exceção do profissional). Quem decide é o servidor (`ts_periodos.exigir_aberto`): aqui é só o aviso antes.
 */

import { useQuery } from "@tanstack/react-query";

import { api } from "@/lib/api";

export interface TsPeriodoOut {
  id: number;
  data_inicial: string;
  data_final: string;
  prazo_lancamento: string | null;
  vigente_de: string;
  vigente_ate: string;
  vigente: boolean;
  criado_por: string | null;
  criado_em: string;
}
export interface TsPeriodoIn {
  data_inicial: string;
  data_final: string;
  prazo_lancamento: string | null;
}
export interface TsExcecaoOut {
  id: number;
  profissional_id: number;
  profissional_nome: string;
  data_ts_de: string;
  data_ts_ate: string;
  disponivel_de: string;
  disponivel_ate: string;
  motivo: string | null;
  ativa: boolean;
  aberta_hoje: boolean;
  criado_por: string | null;
  criado_em: string;
  cancelado_por: string | null;
  cancelado_em: string | null;
}
export interface TsExcecaoIn {
  profissional_id: number;
  data_ts_de: string;
  data_ts_ate: string;
  disponivel_de: string;
  disponivel_ate: string;
  motivo: string | null;
}
export interface TsJanela {
  de: string;
  ate: string;
  origem: "periodo" | "excecao";
}
export interface PeriodoAbertoOut {
  ligado: boolean;
  hoje: string;
  vigentes: TsPeriodoOut[];
  excecoes: TsExcecaoOut[];
  janelas: TsJanela[];
  mensagem: string;
}

export const CHAVE_TS_PERIODOS = ["fat", "ts-periodos"] as const;

/** dd/mm/aaaa a partir de aaaa-mm-dd (sem fuso). */
export const br = (iso: string) => iso.split("-").reverse().join("/");
/** "26/11 a 25/12/2026" (ano uma vez só quando é o mesmo). */
export function faixa(de: string, ate: string) {
  return de.slice(0, 4) === ate.slice(0, 4) ? `${br(de).slice(0, 5)} a ${br(ate)}` : `${br(de)} a ${br(ate)}`;
}

/** O que o profissional (padrão: quem está logado) pode lançar hoje. */
export function usePeriodoAberto(profissionalId?: number | null, enabled = true) {
  return useQuery({
    queryKey: [...CHAVE_TS_PERIODOS, "aberto", profissionalId ?? null],
    queryFn: () => api.get<PeriodoAbertoOut>("/faturamento/timesheet/periodo-aberto", profissionalId ? { profissional_id: profissionalId } : undefined),
    enabled,
    staleTime: 60_000,
  });
}

/** Mensagem igual à do servidor quando a data está fechada; null quando pode lançar (ou o recurso está desligado). */
export function dataFechada(aberto: PeriodoAbertoOut | undefined, dataIso: string): string | null {
  if (!aberto?.ligado || !dataIso) return null;
  if (aberto.janelas.some((j) => j.de <= dataIso && dataIso <= j.ate)) return null;
  const v = aberto.vigentes[0];
  return `Lançamento de horas fechado para ${br(dataIso)}: ${v ? `o período vigente é ${faixa(v.data_inicial, v.data_final)}` : "nenhum período está aberto hoje"}. Peça ao administrador para abrir o próximo período ou conceder uma exceção.`;
}
