"use client";

// Comercial › Funil: oportunidades em aberto por etapa (kanban arrastável, com valor e total ponderado por coluna) ou
// em lista (também as ganhas/perdidas). Filtros por responsável, área e origem.

import { useMutation, useQuery } from "@tanstack/react-query";
import { AlertCircle, Clock, KanbanSquare, Trophy, XCircle } from "lucide-react";
import { useRouter } from "next/navigation";
import { useMemo, useState } from "react";
import { toast } from "sonner";

import { Kanban, type ColunaKanban } from "@/components/crm/kanban";
import { GanharDialog, PerderDialog, useInvalidarCrm } from "@/components/crm/oportunidade";
import { Mono } from "@/components/mayacorp/brand";
import { SearchInput, Segmented, TableCard, TableSkeleton, Toolbar, linhaClicavel } from "@/components/mayacorp/data-table";
import { EmptyState } from "@/components/mayacorp/empty-state";
import { NativeSelect } from "@/components/mayacorp/form";
import { PageHeader } from "@/components/mayacorp/page-header";
import { Pill } from "@/components/mayacorp/status-badge";
import { UserAvatar } from "@/components/mayacorp/user-avatar";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { type Oportunidade, ROTULO_SITUACAO, TOM_SITUACAO, useAreas, useCrmConfig, useProfissionais } from "@/lib/crm";
import { data, moeda, moedaCompacta } from "@/lib/format";
import { cn } from "@/lib/utils";

