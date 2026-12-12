"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, ArrowLeft, Briefcase, CalendarClock, Clock, EyeOff, Lock, Paperclip, Pencil, Percent, Plus, Receipt, Sparkles, Timer, Trash2, Upload, UsersRound, Wallet } from "lucide-react";
import Link from "next/link";
import { useParams, useSearchParams } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { toast } from "sonner";

import { AndamentosCaso } from "@/components/faturamento/andamentos";
import { AnexosCaso } from "@/components/faturamento/anexos";
import { useAreas, useCampos } from "@/components/faturamento/campos-adicionais";
import { CasoIAMenu, PreencherCasoDialog, ResumoCasoSheet } from "@/components/faturamento/caso-ia";
import { CasoDialog } from "@/components/faturamento/caso/caso-dialog";
import { PartesCaso, usePartesDoTribunal } from "@/components/faturamento/caso/partes";
import { casoParaIn, normalizarCampos, useProfissionais } from "@/components/faturamento/dialogos";
import { AreaBadge, DetalhesCaso } from "@/components/faturamento/ficha-caso";
import { EncaminharDialog, SeloContaPagar, usePodeEncaminhar } from "@/components/faturamento/despesa-conta-pagar";
import { DespesaDialog, LancarRecibosDialog } from "@/components/faturamento/despesas-ia";
import { SeloReembolso } from "@/components/reembolsos/comum";
import { EnriquecerIA, erroHoras, HorasInput, minutosDe } from "@/components/faturamento/horas-input";
import { AvisoPeriodo, useDataFechada } from "@/components/faturamento/periodo-aberto";
import { TarefasCaso } from "@/components/faturamento/tarefas";
import { RegrasCobranca } from "@/components/faturamento/regras";
import { ComissaoDoCaso } from "@/components/comissoes/comissao-do-caso";
import { ProcessoDoCaso } from "@/components/tribunais/processo-do-caso";
import { ConfirmDialog } from "@/components/mayacorp/confirm-dialog";
import { EmptyState } from "@/components/mayacorp/empty-state";
import { Field, NativeSelect } from "@/components/mayacorp/form";
import { FormDialog } from "@/components/mayacorp/form-dialog";
import { Pill, StatusBadge } from "@/components/mayacorp/status-badge";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { Switch } from "@/components/ui/switch";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Textarea } from "@/components/ui/textarea";
import { abrirArquivo, api } from "@/lib/api";
import { useUsaContrato } from "@/lib/contrato";
import { useRecurso } from "@/lib/recursos";
import { useAuth } from "@/lib/auth";
import { TOM_STATUS_CASO } from "@/lib/casos";
import { type CasoIn, type CasoOut, type DespesaOut, hhmm, ROTULO_DESPESA, type TimesheetOut } from "@/lib/faturamento";
import { data, moeda, toNum } from "@/lib/format";
import { cn } from "@/lib/utils";

const hoje = () => new Date().toLocaleDateString("sv-SE");

function Travado({ codigo }: { codigo: string | null }) {
  return (
    <span className="inline-flex items-center gap-1 rounded-full bg-success/10 px-2 py-0.5 text-[11px] font-medium text-success-ink" title="Já faturado: não pode ser alterado">
      <Lock className="size-3" /> {codigo ?? "faturado"}
    </span>
  );
}

// ================================================================ timesheet
interface FormHoras {
  profissional_id: string;
  data: string;
  horas: string;
  descricao: string;
  faturavel: boolean;
}

