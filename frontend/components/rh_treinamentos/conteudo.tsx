"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { ArrowDown, ArrowUp, BookOpen, Eye, FileQuestion, Layers, Loader2, Paperclip, Pencil, Plus, Trash2, Upload } from "lucide-react";
import Link from "next/link";
import { useRef, useState } from "react";
import { toast } from "sonner";

import { ConfirmDialog } from "@/components/mayacorp/confirm-dialog";
import { EmptyState } from "@/components/mayacorp/empty-state";
import { Field, NativeSelect } from "@/components/mayacorp/form";
import { FormDialog } from "@/components/mayacorp/form-dialog";
import { Pill } from "@/components/mayacorp/status-badge";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { api } from "@/lib/api";
import { tamanhoArquivo } from "@/lib/format";
import { type AulaOut, type BlocoOut, type ConteudoOut, type ModuloOut, type PerguntaIn, type PerguntaOut, ROTULO_BLOCO, type TipoBloco } from "@/lib/rh_treinamentos";

import { NumeroCampo } from "./comum";

const BASE = "/rh/treinamentos";

function useInvalidar(cursoId: number) {
  const qc = useQueryClient();
  return () => qc.invalidateQueries({ queryKey: ["trn", "conteudo", cursoId] });
}

function useAcao(cursoId: number) {
  const invalidar = useInvalidar(cursoId);
  return useMutation({
    mutationFn: (f: () => Promise<unknown>) => f(),
    onSuccess: () => invalidar(),
    onError: (e: Error) => toast.error(e.message),
  });
}

function Mover({ tipo, id, cursoId, podeSubir, podeDescer }: { tipo: string; id: number; cursoId: number; podeSubir: boolean; podeDescer: boolean }) {
  const acao = useAcao(cursoId);
  return (
    <>
      <Button size="icon-xs" variant="ghost" disabled={!podeSubir || acao.isPending} aria-label="Subir" onClick={() => acao.mutate(() => api.post(`${BASE}/mover`, { tipo, id, direcao: -1 }))}>
        <ArrowUp />
      </Button>
      <Button size="icon-xs" variant="ghost" disabled={!podeDescer || acao.isPending} aria-label="Descer" onClick={() => acao.mutate(() => api.post(`${BASE}/mover`, { tipo, id, direcao: 1 }))}>
        <ArrowDown />
      </Button>
    </>
  );
}

type Excluir = { titulo: string; caminho: string } | null;

