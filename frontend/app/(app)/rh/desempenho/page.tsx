"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Award, FileDown, Lock, MessageSquareHeart, MoreHorizontal, Pencil, Play, Plus, Star, Target, Trash2, UserCog } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { ConfirmDialog } from "@/components/mayacorp/confirm-dialog";
import { Segmented, TableCard, TableSkeleton, Toolbar } from "@/components/mayacorp/data-table";
import { EmptyState } from "@/components/mayacorp/empty-state";
import { Field, NativeSelect } from "@/components/mayacorp/form";
import { FormDialog } from "@/components/mayacorp/form-dialog";
import { KpiCard } from "@/components/mayacorp/kpi-card";
import { PageHeader } from "@/components/mayacorp/page-header";
import { SemAcesso } from "@/components/mayacorp/sem-acesso";
import { Pill, StatusBadge } from "@/components/mayacorp/status-badge";
import { AvaliacaoDialog, type ModoAvaliacao } from "@/components/rh_ponto/avaliacao";
import { usePessoas } from "@/components/rh_ponto/comum";
import { FeedbackDialog } from "@/components/rh_ponto/meu";
import { Button } from "@/components/ui/button";
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from "@/components/ui/dropdown-menu";
import { Input } from "@/components/ui/input";
import { Progress } from "@/components/ui/progress";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { api, baixar } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { data as fmtData } from "@/lib/format";
import {
  type AvaliacaoResumo,
  type CicloOut,
  type CompetenciaOut,
  type FeedbackOut,
  type MetaOut,
  PESO_META,
  type StatusAvaliacao,
  TOM_AVALIACAO,
} from "@/lib/rh_ponto";

const TOM_CICLO = { rascunho: "neutral", aberto: "success", encerrado: "info" } as const;
const ROTULO_CICLO = { rascunho: "Rascunho", aberto: "Aberto", encerrado: "Encerrado" } as const;
const inval = (qc: ReturnType<typeof useQueryClient>) => qc.invalidateQueries({ queryKey: ["rh-desempenho"] });

type CicloForm = { id: number; nome: string; inicio: string; fim: string; prazo_auto: string; prazo_gestor: string; competencia_ids: number[]; incluir_metas: boolean; status?: CicloOut["status"] };

function CicloDialog({ ciclo, onClose, competencias }: { ciclo: CicloForm | null; onClose: () => void; competencias: CompetenciaOut[] }) {
  const qc = useQueryClient();
  const [f, setF] = useState<CicloForm | null>(null);
  if (ciclo && (!f || f.id !== ciclo.id)) setF(ciclo);
  const salvar = useMutation({
    mutationFn: () => {
      const { id, status: _s, ...corpo } = f!;
      void _s;
      return id ? api.put(`/rh/desempenho/ciclos/${id}`, corpo) : api.post("/rh/desempenho/ciclos", corpo);
    },
    onSuccess: () => {
      toast.success("Ciclo salvo");
      inval(qc);
      setF(null);
      onClose();
    },
  });
  const ativas = competencias.filter((c) => c.ativo);
  return (
    <FormDialog
      open={!!ciclo}
      onOpenChange={(o) => {
        if (!o) {
          setF(null);
          onClose();
        }
      }}
      titulo={ciclo?.id ? "Editar ciclo" : "Novo ciclo de avaliação"}
      descricao="O ciclo nasce como rascunho. Ao abrir, cada colaborador ativo ganha a sua avaliação (avaliador = gestor da ficha; sem gestor, o RH)."
      onSubmit={(e) => {
        e.preventDefault();
        salvar.mutate();
      }}
      salvando={salvar.isPending}
      largura="lg"
    >
      {f && (
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Nome" obrigatorio className="sm:col-span-2" dica="Ex.: 2026/2">
            <Input value={f.nome} maxLength={60} onChange={(e) => setF({ ...f, nome: e.target.value })} required />
          </Field>
          <Field label="Início" obrigatorio>
            <Input type="date" value={f.inicio} onChange={(e) => setF({ ...f, inicio: e.target.value })} required />
          </Field>
          <Field label="Fim" obrigatorio>
            <Input type="date" value={f.fim} onChange={(e) => setF({ ...f, fim: e.target.value })} required />
          </Field>
          <Field label="Prazo da autoavaliação" obrigatorio>
            <Input type="date" value={f.prazo_auto} onChange={(e) => setF({ ...f, prazo_auto: e.target.value })} required />
          </Field>
          <Field label="Prazo do gestor" obrigatorio>
            <Input type="date" value={f.prazo_gestor} onChange={(e) => setF({ ...f, prazo_gestor: e.target.value })} required />
          </Field>
          <Field label="Competências avaliadas" className="sm:col-span-2" dica={f.status === "aberto" ? "Ciclo aberto: as competências não mudam mais." : "Nenhuma marcada = todas as ativas."}>
            <div className="flex flex-wrap gap-1.5">
              {ativas.map((c) => {
                const on = f.competencia_ids.includes(c.id);
                return (
                  <Button
                    key={c.id}
                    type="button"
                    size="sm"
                    variant={on ? "default" : "outline"}
                    aria-pressed={on}
                    disabled={f.status === "aberto"}
                    onClick={() => setF({ ...f, competencia_ids: on ? f.competencia_ids.filter((x) => x !== c.id) : [...f.competencia_ids, c.id] })}
                  >
                    {c.nome}
                  </Button>
                );
              })}
              {ativas.length === 0 && <p className="text-sm text-muted-foreground">Cadastre as competências na aba Competências.</p>}
            </div>
          </Field>
          <label className="flex items-center gap-2 text-sm sm:col-span-2">
            <input type="checkbox" checked={f.incluir_metas} onChange={(e) => setF({ ...f, incluir_metas: e.target.checked })} /> Revisar as metas do colaborador na avaliação
          </label>
        </div>
      )}
    </FormDialog>
  );
}

