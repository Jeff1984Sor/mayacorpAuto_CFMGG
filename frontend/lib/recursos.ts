"use client";

import { useCallback } from "react";

import { ApiError } from "./api";
import { useAuth } from "./auth";

/**
 * Recursos do plano do escritório (backend: app/controle/planos.py · RECURSOS; mapa rota → recurso em
 * app/core/permissoes.py · recurso_da_rota). Sem o recurso, o servidor responde 403 com este código e a tela mostra
 * "Recurso não incluído no seu plano". `usuario.recursos` null = tudo liberado (banco único, admin MayaCorp ou a ficha
 * do cliente com "Liberar todos os recursos").
 */
export const RECURSO_FORA_DO_PLANO = "recurso_fora_do_plano";
/** Evento da janela disparado pelo cliente da API quando o servidor recusa por falta do recurso (detail = recurso). */
export const EVENTO_FORA_DO_PLANO = "maya:fora-do-plano";

export const ROTULO_RECURSO: Record<string, string> = {
  boletos: "Boletos",
  relatorios: "Relatórios",
  comissoes: "Comissões",
  conciliacao: "Conciliação bancária",
  claude: "Conector do Claude",
  rh: "RH",
  equipamentos: "Equipamentos",
  rh_ferias: "Férias, benefícios e onboarding",
  rh_ponto: "Ponto e jornada",
  rh_talentos: "Desempenho, recrutamento e treinamentos",
  crm: "Comercial (CRM)",
};

/** O recurso que o servidor recusou (ou null se o erro é outro). */
export function recursoForaDoPlano(e: unknown): string | null {
  if (!(e instanceof ApiError) || e.status !== 403) return null;
  const b = e.body as { codigo?: string; recurso?: string } | null;
  return b?.codigo === RECURSO_FORA_DO_PLANO ? (b.recurso ?? "") : null;
}

/** `tem("crm")`: o recurso está no plano do escritório? Sem chave = sempre. */
export function useRecursos(): (chave?: string | null) => boolean {
  const { usuario } = useAuth();
  const lista = usuario?.recursos ?? null;
  return useCallback((chave?: string | null) => !chave || lista === null || lista.includes(chave), [lista]);
}

/** O recurso está no plano do escritório? */
export function useRecurso(chave: string): boolean {
  return useRecursos()(chave);
}
