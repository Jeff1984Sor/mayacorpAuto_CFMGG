// Tipos dos treinamentos: espelham backend/app/modules/rh_treinamentos/schemas.py.

export type StatusMatricula = "nao_iniciado" | "em_andamento" | "aprovado" | "reprovado" | "vencido";
export type OrigemMatricula = "obrigatorio" | "atribuido" | "voluntario";
export type TipoBloco = "texto" | "video" | "arquivo" | "link" | "flashcards" | "checklist" | "aceite";
export type EstadoAula = "concluida" | "disponivel" | "bloqueada";

export const ROTULO_STATUS: Record<StatusMatricula, string> = {
  nao_iniciado: "Não iniciado",
  em_andamento: "Em andamento",
  aprovado: "Concluído",
  reprovado: "Tentativas esgotadas",
  vencido: "Vencido (refazer)",
};
export const TOM_STATUS: Record<StatusMatricula, "neutral" | "brand" | "success" | "danger" | "warning"> = {
  nao_iniciado: "neutral",
  em_andamento: "brand",
  aprovado: "success",
  reprovado: "danger",
  vencido: "warning",
};
export const ROTULO_ORIGEM: Record<OrigemMatricula, string> = {
  obrigatorio: "Obrigatório",
  atribuido: "Indicado pelo RH",
  voluntario: "Por conta própria",
};
export const ROTULO_BLOCO: Record<TipoBloco, string> = {
  texto: "Texto",
  video: "Vídeo",
  arquivo: "Arquivo para baixar",
  link: "Link",
  flashcards: "Flashcards",
  checklist: "Checklist",
  aceite: "Aceite de termo",
};

export interface CursoIn {
  titulo: string;
  descricao: string | null;
  categoria: string | null;
  carga_horaria_min: number;
  ativo: boolean;
  aberto_a_todos: boolean;
  obrigatorio: boolean;
  obrigatorio_cargos: number[];
  prazo_dias: number;
  validade_meses: number;
  nota_minima: number;
  max_tentativas: number;
  questoes_prova: number;
  tempo_prova_min: number;
}

export interface CursoOut extends CursoIn {
  id: number;
  ordem: number;
  criado_em: string;
  cargos_nomes: string[];
  n_modulos: number;
  n_aulas: number;
  n_banco: number;
  matriculados: number;
  aprovados: number;
  pendentes: number;
  atrasados: number;
  reprovados: number;
}

export interface BlocoOut {
  id: number;
  aula_id: number;
  tipo: TipoBloco;
  titulo: string | null;
  config: Record<string, unknown>;
  arquivo_nome: string | null;
  arquivo_mime: string | null;
  arquivo_tamanho: number | null;
  ordem: number;
  interativo: boolean;
}

export interface AlternativaOut {
  id: number;
  texto: string;
  correta: boolean;
}

export interface PerguntaOut {
  id: number;
  aula_id: number | null;
  curso_id: number | null;
  modulo_id: number | null;
  enunciado: string;
  tipo: "multipla" | "vf";
  explicacao: string | null;
  ativa: boolean;
  ordem: number;
  alternativas: AlternativaOut[];
}

export interface PerguntaIn {
  enunciado: string;
  tipo: "multipla" | "vf";
  explicacao: string | null;
  modulo_id: number | null;
  ativa: boolean;
  alternativas: { texto: string; correta: boolean }[];
}

export interface AulaOut {
  id: number;
  modulo_id: number;
  titulo: string;
  resumo: string | null;
  duracao_min: number;
  ordem: number;
  blocos: BlocoOut[];
  quiz: PerguntaOut[];
}

export interface ModuloOut {
  id: number;
  curso_id: number;
  titulo: string;
  descricao: string | null;
  ordem: number;
  aulas: AulaOut[];
}

export interface ConteudoOut {
  curso: CursoOut;
  modulos: ModuloOut[];
  banco: PerguntaOut[];
}

export interface MatriculaOut {
  id: number;
  usuario_id: number;
  usuario_nome: string;
  usuario_ativo: boolean;
  acesso_sistema: boolean;
  cargo: string | null;
  curso_id: number;
  curso_titulo: string;
  origem: OrigemMatricula;
  status: StatusMatricula;
  atrasada: boolean;
  ciclo: number;
  progresso_pct: number;
  matriculado_em: string;
  iniciada_em: string | null;
  concluida_em: string | null;
  prazo: string | null;
  valido_ate: string | null;
  tentativas_usadas: number;
  tentativas_total: number;
  melhor_nota: string | null;
  certificado_id: number | null;
  conclusao_manual: string | null;
  lembrete_em: string | null;
}

export interface TentativaResumo {
  id: number;
  ciclo: number;
  numero: number;
  iniciada_em: string;
  finalizada_em: string | null;
  nota: string | null;
  aprovado: boolean;
}

export interface CertificadoOut {
  id: number;
  codigo: string;
  ciclo: number;
  curso_id: number;
  curso_titulo: string;
  concluido_em: string;
  emitido_em: string;
  nota: string | null;
  valido_ate: string | null;
  carga_horaria_min: number;
}

export interface AulaEstado {
  id: number;
  titulo: string;
  modulo: string;
  duracao_min: number;
  estado: EstadoAula;
}

export interface MatriculaDetalhe {
  matricula: MatriculaOut;
  aulas: AulaEstado[];
  tentativas: TentativaResumo[];
  liberacoes: { criado_em: string; quantidade: number; motivo: string | null; liberado_por: string | null }[];
  certificados: CertificadoOut[];
}