/** Editor do conteúdo: módulos → aulas → blocos e quiz de fixação. */
export function EditorConteudo({ conteudo, podeEditar }: { conteudo: ConteudoOut; podeEditar: boolean }) {
  const cursoId = conteudo.curso.id;
  const [modulo, setModulo] = useState<{ cursoId: number; mod?: ModuloOut } | null>(null);
  const [aula, setAula] = useState<{ moduloId: number; aula?: AulaOut } | null>(null);
  const [bloco, setBloco] = useState<{ aulaId: number; bloco?: BlocoOut } | null>(null);
  const [pergunta, setPergunta] = useState<{ caminho: string; pergunta?: PerguntaOut; banco: boolean } | null>(null);
  const [excluir, setExcluir] = useState<Excluir>(null);
  const acao = useAcao(cursoId);

  return (
    <div className="space-y-4">
      {conteudo.modulos.length === 0 ? (
        <div className="card-surface">
          <EmptyState
            icone={Layers}
            titulo="Curso sem conteúdo"
            descricao="Comece criando um módulo; dentro dele vão as aulas, e cada aula tem blocos (texto, vídeo, arquivo...) e um quiz opcional."
            acao={podeEditar && <Button onClick={() => setModulo({ cursoId })}><Plus /> Novo módulo</Button>}
          />
        </div>
      ) : (
        conteudo.modulos.map((mo, mi) => (
          <div key={mo.id} className="card-surface overflow-hidden">
            <div className="flex flex-wrap items-center gap-2 border-b bg-muted/30 px-4 py-3">
              <Layers className="size-4 text-muted-foreground" />
              <h3 className="min-w-0 flex-1 truncate font-semibold">
                Módulo {mi + 1}. {mo.titulo}
              </h3>
              {podeEditar && (
                <div className="flex items-center gap-0.5">
                  <Mover tipo="modulo" id={mo.id} cursoId={cursoId} podeSubir={mi > 0} podeDescer={mi < conteudo.modulos.length - 1} />
                  <Button size="icon-xs" variant="ghost" aria-label="Editar módulo" onClick={() => setModulo({ cursoId, mod: mo })}><Pencil /></Button>
                  <Button size="icon-xs" variant="ghost" aria-label="Excluir módulo" onClick={() => setExcluir({ titulo: `o módulo "${mo.titulo}" e todas as aulas dele`, caminho: `${BASE}/modulos/${mo.id}` })}><Trash2 /></Button>
                  <Button size="xs" variant="outline" onClick={() => setAula({ moduloId: mo.id })}><Plus /> Aula</Button>
                </div>
              )}
            </div>
            {mo.aulas.length === 0 && <p className="px-4 py-3 text-sm text-muted-foreground">Nenhuma aula neste módulo.</p>}
            <div className="divide-y">
              {mo.aulas.map((a, ai) => (
                <div key={a.id} className="px-4 py-3">
                  <div className="flex flex-wrap items-center gap-2">
                    <BookOpen className="size-4 text-brand" />
                    <p className="min-w-0 flex-1 truncate font-medium">{a.titulo}</p>
                    <span className="text-xs text-muted-foreground">{a.duracao_min} min</span>
                    <Button size="xs" variant="ghost" render={<Link href={`/rh/treinamentos/${cursoId}/previa/${a.id}`} />}><Eye /> Prévia</Button>
                    {podeEditar && (
                      <div className="flex items-center gap-0.5">
                        <Mover tipo="aula" id={a.id} cursoId={cursoId} podeSubir={ai > 0} podeDescer={ai < mo.aulas.length - 1} />
                        <Button size="icon-xs" variant="ghost" aria-label="Editar aula" onClick={() => setAula({ moduloId: mo.id, aula: a })}><Pencil /></Button>
                        <Button size="icon-xs" variant="ghost" aria-label="Excluir aula" onClick={() => setExcluir({ titulo: `a aula "${a.titulo}"`, caminho: `${BASE}/aulas/${a.id}` })}><Trash2 /></Button>
                      </div>
                    )}
                  </div>
                  <div className="mt-2 ml-6 space-y-1.5">
                    {a.blocos.map((b, bi) => (
                      <div key={b.id} className="flex flex-wrap items-center gap-2 rounded-lg border bg-background/60 px-3 py-1.5 text-sm">
                        <Pill tom={b.interativo ? "warning" : "neutral"}>{ROTULO_BLOCO[b.tipo]}</Pill>
                        <span className="min-w-0 flex-1 truncate">{b.titulo || resumoBloco(b)}</span>
                        {b.arquivo_nome && (
                          <span className="inline-flex items-center gap-1 text-xs text-muted-foreground">
                            <Paperclip className="size-3" /> {b.arquivo_nome} {b.arquivo_tamanho ? `(${tamanhoArquivo(b.arquivo_tamanho)})` : ""}
                          </span>
                        )}
                        {podeEditar && (
                          <div className="flex items-center gap-0.5">
                            <Mover tipo="bloco" id={b.id} cursoId={cursoId} podeSubir={bi > 0} podeDescer={bi < a.blocos.length - 1} />
                            <Button size="icon-xs" variant="ghost" aria-label="Editar bloco" onClick={() => setBloco({ aulaId: a.id, bloco: b })}><Pencil /></Button>
                            <Button size="icon-xs" variant="ghost" aria-label="Excluir bloco" onClick={() => setExcluir({ titulo: `o bloco "${b.titulo || ROTULO_BLOCO[b.tipo]}"`, caminho: `${BASE}/blocos/${b.id}` })}><Trash2 /></Button>
                          </div>
                        )}
                      </div>
                    ))}
                    {a.quiz.map((p) => (
                      <div key={p.id} className="flex flex-wrap items-center gap-2 rounded-lg border border-dashed px-3 py-1.5 text-sm">
                        <Pill tom="brand">Quiz</Pill>
                        <span className="min-w-0 flex-1 truncate">{p.enunciado}</span>
                        {podeEditar && (
                          <div className="flex items-center gap-0.5">
                            <Button size="icon-xs" variant="ghost" aria-label="Editar pergunta" onClick={() => setPergunta({ caminho: "", pergunta: p, banco: false })}><Pencil /></Button>
                            <Button size="icon-xs" variant="ghost" aria-label="Excluir pergunta" onClick={() => setExcluir({ titulo: "esta pergunta do quiz", caminho: `${BASE}/perguntas/${p.id}` })}><Trash2 /></Button>
                          </div>
                        )}
                      </div>
                    ))}
                    {podeEditar && (
                      <div className="flex flex-wrap gap-2 pt-1">
                        <Button size="xs" variant="outline" onClick={() => setBloco({ aulaId: a.id })}><Plus /> Bloco</Button>
                        <Button size="xs" variant="outline" onClick={() => setPergunta({ caminho: `${BASE}/aulas/${a.id}/quiz`, banco: false })}><FileQuestion /> Pergunta do quiz</Button>
                      </div>
                    )}
                  </div>
                </div>
              ))}
            </div>
          </div>
        ))
      )}
      {podeEditar && conteudo.modulos.length > 0 && (
        <Button variant="outline" onClick={() => setModulo({ cursoId })}><Plus /> Novo módulo</Button>
      )}

      {modulo && <ModuloDialog key={modulo.mod?.id ?? "novo"} cursoId={cursoId} mod={modulo.mod} onClose={() => setModulo(null)} />}
      {aula && <AulaDialog key={aula.aula?.id ?? "nova"} cursoId={cursoId} moduloId={aula.moduloId} aula={aula.aula} onClose={() => setAula(null)} />}
      {bloco && <BlocoDialog key={bloco.bloco?.id ?? "novo"} cursoId={cursoId} aulaId={bloco.aulaId} bloco={bloco.bloco} onClose={() => setBloco(null)} />}
      {pergunta && (
        <PerguntaDialog key={pergunta.pergunta?.id ?? "nova"} cursoId={cursoId} caminho={pergunta.caminho} pergunta={pergunta.pergunta} modulos={pergunta.banco ? conteudo.modulos : null} onClose={() => setPergunta(null)} />
      )}
      <ConfirmDialog
        open={!!excluir}
        onOpenChange={(o) => !o && setExcluir(null)}
        titulo="Excluir?"
        descricao={excluir ? `Vai excluir ${excluir.titulo}. O progresso de quem já fez essa parte também sai; quem já concluiu o curso continua aprovado.` : ""}
        confirmar="Excluir"
        destrutivo
        carregando={acao.isPending}
        onConfirm={() => excluir && acao.mutate(() => api.del(excluir.caminho), { onSuccess: () => setExcluir(null) })}
      />
    </div>
  );
}

