"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowDown, ArrowUp, Ban, Check, ClipboardCheck, Minus, Pencil, Plus, RotateCcw, Trash2 } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { ConfirmDialog } from "@/components/mayacorp/confirm-dialog";
import { linhaClicavel, Segmented, TableCard, TableSkeleton, Toolbar } from "@/components/mayacorp/data-table";
import { EmptyState } from "@/components/mayacorp/empty-state";
import { Field, NativeSelect } from "@/components/mayacorp/form";
import { FormDialog } from "@/components/mayacorp/form-dialog";
import { PageHeader } from "@/components/mayacorp/page-header";
import { SemAcesso } from "@/components/mayacorp/sem-acesso";
import { Pill } from "@/components/mayacorp/status-badge";
import { usePessoasRH } from "@/components/rh_ausencias/comum";
import { IconeItem } from "@/components/rh_ausencias/da-pessoa";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Progress } from "@/components/ui/progress";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { data } from "@/lib/format";
import {
  type ItemChecklist,
  type ItemModelo,
  type ModeloChecklist,
  type PessoaRH,
  type ProcessoOut,
  type ResponsavelTipo,
  ROTULO_PROCESSO,
  ROTULO_RESPONSAVEL,
  type TipoProcesso,
} from "@/lib/rh_ausencias";
import { cn } from "@/lib/utils";

