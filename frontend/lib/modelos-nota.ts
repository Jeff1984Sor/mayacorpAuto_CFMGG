"use client";

/**
 * Modelos de nota (Configurações › Modelo de Notas): o desenho do PDF da NH (honorários) e da ND (despesas).
 * Backend: app/modules/faturamento/modelos_nota.py + routes_modelos_nota.py; quem desenha é rpa_nfse/fatura.py.
 */

import { useQuery } from "@tanstack/react-query";

import { api } from "./api";
import { useTemToken } from "./auth";

export type TipoModeloNota = "honorarios" | "despesas";
export type Agrupamento = "nenhum" | "contrato_caso" | "contrato_caso_profissional";

export interface InstrucaoNota {
  titulo: string;
  texto: string;
}

export interface ModeloNotaIn {
  nome: string;
  tipo: TipoModeloNota;
  ativo: boolean;
  idioma: "pt" | "en";
  titulo: string;
  subtitulo: string | null;
  observacao: string | null;
  texto_final: string | null;
  instrucoes_pagamento: string | null;
  instrucoes: InstrucaoNota[];
  mostrar_instrucoes: boolean;
  rodape: string | null;
  cor_destaque: string | null;
  mostrar_logo: boolean;
  mostrar_emitente: boolean;
  mostrar_endereco_cliente: boolean;
  mostrar_contrato: boolean;
  mostrar_casos: boolean;
  mostrar_rps: boolean;
  mostrar_campos_cliente: boolean;
  mostrar_total_horas: boolean;
  mostrar_tributos: boolean;
  mostrar_pagamento: boolean;
  mostrar_pix: boolean;
  itens_modo: "detalhado" | "total";
  agrupamento: Agrupamento;
  col_data: boolean;
  col_integrante: boolean;
  col_categoria: boolean;
  col_valor_hora: boolean;
  col_horas: boolean;
  col_valor: boolean;
  col_descricao: boolean;
}

export interface ModeloNotaOut extends Omit<ModeloNotaIn, "instrucoes"> {
  id: number;
  sistema: boolean;
  padrao: boolean;
  instrucoes: InstrucaoNota[] | null;
  /** quantos clientes escolheram este modelo */
  clientes: number;
}

export const SIGLA_TIPO: Record<TipoModeloNota, string> = { honorarios: "NH", despesas: "ND" };
export const NOME_TIPO: Record<TipoModeloNota, string> = { honorarios: "Nota de Honorários", despesas: "Nota de Despesas" };

export const CHAVE_MODELOS_NOTA = ["fat", "modelos-nota"];

export function useModelosNota() {
  const temToken = useTemToken();
  return useQuery({
    queryKey: CHAVE_MODELOS_NOTA,
    queryFn: () => api.get<ModeloNotaOut[]>("/faturamento/modelos-nota"),
    staleTime: 60_000,
    enabled: temToken,
  });
}

export type Coluna = "col_data" | "col_integrante" | "col_categoria" | "col_valor_hora" | "col_horas" | "col_valor" | "col_descricao";

export const COLUNAS: { campo: Coluna; rotulo: string }[] = [
  { campo: "col_data", rotulo: "Data" },
  { campo: "col_integrante", rotulo: "Profissional" },
  { campo: "col_categoria", rotulo: "Categoria" },
  { campo: "col_valor_hora", rotulo: "Valor/hora" },
  { campo: "col_horas", rotulo: "Horas" },
  { campo: "col_valor", rotulo: "Valor" },
  { campo: "col_descricao", rotulo: "Descrição do lançamento" },
];

export const AGRUPAMENTOS: { valor: Agrupamento; rotulo: string }[] = [
  { valor: "nenhum", rotulo: "Sem agrupamento (lista corrida)" },
  { valor: "contrato_caso", rotulo: "Contrato › Caso › Data" },
  { valor: "contrato_caso_profissional", rotulo: "Contrato › Caso › Profissional › Data" },
];