function resumoBloco(b: BlocoOut) {
  const c = b.config as Record<string, unknown>;
  if (b.tipo === "texto") return String(c.texto ?? "").slice(0, 120);
  if (b.tipo === "video" || b.tipo === "link") return String(c.url ?? "") || "(arquivo)";
  if (b.tipo === "flashcards") return `${(c.cartoes as unknown[] | undefined)?.length ?? 0} cartões`;
  if (b.tipo === "checklist") return `${(c.itens as unknown[] | undefined)?.length ?? 0} itens`;
  if (b.tipo === "aceite") return `Termo, versão ${String(c.versao ?? "1")}`;
  return ROTULO_BLOCO[b.tipo];
}

/** Banco de questões da prova final. */
export function BancoProva({ conteudo, podeEditar }: { conteudo: ConteudoOut; podeEditar: boolean }) {
  const cursoId = conteudo.curso.id;
  const [pergunta, setPergunta] = useState<{ pergunta?: PerguntaOut } | null>(null);
  const [excluir, setExcluir] = useState<PerguntaOut | null>(null);
  const acao = useAcao(cursoId);
  const ativas = conteudo.banco.filter((p) => p.ativa).length;
  const nomesModulo = Object.fromEntries(conteudo.modulos.map((m) => [m.id, m.titulo]));
  const c = conteudo.curso;
  return (
    <div className="card-surface overflow-hidden">
      <div className="flex flex-col gap-2 border-b p-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h3 className="font-semibold">Banco de questões da prova final</h3>
          <p className="text-xs text-muted-foreground">
            {ativas} ativa(s). A prova sorteia {c.questoes_prova && c.questoes_prova < ativas ? c.questoes_prova : "todas"}, proporcional por módulo,
            nota mínima {c.nota_minima}%, {c.max_tentativas} tentativa(s){c.tempo_prova_min ? `, ${c.tempo_prova_min} min` : ""}. Sem questões, o curso termina na última aula.
          </p>
        </div>
        {podeEditar && <Button onClick={() => setPergunta({})}><Plus /> Nova questão</Button>}
      </div>
      {conteudo.banco.length === 0 ? (
        <EmptyState icone={FileQuestion} titulo="Sem prova final" descricao="Cadastre questões para exigir prova com nota mínima antes do certificado." />
      ) : (
        <div className="divide-y">
          {conteudo.banco.map((p, i) => (
            <div key={p.id} className="flex flex-wrap items-start gap-3 px-4 py-3">
              <span className="w-6 text-sm text-muted-foreground tabular-nums">{i + 1}.</span>
              <div className="min-w-0 flex-1">
                <p className="text-sm">{p.enunciado}</p>
                <p className="mt-0.5 text-xs text-muted-foreground">
                  Certa: {p.alternativas.find((a) => a.correta)?.texto ?? "—"}
                  {p.modulo_id ? ` · ${nomesModulo[p.modulo_id] ?? ""}` : ""}
                </p>
              </div>
              {!p.ativa && <Pill>Inativa</Pill>}
              {podeEditar && (
                <div className="flex items-center gap-0.5">
                  <Mover tipo="pergunta" id={p.id} cursoId={cursoId} podeSubir={i > 0} podeDescer={i < conteudo.banco.length - 1} />
                  <Button size="icon-xs" variant="ghost" aria-label="Editar questão" onClick={() => setPergunta({ pergunta: p })}><Pencil /></Button>
                  <Button size="icon-xs" variant="ghost" aria-label="Excluir questão" onClick={() => setExcluir(p)}><Trash2 /></Button>
                </div>
              )}
            </div>
          ))}
        </div>
      )}
      {pergunta && (
        <PerguntaDialog key={pergunta.pergunta?.id ?? "nova"} cursoId={cursoId} caminho={`${BASE}/cursos/${cursoId}/banco`} pergunta={pergunta.pergunta} modulos={conteudo.modulos} onClose={() => setPergunta(null)} />
      )}
      <ConfirmDialog
        open={!!excluir}
        onOpenChange={(o) => !o && setExcluir(null)}
        titulo="Excluir questão?"
        descricao="As provas já feitas guardam a questão como estava: nenhuma nota muda. Para tirar do sorteio sem excluir, deixe-a inativa."
        confirmar="Excluir"
        destrutivo
        carregando={acao.isPending}
        onConfirm={() => excluir && acao.mutate(() => api.del(`${BASE}/perguntas/${excluir.id}`), { onSuccess: () => setExcluir(null) })}
      />
    </div>
  );
}

