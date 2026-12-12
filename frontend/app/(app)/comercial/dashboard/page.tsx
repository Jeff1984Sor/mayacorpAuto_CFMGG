"use client";

// Comercial › Dashboard: indicadores do período com comparação (fórmula no ícone de cada cartão), evolução mensal,
// funil, origens, perdas por motivo, ganhas por área, ponderado por responsável e as listas do período. Excel.

import { ChartPie, Download } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState } from "react";

import {
  EvolucaoMensal,
  FaixaKpis,
  FunilEtapas,
  GanhasPorArea,
  PerdasPorMotivo,
  PeriodoSelect,
  PorOrigem,
  PorResponsavel,
  rotuloPeriodo,
} from "@/components/crm/graficos";
import { Segmented } from "@/components/mayacorp/data-table";
import { NativeSelect } from "@/components/mayacorp/form";
import { PageHeader } from "@/components/mayacorp/page-header";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { baixar } from "@/lib/api";
import { type Periodo, queryPeriodo, useAreas, useCrmConfig, useIndicadores, useProfissionais } from "@/lib/crm";
import { data, moeda } from "@/lib/format";

export default function DashboardComercialPage() {
  const router = useRouter();
  const cfg = useCrmConfig();
  const pessoas = useProfissionais();
  const areas = useAreas();
  const [periodo, setPeriodo] = useState<Periodo>({ preset: "ano" });
  const [responsavel, setResponsavel] = useState("");
  const [area, setArea] = useState("");
  const [origem, setOrigem] = useState("");
  const filtros = { responsavel_id: responsavel || undefined, area_id: area || undefined, origem: origem || undefined };
  const ind = useIndicadores(periodo, filtros);
  const [lista, setLista] = useState<"conv" | "ganhas">("ganhas");
  const d = ind.data;
  return (
    <div>
      <PageHeader
        titulo="Dashboard comercial"
        descricao="Tudo calculado pelas datas de entrada, conversão e fechamento. Passe o mouse no ícone de cada cartão para ver a fórmula."
        icone={ChartPie}
        migalhas={[{ label: "Comercial", href: "/comercial" }, { label: "Dashboard" }]}
        acoes={
          <Button variant="outline" onClick={() => baixar("/crm/indicadores/excel", { query: { ...queryPeriodo(periodo), ...filtros } }, "comercial.xlsx")}>
            <Download /> Exportar Excel
          </Button>
        }
      />
      <div className="mb-4 flex flex-wrap items-center gap-3">
        <PeriodoSelect valor={periodo} onChange={setPeriodo} />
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
        {d && <span className="text-xs text-muted-foreground">{rotuloPeriodo(d)}</span>}
      </div>
      {!d ? (
        <div className="grid grid-cols-2 gap-3 lg:grid-cols-6">
          {Array.from({ length: 12 }).map((_, i) => (
            <Skeleton key={i} className="h-28 rounded-2xl" />
          ))}
        </div>
      ) : (
        <div className="space-y-4">
          <FaixaKpis ind={d} />
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
            <EvolucaoMensal ind={d} tipo="oportunidades" />
            <PorOrigem ind={d} onOrigem={(o) => setOrigem(origem === o ? "" : o)} sel={origem || null} />
            <FunilEtapas ind={d} />
            <PerdasPorMotivo ind={d} />
            <GanhasPorArea ind={d} />
            <PorResponsavel ind={d} onResponsavel={(id) => setResponsavel(responsavel === String(id) ? "" : String(id))} sel={responsavel ? Number(responsavel) : null} />
            <section className="card-surface flex min-w-0 flex-col p-4 sm:p-5 lg:col-span-2">
              <header className="mb-3 flex flex-wrap items-center justify-between gap-2">
                <h3 className="font-semibold">No período</h3>
                <Segmented
                  value={lista}
                  onChange={setLista}
                  opcoes={[
                    { value: "ganhas", label: "Ganhas", contagem: d.ganhas_lista.length },
                    { value: "conv", label: "Convertidos em cliente", contagem: d.convertidos_lista.length },
                  ]}
                />
              </header>
              <ul className="max-h-72 divide-y overflow-y-auto text-sm">
                {(lista === "ganhas" ? d.ganhas_lista.length : d.convertidos_lista.length) === 0 && (
                  <li className="py-6 text-center text-muted-foreground">Nada no período.</li>
                )}
                {lista === "ganhas"
                  ? d.ganhas_lista.map((g) => (
                      <li key={g.id}>
                        <button type="button" onClick={() => router.push(`/comercial/prospects/${g.tomador_id}`)} className="flex w-full items-center gap-3 px-1 py-2 text-left hover:bg-accent/50">
                          <span className="min-w-0 flex-1 truncate">
                            <b className="font-medium">{g.titulo}</b> <span className="text-muted-foreground">· {g.cliente}</span>
                          </span>
                          <span className="hidden text-xs text-muted-foreground sm:inline">{g.responsavel ?? ""}</span>
                          <span className="text-xs num">{moeda(g.valor_fechado)}</span>
                          <span className="text-xs text-muted-foreground num">{data(g.fechada_em)}</span>
                        </button>
                      </li>
                    ))
                  : d.convertidos_lista.map((c) => (
                      <li key={c.id}>
                        <button type="button" onClick={() => router.push(`/comercial/prospects/${c.id}`)} className="flex w-full items-center gap-3 px-1 py-2 text-left hover:bg-accent/50">
                          <span className="min-w-0 flex-1 truncate font-medium">{c.nome}</span>
                          <span className="hidden text-xs text-muted-foreground sm:inline">{c.origem ? (cfg.data?.origens[c.origem] ?? c.origem) : ""}</span>
                          <span className="text-xs text-muted-foreground num">{data(c.convertido_em)}</span>
                        </button>
                      </li>
                    ))}
              </ul>
            </section>
          </div>
        </div>
      )}
    </div>
  );
}