function HorasForm({
  f,
  set,
  profs,
  idp,
  casoId,
  tentou,
  fixo,
}: {
  f: FormHoras;
  set: <K extends keyof FormHoras>(k: K, v: FormHoras[K]) => void;
  profs: ReturnType<typeof useProfissionais>;
  idp: string;
  casoId: number;
  tentou: boolean;
  /** Sem "Ver as horas de todos": a pessoa só lança as próprias horas. */
  fixo?: boolean;
}) {
  const prof = profs.data?.find((p) => String(p.id) === f.profissional_id);
  return (
    <div className="grid gap-3 sm:grid-cols-12">
      <Field label="Profissional" htmlFor={`${idp}-prof`} className="sm:col-span-4" dica={prof ? (prof.cargo_nome ?? <span className="text-warning-ink">Sem categoria: sem valor/hora na tabela</span>) : undefined}>
        <NativeSelect id={`${idp}-prof`} value={f.profissional_id} disabled={fixo} onChange={(e) => set("profissional_id", e.target.value)}>
          {profs.data?.map((p) => (
            <option key={p.id} value={p.id}>
              {p.nome}
              {!p.acesso_sistema ? " (sem acesso)" : ""}
            </option>
          ))}
        </NativeSelect>
      </Field>
      <Field label="Data" htmlFor={`${idp}-data`} className="sm:col-span-3">
        <Input id={`${idp}-data`} type="date" value={f.data} max={hoje()} onChange={(e) => set("data", e.target.value)} />
      </Field>
      <Field label="Horas" obrigatorio htmlFor={`${idp}-horas`} className="sm:col-span-2">
        <HorasInput id={`${idp}-horas`} value={f.horas} onChange={(v) => set("horas", v)} mostrarErro={tentou} />
      </Field>
      <div className="flex items-end pb-2 sm:col-span-3">
        <label className="flex items-center gap-2 text-sm">
          <Switch checked={f.faturavel} onCheckedChange={(v) => set("faturavel", v)} aria-label="Faturável" /> Faturável
        </label>
      </div>
      <Field label="Descrição" htmlFor={`${idp}-desc`} className="sm:col-span-12">
        <Textarea id={`${idp}-desc`} rows={2} value={f.descricao} onChange={(e) => set("descricao", e.target.value)} placeholder="O que foi feito, como vai aparecer na fatura" />
        <EnriquecerIA
          className="mt-1.5"
          valor={{ descricao: f.descricao }}
          onChange={(v) => set("descricao", v.descricao)}
          corpo={() => ({ tipo: "timesheet", texto: f.descricao, caso_id: casoId, minutos: minutosDe(f.horas) })}
        />
      </Field>
      <AvisoPeriodo profissionalId={f.profissional_id ? Number(f.profissional_id) : null} data={f.data} className="sm:col-span-12" />
    </div>
  );
}

function validarHoras(f: FormHoras) {
  const e = erroHoras(f.horas);
  if (e) return e;
  if (f.descricao.trim().length < 2) return "Descreva o que foi feito.";
  return null;
}
const corpoHoras = (f: FormHoras) => ({
  profissional_id: f.profissional_id ? Number(f.profissional_id) : null,
  data: f.data,
  minutos: minutosDe(f.horas),
  descricao: f.descricao.trim(),
  faturavel: f.faturavel,
});

