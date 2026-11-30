"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, ClipboardCheck, Gift, Inbox, Palmtree, Plus } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { linhaClicavel, TableCard } from "@/components/mayacorp/data-table";
import { Pill } from "@/components/mayacorp/status-badge";
import { CorTipo, DetalhePedidoDialog, PedidoDialog, PeriodosTabela, SituacaoPedido } from "@/components/rh_ausencias/comum";
import { IconeItem } from "@/components/rh_ausencias/da-pessoa";
import { Button } from "@/components/ui/button";
import { Progress } from "@/components/ui/progress";
import { Skeleton } from "@/components/ui/skeleton";
import { api } from "@/lib/api";
import { data, moeda } from "@/lib/format";
import {
  type AusenciaOut,
  type BeneficioOut,
  type ItemChecklist,
  type MinhasFerias as MinhasFeriasT,
  periodoTexto,
  type ProcessoOut,
  ROTULO_PERIODICIDADE,
  ROTULO_PROCESSO,
  unidadeDias,
} from "@/lib/rh_ausencias";
import { cn } from "@/lib/utils";

function Cabecalho({ icone: Icone, titulo, acao }: { icone: React.ComponentType<{ className?: string }>; titulo: string; acao?: React.ReactNode }) {
  return (
    <div className="flex items-center justify-between gap-3 border-b px-4 py-3">
      <h3 className="flex items-center gap-2 text-sm font-semibold">
        <Icone className="size-4 text-navy dark:text-brand" /> {titulo}
      </h3>
      {acao}
    </div>
  );
}

/** Meu RH › Férias e ausências: saldo, pedir, meus pedidos (com a conversa) e os pedidos que eu decido. */
export function MinhasFerias() {
  const q = useQuery({ queryKey: ["rh-aus", "eu", "ferias"], queryFn: () => api.get<MinhasFeriasT>("/rh/eu/ferias") });
  const aprov = useQuery({
    queryKey: ["rh-aus", "eu", "aprovacoes"],
    queryFn: () => api.get<AusenciaOut[]>("/rh/eu/aprovacoes"),
    enabled: !!q.data?.aprovacoes,
  });
  const [pedir, setPedir] = useState(false);
  const [aberto, setAberto] = useState<number | null>(null);
  const [verPeriodos, setVerPeriodos] = useState(false);
  if (q.isPending) return <Skeleton className="h-48" />;
  if (!q.data) return null;
  const { ferias: f, tipos } = q.data;
  const hoje = new Date().toLocaleDateString("sv-SE");
  const proximos = f.ausencias.filter((a) => a.data_fim >= hoje && (a.status === "pendente" || a.status === "aprovada"));
  const anteriores = f.ausencias.filter((a) => !proximos.includes(a)).slice(0, 8);
  return (
    <div className="space-y-4">
      {!!aprov.data?.length && (
        <TableCard className="border-warning/40">
          <Cabecalho icone={Inbox} titulo={`${aprov.data.length} pedido(s) esperando a sua decisão`} />
          <ul className="divide-y">
            {aprov.data.map((a) => (
              <li key={a.id} className={cn("flex items-center justify-between gap-3 px-4 py-2.5 text-sm", linhaClicavel)} onClick={() => setAberto(a.id)}>
                <span className="min-w-0 truncate">
                  <b className="font-medium">{a.usuario_nome}</b> · <CorTipo cor={a.tipo_cor} nome={a.tipo_nome} /> · {periodoTexto(a)}
                </span>
                <Button size="sm" variant="outline">Decidir</Button>
              </li>
            ))}
          </ul>
        </TableCard>
      )}
      <TableCard>
        <Cabecalho icone={Palmtree} titulo="Férias e ausências" acao={<Button size="sm" onClick={() => setPedir(true)}><Plus /> Pedir</Button>} />
        <div className="grid gap-3 p-4 sm:grid-cols-3">
          <div>
            <p className="text-xs text-muted-foreground">Saldo de férias</p>
            <p className={cn("text-2xl font-semibold tabular-nums", f.vencido ? "text-danger-ink" : f.alerta && "text-warning-ink")}>
              {f.saldo} <span className="text-sm font-normal text-muted-foreground">{unidadeDias(f.contagem)}</span>
            </p>
          </div>
          <div>
            <p className="text-xs text-muted-foreground">Disponível para pedir</p>
            <p className="text-2xl font-semibold tabular-nums">{f.disponivel_para_pedir}</p>
          </div>
          <div>
            <p className="text-xs text-muted-foreground">Tirar até</p>
            <p className="text-lg font-semibold tabular-nums">{f.proximo_vencimento ? data(f.proximo_vencimento) : "—"}</p>
            {f.alerta && <Pill tom={f.vencido ? "danger" : "warning"}>{f.vencido ? "Período vencido" : "Vencendo"}</Pill>}
          </div>
        </div>
        {!f.data_admissao && <p className="px-4 pb-3 text-xs text-muted-foreground">Sem data de admissão na sua ficha: peça ao RH para preencher.</p>}
        <div className="border-t">
          {!proximos.length && !anteriores.length ? (
            <p className="px-4 py-5 text-center text-sm text-muted-foreground">Você ainda não tem pedidos.</p>
          ) : (
            <ul className="divide-y">
              {[...proximos, ...anteriores].map((a) => (
                <li key={a.id} className={cn("flex items-center justify-between gap-3 px-4 py-2.5 text-sm", linhaClicavel)} onClick={() => setAberto(a.id)}>
                  <span className="min-w-0 truncate">
                    <CorTipo cor={a.tipo_cor} nome={a.tipo_nome} /> <span className="text-muted-foreground">· {periodoTexto(a)}</span>
                  </span>
                  <SituacaoPedido status={a.status} />
                </li>
              ))}
            </ul>
          )}
        </div>
        <button type="button" className="w-full border-t px-4 py-2 text-left text-xs text-info-ink hover:underline" onClick={() => setVerPeriodos(!verPeriodos)}>
          {verPeriodos ? "Esconder" : "Ver"} meus períodos de férias
        </button>
        {verPeriodos && <PeriodosTabela periodos={f.periodos} contagem={f.contagem} />}
      </TableCard>
      <PedidoDialog open={pedir} onOpenChange={setPedir} tipos={tipos} saldo={f.disponivel_para_pedir} contagem={f.contagem} />
      <DetalhePedidoDialog id={aberto} onOpenChange={(o) => !o && setAberto(null)} modo="eu" />
    </div>
  );
}

