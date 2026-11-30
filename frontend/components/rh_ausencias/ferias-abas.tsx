"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, CalendarDays, ChevronLeft, ChevronRight, Download, Inbox, Palmtree, Pencil, Plus, Trash2, UserX } from "lucide-react";
import { useMemo, useState } from "react";
import { toast } from "sonner";

import { linhaClicavel, Segmented, TableCard, TableSkeleton, Toolbar } from "@/components/mayacorp/data-table";
import { EmptyState } from "@/components/mayacorp/empty-state";
import { Field, NativeSelect, SwitchRow } from "@/components/mayacorp/form";
import { FormDialog } from "@/components/mayacorp/form-dialog";
import { KpiCard } from "@/components/mayacorp/kpi-card";
import { Pill } from "@/components/mayacorp/status-badge";
import { CorTipo, SituacaoPedido } from "@/components/rh_ausencias/comum";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Switch } from "@/components/ui/switch";
import { api, baixar } from "@/lib/api";
import { data } from "@/lib/format";
import {
  type AusenciaOut,
  type CalendarioOut,
  type ConfigFerias,
  type FeriadoOut,
  type PessoaRH,
  periodoTexto,
  type ResumoFerias,
  type SaldosOut,
  type StatusAusencia,
  type TipoAusencia,
  TOM_PERIODO,
  unidadeDias,
} from "@/lib/rh_ausencias";
import { cn } from "@/lib/utils";

const MESES = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"];
const MESES_LONGOS = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"];
const iso = (d: Date) => d.toLocaleDateString("sv-SE");

function ListaPedidos({ itens, vazio, onAbrir }: { itens: AusenciaOut[]; vazio: string; onAbrir: (id: number) => void }) {
  if (!itens.length) return <p className="px-4 py-6 text-center text-sm text-muted-foreground">{vazio}</p>;
  return (
    <ul className="divide-y">
      {itens.map((a) => (
        <li key={a.id} className={cn("flex items-center justify-between gap-3 px-4 py-2.5", linhaClicavel)} onClick={() => onAbrir(a.id)}>
          <div className="min-w-0">
            <p className="truncate text-sm font-medium">{a.usuario_nome}</p>
            <p className="truncate text-xs text-muted-foreground">
              <CorTipo cor={a.tipo_cor} nome={a.tipo_nome} /> · {periodoTexto(a)}
            </p>
          </div>
          <SituacaoPedido status={a.status} />
        </li>
      ))}
    </ul>
  );
}

// ------------------------------------------------------------------ visão geral
export function VisaoGeral({ onAbrir }: { onAbrir: (id: number) => void }) {
  const q = useQuery({ queryKey: ["rh-aus", "resumo"], queryFn: () => api.get<ResumoFerias>("/rh/ferias/resumo") });
  const r = q.data;
  return (
    <div className="space-y-5">
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <KpiCard titulo="Para você decidir" valor={r?.pendentes.length ?? 0} icone={Inbox} carregando={q.isPending} variacao={null} />
        <KpiCard titulo="Fora hoje" valor={r?.fora_hoje.length ?? 0} icone={UserX} carregando={q.isPending} indice={1} variacao={null} />
        <KpiCard titulo="Saindo nos próximos 30 dias" valor={r?.proximas.length ?? 0} icone={Palmtree} carregando={q.isPending} indice={2} variacao={null} />
        <KpiCard titulo="Férias vencendo ou vencidas" valor={r?.vencendo.length ?? 0} icone={AlertTriangle} carregando={q.isPending} indice={3} variacao={null} />
      </div>
      <div className="grid gap-4 lg:grid-cols-2">
        <TableCard>
          <h3 className="border-b px-4 py-3 text-sm font-semibold">Pedidos esperando a sua decisão</h3>
          <ListaPedidos itens={r?.pendentes ?? []} vazio="Nenhum pedido pendente para você." onAbrir={onAbrir} />
        </TableCard>
        <TableCard>
          <h3 className="border-b px-4 py-3 text-sm font-semibold">Quem está fora hoje</h3>
          <ListaPedidos itens={r?.fora_hoje ?? []} vazio="Todo mundo trabalhando hoje." onAbrir={onAbrir} />
        </TableCard>
        <TableCard>
          <h3 className="border-b px-4 py-3 text-sm font-semibold">Próximos 30 dias</h3>
          <ListaPedidos itens={r?.proximas ?? []} vazio="Ninguém sai nos próximos 30 dias." onAbrir={onAbrir} />
        </TableCard>
        <TableCard>
          <h3 className="border-b px-4 py-3 text-sm font-semibold">Férias vencendo ou vencidas</h3>
          {!r?.vencendo.length ? (
            <p className="px-4 py-6 text-center text-sm text-muted-foreground">Nenhum período em risco.</p>
          ) : (
            <ul className="divide-y">
              {r.vencendo.map((v, i) => (
                <li key={i} className="flex items-center justify-between gap-3 px-4 py-2.5 text-sm">
                  <span className="truncate font-medium">{v.nome}</span>
                  <span className="flex shrink-0 items-center gap-2 text-xs text-muted-foreground">
                    {v.saldo} dia(s) até {data(v.limite)} <Pill tom={TOM_PERIODO[v.status]}>{v.status === "vencido" ? "Vencido" : "Vencendo"}</Pill>
                  </span>
                </li>
              ))}
            </ul>
          )}
        </TableCard>
      </div>
    </div>
  );
}

