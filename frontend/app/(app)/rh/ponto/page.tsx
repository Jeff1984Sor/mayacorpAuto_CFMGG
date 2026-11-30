"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CalendarClock, Clock, FileDown, Lock, LockOpen, Pencil, Plus, Timer, Trash2, UserCheck, UserX } from "lucide-react";
import { useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { toast } from "sonner";

import { ConfirmDialog } from "@/components/mayacorp/confirm-dialog";
import { Segmented, TableCard, TableSkeleton, Toolbar } from "@/components/mayacorp/data-table";
import { EmptyState } from "@/components/mayacorp/empty-state";
import { Field, NativeSelect } from "@/components/mayacorp/form";
import { FormDialog } from "@/components/mayacorp/form-dialog";
import { KpiCard } from "@/components/mayacorp/kpi-card";
import { PageHeader } from "@/components/mayacorp/page-header";
import { SemAcesso } from "@/components/mayacorp/sem-acesso";
import { Pill } from "@/components/mayacorp/status-badge";
import { EspelhoTabela, FechadoPill, MesNav, SaldoTexto, StatusDia, TotaisMes, usePessoas } from "@/components/rh_ponto/comum";
import { AjustesLista, DecidirAjuste } from "@/components/rh_ponto/meu";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { api, baixar } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { data as fmtData, dataHora } from "@/lib/format";
import {
  type AjusteOut,
  DIAS_SEMANA,
  type EscalaOut,
  type EspelhoOut,
  type FechamentoOut,
  hhmm,
  MESES,
  mesAnterior,
  type PainelHoje,
  ROTULO_BATIDA,
  TIPOS_BATIDA,
  type TipoBatida,
  type VinculoOut,
} from "@/lib/rh_ponto";

const inval = (qc: ReturnType<typeof useQueryClient>) => qc.invalidateQueries({ queryKey: ["rh-ponto"] });

// ------------------------------------------------------------------ Hoje
function AbaHoje({ podeAprovar }: { podeAprovar: boolean }) {
  const q = useQuery({ queryKey: ["rh-ponto", "hoje"], queryFn: () => api.get<PainelHoje>("/rh/ponto/hoje"), refetchInterval: 60_000 });
  const d = q.data;
  return (
    <div className="flex flex-col gap-4">
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <KpiCard titulo="Bateram o ponto" valor={d ? `${d.bateram}/${d.linhas.length}` : "—"} icone={UserCheck} carregando={!d} indice={0} />
        <KpiCard titulo="Atrasos hoje" valor={d?.atrasados ?? "—"} icone={Timer} carregando={!d} indice={1} />
        <KpiCard titulo="Ainda sem registro" valor={d?.sem_registro ?? "—"} icone={UserX} carregando={!d} indice={2} />
        <KpiCard titulo="Ajustes pendentes" valor={d?.ajustes_pendentes ?? "—"} icone={Pencil} carregando={!d} indice={3} dica={podeAprovar ? "Decida na aba Ajustes" : undefined} />
      </div>
      <TableCard>
        {!d ? (
          <TableSkeleton colunas={8} />
        ) : d.linhas.length === 0 ? (
          <EmptyState icone={Clock} titulo="Nenhum colaborador" descricao="Cadastre a equipe em RH › Colaboradores." />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[860px] text-sm">
              <thead className="border-b bg-muted/40 text-left text-xs text-muted-foreground">
                <tr>
                  <th className="px-4 py-2.5 font-medium">Colaborador</th>
                  {TIPOS_BATIDA.map((t) => (
                    <th key={t} className="px-3 py-2.5 font-medium">
                      {ROTULO_BATIDA[t]}
                    </th>
                  ))}
                  <th className="px-3 py-2.5 text-right font-medium">Trabalhado</th>
                  <th className="px-3 py-2.5 font-medium">Situação</th>
                  <th className="px-3 py-2.5 text-right font-medium">Banco</th>
                </tr>
              </thead>
              <tbody className="divide-y">
                {d.linhas.map((l) => (
                  <tr key={l.usuario_id}>
                    <td className="px-4 py-2.5">
                      <p className="font-medium">{l.nome}</p>
                      <p className="text-[11px] text-muted-foreground">{[l.cargo, l.escala ?? "sem escala"].filter(Boolean).join(" · ")}</p>
                    </td>
                    {TIPOS_BATIDA.map((t) => (
                      <td key={t} className="px-3 py-2.5 font-mono tabular-nums">
                        {l[t] ?? "—"}
                      </td>
                    ))}
                    <td className="px-3 py-2.5 text-right font-mono tabular-nums">{l.trabalhado_min ? hhmm(l.trabalhado_min) : "—"}</td>
                    <td className="px-3 py-2.5">
                      <StatusDia d={l} />
                    </td>
                    <td className="px-3 py-2.5 text-right">
                      <SaldoTexto min={l.banco_min} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </TableCard>
    </div>
  );
}

// ------------------------------------------------------------------ Espelho
function BatidaDialog({ alvo, onClose }: { alvo: { usuario_id: number; data: string; atuais: Partial<Record<TipoBatida, string | null>> } | null; onClose: () => void }) {
  const qc = useQueryClient();
  const [f, setF] = useState({ chave: "", tipo: "entrada" as TipoBatida, hora: "", observacao: "" });
  const chave = alvo ? `${alvo.usuario_id}:${alvo.data}` : "";
  if (alvo && f.chave !== chave) {
    const tipo = TIPOS_BATIDA.find((t) => !alvo.atuais[t]) ?? "entrada";
    setF({ chave, tipo, hora: alvo.atuais[tipo] ?? "", observacao: "" });
  }
  const salvar = useMutation({
    mutationFn: () => api.post("/rh/ponto/batidas", { usuario_id: alvo!.usuario_id, data: alvo!.data, tipo: f.tipo, hora: f.hora, observacao: f.observacao || null }),
    onSuccess: () => {
      toast.success("Batida lançada");
      inval(qc);
      onClose();
    },
  });
  return (
    <FormDialog
      open={!!alvo}
      onOpenChange={(o) => !o && onClose()}
      titulo={`Lançar batida · ${alvo ? fmtData(alvo.data) : ""}`}
      descricao="Lançamento do RH (esquecimento, falha de acesso). Substitui a batida do mesmo tipo no dia e fica na auditoria."
      onSubmit={(e) => {
        e.preventDefault();
        salvar.mutate();
      }}
      salvando={salvar.isPending}
    >
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Tipo">
          <NativeSelect value={f.tipo} onChange={(e) => setF({ ...f, tipo: e.target.value as TipoBatida, hora: alvo?.atuais[e.target.value as TipoBatida] ?? f.hora })}>
            {TIPOS_BATIDA.map((t) => (
              <option key={t} value={t}>
                {ROTULO_BATIDA[t]} {alvo?.atuais[t] ? `(hoje ${alvo.atuais[t]})` : ""}
              </option>
            ))}
          </NativeSelect>
        </Field>
        <Field label="Horário" obrigatorio>
          <Input type="time" value={f.hora} onChange={(e) => setF({ ...f, hora: e.target.value })} required />
        </Field>
        <Field label="Observação" className="sm:col-span-2">
          <Input value={f.observacao} maxLength={200} onChange={(e) => setF({ ...f, observacao: e.target.value })} />
        </Field>
      </div>
    </FormDialog>
  );
}

function AbaEspelho({ usuarioInicial, podeEditar }: { usuarioInicial: number | null; podeEditar: boolean }) {
  const qc = useQueryClient();
  const pessoas = usePessoas();
  const hoje = new Date();
  const [uid, setUid] = useState<number | null>(usuarioInicial);
  const [mes, setMes] = useState({ ano: hoje.getFullYear(), mes: hoje.getMonth() + 1 });
  const [batida, setBatida] = useState<{ usuario_id: number; data: string; atuais: Partial<Record<TipoBatida, string | null>> } | null>(null);
  const [excluir, setExcluir] = useState<{ id: number; rot: string } | null>(null);
  const usuario = uid ?? pessoas.data?.[0]?.id ?? null;
  const esp = useQuery({
    queryKey: ["rh-ponto", "espelho", usuario, mes],
    queryFn: () => api.get<EspelhoOut>("/rh/ponto/espelho", { usuario_id: usuario, ...mes }),
    enabled: !!usuario,
  });
  const remover = useMutation({
    mutationFn: (id: number) => api.del(`/rh/ponto/batidas/${id}`),
    onSuccess: () => {
      toast.success("Batida excluída");
      setExcluir(null);
      inval(qc);
    },
  });
  const r = esp.data;
  return (
    <TableCard>
      <Toolbar>
        <div className="flex flex-wrap items-center gap-2">
          <NativeSelect aria-label="Colaborador" className="w-64" value={usuario ?? ""} onChange={(e) => setUid(Number(e.target.value))}>
            {pessoas.data?.map((p) => (
              <option key={p.id} value={p.id}>
                {p.nome}
              </option>
            ))}
          </NativeSelect>
          <MesNav ano={mes.ano} mes={mes.mes} onChange={setMes} />
          {r && <FechadoPill fechado={r.fechado} />}
        </div>
        {usuario && (
          <Button
            variant="outline"
            size="sm"
            onClick={() => baixar("/rh/ponto/espelho/pdf", { query: { usuario_id: usuario, ...mes } }, "espelho.pdf").catch(() => toast.error("Não foi possível gerar o PDF."))}
          >
            <FileDown /> Espelho em PDF
          </Button>
        )}
      </Toolbar>
      {r && (
        <div className="border-b p-3">
          <TotaisMes r={r} banco={r.banco_min} />
        </div>
      )}
      {!r ? (
        <TableSkeleton colunas={9} />
      ) : (
        <EspelhoTabela
          r={r}
          acao={(d) =>
            podeEditar && !r.fechado && d.status !== "futuro" ? (
              <Button variant="ghost" size="icon-sm" aria-label={`Lançar batida em ${fmtData(d.data)}`} onClick={() => setBatida({ usuario_id: r.usuario_id, data: d.data, atuais: d })}>
                <Plus />
              </Button>
            ) : null
          }
        />
      )}
      {r && r.batidas.length > 0 && (
        <details className="border-t px-4 py-3 text-sm">
          <summary className="cursor-pointer text-muted-foreground">Batidas do mês ({r.batidas.length}) com origem e IP</summary>
          <div className="mt-2 divide-y">
            {r.batidas.map((b) => (
              <div key={b.id} className="flex items-center justify-between gap-2 py-1.5">
                <span>
                  <span className="font-mono">{fmtData(b.data)} {b.hora}</span> · {b.tipo_rotulo}{" "}
                  <Pill tom={b.origem === "web" ? "neutral" : "info"}>{b.origem_rotulo}</Pill>
                  <span className="ml-1 text-xs text-muted-foreground">{[b.ip, b.observacao].filter(Boolean).join(" · ")}</span>
                </span>
                {podeEditar && !r.fechado && (
                  <Button variant="ghost" size="icon-sm" aria-label="Excluir batida" onClick={() => setExcluir({ id: b.id, rot: `${b.tipo_rotulo} de ${fmtData(b.data)} às ${b.hora}` })}>
                    <Trash2 />
                  </Button>
                )}
              </div>
            ))}
          </div>
        </details>
      )}
      <BatidaDialog alvo={batida} onClose={() => setBatida(null)} />
      <ConfirmDialog
        open={!!excluir}
        onOpenChange={(o) => !o && setExcluir(null)}
        titulo="Excluir a batida?"
        descricao={excluir?.rot}
        confirmar="Excluir"
        destrutivo
        carregando={remover.isPending}
        onConfirm={() => excluir && remover.mutate(excluir.id)}
      />
    </TableCard>
  );
}

// ------------------------------------------------------------------ Ajustes
function AbaAjustes({ podeAprovar }: { podeAprovar: boolean }) {
  const [status, setStatus] = useState<"pendente" | "aprovado" | "recusado">("pendente");
  const [decisao, setDecisao] = useState<{ a: AjusteOut; aprovar: boolean } | null>(null);
  const q = useQuery({ queryKey: ["rh-ponto", "ajustes", status], queryFn: () => api.get<AjusteOut[]>("/rh/ponto/ajustes", { status }) });
  return (
    <TableCard>
      <Toolbar>
        <Segmented
          value={status}
          onChange={setStatus}
          opcoes={[
            { value: "pendente", label: "Pendentes" },
            { value: "aprovado", label: "Aprovados" },
            { value: "recusado", label: "Recusados" },
          ]}
        />
      </Toolbar>
      {!q.data ? (
        <TableSkeleton colunas={3} />
      ) : q.data.length === 0 ? (
        <EmptyState icone={Pencil} titulo="Nenhum ajuste aqui" descricao="Os colaboradores pedem ajuste pelo Meu RH › Ponto." />
      ) : (
        <AjustesLista itens={q.data} decidir={podeAprovar ? (a, aprovar) => setDecisao({ a, aprovar }) : undefined} />
      )}
      <DecidirAjuste alvo={decisao} base="/rh/ponto/ajustes" onClose={() => setDecisao(null)} />
    </TableCard>
  );
}

// ------------------------------------------------------------------ Escalas
const ESCALA_VAZIA = { id: 0, nome: "", entrada: "09:00", saida: "18:00", intervalo_minutos: 60, dias_semana: [1, 2, 3, 4, 5], tolerancia_minutos: 10, ativa: true };

function AbaEscalas({ podeEditar }: { podeEditar: boolean }) {
  const qc = useQueryClient();
  const pessoas = usePessoas();
  const escalas = useQuery({ queryKey: ["rh-ponto", "escalas"], queryFn: () => api.get<EscalaOut[]>("/rh/ponto/escalas") });
  const vinculos = useQuery({ queryKey: ["rh-ponto", "vinculos"], queryFn: () => api.get<VinculoOut[]>("/rh/ponto/vinculos") });
  const [ed, setEd] = useState<typeof ESCALA_VAZIA | null>(null);
  const [vinc, setVinc] = useState<{ usuario_id: string; escala_id: string; vigente_desde: string } | null>(null);
  const [excluir, setExcluir] = useState<EscalaOut | null>(null);
  const salvar = useMutation({
    mutationFn: () => {
      const { id, ...corpo } = ed!;
      return id ? api.put(`/rh/ponto/escalas/${id}`, corpo) : api.post("/rh/ponto/escalas", corpo);
    },
    onSuccess: () => {
      toast.success("Escala salva");
      setEd(null);
      inval(qc);
    },
  });
  const remover = useMutation({
    mutationFn: (id: number) => api.del<{ mensagem: string }>(`/rh/ponto/escalas/${id}`),
    onSuccess: (r) => {
      toast.success(r.mensagem);
      setExcluir(null);
      inval(qc);
    },
  });
  const vincular = useMutation({
    mutationFn: () => api.post("/rh/ponto/vinculos", { usuario_id: Number(vinc!.usuario_id), escala_id: Number(vinc!.escala_id), vigente_desde: vinc!.vigente_desde }),
    onSuccess: () => {
      toast.success("Escala definida");
      setVinc(null);
      inval(qc);
    },
  });
  const desvincular = useMutation({
    mutationFn: (id: number) => api.del(`/rh/ponto/vinculos/${id}`),
    onSuccess: () => inval(qc),
  });
  const ativas = escalas.data?.filter((e) => e.ativa) ?? [];
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <TableCard>
        <div className="flex items-center justify-between border-b px-4 py-2.5">
          <span className="text-sm font-semibold">Escalas (jornadas)</span>
          {podeEditar && (
            <Button size="sm" onClick={() => setEd({ ...ESCALA_VAZIA })}>
              <Plus /> Nova escala
            </Button>
          )}
        </div>
        {!escalas.data ? (
          <TableSkeleton colunas={3} />
        ) : escalas.data.length === 0 ? (
          <EmptyState icone={CalendarClock} titulo="Nenhuma escala" descricao="Crie a jornada do escritório (ex.: 9h às 18h, segunda a sexta) e vincule aos colaboradores." />
        ) : (
          <div className="divide-y">
            {escalas.data.map((e) => (
              <div key={e.id} className={`flex items-center justify-between gap-2 px-4 py-2.5 text-sm ${e.ativa ? "" : "opacity-60"}`}>
                <div>
                  <p className="font-medium">
                    {e.nome} {!e.ativa && <Pill>Inativa</Pill>}
                  </p>
                  <p className="text-xs text-muted-foreground">
                    {e.entrada.slice(0, 5)}–{e.saida.slice(0, 5)} · intervalo {e.intervalo_minutos} min · {e.dias_semana.map((d) => DIAS_SEMANA[d]).join(", ")} · {hhmm(e.minutos_semana)}/semana ·
                    tolerância {e.tolerancia_minutos} min · {e.colaboradores} colaborador(es)
                  </p>
                </div>
                {podeEditar && (
                  <div className="flex shrink-0">
                    <Button variant="ghost" size="icon-sm" aria-label={`Editar ${e.nome}`} onClick={() => setEd({ ...e, entrada: e.entrada.slice(0, 5), saida: e.saida.slice(0, 5) })}>
                      <Pencil />
                    </Button>
                    <Button variant="ghost" size="icon-sm" aria-label={`Excluir ${e.nome}`} onClick={() => setExcluir(e)}>
                      <Trash2 />
                    </Button>
                  </div>
                )}
              </div>
            ))}
          </div>
        )}
      </TableCard>
      <TableCard>
        <div className="flex items-center justify-between border-b px-4 py-2.5">
          <span className="text-sm font-semibold">Escala de cada colaborador</span>
          {podeEditar && ativas.length > 0 && (
            <Button size="sm" variant="outline" onClick={() => setVinc({ usuario_id: "", escala_id: String(ativas[0].id), vigente_desde: new Date().toISOString().slice(0, 10) })}>
              <Plus /> Definir escala
            </Button>
          )}
        </div>
        {!vinculos.data ? (
          <TableSkeleton colunas={3} />
        ) : vinculos.data.length === 0 ? (
          <p className="p-4 text-sm text-muted-foreground">Ninguém tem escala ainda: sem escala, todo dia conta como folga.</p>
        ) : (
          <div className="divide-y">
            {vinculos.data.map((v) => (
              <div key={v.id} className={`flex items-center justify-between gap-2 px-4 py-2 text-sm ${v.vigente ? "" : "text-muted-foreground"}`}>
                <span>
                  <strong className="font-medium">{v.usuario}</strong> · {v.escala} desde {fmtData(v.vigente_desde)} {v.vigente && <Pill tom="success">Vigente</Pill>}
                </span>
                {podeEditar && (
                  <Button variant="ghost" size="icon-sm" aria-label="Remover vínculo" onClick={() => desvincular.mutate(v.id)}>
                    <Trash2 />
                  </Button>
                )}
              </div>
            ))}
          </div>
        )}
      </TableCard>
      <FormDialog
        open={!!ed}
        onOpenChange={(o) => !o && setEd(null)}
        titulo={ed?.id ? "Editar escala" : "Nova escala"}
        onSubmit={(e) => {
          e.preventDefault();
          salvar.mutate();
        }}
        salvando={salvar.isPending}
      >
        {ed && (
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Nome" obrigatorio className="sm:col-span-2">
              <Input value={ed.nome} maxLength={80} onChange={(e) => setEd({ ...ed, nome: e.target.value })} required />
            </Field>
            <Field label="Entrada" obrigatorio>
              <Input type="time" value={ed.entrada} onChange={(e) => setEd({ ...ed, entrada: e.target.value })} required />
            </Field>
            <Field label="Saída" obrigatorio>
              <Input type="time" value={ed.saida} onChange={(e) => setEd({ ...ed, saida: e.target.value })} required />
            </Field>
            <Field label="Intervalo (min)">
              <Input type="number" min={0} value={ed.intervalo_minutos} onChange={(e) => setEd({ ...ed, intervalo_minutos: Number(e.target.value) })} />
            </Field>
            <Field label="Tolerância de atraso (min)">
              <Input type="number" min={0} value={ed.tolerancia_minutos} onChange={(e) => setEd({ ...ed, tolerancia_minutos: Number(e.target.value) })} />
            </Field>
            <Field label="Dias de trabalho" className="sm:col-span-2">
              <div className="flex flex-wrap gap-1">
                {[1, 2, 3, 4, 5, 6, 7].map((d) => {
                  const on = ed.dias_semana.includes(d);
                  return (
                    <Button
                      key={d}
                      type="button"
                      size="sm"
                      variant={on ? "default" : "outline"}
                      aria-pressed={on}
                      onClick={() => setEd({ ...ed, dias_semana: on ? ed.dias_semana.filter((x) => x !== d) : [...ed.dias_semana, d] })}
                    >
                      {DIAS_SEMANA[d]}
                    </Button>
                  );
                })}
              </div>
            </Field>
            <label className="flex items-center gap-2 text-sm">
              <input type="checkbox" checked={ed.ativa} onChange={(e) => setEd({ ...ed, ativa: e.target.checked })} /> Ativa
            </label>
          </div>
        )}
      </FormDialog>
      <FormDialog
        open={!!vinc}
        onOpenChange={(o) => !o && setVinc(null)}
        titulo="Definir escala"
        descricao="A escala vale a partir da data escolhida; as anteriores continuam valendo para os dias antes dela."
        onSubmit={(e) => {
          e.preventDefault();
          vincular.mutate();
        }}
        salvando={vincular.isPending}
      >
        {vinc && (
          <div className="grid gap-4">
            <Field label="Colaborador" obrigatorio>
              <NativeSelect value={vinc.usuario_id} onChange={(e) => setVinc({ ...vinc, usuario_id: e.target.value })} required>
                <option value="">Escolha…</option>
                {pessoas.data?.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.nome}
                  </option>
                ))}
              </NativeSelect>
            </Field>
            <Field label="Escala" obrigatorio>
              <NativeSelect value={vinc.escala_id} onChange={(e) => setVinc({ ...vinc, escala_id: e.target.value })}>
                {ativas.map((e) => (
                  <option key={e.id} value={e.id}>
                    {e.nome}
                  </option>
                ))}
              </NativeSelect>
            </Field>
            <Field label="Vale a partir de" obrigatorio>
              <Input type="date" value={vinc.vigente_desde} onChange={(e) => setVinc({ ...vinc, vigente_desde: e.target.value })} required />
            </Field>
          </div>
        )}
      </FormDialog>
      <ConfirmDialog
        open={!!excluir}
        onOpenChange={(o) => !o && setExcluir(null)}
        titulo={`Excluir a escala ${excluir?.nome ?? ""}?`}
        descricao="Se ela já foi usada, fica inativa (o histórico do ponto depende dela)."
        confirmar="Excluir"
        destrutivo
        carregando={remover.isPending}
        onConfirm={() => excluir && remover.mutate(excluir.id)}
      />
    </div>
  );
}

// ------------------------------------------------------------------ Fechamento
function AbaFechamento({ podeEditar }: { podeEditar: boolean }) {
  const qc = useQueryClient();
  const hoje = new Date();
  const [mes, setMes] = useState(mesAnterior(hoje.getFullYear(), hoje.getMonth() + 1));
  const [confirmar, setConfirmar] = useState(false);
  const [reabrir, setReabrir] = useState<FechamentoOut | null>(null);
  const q = useQuery({ queryKey: ["rh-ponto", "fechamentos", mes], queryFn: () => api.get<FechamentoOut[]>("/rh/ponto/fechamentos", mes) });
  const fechar = useMutation({
    mutationFn: () => api.post<{ fechados: number; ja_fechados: number }>("/rh/ponto/fechamentos", mes),
    onSuccess: (r) => {
      toast.success(r.fechados ? `${r.fechados} colaborador(es) fechado(s)` : "Nada a fechar: já estava fechado");
      setConfirmar(false);
      inval(qc);
    },
  });
  const desfazer = useMutation({
    mutationFn: (id: number) => api.del<{ mensagem: string }>(`/rh/ponto/fechamentos/${id}`),
    onSuccess: (r) => {
      toast.success(r.mensagem);
      setReabrir(null);
      inval(qc);
    },
  });
  const nome = `${MESES[mes.mes - 1]} de ${mes.ano}`;
  return (
    <TableCard>
      <Toolbar>
        <MesNav ano={mes.ano} mes={mes.mes} onChange={setMes} />
        <div className="flex gap-2">
          <Button variant="outline" size="sm" onClick={() => baixar("/rh/ponto/exportar", { query: mes }, "ponto.xlsx").catch(() => toast.error("Não foi possível exportar."))}>
            <FileDown /> Exportar Excel
          </Button>
          {podeEditar && (
            <Button size="sm" onClick={() => setConfirmar(true)}>
              <Lock /> Fechar o mês
            </Button>
          )}
        </div>
      </Toolbar>
      {!q.data ? (
        <TableSkeleton colunas={7} />
      ) : q.data.length === 0 ? (
        <EmptyState icone={Lock} titulo={`${nome} ainda não foi fechado`} descricao="O fechamento guarda os totais de cada colaborador, leva o saldo ao banco de horas e trava as batidas do mês." />
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[820px] text-sm">
            <thead className="border-b bg-muted/40 text-left text-xs text-muted-foreground">
              <tr>
                <th className="px-4 py-2.5 font-medium">Colaborador</th>
                <th className="px-3 py-2.5 text-right font-medium">Previsto</th>
                <th className="px-3 py-2.5 text-right font-medium">Trabalhado</th>
                <th className="px-3 py-2.5 text-right font-medium">Saldo</th>
                <th className="px-3 py-2.5 text-right font-medium">Extras</th>
                <th className="px-3 py-2.5 text-right font-medium">Faltas</th>
                <th className="px-3 py-2.5 font-medium">Fechado</th>
                <th className="w-10 px-3 py-2.5" />
              </tr>
            </thead>
            <tbody className="divide-y">
              {q.data.map((f) => (
                <tr key={f.id}>
                  <td className="px-4 py-2.5 font-medium">{f.usuario}</td>
                  <td className="px-3 py-2.5 text-right font-mono">{hhmm(f.previsto_min)}</td>
                  <td className="px-3 py-2.5 text-right font-mono">{hhmm(f.trabalhado_min)}</td>
                  <td className="px-3 py-2.5 text-right">
                    <SaldoTexto min={f.saldo_min} />
                  </td>
                  <td className="px-3 py-2.5 text-right font-mono">{hhmm(f.extras_min)}</td>
                  <td className="px-3 py-2.5 text-right">{f.faltas}</td>
                  <td className="px-3 py-2.5 text-xs text-muted-foreground">
                    {dataHora(f.criado_em)} {f.fechado_por && `· ${f.fechado_por}`}
                  </td>
                  <td className="px-3 py-2.5">
                    {podeEditar && (
                      <Button variant="ghost" size="icon-sm" aria-label={`Reabrir ${f.usuario}`} onClick={() => setReabrir(f)}>
                        <LockOpen />
                      </Button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <ConfirmDialog
        open={confirmar}
        onOpenChange={setConfirmar}
        titulo={`Fechar o ponto de ${nome}?`}
        descricao="Todos os colaboradores ativos. Depois de fechado, ninguém bate, lança ou ajusta batidas deste mês (o RH pode reabrir). Ajustes pendentes impedem o fechamento."
        confirmar="Fechar o mês"
        carregando={fechar.isPending}
        onConfirm={() => fechar.mutate()}
      />
      <ConfirmDialog
        open={!!reabrir}
        onOpenChange={(o) => !o && setReabrir(null)}
        titulo={`Reabrir ${reabrir?.competencia ?? ""} de ${reabrir?.usuario ?? ""}?`}
        descricao="O saldo sai do banco de horas e as batidas do mês voltam a poder ser alteradas. Fica na auditoria."
        confirmar="Reabrir"
        destrutivo
        carregando={desfazer.isPending}
        onConfirm={() => reabrir && desfazer.mutate(reabrir.id)}
      />
    </TableCard>
  );
}

function PontoConteudo() {
  const { pode } = useAuth();
  const params = useSearchParams();
  const usuario = Number(params.get("usuario")) || null;
  if (!pode("rh_ponto.ver")) return <SemAcesso />;
  const podeEditar = pode("rh_ponto.editar");
  const podeAprovar = pode("rh_ponto.aprovar");
  return (
    <div>
      <PageHeader
        titulo="Ponto e jornada"
        descricao="Batidas do dia, espelho do mês, ajustes, escalas e fechamento (banco de horas)."
        icone={Clock}
        migalhas={[{ label: "RH", href: "/rh" }, { label: "Ponto" }]}
      />
      <Tabs defaultValue={usuario ? "espelho" : "hoje"}>
        <TabsList className="mb-4">
          <TabsTrigger value="hoje">Hoje</TabsTrigger>
          <TabsTrigger value="espelho">Espelho</TabsTrigger>
          <TabsTrigger value="ajustes">Ajustes</TabsTrigger>
          <TabsTrigger value="escalas">Escalas</TabsTrigger>
          <TabsTrigger value="fechamento">Fechamento</TabsTrigger>
        </TabsList>
        <TabsContent value="hoje">
          <AbaHoje podeAprovar={podeAprovar} />
        </TabsContent>
        <TabsContent value="espelho">
          <AbaEspelho usuarioInicial={usuario} podeEditar={podeEditar} />
        </TabsContent>
        <TabsContent value="ajustes">
          <AbaAjustes podeAprovar={podeAprovar} />
        </TabsContent>
        <TabsContent value="escalas">
          <AbaEscalas podeEditar={podeEditar} />
        </TabsContent>
        <TabsContent value="fechamento">
          <AbaFechamento podeEditar={podeEditar} />
        </TabsContent>
      </Tabs>
    </div>
  );
}

export default function PontoPage() {
  return (
    <Suspense>
      <PontoConteudo />
    </Suspense>
  );
}