// ---------------------------------------------------------------- diálogos
function ModuloDialog({ cursoId, mod, onClose }: { cursoId: number; mod?: ModuloOut; onClose: () => void }) {
  const [titulo, setTitulo] = useState(mod?.titulo ?? "");
  const [descricao, setDescricao] = useState(mod?.descricao ?? "");
  const acao = useAcao(cursoId);
  return (
    <FormDialog
      open
      onOpenChange={(o) => !o && onClose()}
      titulo={mod ? "Editar módulo" : "Novo módulo"}
      salvando={acao.isPending}
      onSubmit={(e) => {
        e.preventDefault();
        const body = { titulo, descricao: descricao || null };
        acao.mutate(() => (mod ? api.put(`${BASE}/modulos/${mod.id}`, body) : api.post(`${BASE}/cursos/${cursoId}/modulos`, body)), { onSuccess: onClose });
      }}
    >
      <div className="grid gap-4">
        <Field label="Título" obrigatorio>
          <Input value={titulo} onChange={(e) => setTitulo(e.target.value)} required maxLength={160} />
        </Field>
        <Field label="Descrição">
          <Textarea value={descricao} onChange={(e) => setDescricao(e.target.value)} rows={2} />
        </Field>
      </div>
    </FormDialog>
  );
}

