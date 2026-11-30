"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Gift, MoreHorizontal, Pencil, Plus, Power, Trash2, Users, Wallet } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { DinheiroInput } from "@/components/financeiro/comum";
import { ConfirmDialog } from "@/components/mayacorp/confirm-dialog";
import { Segmented, TableCard, TableSkeleton, Toolbar } from "@/components/mayacorp/data-table";
import { EmptyState } from "@/components/mayacorp/empty-state";
import { Field, NativeSelect, SwitchRow } from "@/components/mayacorp/form";
import { FormDialog } from "@/components/mayacorp/form-dialog";
import { KpiCard } from "@/components/mayacorp/kpi-card";
import { PageHeader } from "@/components/mayacorp/page-header";
import { SemAcesso } from "@/components/mayacorp/sem-acesso";
import { Pill } from "@/components/mayacorp/status-badge";
import { hojeIso, usePessoasRH } from "@/components/rh_ausencias/comum";
import { Button } from "@/components/ui/button";
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from "@/components/ui/dropdown-menu";
import { Input } from "@/components/ui/input";
import { Switch } from "@/components/ui/switch";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { paraDecimalApi } from "@/lib/financeiro";
import { data, moeda } from "@/lib/format";
import {
  type BeneficioOut,
  type CategoriaDespesa,
  type Periodicidade,
  ROTULO_PERIODICIDADE,
  type ResumoBeneficios,
  type TipoBeneficio,
} from "@/lib/rh_ausencias";
import { cn } from "@/lib/utils";

const brl = (v: string | number) => String(Number(v).toFixed(2)).replace(".", ",");