/** Meu RH › Benefícios. */
export function MeusBeneficios() {
  const q = useQuery({ queryKey: ["rh-aus", "eu", "beneficios"], queryFn: () => api.get<{ beneficios: BeneficioOut[]; valor_mensal: string }>("/rh/eu/beneficios") });
  if (q.isPending) return <Skeleton className="h-32" />;
  const lista = q.data?.beneficios ?? [];
  return (
    <TableCard>
      <Cabecalho icone={Gift} titulo="Meus benefícios" acao={!!lista.length && <span className="text-xs text-muted-foreground">Por mês: <b className="font-mono">{moeda(q.data?.valor_mensal)}</b></span>} />
      {!lista.length ? (
        <p className="px-4 py-5 text-center text-sm text-muted-foreground">Nenhum benefício cadastrado.</p>
      ) : (
        <ul className="divide-y">
          {lista.map((b) => (
            <li key={b.id} className={cn("flex items-center justify-between gap-3 px-4 py-2.5 text-sm", !b.vigente && "opacity-60")}>
              <div className="min-w-0">
                <p className="truncate font-medium">{b.tipo_nome}</p>
                <p className="text-xs text-muted-foreground">
                  {ROTULO_PERIODICIDADE[b.periodicidade]} · desde {data(b.inicio)}{b.fim ? ` até ${data(b.fim)}` : ""}
                  {Number(b.desconto_colaborador) > 0 && ` · sua parte ${moeda(b.desconto_colaborador)}`}
                </p>
              </div>
              <span className="font-mono tabular-nums">{moeda(b.valor)}</span>
            </li>
          ))}
        </ul>
      )}
    </TableCard>
  );
}

/** Meu RH › Onboarding: itens em que sou responsável e o meu próprio checklist. */
export function MeuOnboarding() {
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["rh-aus", "eu", "onboarding"], queryFn: () => api.get<{ itens: ItemChecklist[]; processos: ProcessoOut[] }>("/rh/eu/onboarding") });
  const marcar = useMutation({
    mutationFn: ({ id, acao }: { id: number; acao: "concluir" | "reabrir" }) => api.post(`/rh/eu/onboarding/itens/${id}/${acao}`, {}),
    onSuccess: () => {
      toast.success("Item atualizado.");
      qc.invalidateQueries({ queryKey: ["rh-aus"] });
    },
  });
  if (q.isPending) return <Skeleton className="h-32" />;
  const itens = q.data?.itens ?? [];
  const procs = (q.data?.processos ?? []).filter((p) => p.status === "andamento");
  if (!itens.length && !procs.length) return null;
  return (
    <TableCard>
      <Cabecalho icone={ClipboardCheck} titulo="Integração e tarefas de RH" />
      {procs.map((p) => (
        <div key={p.id} className="border-b px-4 py-3">
          <div className="mb-2 flex items-center justify-between gap-3">
            <p className="text-sm font-medium">{p.tipo === "onboarding" ? "Sua integração" : ROTULO_PROCESSO[p.tipo]}</p>
            <span className="text-xs text-muted-foreground">{p.progresso}%</span>
          </div>
          <Progress value={p.progresso} />
          <ul className="mt-2 space-y-1">
            {p.itens.map((i) => (
              <li key={i.id} className="flex items-center gap-2 text-sm">
                <IconeItem status={i.status} />
                <span className={cn("flex-1 truncate", i.status !== "pendente" && "text-muted-foreground line-through")}>{i.titulo}</span>
                <span className="text-xs text-muted-foreground">{i.responsavel_nome ?? "—"}</span>
              </li>
            ))}
          </ul>
        </div>
      ))}
      {!!itens.length && (
        <>
          <p className="px-4 pt-3 text-xs font-medium text-muted-foreground">Sob sua responsabilidade</p>
          <ul className="divide-y">
            {itens.map((i) => (
              <li key={i.id} className="flex items-center justify-between gap-3 px-4 py-2.5">
                <div className="min-w-0">
                  <p className="truncate text-sm">{i.titulo}</p>
                  <p className={cn("text-xs text-muted-foreground", i.atrasado && "text-danger-ink")}>
                    {i.processo_tipo === "desligamento" ? "Desligamento" : "Integração"} de {i.colaborador_nome} · até {data(i.prazo)}
                  </p>
                </div>
                <Button size="sm" variant="outline" disabled={marcar.isPending} onClick={() => marcar.mutate({ id: i.id, acao: "concluir" })}>
                  <Check /> Feito
                </Button>
              </li>
            ))}
          </ul>
        </>
      )}
    </TableCard>
  );
}