function AulaDialog({ cursoId, moduloId, aula, onClose }: { cursoId: number; moduloId: number; aula?: AulaOut; onClose: () => void }) {
  const [titulo, setTitulo] = useState(aula?.titulo ?? "");
  const [resumo, setResumo] = useState(aula?.resumo ?? "");
  const [duracao, setDuracao] = useState(aula?.duracao_min ?? 10);
  const acao = useAcao(cursoId);
  return (
    <FormDialog
      open
      onOpenChange={(o) => !o && onClose()}
      titulo={aula ? "Editar aula" : "Nova aula"}
      descricao="Depois de criar, acrescente os blocos (texto, vídeo, arquivo...) e o quiz."
      salvando={acao.isPending}
      onSubmit={(e) => {
        e.preventDefault();
        const body = { titulo, resumo: resumo || null, duracao_min: duracao || 1 };
        acao.mutate(() => (aula ? api.put(`${BASE}/aulas/${aula.id}`, body) : api.post(`${BASE}/modulos/${moduloId}/aulas`, body)), { onSuccess: onClose });
      }}
    >
      <div className="grid gap-4 sm:grid-cols-[1fr_140px]">
        <Field label="Título" obrigatorio>
          <Input value={titulo} onChange={(e) => setTitulo(e.target.value)} required maxLength={160} />
        </Field>
        <Field label="Duração (min)">
          <NumeroCampo value={duracao} onChange={setDuracao} min={1} />
        </Field>
        <Field label="Resumo" className="sm:col-span-2">
          <Textarea value={resumo} onChange={(e) => setResumo(e.target.value)} rows={2} />
        </Field>
      </div>
    </FormDialog>
  );
}

const TIPOS: TipoBloco[] = ["texto", "video", "arquivo", "link", "flashcards", "checklist", "aceite"];

