"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, Circle, ClipboardCheck, Gift, History, MinusCircle, Plus } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { toast } from "sonner";

import { linhaClicavel, TableCard } from "@/components/mayacorp/data-table";
import { FormDialog } from "@/components/mayacorp/form-dialog";
import { Pill } from "@/components/mayacorp/status-badge";
import { CorTipo, DetalhePedidoDialog, PedidoDialog, PeriodosTabela, SituacaoPedido, usePessoasRH } from "@/components/rh_ausencias/comum";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Progress } from "@/components/ui/progress";
import { Skeleton } from "@/components/ui/skeleton";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { data, moeda } from "@/lib/format";
import {
  type BeneficioOut,
  type FeriasPessoa,
  periodoTexto,
  type ProcessoOut,
  ROTULO_PERIODICIDADE,
  ROTULO_PROCESSO,
  type TipoAusencia,
  unidadeDias,
} from "@/lib/rh_ausencias";
import { cn } from "@/lib/utils";

function Numero({ rotulo, valor, tom }: { rotulo: string; valor: React.ReactNode; tom?: "warning" | "danger" }) {
  return (
    <div className="rounded-xl border bg-card p-3">
      <p className="text-xs text-muted-foreground">{rotulo}</p>
      <p className={cn("mt-1 text-xl font-semibold tabular-nums", tom === "warning" && "text-warning-ink", tom === "danger" && "text-danger-ink")}>{valor}</p>
    </div>
  );
}

// ------------------------------------------------------------------ férias e ausências
export function FeriasDaPessoa({ usuarioId }: { usuarioId: number }) {
  const { pode } = useAuth();
  const podeEditar = pode("rh_ausencias.editar");
  const q = useQuery({ queryKey: ["rh-aus", "pessoa", usuarioId], queryFn: () => api.get<FeriasPessoa>(`/rh/ferias/pessoa/${usuarioId}`) });
  const tipos = useQuery({ queryKey: ["rh-aus", "tipos", true], queryFn: () => api.get<TipoAusencia[]>("/rh/tipos-ausencia", { ativos: true }), enabled: podeEditar });
  const pessoas = usePessoasRH("/rh/ferias", podeEditar);
  const [pedido, setPedido] = useState(false);
  const [jaTiradas, setJaTiradas] = useState(false);
  const [aberto, setAberto] = useState<number | null>(null);
  const f = q.data;
  if (!f) return <Skeleton className="h-60" />;
  return (
    <div className="space-y-4">
      <div className="grid gap-3 sm:grid-cols-4">
        <Numero rotulo={`Saldo (${unidadeDias(f.contagem)})`} valor={f.saldo} tom={f.vencido ? "danger" : f.alerta ? "warning" : undefined} />
        <Numero rotulo="Disponível para pedir" valor={f.disponivel_para_pedir} />
        <Numero rotulo="Vence primeiro" valor={f.proximo_vencimento ? data(f.proximo_vencimento) : "—"} />
        <Numero rotulo="Admissão" valor={f.data_admissao ? data(f.data_admissao) : "—"} />
      </div>
      {podeEditar && (
        <div className="flex flex-wrap gap-2">
          <Button onClick={() => setPedido(true)}><Plus /> Registrar ausência</Button>
          <Button variant="outline" onClick={() => setJaTiradas(true)}><History /> Lançar férias já tiradas</Button>
        </div>
      )}
      <TableCard>
        <h3 className="border-b px-4 py-3 text-sm font-semibold">Períodos aquisitivos</h3>
        <PeriodosTabela periodos={f.periodos} contagem={f.contagem} />
      </TableCard>
      <TableCard>
        <h3 className="border-b px-4 py-3 text-sm font-semibold">Pedidos</h3>
        {!f.ausencias.length ? (
          <p className="px-4 py-6 text-center text-sm text-muted-foreground">Nenhum pedido.</p>
        ) : (
          <ul className="divide-y">
            {f.ausencias.map((a) => (
              <li key={a.id} className={cn("flex items-center justify-between gap-3 px-4 py-2.5 text-sm", linhaClicavel)} onClick={() => setAberto(a.id)}>
                <span className="min-w-0 truncate"><CorTipo cor={a.tipo_cor} nome={a.tipo_nome} /> <span className="text-muted-foreground">· {periodoTexto(a)}</span></span>
                <SituacaoPedido status={a.status} />
              </li>
            ))}
          </ul>
        )}
      </TableCard>
      {podeEditar && tipos.data && pessoas.data && (
        <PedidoDialog open={pedido} onOpenChange={setPedido} tipos={tipos.data} pessoas={pessoas.data.filter((p) => p.id === usuarioId)} usuarioFixo={usuarioId} contagem={f.contagem} />
      )}
      <DetalhePedidoDialog id={aberto} onOpenChange={(o) => !o && setAberto(null)} modo="rh" substitutos={pessoas.data} />
      <JaTiradasDialog open={jaTiradas} onOpenChange={setJaTiradas} usuarioId={usuarioId} />
    </div>
  );
}

