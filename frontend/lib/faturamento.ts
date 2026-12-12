// Faturamento: espelho de backend/app/modules/faturamento/schemas.py (Decimal chega como string).

import type { AdministrativoDados, CasoRef, ConsultivoDados, ContenciosoDados, ItemNome, TipoDeCaso, TipoVinculo } from "./casos";
import type { Decimal } from "./types";

export type TipoRegra = "fixo" | "recorrente" | "hora";
export type Frequencia = "diaria" | "semanal" | "mensal" | "anual";
export type Termino = "sem" | "ocorrencias" | "data";
export type StatusCaso = "aberto" | "suspenso" | "arquivado" | "encerrado" | "excluido"; // excluido: só na aba Casos excluídos do cliente
export type TipoDespesa = "custas" | "copias" | "deslocamento" | "correio" | "diligencia" | "honorario_perito" | "outros";
export type Aba = "honorarios" | "despesas";
export type StatusRevisao = "em_revisao" | "faturada" | "descartada";

export interface CargoOut {
  id: number;
  nome: string;
  /** R$/hora sugerido nas tabelas de preço novas (vazio para quem não pode ver) */
  valor_referencia: string | null;
  ordem: number;
  ativo: boolean;
  qtd_funcionarios: number;
}

/** Funcionário para timesheet (inclui quem não acessa o sistema). */
export interface ProfissionalOut {
  id: number;
  nome: string;
  email: string;
  cargo_id: number | null;
  cargo_nome: string | null;
  oab: string | null;
  acesso_sistema: boolean;
  ativo: boolean;
}

export interface TabelaOut {
  id: number;
  nome: string;
  ativo: boolean;
  itens: { cargo_id: number; valor_hora: Decimal }[];
}

export interface PagadorIn {
  tomador_id: number;
  percentual: Decimal;
}

export interface PagadorOut extends PagadorIn {
  tomador_nome: string;
}

/** Vazio = o próprio cliente paga; um = outro cliente paga; vários = contrato dividido (soma 100%). */
export function textoPagadores(pagadores: PagadorOut[]): string | null {
  if (!pagadores.length) return null;
  if (pagadores.length === 1) return `Pago por ${pagadores[0].tomador_nome}`;
  return `Dividido: ${pagadores.map((p) => `${p.tomador_nome} ${Number(p.percentual).toLocaleString("pt-BR")}%`).join(" · ")}`;
}

export interface ContratoIn {
  tomador_id: number;
  pagadores: PagadorIn[];
  emissora_id: number | null;
  tabela_preco_id: number | null;
  nome: string;
  objeto: string | null;
  data_inicio: string | null;
  data_fim: string | null;
  ativo: boolean;
  observacao: string | null;
  /** cobrança (lib/cobranca.ts). Vencimento vazio = o padrão do escritório */
  vencimento_modo?: "emissao" | "dias" | "dia_mes" | null;
  vencimento_dia?: number | null;
  forma_pagamento?: string | null;
  /** responsável da revisão nova deste contrato */
  revisor_id?: number | null;
  /** os demais revisores, além do principal (fora do pedido = não muda) */
  outros_revisores_ids?: number[];
}

export interface ContratoOut extends Omit<ContratoIn, "pagadores"> {
  id: number;
  numero: number;
  tomador_nome: string;
  pagadores: PagadorOut[];
  tabela_preco_nome: string | null;
  qtd_casos: number;
  qtd_regras: number;
  revisor_nome?: string | null;
  revisores?: { id: number; nome: string }[];
}

/** "Ana, Beto": o principal primeiro */
export const nomesRevisores = (c: Pick<ContratoOut, "revisor_nome" | "revisores">) =>
  [c.revisor_nome, ...(c.revisores ?? []).map((r) => r.nome)].filter(Boolean).join(", ");

export type Polo = "ativo" | "passivo" | "terceiro" | "consultivo";
export type TipoCaso = "consultivo" | "administrativo" | "judicial_estadual" | "judicial_federal" | "judicial_trabalhista";

export const ROTULO_TIPO_CASO: Record<TipoCaso, string> = {
  consultivo: "Consultivo",
  administrativo: "Administrativo",
  judicial_estadual: "Judicial Estadual",
  judicial_federal: "Judicial Federal",
  judicial_trabalhista: "Judicial Trabalhista",
};
export type TipoCampo = "texto" | "texto_longo" | "numero" | "moeda" | "data" | "sim_nao" | "lista";
export type ValorCampo = string | number | boolean | null;

