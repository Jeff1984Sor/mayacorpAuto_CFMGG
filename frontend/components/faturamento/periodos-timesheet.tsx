"use client";

/**
 * Configurações › Faturamento › Período de timesheet: em que datas a equipe pode lançar horas e até quando.
 * Sem nenhum período cadastrado o lançamento é livre. Exceção = um profissional liberado para lançar datas fechadas
 * por um tempo (cancelar não apaga: fica no histórico). Backend: app/modules/faturamento/routes_ts_periodos.py.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Ban, CalendarClock, CalendarPlus, CalendarRange, Lock, LockOpen, Pencil, Trash2, UserCheck } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { useProfissionais } from "@/components/faturamento/dialogos";
import { ConfirmDialog } from "@/components/mayacorp/confirm-dialog";
import { EmptyState } from "@/components/mayacorp/empty-state";
import { Field, NativeSelect } from "@/components/mayacorp/form";
import { FormDialog } from "@/components/mayacorp/form-dialog";
import { Pill } from "@/components/mayacorp/status-badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { api } from "@/lib/api";
import { dataHora } from "@/lib/format";
import { br, CHAVE_TS_PERIODOS, faixa, type TsExcecaoIn, type TsExcecaoOut, type TsPeriodoIn, type TsPeriodoOut } from "@/lib/ts-periodos";
import { cn } from "@/lib/utils";

const TH = "px-3 py-2.5 text-left text-xs font-medium text-muted-foreground";
const TD = "px-3 py-2.5";
const MONO = "font-mono text-[13px]";

function hojeIso() {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

// ------------------------------------------------------------------------------------------------ quadro do topo
function QuadroVigente({ periodos }: { periodos: TsPeriodoOut[] | undefined }) {
  if (!periodos) return <Skeleton className="mb-4 h-20 rounded-2xl" />;
  const vig = periodos.filter((p) => p.vigente);
  const tom = !periodos.length ? "neutral" : vig.length ? "success" : "danger";
  const Icone = !periodos.length ? LockOpen : vig.length ? CalendarClock : Lock;
  return (
    <section
      aria-label="Período vigente"
      className={cn(
        "card-surface mb-4 flex items-center gap-4 p-4",
        tom === "success" && "border-success/30 bg-success/5",
        tom === "danger" && "border-danger/30 bg-danger/5",
      )}
    >
      <span
        className={cn(
          "grid size-11 shrink-0 place-items-center rounded-xl",
          tom === "success" ? "bg-success/15 text-success" : tom === "danger" ? "bg-danger/15 text-danger" : "bg-muted text-muted-foreground",
        )}
      >
        <Icone className="size-5" />
      </span>
      <div className="min-w-0">
        <p className="text-xs font-medium tracking-wide text-muted-foreground uppercase">Período vigente</p>
        {!periodos.length ? (
          <p className="font-semibold">Sem períodos cadastrados: lançamento livre</p>
        ) : vig.length ? (
          vig.map((p) => (
            <p key={p.id} className="font-semibold">
              Horas de <span className={MONO}>{faixa(p.data_inicial, p.data_final)}</span>
              <span className="font-normal text-muted-foreground">
                {" "}
                · lançamento até <span className={MONO}>{br(p.vigente_ate)}</span>
              </span>
            </p>
          ))
        ) : (
          <p className="font-semibold text-danger">Nenhum: lançamento de horas fechado</p>
        )}
        <p className="text-xs text-muted-foreground">
          {periodos.length
            ? "Fora do período vigente ninguém lança, altera ou exclui horas, nem o administrador. Para um caso pontual, conceda uma exceção ao profissional."
            : "Cadastre o primeiro período para travar o lançamento de horas fora dele."}
        </p>
      </div>
    </section>
  );
}

// ------------------------------------------------------------------------------------------------ período
function PeriodoDialog({ aberto, periodo, onClose }: { aberto: boolean; periodo: TsPeriodoOut | null; onClose: () => void }) {
  const qc = useQueryClient();
  const [f, setF] = useState<TsPeriodoIn>({ data_inicial: "", data_final: "", prazo_lancamento: null });
  const [chave, setChave] = useState<string | null>(null);
  const atual = aberto ? `${periodo?.id ?? "novo"}` : null;
  if (atual !== chave) {
    // carrega ao abrir (sem efeito: muda junto com a prop)
    setChave(atual);
    if (aberto) setF(periodo ? { data_inicial: periodo.data_inicial, data_final: periodo.data_final, prazo_lancamento: periodo.prazo_lancamento } : { data_inicial: "", data_final: "", prazo_lancamento: null });
  }
  const salvar = useMutation({
    mutationFn: () => (periodo ? api.put<TsPeriodoOut>(`/faturamento/timesheet/periodos/${periodo.id}`, f) : api.post<TsPeriodoOut>("/faturamento/timesheet/periodos", f)),
    onSuccess: (p) => {
      toast.success(periodo ? "Período alterado" : "Período definido", { description: `Horas de ${faixa(p.data_inicial, p.data_final)}` });
      qc.invalidateQueries({ queryKey: CHAVE_TS_PERIODOS });
      onClose();
    },
  });
  return (
    <FormDialog
      open={aberto}
      onOpenChange={(o) => !o && onClose()}
      titulo={periodo ? "Editar período" : "Definir período para timesheet"}
      descricao="As horas destas datas podem ser lançadas da data inicial até o prazo (sem prazo, até a data final)."
      salvando={salvar.isPending}
      onSubmit={(e) => {
        e.preventDefault();
        if (!f.data_inicial || !f.data_final) return toast.error("Informe a data inicial e a final.");
        if (f.data_final < f.data_inicial) return toast.error("A data final não pode ser antes da inicial.");
        if (f.prazo_lancamento && f.prazo_lancamento < f.data_final) return toast.error("O prazo para lançar não pode ser antes da data final.");
        salvar.mutate();
      }}
    >
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Data inicial" obrigatorio htmlFor="tp-ini">
          <Input id="tp-ini" type="date" value={f.data_inicial} onChange={(e) => setF({ ...f, data_inicial: e.target.value })} />
        </Field>
        <Field label="Data final" obrigatorio htmlFor="tp-fim">
          <Input id="tp-fim" type="date" value={f.data_final} min={f.data_inicial || undefined} onChange={(e) => setF({ ...f, data_final: e.target.value })} />
        </Field>
        <Field label="Prazo para lançar (opcional)" htmlFor="tp-prazo" className="sm:col-span-2" dica="Deixe vazio para fechar no dia seguinte à data final. Ex.: período 26/11 a 25/12 com prazo 28/12 dá três dias para quem esqueceu.">
          <Input id="tp-prazo" type="date" value={f.prazo_lancamento ?? ""} min={f.data_final || undefined} onChange={(e) => setF({ ...f, prazo_lancamento: e.target.value || null })} />
        </Field>
      </div>
    </FormDialog>
  );
}

function Periodos({ periodos, onNovo }: { periodos: TsPeriodoOut[] | undefined; onNovo: () => void }) {
  const qc = useQueryClient();
  const [editar, setEditar] = useState<TsPeriodoOut | null>(null);
  const [excluir, setExcluir] = useState<TsPeriodoOut | null>(null);
  const remover = useMutation({
    mutationFn: (id: number) => api.del(`/faturamento/timesheet/periodos/${id}`),
    onSuccess: () => {
      toast.success("Período excluído");
      setExcluir(null);
      qc.invalidateQueries({ queryKey: CHAVE_TS_PERIODOS });
    },
  });
  if (!periodos) return <Skeleton className="h-40 rounded-xl" />;
  return (
    <>
      {periodos.length === 0 ? (
        <EmptyState
          icone={CalendarRange}
          titulo="Nenhum período cadastrado"
          descricao="Enquanto não houver período, a equipe lança horas de qualquer data. Defina um período para travar o lançamento fora dele."
          acao={
            <Button onClick={onNovo}>
              <CalendarPlus /> Definir período para timesheet
            </Button>
          }
        />
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b bg-muted/40">
                <th scope="col" className={TH}>Data inicial</th>
                <th scope="col" className={TH}>Data final</th>
                <th scope="col" className={TH}>Cadastrado por</th>
                <th scope="col" className={TH}>Vigente no período de</th>
                <th scope="col" className={cn(TH, "w-24")}>
                  <span className="sr-only">Ações</span>
                </th>
              </tr>
            </thead>
            <tbody className="divide-y">
              {periodos.map((p) => (
                <tr key={p.id} className={cn("group hover:bg-accent/30", p.vigente && "bg-success/5")}>
                  <td className={cn(TD, MONO)}>{br(p.data_inicial)}</td>
                  <td className={cn(TD, MONO)}>{br(p.data_final)}</td>
                  <td className={TD}>
                    {p.criado_por ?? "—"}
                    <span className="block text-xs text-muted-foreground">{dataHora(p.criado_em)}</span>
                  </td>
                  <td className={TD}>
                    <span className={MONO}>
                      {br(p.vigente_de)} a {br(p.vigente_ate)}
                    </span>{" "}
                    {p.vigente && <Pill tom="success">vigente</Pill>}
                  </td>
                  <td className={cn(TD, "text-right whitespace-nowrap")}>
                    <Button variant="ghost" size="icon-sm" aria-label="Editar período" onClick={() => setEditar(p)}>
                      <Pencil />
                    </Button>
                    <Button variant="ghost" size="icon-sm" aria-label="Excluir período" onClick={() => setExcluir(p)}>
                      <Trash2 />
                    </Button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <PeriodoDialog aberto={!!editar} periodo={editar} onClose={() => setEditar(null)} />
      <ConfirmDialog
        open={!!excluir}
        onOpenChange={(o) => !o && setExcluir(null)}
        titulo="Excluir este período?"
        descricao={
          excluir
            ? `Horas de ${faixa(excluir.data_inicial, excluir.data_final)}. As horas já lançadas ficam como estão; sem este período, as datas dele deixam de poder ser lançadas${periodos.length === 1 ? " (era o único: o lançamento volta a ser livre)" : ""}.`
            : ""
        }
        confirmar="Excluir"
        destrutivo
        carregando={remover.isPending}
        onConfirm={() => excluir && remover.mutate(excluir.id)}
      />
    </>
  );
}

// ------------------------------------------------------------------------------------------------ exceções
const VAZIA = (): TsExcecaoIn => ({ profissional_id: 0, data_ts_de: "", data_ts_ate: "", disponivel_de: hojeIso(), disponivel_ate: "", motivo: null });

function ExcecaoDialog({ aberto, excecao, onClose }: { aberto: boolean; excecao: TsExcecaoOut | null; onClose: () => void }) {
  const qc = useQueryClient();
  const profs = useProfissionais(aberto);
  const [f, setF] = useState<TsExcecaoIn>(VAZIA);
  const [chave, setChave] = useState<string | null>(null);
  const atual = aberto ? `${excecao?.id ?? "nova"}` : null;
  if (atual !== chave) {
    setChave(atual);
    if (aberto)
      setF(
        excecao
          ? { profissional_id: excecao.profissional_id, data_ts_de: excecao.data_ts_de, data_ts_ate: excecao.data_ts_ate, disponivel_de: excecao.disponivel_de, disponivel_ate: excecao.disponivel_ate, motivo: excecao.motivo }
          : VAZIA(),
      );
  }
  const salvar = useMutation({
    mutationFn: () => (excecao ? api.put<TsExcecaoOut>(`/faturamento/timesheet/excecoes/${excecao.id}`, f) : api.post<TsExcecaoOut>("/faturamento/timesheet/excecoes", f)),
    onSuccess: (e) => {
      toast.success(excecao ? "Exceção alterada" : "Exceção concedida", { description: `${e.profissional_nome}: horas de ${faixa(e.data_ts_de, e.data_ts_ate)}` });
      qc.invalidateQueries({ queryKey: CHAVE_TS_PERIODOS });
      onClose();
    },
  });
  return (
    <FormDialog
      open={aberto}
      onOpenChange={(o) => !o && onClose()}
      titulo={excecao ? "Editar exceção" : "Conceder exceção a um profissional"}
      descricao="Libera só este profissional para lançar, alterar ou excluir horas das datas escolhidas, enquanto durar a disponibilidade."
      largura="lg"
      salvando={salvar.isPending}
      onSubmit={(e) => {
        e.preventDefault();
        if (!f.profissional_id) return toast.error("Escolha o profissional.");
        if (!f.data_ts_de || !f.data_ts_ate || !f.disponivel_de || !f.disponivel_ate) return toast.error("Preencha as quatro datas.");
        if (f.data_ts_ate < f.data_ts_de || f.disponivel_ate < f.disponivel_de) return toast.error("Há datas invertidas (a final antes da inicial).");
        salvar.mutate();
      }}
    >
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Profissional" obrigatorio htmlFor="te-prof" className="sm:col-span-2">
          <NativeSelect id="te-prof" value={f.profissional_id || ""} onChange={(e) => setF({ ...f, profissional_id: Number(e.target.value) })}>
            <option value="">Escolha…</option>
            {profs.data?.map((p) => (
              <option key={p.id} value={p.id}>
                {p.nome}
              </option>
            ))}
          </NativeSelect>
        </Field>
        <fieldset className="grid gap-3 rounded-xl border p-3 sm:col-span-2 sm:grid-cols-2">
          <legend className="px-1 text-xs font-medium text-muted-foreground">Data do timesheet liberada entre</legend>
          <Field label="De" obrigatorio htmlFor="te-ts-de">
            <Input id="te-ts-de" type="date" value={f.data_ts_de} onChange={(e) => setF({ ...f, data_ts_de: e.target.value })} />
          </Field>
          <Field label="Até" obrigatorio htmlFor="te-ts-ate">
            <Input id="te-ts-ate" type="date" value={f.data_ts_ate} min={f.data_ts_de || undefined} onChange={(e) => setF({ ...f, data_ts_ate: e.target.value })} />
          </Field>
        </fieldset>
        <fieldset className="grid gap-3 rounded-xl border p-3 sm:col-span-2 sm:grid-cols-2">
          <legend className="px-1 text-xs font-medium text-muted-foreground">Disponível para lançamento entre</legend>
          <Field label="De" obrigatorio htmlFor="te-disp-de">
            <Input id="te-disp-de" type="date" value={f.disponivel_de} onChange={(e) => setF({ ...f, disponivel_de: e.target.value })} />
          </Field>
          <Field label="Até" obrigatorio htmlFor="te-disp-ate">
            <Input id="te-disp-ate" type="date" value={f.disponivel_ate} min={f.disponivel_de || undefined} onChange={(e) => setF({ ...f, disponivel_ate: e.target.value })} />
          </Field>
        </fieldset>
        <Field label="Motivo (opcional)" htmlFor="te-motivo" className="sm:col-span-2">
          <Input id="te-motivo" maxLength={300} value={f.motivo ?? ""} onChange={(e) => setF({ ...f, motivo: e.target.value || null })} placeholder="Ex.: estava de férias no fechamento" />
        </Field>
      </div>
    </FormDialog>
  );
}

function Excecoes({ excecoes, onNova }: { excecoes: TsExcecaoOut[] | undefined; onNova: () => void }) {
  const qc = useQueryClient();
  const [editar, setEditar] = useState<TsExcecaoOut | null>(null);
  const [cancelar, setCancelar] = useState<TsExcecaoOut | null>(null);
  const cancelarM = useMutation({
    mutationFn: (id: number) => api.post(`/faturamento/timesheet/excecoes/${id}/cancelar`),
    onSuccess: () => {
      toast.success("Exceção cancelada");
      setCancelar(null);
      qc.invalidateQueries({ queryKey: CHAVE_TS_PERIODOS });
    },
  });
  if (!excecoes) return <Skeleton className="h-40 rounded-xl" />;
  return (
    <>
      {excecoes.length === 0 ? (
        <EmptyState
          icone={UserCheck}
          titulo="Nenhuma exceção concedida"
          descricao="Quando alguém precisar lançar horas de uma data fechada, conceda uma exceção só para essa pessoa e por um tempo."
          acao={
            <Button onClick={onNova}>
              <UserCheck /> Conceder exceção a um profissional
            </Button>
          }
        />
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b bg-muted/40">
                <th scope="col" className={TH}>Profissional</th>
                <th scope="col" className={TH}>Data do timesheet liberada entre</th>
                <th scope="col" className={TH}>Disponível para lançamento entre</th>
                <th scope="col" className={TH}>Cadastrado por</th>
                <th scope="col" className={TH}>Cadastrado em</th>
                <th scope="col" className={TH}>Situação</th>
                <th scope="col" className={TH}>Cancelado em</th>
                <th scope="col" className={cn(TH, "w-24")}>
                  <span className="sr-only">Ações</span>
                </th>
              </tr>
            </thead>
            <tbody className="divide-y">
              {excecoes.map((e) => (
                <tr key={e.id} className={cn("hover:bg-accent/30", !e.ativa && "text-muted-foreground")}>
                  <td className={TD}>
                    <span className="font-medium">{e.profissional_nome}</span>
                    {e.motivo && <span className="block text-xs text-muted-foreground">{e.motivo}</span>}
                  </td>
                  <td className={cn(TD, MONO, "whitespace-nowrap")}>
                    {br(e.data_ts_de)} a {br(e.data_ts_ate)}
                  </td>
                  <td className={cn(TD, MONO, "whitespace-nowrap")}>
                    {br(e.disponivel_de)} a {br(e.disponivel_ate)}
                  </td>
                  <td className={TD}>{e.criado_por ?? "—"}</td>
                  <td className={cn(TD, "whitespace-nowrap")}>{dataHora(e.criado_em)}</td>
                  <td className={TD}>
                    {!e.ativa ? <Pill tom="neutral">Cancelada</Pill> : e.aberta_hoje ? <Pill tom="success">Ativa · valendo hoje</Pill> : <Pill tom="info">Ativa</Pill>}
                  </td>
                  <td className={cn(TD, "whitespace-nowrap")}>
                    {e.cancelado_em ? (
                      <>
                        {dataHora(e.cancelado_em)}
                        {e.cancelado_por && <span className="block text-xs">por {e.cancelado_por}</span>}
                      </>
                    ) : (
                      "—"
                    )}
                  </td>
                  <td className={cn(TD, "text-right whitespace-nowrap")}>
                    {e.ativa && (
                      <>
                        <Button variant="ghost" size="icon-sm" aria-label="Editar exceção" onClick={() => setEditar(e)}>
                          <Pencil />
                        </Button>
                        <Button variant="ghost" size="icon-sm" aria-label="Cancelar exceção" onClick={() => setCancelar(e)}>
                          <Ban />
                        </Button>
                      </>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <ExcecaoDialog aberto={!!editar} excecao={editar} onClose={() => setEditar(null)} />
      <ConfirmDialog
        open={!!cancelar}
        onOpenChange={(o) => !o && setCancelar(null)}
        titulo="Cancelar esta exceção?"
        descricao={cancelar ? `${cancelar.profissional_nome} deixa de poder lançar horas de ${faixa(cancelar.data_ts_de, cancelar.data_ts_ate)}. A exceção fica no histórico como cancelada.` : ""}
        confirmar="Cancelar exceção"
        destrutivo
        carregando={cancelarM.isPending}
        onConfirm={() => cancelar && cancelarM.mutate(cancelar.id)}
      />
    </>
  );
}

// ------------------------------------------------------------------------------------------------ tela
export function PeriodosTimesheetConfig() {
  const periodos = useQuery({ queryKey: [...CHAVE_TS_PERIODOS, "periodos"], queryFn: () => api.get<TsPeriodoOut[]>("/faturamento/timesheet/periodos") });
  const excecoes = useQuery({ queryKey: [...CHAVE_TS_PERIODOS, "excecoes"], queryFn: () => api.get<TsExcecaoOut[]>("/faturamento/timesheet/excecoes") });
  const [novoPeriodo, setNovoPeriodo] = useState(false);
  const [novaExcecao, setNovaExcecao] = useState(false);
  const ativas = excecoes.data?.filter((e) => e.ativa).length ?? 0;
  return (
    <div>
      <h2 className="mb-3 text-lg font-semibold">Período de Lançamento de Timesheet</h2>
      <QuadroVigente periodos={periodos.data} />
      <section className="card-surface overflow-hidden">
        <Tabs defaultValue="periodos">
          <div className="flex flex-wrap items-center gap-2 border-b p-3">
            <TabsList>
              <TabsTrigger value="periodos">Período de Lançamento de Timesheet</TabsTrigger>
              <TabsTrigger value="excecoes">
                Exceções Cadastradas para Profissionais
                {ativas > 0 && <span className="ml-1.5 rounded-full bg-brand/15 px-1.5 text-[11px] text-info-ink">{ativas}</span>}
              </TabsTrigger>
            </TabsList>
            <div className="ml-auto flex flex-wrap gap-2">
              <Button variant="outline" onClick={() => setNovaExcecao(true)}>
                <UserCheck /> Conceder exceção a um profissional
              </Button>
              <Button onClick={() => setNovoPeriodo(true)}>
                <CalendarPlus /> Definir período para timesheet
              </Button>
            </div>
          </div>
          <TabsContent value="periodos" className="m-0">
            <Periodos periodos={periodos.data} onNovo={() => setNovoPeriodo(true)} />
          </TabsContent>
          <TabsContent value="excecoes" className="m-0">
            <Excecoes excecoes={excecoes.data} onNova={() => setNovaExcecao(true)} />
          </TabsContent>
        </Tabs>
      </section>
      <PeriodoDialog aberto={novoPeriodo} periodo={null} onClose={() => setNovoPeriodo(false)} />
      <ExcecaoDialog aberto={novaExcecao} excecao={null} onClose={() => setNovaExcecao(false)} />
    </div>
  );
}