function JaTiradasDialog({ open, onOpenChange, usuarioId }: { open: boolean; onOpenChange: (o: boolean) => void; usuarioId: number }) {
  const qc = useQueryClient();
  const vazias = () => Array.from({ length: 4 }, () => ({ inicio: "", fim: "", observacao: "" }));
  const [linhas, setLinhas] = useState(vazias);
  const salvar = useMutation({
    mutationFn: () =>
      api.post<{ criadas: number; erros: string[]; sobra: number }>(`/rh/ferias/pessoa/${usuarioId}/ja-tiradas`, {
        linhas: linhas.filter((l) => l.inicio && l.fim).map((l) => ({ ...l, observacao: l.observacao || null })),
      }),
    onSuccess: (r) => {
      if (r.criadas) toast.success(`${r.criadas} férias lançada(s).`);
      if (r.sobra) toast.warning(`${r.sobra} dia(s) não couberam em período nenhum (além do direito).`);
      r.erros.forEach((e) => toast.error(e));
      qc.invalidateQueries({ queryKey: ["rh-aus"] });
      if (!r.erros.length) {
        setLinhas(vazias());
        onOpenChange(false);
      }
    },
  });
  return (
    <FormDialog
      open={open}
      onOpenChange={onOpenChange}
      titulo="Férias já tiradas"
      descricao="Férias anteriores ao sistema: entram aprovadas, sem e-mail, e abatem do período mais antigo."
      largura="lg"
      salvando={salvar.isPending}
      rotuloSalvar="Lançar"
      onSubmit={(e) => {
        e.preventDefault();
        if (!linhas.some((l) => l.inicio && l.fim)) return toast.error("Preencha ao menos uma linha.");
        salvar.mutate();
      }}
    >
      <div className="space-y-2">
        {linhas.map((l, i) => (
          <div key={i} className="grid gap-2 sm:grid-cols-[150px_150px_1fr]">
            <Input type="date" aria-label={`Início ${i + 1}`} value={l.inicio} onChange={(e) => setLinhas(linhas.map((x, j) => (j === i ? { ...x, inicio: e.target.value } : x)))} />
            <Input type="date" aria-label={`Fim ${i + 1}`} value={l.fim} onChange={(e) => setLinhas(linhas.map((x, j) => (j === i ? { ...x, fim: e.target.value } : x)))} />
            <Input placeholder="Observação" value={l.observacao} onChange={(e) => setLinhas(linhas.map((x, j) => (j === i ? { ...x, observacao: e.target.value } : x)))} />
          </div>
        ))}
        <Button type="button" variant="ghost" size="sm" onClick={() => setLinhas([...linhas, { inicio: "", fim: "", observacao: "" }])}><Plus /> Mais uma linha</Button>
      </div>
    </FormDialog>
  );
}

