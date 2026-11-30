// Tipos do RH núcleo: espelham app/modules/rh/schemas.py.

export interface ContatoEmergencia {
  id?: number;
  nome: string;
  parentesco: string | null;
  telefone: string | null;
  ordem?: number;
}

export interface ColaboradorResumo {
  id: number;
  nome: string;
  email: string;
  foto_url: string | null;
  ativo: boolean;
  acesso_sistema: boolean;
  telefone: string | null;
  cargo_id: number | null;
  cargo_nome: string | null;
  departamento: string | null;
  tipo_contrato: string | null;
  gestor_id: number | null;
  gestor_nome: string | null;
  data_admissao: string | null;
  data_demissao: string | null;
  data_nascimento: string | null;
}

export interface Colaborador extends ColaboradorResumo {
  cpf: string | null;
  oab: string | null;
  cep: string | null;
  logradouro: string | null;
  numero_endereco: string | null;
  complemento: string | null;
  bairro: string | null;
  cidade: string | null;
  uf: string | null;
  sexo: string | null;
  nacionalidade: string | null;
  profissao: string | null;
  rg: string | null;
  rg_orgao: string | null;
  estado_civil: string | null;
  jornada: string | null;
  pix: string | null;
  banco: string | null;
  agencia: string | null;
  conta: string | null;
  alergias: string | null;
  reside_sozinho: string | null;
  observacao: string | null;
  nome_documentos: string | null;
  cargo_documentos: string | null;
  endereco_documentos: string | null;
  contatos: ContatoEmergencia[];
  equipe: ColaboradorResumo[];
  salario: string | null;
  salario_atual: string | null;
  custo_mensal: string | null;
  ve_remuneracao: boolean;
  pode_alterar_email: boolean;
}

export type ColaboradorIn = Partial<
  Omit<Colaborador, "id" | "foto_url" | "ativo" | "acesso_sistema" | "cargo_nome" | "gestor_nome" | "equipe" | "salario_atual" | "custo_mensal" | "ve_remuneracao" | "pode_alterar_email" | "contatos">
> & { contatos?: ContatoEmergencia[] };

export interface Opcao<T = string> {
  id: T;
  nome: string;
}

export interface OpcoesRH {
  departamentos: string[];
  cargos: Opcao<number>[];
  tipos_contrato: Opcao[];
  estados_civis: Opcao[];
  sexos: Opcao[];
  recorrencias: (Opcao & { meses: number })[];
  pessoas: { id: number; nome: string; ativo: boolean }[];
}

export interface Pasta {
  id: number;
  nome: string;
  qtd: number;
}

export interface DocumentoRH {
  id: number;
  usuario_id: number;
  pasta_id: number | null;
  tipo: string | null;
  descricao: string | null;
  data: string | null;
  nome: string;
  tamanho: number;
  mime: string | null;
  enviado_por: string | null;
  criado_em: string;
}

export interface Documentos {
  pastas: Pasta[];
  documentos: DocumentoRH[];
}

export interface RateioLinha {
  categoria_id: number;
  categoria?: string | null;
  subcategoria_id: number | null;
  subcategoria?: string | null;
  valor: string;
}

export type Recorrencia = "mensal" | "bimestral" | "trimestral" | "semestral" | "anual" | "unica";

export interface ItemPagamento {
  id: number;
  usuario_id: number;
  descricao: string;
  valor: string;
  data_vencimento: string;
  recorrencia: Recorrencia;
  indeterminada: boolean;
  repeticoes: number;
  ativo: boolean;
  rateio: RateioLinha[];
  custo_mensal: string;
  contas_abertas: number;
  contas_pagas: number;
  proximo_vencimento: string | null;
}

export interface Remuneracao {
  itens: ItemPagamento[];
  custo_mensal: string;
  salario_atual: string | null;
  salario_ficha: string | null;
}

export interface PagamentosRealizados {
  anos: number[];
  ano: number | null;
  total: string;
  pagamentos: { conta_id: number; descricao: string; vencimento: string; pago_em: string; valor: string; categoria: string | null }[];
}

