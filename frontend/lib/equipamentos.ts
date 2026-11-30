// Tipos dos equipamentos: espelham app/modules/equipamentos/routes.py.

export type Catalogo = "tipo" | "categoria" | "marca" | "status";
export type PagoPor = "escritorio" | "socio" | "reembolso" | "colaborador";
export type SituacaoTermo = "vazio" | "sem" | "mudou" | "aceito" | "recusado" | "enviado";
export type StatusTermo = "rascunho" | "enviado" | "aceito" | "recusado";

export const ROTULO_CATALOGO: Record<Catalogo, string> = { tipo: "Tipo", categoria: "Categoria", marca: "Marca", status: "Status" };
export const ROTULO_CATALOGO_PLURAL: Record<Catalogo, string> = {
  tipo: "Tipos",
  categoria: "Categorias",
  marca: "Marcas",
  status: "Status do item",
};
export const ROTULO_PAGO_POR: Record<PagoPor, string> = {
  escritorio: "Escritório",
  socio: "Sócio",
  reembolso: "Reembolso",
  colaborador: "Colaborador",
};

export interface ItemCatalogo {
  id: number;
  nome: string;
  ativo: boolean;
}

export interface CatalogoOut extends ItemCatalogo {
  catalogo: Catalogo;
  em_uso: number;
}

export interface PessoaOpcao {
  id: number;
  nome: string;
  ativo: boolean;
  email: string;
  cargo: string | null;
}

export interface OpcoesEquipamentos {
  catalogos: Record<Catalogo, ItemCatalogo[]>;
  pessoas: PessoaOpcao[];
  pago_por: { value: PagoPor; label: string }[];
  proximo_numero: string;
}

export interface FotoOut {
  id: number;
  legenda: string | null;
  ordem: number;
}

export interface EquipamentoIn {
  numero_item: string | null;
  nome: string;
  tipo_id: number | null;
  categoria_id: number | null;
  marca_id: number | null;
  status_id: number | null;
  modelo: string | null;
  numero_serie: string | null;
  hostname: string | null;
  data_compra: string | null;
  loja_compra: string | null;
  valor_pago: string | null;
  pago_por: PagoPor | null;
  usuario_id: number | null;
  posse: string | null;
  telefone: string | null;
  anydesk: string | null;
  observacao: string | null;
  sistema_operacional: string | null;
  processador: string | null;
  memoria_ram: string | null;
  espaco_disco: string | null;
  tela: string | null;
  garantia_ate: string | null;
  ficha_tecnica: string | null;
  softwares_instalados: string | null;
}

export interface EquipamentoOut extends EquipamentoIn {
  id: number;
  ultima_leitura: string | null;
  criado_em: string;
  atualizado_em: string;
  tipo_nome: string | null;
  categoria_nome: string | null;
  marca_nome: string | null;
  status_nome: string | null;
  usuario_nome: string | null;
  usuario_ativo: boolean | null;
  garantia: "vencida" | "vencendo" | "ok" | null;
  fotos: FotoOut[];
}

export interface ListaEquipamentos {
  itens: EquipamentoOut[];
  total: number;
  pagina: number;
  por_pagina: number;
  totais: { qtd: number; valor: string; sem_dono: number; garantia_vencendo: number };
}

export interface ItemTermo {
  id: number;
  numero: string;
  nome: string;
  marca: string;
  modelo: string;
  serie: string;
  valor: string;
  foto_id: number | null;
  fotos?: number[];
}

export interface TermoOut {
  id: number;
  usuario_id: number;
  status: StatusTermo;
  assinatura_itens: string;
  criado_em: string;
  enviado_em: string | null;
  enviado_para: string | null;
  respondido_em: string | null;
  aceito_nome: string | null;
  aceito_ip: string | null;
  aceito_via: "link" | "sistema" | null;
  observacao: string | null;
  qtd_itens: number;
  total: string;
  criado_por_nome: string | null;
}

export interface TermoDetalhe extends TermoOut {
  itens: ItemTermo[];
  texto: string;
  pessoa_nome: string;
  email_para: string[];
  email_assunto: string;
  email_corpo: string;
  link: string | null;
}

export interface EnvioOut {
  id: number;
  termo_id: number | null;
  tipo: "termo" | "financeiro";
  para: string;
  assunto: string;
  sucesso: boolean;
  erro: string | null;
  enviado_em: string;
  enviado_por_nome: string | null;
}

export interface LinhaPessoa {
  usuario_id: number;
  nome: string;
  email: string;
  ativo: boolean;
  cargo: string | null;
  qtd: number;
  total: string;
  sem_foto: number;
  situacao: SituacaoTermo;
  situacao_texto: string;
  termo_id: number | null;
}

export interface PainelPessoa {
  pessoa: { id: number; nome: string; email: string; ativo: boolean; cargo: string | null; acesso_sistema: boolean };
  itens: EquipamentoOut[];
  total: string;
  sem_foto: number;
  situacao: SituacaoTermo;
  situacao_texto: string;
  termo: TermoOut | null;
  rascunho: TermoOut | null;
  termos: TermoOut[];
  envios: EnvioOut[];
}

export interface ConfigEquipamentos {
  texto_termo: string;
  personalizado: boolean;
  texto_padrao: string;
  emails_financeiro: string[];
  marcadores: { chave: string; descricao: string }[];
}

export interface PreviaImportacao {
  qtd: number;
  novos: number;
  atualizados: number;
  vinculados: number;
  nao_vinculados: string[];
  total_valor: string;
  gravados: number;
  amostra: {
    numero_item: string;
    nome: string;
    categoria: string;
    marca: string;
    modelo: string;
    valor: string | null;
    posse: string;
    usuario_nome: string | null;
    acao: "criar" | "atualizar";
  }[];
}

/** O que o portal Meu RH recebe (`GET /rh/eu/equipamentos`). */
export interface MeusEquipamentosOut {
  itens: { id: number; numero_item: string | null; nome: string; marca: string | null; modelo: string | null; numero_serie: string | null; fotos: number[] }[];
  situacao: SituacaoTermo;
  situacao_texto: string;
  pendente: (TermoOut & { itens: ItemTermo[]; texto: string }) | null;
  termos: TermoOut[];
}

/** O termo aberto pelo link do e-mail (sem login). */
export interface TermoPublico {
  id: number;
  status: StatusTermo;
  pessoa_nome: string;
  escritorio: string;
  texto: string;
  itens: ItemTermo[];
  criado_em: string;
  enviado_em: string | null;
  respondido_em: string | null;
  aceito_nome: string | null;
  observacao: string | null;
}

export const TOM_SITUACAO: Record<SituacaoTermo, "success" | "warning" | "danger" | "info" | "neutral"> = {
  vazio: "neutral",
  sem: "warning",
  mudou: "warning",
  aceito: "success",
  recusado: "danger",
  enviado: "info",
};

export const ROTULO_STATUS_TERMO: Record<StatusTermo, string> = {
  rascunho: "Rascunho",
  enviado: "Aguardando o aceite",
  aceito: "Aceito",
  recusado: "Não confere",
};