function BlocoDialog({ cursoId, aulaId, bloco, onClose }: { cursoId: number; aulaId: number; bloco?: BlocoOut; onClose: () => void }) {
  const c = (bloco?.config ?? {}) as Record<string, unknown>;
  const [tipo, setTipo] = useState<TipoBloco>(bloco?.tipo ?? "texto");
  const [titulo, setTitulo] = useState(bloco?.titulo ?? "");
  const [texto, setTexto] = useState(String(c.texto ?? ""));
  const [url, setUrl] = useState(String(c.url ?? ""));
  const [rotulo, setRotulo] = useState(String(c.rotulo ?? ""));
  const [descricao, setDescricao] = useState(String(c.descricao ?? ""));
  const [versao, setVersao] = useState(String(c.versao ?? "1"));
  const [itens, setItens] = useState(((c.itens as string[]) ?? []).join("\n"));
  const [cartoes, setCartoes] = useState(((c.cartoes as { frente: string; verso: string }[]) ?? []).map((x) => `${x.frente} | ${x.verso}`).join("\n"));
  const [arquivo, setArquivo] = useState<File | null>(null);
  const [salvando, setSalvando] = useState(false);
  const inputArq = useRef<HTMLInputElement>(null);
  const invalidar = useInvalidar(cursoId);
  const aceitaArquivo = tipo === "video" || tipo === "arquivo";

  function config() {
    if (tipo === "texto") return { texto };
    if (tipo === "video" || tipo === "link") return { url, rotulo };
    if (tipo === "arquivo") return { descricao };
    if (tipo === "checklist") return { itens: itens.split("\n") };
    if (tipo === "flashcards")
      return {
        cartoes: cartoes
          .split("\n")
          .map((l) => l.split("|"))
          .map(([frente, ...verso]) => ({ frente: (frente ?? "").trim(), verso: verso.join("|").trim() })),
      };
    return { texto, versao };
  }

  async function salvar(e: React.FormEvent) {
    e.preventDefault();
    if (tipo === "arquivo" && !arquivo && !bloco?.arquivo_nome) return toast.error("Escolha o arquivo.");
    if (tipo === "video" && !arquivo && !url && !bloco?.arquivo_nome) return toast.error("Informe o link do vídeo ou envie o arquivo.");
    setSalvando(true);
    try {
      const body = { tipo, titulo: titulo || null, config: config() };
      const b = bloco ? await api.put<BlocoOut>(`${BASE}/blocos/${bloco.id}`, body) : await api.post<BlocoOut>(`${BASE}/aulas/${aulaId}/blocos`, body);
      if (arquivo && aceitaArquivo) {
        const fd = new FormData();
        fd.append("arquivo", arquivo);
        await api.post(`${BASE}/blocos/${b.id}/arquivo`, fd);
      }
      toast.success("Bloco salvo.");
      invalidar();
      onClose();
    } catch (err) {
      toast.error((err as Error).message);
      invalidar();
    } finally {
      setSalvando(false);
    }
  }

  return (
    <FormDialog open onOpenChange={(o) => !o && onClose()} titulo={bloco ? "Editar bloco" : "Novo bloco"} largura="lg" salvando={salvando} onSubmit={salvar}>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Tipo">
          <NativeSelect value={tipo} onChange={(e) => setTipo(e.target.value as TipoBloco)}>
            {TIPOS.map((t) => (
              <option key={t} value={t}>{ROTULO_BLOCO[t]}</option>
            ))}
          </NativeSelect>
        </Field>
        <Field label="Título (opcional)">
          <Input value={titulo} onChange={(e) => setTitulo(e.target.value)} maxLength={160} />
        </Field>
        {(tipo === "texto" || tipo === "aceite") && (
          <Field label={tipo === "aceite" ? "Texto do termo" : "Texto"} obrigatorio className="sm:col-span-2" dica={tipo === "aceite" ? "A pessoa marca que leu, digita o nome e assina. Fica registrado quem, quando, de onde e qual versão." : undefined}>
            <Textarea value={texto} onChange={(e) => setTexto(e.target.value)} rows={8} />
          </Field>
        )}
        {tipo === "aceite" && (
          <Field label="Versão do termo" dica="Mudou o texto de forma relevante? Suba a versão: quem ainda vai assinar assina a nova.">
            <Input value={versao} onChange={(e) => setVersao(e.target.value)} maxLength={20} />
          </Field>
        )}
        {(tipo === "video" || tipo === "link") && (
          <>
            <Field label={tipo === "video" ? "Link do vídeo (YouTube, Vimeo...)" : "Link"} obrigatorio={tipo === "link"} className="sm:col-span-2">
              <Input value={url} onChange={(e) => setUrl(e.target.value)} placeholder="https://" />
            </Field>
            {tipo === "link" && (
              <Field label="Texto do botão" className="sm:col-span-2">
                <Input value={rotulo} onChange={(e) => setRotulo(e.target.value)} />
              </Field>
            )}
          </>
        )}
        {tipo === "arquivo" && (
          <Field label="Descrição" className="sm:col-span-2">
            <Input value={descricao} onChange={(e) => setDescricao(e.target.value)} />
          </Field>
        )}
        {aceitaArquivo && (
          <Field label={tipo === "video" ? "Ou envie o arquivo do vídeo" : "Arquivo"} className="sm:col-span-2" dica="Fica guardado na pasta do escritório. Até 500 MB.">
            <div className="flex flex-wrap items-center gap-2">
              <input ref={inputArq} type="file" className="hidden" onChange={(e) => setArquivo(e.target.files?.[0] ?? null)} accept={tipo === "video" ? "video/*" : undefined} />
              <Button type="button" variant="outline" onClick={() => inputArq.current?.click()}><Upload /> Escolher arquivo</Button>
              <span className="text-sm text-muted-foreground">{arquivo?.name ?? bloco?.arquivo_nome ?? "Nenhum arquivo"}</span>
            </div>
          </Field>
        )}
        {tipo === "checklist" && (
          <Field label="Itens (um por linha)" obrigatorio className="sm:col-span-2">
            <Textarea value={itens} onChange={(e) => setItens(e.target.value)} rows={6} />
          </Field>
        )}
        {tipo === "flashcards" && (
          <Field label="Cartões (um por linha: frente | verso)" obrigatorio className="sm:col-span-2">
            <Textarea value={cartoes} onChange={(e) => setCartoes(e.target.value)} rows={6} placeholder="O que é dado sensível? | Origem racial, saúde, biometria..." />
          </Field>
        )}
      </div>
      {salvando && arquivo && <p className="mt-3 inline-flex items-center gap-2 text-xs text-muted-foreground"><Loader2 className="size-3 animate-spin" /> Enviando o arquivo…</p>}
    </FormDialog>
  );
}