type Layout = Pick<ModeloNotaIn, "agrupamento" | Coluna>;

const TODAS: Record<Coluna, boolean> = {
  col_data: true, col_integrante: true, col_categoria: true, col_valor_hora: true, col_horas: true, col_valor: true, col_descricao: true,
};

/** Layouts prontos (os do sistema anterior): escolher um preenche agrupamento e colunas; depois dá para ajustar. */
export const LAYOUTS_PRONTOS: { id: string; layout: Layout }[] = [
  { id: "padrao", layout: { agrupamento: "nenhum", ...TODAS } },
  { id: "cc-tudo", layout: { agrupamento: "contrato_caso", ...TODAS } },
  { id: "cc-horas", layout: { agrupamento: "contrato_caso", ...TODAS, col_valor_hora: false, col_valor: false } },
  { id: "cc-valor", layout: { agrupamento: "contrato_caso", ...TODAS, col_valor_hora: false, col_horas: false } },
  { id: "ccp-horas", layout: { agrupamento: "contrato_caso_profissional", ...TODAS, col_valor_hora: false, col_valor: false } },
  { id: "ccp-valor", layout: { agrupamento: "contrato_caso_profissional", ...TODAS, col_valor_hora: false, col_horas: false } },
  { id: "cc-sem-cat", layout: { agrupamento: "contrato_caso", ...TODAS, col_categoria: false, col_valor_hora: false } },
  { id: "cc-sem-cat-horas", layout: { agrupamento: "contrato_caso", ...TODAS, col_categoria: false, col_valor_hora: false, col_valor: false } },
  { id: "cc-sem-cat-valor", layout: { agrupamento: "contrato_caso", ...TODAS, col_categoria: false, col_valor_hora: false, col_horas: false } },
];

function lista(itens: string[]) {
  return itens.length <= 1 ? (itens[0] ?? "") : `${itens.slice(0, -1).join(", ")} e ${itens[itens.length - 1]}`;
}

/** Nome do layout montado, ex.: "Agrupa por Contrato, Caso e Data · exibe Data, Profissional, Horas e Valor". */
export function nomeDoLayout(m: Layout & { itens_modo?: "detalhado" | "total" }) {
  if (m.itens_modo === "total") return "Só a descrição da fatura e o valor";
  const grupo =
    m.agrupamento === "contrato_caso" ? "Agrupa por Contrato, Caso e Data" :
    m.agrupamento === "contrato_caso_profissional" ? "Agrupa por Contrato, Caso, Profissional e Data" : "Lista corrida";
  const cols = COLUNAS.filter((c) => c.campo !== "col_descricao" && m[c.campo]).map((c) => c.rotulo);
  const so = m.col_horas && !m.col_valor ? " (somente horas)" : m.col_valor && !m.col_horas ? " (somente valor)" : "";
  const semCat = !m.col_categoria && m.col_integrante ? " (sem categoria)" : "";
  return `${grupo} · exibe ${lista(cols) || "só a descrição"}${so || semCat}`;
}

/** O layout pronto que bate com o modelo (ou "" = personalizado). */
export function layoutProntoDe(m: Layout): string {
  const p = LAYOUTS_PRONTOS.find((x) => (Object.keys(x.layout) as (keyof Layout)[]).every((k) => x.layout[k] === m[k]));
  return p?.id ?? "";
}

export const VARIAVEIS_NOTA: { nome: string; texto: string }[] = [
  { nome: "{cliente}", texto: "nome do cliente" },
  { nome: "{documento}", texto: "CPF/CNPJ do cliente" },
  { nome: "{codigo}", texto: "número da nota (NH 00012)" },
  { nome: "{emissao}", texto: "data de emissão" },
  { nome: "{vencimento}", texto: "data de vencimento" },
  { nome: "{valor}", texto: "valor total" },
];