export interface AreaOut {
  id: number;
  nome: string;
  cor: string | null;
  ordem: number;
  ativo: boolean;
  qtd_casos: number;
}

export interface CampoIn {
  nome: string;
  tipo: TipoCampo;
  opcoes: string[];
  obrigatorio: boolean;
  ajuda: string | null;
  area_id: number | null;
  /** só para casos deste cliente */
  tomador_id?: number | null;
  ordem: number;
  ativo: boolean;
}

export interface CampoOut extends CampoIn {
  id: number;
  qtd_preenchidos: number;
  tomador_nome?: string | null;
}

export interface CasoIn {
  titulo: string;
  descricao: string | null;
  numero_processo: string | null;
  parte_contraria: string | null;
  tipo: TipoCaso | null;
  instancia: string | null;
  area_id: number | null;
  polo: Polo | null;
  tribunal: string | null;
  vara: string | null;
  comarca: string | null;
  valor_causa: string | null;
  data_distribuicao: string | null;
  /** {"<id do campo>": valor} */
  campos: Record<string, ValorCampo>;
  responsavel_id: number | null;
  tabela_preco_id: number | null;
  status: StatusCaso;
  data_abertura: string | null;
  data_encerramento: string | null;
  // --- tipos de caso (lib/casos.ts). Só o que vai no pedido é gravado: telas antigas não mandam e não apagam nada.
  tipo_caso?: TipoDeCaso | null;
  equipe_ids?: number[] | null;
  etiqueta_ids?: number[] | null;
  motivo_encerramento_id?: number | null;
  origem_id?: number | null;
  centro_custo_id?: number | null;
  valor_estimado?: string | null;
  caso_pai_id?: number | null;
  tipo_vinculo?: TipoVinculo | null;
  sigiloso?: boolean | null;
  observacoes?: string | null;
  /** revisor da fatura deste caso (vazio = o do contrato) */
  revisor_id?: number | null;
  /** dados só do tipo do caso (mande o bloco do tipo) */
  contencioso?: ContenciosoDados | null;
  consultivo?: ConsultivoDados | null;
  administrativo?: AdministrativoDados | null;
}

export interface CasoOut extends CasoIn {
  tipo_caso: TipoDeCaso;
  tipo_caso_nome: string;
  status_nome: string;
  equipe_ids: number[];
  equipe: ItemNome[];
  etiqueta_ids: number[];
  etiquetas: ItemNome[];
  motivo_encerramento_nome: string | null;
  origem_nome: string | null;
  centro_custo_nome: string | null;
  caso_pai_titulo: string | null;
  sigiloso: boolean;
  /** outro caso do escritório com o mesmo número CNJ (só na ficha) */
  aviso_cnj_duplicado: CasoRef | null;
  /** "Ativo x Passivo" (coluna Partes da lista) */
  partes_resumo: string | null;
  /** contencioso: "{principal do polo ativo} x {principal do polo passivo}" (só na ficha) */
  titulo_sugerido: string | null;
  /** partes a revisar depois de troca de tipo ou da migração */
  pendentes_reclassificacao: number;
  /** só na ficha: contencioso com CNJ que nunca recebeu as partes do tribunal (a tela busca sozinha, uma vez) */
  buscar_partes_tribunal?: boolean;
  id: number;
  numero: number;
  contrato_id: number;
  contrato_nome: string;
  contrato_numero: number;
  tomador_id: number;
  tomador_nome: string;
  responsavel_nome: string | null;
  tipo_nome: string | null;
  instancia_nome: string | null;
  area_nome: string | null;
  area_cor: string | null;
  qtd_anexos: number;
  qtd_andamentos: number;
  qtd_tarefas_abertas: number;
  tabela_preco_efetiva: string | null;
  tem_regra_propria: boolean;
  horas_pendentes: Decimal;
  despesas_pendentes: Decimal;
}

export type FormaFaixa = "fixo" | "hora" | "tabela" | "percentual";
export type ModoFaixas = "escalonada" | "atingida";

