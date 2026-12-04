/** Cobrança do contrato: vencimento da fatura, forma de pagamento, revisor e pagadores (espelha
 * `backend/app/modules/faturamento/routes_cobranca.py` e `contrato_cobranca.py`). */

import type { Decimal } from "@/lib/types";
import type { PagadorIn, PagadorOut } from "@/lib/faturamento";

export type FormaPagamento = "boleto" | "pix" | "transferencia" | "cartao" | "outro";

export const FORMAS: { v: FormaPagamento; l: string }[] = [
  { v: "boleto", l: "Boleto" },
  { v: "pix", l: "PIX" },
  { v: "transferencia", l: "Transferência / depósito" },
  { v: "cartao", l: "Cartão" },
  { v: "outro", l: "Outro" },
];
export const nomeForma = (f: string | null | undefined) => FORMAS.find((x) => x.v === f)?.l ?? null;

/** No contrato: vazio = o padrão do escritório. "padrao" e "data" só na revisão/fatura (Fluxo › Alterar). */
export type ModoVencimento = "padrao" | "emissao" | "dias" | "dia_mes" | "data";

export interface Vencimento {
  modo: ModoVencimento | null;
  dia: number | null;
  data: string | null;
}

export function textoVencimento(modo: string | null | undefined, dia: number | null | undefined, data?: string | null): string {
  if (modo === "emissao") return "Na emissão";
  if (modo === "dias") return `${dia ?? 0} dia(s) após a emissão`;
  if (modo === "dia_mes") return `Todo dia ${dia ?? ""}`;
  if (modo === "data" && data) return new Date(`${data}T12:00:00`).toLocaleDateString("pt-BR");
  return "Padrão do escritório";
}

/** Mensagem de erro do vencimento (ou null). */
export function erroVencimento(v: Vencimento): string | null {
  if (v.modo === "dias" && (v.dia == null || v.dia < 0 || v.dia > 365)) return "Informe de 0 a 365 dias após a emissão.";
  if (v.modo === "dia_mes" && (v.dia == null || v.dia < 1 || v.dia > 31)) return "Informe o dia do mês (1 a 31).";
  if (v.modo === "data" && !v.data) return "Informe a data de vencimento.";
  return null;
}

// ---------------------------------------------------------------- alteração em lote
export interface CamposLote {
  emissora_id?: number | null;
  tabela_preco_id?: number | null;
  vencimento_modo?: string | null;
  vencimento_dia?: number | null;
  forma_pagamento?: string | null;
  revisor_id?: number | null;
  data_fim?: string | null;
  ativo?: boolean;
  observacao?: string | null;
  pagadores?: PagadorIn[];
}

export interface LoteContratosOut {
  alterados: number;
  sem_mudanca: number;
  contratos: { id: number; numero: number; nome: string; mudancas: string[] }[];
  mensagem: string;
}

// ---------------------------------------------------------------- Fluxo › Alterar
export interface CobrancaContrato {
  pagadores: PagadorOut[];
  revisor_id: number | null;
  revisor_nome: string | null;
  vencimento_modo: string | null;
  vencimento_dia: number | null;
  vencimento_texto: string;
  forma_pagamento: string | null;
}

export interface CobrancaOut {
  tipo: "revisao" | "fatura";
  id: number;
  titulo: string;
  editavel: boolean;
  motivo: string | null;
  tomador_travado: boolean;
  motivo_tomador: string | null;
  pagadores: (PagadorOut & { percentual: Decimal })[];
  pagadores_proprios: boolean;
  responsavel_id: number | null;
  responsavel_nome: string | null;
  vencimento_modo: ModoVencimento | null;
  vencimento_dia: number | null;
  vencimento_data: string | null;
  vencimento_previsto: string;
  forma_pagamento: string | null;
  observacao: string | null;
  contrato_id: number | null;
  contrato_titulo: string | null;
  contrato: CobrancaContrato | null;
  cliente_id: number | null;
  cliente_nome: string | null;
  caso_id: number | null;
  caso_titulo: string | null;
  caso_revisor_id: number | null;
  pode_contrato: boolean;
  pode_caso: boolean;
}

export interface CobrancaIn {
  pagadores?: PagadorIn[];
  tomador_id?: number;
  responsavel_id?: number | null;
  vencimento_modo?: ModoVencimento | null;
  vencimento_dia?: number | null;
  vencimento_data?: string | null;
  forma_pagamento?: string | null;
  observacao?: string | null;
  aplicar_contrato?: boolean;
  aplicar_caso?: boolean;
}