export default function OnboardingPage() {
  const { pode } = useAuth();
  const podeVer = pode("rh_onboarding.ver");
  const podeEditar = pode("rh_onboarding.editar");
  const [status, setStatus] = useState<"andamento" | "concluido" | "cancelado" | "todos">("andamento");
  const [iniciar, setIniciar] = useState(false);
  const [aberto, setAberto] = useState<number | null>(null);
  const pessoas = usePessoasRH("/rh/onboarding", podeVer, true);
  const modelos = useQuery({ queryKey: ["rh-aus", "onb-modelos"], queryFn: () => api.get<ModeloChecklist[]>("/rh/onboarding/modelos"), enabled: podeVer });
  const lista = useQuery({
    queryKey: ["rh-aus", "onb-processos", status],
    queryFn: () => api.get<ProcessoOut[]>("/rh/onboarding/processos", { status }),
    enabled: podeVer,
  });
  const atrasados = useQuery({ queryKey: ["rh-aus", "onb-atrasados"], queryFn: () => api.get<ItemChecklist[]>("/rh/onboarding/atrasados"), enabled: podeVer });
  if (!podeVer) return <SemAcesso titulo="Onboarding" />;
  const procs = lista.data ?? [];

  return (
    <div>
      <PageHeader
        titulo="Onboarding e desligamento"
        descricao="Checklists de admissão e de saída, com responsável e prazo por item."
        icone={ClipboardCheck}
        migalhas={[{ label: "RH", href: "/rh" }, { label: "Onboarding" }]}
        acoes={podeEditar && <Button onClick={() => setIniciar(true)}><Plus /> Iniciar checklist</Button>}
      />
      <Tabs defaultValue="checklists">
        <TabsList>
          <TabsTrigger value="checklists">Checklists</TabsTrigger>
          <TabsTrigger value="modelos">Modelos</TabsTrigger>
          <TabsTrigger value="config">Responsáveis</TabsTrigger>
        </TabsList>
        <TabsContent value="checklists" className="mt-4 space-y-4">
          {!!atrasados.data?.length && (
            <TableCard className="border-danger/30">
              <h3 className="border-b px-4 py-3 text-sm font-semibold text-danger-ink">{atrasados.data.length} item(ns) atrasado(s)</h3>
              <ul className="divide-y">
                {atrasados.data.slice(0, 8).map((i) => (
                  <li key={i.id} className={cn("flex items-center justify-between gap-3 px-4 py-2 text-sm", linhaClicavel)} onClick={() => setAberto(i.processo_id)}>
                    <span className="truncate">{i.titulo} <span className="text-muted-foreground">· {i.colaborador_nome}</span></span>
                    <span className="shrink-0 text-xs text-muted-foreground">{i.responsavel_nome ?? "—"} · {data(i.prazo)}</span>
                  </li>
                ))}
              </ul>
            </TableCard>
          )}
          <TableCard>
            <Toolbar>
              <Segmented
                value={status}
                onChange={setStatus}
                opcoes={[
                  { value: "andamento", label: "Em andamento" },
                  { value: "concluido", label: "Concluídos" },
                  { value: "cancelado", label: "Cancelados" },
                  { value: "todos", label: "Todos" },
                ]}
              />
            </Toolbar>
            {lista.isPending ? (
              <TableSkeleton colunas={5} />
            ) : !procs.length ? (
              <EmptyState
                icone={ClipboardCheck}
                titulo="Nenhum checklist"
                descricao="Inicie a integração de quem está chegando ou o desligamento de quem está saindo."
                acao={podeEditar && status === "andamento" && <Button onClick={() => setIniciar(true)}><Plus /> Iniciar checklist</Button>}
              />
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full min-w-[760px] text-sm">
                  <thead className="border-b bg-muted/40 text-left text-xs text-muted-foreground">
                    <tr>
                      <th className="px-4 py-2.5 font-medium">Colaborador</th>
                      <th className="px-3 py-2.5 font-medium">Checklist</th>
                      <th className="px-3 py-2.5 font-medium">Referência</th>
                      <th className="w-48 px-3 py-2.5 font-medium">Progresso</th>
                      <th className="px-3 py-2.5 font-medium">Situação</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y">
                    {procs.map((p) => (
                      <tr key={p.id} className={linhaClicavel} onClick={() => setAberto(p.id)}>
                        <td className="px-4 py-3 font-medium">{p.usuario_nome}</td>
                        <td className="px-3 py-3">
                          {p.nome}
                          <p className="text-[11px] text-muted-foreground">{ROTULO_PROCESSO[p.tipo]}</p>
                        </td>
                        <td className="px-3 py-3 tabular-nums">{data(p.data_referencia)}</td>
                        <td className="px-3 py-3">
                          <Progress value={p.progresso} />
                          <p className="mt-1 text-[11px] text-muted-foreground">{p.progresso}% de {p.total_itens} itens</p>
                        </td>
                        <td className="px-3 py-3">
                          {p.status === "andamento" ? (
                            p.atrasados ? <Pill tom="danger">{p.atrasados} atrasado(s)</Pill> : <Pill tom="info">Em andamento</Pill>
                          ) : (
                            <Pill tom={p.status === "concluido" ? "success" : "neutral"}>{p.status === "concluido" ? "Concluído" : "Cancelado"}</Pill>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </TableCard>
        </TabsContent>
        <TabsContent value="modelos" className="mt-4">
          <Modelos modelos={modelos.data ?? []} pessoas={pessoas.data ?? []} podeEditar={podeEditar} />
        </TabsContent>
        <TabsContent value="config" className="mt-4">
          <Responsaveis pessoas={pessoas.data ?? []} podeEditar={podeEditar} />
        </TabsContent>
      </Tabs>
      <IniciarDialog open={iniciar} onOpenChange={setIniciar} modelos={(modelos.data ?? []).filter((m) => m.ativo)} pessoas={pessoas.data ?? []} onIniciado={setAberto} />
      <ProcessoDialog id={aberto} onOpenChange={(o) => !o && setAberto(null)} pessoas={pessoas.data ?? []} podeEditar={podeEditar} />
    </div>
  );
}

function IniciarDialog({ open, onOpenChange, modelos, pessoas, onIniciado }: {
  open: boolean;
  onOpenChange: (o: boolean) => void;
  modelos: ModeloChecklist[];
  pessoas: PessoaRH[];
  onIniciado: (id: number) => void;
}) {
  const qc = useQueryClient();
  const [f, setF] = useState({ usuario_id: 0, modelo_id: 0, data_referencia: "" });
  const salvar = useMutation({
    mutationFn: () => api.post<ProcessoOut>("/rh/onboarding/processos", { ...f, data_referencia: f.data_referencia || null }),
    onSuccess: (p) => {
      toast.success(`Checklist iniciado com ${p.total_itens} itens. Os responsáveis foram avisados por e-mail.`);
      qc.invalidateQueries({ queryKey: ["rh-aus"] });
      setF({ usuario_id: 0, modelo_id: 0, data_referencia: "" });
      onOpenChange(false);
      onIniciado(p.id);
    },
  });
  const modelo = modelos.find((m) => m.id === f.modelo_id);
  return (
    <FormDialog
      open={open}
      onOpenChange={onOpenChange}
      titulo="Iniciar checklist"
      salvando={salvar.isPending}
      rotuloSalvar="Iniciar"
      onSubmit={(e) => {
        e.preventDefault();
        if (!f.usuario_id || !f.modelo_id) return toast.error("Escolha o colaborador e o modelo.");
        salvar.mutate();
      }}
    >
      <div className="grid gap-4">
        <Field label="Colaborador" obrigatorio>
          <NativeSelect value={f.usuario_id || ""} onChange={(e) => setF({ ...f, usuario_id: Number(e.target.value) })}>
            <option value="">Escolha…</option>
            {pessoas.map((p) => <option key={p.id} value={p.id}>{p.nome}{p.ativo ? "" : " (inativo)"}</option>)}
          </NativeSelect>
        </Field>
        <Field label="Modelo" obrigatorio>
          <NativeSelect value={f.modelo_id || ""} onChange={(e) => setF({ ...f, modelo_id: Number(e.target.value) })}>
            <option value="">Escolha…</option>
            {modelos.map((m) => <option key={m.id} value={m.id}>{m.nome} · {ROTULO_PROCESSO[m.tipo]}{m.cargo_nome ? ` · ${m.cargo_nome}` : ""}</option>)}
          </NativeSelect>
        </Field>
        <Field label={modelo?.tipo === "desligamento" ? "Data do desligamento" : "Data de referência"} dica={modelo?.tipo === "desligamento" ? "Vazio = hoje." : "Vazio = a data de admissão da ficha (ou hoje)."}>
          <Input type="date" value={f.data_referencia} onChange={(e) => setF({ ...f, data_referencia: e.target.value })} />
        </Field>
      </div>
    </FormDialog>
  );
}

function ProcessoDialog({ id, onOpenChange, pessoas, podeEditar }: { id: number | null; onOpenChange: (o: boolean) => void; pessoas: PessoaRH[]; podeEditar: boolean }) {
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["rh-aus", "onb-processo", id], queryFn: () => api.get<ProcessoOut>(`/rh/onboarding/processos/${id}`), enabled: !!id });
  const [cancelar, setCancelar] = useState(false);
  const [editando, setEditando] = useState<ItemChecklist | null>(null);
  const atualizar = () => qc.invalidateQueries({ queryKey: ["rh-aus"] });
  const marcar = useMutation({
    mutationFn: ({ item, acao, observacao }: { item: number; acao: string; observacao?: string }) =>
      api.post(`/rh/onboarding/itens/${item}/${acao}`, { observacao: observacao ?? null }),
    onSuccess: atualizar,
  });
  const processo = useMutation({
    mutationFn: (acao: "concluir" | "cancelar") => api.post<ProcessoOut>(`/rh/onboarding/processos/${id}/${acao}`),
    onSuccess: (p) => {
      toast.success(p.status === "concluido" ? "Checklist concluído." : "Checklist cancelado.");
      setCancelar(false);
      atualizar();
    },
  });
  const editarItem = useMutation({
    mutationFn: (it: ItemChecklist) => api.put(`/rh/onboarding/itens/${it.id}`, { responsavel_id: it.responsavel_id, prazo: it.prazo }),
    onSuccess: () => {
      setEditando(null);
      atualizar();
    },
  });
  const p = q.data;
  const ativo = p?.status === "andamento" && podeEditar;
  return (
    <Dialog open={!!id} onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[92dvh] overflow-y-auto sm:max-w-3xl">
        <DialogHeader>
          <DialogTitle>{p ? `${p.nome} · ${p.usuario_nome}` : "Checklist"}</DialogTitle>
          {p && <DialogDescription>{ROTULO_PROCESSO[p.tipo]} · referência {data(p.data_referencia)} · {p.progresso}% feito</DialogDescription>}
        </DialogHeader>
        {p && (
          <div className="space-y-3">
            <Progress value={p.progresso} />
            <ul className="divide-y rounded-xl border">
              {p.itens.map((i) => (
                <li key={i.id} className="flex flex-wrap items-center gap-3 px-3 py-2.5">
                  <IconeItem status={i.status} />
                  <div className="min-w-0 flex-1">
                    <p className={cn("text-sm", i.status !== "pendente" && "text-muted-foreground line-through")}>
                      {i.titulo} {!i.obrigatorio && <span className="text-[11px] text-muted-foreground no-underline">(opcional)</span>}
                    </p>
                    <p className={cn("text-xs text-muted-foreground", i.atrasado && "text-danger-ink")}>
                      {i.responsavel_nome ?? "Sem responsável"} · até {data(i.prazo)}
                      {i.concluido_por_nome && ` · feito por ${i.concluido_por_nome}`}
                      {i.observacao && ` · ${i.observacao}`}
                    </p>
                  </div>
                  {ativo && (
                    <div className="flex gap-1">
                      {i.status === "pendente" ? (
                        <>
                          <Button size="sm" variant="outline" onClick={() => marcar.mutate({ item: i.id, acao: "concluir" })}><Check /> Feito</Button>
                          <Button
                            size="sm"
                            variant="ghost"
                            title="Não se aplica"
                            onClick={() => {
                              const obs = i.obrigatorio ? window.prompt("Por que este item não se aplica?") : "";
                              if (obs === null || (i.obrigatorio && !obs.trim())) return;
                              marcar.mutate({ item: i.id, acao: "nao-aplica", observacao: obs ?? undefined });
                            }}
                          >
                            <Minus />
                          </Button>
                          <Button size="icon-sm" variant="ghost" aria-label="Alterar responsável e prazo" onClick={() => setEditando(i)}><Pencil /></Button>
                        </>
                      ) : (
                        <Button size="sm" variant="ghost" onClick={() => marcar.mutate({ item: i.id, acao: "reabrir" })}><RotateCcw /> Reabrir</Button>
                      )}
                    </div>
                  )}
                </li>
              ))}
            </ul>
            {ativo && (
              <div className="flex justify-end gap-2">
                <Button variant="outline" onClick={() => setCancelar(true)}><Ban /> Cancelar checklist</Button>
                <Button disabled={!p.pode_concluir || processo.isPending} title={p.pode_concluir ? undefined : "Ainda há itens obrigatórios pendentes"} onClick={() => processo.mutate("concluir")}>
                  <Check /> Concluir
                </Button>
              </div>
            )}
          </div>
        )}
        <ConfirmDialog
          open={cancelar}
          onOpenChange={setCancelar}
          titulo="Cancelar o checklist?"
          descricao="Os itens ficam como estão, só para consulta."
          confirmar="Cancelar checklist"
          destrutivo
          carregando={processo.isPending}
          onConfirm={() => processo.mutate("cancelar")}
        />
        <FormDialog
          open={!!editando}
          onOpenChange={(o) => !o && setEditando(null)}
          titulo={editando?.titulo ?? ""}
          salvando={editarItem.isPending}
          onSubmit={(e) => {
            e.preventDefault();
            if (editando) editarItem.mutate(editando);
          }}
        >
          {editando && (
            <div className="grid gap-4 sm:grid-cols-2">
              <Field label="Responsável">
                <NativeSelect value={editando.responsavel_id ?? ""} onChange={(e) => setEditando({ ...editando, responsavel_id: Number(e.target.value) || null })}>
                  <option value="">Ninguém</option>
                  {pessoas.filter((x) => x.ativo).map((x) => <option key={x.id} value={x.id}>{x.nome}</option>)}
                </NativeSelect>
              </Field>
              <Field label="Prazo">
                <Input type="date" value={editando.prazo} onChange={(e) => setEditando({ ...editando, prazo: e.target.value })} />
              </Field>
            </div>
          )}
        </FormDialog>
      </DialogContent>
    </Dialog>
  );
}

const ITEM_VAZIO: ItemModelo = { titulo: "", descricao: null, responsavel_tipo: "rh", responsavel_id: null, prazo_dias: 0, obrigatorio: true };

function Modelos({ modelos, pessoas, podeEditar }: { modelos: ModeloChecklist[]; pessoas: PessoaRH[]; podeEditar: boolean }) {
  const qc = useQueryClient();
  const cargos = useQuery({ queryKey: ["rh-aus", "onb-cargos"], queryFn: () => api.get<{ id: number; nome: string }[]>("/rh/onboarding/cargos") });
  const [dlg, setDlg] = useState<{ id: number | null; nome: string; tipo: TipoProcesso; cargo_id: number | null; ativo: boolean; itens: ItemModelo[] } | null>(null);
  const [excluir, setExcluir] = useState<ModeloChecklist | null>(null);
  const salvar = useMutation({
    mutationFn: () => {
      const { id, ...body } = dlg!;
      return id ? api.put(`/rh/onboarding/modelos/${id}`, body) : api.post("/rh/onboarding/modelos", body);
    },
    onSuccess: () => {
      toast.success("Modelo salvo. Checklists já iniciados não mudam.");
      setDlg(null);
      qc.invalidateQueries({ queryKey: ["rh-aus"] });
    },
  });
  const remover = useMutation({
    mutationFn: (id: number) => api.del<{ mensagem: string }>(`/rh/onboarding/modelos/${id}`),
    onSuccess: (r) => {
      toast.success(r.mensagem);
      setExcluir(null);
      qc.invalidateQueries({ queryKey: ["rh-aus"] });
    },
  });
  const setItem = (n: number, it: Partial<ItemModelo>) => setDlg(dlg && { ...dlg, itens: dlg.itens.map((x, j) => (j === n ? { ...x, ...it } : x)) });
  const mover = (n: number, d: -1 | 1) => {
    if (!dlg) return;
    const itens = [...dlg.itens];
    const [x] = itens.splice(n, 1);
    itens.splice(n + d, 0, x);
    setDlg({ ...dlg, itens });
  };
  return (
    <TableCard>
      <Toolbar>
        <p className="text-xs text-muted-foreground">O prazo de cada item conta da data de referência (admissão ou desligamento); negativo = antes.</p>
        {podeEditar && (
          <Button className="sm:ml-auto" onClick={() => setDlg({ id: null, nome: "", tipo: "onboarding", cargo_id: null, ativo: true, itens: [{ ...ITEM_VAZIO }] })}>
            <Plus /> Novo modelo
          </Button>
        )}
      </Toolbar>
      <ul className="divide-y">
        {modelos.map((m) => (
          <li key={m.id} className={cn("flex items-center justify-between gap-3 px-4 py-3", !m.ativo && "opacity-50")}>
            <div className="min-w-0">
              <p className="font-medium">{m.nome}</p>
              <p className="text-xs text-muted-foreground">
                {ROTULO_PROCESSO[m.tipo]} · {m.itens.length} itens · {m.cargo_nome ?? "qualquer categoria"} · usado {m.em_uso} vez(es)
              </p>
            </div>
            {podeEditar && (
              <div className="flex gap-1">
                <Button variant="ghost" size="icon-sm" aria-label={`Editar ${m.nome}`} onClick={() => setDlg({ id: m.id, nome: m.nome, tipo: m.tipo, cargo_id: m.cargo_id, ativo: m.ativo, itens: m.itens })}><Pencil /></Button>
                <Button variant="ghost" size="icon-sm" aria-label={`Excluir ${m.nome}`} onClick={() => setExcluir(m)}><Trash2 /></Button>
              </div>
            )}
          </li>
        ))}
      </ul>
      <FormDialog
        open={!!dlg}
        onOpenChange={(o) => !o && setDlg(null)}
        titulo={dlg?.id ? "Editar modelo" : "Novo modelo"}
        largura="xl"
        salvando={salvar.isPending}
        onSubmit={(e) => {
          e.preventDefault();
          if (!dlg?.nome.trim()) return toast.error("Informe o nome.");
          if (dlg.itens.some((i) => !i.titulo.trim())) return toast.error("Todo item precisa de título.");
          salvar.mutate();
        }}
      >
        {dlg && (
          <div className="space-y-4">
            <div className="grid gap-3 sm:grid-cols-3">
              <Field label="Nome" obrigatorio>
                <Input value={dlg.nome} onChange={(e) => setDlg({ ...dlg, nome: e.target.value })} />
              </Field>
              <Field label="Tipo">
                <NativeSelect value={dlg.tipo} onChange={(e) => setDlg({ ...dlg, tipo: e.target.value as TipoProcesso })}>
                  <option value="onboarding">Onboarding (admissão)</option>
                  <option value="desligamento">Desligamento</option>
                </NativeSelect>
              </Field>
              <Field label="Categoria do profissional">
                <NativeSelect value={dlg.cargo_id ?? ""} onChange={(e) => setDlg({ ...dlg, cargo_id: Number(e.target.value) || null })}>
                  <option value="">Qualquer categoria</option>
                  {(cargos.data ?? []).map((c) => <option key={c.id} value={c.id}>{c.nome}</option>)}
                </NativeSelect>
              </Field>
            </div>
            <label className="flex items-center gap-2 text-sm">
              <Checkbox checked={dlg.ativo} onCheckedChange={(v) => setDlg({ ...dlg, ativo: !!v })} /> Modelo ativo
            </label>
            <div className="space-y-2">
              {dlg.itens.map((it, n) => (
                <div key={n} className="grid gap-2 rounded-xl border p-3 sm:grid-cols-[1fr_170px_150px_90px_auto]">
                  <Input placeholder="O que fazer" value={it.titulo} onChange={(e) => setItem(n, { titulo: e.target.value })} aria-label={`Item ${n + 1}`} />
                  <NativeSelect value={it.responsavel_tipo} onChange={(e) => setItem(n, { responsavel_tipo: e.target.value as ResponsavelTipo })} aria-label="Responsável">
                    {Object.entries(ROTULO_RESPONSAVEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
                  </NativeSelect>
                  {it.responsavel_tipo === "outro" ? (
                    <NativeSelect value={it.responsavel_id ?? ""} onChange={(e) => setItem(n, { responsavel_id: Number(e.target.value) || null })} aria-label="Pessoa">
                      <option value="">Quem?</option>
                      {pessoas.filter((p) => p.ativo).map((p) => <option key={p.id} value={p.id}>{p.nome}</option>)}
                    </NativeSelect>
                  ) : (
                    <label className="flex items-center gap-2 text-xs">
                      <Checkbox checked={it.obrigatorio} onCheckedChange={(v) => setItem(n, { obrigatorio: !!v })} /> Obrigatório
                    </label>
                  )}
                  <Input type="number" value={it.prazo_dias} onChange={(e) => setItem(n, { prazo_dias: Number(e.target.value) })} aria-label="Prazo em dias" title="Prazo em dias" />
                  <div className="flex">
                    <Button type="button" variant="ghost" size="icon-sm" disabled={n === 0} onClick={() => mover(n, -1)} aria-label="Subir"><ArrowUp /></Button>
                    <Button type="button" variant="ghost" size="icon-sm" disabled={n === dlg.itens.length - 1} onClick={() => mover(n, 1)} aria-label="Descer"><ArrowDown /></Button>
                    <Button type="button" variant="ghost" size="icon-sm" onClick={() => setDlg({ ...dlg, itens: dlg.itens.filter((_, j) => j !== n) })} aria-label="Remover"><Trash2 /></Button>
                  </div>
                </div>
              ))}
              <Button type="button" variant="outline" size="sm" onClick={() => setDlg({ ...dlg, itens: [...dlg.itens, { ...ITEM_VAZIO }] })}><Plus /> Item</Button>
            </div>
          </div>
        )}
      </FormDialog>
      <ConfirmDialog
        open={!!excluir}
        onOpenChange={(o) => !o && setExcluir(null)}
        titulo={`Excluir o modelo ${excluir?.nome ?? ""}?`}
        descricao="Os checklists já iniciados com ele continuam (têm cópia própria dos itens)."
        confirmar="Excluir"
        destrutivo
        carregando={remover.isPending}
        onConfirm={() => excluir && remover.mutate(excluir.id)}
      />
    </TableCard>
  );
}

function Responsaveis({ pessoas, podeEditar }: { pessoas: PessoaRH[]; podeEditar: boolean }) {
  const qc = useQueryClient();
  const cfg = useQuery({ queryKey: ["rh-aus", "onb-config"], queryFn: () => api.get<{ responsavel_rh_id: number | null; responsavel_ti_id: number | null }>("/rh/onboarding/config") });
  const [rascunho, setRascunho] = useState<{ responsavel_rh_id: number | null; responsavel_ti_id: number | null } | null>(null);
  const c = rascunho ?? cfg.data;
  const salvar = useMutation({
    mutationFn: () => api.put("/rh/onboarding/config", c),
    onSuccess: () => {
      toast.success("Responsáveis salvos.");
      setRascunho(null);
      qc.invalidateQueries({ queryKey: ["rh-aus", "onb-config"] });
    },
  });
  if (!c) return null;
  const ativos = pessoas.filter((p) => p.ativo);
  return (
    <TableCard className="max-w-xl p-4">
      <p className="mb-4 text-sm text-muted-foreground">
        Quem responde pelos itens “RH” e “TI” dos modelos. Sem ninguém, fica com quem iniciou o checklist. “Gestor direto” vem da ficha do colaborador.
      </p>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Responsável do RH">
          <NativeSelect value={c.responsavel_rh_id ?? ""} onChange={(e) => setRascunho({ ...c, responsavel_rh_id: Number(e.target.value) || null })}>
            <option value="">Quem iniciou</option>
            {ativos.map((p) => <option key={p.id} value={p.id}>{p.nome}</option>)}
          </NativeSelect>
        </Field>
        <Field label="Responsável de TI">
          <NativeSelect value={c.responsavel_ti_id ?? ""} onChange={(e) => setRascunho({ ...c, responsavel_ti_id: Number(e.target.value) || null })}>
            <option value="">O mesmo do RH</option>
            {ativos.map((p) => <option key={p.id} value={p.id}>{p.nome}</option>)}
          </NativeSelect>
        </Field>
      </div>
      {podeEditar && <Button className="mt-4" disabled={!rascunho || salvar.isPending} onClick={() => salvar.mutate()}>Salvar</Button>}
    </TableCard>
  );
}