// ------------------------------------------------------------------ benefícios
export function BeneficiosDaPessoa({ usuarioId }: { usuarioId: number }) {
  const q = useQuery({
    queryKey: ["rh-aus", "beneficios", "pessoa", usuarioId],
    queryFn: () => api.get<BeneficioOut[]>("/rh/beneficios", { usuario_id: usuarioId, situacao: "todos" }),
  });
  const lista = q.data ?? [];
  const custo = lista.filter((b) => b.vigente).reduce((s, b) => s + Number(b.custo_mensal), 0);
  if (q.isPending) return <Skeleton className="h-40" />;
  return (
    <TableCard>
      <div className="flex items-center justify-between border-b px-4 py-3">
        <h3 className="text-sm font-semibold">Benefícios</h3>
        <span className="text-xs text-muted-foreground">Custo mensal: <b className="font-mono">{moeda(custo)}</b></span>
      </div>
      {!lista.length ? (
        <div className="px-4 py-6 text-center text-sm text-muted-foreground">
          <Gift className="mx-auto mb-2 size-6 opacity-50" />
          Nenhum benefício. Conceda em <Link href="/rh/beneficios" className="text-info-ink hover:underline">RH › Benefícios</Link>.
        </div>
      ) : (
        <ul className="divide-y">
          {lista.map((b) => (
            <li key={b.id} className={cn("flex items-center justify-between gap-3 px-4 py-2.5 text-sm", !b.vigente && "opacity-60")}>
              <div className="min-w-0">
                <p className="truncate font-medium">{b.tipo_nome}</p>
                <p className="text-xs text-muted-foreground">
                  {ROTULO_PERIODICIDADE[b.periodicidade]} · desde {data(b.inicio)}{b.fim ? ` até ${data(b.fim)}` : ""}
                </p>
              </div>
              <div className="text-right">
                <p className="font-mono tabular-nums">{moeda(b.valor)}</p>
                {!b.vigente && <Pill>Encerrado</Pill>}
              </div>
            </li>
          ))}
        </ul>
      )}
    </TableCard>
  );
}

// ------------------------------------------------------------------ onboarding / desligamento
export function IconeItem({ status }: { status: "pendente" | "concluido" | "nao_aplica" }) {
  if (status === "concluido") return <CheckCircle2 className="size-4 shrink-0 text-success" />;
  if (status === "nao_aplica") return <MinusCircle className="size-4 shrink-0 text-muted-foreground" />;
  return <Circle className="size-4 shrink-0 text-muted-foreground" />;
}

export function OnboardingDaPessoa({ usuarioId }: { usuarioId: number }) {
  const lista = useQuery({
    queryKey: ["rh-aus", "onboarding", "pessoa", usuarioId],
    queryFn: () => api.get<ProcessoOut[]>("/rh/onboarding/processos", { usuario_id: usuarioId, status: "todos" }),
  });
  const [aberto, setAberto] = useState<number | null>(null);
  const det = useQuery({ queryKey: ["rh-aus", "onboarding", "processo", aberto], queryFn: () => api.get<ProcessoOut>(`/rh/onboarding/processos/${aberto}`), enabled: !!aberto });
  if (lista.isPending) return <Skeleton className="h-40" />;
  const procs = lista.data ?? [];
  return (
    <TableCard>
      <h3 className="border-b px-4 py-3 text-sm font-semibold">Onboarding e desligamento</h3>
      {!procs.length ? (
        <div className="px-4 py-6 text-center text-sm text-muted-foreground">
          <ClipboardCheck className="mx-auto mb-2 size-6 opacity-50" />
          Nenhum checklist. Inicie em <Link href="/rh/onboarding" className="text-info-ink hover:underline">RH › Onboarding</Link>.
        </div>
      ) : (
        <ul className="divide-y">
          {procs.map((p) => (
            <li key={p.id}>
              <button type="button" className={cn("flex w-full items-center gap-3 px-4 py-2.5 text-left text-sm", linhaClicavel)} onClick={() => setAberto(aberto === p.id ? null : p.id)}>
                <div className="min-w-0 flex-1">
                  <p className="truncate font-medium">{p.nome}</p>
                  <p className="text-xs text-muted-foreground">{ROTULO_PROCESSO[p.tipo]} · referência {data(p.data_referencia)}</p>
                </div>
                <div className="w-32">
                  <Progress value={p.progresso} />
                  <p className="mt-1 text-right text-[11px] text-muted-foreground">{p.progresso}%{p.status !== "andamento" ? ` · ${p.status === "concluido" ? "concluído" : "cancelado"}` : ""}</p>
                </div>
              </button>
              {aberto === p.id && (
                <ul className="space-y-1 bg-muted/20 px-6 py-3">
                  {(det.data?.itens ?? []).map((i) => (
                    <li key={i.id} className="flex items-center gap-2 text-sm">
                      <IconeItem status={i.status} />
                      <span className="flex-1 truncate">{i.titulo}</span>
                      <span className={cn("text-xs text-muted-foreground", i.atrasado && "text-danger-ink")}>{i.responsavel_nome ?? "—"} · {data(i.prazo)}</span>
                    </li>
                  ))}
                </ul>
              )}
            </li>
          ))}
        </ul>
      )}
    </TableCard>
  );
}