export interface AcertoOut {
  banco: number;
  tentativas: number;
  media: string | null;
  questoes: { pergunta_id: number; enunciado: string; modulo: string | null; respostas: number; acertos: number; pct: number }[];
}

export interface PessoaTrn {
  id: number;
  nome: string;
  email: string | null;
  cargo_id: number | null;
  cargo: string | null;
  acesso_sistema: boolean;
}

export interface ConfigTrn {
  lembrete_dias: number;
  aviso_prazo_dias: number;
  avisar_matricula: boolean;
  emails_rh: string[];
}

export interface ResumoTrn {
  indicadores: {
    cursos_ativos: number;
    pendentes_obrigatorios: number;
    pessoas_com_pendencia: number;
    atrasados: number;
    concluidos_12_meses: number;
    vencendo_30_dias: number;
  };
  por_status: Partial<Record<StatusMatricula, number>>;
}

// ---------------------------------------------------------------- a pessoa fazendo o curso
export interface MeuCurso {
  curso_id: number;
  titulo: string;
  descricao: string | null;
  categoria: string | null;
  carga_horaria_min: number;
  obrigatorio: boolean;
  matricula_id: number | null;
  origem: OrigemMatricula | null;
  status: StatusMatricula | null;
  atrasada: boolean;
  progresso_pct: number;
  prazo: string | null;
  valido_ate: string | null;
  concluida_em: string | null;
  certificado_id: number | null;
  publicado: boolean;
}

export interface MeusOut {
  matriculas: MeuCurso[];
  disponiveis: MeuCurso[];
  certificados: CertificadoOut[];
}

export interface ProvaInfo {
  tem_prova: boolean;
  situacao: "aprovado" | "sem_prova" | "aulas" | "em_andamento" | "esgotado" | "liberada";
  mensagem: string;
  questoes: number;
  nota_minima: number;
  tempo_min: number;
  tentativas_usadas: number;
  tentativas_total: number;
  tentativa_aberta_id: number | null;
  melhor_nota: string | null;
}

export interface MeuCursoDetalhe {
  curso: MeuCurso;
  modulos: { id: number; titulo: string; descricao: string | null; aulas: AulaEstado[] }[];
  proxima_aula_id: number | null;
  prova: ProvaInfo | null;
  tentativas: TentativaResumo[];
  certificados: CertificadoOut[];
}

export interface BlocoPlayer {
  id: number;
  tipo: TipoBloco;
  titulo: string | null;
  config: Record<string, unknown>;
  arquivo_nome: string | null;
  arquivo_mime: string | null;
  tem_arquivo: boolean;
  interativo: boolean;
  cumprido: boolean;
  aceite: { nome: string; aceito_em: string; versao: string } | null;
}

export interface QuizPlayer {
  id: number;
  enunciado: string;
  tipo: "multipla" | "vf";
  alternativas: { id: number; texto: string }[];
  respondida: boolean;
  alternativa_id: number | null;
  correta: boolean | null;
  correta_id: number | null;
  explicacao: string | null;
}

export interface AulaPlayer {
  id: number;
  titulo: string;
  resumo: string | null;
  duracao_min: number;
  modulo: string;
  curso_id: number;
  curso_titulo: string;
  numero: number;
  total: number;
  concluida: boolean;
  previa: boolean;
  anterior_id: number | null;
  proxima_id: number | null;
  blocos: BlocoPlayer[];
  quiz: QuizPlayer[];
  pendencias: string[];
}

export interface RespostaQuiz {
  correta: boolean;
  correta_id: number | null;
  explicacao: string | null;
}

export interface ProvaOut {
  id: number;
  curso_id: number;
  curso_titulo: string;
  numero: number;
  finalizada: boolean;
  prazo: string | null;
  segundos_restantes: number | null;
  questoes: { idx: number; enunciado: string; tipo: string; alternativas: { id: number; texto: string }[]; marcada: number | null }[];
}

export interface ResultadoOut {
  id: number;
  curso_id: number;
  curso_titulo: string;
  nota: string | null;
  aprovado: boolean;
  nota_minima: number;
  acertos: number;
  total: number;
  erradas: { numero: number; enunciado: string; marcada: string | null; certa: string; explicacao: string }[];
  tentativas_restantes: number;
  certificado_id: number | null;
}

export function cargaHoraria(min: number) {
  const h = Math.floor(min / 60);
  const m = min % 60;
  if (!h) return `${m} min`;
  return m ? `${h}h${String(m).padStart(2, "0")}` : `${h}h`;
}

export function notaFmt(n: string | number | null | undefined) {
  if (n === null || n === undefined || n === "") return "—";
  return `${Number(n).toLocaleString("pt-BR", { maximumFractionDigits: 1 })}%`;
}

/** Link de vídeo do YouTube/Vimeo vira endereço de incorporação; outro link abre em nova aba. */
export function videoEmbed(url: string): string | null {
  try {
    const u = new URL(url);
    if (u.hostname.includes("youtu.be")) return `https://www.youtube.com/embed/${u.pathname.slice(1)}`;
    if (u.hostname.includes("youtube.com")) {
      const v = u.searchParams.get("v");
      if (v) return `https://www.youtube.com/embed/${v}`;
      if (u.pathname.startsWith("/embed/")) return url;
    }
    if (u.hostname.includes("vimeo.com")) {
      const id = u.pathname.split("/").filter(Boolean).pop();
      if (id && /^\d+$/.test(id)) return `https://player.vimeo.com/video/${id}`;
    }
  } catch {
    return null;
  }
  return null;
}