function AvaliacoesDoCiclo({ ciclo, podeEditar }: { ciclo: CicloOut; podeEditar: boolean }) {
  const qc = useQueryClient();
  const pessoas = usePessoas();
  const [status, setStatus] = useState<"" | StatusAvaliacao>("");
  const [aberta, setAberta] = useState<{ id: number; modo: ModoAvaliacao } | null>(null);
  const [trocar, setTrocar] = useState<{ a: AvaliacaoResumo; avaliador: string } | null>(null);
  const q = useQuery({
    queryKey: ["rh-desempenho", "avaliacoes", ciclo.id, status],
    queryFn: () => api.get<AvaliacaoResumo[]>(`/rh/desempenho/ciclos/${ciclo.id}/avaliacoes`, { status: status || undefined }),
  });
  const salvarAvaliador = useMutation({
    mutationFn: () => api.put(`/rh/desempenho/avaliacoes/${trocar!.a.id}/avaliador`, { avaliador_id: trocar!.avaliador ? Number(trocar!.avaliador) : null }),
    onSuccess: () => {
      toast.success("Avaliador trocado");
      setTrocar(null);
      inval(qc);
    },
  });
  return (
    <TableCard>
      <Toolbar>
        <Segmented
          value={status}
          onChange={setStatus}
          opcoes={[
            { value: "", label: "Todas" },
            { value: "pendente_auto", label: "Autoavaliação" },
            { value: "pendente_gestor", label: "Gestor" },
            { value: "concluida", label: "Concluídas" },
          ]}
        />
        <Button variant="outline" size="sm" onClick={() => baixar(`/rh/desempenho/ciclos/${ciclo.id}/exportar`, {}, "avaliacoes.xlsx").catch(() => toast.error("Não foi possível exportar."))}>
          <FileDown /> Exportar Excel
        </Button>
      </Toolbar>
      {!q.data ? (
        <TableSkeleton colunas={5} />
      ) : q.data.length === 0 ? (
        <EmptyState icone={Award} titulo="Nenhuma avaliação aqui" descricao={ciclo.status === "rascunho" ? "Abra o ciclo para gerar as avaliações." : "Troque o filtro."} />
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[720px] text-sm">
            <thead className="border-b bg-muted/40 text-left text-xs text-muted-foreground">
              <tr>
                <th className="px-4 py-2.5 font-medium">Avaliado</th>
                <th className="px-3 py-2.5 font-medium">Avaliador</th>
                <th className="px-3 py-2.5 font-medium">Situação</th>
                <th className="px-3 py-2.5 text-right font-medium">Nota final</th>
                <th className="w-12 px-3 py-2.5" />
              </tr>
            </thead>
            <tbody className="divide-y">
              {q.data.map((a) => (
                <tr key={a.id} className="cursor-pointer hover:bg-accent/50" onClick={() => setAberta({ id: a.id, modo: podeEditar && !a.travada ? "gestor" : "ver" })}>
                  <td className="px-4 py-2.5 font-medium">{a.avaliado}</td>
                  <td className="px-3 py-2.5">{a.avaliador ?? <Pill tom="warning">RH (sem gestor)</Pill>}</td>
                  <td className="px-3 py-2.5">
                    <StatusBadge label={a.status_rotulo} tom={TOM_AVALIACAO[a.status]} />
                  </td>
                  <td className="px-3 py-2.5 text-right font-mono">{a.nota_final != null ? Number(a.nota_final).toFixed(2) : "—"}</td>
                  <td className="px-3 py-2.5" onClick={(e) => e.stopPropagation()}>
                    {podeEditar && !a.travada && (
                      <Button variant="ghost" size="icon-sm" aria-label={`Trocar avaliador de ${a.avaliado}`} onClick={() => setTrocar({ a, avaliador: a.avaliador_id ? String(a.avaliador_id) : "" })}>
                        <UserCog />
                      </Button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <AvaliacaoDialog id={aberta?.id ?? null} modo={aberta?.modo ?? "ver"} base="/rh/desempenho" onOpenChange={(o) => !o && setAberta(null)} />
      <FormDialog
        open={!!trocar}
        onOpenChange={(o) => !o && setTrocar(null)}
        titulo={`Avaliador de ${trocar?.a.avaliado ?? ""}`}
        onSubmit={(e) => {
          e.preventDefault();
          salvarAvaliador.mutate();
        }}
        salvando={salvarAvaliador.isPending}
      >
        {trocar && (
          <Field label="Quem avalia" dica="Vazio = o RH avalia por esta tela.">
            <NativeSelect value={trocar.avaliador} onChange={(e) => setTrocar({ ...trocar, avaliador: e.target.value })}>
              <option value="">RH</option>
              {pessoas.data
                ?.filter((p) => p.id !== trocar.a.avaliado_id)
                .map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.nome}
                  </option>
                ))}
            </NativeSelect>
          </Field>
        )}
      </FormDialog>
    </TableCard>
  );
}

function AbaCiclos({ podeEditar }: { podeEditar: boolean }) {
  const qc = useQueryClient();
  const resumo = useQuery({
    queryKey: ["rh-desempenho", "resumo"],
    queryFn: () => api.get<{ aberto: CicloOut | null; ranking: AvaliacaoResumo[]; ciclos: CicloOut[] }>("/rh/desempenho/resumo"),
  });
  const comps = useQuery({ queryKey: ["rh-desempenho", "competencias"], queryFn: () => api.get<CompetenciaOut[]>("/rh/desempenho/competencias") });
  const [sel, setSel] = useState<number | null>(null);
  const [ed, setEd] = useState<CicloForm | null>(null);
  const [acao, setAcao] = useState<{ c: CicloOut; tipo: "abrir" | "encerrar" | "excluir" } | null>(null);
  const executar = useMutation({
    mutationFn: () =>
      acao!.tipo === "excluir"
        ? api.del(`/rh/desempenho/ciclos/${acao!.c.id}`)
        : api.post<{ criadas?: number; sem_gestor?: string[] }>(`/rh/desempenho/ciclos/${acao!.c.id}/${acao!.tipo}`),
    onSuccess: (r) => {
      const x = r as { criadas?: number; sem_gestor?: string[] } | undefined;
      if (acao!.tipo === "abrir") {
        toast.success(`Ciclo aberto com ${x?.criadas ?? 0} avaliação(ões)`);
        if (x?.sem_gestor?.length) toast.warning(`Sem gestor na ficha (avaliador = RH): ${x.sem_gestor.join(", ")}`);
      } else toast.success(acao!.tipo === "encerrar" ? "Ciclo encerrado" : "Ciclo excluído");
      setAcao(null);
      inval(qc);
    },
  });
  const d = resumo.data;
  const ciclos = d?.ciclos ?? [];
  const atual = ciclos.find((c) => c.id === sel) ?? d?.aberto ?? ciclos[0];
  const hoje = new Date().toISOString().slice(0, 10);
  return (
    <div className="flex flex-col gap-4">
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <KpiCard titulo="Ciclo aberto" valor={d?.aberto?.nome ?? "Nenhum"} icone={Award} carregando={!d} indice={0} />
        <KpiCard titulo="Autoavaliações feitas" valor={d?.aberto ? `${d.aberto.autoavaliadas}/${d.aberto.total}` : "—"} icone={Pencil} carregando={!d} indice={1} />
        <KpiCard titulo="Concluídas" valor={d?.aberto ? `${d.aberto.concluidas}/${d.aberto.total}` : "—"} icone={Lock} carregando={!d} indice={2} />
        <KpiCard titulo="Média do ciclo" valor={d?.aberto?.media != null ? Number(d.aberto.media).toFixed(2) : "—"} icone={Star} carregando={!d} indice={3} />
      </div>
      <TableCard>
        <div className="flex items-center justify-between border-b px-4 py-2.5">
          <span className="text-sm font-semibold">Ciclos</span>
          {podeEditar && (
            <Button size="sm" onClick={() => setEd({ id: 0, nome: "", inicio: hoje, fim: hoje, prazo_auto: hoje, prazo_gestor: hoje, competencia_ids: [], incluir_metas: true })}>
              <Plus /> Novo ciclo
            </Button>
          )}
        </div>
        {!d ? (
          <TableSkeleton colunas={4} />
        ) : ciclos.length === 0 ? (
          <EmptyState icone={Award} titulo="Nenhum ciclo de avaliação" descricao="Cadastre as competências e crie o primeiro ciclo (ex.: semestral)." />
        ) : (
          <div className="divide-y">
            {ciclos.map((c) => (
              <div key={c.id} className={`flex flex-col gap-2 px-4 py-2.5 text-sm sm:flex-row sm:items-center sm:justify-between ${atual?.id === c.id ? "bg-accent/40" : ""}`}>
                <button type="button" className="min-w-0 text-left" onClick={() => setSel(c.id)}>
                  <p className="font-medium">
                    {c.nome} <StatusBadge className="ml-1" label={ROTULO_CICLO[c.status]} tom={TOM_CICLO[c.status]} />
                  </p>
                  <p className="text-xs text-muted-foreground">
                    {fmtData(c.inicio)} a {fmtData(c.fim)} · autoavaliação até {fmtData(c.prazo_auto)} · gestor até {fmtData(c.prazo_gestor)}
                  </p>
                </button>
                <div className="flex items-center gap-3">
                  {c.total > 0 && (
                    <div className="w-36">
                      <Progress value={(c.concluidas / c.total) * 100} />
                      <p className="mt-0.5 text-[11px] text-muted-foreground">
                        {c.concluidas}/{c.total} concluídas
                      </p>
                    </div>
                  )}
                  {podeEditar && c.status !== "encerrado" && (
                    <DropdownMenu>
                      <DropdownMenuTrigger render={<Button variant="ghost" size="icon-sm" aria-label={`Ações do ciclo ${c.nome}`} />}>
                        <MoreHorizontal />
                      </DropdownMenuTrigger>
                      <DropdownMenuContent align="end">
                        <DropdownMenuItem onClick={() => setEd({ ...c })}>
                          <Pencil /> Editar
                        </DropdownMenuItem>
                        {c.status === "rascunho" && (
                          <DropdownMenuItem onClick={() => setAcao({ c, tipo: "abrir" })}>
                            <Play /> Abrir o ciclo
                          </DropdownMenuItem>
                        )}
                        {c.status === "aberto" && (
                          <DropdownMenuItem onClick={() => setAcao({ c, tipo: "encerrar" })}>
                            <Lock /> Encerrar
                          </DropdownMenuItem>
                        )}
                        {c.status === "rascunho" && (
                          <DropdownMenuItem variant="destructive" onClick={() => setAcao({ c, tipo: "excluir" })}>
                            <Trash2 /> Excluir
                          </DropdownMenuItem>
                        )}
                      </DropdownMenuContent>
                    </DropdownMenu>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </TableCard>
      {atual && (
        <div>
          <p className="mb-2 text-sm font-semibold">Avaliações do ciclo {atual.nome}</p>
          <AvaliacoesDoCiclo ciclo={atual} podeEditar={podeEditar} />
        </div>
      )}
      <CicloDialog ciclo={ed} onClose={() => setEd(null)} competencias={comps.data ?? []} />
      <ConfirmDialog
        open={!!acao}
        onOpenChange={(o) => !o && setAcao(null)}
        titulo={acao?.tipo === "abrir" ? `Abrir o ciclo ${acao.c.nome}?` : acao?.tipo === "encerrar" ? `Encerrar o ciclo ${acao.c.nome}?` : `Excluir o ciclo ${acao?.c.nome ?? ""}?`}
        descricao={
          acao?.tipo === "abrir"
            ? "Cada colaborador ativo ganha a sua avaliação e recebe um e-mail para fazer a autoavaliação."
            : acao?.tipo === "encerrar"
              ? "Depois de encerrado, nenhuma avaliação do ciclo muda mais."
              : "O rascunho será apagado."
        }
        confirmar={acao?.tipo === "abrir" ? "Abrir" : acao?.tipo === "encerrar" ? "Encerrar" : "Excluir"}
        destrutivo={acao?.tipo !== "abrir"}
        carregando={executar.isPending}
        onConfirm={() => executar.mutate()}
      />
    </div>
  );
}

function AbaCompetencias({ podeEditar }: { podeEditar: boolean }) {
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["rh-desempenho", "competencias"], queryFn: () => api.get<CompetenciaOut[]>("/rh/desempenho/competencias") });
  const [ed, setEd] = useState<CompetenciaOut | null>(null);
  const salvar = useMutation({
    mutationFn: () => {
      const corpo = { nome: ed!.nome, descricao: ed!.descricao || null, ativo: ed!.ativo };
      return ed!.id ? api.put(`/rh/desempenho/competencias/${ed!.id}`, corpo) : api.post("/rh/desempenho/competencias", corpo);
    },
    onSuccess: () => {
      toast.success("Competência salva");
      setEd(null);
      inval(qc);
    },
  });
  return (
    <TableCard>
      <div className="flex items-center justify-between border-b px-4 py-2.5">
        <span className="text-sm font-semibold">Competências avaliadas</span>
        {podeEditar && (
          <Button size="sm" onClick={() => setEd({ id: 0, nome: "", descricao: "", ativo: true })}>
            <Plus /> Nova competência
          </Button>
        )}
      </div>
      {!q.data ? (
        <TableSkeleton colunas={2} />
      ) : q.data.length === 0 ? (
        <EmptyState icone={Star} titulo="Nenhuma competência" descricao="Ex.: Técnica jurídica, Comunicação com o cliente, Prazos e organização, Trabalho em equipe." />
      ) : (
        <div className="divide-y">
          {q.data.map((c) => (
            <div key={c.id} className={`flex items-center justify-between px-4 py-2.5 text-sm ${c.ativo ? "" : "opacity-60"}`}>
              <div>
                <p className="font-medium">
                  {c.nome} {!c.ativo && <Pill>Inativa</Pill>}
                </p>
                {c.descricao && <p className="text-xs text-muted-foreground">{c.descricao}</p>}
              </div>
              {podeEditar && (
                <Button variant="ghost" size="icon-sm" aria-label={`Editar ${c.nome}`} onClick={() => setEd({ ...c, descricao: c.descricao ?? "" })}>
                  <Pencil />
                </Button>
              )}
            </div>
          ))}
        </div>
      )}
      <FormDialog
        open={!!ed}
        onOpenChange={(o) => !o && setEd(null)}
        titulo={ed?.id ? "Editar competência" : "Nova competência"}
        onSubmit={(e) => {
          e.preventDefault();
          salvar.mutate();
        }}
        salvando={salvar.isPending}
      >
        {ed && (
          <div className="grid gap-4">
            <Field label="Nome" obrigatorio>
              <Input value={ed.nome} maxLength={100} onChange={(e) => setEd({ ...ed, nome: e.target.value })} required />
            </Field>
            <Field label="O que se espera">
              <Input value={ed.descricao ?? ""} maxLength={255} onChange={(e) => setEd({ ...ed, descricao: e.target.value })} />
            </Field>
            <label className="flex items-center gap-2 text-sm">
              <input type="checkbox" checked={ed.ativo} onChange={(e) => setEd({ ...ed, ativo: e.target.checked })} /> Ativa (entra nos próximos ciclos)
            </label>
          </div>
        )}
      </FormDialog>
    </TableCard>
  );
}

function AbaMetas() {
  const pessoas = usePessoas();
  const [uid, setUid] = useState("");
  const [feedback, setFeedback] = useState(false);
  const metas = useQuery({ queryKey: ["rh-desempenho", "metas", uid], queryFn: () => api.get<MetaOut[]>("/rh/desempenho/metas", { usuario_id: uid || undefined }) });
  const fbs = useQuery({ queryKey: ["rh-desempenho", "feedbacks", uid], queryFn: () => api.get<FeedbackOut[]>("/rh/desempenho/feedbacks", { usuario_id: uid || undefined }) });
  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center gap-2">
        <NativeSelect aria-label="Colaborador" className="w-64" value={uid} onChange={(e) => setUid(e.target.value)}>
          <option value="">Todos os colaboradores</option>
          {pessoas.data?.map((p) => (
            <option key={p.id} value={p.id}>
              {p.nome}
            </option>
          ))}
        </NativeSelect>
        <Button variant="outline" size="sm" onClick={() => setFeedback(true)}>
          <MessageSquareHeart /> Dar feedback
        </Button>
      </div>
      <div className="grid gap-4 lg:grid-cols-2">
        <TableCard>
          <div className="border-b px-4 py-2.5 text-sm font-semibold">Metas</div>
          {!metas.data ? (
            <TableSkeleton colunas={2} />
          ) : metas.data.length === 0 ? (
            <EmptyState icone={Target} titulo="Sem metas" descricao="As metas são criadas pelo colaborador ou pelo gestor no Meu RH." className="py-8" />
          ) : (
            <div className="divide-y">
              {metas.data.map((m) => (
                <div key={m.id} className="px-4 py-2.5 text-sm">
                  <div className="flex items-center justify-between gap-2">
                    <p className="font-medium">{m.titulo}</p>
                    <span className="font-mono text-xs">{m.progresso}%</span>
                  </div>
                  <p className="text-xs text-muted-foreground">
                    {m.usuario} · {PESO_META[m.peso]}
                    {m.prazo && ` · até ${fmtData(m.prazo)}`} · {m.status === "concluida" ? "Concluída" : m.status === "cancelada" ? "Cancelada" : "Em andamento"}
                  </p>
                  <Progress className="mt-1.5" value={m.progresso} />
                </div>
              ))}
            </div>
          )}
        </TableCard>
        <TableCard>
          <div className="border-b px-4 py-2.5 text-sm font-semibold">Feedbacks</div>
          {!fbs.data ? (
            <TableSkeleton colunas={2} />
          ) : fbs.data.length === 0 ? (
            <EmptyState icone={MessageSquareHeart} titulo="Sem feedbacks" descricao="Reconhecimentos e feedbacks construtivos registrados pela equipe." className="py-8" />
          ) : (
            <div className="divide-y">
              {fbs.data.map((f) => (
                <div key={f.id} className="px-4 py-2.5 text-sm">
                  <p className="text-xs text-muted-foreground">
                    {fmtData(f.data)} · {f.de} → {f.para} · {f.tipo === "reconhecimento" ? "Reconhecimento" : "Construtivo"}
                    {!f.visivel && " · privado"}
                  </p>
                  <p className="whitespace-pre-wrap">{f.texto}</p>
                </div>
              ))}
            </div>
          )}
        </TableCard>
      </div>
      <FeedbackDialog aberto={feedback} onOpenChange={setFeedback} />
    </div>
  );
}

export default function DesempenhoPage() {
  const { pode } = useAuth();
  if (!pode("rh_desempenho.ver")) return <SemAcesso />;
  const podeEditar = pode("rh_desempenho.editar");
  return (
    <div>
      <PageHeader
        titulo="Avaliação de desempenho"
        descricao="Ciclos, competências, autoavaliação e avaliação do gestor, metas e feedback."
        icone={Award}
        migalhas={[{ label: "RH", href: "/rh" }, { label: "Desempenho" }]}
      />
      <Tabs defaultValue="ciclos">
        <TabsList className="mb-4">
          <TabsTrigger value="ciclos">Ciclos e avaliações</TabsTrigger>
          <TabsTrigger value="competencias">Competências</TabsTrigger>
          <TabsTrigger value="metas">Metas e feedback</TabsTrigger>
        </TabsList>
        <TabsContent value="ciclos">
          <AbaCiclos podeEditar={podeEditar} />
        </TabsContent>
        <TabsContent value="competencias">
          <AbaCompetencias podeEditar={podeEditar} />
        </TabsContent>
        <TabsContent value="metas">
          <AbaMetas />
        </TabsContent>
      </Tabs>
    </div>
  );
}