/** Faixa de horas do mês na regra por hora (tabela progressiva / regressiva). `ate` vazio = em diante. */
export interface FaixaRegra {
  de: string;
  ate: string | null;
  forma: FormaFaixa;
  valor: string | null;
  tabela_preco_id: number | null;
  percentual: string | null;
}

export interface RegraIn {
  tipo: TipoRegra;
  descricao: string;
  valor: string | null;
  data_pagamento: string | null;
  frequencia: Frequencia | null;
  intervalo: number;
  data_inicio: string | null;
  termino: Termino;
  ocorrencias: number | null;
  data_fim: string | null;
  tabela_preco_id: number | null;
  faixas_modo: ModoFaixas;
  faixas: FaixaRegra[];
  /** Limites da regra por hora (faturamento/limites.py); tudo desligado = cobra como sempre. */
  limite_faturamento?: boolean;
  limite_minimo?: string | null;
  limite_maximo?: string | null;
  limite_excedente?: "banco" | "desconto" | null;
  limite_desconto?: "total" | "zero" | "oculto" | null;
  limite_complemento?: "credito" | "simples" | null;
  limite_banco?: boolean;
  limite_banco_valor?: string | null;
  limite_regra?: boolean;
  limite_regra_valor?: string | null;
  limite_regra_modo?: "limitar" | "estimativa" | null;
  limite_regra_forma?: "zero" | "oculto" | "desconto" | null;
  ativo: boolean;
  observacao: string | null;
}

/** Saldos e acompanhamento de uma regra com limites (limites.resumo). */
export interface ResumoLimites {
  regra_id: number;
  descricao: string;
  banco: Decimal;
  credito: Decimal;
  banco_limite: Decimal | null;
  teto: Decimal | null;
  teto_modo: "limitar" | "estimativa" | null;
  faturado: Decimal | null;
  pct: Decimal | null;
  /** valor da regra neste faturamento (Itens a faturar / revisão) */
  neste: Decimal | null;
  pct_com_este: Decimal | null;
  /** "atencao" a partir de 80% · "excedido" acima de 100% */
  alerta: "atencao" | "excedido" | null;
  texto: string | null;
}

export interface MovimentoSaldo {
  id: number;
  tipo: "banco" | "credito";
  sentido: "entrada" | "saida";
  valor: Decimal;
  data: string;
  descricao: string;
  fatura_id: number | null;
  fatura_codigo: string | null;
  manual: boolean;
  estorno: boolean;
  usuario_nome: string | null;
}

export interface LimitesRegraOut {
  regra_id: number;
  resumo: ResumoLimites | null;
  movimentos: MovimentoSaldo[];
}

export interface RegraOut extends Omit<RegraIn, "valor"> {
  id: number;
  contrato_id: number;
  caso_id: number | null;
  valor: Decimal | null;
  resumo: string;
  parcelas_faturadas: number;
  proxima: string | null;
  limites?: ResumoLimites | null;
}

export interface SimulacaoOut {
  resumo: string;
  parcelas: { n: number; data: string }[];
  total_parcelas: number | null;
}

export type TipoAndamento = "andamento" | "publicacao" | "despacho" | "decisao" | "sentenca" | "audiencia" | "reuniao" | "nota";

export interface AndamentoIn {
  data: string;
  tipo: TipoAndamento;
  titulo: string;
  descricao: string | null;
  prazo: string | null;
  concluido: boolean;
  responsavel_id: number | null;
}

export interface AndamentoOut extends AndamentoIn {
  id: number;
  caso_id: number;
  responsavel_nome: string | null;
  criado_por: string | null;
  criado_em: string;
  atrasado: boolean;
}

export interface AnexoOut {
  id: number;
  caso_id: number;
  /** anexo de uma tarefa (fica na pasta "Tarefas") */
  tarefa_id: number | null;
  /** recibo de uma despesa do caso (fica na pasta "Despesas" e não pode ser apagado daqui) */
  despesa_id: number | null;
  nome: string;
  descricao: string | null;
  categoria: string | null;
  tamanho: number;
  mime: string | null;
  enviado_por: string | null;
  criado_em: string;
}

export interface ResumoCaso {
  resumo: string;
  situacao_atual: string;
  proximos_passos: string[];
  riscos: string[];
  gerado_em: string;
}

