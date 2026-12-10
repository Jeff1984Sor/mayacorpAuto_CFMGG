/** Pedidos de reembolso (backend: app/modules/faturamento/reembolsos.py e routes_reembolsos.py). */
import type { DespesaContaOut, TipoDespesa } from "@/lib/faturamento";
import type { Decimal } from "@/lib/types";

export type SituacaoReembolso = "pendente" | "aprovado" | "pago" | "recusado" | "cancelado";

export const ROTULO_REEMBOLSO: Record<SituacaoReembolso, string> = {
  pendente: "Pendente",
  aprovado: "Aprovado · a pagar",
  pago: "Pago",
  recusado: "Recusado",
  cancelado: "Cancelado",
};

export const TOM_REEMBOLSO: Record<SituacaoReembolso, "warning" | "info" | "success" | "danger" | "neutral"> = {
  pendente: "warning",
  aprovado: "info",
  pago: "success",
  recusado: "danger",
  cancelado: "neutral",
};

export interface ReembolsoOut {
  id: number;
  data: string;
  tipo: TipoDespesa;
  descricao: string;
  valor: Decimal;
  caso_id: number;
  caso_numero: number;
  caso_titulo: string;
  cliente: string | null;
  usuario_id: number | null;
  usuario_nome: string | null;
  situacao: SituacaoReembolso;
  motivo: string | null;
  decidido_por: string | null;
  decidido_em: string | null;
  tem_comprovante: boolean;
  faturado: boolean;
  fatura_codigo: string | null;
  conta_pagar: DespesaContaOut | null;
  /** categoria do Financeiro da conta do reembolso (vazia = "Reembolso de despesas") */
  categoria_id: number | null;
  subcategoria_id: number | null;
  /** "Categoria › Subcategoria" */
  categoria_nome: string | null;
  /** pendente e o usuário é administrador (só administradores aprovam) */
  pode_aprovar: boolean;
  /** alerta: passa do limite por pedido */
  acima_limite: boolean;
}

export interface ResumoReembolso {
  valor: Decimal;
  qtd: number;
}

export interface ReembolsosOut {
  itens: ReembolsoOut[];
  pendente: ResumoReembolso;
  a_pagar: ResumoReembolso;
  pago_mes: ResumoReembolso;
  por_colaborador: { usuario_id: number | null; nome: string; qtd: number; total: Decimal; pendente: Decimal; a_pagar: Decimal; pago: Decimal }[];
}

export interface LoteReembolsoOut {
  mensagem: string;
  feitos: number[];
  contas: number[];
  falhas: string[];
}

export interface CategoriaReembolso {
  id: number;
  nome: string;
  subcategorias: { id: number; nome: string }[];
}

export interface RegrasReembolso {
  exige_comprovante: boolean;
  /** false = sem aprovador: o pedido é aprovado sozinho */
  exige_aprovacao: boolean;
  limite: Decimal | null;
  /** categorias de despesa do Financeiro que o pedido pode usar */
  categorias: CategoriaReembolso[];
  /** "Reembolso de despesas" (a usada quando o pedido não escolhe) */
  categoria_padrao_id: number;
}