function PerguntaDialog({ cursoId, caminho, pergunta, modulos, onClose }: { cursoId: number; caminho: string; pergunta?: PerguntaOut; modulos: ModuloOut[] | null; onClose: () => void }) {
  const [f, setF] = useState<PerguntaIn>(
    pergunta
      ? { enunciado: pergunta.enunciado, tipo: pergunta.tipo, explicacao: pergunta.explicacao, modulo_id: pergunta.modulo_id, ativa: pergunta.ativa, alternativas: pergunta.alternativas.map((a) => ({ texto: a.texto, correta: a.correta })) }
      : { enunciado: "", tipo: "multipla", explicacao: "", modulo_id: null, ativa: true, alternativas: [{ texto: "", correta: true }, { texto: "", correta: false }, { texto: "", correta: false }] },
  );
  const acao = useAcao(cursoId);
  const mudarTipo = (tipo: "multipla" | "vf") =>
    setF((x) => ({ ...x, tipo, alternativas: tipo === "vf" ? [{ texto: "Verdadeiro", correta: true }, { texto: "Falso", correta: false }] : x.alternativas }));
  return (
    <FormDialog
      open
      onOpenChange={(o) => !o && onClose()}
      titulo={pergunta ? "Editar pergunta" : "Nova pergunta"}
      descricao={modulos ? "Questão do banco da prova final." : "Pergunta do quiz de fixação da aula."}
      largura="lg"
      salvando={acao.isPending}
      onSubmit={(e) => {
        e.preventDefault();
        const body = { ...f, explicacao: f.explicacao || null, alternativas: f.alternativas.filter((a) => a.texto.trim()) };
        acao.mutate(() => (pergunta ? api.put(`${BASE}/perguntas/${pergunta.id}`, body) : api.post(caminho, body)), { onSuccess: onClose });
      }}
    >
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Enunciado" obrigatorio className="sm:col-span-2">
          <Textarea value={f.enunciado} onChange={(e) => setF({ ...f, enunciado: e.target.value })} rows={3} required />
        </Field>
        <Field label="Tipo">
          <NativeSelect value={f.tipo} onChange={(e) => mudarTipo(e.target.value as "multipla" | "vf")}>
            <option value="multipla">Múltipla escolha</option>
            <option value="vf">Verdadeiro ou falso</option>
          </NativeSelect>
        </Field>
        {modulos ? (
          <Field label="Módulo" dica="Usado no sorteio proporcional.">
            <NativeSelect value={f.modulo_id ?? ""} onChange={(e) => setF({ ...f, modulo_id: e.target.value ? Number(e.target.value) : null })}>
              <option value="">—</option>
              {modulos.map((m) => (
                <option key={m.id} value={m.id}>{m.titulo}</option>
              ))}
            </NativeSelect>
          </Field>
        ) : (
          <span />
        )}
        <div className="sm:col-span-2">
          <p className="mb-2 text-[13px] text-foreground/80">Alternativas (marque a correta)</p>
          <div className="space-y-2">
            {f.alternativas.map((a, i) => (
              <div key={i} className="flex items-center gap-2">
                <input
                  type="radio"
                  name="correta"
                  checked={a.correta}
                  onChange={() => setF({ ...f, alternativas: f.alternativas.map((x, j) => ({ ...x, correta: i === j })) })}
                  aria-label="Correta"
                  className="size-4 accent-[var(--brand)]"
                />
                <Input value={a.texto} disabled={f.tipo === "vf"} onChange={(e) => setF({ ...f, alternativas: f.alternativas.map((x, j) => (i === j ? { ...x, texto: e.target.value } : x)) })} className="h-9" />
                {f.tipo === "multipla" && f.alternativas.length > 2 && (
                  <Button type="button" size="icon-sm" variant="ghost" aria-label="Remover" onClick={() => setF({ ...f, alternativas: f.alternativas.filter((_, j) => j !== i) })}><Trash2 /></Button>
                )}
              </div>
            ))}
            {f.tipo === "multipla" && f.alternativas.length < 6 && (
              <Button type="button" size="xs" variant="outline" onClick={() => setF({ ...f, alternativas: [...f.alternativas, { texto: "", correta: false }] })}><Plus /> Alternativa</Button>
            )}
          </div>
        </div>
        <Field label="Explicação" className="sm:col-span-2" dica="Aparece depois da resposta (e no resultado da prova, nas que a pessoa errou).">
          <Textarea value={f.explicacao ?? ""} onChange={(e) => setF({ ...f, explicacao: e.target.value })} rows={2} />
        </Field>
        <label className="flex items-center gap-2 text-sm sm:col-span-2">
          <Checkbox checked={f.ativa} onCheckedChange={(v) => setF({ ...f, ativa: !!v })} /> Ativa
        </label>
      </div>
    </FormDialog>
  );
}