/** Sugestões da IA para a ficha do caso (nada é salvo). */
export type SugestaoCaso = Partial<Omit<CasoIn, "campos">> & { campos?: Record<string, ValorCampo> };

export const ROTULO_POLO: Record<Polo, string> = {
  ativo: "Polo ativo (autor)",
  passivo: "Polo passivo (réu)",
  terceiro: "Terceiro interessado",
  consultivo: "Consultivo",
};

export interface TimesheetOut {
  id: number;
  caso_id: number;
  profissional_id: number;
  profissional_nome: string;
  cargo_nome: string | null;
  data: string;
  minutos: number;
  descricao: string;
  faturavel: boolean;
  faturado: boolean;
  fatura_codigo: string | null;
}

export interface DespesaOut {
  id: number;
  caso_id: number;
  data: string;
  tipo: TipoDespesa;
  descricao: string;
  valor: Decimal;
  reembolsavel: boolean;
  tem_comprovante: boolean;
  lancado_por: string | null;
  faturado: boolean;
  fatura_codigo: string | null;
  /** conta a pagar ligada (encaminhada para Contas a pagar); o faturamento não muda */
  conta_pagar: DespesaContaOut | null;
  /** resultado da sincronização com a conta a pagar (só na resposta da edição) */
  aviso?: string | null;
  /** pedido de reembolso (o profissional pagou do próprio bolso): pendente | aprovado | pago | recusado | cancelado */
  reembolso_situacao: string | null;
  reembolso_usuario_id: number | null;
  reembolso_usuario_nome: string | null;
  reembolso_motivo: string | null;
  /** categoria/subcategoria do Financeiro da conta do reembolso */
  fin_categoria_id: number | null;
  fin_subcategoria_id: number | null;
}

export interface DespesaContaOut {
  id: number;
  /** pendente | atrasado | pago */
  status: string;
  valor: Decimal;
  data_vencimento: string;
  data_pagamento: string | null;
}

/** Encaminhar a despesa para Contas a pagar (vazio/null = o padrão de cada despesa). */
export interface EncaminharContaIn {
  fornecedor_id?: number | null;
  funcionario_id?: number | null;
  reembolsar_quem_lancou?: boolean;
  favorecido?: string | null;
  data_vencimento?: string | null;
  categoria_id?: number | null;
  subcategoria_id?: number | null;
  conta_bancaria_id?: number | null;
  forma_pagamento?: string | null;
  documento?: string | null;
  observacao?: string | null;
  ja_paga?: boolean;
  data_pagamento?: string | null;
  conta_pagamento_id?: number | null;
}

export interface OpcoesContaPagar {
  categorias: { id: number; nome: string; subcategorias: { id: number; nome: string }[] }[];
  fornecedores: { id: number; nome: string; cpf_cnpj: string | null }[];
  contas_bancarias: { id: number; nome: string }[];
  profissionais: { id: number; nome: string }[];
  categoria_reembolsavel_id: number;
  categoria_nao_reembolsavel_id: number;
  pode_pagar: boolean;
}

export interface EncaminharLoteOut {
  mensagem: string;
  criadas: { despesa_id: number; conta_pagar_id: number }[];
  falhas: { despesa_id: number; descricao: string; motivo: string }[];
}

export interface ItemPendente {
  chave: string;
  tipo: string;
  caso_id: number | null;
  caso_numero: number | null;
  caso_titulo: string | null;
  data: string;
  descricao: string;
  valor: Decimal;
  parcela: string | null;
  quantidade: Decimal | null;
  valor_unitario: Decimal | null;
  profissional: string | null;
  aviso: string | null;
  /** Regra por faixas / limites da regra: de onde veio o valor. */
  detalhe?: string | null;
  /** Linha dos limites da regra (complemento, banco de horas, crédito, desconto): entra sozinha. */
  automatico?: boolean;
  /** Hora "não demonstrada" na NH (limites da regra). */
  oculto?: boolean;
}

export interface ContratoPendente {
  contrato_id: number;
  contrato_numero: number;
  contrato_nome: string;
  pagadores: PagadorOut[];
  total: Decimal;
  itens: ItemPendente[];
  limites?: ResumoLimites[];
}