export default function BeneficiosPage() {
  const { pode } = useAuth();
  const podeVer = pode("rh_beneficios.ver");
  const podeEditar = pode("rh_beneficios.editar");
  const qc = useQueryClient();
  const [situacao, setSituacao] = useState<"ativos" | "encerrados" | "todos">("ativos");
  const [pessoaFiltro, setPessoaFiltro] = useState(0);
  const [conceder, setConceder] = useState(false);
  const [editar, setEditar] = useState<BeneficioOut | null>(null);
  const [encerrar, setEncerrar] = useState<BeneficioOut | null>(null);
  const [excluir, setExcluir] = useState<BeneficioOut | null>(null);
  const [fimEncerrar, setFimEncerrar] = useState(hojeIso());
  const pessoas = usePessoasRH("/rh/beneficios", podeVer);
  const tipos = useQuery({ queryKey: ["rh-aus", "ben-tipos"], queryFn: () => api.get<TipoBeneficio[]>("/rh/beneficios/tipos"), enabled: podeVer });
  const resumo = useQuery({ queryKey: ["rh-aus", "ben-resumo"], queryFn: () => api.get<ResumoBeneficios>("/rh/beneficios/resumo"), enabled: podeVer });
  const lista = useQuery({
    queryKey: ["rh-aus", "beneficios", situacao, pessoaFiltro],
    queryFn: () => api.get<BeneficioOut[]>("/rh/beneficios", { situacao, usuario_id: pessoaFiltro || undefined }),
    enabled: podeVer,
  });
  const acao = useMutation({
    mutationFn: ({ url, body, metodo }: { url: string; body?: unknown; metodo: "post" | "del" }) =>
      metodo === "del" ? api.del<{ mensagem: string }>(url) : api.post<{ mensagem: string }>(url, body),
    onSuccess: (r) => {
      toast.success(r.mensagem);
      setEncerrar(null);
      setExcluir(null);
      qc.invalidateQueries({ queryKey: ["rh-aus"] });
    },
  });
  if (!podeVer) return <SemAcesso titulo="Benefícios" />;
  const itens = lista.data ?? [];
  const r = resumo.data;

  return (
    <div>
      <PageHeader
        titulo="Benefícios"
        descricao="Benefícios de cada colaborador, custo mensal e as contas a pagar no Financeiro."
        icone={Gift}
        migalhas={[{ label: "RH", href: "/rh" }, { label: "Benefícios" }]}
        acoes={podeEditar && <Button onClick={() => setConceder(true)}><Plus /> Conceder benefício</Button>}
      />
      <div className="mb-5 grid gap-3 sm:grid-cols-3">
        <KpiCard titulo="Custo mensal" valor={moeda(r?.custo_mensal)} icone={Wallet} carregando={resumo.isPending} variacao={null} />
        <KpiCard titulo="Colaboradores com benefício" valor={r?.beneficiados ?? 0} icone={Users} carregando={resumo.isPending} indice={1} variacao={null} />
        <KpiCard titulo="Benefícios vigentes" valor={r?.concessoes ?? 0} icone={Gift} carregando={resumo.isPending} indice={2} variacao={null} />
      </div>
      <Tabs defaultValue="concedidos">
        <TabsList>
          <TabsTrigger value="concedidos">Concedidos</TabsTrigger>
          <TabsTrigger value="tipos">Tipos de benefício</TabsTrigger>
        </TabsList>
        <TabsContent value="concedidos" className="mt-4">
          <TableCard>
            <Toolbar>
              <NativeSelect className="sm:w-64" value={pessoaFiltro || ""} onChange={(e) => setPessoaFiltro(Number(e.target.value))} aria-label="Colaborador">
                <option value="">Todos os colaboradores</option>
                {(pessoas.data ?? []).map((p) => (
                  <option key={p.id} value={p.id}>{p.nome}</option>
                ))}
              </NativeSelect>
              <Segmented
                value={situacao}
                onChange={setSituacao}
                opcoes={[
                  { value: "ativos", label: "Vigentes" },
                  { value: "encerrados", label: "Encerrados" },
                  { value: "todos", label: "Todos" },
                ]}
              />
            </Toolbar>
            {lista.isPending ? (
              <TableSkeleton colunas={7} />
            ) : !itens.length ? (
              <EmptyState
                icone={Gift}
                titulo="Nenhum benefício"
                descricao="Cadastre os tipos (vale-refeição, plano de saúde...) e conceda a cada colaborador. As contas a pagar saem sozinhas."
                acao={podeEditar && <Button onClick={() => setConceder(true)}><Plus /> Conceder benefício</Button>}
              />
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full min-w-[860px] text-sm">
                  <thead className="border-b bg-muted/40 text-left text-xs text-muted-foreground">
                    <tr>
                      <th className="px-4 py-2.5 font-medium">Colaborador</th>
                      <th className="px-3 py-2.5 font-medium">Benefício</th>
                      <th className="px-3 py-2.5 text-right font-medium">Valor</th>
                      <th className="px-3 py-2.5 text-right font-medium">Custo/mês</th>
                      <th className="px-3 py-2.5 font-medium">Vigência</th>
                      <th className="px-3 py-2.5 font-medium">Contas</th>
                      <th className="w-12" />
                    </tr>
                  </thead>
                  <tbody className="divide-y">
                    {itens.map((b) => (
                      <tr key={b.id} className={cn(!b.vigente && "opacity-60")}>
                        <td className="px-4 py-3 font-medium">{b.usuario_nome}</td>
                        <td className="px-3 py-3">
                          {b.tipo_nome} <span className="text-xs text-muted-foreground">· {ROTULO_PERIODICIDADE[b.periodicidade]}</span>
                          {b.observacao && <p className="text-[11px] text-muted-foreground">{b.observacao}</p>}
                        </td>
                        <td className="px-3 py-3 text-right font-mono tabular-nums">
                          {moeda(b.valor)}
                          {Number(b.desconto_colaborador) > 0 && <p className="text-[11px] text-muted-foreground">− {moeda(b.desconto_colaborador)} do colaborador</p>}
                        </td>
                        <td className="px-3 py-3 text-right font-mono tabular-nums">{moeda(b.custo_mensal)}</td>
                        <td className="px-3 py-3 text-xs">{data(b.inicio)} {b.fim ? `a ${data(b.fim)}` : "· sem fim"}</td>
                        <td className="px-3 py-3 text-xs text-muted-foreground">
                          {b.contas_abertas + b.contas_pagas ? `${b.contas_pagas} paga(s), ${b.contas_abertas} em aberto` : "—"}
                        </td>
                        <td className="px-2 py-3">
                          {podeEditar && (
                            <DropdownMenu>
                              <DropdownMenuTrigger render={<Button variant="ghost" size="icon-sm" aria-label={`Ações de ${b.tipo_nome}`} />}>
                                <MoreHorizontal />
                              </DropdownMenuTrigger>
                              <DropdownMenuContent align="end">
                                <DropdownMenuItem onClick={() => setEditar(b)}><Pencil /> Alterar valor</DropdownMenuItem>
                                {b.vigente && (
                                  <DropdownMenuItem onClick={() => { setFimEncerrar(hojeIso()); setEncerrar(b); }}><Power /> Encerrar</DropdownMenuItem>
                                )}
                                {!b.contas_pagas && (
                                  <DropdownMenuItem variant="destructive" onClick={() => setExcluir(b)}><Trash2 /> Excluir</DropdownMenuItem>
                                )}
                              </DropdownMenuContent>
                            </DropdownMenu>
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
        <TabsContent value="tipos" className="mt-4">
          <TiposBeneficio tipos={tipos.data ?? []} podeEditar={podeEditar} carregando={tipos.isPending} />
        </TabsContent>
      </Tabs>

      <ConcederDialog open={conceder} onOpenChange={setConceder} tipos={(tipos.data ?? []).filter((t) => t.ativo)} pessoas={pessoas.data ?? []} />
      <EditarDialog beneficio={editar} onOpenChange={(o) => !o && setEditar(null)} />
      <ConfirmDialog
        open={!!encerrar}
        onOpenChange={(o) => !o && setEncerrar(null)}
        titulo={`Encerrar ${encerrar?.tipo_nome ?? ""} de ${encerrar?.usuario_nome ?? ""}?`}
        descricao="As contas a pagar em aberto que vencem depois do fim são apagadas. Contas pagas ficam."
        confirmar="Encerrar"
        carregando={acao.isPending}
        onConfirm={() => encerrar && acao.mutate({ url: `/rh/beneficios/${encerrar.id}/encerrar`, body: { fim: fimEncerrar }, metodo: "post" })}
      >
        <Field label="Último dia do benefício">
          <Input type="date" value={fimEncerrar} onChange={(e) => setFimEncerrar(e.target.value)} />
        </Field>
      </ConfirmDialog>
      <ConfirmDialog
        open={!!excluir}
        onOpenChange={(o) => !o && setExcluir(null)}
        titulo="Excluir o benefício?"
        descricao="Use só para lançamento errado: o benefício e as contas em aberto dele são apagados."
        confirmar="Excluir"
        destrutivo
        carregando={acao.isPending}
        onConfirm={() => excluir && acao.mutate({ url: `/rh/beneficios/${excluir.id}`, metodo: "del" })}
      />
    </div>
  );
}

function ConcederDialog({ open, onOpenChange, tipos, pessoas }: {
  open: boolean;
  onOpenChange: (o: boolean) => void;
  tipos: TipoBeneficio[];
  pessoas: { id: number; nome: string }[];
}) {
  const qc = useQueryClient();
  const vazio = () => ({ usuario_id: 0, tipo_id: 0, valor: "", desconto: "", inicio: hojeIso(), fim: "", primeiro_vencimento: "", observacao: "" });
  const [f, setF] = useState(vazio);
  const tipo = tipos.find((t) => t.id === f.tipo_id);
  const salvar = useMutation({
    mutationFn: () =>
      api.post<{ mensagem: string }>("/rh/beneficios", {
        usuario_id: f.usuario_id,
        tipo_id: f.tipo_id,
        valor: f.valor ? paraDecimalApi(f.valor) : null,
        desconto_colaborador: f.desconto ? paraDecimalApi(f.desconto) : "0",
        inicio: f.inicio,
        fim: f.fim || null,
        primeiro_vencimento: f.primeiro_vencimento || null,
        observacao: f.observacao || null,
      }),
    onSuccess: (r) => {
      toast.success(r.mensagem);
      qc.invalidateQueries({ queryKey: ["rh-aus"] });
      setF(vazio());
      onOpenChange(false);
    },
  });
  return (
    <FormDialog
      open={open}
      onOpenChange={onOpenChange}
      titulo="Conceder benefício"
      descricao="Com valor e o tipo marcado para gerar contas, as contas a pagar saem no Financeiro em nome do colaborador."
      salvando={salvar.isPending}
      rotuloSalvar="Conceder"
      onSubmit={(e) => {
        e.preventDefault();
        if (!f.usuario_id || !f.tipo_id) return toast.error("Escolha o colaborador e o benefício.");
        salvar.mutate();
      }}
    >
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Colaborador" obrigatorio className="sm:col-span-2">
          <NativeSelect value={f.usuario_id || ""} onChange={(e) => setF({ ...f, usuario_id: Number(e.target.value) })}>
            <option value="">Escolha…</option>
            {pessoas.map((p) => <option key={p.id} value={p.id}>{p.nome}</option>)}
          </NativeSelect>
        </Field>
        <Field label="Benefício" obrigatorio className="sm:col-span-2" dica={tipos.length ? undefined : "Cadastre os tipos na aba Tipos de benefício."}>
          <NativeSelect
            value={f.tipo_id || ""}
            onChange={(e) => {
              const t = tipos.find((x) => x.id === Number(e.target.value));
              setF({ ...f, tipo_id: Number(e.target.value), valor: t && Number(t.valor_padrao) ? brl(t.valor_padrao) : f.valor });
            }}
          >
            <option value="">Escolha…</option>
            {tipos.map((t) => <option key={t.id} value={t.id}>{t.nome} ({ROTULO_PERIODICIDADE[t.periodicidade]})</option>)}
          </NativeSelect>
        </Field>
        <Field label="Valor">
          <DinheiroInput value={f.valor} onChange={(v) => setF({ ...f, valor: v })} />
        </Field>
        <Field label="Parte do colaborador" dica="Coparticipação ou desconto em folha.">
          <DinheiroInput value={f.desconto} onChange={(v) => setF({ ...f, desconto: v })} />
        </Field>
        <Field label="Início" obrigatorio>
          <Input type="date" value={f.inicio} onChange={(e) => setF({ ...f, inicio: e.target.value })} />
        </Field>
        <Field label="Fim" dica="Vazio = sem prazo.">
          <Input type="date" value={f.fim} min={f.inicio} onChange={(e) => setF({ ...f, fim: e.target.value })} />
        </Field>
        {tipo?.gera_conta_pagar && (
          <Field label="1º vencimento da conta" dica="Vazio = a data de início." className="sm:col-span-2">
            <Input type="date" value={f.primeiro_vencimento} onChange={(e) => setF({ ...f, primeiro_vencimento: e.target.value })} />
          </Field>
        )}
        <Field label="Observação" className="sm:col-span-2">
          <Input value={f.observacao} maxLength={200} onChange={(e) => setF({ ...f, observacao: e.target.value })} />
        </Field>
      </div>
    </FormDialog>
  );
}

function EditarDialog({ beneficio, onOpenChange }: { beneficio: BeneficioOut | null; onOpenChange: (o: boolean) => void }) {
  const qc = useQueryClient();
  const [f, setF] = useState({ valor: "", desconto: "", observacao: "" });
  const [id, setId] = useState<number | null>(null);
  if (beneficio && beneficio.id !== id) {
    setId(beneficio.id);
    setF({ valor: brl(beneficio.valor), desconto: brl(beneficio.desconto_colaborador), observacao: beneficio.observacao ?? "" });
  }
  const salvar = useMutation({
    mutationFn: () =>
      api.put(`/rh/beneficios/${beneficio!.id}`, {
        valor: paraDecimalApi(f.valor),
        desconto_colaborador: paraDecimalApi(f.desconto || "0"),
        observacao: f.observacao || null,
      }),
    onSuccess: () => {
      toast.success("Benefício atualizado; as contas em aberto acompanham o valor novo.");
      qc.invalidateQueries({ queryKey: ["rh-aus"] });
      setId(null);
      onOpenChange(false);
    },
  });
  return (
    <FormDialog
      open={!!beneficio}
      onOpenChange={(o) => {
        if (!o) setId(null);
        onOpenChange(o);
      }}
      titulo={`Alterar ${beneficio?.tipo_nome ?? ""}`}
      descricao={beneficio?.usuario_nome}
      salvando={salvar.isPending}
      onSubmit={(e) => {
        e.preventDefault();
        salvar.mutate();
      }}
    >
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Valor"><DinheiroInput value={f.valor} onChange={(v) => setF({ ...f, valor: v })} /></Field>
        <Field label="Parte do colaborador"><DinheiroInput value={f.desconto} onChange={(v) => setF({ ...f, desconto: v })} /></Field>
        <Field label="Observação" className="sm:col-span-2">
          <Input value={f.observacao} maxLength={200} onChange={(e) => setF({ ...f, observacao: e.target.value })} />
        </Field>
      </div>
    </FormDialog>
  );
}

const TIPO_VAZIO = { nome: "", descricao: "", periodicidade: "mensal" as Periodicidade, valor_padrao: "", gera_conta_pagar: true, categoria_id: 0, subcategoria_id: 0, ativo: true };

function TiposBeneficio({ tipos, podeEditar, carregando }: { tipos: TipoBeneficio[]; podeEditar: boolean; carregando: boolean }) {
  const qc = useQueryClient();
  const [dlg, setDlg] = useState<{ id: number | null; f: typeof TIPO_VAZIO } | null>(null);
  const cats = useQuery({ queryKey: ["rh-aus", "ben-categorias"], queryFn: () => api.get<CategoriaDespesa[]>("/rh/beneficios/categorias"), enabled: !!dlg });
  const salvar = useMutation({
    mutationFn: () => {
      const f = dlg!.f;
      const body = { ...f, valor_padrao: paraDecimalApi(f.valor_padrao || "0"), categoria_id: f.categoria_id || null, subcategoria_id: f.subcategoria_id || null, descricao: f.descricao || null };
      return dlg!.id ? api.put(`/rh/beneficios/tipos/${dlg!.id}`, body) : api.post("/rh/beneficios/tipos", body);
    },
    onSuccess: () => {
      toast.success("Tipo salvo.");
      setDlg(null);
      qc.invalidateQueries({ queryKey: ["rh-aus"] });
    },
  });
  const excluir = useMutation({
    mutationFn: (id: number) => api.del<{ mensagem: string }>(`/rh/beneficios/tipos/${id}`),
    onSuccess: (r) => {
      toast.success(r.mensagem);
      qc.invalidateQueries({ queryKey: ["rh-aus"] });
    },
  });
  const cat = cats.data?.find((c) => c.id === dlg?.f.categoria_id);
  return (
    <TableCard>
      <Toolbar>
        <p className="text-xs text-muted-foreground">Sem categoria escolhida, as contas vão para a categoria “Benefícios” do Financeiro.</p>
        {podeEditar && <Button className="sm:ml-auto" onClick={() => setDlg({ id: null, f: { ...TIPO_VAZIO } })}><Plus /> Novo tipo</Button>}
      </Toolbar>
      {carregando ? (
        <TableSkeleton colunas={5} />
      ) : !tipos.length ? (
        <EmptyState icone={Gift} titulo="Nenhum tipo de benefício" descricao="Ex.: vale-refeição, vale-transporte, plano de saúde, seguro de vida." />
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[680px] text-sm">
            <thead className="border-b bg-muted/40 text-left text-xs text-muted-foreground">
              <tr>
                <th className="px-4 py-2.5 font-medium">Tipo</th>
                <th className="px-3 py-2.5 font-medium">Periodicidade</th>
                <th className="px-3 py-2.5 text-right font-medium">Valor padrão</th>
                <th className="px-3 py-2.5 text-right font-medium">Vigentes</th>
                <th className="px-3 py-2.5 text-right font-medium">Custo/mês</th>
                <th className="w-20" />
              </tr>
            </thead>
            <tbody className="divide-y">
              {tipos.map((t) => (
                <tr key={t.id} className={cn(!t.ativo && "opacity-50")}>
                  <td className="px-4 py-2.5">
                    <p className="font-medium">{t.nome}</p>
                    <div className="flex gap-1">
                      {!t.gera_conta_pagar && <Pill>Sem conta a pagar</Pill>}
                      {!t.ativo && <Pill>Desativado</Pill>}
                    </div>
                  </td>
                  <td className="px-3 py-2.5">{ROTULO_PERIODICIDADE[t.periodicidade]}</td>
                  <td className="px-3 py-2.5 text-right font-mono tabular-nums">{moeda(t.valor_padrao)}</td>
                  <td className="px-3 py-2.5 text-right tabular-nums">{t.em_uso}</td>
                  <td className="px-3 py-2.5 text-right font-mono tabular-nums">{moeda(t.custo_mensal)}</td>
                  <td className="px-2 py-2.5 text-right">
                    {podeEditar && (
                      <>
                        <Button variant="ghost" size="icon-sm" aria-label={`Editar ${t.nome}`} onClick={() => setDlg({ id: t.id, f: { ...TIPO_VAZIO, ...t, descricao: t.descricao ?? "", valor_padrao: brl(t.valor_padrao), categoria_id: t.categoria_id ?? 0, subcategoria_id: t.subcategoria_id ?? 0 } })}><Pencil /></Button>
                        {t.ativo && <Button variant="ghost" size="icon-sm" aria-label={`Excluir ${t.nome}`} onClick={() => excluir.mutate(t.id)}><Trash2 /></Button>}
                      </>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <FormDialog
        open={!!dlg}
        onOpenChange={(o) => !o && setDlg(null)}
        titulo={dlg?.id ? "Editar tipo de benefício" : "Novo tipo de benefício"}
        salvando={salvar.isPending}
        onSubmit={(e) => {
          e.preventDefault();
          if (!dlg?.f.nome.trim()) return toast.error("Informe o nome.");
          salvar.mutate();
        }}
      >
        {dlg && (
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Nome" obrigatorio className="sm:col-span-2">
              <Input value={dlg.f.nome} onChange={(e) => setDlg({ ...dlg, f: { ...dlg.f, nome: e.target.value } })} />
            </Field>
            <Field label="Descrição" className="sm:col-span-2">
              <Input value={dlg.f.descricao} maxLength={200} onChange={(e) => setDlg({ ...dlg, f: { ...dlg.f, descricao: e.target.value } })} />
            </Field>
            <Field label="Periodicidade">
              <NativeSelect value={dlg.f.periodicidade} onChange={(e) => setDlg({ ...dlg, f: { ...dlg.f, periodicidade: e.target.value as Periodicidade } })}>
                <option value="mensal">Mensal</option>
                <option value="anual">Anual</option>
                <option value="unico">Único</option>
              </NativeSelect>
            </Field>
            <Field label="Valor padrão">
              <DinheiroInput value={dlg.f.valor_padrao} onChange={(v) => setDlg({ ...dlg, f: { ...dlg.f, valor_padrao: v } })} />
            </Field>
            <div className="sm:col-span-2">
              <SwitchRow titulo="Gerar contas a pagar" descricao="Mensal = série mensal; anual = série anual; único = uma conta.">
                <Switch checked={dlg.f.gera_conta_pagar} onCheckedChange={(v) => setDlg({ ...dlg, f: { ...dlg.f, gera_conta_pagar: v } })} />
              </SwitchRow>
            </div>
            {dlg.f.gera_conta_pagar && (
              <>
                <Field label="Categoria (Financeiro)">
                  <NativeSelect value={dlg.f.categoria_id || ""} onChange={(e) => setDlg({ ...dlg, f: { ...dlg.f, categoria_id: Number(e.target.value), subcategoria_id: 0 } })}>
                    <option value="">Benefícios (padrão)</option>
                    {(cats.data ?? []).map((c) => <option key={c.id} value={c.id}>{c.nome}</option>)}
                  </NativeSelect>
                </Field>
                <Field label="Subcategoria">
                  <NativeSelect value={dlg.f.subcategoria_id || ""} disabled={!cat?.subcategorias.length} onChange={(e) => setDlg({ ...dlg, f: { ...dlg.f, subcategoria_id: Number(e.target.value) } })}>
                    <option value="">—</option>
                    {(cat?.subcategorias ?? []).map((s) => <option key={s.id} value={s.id}>{s.nome}</option>)}
                  </NativeSelect>
                </Field>
              </>
            )}
            <div className="sm:col-span-2">
              <SwitchRow titulo="Ativo">
                <Switch checked={dlg.f.ativo} onCheckedChange={(v) => setDlg({ ...dlg, f: { ...dlg.f, ativo: v } })} />
              </SwitchRow>
            </div>
          </div>
        )}
      </FormDialog>
    </TableCard>
  );
}