function Timesheet({ caso }: { caso: CasoOut }) {
  const qc = useQueryClient();
  const { usuario, pode } = useAuth();
  const podeLancar = pode("timesheet.lancar");
  const profs = useProfissionais();
  const q = useQuery({ queryKey: ["fat", "timesheet", caso.id], queryFn: () => api.get<TimesheetOut[]>(`/faturamento/casos/${caso.id}/timesheet`) });
  const novo = (): FormHoras => ({ profissional_id: usuario ? String(usuario.id) : "", data: hoje(), horas: "", descricao: "", faturavel: true });
  const [f, setF] = useState<FormHoras>(novo);
  const [editar, setEditar] = useState<TimesheetOut | null>(null);
  const [fe, setFe] = useState<FormHoras>(novo);
  const [excluir, setExcluir] = useState<TimesheetOut | null>(null);
  const [tentou, setTentou] = useState(false);
  const [tentouEd, setTentouEd] = useState(false);
  /* eslint-disable react-hooks/set-state-in-effect -- profissional padrão = eu, quando o usuário carrega */
  useEffect(() => {
    if (usuario && !f.profissional_id) setF((o) => ({ ...o, profissional_id: String(usuario.id) }));
  }, [usuario, f.profissional_id]);
  /* eslint-enable react-hooks/set-state-in-effect */
  const invalidar = () => qc.invalidateQueries({ queryKey: ["fat"] });
  // período de lançamento (Configurações › Faturamento): avisa antes de o servidor recusar
  const fechadoNovo = useDataFechada(f.profissional_id ? Number(f.profissional_id) : null, f.data);
  const fechadoEdAntes = useDataFechada(editar?.profissional_id, editar?.data ?? "");
  const fechadoEdNovo = useDataFechada(fe.profissional_id ? Number(fe.profissional_id) : null, fe.data);
  const fechadoEd = fechadoEdAntes ?? fechadoEdNovo;
  const criar = useMutation({
    mutationFn: () => api.post(`/faturamento/casos/${caso.id}/timesheet`, corpoHoras(f)),
    onSuccess: () => {
      toast.success(`${hhmm(minutosDe(f.horas))} lançadas`);
      setF((o) => ({ ...novo(), profissional_id: o.profissional_id, data: o.data }));
      setTentou(false);
      invalidar();
    },
  });
  const salvar = useMutation({
    mutationFn: () => api.put(`/faturamento/timesheet/${editar!.id}`, corpoHoras(fe)),
    onSuccess: () => {
      toast.success("Lançamento atualizado");
      setEditar(null);
      invalidar();
    },
  });
  const remover = useMutation({
    mutationFn: (id: number) => api.del(`/faturamento/timesheet/${id}`),
    onSuccess: () => {
      toast.success("Lançamento excluído");
      setExcluir(null);
      invalidar();
    },
  });
  const lista = q.data ?? [];
  const totalMin = lista.reduce((a, t) => a + t.minutos, 0);
  const pendMin = lista.filter((t) => t.faturavel && !t.faturado).reduce((a, t) => a + t.minutos, 0);

  return (
    <div className="space-y-4">
      {podeLancar && caso.status === "aberto" && (
        <form
          className="card-surface p-4"
          onSubmit={(e) => {
            e.preventDefault();
            setTentou(true);
            const erro = validarHoras(f) ?? fechadoNovo;
            if (erro) return toast.error(erro);
            criar.mutate();
          }}
        >
          <h3 className="mb-3 flex items-center gap-2 text-sm font-semibold">
            <Timer className="size-4 text-info-ink" /> Lançar horas
          </h3>
          <HorasForm f={f} set={(k, v) => setF((o) => ({ ...o, [k]: v }))} profs={profs} idp="ts-novo" casoId={caso.id} tentou={tentou} fixo={!pode("timesheet.ver_todos")} />
          <div className="mt-3 flex justify-end">
            <Button type="submit" disabled={criar.isPending}>
              <Plus /> Lançar
            </Button>
          </div>
        </form>
      )}
      {q.isPending ? (
        <Skeleton className="h-40 rounded-2xl" />
      ) : lista.length === 0 ? (
        <div className="card-surface">
          <EmptyState icone={Clock} titulo="Nenhuma hora lançada" descricao="Use o formulário acima para registrar o tempo dedicado ao caso." />
        </div>
      ) : (
        <div className="card-surface overflow-hidden">
          <div className="flex flex-wrap gap-x-6 gap-y-1 border-b px-4 py-2.5 text-sm text-muted-foreground">
            <span>
              Total <strong className="font-mono text-foreground">{hhmm(totalMin)}</strong>
            </span>
            <span>
              A faturar <strong className="font-mono text-warning-ink">{hhmm(pendMin)}</strong>
            </span>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full min-w-[680px] text-sm">
              <thead className="border-b bg-muted/40 text-left text-xs text-muted-foreground">
                <tr>
                  <th className="px-4 py-2.5 font-medium">Data</th>
                  <th className="px-3 py-2.5 font-medium">Profissional</th>
                  <th className="px-3 py-2.5 font-medium">Descrição</th>
                  <th className="px-3 py-2.5 text-right font-medium">Horas</th>
                  <th className="px-3 py-2.5 font-medium">Situação</th>
                  <th className="w-20 px-3 py-2.5" />
                </tr>
              </thead>
              <tbody className="divide-y">
                {lista.map((t) => (
                  <tr key={t.id} className={cn("align-top", t.faturado && "bg-muted/20")}>
                    <td className="px-4 py-3 font-mono text-xs whitespace-nowrap">{data(t.data)}</td>
                    <td className="px-3 py-3">
                      <p className="font-medium">{t.profissional_nome}</p>
                      <p className="text-[11px] text-muted-foreground">{t.cargo_nome ?? "sem categoria"}</p>
                    </td>
                    <td className="max-w-md px-3 py-3 whitespace-pre-line">{t.descricao}</td>
                    <td className="px-3 py-3 text-right font-mono font-semibold tabular-nums">{hhmm(t.minutos)}</td>
                    <td className="px-3 py-3">
                      {t.faturado ? <Travado codigo={t.fatura_codigo} /> : t.faturavel ? <Pill tom="warning">a faturar</Pill> : <Pill tom="neutral">não faturável</Pill>}
                    </td>
                    <td className="px-3 py-3">
                      {podeLancar && !t.faturado && (
                        <div className="flex justify-end gap-0.5">
                          <Button
                            variant="ghost"
                            size="icon-sm"
                            aria-label="Editar lançamento"
                            onClick={() => {
                              setFe({ profissional_id: String(t.profissional_id), data: t.data, horas: hhmm(t.minutos), descricao: t.descricao, faturavel: t.faturavel });
                              setTentouEd(false);
                              setEditar(t);
                            }}
                          >
                            <Pencil />
                          </Button>
                          <Button variant="ghost" size="icon-sm" aria-label="Excluir lançamento" onClick={() => setExcluir(t)}>
                            <Trash2 />
                          </Button>
                        </div>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
      <FormDialog
        open={!!editar}
        onOpenChange={(o) => !o && setEditar(null)}
        titulo="Editar horas"
        largura="lg"
        salvando={salvar.isPending}
        onSubmit={(e) => {
          e.preventDefault();
          setTentouEd(true);
          const erro = validarHoras(fe) ?? fechadoEd;
          if (erro) return toast.error(erro);
          salvar.mutate();
        }}
      >
        <HorasForm f={fe} set={(k, v) => setFe((o) => ({ ...o, [k]: v }))} profs={profs} idp="ts-edit" casoId={caso.id} tentou={tentouEd} fixo={!pode("timesheet.ver_todos")} />
      </FormDialog>
      <ConfirmDialog
        open={!!excluir}
        onOpenChange={(o) => !o && setExcluir(null)}
        titulo="Excluir este lançamento de horas?"
        descricao={excluir ? `${hhmm(excluir.minutos)} de ${excluir.profissional_nome} em ${data(excluir.data)}.` : ""}
        confirmar="Excluir"
        destrutivo
        carregando={remover.isPending}
        onConfirm={() => excluir && remover.mutate(excluir.id)}
      />
    </div>
  );
}

// ================================================================ despesas
function Despesas({ caso }: { caso: CasoOut }) {
  const qc = useQueryClient();
  const { pode } = useAuth();
  const podeEditar = pode("casos.editar");
  const podeEncaminhar = usePodeEncaminhar();
  const q = useQuery({ queryKey: ["fat", "despesas", caso.id], queryFn: () => api.get<DespesaOut[]>(`/faturamento/casos/${caso.id}/despesas`) });
  const [dlg, setDlg] = useState<{ d: DespesaOut | null } | null>(null);
  const [lote, setLote] = useState(false);
  const [excluir, setExcluir] = useState<DespesaOut | null>(null);
  const [excluirConta, setExcluirConta] = useState(false);
  const [sel, setSel] = useState<Set<number>>(new Set());
  const [encaminhar, setEncaminhar] = useState<DespesaOut[]>([]);
  const upRef = useRef<HTMLInputElement>(null);
  const [upPara, setUpPara] = useState<number | null>(null);
  const remover = useMutation({
    mutationFn: ({ id, conta }: { id: number; conta: boolean }) => api.del<{ mensagem: string }>(`/faturamento/despesas/${id}${conta ? "?excluir_conta=true" : ""}`),
    onSuccess: (r) => {
      toast.success(r?.mensagem ?? "Despesa excluída");
      setExcluir(null);
      qc.invalidateQueries({ queryKey: ["fat"] });
      qc.invalidateQueries({ queryKey: ["fin"] });
    },
  });
  const enviar = useMutation({
    mutationFn: ({ id, f }: { id: number; f: File }) => {
      const fd = new FormData();
      fd.append("arquivo", f);
      return api.post(`/faturamento/despesas/${id}/comprovante`, fd);
    },
    onSuccess: () => {
      toast.success("Comprovante anexado");
      qc.invalidateQueries({ queryKey: ["fat", "despesas", caso.id] });
    },
  });
  const lista = q.data ?? [];
  const pend = lista.filter((d) => d.reembolsavel && !d.faturado).reduce((a, d) => a + toNum(d.valor), 0);
  // só as despesas sem conta podem ser encaminhadas (uma despesa → no máximo uma conta a pagar)
  // pedido de reembolso não é encaminhado: a conta nasce quando um administrador aprova (Financeiro › Reembolsos)
  const encaminhaveis = lista.filter((d) => !d.conta_pagar && !d.reembolso_situacao);
  const selecionadas = encaminhaveis.filter((d) => sel.has(d.id));
  const marcar = (id: number, v: boolean) =>
    setSel((s) => {
      const n = new Set(s);
      if (v) n.add(id);
      else n.delete(id);
      return n;
    });

  return (
    <div className="space-y-4">
      <input
        ref={upRef}
        type="file"
        accept="application/pdf,image/*"
        className="sr-only"
        aria-label="Comprovante"
        onChange={(e) => {
          const f = e.target.files?.[0];
          if (f && upPara) enviar.mutate({ id: upPara, f });
          e.target.value = "";
        }}
      />
      {q.isPending ? (
        <Skeleton className="h-40 rounded-2xl" />
      ) : lista.length === 0 ? (
        <div className="card-surface">
          <EmptyState
            icone={Wallet}
            titulo="Nenhuma despesa"
            descricao="Custas, cópias e deslocamentos lançados aqui viram Nota de Despesas para o cliente."
            acao={
              podeEditar && (
                <div className="flex flex-wrap justify-center gap-2">
                  <Button onClick={() => setLote(true)}>
                    <Sparkles /> Lançar recibos em lote
                  </Button>
                  <Button variant="outline" onClick={() => setDlg({ d: null })}>
                    <Plus /> Nova despesa
                  </Button>
                </div>
              )
            }
          />
        </div>
      ) : (
        <div className="card-surface overflow-hidden">
          <div className="flex flex-wrap items-center gap-x-6 gap-y-2 border-b px-4 py-2.5 text-sm text-muted-foreground">
            <span>
              Total <strong className="font-mono text-foreground">{moeda(lista.reduce((a, d) => a + toNum(d.valor), 0))}</strong>
            </span>
            <span>
              A reembolsar <strong className="font-mono text-warning-ink">{moeda(pend)}</strong>
            </span>
            {podeEncaminhar && selecionadas.length > 0 && (
              <Button size="sm" variant="outline" className="ml-auto" onClick={() => setEncaminhar(selecionadas)}>
                <CalendarClock /> Encaminhar {selecionadas.length} para Contas a pagar
              </Button>
            )}
            {podeEditar && (
              <Button size="sm" variant="outline" className={cn(!(podeEncaminhar && selecionadas.length > 0) && "ml-auto")} onClick={() => setLote(true)}>
                <Sparkles /> Lançar recibos em lote
              </Button>
            )}
            {podeEditar && (
              <Button size="sm" onClick={() => setDlg({ d: null })}>
                <Plus /> Nova despesa
              </Button>
            )}
          </div>
          <div className="overflow-x-auto">
            <table className="w-full min-w-[720px] text-sm">
              <thead className="border-b bg-muted/40 text-left text-xs text-muted-foreground">
                <tr>
                  {podeEncaminhar && (
                    <th className="w-8 pl-4">
                      <Checkbox
                        checked={encaminhaveis.length > 0 && selecionadas.length === encaminhaveis.length}
                        disabled={encaminhaveis.length === 0}
                        onCheckedChange={(v) => setSel(v ? new Set(encaminhaveis.map((d) => d.id)) : new Set())}
                        aria-label="Selecionar as despesas sem conta a pagar"
                      />
                    </th>
                  )}
                  <th className="px-4 py-2.5 font-medium">Data</th>
                  <th className="px-3 py-2.5 font-medium">Tipo</th>
                  <th className="px-3 py-2.5 font-medium">Descrição</th>
                  <th className="px-3 py-2.5 text-right font-medium">Valor</th>
                  <th className="px-3 py-2.5 font-medium">Comprovante</th>
                  <th className="px-3 py-2.5 font-medium">Situação</th>
                  <th className="w-20 px-3 py-2.5" />
                </tr>
              </thead>
              <tbody className="divide-y">
                {lista.map((d) => (
                  <tr key={d.id} className={cn(d.faturado && "bg-muted/20")}>
                    {podeEncaminhar && (
                      <td className="pl-4">
                        {!d.conta_pagar && !d.reembolso_situacao && <Checkbox checked={sel.has(d.id)} onCheckedChange={(v) => marcar(d.id, !!v)} aria-label={`Selecionar ${d.descricao}`} />}
                      </td>
                    )}
                    <td className="px-4 py-3 font-mono text-xs whitespace-nowrap">{data(d.data)}</td>
                    <td className="px-3 py-3">{ROTULO_DESPESA[d.tipo]}</td>
                    <td className="max-w-sm px-3 py-3">
                      <p>{d.descricao}</p>
                      {d.lancado_por && <p className="text-[11px] text-muted-foreground">por {d.lancado_por}</p>}
                    </td>
                    <td className="px-3 py-3 text-right font-mono font-semibold whitespace-nowrap tabular-nums">{moeda(d.valor)}</td>
                    <td className="px-3 py-3">
                      {d.tem_comprovante ? (
                        <Button variant="ghost" size="xs" onClick={() => abrirArquivo(`/faturamento/despesas/${d.id}/comprovante`)}>
                          <Paperclip /> Ver
                        </Button>
                      ) : podeEditar && !d.faturado ? (
                        <Button
                          variant="ghost"
                          size="xs"
                          disabled={enviar.isPending}
                          onClick={() => {
                            setUpPara(d.id);
                            upRef.current?.click();
                          }}
                        >
                          <Upload /> Anexar
                        </Button>
                      ) : (
                        <span className="text-xs text-muted-foreground">—</span>
                      )}
                    </td>
                    <td className="px-3 py-3">
                      <div className="flex flex-col items-start gap-1">
                        {d.faturado ? <Travado codigo={d.fatura_codigo} /> : d.reembolsavel ? <Pill tom="warning">a reembolsar</Pill> : <Pill tom="neutral">do escritório</Pill>}
                        {d.reembolso_situacao && <SeloReembolso situacao={d.reembolso_situacao} nome={d.reembolso_usuario_nome} />}
                        {d.conta_pagar && <SeloContaPagar conta={d.conta_pagar} />}
                      </div>
                    </td>
                    <td className="px-3 py-3">
                      <div className="flex justify-end gap-0.5">
                        {podeEncaminhar && !d.conta_pagar && !d.reembolso_situacao && (
                          <Button variant="ghost" size="icon-sm" aria-label="Encaminhar para Contas a pagar" title="Encaminhar para Contas a pagar" onClick={() => setEncaminhar([d])}>
                            <CalendarClock />
                          </Button>
                        )}
                      {podeEditar && !d.faturado && (
                        <>
                          <Button variant="ghost" size="icon-sm" aria-label="Editar despesa" onClick={() => setDlg({ d })}>
                            <Pencil />
                          </Button>
                          <Button
                            variant="ghost"
                            size="icon-sm"
                            aria-label="Excluir despesa"
                            onClick={() => {
                              setExcluirConta(false);
                              setExcluir(d);
                            }}
                          >
                            <Trash2 />
                          </Button>
                        </>
                      )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
      <DespesaDialog open={!!dlg} onOpenChange={(o) => !o && setDlg(null)} casoId={caso.id} despesa={dlg?.d ?? null} />
      <LancarRecibosDialog open={lote} onOpenChange={setLote} casoId={caso.id} />
      <EncaminharDialog despesas={encaminhar} onClose={() => setEncaminhar([])} onFeito={() => setSel(new Set())} />
      <ConfirmDialog
        open={!!excluir}
        onOpenChange={(o) => !o && setExcluir(null)}
        titulo="Excluir esta despesa?"
        descricao={
          excluir
            ? `${excluir.descricao} · ${moeda(excluir.valor)}` +
              (excluir.conta_pagar?.status === "pago" ? `. A conta a pagar #${excluir.conta_pagar.id} já foi paga e continua no Financeiro.` : "")
            : ""
        }
        confirmar="Excluir"
        destrutivo
        carregando={remover.isPending}
        onConfirm={() => excluir && remover.mutate({ id: excluir.id, conta: excluirConta })}
      >
        {excluir?.conta_pagar && excluir.conta_pagar.status !== "pago" && (
          <label className="flex items-start gap-2 rounded-xl border p-3 text-sm">
            <Switch
              checked={excluirConta}
              onCheckedChange={setExcluirConta}
              disabled={!pode("contas_pagar.excluir")}
              aria-label="Excluir também a conta a pagar"
            />
            <span>
              Excluir também a conta a pagar #{excluir.conta_pagar.id} (em aberto)
              <span className="block text-xs text-muted-foreground">Sem marcar, a conta continua no Financeiro, sem a ligação com a despesa.</span>
            </span>
          </label>
        )}
      </ConfirmDialog>
    </div>
  );
}

export default function CasoPage() {
  const usaContrato = useUsaContrato();
  const { id } = useParams<{ id: string }>();
  const cid = Number(id);
  const qc = useQueryClient();
  const { pode, administrador } = useAuth();
  const podeEditar = pode("casos.editar");
  // aba Comissão: só administradores, e só com o módulo de comissões no plano
  const temComissoes = useRecurso("comissoes");
  const verComissao = administrador && temComissoes;
  // ?aba=partes: o novo caso salva e cai direto na aba Partes
  const abaDaUrl = useSearchParams().get("aba");
  const [aba, setAba] = useState(abaDaUrl ?? "detalhes");
  const [editar, setEditar] = useState(false);
  const [preencher, setPreencher] = useState(false);
  const [resumo, setResumo] = useState(false);
  const q = useQuery({ queryKey: ["fat", "caso", cid], queryFn: () => api.get<CasoOut>(`/faturamento/casos/${cid}`) });
  // caso antigo com número CNJ que nunca recebeu as partes do tribunal: a ficha busca sozinha, uma vez
  usePartesDoTribunal(q.data, podeEditar);
  const areas = useAreas();
  const campos = useCampos();
  const aplicarIA = useMutation({
    mutationFn: (patch: Partial<CasoIn>) => {
      const base = casoParaIn(q.data!);
      const corpo: CasoIn = { ...base, ...patch, campos: normalizarCampos({ ...base.campos, ...(patch.campos ?? {}) }, campos.data ?? []) };
      return api.put<CasoOut>(`/faturamento/casos/${cid}`, corpo);
    },
    onSuccess: (r) => {
      qc.setQueryData(["fat", "caso", cid], r);
      qc.invalidateQueries({ queryKey: ["fat"] });
      setPreencher(false);
      toast.success("Ficha atualizada com as sugestões da IA");
    },
  });
  if (q.isPending) return <Skeleton className="h-48 rounded-2xl" />;
  if (!q.data) return <EmptyState icone={Briefcase} titulo="Caso não encontrado" />;
  const c = q.data;

  return (
    <div>
      <Link
        href={usaContrato ? `/faturamento/contratos/${c.contrato_id}` : "/faturamento/casos"}
        className="mb-3 inline-flex items-center gap-1 text-xs text-muted-foreground hover:text-foreground"
      >
        <ArrowLeft className="size-3.5" /> {usaContrato ? `Contrato #${c.contrato_numero} ${c.contrato_nome}` : "Casos"}
      </Link>
      <div className="card-surface relative mb-5 overflow-hidden p-5">
        <div className="absolute inset-x-0 top-0 h-1.5" style={{ background: c.area_cor ? c.area_cor : undefined }} />
        {!c.area_cor && <div className="brand-gradient absolute inset-x-0 top-0 h-1.5" />}
        <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <span className="font-mono text-sm text-muted-foreground">Caso #{c.numero}</span>
              <h1 className="text-2xl font-semibold tracking-tight">{c.titulo}</h1>
              <StatusBadge tom={TOM_STATUS_CASO[c.status] ?? "neutral"} label={c.status_nome} />
              <Pill tom="brand">{c.tipo_caso_nome}</Pill>
              {c.tipo_nome && c.tipo_nome !== c.tipo_caso_nome && <Pill tom="neutral">{c.tipo_nome}</Pill>}
              {c.sigiloso && (
                <Pill tom="warning">
                  <EyeOff className="size-3" /> Sigiloso
                </Pill>
              )}
              <AreaBadge nome={c.area_nome} cor={c.area_cor} />
            </div>
            <p className="mt-1 text-sm text-muted-foreground">
              <span className="font-medium text-foreground">{c.tomador_nome}</span>
              {c.numero_processo && (
                <>
                  {" "}
                  · <span className="font-mono">{c.numero_processo}</span>
                </>
              )}
              {c.partes_resumo && c.partes_resumo !== c.tomador_nome ? ` · ${c.partes_resumo}` : c.parte_contraria && !c.partes_resumo ? ` · contra ${c.parte_contraria}` : ""}
              {c.responsavel_nome && ` · resp. ${c.responsavel_nome}`}
              {c.data_abertura && ` · aberto em ${data(c.data_abertura)}`}
            </p>
          </div>
          <div className="flex shrink-0 gap-2">
            <CasoIAMenu podeEditar={podeEditar} onPreencher={() => setPreencher(true)} onResumir={() => setResumo(true)} />
            {podeEditar && (
              <Button variant="outline" size="sm" onClick={() => setEditar(true)}>
                <Pencil /> Editar
              </Button>
            )}
          </div>
        </div>
      </div>

      {c.pendentes_reclassificacao > 0 && aba !== "partes" && (
        <div className="mb-4 flex flex-wrap items-center gap-x-3 gap-y-2 rounded-xl border border-warning/30 bg-warning/8 px-4 py-3 text-sm">
          <AlertTriangle className="size-4 shrink-0 text-warning-ink" />
          <span className="min-w-0 flex-1">
            <strong className="font-medium">
              {c.pendentes_reclassificacao} parte{c.pendentes_reclassificacao > 1 ? "s" : ""} do caso para revisar.
            </strong>{" "}
            O papel veio da migração ou de uma troca de tipo: confira o bloco e a qualificação de cada uma.
          </span>
          <Button variant="outline" size="sm" onClick={() => setAba("partes")}>
            <UsersRound /> Revisar partes
          </Button>
        </div>
      )}
      {c.aviso_cnj_duplicado && (
        <div className="mb-4 flex flex-wrap items-center gap-x-2 gap-y-1 rounded-xl border border-warning/30 bg-warning/8 px-4 py-3 text-sm">
          <AlertTriangle className="size-4 shrink-0 text-warning-ink" />
          <span>
            O mesmo número de processo também está no caso{" "}
            <Link href={`/faturamento/casos/${c.aviso_cnj_duplicado.caso_id}`} className="font-medium text-info-ink hover:underline">
              #{c.aviso_cnj_duplicado.numero} {c.aviso_cnj_duplicado.titulo}
            </Link>
            .
          </span>
        </div>
      )}

      <ProcessoDoCaso casoId={c.id} numeroProcesso={c.numero_processo} />

      <Tabs value={aba} onValueChange={(v) => setAba(String(v))}>
        <div className="-mx-1 overflow-x-auto px-1">
          <TabsList>
            <TabsTrigger value="detalhes">Detalhes</TabsTrigger>
            <TabsTrigger value="partes">
              <UsersRound /> Partes
              {c.pendentes_reclassificacao > 0 && <span className="size-1.5 rounded-full bg-warning" aria-label="há partes para revisar" />}
            </TabsTrigger>
            <TabsTrigger value="andamentos">
              Andamentos{c.qtd_andamentos > 0 && <span className="text-xs text-muted-foreground tabular-nums">{c.qtd_andamentos}</span>}
            </TabsTrigger>
            <TabsTrigger value="tarefas" className={cn(!pode("tarefas.ver") && "hidden")}>
              Tarefas{c.qtd_tarefas_abertas > 0 && <span className="text-xs text-muted-foreground tabular-nums">{c.qtd_tarefas_abertas}</span>}
            </TabsTrigger>
            <TabsTrigger value="timesheet" className={cn(!pode("timesheet.ver") && "hidden")}>
              <Clock /> Timesheet
            </TabsTrigger>
            <TabsTrigger value="despesas">
              <Receipt /> Despesas
            </TabsTrigger>
            <TabsTrigger value="anexos">
              Anexos{c.qtd_anexos > 0 && <span className="text-xs text-muted-foreground tabular-nums">{c.qtd_anexos}</span>}
            </TabsTrigger>
            <TabsTrigger value="regra">Regra de Cobrança</TabsTrigger>
            {verComissao && (
              <TabsTrigger value="comissao">
                <Percent /> Comissão
              </TabsTrigger>
            )}
          </TabsList>
        </div>
        <TabsContent value="detalhes" className="pt-4">
          <DetalhesCaso caso={c} irPara={setAba} podeEditar={podeEditar} onEditar={() => setEditar(true)} />
        </TabsContent>
        <TabsContent value="partes" className="pt-4">
          <PartesCaso caso={c} podeEditar={podeEditar} />
        </TabsContent>
        <TabsContent value="andamentos" className="pt-4">
          <AndamentosCaso casoId={c.id} />
        </TabsContent>
        <TabsContent value="tarefas" className="pt-4">
          <TarefasCaso casoId={c.id} />
        </TabsContent>
        <TabsContent value="timesheet" className="pt-4">
          <Timesheet caso={c} />
        </TabsContent>
        <TabsContent value="despesas" className="pt-4">
          <Despesas caso={c} />
        </TabsContent>
        <TabsContent value="anexos" className="pt-4">
          <AnexosCaso casoId={c.id} onVerDespesa={() => setAba("despesas")} />
        </TabsContent>
        <TabsContent value="regra" className="pt-4">
          <RegrasCobranca
            contratoId={c.contrato_id}
            casoId={c.id}
            vazioTexto={`Sem regra própria, o caso segue as regras do ${usaContrato ? "contrato" : "cliente"}. Crie uma se este caso é cobrado de outro jeito (ex.: êxito, valor fixo do processo).`}
          />
        </TabsContent>
        {verComissao && (
          <TabsContent value="comissao" className="pt-4">
            <ComissaoDoCaso casoId={c.id} />
          </TabsContent>
        )}
      </Tabs>
      <CasoDialog open={editar} onOpenChange={setEditar} contratoId={c.contrato_id} caso={c} />
      <PreencherCasoDialog
        open={preencher}
        onOpenChange={setPreencher}
        atual={casoParaIn(c)}
        areas={areas.data ?? []}
        campos={campos.data ?? []}
        aplicando={aplicarIA.isPending}
        onAplicar={(patch) => aplicarIA.mutate(patch)}
      />
      <ResumoCasoSheet casoId={c.id} titulo={`Caso #${c.numero} · ${c.titulo}`} aberto={resumo} onOpenChange={setResumo} />
    </div>
  );
}