export interface ClientePendente {
  tomador_id: number;
  tomador_nome: string;
  tomador_doc: string | null;
  total: Decimal;
  qtd_itens: number;
  tipos: Record<string, Decimal>;
  contratos: ContratoPendente[];
}

export interface ItensAFaturarOut {
  clientes: ClientePendente[];
  total: Decimal;
  qtd_itens: number;
}

export interface FaturadaOut {
  id: number;
  codigo: string;
  tomador_nome: string;
  contrato_nome: string | null;
  valor: Decimal;
  data_vencimento: string;
}

export interface FaturarOut {
  faturas: FaturadaOut[];
  total: Decimal;
}

export interface RevisaoItem {
  id: number;
  chave: string;
  tipo: string;
  regra_id: number | null;
  caso_id: number | null;
  caso_numero: number | null;
  caso_titulo: string | null;
  competencia: string | null;
  parcela: string | null;
  data: string;
  descricao: string;
  profissional: string | null;
  profissional_id: number | null;
  quantidade: Decimal | null;
  valor_unitario: Decimal | null;
  valor: Decimal;
  valor_original: Decimal;
  excluido: boolean;
  manual: boolean;
  /** Regra por faixas / limites da regra: de onde veio o valor. */
  detalhe?: string | null;
  automatico?: boolean;
  oculto?: boolean;
}

export interface RevisaoResumo {
  id: number;
  numero: number;
  aba: Aba;
  status: StatusRevisao;
  contrato_id: number;
  contrato_numero: number;
  contrato_nome: string;
  tomador_id: number;
  tomador_nome: string;
  de: string;
  ate: string;
  responsavel_nome: string | null;
  outros_revisores: string[];
  criado_em: string;
  qtd_itens: number;
  total: Decimal;
  total_original: Decimal;
  fatura_id: number | null;
  fatura_codigo: string | null;
  nota_ia: number | null;
}

export interface IaAnalise {
  resumo?: string;
  nota?: number;
  alertas?: { item_id: number | null; nivel: "alto" | "medio" | "baixo" | string; texto: string }[];
  sugestoes?: { item_id: number; descricao: string; motivo?: string }[];
  texto_fatura?: string;
}

export interface RevisaoOut extends RevisaoResumo {
  observacao: string | null;
  nota_interna: string | null;
  responsavel_id: number | null;
  ia_analise: IaAnalise | null;
  eventos: { em: string; texto: string; usuario: string | null }[];
  itens: RevisaoItem[];
  casos: { id: number; numero: number; titulo: string }[];
  total_horas: Decimal;
  /** prévia da regra de retenção (bruto, retidos, líquido); vazio na ND e em revisão concluída */
  retencao?: PreviaRetencaoOut | null;
  /** regras por hora com limites: saldos e faturado × limite/estimativa */
  limites?: ResumoLimites[];
}

/** Regra de retenção aplicada a um valor (faturamento/retencao.py); `retencoes` = {"IR": "159.83", ...} */
export interface PreviaRetencaoOut {
  regra: "sem" | "com" | "gross_up" | "varias";
  regra_rotulo: string;
  lancado: Decimal;
  bruto: Decimal;
  gross_up: Decimal;
  retencoes: Record<string, Decimal>;
  retencoes_total: Decimal;
  liquido: Decimal;
}

export interface FluxoCard {
  tipo: "revisao" | "fatura";
  id: number;
  titulo: string;
  cliente: string;
  contrato: string | null;
  /** título do(s) caso(s) cobrados (a busca do Fluxo também procura aqui) */
  caso?: string | null;
  valor: Decimal;
  /** fatura: valor bruto menos as retenções federais da nota (o que o cliente paga) */
  valor_liquido?: Decimal | null;
  data: string;
  documento: "NH" | "ND";
  responsavel?: string | null;
  dias?: number;
  nota_ia?: number | null;
  vencimento?: string;
  nfse_numero?: number | null;
  /** link público da nota fiscal na Prefeitura */
  nfse_link?: string | null;
  nfse_id?: number | null;
  nfse_cancelada?: boolean;
  origem?: string;
  pago_em?: string | null;
  /** fatura gerada por uma revisão: link para o histórico de versões */
  revisao_id?: number | null;
  revisao_numero?: number | null;
}

export type ColunaFluxo = "em_revisao" | "aguardando_nfse" | "a_receber" | "vencidas" | "pagas";