export default function FunilPage() {
  const router = useRouter();
  const { pode } = useAuth();
  const cfg = useCrmConfig();
  const pessoas = useProfissionais();
  const areas = useAreas();
  const invalidar = useInvalidarCrm();
  const [visao, setVisao] = useState<"kanban" | "lista">("kanban");
  const [situacao, setSituacao] = useState<"aberta" | "ganha" | "perdida">("aberta");
  const [q, setQ] = useState("");
  const [responsavel, setResponsavel] = useState("");
  const [area, setArea] = useState("");
  const [origem, setOrigem] = useState("");
  const [ganhar, setGanhar] = useState<Oportunidade | null>(null);
  const [perder, setPerder] = useState<Oportunidade[] | null>(null);
  const sit = visao === "kanban" ? "aberta" : situacao;
  const ops = useQuery({
    queryKey: ["crm", "oportunidades", { sit, q, responsavel, area, origem }],
    queryFn: () =>
      api.get<Oportunidade[]>("/crm/oportunidades", {
        situacao: sit,
        q: q || undefined,
        responsavel_id: responsavel || undefined,
        area_id: area || undefined,
        origem: origem || undefined,
      }),
  });
  const mover = useMutation({
    mutationFn: ({ o, etapa }: { o: Oportunidade; etapa: number }) => api.post(`/crm/oportunidades/${o.id}/mover`, { etapa_id: etapa }),
    onSuccess: () => {
      toast.success("Oportunidade movida");
      invalidar();
    },
  });
  const etapas = useMemo(() => (cfg.data?.etapas ?? []).filter((e) => e.ativo), [cfg.data]);
  const itens = useMemo(() => ops.data ?? [], [ops.data]);
  const colunas: ColunaKanban<Oportunidade>[] = useMemo(() => {
    const cols: ColunaKanban<Oportunidade>[] = etapas.map((e) => {
      const xs = itens.filter((o) => o.etapa_id === e.id);
      const valor = xs.reduce((s, o) => s + Number(o.valor_estimado), 0);
      return {
        id: `etapa:${e.id}`,
        titulo: `${e.nome} · ${e.probabilidade}%`,
        cor: e.cor,
        itens: xs,
        sub: (
          <>
            {moedaCompacta(valor)} · ponderado <b className="text-foreground">{moedaCompacta((valor * e.probabilidade) / 100)}</b>
          </>
        ),
      };
    });
    cols.push({ id: "ganha", titulo: "Ganhar", cor: "var(--viz-c3)", itens: [], sub: "Solte aqui para marcar como ganha" });
    cols.push({ id: "perdida", titulo: "Perder", cor: "var(--viz-c8)", itens: [], sub: "Solte aqui para marcar como perdida" });
    return cols;
  }, [etapas, itens]);
  const total = itens.reduce((s, o) => s + Number(o.valor_estimado), 0);
  const ponderado = itens.reduce((s, o) => s + Number(o.ponderado), 0);
  const abrir = (o: Oportunidade) => router.push(`/comercial/prospects/${o.tomador_id}`);

  return (
    <div>
      <PageHeader
        titulo="Funil"
        descricao="Oportunidades por etapa. Probabilidade é parâmetro da etapa (Configurações › Comercial); forecast ponderado = Σ valor × probabilidade."
        icone={KanbanSquare}
        migalhas={[{ label: "Comercial", href: "/comercial" }, { label: "Funil" }]}
      />
      {visao === "kanban" && (
        <div className="mb-4 grid grid-cols-2 gap-3 sm:grid-cols-3">
          <Resumo r="Em aberto" v={moeda(total)} s={`${itens.length} oportunidade(s)`} />
          <Resumo r="Forecast ponderado" v={moeda(ponderado)} s="Σ valor × probabilidade" />
          <Resumo r="Paradas" v={String(itens.filter((o) => (o.dias_parada ?? 0) > (cfg.data?.dias_parada ?? 15)).length)} s={`sem movimento há mais de ${cfg.data?.dias_parada ?? 15} dias`} />
        </div>
      )}
      <TableCard className={cn(visao === "kanban" && "overflow-visible")}>
        <Toolbar>
          <SearchInput value={q} onChange={setQ} placeholder="Título ou prospect" />
          {visao === "lista" && (
            <Segmented
              value={situacao}
              onChange={setSituacao}
              opcoes={[
                { value: "aberta", label: "Abertas" },
                { value: "ganha", label: "Ganhas", tom: "success" },
                { value: "perdida", label: "Perdidas", tom: "danger" },
              ]}
            />
          )}
          <NativeSelect className="h-8 w-44" aria-label="Responsável" value={responsavel} onChange={(e) => setResponsavel(e.target.value)}>
            <option value="">Todos os responsáveis</option>
            {(pessoas.data ?? []).filter((p) => p.ativo).map((p) => (
              <option key={p.id} value={p.id}>
                {p.nome}
              </option>
            ))}
          </NativeSelect>
          <NativeSelect className="h-8 w-40" aria-label="Área" value={area} onChange={(e) => setArea(e.target.value)}>
            <option value="">Todas as áreas</option>
            {(areas.data ?? []).filter((a) => a.ativo || String(a.id) === area).map((a) => (
              <option key={a.id} value={a.id}>
                {a.nome}
              </option>
            ))}
          </NativeSelect>
          <NativeSelect className="h-8 w-40" aria-label="Origem" value={origem} onChange={(e) => setOrigem(e.target.value)}>
            <option value="">Todas as origens</option>
            {Object.entries(cfg.data?.origens ?? {}).map(([k, v]) => (
              <option key={k} value={k}>
                {v}
              </option>
            ))}
          </NativeSelect>
          <div className="ml-auto">
            <Segmented
              value={visao}
              onChange={setVisao}
              opcoes={[
                { value: "kanban", label: "Kanban" },
                { value: "lista", label: "Lista" },
              ]}
            />
          </div>
        </Toolbar>
        {ops.isPending ? (
          <TableSkeleton colunas={5} />
        ) : visao === "kanban" ? (
          <div className="p-3">
            <Kanban
              colunas={colunas}
              chave={(o) => o.id}
              podeArrastar={pode("crm_oportunidades.editar")}
              onMover={(o, destino) => {
                if (destino === "ganha") return setGanhar(o);
                if (destino === "perdida") return setPerder([o]);
                mover.mutate({ o, etapa: Number(destino.slice(6)) });
              }}
              cartao={(o) => <CartaoOp o={o} limite={cfg.data?.dias_parada ?? 15} onAbrir={() => abrir(o)} />}
            />
          </div>
        ) : itens.length === 0 ? (
          <EmptyState icone={KanbanSquare} titulo="Nenhuma oportunidade" descricao="Crie oportunidades na ficha do prospect ou do cliente." />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="border-b bg-muted/40 text-left text-xs text-muted-foreground">
                <tr>
                  <th className="px-4 py-2.5 font-medium">Oportunidade</th>
                  <th className="px-3 py-2.5 font-medium">Situação</th>
                  <th className="hidden px-3 py-2.5 font-medium md:table-cell">Responsável</th>
                  <th className="px-3 py-2.5 text-right font-medium">Valor</th>
                  <th className="hidden px-3 py-2.5 text-right font-medium lg:table-cell">Ponderado</th>
                  <th className="hidden px-3 py-2.5 font-medium xl:table-cell">{situacao === "aberta" ? "Previsão" : "Fechada em"}</th>
                  <th className="w-40 px-3 py-2.5" />
                </tr>
              </thead>
              <tbody className="divide-y">
                {itens.map((o) => (
                  <tr key={o.id} className={linhaClicavel} onClick={() => abrir(o)}>
                    <td className="max-w-80 px-4 py-3">
                      <p className="truncate font-medium">{o.titulo}</p>
                      <p className="truncate text-[11px] text-muted-foreground">
                        {o.tomador_nome} {o.eh_prospect ? "· prospect" : "· cliente"}
                        {o.area_nome && ` · ${o.area_nome}`}
                      </p>
                    </td>
                    <td className="px-3 py-3">
                      <Pill tom={TOM_SITUACAO[o.situacao]}>
                        {o.situacao === "aberta" ? `${o.etapa_nome} · ${o.probabilidade}%` : ROTULO_SITUACAO[o.situacao]}
                      </Pill>
                      {o.motivo_perda_nome && <p className="mt-0.5 text-[11px] text-muted-foreground">{o.motivo_perda_nome}</p>}
                    </td>
                    <td className="hidden px-3 py-3 md:table-cell">{o.responsavel_nome ?? "—"}</td>
                    <td className="px-3 py-3 text-right">
                      <Mono>{moeda(o.situacao === "ganha" ? o.valor_fechado : o.valor_estimado)}</Mono>
                    </td>
                    <td className="hidden px-3 py-3 text-right lg:table-cell">
                      <Mono>{moeda(o.ponderado)}</Mono>
                    </td>
                    <td className="hidden px-3 py-3 xl:table-cell">{data(situacao === "aberta" ? o.previsao_fechamento : o.fechada_em)}</td>
                    <td className="px-3 py-3 text-right" onClick={(e) => e.stopPropagation()}>
                      {o.situacao === "aberta" && pode("crm_oportunidades.editar") && (
                        <span className="inline-flex gap-1">
                          <Button size="icon-sm" variant="ghost" title="Ganhar" aria-label="Ganhar" onClick={() => setGanhar(o)}>
                            <Trophy />
                          </Button>
                          <Button size="icon-sm" variant="ghost" title="Perder" aria-label="Perder" onClick={() => setPerder([o])}>
                            <XCircle />
                          </Button>
                        </span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </TableCard>
      <GanharDialog op={ganhar} onClose={() => setGanhar(null)} />
      <PerderDialog ops={perder} onClose={() => setPerder(null)} />
    </div>
  );
}

function Resumo({ r, v, s }: { r: string; v: string; s: string }) {
  return (
    <div className="card-surface p-3.5">
      <p className="text-xs text-muted-foreground">{r}</p>
      <p className="mt-1 text-lg font-semibold num">{v}</p>
      <p className="text-[11px] text-muted-foreground">{s}</p>
    </div>
  );
}

function CartaoOp({ o, limite, onAbrir }: { o: Oportunidade; limite: number; onAbrir: () => void }) {
  const atrasada = !!o.proxima_acao_data && o.proxima_acao_data < new Date().toISOString().slice(0, 10) && !o.proxima_acao_feita;
  return (
    <button type="button" onClick={onAbrir} className="block w-full rounded-xl border bg-card p-3 text-left shadow-xs transition-shadow hover:shadow-md">
      <div className="flex items-start gap-2">
        <div className="min-w-0 flex-1">
          <p className="text-sm leading-snug font-medium">{o.titulo}</p>
          <p className="truncate text-xs text-muted-foreground">
            {o.tomador_nome}
            {o.eh_prospect ? "" : " · cliente"}
          </p>
        </div>
        {o.responsavel_nome && <UserAvatar nome={o.responsavel_nome} className="size-6 shrink-0" textoClassName="text-[10px]" />}
      </div>
      <p className="mt-1.5 flex items-baseline justify-between gap-2">
        <span className="text-sm font-semibold num">{moeda(o.valor_estimado)}</span>
        <span className="text-[11px] text-muted-foreground num">pond. {moedaCompacta(o.ponderado)}</span>
      </p>
      {o.proxima_acao && (
        <p className={cn("mt-1 truncate text-xs", atrasada ? "font-medium text-danger-ink" : "text-muted-foreground")}>
          {atrasada && <AlertCircle className="mr-1 inline size-3" />}
          {o.proxima_acao_data && `${data(o.proxima_acao_data)} · `}
          {o.proxima_acao}
        </p>
      )}
      {o.dias_parada != null && o.dias_parada > limite && (
        <p className="mt-1.5 inline-flex items-center gap-1 text-[11px] text-warning-ink">
          <Clock className="size-3" /> parada há {o.dias_parada} dias
        </p>
      )}
    </button>
  );
}