// ------------------------------------------------------------------ pedidos
export function Pedidos({ pessoas, tipos, onAbrir, onNovo, podeEditar }: {
  pessoas: PessoaRH[];
  tipos: TipoAusencia[];
  onAbrir: (id: number) => void;
  onNovo: () => void;
  podeEditar: boolean;
}) {
  const [filtro, setFiltro] = useState({ usuario_id: 0, tipo_id: 0, status: "" as "" | StatusAusencia, de: "", ate: "" });
  const query = {
    usuario_id: filtro.usuario_id || undefined,
    tipo_id: filtro.tipo_id || undefined,
    status: filtro.status || undefined,
    de: filtro.de || undefined,
    ate: filtro.ate || undefined,
  };
  const q = useQuery({ queryKey: ["rh-aus", "pedidos", query], queryFn: () => api.get<AusenciaOut[]>("/rh/ausencias", query) });
  const itens = q.data ?? [];
  return (
    <TableCard>
      <Toolbar>
        <NativeSelect className="sm:w-56" value={filtro.usuario_id || ""} onChange={(e) => setFiltro({ ...filtro, usuario_id: Number(e.target.value) })} aria-label="Colaborador">
          <option value="">Todos os colaboradores</option>
          {pessoas.map((p) => (
            <option key={p.id} value={p.id}>
              {p.nome}
            </option>
          ))}
        </NativeSelect>
        <NativeSelect className="sm:w-48" value={filtro.tipo_id || ""} onChange={(e) => setFiltro({ ...filtro, tipo_id: Number(e.target.value) })} aria-label="Tipo">
          <option value="">Todos os tipos</option>
          {tipos.map((t) => (
            <option key={t.id} value={t.id}>
              {t.nome}
            </option>
          ))}
        </NativeSelect>
        <Segmented
          value={filtro.status || "todos"}
          onChange={(v) => setFiltro({ ...filtro, status: v === "todos" ? "" : (v as StatusAusencia) })}
          opcoes={[
            { value: "todos", label: "Todos" },
            { value: "pendente", label: "Pendentes" },
            { value: "aprovada", label: "Aprovados" },
            { value: "recusada", label: "Recusados" },
          ]}
        />
        <Input type="date" className="sm:w-40" value={filtro.de} onChange={(e) => setFiltro({ ...filtro, de: e.target.value })} aria-label="De" />
        <Input type="date" className="sm:w-40" value={filtro.ate} onChange={(e) => setFiltro({ ...filtro, ate: e.target.value })} aria-label="Até" />
        <Button variant="outline" className="sm:ml-auto" onClick={() => baixar("/rh/ausencias/exportar", { query }, "ausencias.xlsx").catch((e) => toast.error(e.message))}>
          <Download /> Excel
        </Button>
      </Toolbar>
      {q.isPending ? (
        <TableSkeleton colunas={6} />
      ) : itens.length === 0 ? (
        <EmptyState
          icone={Palmtree}
          titulo="Nenhum pedido encontrado"
          descricao="Os pedidos feitos no Meu RH ou registrados pelo RH aparecem aqui."
          acao={podeEditar && <Button onClick={onNovo}><Plus /> Registrar ausência</Button>}
        />
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[820px] text-sm">
            <thead className="border-b bg-muted/40 text-left text-xs text-muted-foreground">
              <tr>
                <th className="px-4 py-2.5 font-medium">Colaborador</th>
                <th className="px-3 py-2.5 font-medium">Tipo</th>
                <th className="px-3 py-2.5 font-medium">Período</th>
                <th className="px-3 py-2.5 text-right font-medium">Dias</th>
                <th className="px-3 py-2.5 font-medium">Situação</th>
                <th className="px-3 py-2.5 font-medium">Decidido por</th>
              </tr>
            </thead>
            <tbody className="divide-y">
              {itens.map((a) => (
                <tr key={a.id} className={linhaClicavel} onClick={() => onAbrir(a.id)}>
                  <td className="px-4 py-3 font-medium">{a.usuario_nome}</td>
                  <td className="px-3 py-3"><CorTipo cor={a.tipo_cor} nome={a.tipo_nome} /></td>
                  <td className="px-3 py-3 tabular-nums">{periodoTexto(a)}</td>
                  <td className="px-3 py-3 text-right tabular-nums" title={`${a.dias_uteis} útil(eis)`}>{a.dias_corridos}</td>
                  <td className="px-3 py-3"><SituacaoPedido status={a.status} /></td>
                  <td className="px-3 py-3 text-xs text-muted-foreground">{a.decidido_por_nome ?? "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </TableCard>
  );
}

// ------------------------------------------------------------------ calendário
export function Calendario({ onAbrir }: { onAbrir: (id: number) => void }) {
  const [ref, setRef] = useState(() => {
    const d = new Date();
    return new Date(d.getFullYear(), d.getMonth(), 1);
  });
  const ini = new Date(ref.getFullYear(), ref.getMonth(), 1);
  const fim = new Date(ref.getFullYear(), ref.getMonth() + 1, 0);
  const gradeIni = new Date(ini);
  gradeIni.setDate(ini.getDate() - ((ini.getDay() + 6) % 7));
  const dias = useMemo(() => {
    const out: Date[] = [];
    const d = new Date(gradeIni);
    while (out.length < 42 && (out.length % 7 !== 0 || d <= fim)) {
      out.push(new Date(d));
      d.setDate(d.getDate() + 1);
    }
    return out;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ref]);
  const de = iso(dias[0]);
  const ate = iso(dias[dias.length - 1]);
  const q = useQuery({ queryKey: ["rh-aus", "calendario", de, ate], queryFn: () => api.get<CalendarioOut>("/rh/ferias/calendario", { de, ate }) });
  const hoje = iso(new Date());
  const mover = (n: number) => setRef(new Date(ref.getFullYear(), ref.getMonth() + n, 1));
  return (
    <TableCard>
      <Toolbar>
        <Button variant="outline" size="icon-sm" onClick={() => mover(-1)} aria-label="Mês anterior"><ChevronLeft /></Button>
        <h3 className="min-w-40 text-center text-sm font-semibold capitalize">{MESES_LONGOS[ref.getMonth()]} de {ref.getFullYear()}</h3>
        <Button variant="outline" size="icon-sm" onClick={() => mover(1)} aria-label="Próximo mês"><ChevronRight /></Button>
        <Button variant="ghost" size="sm" onClick={() => setRef(new Date(new Date().getFullYear(), new Date().getMonth(), 1))}>Hoje</Button>
        <span className="text-xs text-muted-foreground sm:ml-auto">Pedidos pendentes aparecem tracejados.</span>
      </Toolbar>
      <div className="overflow-x-auto">
        <div className="grid min-w-[760px] grid-cols-7 border-t text-xs">
          {["seg", "ter", "qua", "qui", "sex", "sáb", "dom"].map((d) => (
            <div key={d} className="border-b bg-muted/40 px-2 py-1.5 font-medium text-muted-foreground uppercase">{d}</div>
          ))}
          {dias.map((d) => {
            const k = iso(d);
            const evs = (q.data?.eventos ?? []).filter((e) => e.data_inicio <= k && e.data_fim >= k);
            const feriado = q.data?.feriados.find((f) => f.data === k);
            const aniv = (q.data?.aniversarios ?? []).filter((x) => x.data === k);
            const fds = d.getDay() === 0 || d.getDay() === 6;
            return (
              <div
                key={k}
                className={cn(
                  "min-h-24 border-r border-b p-1.5",
                  d.getMonth() !== ref.getMonth() && "bg-muted/20 opacity-60",
                  (fds || feriado) && "bg-muted/40",
                )}
              >
                <div className="mb-1 flex items-center justify-between">
                  <span className={cn("grid size-6 place-items-center rounded-full tabular-nums", k === hoje && "bg-navy font-semibold text-white")}>{d.getDate()}</span>
                  {feriado && <span className="truncate text-[10px] text-muted-foreground" title={feriado.nome}>{feriado.nome}</span>}
                </div>
                <div className="space-y-0.5">
                  {evs.map((e) => (
                    <button
                      key={e.id}
                      type="button"
                      onClick={() => onAbrir(e.id)}
                      title={`${e.nome} · ${e.tipo_nome}${e.status === "pendente" ? " (pendente)" : ""}`}
                      className={cn("block w-full truncate rounded px-1 py-0.5 text-left text-[11px] text-white", e.status === "pendente" && "border border-dashed border-white/80 opacity-70")}
                      style={{ background: e.cor }}
                    >
                      {e.nome.split(" ")[0]} · {e.tipo_nome}
                    </button>
                  ))}
                  {aniv.map((x) => (
                    <p key={x.usuario_id} className="truncate text-[11px] text-warning-ink">🎂 {x.nome.split(" ")[0]}</p>
                  ))}
                </div>
              </div>
            );
          })}
        </div>
      </div>
    </TableCard>
  );
}

// ------------------------------------------------------------------ saldos
export function Saldos({ onPessoa }: { onPessoa: (id: number) => void }) {
  const [ano, setAno] = useState(new Date().getFullYear());
  const q = useQuery({ queryKey: ["rh-aus", "saldos", ano], queryFn: () => api.get<SaldosOut>("/rh/ferias/saldos", { ano }) });
  const s = q.data;
  return (
    <TableCard>
      <Toolbar>
        <Button variant="outline" size="icon-sm" onClick={() => setAno(ano - 1)} aria-label="Ano anterior"><ChevronLeft /></Button>
        <h3 className="text-sm font-semibold tabular-nums">{ano}</h3>
        <Button variant="outline" size="icon-sm" onClick={() => setAno(ano + 1)} aria-label="Próximo ano"><ChevronRight /></Button>
        {s && (
          <span className="text-xs text-muted-foreground sm:ml-auto">
            Regra: {s.dias_por_periodo} {unidadeDias(s.contagem)} a cada 12 meses de casa. Meses = {unidadeDias(s.contagem)} de férias aprovadas.
          </span>
        )}
      </Toolbar>
      {q.isPending ? (
        <TableSkeleton colunas={8} />
      ) : !s?.linhas.length ? (
        <EmptyState icone={CalendarDays} titulo="Ninguém na equipe" descricao="Cadastre os colaboradores com a data de admissão." />
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[1100px] text-sm">
            <thead className="border-b bg-muted/40 text-left text-xs text-muted-foreground">
              <tr>
                <th className="px-4 py-2.5 font-medium">Colaborador</th>
                {MESES.map((m) => <th key={m} className="px-1.5 py-2.5 text-center font-medium">{m}</th>)}
                <th className="px-2 py-2.5 text-right font-medium">No ano</th>
                <th className="px-2 py-2.5 text-right font-medium">Saldo</th>
                <th className="px-3 py-2.5 font-medium">Vence primeiro</th>
              </tr>
            </thead>
            <tbody className="divide-y">
              {s.linhas.map((l) => (
                <tr key={l.usuario_id} className={linhaClicavel} onClick={() => onPessoa(l.usuario_id)}>
                  <td className="px-4 py-2.5">
                    <p className="font-medium">{l.nome}</p>
                    <p className="text-[11px] text-muted-foreground">{l.data_admissao ? `Admissão ${data(l.data_admissao)}` : "Sem data de admissão"}</p>
                  </td>
                  {l.meses.map((n, i) => <td key={i} className={cn("px-1.5 py-2.5 text-center tabular-nums", !n && "text-muted-foreground/40")}>{n || "·"}</td>)}
                  <td className="px-2 py-2.5 text-right tabular-nums">{l.total_ano}</td>
                  <td className="px-2 py-2.5 text-right font-semibold tabular-nums">{l.saldo}</td>
                  <td className="px-3 py-2.5 text-xs">
                    {l.proximo_vencimento ? (
                      <span className="flex items-center gap-1.5">
                        {data(l.proximo_vencimento)}
                        {l.alerta && <Pill tom={l.vencido ? "danger" : "warning"}>{l.vencido ? "Vencido" : "Vencendo"}</Pill>}
                      </span>
                    ) : "—"}
                  </td>
                </tr>
              ))}
              <tr className="bg-muted/30 font-medium">
                <td className="px-4 py-2.5">Equipe</td>
                {s.totais.map((n, i) => <td key={i} className="px-1.5 py-2.5 text-center tabular-nums">{n || "·"}</td>)}
                <td className="px-2 py-2.5 text-right tabular-nums">{s.totais.reduce((a, b) => a + b, 0)}</td>
                <td colSpan={2} />
              </tr>
            </tbody>
          </table>
        </div>
      )}
    </TableCard>
  );
}

// ------------------------------------------------------------------ configurações: tipos, quem aprova, feriados
const TIPO_VAZIO = {
  nome: "",
  cor: "#7C8FFF",
  desconta_ferias: false,
  exige_anexo: false,
  exige_aprovacao: true,
  reserva_de_ferias: false,
  dias_por_periodo: 30,
  contagem: "corridos" as "corridos" | "uteis",
  aprovadores_ids: [] as number[],
  ativo: true,
};

function PessoasMulti({ pessoas, valor, onChange }: { pessoas: PessoaRH[]; valor: number[]; onChange: (v: number[]) => void }) {
  return (
    <div className="max-h-44 space-y-1 overflow-y-auto rounded-lg border p-2">
      {pessoas.filter((p) => p.acesso_sistema).map((p) => (
        <label key={p.id} className="flex items-center gap-2 text-sm">
          <Checkbox checked={valor.includes(p.id)} onCheckedChange={(v) => onChange(v ? [...valor, p.id] : valor.filter((x) => x !== p.id))} />
          {p.nome}
        </label>
      ))}
    </div>
  );
}

export function Configuracoes({ pessoas, tipos, podeEditar }: { pessoas: PessoaRH[]; tipos: TipoAusencia[]; podeEditar: boolean }) {
  const qc = useQueryClient();
  const [dlg, setDlg] = useState<{ id: number | null; f: typeof TIPO_VAZIO } | null>(null);
  const salvarTipo = useMutation({
    mutationFn: () => (dlg!.id ? api.put(`/rh/tipos-ausencia/${dlg!.id}`, dlg!.f) : api.post("/rh/tipos-ausencia", dlg!.f)),
    onSuccess: () => {
      toast.success("Tipo salvo.");
      setDlg(null);
      qc.invalidateQueries({ queryKey: ["rh-aus"] });
    },
  });
  const excluirTipo = useMutation({
    mutationFn: (id: number) => api.del<{ mensagem: string }>(`/rh/tipos-ausencia/${id}`),
    onSuccess: (r) => {
      toast.success(r.mensagem);
      qc.invalidateQueries({ queryKey: ["rh-aus"] });
    },
  });
  const cfg = useQuery({ queryKey: ["rh-aus", "config"], queryFn: () => api.get<ConfigFerias>("/rh/ferias/config") });
  const [rascunho, setRascunho] = useState<ConfigFerias | null>(null);
  const c = rascunho ?? cfg.data;
  const salvarCfg = useMutation({
    mutationFn: (v: ConfigFerias) => api.put<ConfigFerias>("/rh/ferias/config", v),
    onSuccess: () => {
      toast.success("Configuração salva.");
      setRascunho(null);
      qc.invalidateQueries({ queryKey: ["rh-aus", "config"] });
    },
  });
  const [ano, setAno] = useState(new Date().getFullYear());
  const feriados = useQuery({ queryKey: ["rh-aus", "feriados", ano], queryFn: () => api.get<FeriadoOut[]>("/rh/ferias/feriados", { ano }) });
  const [novoFeriado, setNovoFeriado] = useState({ data: "", nome: "" });
  const criarFeriado = useMutation({
    mutationFn: () => api.post("/rh/ferias/feriados", novoFeriado),
    onSuccess: () => {
      setNovoFeriado({ data: "", nome: "" });
      qc.invalidateQueries({ queryKey: ["rh-aus"] });
    },
  });
  const excluirFeriado = useMutation({
    mutationFn: (id: number) => api.del(`/rh/ferias/feriados/${id}`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["rh-aus"] }),
  });
  const recalcular = useMutation({
    mutationFn: () => api.post<{ mensagem: string }>("/rh/periodos/recalcular"),
    onSuccess: (r) => {
      toast.success(r.mensagem);
      qc.invalidateQueries({ queryKey: ["rh-aus"] });
    },
  });
  const nome = (id: number) => pessoas.find((p) => p.id === id)?.nome ?? `#${id}`;

  return (
    <div className="space-y-5">
      <TableCard>
        <Toolbar>
          <div>
            <h3 className="text-sm font-semibold">Tipos de ausência</h3>
            <p className="text-xs text-muted-foreground">O tipo que desconta das férias guarda a regra do direito (dias por período e contagem).</p>
          </div>
          {podeEditar && (
            <div className="flex gap-2 sm:ml-auto">
              <Button variant="outline" disabled={recalcular.isPending} onClick={() => recalcular.mutate()}>Refazer saldos</Button>
              <Button onClick={() => setDlg({ id: null, f: { ...TIPO_VAZIO } })}><Plus /> Novo tipo</Button>
            </div>
          )}
        </Toolbar>
        <div className="overflow-x-auto">
          <table className="w-full min-w-[760px] text-sm">
            <thead className="border-b bg-muted/40 text-left text-xs text-muted-foreground">
              <tr>
                <th className="px-4 py-2.5 font-medium">Tipo</th>
                <th className="px-3 py-2.5 font-medium">Regras</th>
                <th className="px-3 py-2.5 font-medium">Quem aprova</th>
                <th className="px-3 py-2.5 text-right font-medium">Pedidos</th>
                <th className="w-20" />
              </tr>
            </thead>
            <tbody className="divide-y">
              {tipos.map((t) => (
                <tr key={t.id} className={cn(!t.ativo && "opacity-50")}>
                  <td className="px-4 py-2.5 font-medium"><CorTipo cor={t.cor} nome={t.nome} /></td>
                  <td className="px-3 py-2.5">
                    <div className="flex flex-wrap gap-1">
                      {t.desconta_ferias && <Pill tom="success">Desconta férias · {t.dias_por_periodo} {unidadeDias(t.contagem)}</Pill>}
                      {t.reserva_de_ferias && <Pill tom="brand">Reserva</Pill>}
                      {t.exige_anexo && <Pill tom="info">Exige anexo</Pill>}
                      {!t.exige_aprovacao && <Pill>Sem aprovação</Pill>}
                      {!t.ativo && <Pill>Desativado</Pill>}
                    </div>
                  </td>
                  <td className="px-3 py-2.5 text-xs text-muted-foreground">{t.aprovadores_ids.length ? t.aprovadores_ids.map(nome).join(", ") : "Padrão"}</td>
                  <td className="px-3 py-2.5 text-right tabular-nums">{t.em_uso}</td>
                  <td className="px-2 py-2.5 text-right">
                    {podeEditar && (
                      <>
                        <Button variant="ghost" size="icon-sm" aria-label={`Editar ${t.nome}`} onClick={() => setDlg({ id: t.id, f: { ...TIPO_VAZIO, ...t } })}><Pencil /></Button>
                        {t.ativo && <Button variant="ghost" size="icon-sm" aria-label={`Excluir ${t.nome}`} onClick={() => excluirTipo.mutate(t.id)}><Trash2 /></Button>}
                      </>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </TableCard>

      <div className="grid gap-5 lg:grid-cols-2">
        <TableCard className="p-4">
          <h3 className="text-sm font-semibold">Quem recebe os pedidos</h3>
          <p className="mb-3 text-xs text-muted-foreground">
            Vazio: o gestor direto da ficha; sem gestor, quem tem a permissão de aprovar ausências. Tipos com aprovadores próprios só vão para eles.
          </p>
          {c && (
            <div className="space-y-3">
              <PessoasMulti pessoas={pessoas} valor={c.aprovadores_ids} onChange={(v) => setRascunho({ ...c, aprovadores_ids: v })} />
              <Field label="E-mails em cópia do aviso de férias vencendo" dica="Separe por vírgula.">
                <Input value={c.emails_avisos.join(", ")} onChange={(e) => setRascunho({ ...c, emails_avisos: e.target.value.split(",").map((x) => x.trim()) })} />
              </Field>
              <Field label="Avisar quando faltarem (dias) para o período vencer">
                <Input type="number" min={0} max={365} value={c.dias_alerta_vencimento} onChange={(e) => setRascunho({ ...c, dias_alerta_vencimento: Number(e.target.value) })} />
              </Field>
              {podeEditar && (
                <Button disabled={!rascunho || salvarCfg.isPending} onClick={() => salvarCfg.mutate({ ...c, emails_avisos: c.emails_avisos.filter(Boolean) })}>Salvar</Button>
              )}
            </div>
          )}
        </TableCard>
        <TableCard>
          <Toolbar>
            <div>
              <h3 className="text-sm font-semibold">Feriados</h3>
              <p className="text-xs text-muted-foreground">Nacionais já entram sozinhos. Cadastre os estaduais, municipais e pontes do escritório.</p>
            </div>
            <div className="flex items-center gap-1 sm:ml-auto">
              <Button variant="outline" size="icon-sm" onClick={() => setAno(ano - 1)} aria-label="Ano anterior"><ChevronLeft /></Button>
              <span className="text-sm tabular-nums">{ano}</span>
              <Button variant="outline" size="icon-sm" onClick={() => setAno(ano + 1)} aria-label="Próximo ano"><ChevronRight /></Button>
            </div>
          </Toolbar>
          {podeEditar && (
            <form
              className="flex flex-wrap gap-2 border-b px-4 py-3"
              onSubmit={(e) => {
                e.preventDefault();
                if (!novoFeriado.data || !novoFeriado.nome.trim()) return toast.error("Informe a data e o nome.");
                criarFeriado.mutate();
              }}
            >
              <Input type="date" className="w-40" value={novoFeriado.data} onChange={(e) => setNovoFeriado({ ...novoFeriado, data: e.target.value })} aria-label="Data" />
              <Input className="min-w-40 flex-1" placeholder="Nome (ex.: Aniversário da cidade)" value={novoFeriado.nome} onChange={(e) => setNovoFeriado({ ...novoFeriado, nome: e.target.value })} />
              <Button type="submit" variant="outline" disabled={criarFeriado.isPending}><Plus /> Incluir</Button>
            </form>
          )}
          <ul className="max-h-80 divide-y overflow-y-auto">
            {(feriados.data ?? []).map((f) => (
              <li key={f.data} className="flex items-center justify-between gap-2 px-4 py-2 text-sm">
                <span className="tabular-nums">{data(f.data)} · {f.nome}</span>
                {f.proprio ? (
                  podeEditar && f.id && <Button variant="ghost" size="icon-sm" aria-label={`Excluir ${f.nome}`} onClick={() => excluirFeriado.mutate(f.id!)}><Trash2 /></Button>
                ) : (
                  <Pill>Nacional</Pill>
                )}
              </li>
            ))}
          </ul>
        </TableCard>
      </div>

      <FormDialog
        open={!!dlg}
        onOpenChange={(o) => !o && setDlg(null)}
        titulo={dlg?.id ? "Editar tipo de ausência" : "Novo tipo de ausência"}
        salvando={salvarTipo.isPending}
        onSubmit={(e) => {
          e.preventDefault();
          if (!dlg?.f.nome.trim()) return toast.error("Informe o nome.");
          salvarTipo.mutate();
        }}
      >
        {dlg && (
          <div className="space-y-3">
            <div className="grid gap-3 sm:grid-cols-[1fr_120px]">
              <Field label="Nome" obrigatorio>
                <Input value={dlg.f.nome} onChange={(e) => setDlg({ ...dlg, f: { ...dlg.f, nome: e.target.value } })} />
              </Field>
              <Field label="Cor">
                <Input type="color" value={dlg.f.cor} onChange={(e) => setDlg({ ...dlg, f: { ...dlg.f, cor: e.target.value } })} />
              </Field>
            </div>
            <SwitchRow titulo="Desconta do saldo de férias" descricao="É o tipo Férias: guarda a regra do direito.">
              <Switch checked={dlg.f.desconta_ferias} onCheckedChange={(v) => setDlg({ ...dlg, f: { ...dlg.f, desconta_ferias: v, reserva_de_ferias: v ? false : dlg.f.reserva_de_ferias } })} />
            </SwitchRow>
            {dlg.f.desconta_ferias && (
              <div className="grid gap-3 sm:grid-cols-2">
                <Field label="Dias por período (12 meses de casa)">
                  <Input type="number" min={1} max={60} value={dlg.f.dias_por_periodo} onChange={(e) => setDlg({ ...dlg, f: { ...dlg.f, dias_por_periodo: Number(e.target.value) } })} />
                </Field>
                <Field label="Contagem" dica="CLT: 30 dias corridos. Dias úteis: sem fim de semana e feriado.">
                  <NativeSelect value={dlg.f.contagem} onChange={(e) => setDlg({ ...dlg, f: { ...dlg.f, contagem: e.target.value as "corridos" | "uteis" } })}>
                    <option value="corridos">Dias corridos</option>
                    <option value="uteis">Dias úteis</option>
                  </NativeSelect>
                </Field>
              </div>
            )}
            <SwitchRow titulo="Reserva de férias" descricao="Não confere o saldo no pedido; ao aprovar, vira Férias.">
              <Switch checked={dlg.f.reserva_de_ferias} disabled={dlg.f.desconta_ferias} onCheckedChange={(v) => setDlg({ ...dlg, f: { ...dlg.f, reserva_de_ferias: v } })} />
            </SwitchRow>
            <SwitchRow titulo="Exige anexo" descricao="Ex.: atestado médico.">
              <Switch checked={dlg.f.exige_anexo} onCheckedChange={(v) => setDlg({ ...dlg, f: { ...dlg.f, exige_anexo: v } })} />
            </SwitchRow>
            <SwitchRow titulo="Exige aprovação" descricao="Desligado: o pedido entra aprovado na hora.">
              <Switch checked={dlg.f.exige_aprovacao} onCheckedChange={(v) => setDlg({ ...dlg, f: { ...dlg.f, exige_aprovacao: v } })} />
            </SwitchRow>
            <SwitchRow titulo="Ativo">
              <Switch checked={dlg.f.ativo} onCheckedChange={(v) => setDlg({ ...dlg, f: { ...dlg.f, ativo: v } })} />
            </SwitchRow>
            <Field label="Quem aprova este tipo" dica="Em branco: a regra padrão. Marcado: só estas pessoas recebem e decidem.">
              <PessoasMulti pessoas={pessoas} valor={dlg.f.aprovadores_ids} onChange={(v) => setDlg({ ...dlg, f: { ...dlg.f, aprovadores_ids: v } })} />
            </Field>
          </div>
        )}
      </FormDialog>
    </div>
  );
}