export interface FluxoOut {
  de: string;
  ate: string;
  colunas: Record<ColunaFluxo, { qtd: number; total: Decimal; cards: FluxoCard[] }>;
}

// ---------------------------------------------------------------- rótulos
export const ROTULO_TIPO_REGRA: Record<TipoRegra, string> = {
  fixo: "Valor fixo",
  recorrente: "Fixo recorrente",
  hora: "Por hora",
};

/** Tipos de item (pendentes e da revisão), inclusive despesas e lançamentos avulsos. */
export function rotuloTipoItem(t: string) {
  return (
    { fixo: "Fixo", recorrente: "Recorrente", hora: "Horas", despesa: "Despesa", avulso: "Avulso", lancamento: "Avulso", limite: "Limite" } as Record<string, string>
  )[t] ?? t;
}

export const ROTULO_FREQUENCIA: Record<Frequencia, { nome: string; unidade: [string, string] }> = {
  diaria: { nome: "Diário", unidade: ["dia", "dias"] },
  semanal: { nome: "Semanal", unidade: ["semana", "semanas"] },
  mensal: { nome: "Mensal", unidade: ["mês", "meses"] },
  anual: { nome: "Anual", unidade: ["ano", "anos"] },
};

export const ROTULO_DESPESA: Record<TipoDespesa, string> = {
  custas: "Custas",
  copias: "Cópias",
  deslocamento: "Deslocamento",
  correio: "Correio",
  diligencia: "Diligência",
  honorario_perito: "Honorário de perito",
  outros: "Outros",
};

export const documentoDaAba = (a: Aba) => (a === "despesas" ? "ND" : "NH");

// ---------------------------------------------------------------- horas
/** 90 → "1:30" */
export function hhmm(minutos: number | null | undefined) {
  const m = Math.max(0, Math.round(minutos ?? 0));
  return `${Math.floor(m / 60)}:${String(m % 60).padStart(2, "0")}`;
}

/** "1:30" | "1h30" | "1,5" | "90m" → minutos (null se inválido). */
export function paraMinutos(txt: string): number | null {
  const t = txt.trim().toLowerCase().replace(/\s+/g, "");
  if (!t) return null;
  let m = /^(\d{1,2})[:h](\d{1,2})?m?$/.exec(t);
  if (m) {
    const min = m[2] ? Number(m[2]) : 0;
    return min < 60 ? Number(m[1]) * 60 + min : null;
  }
  m = /^(\d+)m(in)?$/.exec(t);
  if (m) return Number(m[1]);
  m = /^(\d+(?:[.,]\d+)?)$/.exec(t);
  if (m) return Math.round(Number(m[1].replace(",", ".")) * 60);
  return null;
}

/** Decimal de horas ("1.50") → "1:30" */
export const horasDecimal = (h: Decimal | number | null | undefined) => hhmm(Number(h ?? 0) * 60);

// ---------------------------------------------------------------- tarefas
export type TipoTarefa = "prazo" | "audiencia" | "diligencia" | "reuniao" | "peticao" | "ligacao" | "administrativo" | "outro";
export type StatusTarefa = "a_fazer" | "em_andamento" | "concluida" | "cancelada";
export type PrioridadeTarefa = "baixa" | "media" | "alta" | "urgente";

export interface TarefaIn {
  caso_id: number | null;
  titulo: string;
  descricao: string | null;
  tipo: TipoTarefa;
  status: StatusTarefa;
  prioridade: PrioridadeTarefa;
  prazo: string | null;
  /** "HH:MM" */
  hora: string | null;
  responsavel_id: number | null;
  etiquetas: string[];
}

export interface TarefaOut extends TarefaIn {
  id: number;
  caso_numero: number | null;
  caso_titulo: string | null;
  cliente_nome: string | null;
  responsavel_nome: string | null;
  concluida_em: string | null;
  criado_por: string | null;
  criado_em: string;
  atrasada: boolean;
  dias_para_prazo: number | null;
  qtd_anexos: number;
}

export interface TarefasListaOut {
  itens: TarefaOut[];
  resumo: Record<"abertas" | "atrasadas" | "hoje" | "semana" | "minhas" | "sem_prazo" | "concluidas_7d" | StatusTarefa, number>;
}