export interface Recibo {
  id: number;
  usuario_id: number;
  competencia: string;
  descricao: string;
  valor: string;
  modelo_id: number | null;
  tem_pdf: boolean;
  tem_assinado: boolean;
  assinado_nome: string | null;
  enviado: boolean;
  data_envio: string | null;
  criado_em: string;
}

export interface ModeloRecibo {
  id: number;
  nome: string;
  titulo: string;
  corpo: string;
  incluir_tabela: boolean;
  padrao: boolean;
  ativo: boolean;
}

export interface ModeloEmail {
  id: number;
  nome: string;
  assunto: string;
  corpo: string;
  anexar_recibo: boolean;
  ativo: boolean;
}

export interface Marcador {
  marcador: string;
  descricao: string;
  grupo: string;
}

export interface Previa {
  assunto: string;
  html: string;
  texto: string;
  destinatario: string | null;
  copia: string[];
  total: string;
  qtd_verbas: number;
}

export interface EmailEnviado {
  id: number;
  destinatario: string;
  copia: string[];
  assunto: string;
  corpo: string;
  competencia: string | null;
  sucesso: boolean;
  erro: string | null;
  automatico: boolean;
  enviado_por: string | null;
  modelo: string | null;
  criado_em: string;
}

export interface Agendamento {
  ativo: boolean;
  dia: number;
  hora: number;
  modelo_id: number | null;
  copia: string[];
  ultima_competencia: string | null;
  proxima_competencia: string;
}

export interface ConfigRH {
  aviso_aniversario: boolean;
  aviso_tempo_casa: boolean;
  aviso_mensagem: string | null;
  departamentos: string[];
  cidade_documentos: string | null;
}

export interface NoOrganograma {
  id: number;
  nome: string;
  cargo: string | null;
  foto_url: string | null;
  departamento: string | null;
  filhos: NoOrganograma[];
}

export interface PainelRH {
  hoje: string;
  ativos: number;
  serie: { mes: string; headcount: number; admissoes: number; desligamentos: number }[];
  admissoes_12m: number;
  desligamentos_12m: number;
  turnover_12m: number;
  por_cargo: { nome: string; valor: number }[];
  por_contrato: { nome: string; valor: number }[];
  por_departamento: { nome: string; pessoas: number; custo: string }[];
  custo_mensal: string;
  custo_medio: string;
  antiguidade: { nome: string; valor: number }[];
  aniversariantes: { usuario_id: number; nome: string; dia: number; foto: boolean; cargo: string | null }[];
  proximas_comemoracoes: { usuario_id: number; nome: string; tipo: "nascimento" | "casa"; dia: string; anos: number; foto_url: string | null }[];
}

export const ROTULO_CONTRATO: Record<string, string> = {
  clt: "CLT",
  pj: "PJ",
  estagio: "Estágio",
  socio: "Sócio",
  associado: "Associado",
  autonomo: "Autônomo",
  temporario: "Temporário",
  aprendiz: "Aprendiz",
};

export const ROTULO_RECORRENCIA: Record<Recorrencia, string> = {
  mensal: "Mensal",
  bimestral: "Bimestral",
  trimestral: "Trimestral",
  semestral: "Semestral",
  anual: "Anual",
  unica: "Única",
};

export const MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"];

/** "2026-05-01" → "maio/2026" */
export const competenciaRotulo = (iso: string | null | undefined) => {
  if (!iso) return "—";
  const [a, m] = iso.split("-");
  return `${MESES[Number(m) - 1]}/${a}`;
};

/** Primeiro dia do mês anterior (a competência do extrato de pagamento), em "aaaa-mm". */
export const mesAnterior = () => {
  const d = new Date();
  d.setDate(1);
  d.setMonth(d.getMonth() - 1);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`;
};

/** Valor do input type="month" ("aaaa-mm") → data da competência ("aaaa-mm-01"). */
export const mesParaData = (mes: string) => `${mes}-01`;
