"use client";

// Indicadores e gráficos do Comercial (tela de Prospects e Dashboard). Mesmo desenho dos gráficos do Dashboard de
// faturamento (ChartCard, TooltipCaixa, eixos recessivos) e a paleta categórica --viz-c1..c8 (validada claro/escuro).

import { ArrowDownRight, ArrowUpRight, CalendarRange, ChartNoAxesColumn, Info, Minus } from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ComposedChart,
  LabelList,
  Line,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { ChartCard, EIXO, GRADE, LegendaItem, TooltipCaixa } from "@/components/dashboard/ui";
import { Input } from "@/components/ui/input";
import { Tooltip as Dica, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { type Indicadores, nomeMes, type Numeros, type Periodo, PRESETS, type Preset } from "@/lib/crm";
import { data, moeda, moedaCompacta, numero, percentual } from "@/lib/format";
import { cn } from "@/lib/utils";

export const VIZ = ["var(--viz-c1)", "var(--viz-c2)", "var(--viz-c3)", "var(--viz-c4)", "var(--viz-c5)", "var(--viz-c6)", "var(--viz-c7)", "var(--viz-c8)"];
const BARRA_H = { maxBarSize: 22, radius: [0, 4, 4, 0] as [number, number, number, number] };
const BARRA_V = { maxBarSize: 22, radius: [4, 4, 0, 0] as [number, number, number, number] };

interface TTProps<T> {
  active?: boolean;
  payload?: ReadonlyArray<{ payload?: T }>;
}
type CliqueGrafico = { activeIndex?: number | string | null } | null | undefined;
const indiceDo = (s: CliqueGrafico) => (s && s.activeIndex != null ? Number(s.activeIndex) : null);

/** Vazio dos gráficos: ilustra em vez de mostrar eixos sem nada. */
function SemDados({ texto = "Sem dados no período." }: { texto?: string }) {
  return (
    <div className="grid h-full min-h-40 place-items-center text-center text-sm text-muted-foreground">
      <div>
        <div className="mx-auto mb-2 grid size-10 place-items-center rounded-xl bg-brand/10 text-info-ink">
          <ChartNoAxesColumn className="size-5" />
        </div>
        {texto}
      </div>
    </div>
  );
}

// ============================================================================================ seletor de período
export function PeriodoSelect({ valor, onChange }: { valor: Periodo; onChange: (p: Periodo) => void }) {
  return (
    <div className="flex flex-wrap items-center gap-2">
      <CalendarRange className="size-4 text-muted-foreground" aria-hidden />
      <select
        aria-label="Período"
        value={valor.preset}
        onChange={(e) => onChange({ ...valor, preset: e.target.value as Preset })}
        className="h-8 rounded-md border bg-card px-2 text-sm"
      >
        {PRESETS.map((p) => (
          <option key={p.value} value={p.value}>
            {p.label}
          </option>
        ))}
      </select>
      {valor.preset === "personalizado" && (
        <>
          <Input type="date" aria-label="De" className="h-8 w-38" value={valor.de ?? ""} onChange={(e) => onChange({ ...valor, de: e.target.value })} />
          <span className="text-xs text-muted-foreground">até</span>
          <Input type="date" aria-label="Até" className="h-8 w-38" value={valor.ate ?? ""} onChange={(e) => onChange({ ...valor, ate: e.target.value })} />
        </>
      )}
    </div>
  );
}

// ============================================================================================ cartões
type Fmt = "n" | "moeda" | "pct" | "dias";
const fmt = (v: number | null | undefined, f: Fmt) =>
  v == null ? "—" : f === "moeda" ? moeda(v) : f === "pct" ? `${numero(v)}%` : f === "dias" ? `${numero(v)} d` : numero(v);

export interface Cartao {
  chave: keyof Numeros;
  titulo: string;
  formato: Fmt;
  formula: string;
  sub?: React.ReactNode;
  /** subir é ruim (perdidas, ciclo) */
  inverso?: boolean;
  semComparacao?: boolean;
}

export function CartaoKpi({ ind, c, onClick, ativo }: { ind: Indicadores; c: Cartao; onClick?: () => void; ativo?: boolean }) {
  const v = ind.atual[c.chave] as number | null;
  const ant = ind.anterior[c.chave] as number | null;
  const varc = c.semComparacao ? null : (ind.variacao[c.chave] ?? null);
  const bom = varc == null || varc === 0 ? null : c.inverso ? varc < 0 : varc > 0;
  const Seta = varc == null || varc === 0 ? Minus : varc > 0 ? ArrowUpRight : ArrowDownRight;
  const Tag = onClick ? "button" : "div";
  return (
    <Tag
      type={onClick ? "button" : undefined}
      onClick={onClick}
      className={cn(
        "card-surface relative min-w-0 p-3.5 text-left transition-shadow",
        onClick && "cursor-pointer hover:ring-1 hover:ring-brand/30",
        ativo && "ring-2 ring-brand/50",
      )}
    >
      <div className="flex items-start justify-between gap-2">
        <p className="text-[12.5px] font-medium text-muted-foreground">{c.titulo}</p>
        <Dica>
          <TooltipTrigger
            render={<span role="img" aria-label="Como é calculado" className="text-muted-foreground/70 hover:text-foreground" />}
            onClick={(e) => e.stopPropagation()}
          >
            <Info className="size-3.5" />
          </TooltipTrigger>
          <TooltipContent className="max-w-72 text-xs">{c.formula}</TooltipContent>
        </Dica>
      </div>
      <p className="mt-1.5 truncate text-xl leading-tight font-semibold tracking-tight num sm:text-2xl">{fmt(v, c.formato)}</p>
      {c.sub && <p className="mt-0.5 truncate text-xs text-muted-foreground num">{c.sub}</p>}
      <div className="mt-1.5 flex items-center gap-1.5 text-[11px]">
        {c.semComparacao ? (
          <span className="text-muted-foreground">posição de hoje</span>
        ) : varc == null ? (
          <span className="text-muted-foreground">anterior: {fmt(ant, c.formato)}</span>
        ) : (
          <>
            <span
              className={cn(
                "inline-flex items-center gap-0.5 rounded-md px-1.5 py-0.5 font-medium",
                bom === null && "bg-muted text-muted-foreground",
                bom === true && "bg-success/10 text-success-ink",
                bom === false && "bg-danger/10 text-danger-ink",
              )}
            >
              <Seta className="size-3" />
              {percentual(varc)}
            </span>
            <span className="truncate text-muted-foreground">vs. {fmt(ant, c.formato)}</span>
          </>
        )}
      </div>
    </Tag>
  );
}

export function cartoesPadrao(ind: Indicadores): Cartao[] {
  const a = ind.atual;
  const f = ind.formulas;
  return [
    { chave: "prospects_novos", titulo: "Prospects novos", formato: "n", formula: f.prospects_novos },
    { chave: "convertidos", titulo: "Viraram cliente", formato: "n", formula: f.convertidos },
    { chave: "taxa_conversao_prospects", titulo: "Conversão de prospects", formato: "pct", formula: f.taxa_conversao_prospects },
    { chave: "tempo_medio_conversao", titulo: "Tempo médio até converter", formato: "dias", formula: f.tempo_medio_conversao, inverso: true },
    { chave: "oportunidades_criadas", titulo: "Oportunidades criadas", formato: "n", formula: f.oportunidades_criadas },
    { chave: "ganhas", titulo: "Ganhas", formato: "n", formula: f.ganhas, sub: moeda(a.valor_ganho) },
    { chave: "perdidas", titulo: "Perdidas", formato: "n", formula: f.perdidas, sub: moeda(a.valor_perdido), inverso: true },
    { chave: "abertas", titulo: "Em aberto", formato: "n", formula: f.abertas, sub: `${moeda(a.valor_aberto)} · ponderado ${moeda(a.ponderado)}`, semComparacao: true },
    { chave: "taxa_ganho", titulo: "Taxa de ganho", formato: "pct", formula: f.taxa_ganho },
    { chave: "ticket_medio", titulo: "Ticket médio", formato: "moeda", formula: f.ticket_medio },
    { chave: "ciclo_medio", titulo: "Ciclo até ganhar", formato: "dias", formula: f.ciclo, sub: a.ciclo_mediano != null ? `mediana ${numero(a.ciclo_mediano)} d` : undefined, inverso: true },
    { chave: "ponderado", titulo: "Forecast ponderado", formato: "moeda", formula: "Σ valor estimado das oportunidades abertas × probabilidade da etapa.", semComparacao: true },
  ];
}

export function FaixaKpis({ ind, cartoes }: { ind: Indicadores; cartoes?: Cartao[] }) {
  const lista = cartoes ?? cartoesPadrao(ind);
  return (
    <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-4 xl:grid-cols-6">
      {lista.map((c) => (
        <CartaoKpi key={c.chave} ind={ind} c={c} />
      ))}
    </div>
  );
}

export const rotuloPeriodo = (ind: Indicadores) =>
  `${data(ind.de)} a ${data(ind.ate)} · comparado com ${data(ind.anterior_de)} a ${data(ind.anterior_ate)}`;

// ============================================================================================ funil por etapa
export function FunilEtapas({ ind, sel, onEtapa }: { ind: Indicadores; sel?: string | null; onEtapa?: (etapaId: number) => void }) {
  const dados = ind.por_etapa.map((e) => ({ ...e, rotulo: `${e.nome} · ${e.probabilidade}%` }));
  const tt = ({ active, payload }: TTProps<(typeof dados)[number]>) => {
    const p = payload?.[0]?.payload;
    if (!active || !p) return null;
    return (
      <TooltipCaixa
        titulo={p.nome}
        linhas={[
          { cor: "var(--viz-c1)", rotulo: "em aberto", valor: moeda(p.valor) },
          { cor: "var(--viz-c3)", rotulo: `ponderado (${p.probabilidade}%)`, valor: moeda(p.ponderado) },
          { cor: "var(--viz-muted)", rotulo: "oportunidades", valor: numero(p.qtd) },
        ]}
        rodape={onEtapa ? "Clique para filtrar a lista" : undefined}
      />
    );
  };
  const vazio = dados.every((d) => d.qtd === 0);
  return (
    <ChartCard
      titulo="Funil por etapa"
      subtitulo="Oportunidades em aberto hoje: valor e valor ponderado pela probabilidade"
      legenda={
        <>
          <LegendaItem cor="var(--viz-c1)" rotulo="Valor em aberto" />
          <LegendaItem cor="var(--viz-c3)" rotulo="Ponderado" />
        </>
      }
    >
      {vazio ? (
        <SemDados texto="Nenhuma oportunidade em aberto." />
      ) : (
        <div style={{ height: Math.max(180, dados.length * 52) }}>
          <ResponsiveContainer width="100%" height="100%">
            <BarChart
              data={dados}
              layout="vertical"
              margin={{ top: 4, right: 64, left: 4, bottom: 0 }}
              barGap={2}
              onClick={(s: CliqueGrafico) => {
                const i = indiceDo(s);
                if (i != null && dados[i] && onEtapa) onEtapa(dados[i].etapa_id);
              }}
              className={onEtapa ? "cursor-pointer" : undefined}
            >
              <CartesianGrid horizontal={false} {...GRADE} />
              <XAxis type="number" {...EIXO} tickFormatter={(v: number) => moedaCompacta(v).replace("R$", "").trim()} />
              <YAxis type="category" dataKey="rotulo" {...EIXO} width={150} />
              <Tooltip content={tt} cursor={{ fill: "var(--accent)", opacity: 0.5 }} />
              <Bar dataKey="valor" fill="var(--viz-c1)" {...BARRA_H}>
                {dados.map((d) => (
                  <Cell key={d.etapa_id} fillOpacity={sel && sel !== `etapa:${d.etapa_id}` ? 0.28 : 1} />
                ))}
                <LabelList dataKey="qtd" position="right" className="fill-muted-foreground text-[11px]" formatter={(v) => `${v} op.`} />
              </Bar>
              <Bar dataKey="ponderado" fill="var(--viz-c3)" {...BARRA_H}>
                {dados.map((d) => (
                  <Cell key={d.etapa_id} fillOpacity={sel && sel !== `etapa:${d.etapa_id}` ? 0.28 : 1} />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>
      )}
    </ChartCard>
  );
}

// ============================================================================================ por origem (donut)
export function PorOrigem({ ind, sel, onOrigem }: { ind: Indicadores; sel?: string | null; onOrigem?: (origem: string) => void }) {
  const base = ind.por_origem.filter((o) => o.prospects + o.convertidos > 0);
  // no máximo 8 fatias: o resto vira "Outros"
  const dados = base.length > 8
    ? [...base.slice(0, 7), base.slice(7).reduce((s, o) => ({ ...s, prospects: s.prospects + o.prospects, convertidos: s.convertidos + o.convertidos }),
      { origem: "", nome: "Outros", prospects: 0, convertidos: 0 })]
    : base;
  const total = dados.reduce((s, o) => s + o.prospects, 0);
  const tt = ({ active, payload }: TTProps<(typeof dados)[number]>) => {
    const p = payload?.[0]?.payload;
    if (!active || !p) return null;
    return (
      <TooltipCaixa
        titulo={p.nome}
        linhas={[
          { cor: "var(--viz-c1)", rotulo: "prospects novos", valor: numero(p.prospects) },
          { cor: "var(--viz-c3)", rotulo: "viraram cliente", valor: numero(p.convertidos) },
        ]}
        rodape={onOrigem && p.origem ? "Clique para filtrar a lista" : undefined}
      />
    );
  };
  return (
    <ChartCard titulo="Prospects por origem" subtitulo="Novos e convertidos no período">
      {dados.length === 0 ? (
        <SemDados />
      ) : (
        <div className="flex flex-col items-center gap-4 sm:flex-row">
          <div className="relative size-44 shrink-0">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie
                  data={dados}
                  dataKey={(d: (typeof dados)[number]) => d.prospects + d.convertidos}
                  nameKey="nome"
                  innerRadius="62%"
                  outerRadius="96%"
                  paddingAngle={dados.length > 1 ? 2 : 0}
                  cornerRadius={4}
                  stroke="var(--card)"
                  strokeWidth={2}
                  onClick={(d: { payload?: (typeof dados)[number] }) => d?.payload?.origem && onOrigem?.(d.payload.origem)}
                  className={onOrigem ? "cursor-pointer" : undefined}
                >
                  {dados.map((d, i) => (
                    <Cell key={d.nome} fill={VIZ[i % 8]} fillOpacity={sel && sel !== d.origem ? 0.28 : 1} />
                  ))}
                </Pie>
                <Tooltip content={tt} />
              </PieChart>
            </ResponsiveContainer>
            <div className="pointer-events-none absolute inset-0 grid place-items-center text-center">
              <div>
                <p className="text-lg font-semibold num">{numero(total)}</p>
                <p className="text-[11px] text-muted-foreground">novos</p>
              </div>
            </div>
          </div>
          <ul className="w-full min-w-0 flex-1 space-y-1 text-sm">
            {dados.map((d, i) => (
              <li key={d.nome}>
                <button
                  type="button"
                  disabled={!onOrigem || !d.origem}
                  onClick={() => onOrigem?.(d.origem)}
                  className={cn(
                    "flex w-full items-center gap-2 rounded-md px-2 py-1 text-left hover:bg-accent/60",
                    sel === d.origem && "bg-accent",
                  )}
                >
                  <span className="size-2.5 shrink-0 rounded-[3px]" style={{ background: VIZ[i % 8] }} />
                  <span className="min-w-0 flex-1 truncate">{d.nome}</span>
                  <span className="text-xs text-muted-foreground num">
                    {d.prospects} · {d.convertidos} conv.
                  </span>
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
    </ChartCard>
  );
}

// ============================================================================================ evolução mensal
export function EvolucaoMensal({ ind, onMes, tipo = "prospects" }: { ind: Indicadores; onMes?: (mes: string) => void; tipo?: "prospects" | "oportunidades" }) {
  const dados = ind.serie.map((s) => ({ ...s, rotulo: nomeMes(s.mes) }));
  const series =
    tipo === "prospects"
      ? [
          { k: "novos", nome: "Prospects novos", cor: "var(--viz-c1)" },
          { k: "convertidos", nome: "Viraram cliente", cor: "var(--viz-c3)" },
        ]
      : [
          { k: "ganhas", nome: "Ganhas", cor: "var(--viz-c3)" },
          { k: "perdidas", nome: "Perdidas", cor: "var(--viz-c8)" },
          { k: "convertidos", nome: "Convertidos", cor: "var(--viz-c1)" },
        ];
  const tt = ({ active, payload }: TTProps<(typeof dados)[number]>) => {
    const p = payload?.[0]?.payload;
    if (!active || !p) return null;
    return (
      <TooltipCaixa
        titulo={p.rotulo}
        linhas={[
          ...series.map((s) => ({ cor: s.cor, rotulo: s.nome.toLowerCase(), valor: numero(p[s.k as "novos"]) })),
          ...(tipo === "oportunidades" ? [{ cor: "var(--viz-muted)", rotulo: "valor ganho", valor: moeda(p.valor_ganho) }] : []),
        ]}
        rodape={onMes ? "Clique para ver o mês" : undefined}
      />
    );
  };
  const vazio = dados.every((d) => series.every((s) => !d[s.k as "novos"]));
  return (
    <ChartCard
      titulo={tipo === "prospects" ? "Novos prospects × convertidos" : "Ganhas, perdidas e convertidos por mês"}
      subtitulo="Pelas datas de entrada, de conversão e de fechamento"
      className="lg:col-span-2"
      legenda={series.map((s) => (
        <LegendaItem key={s.k} cor={s.cor} rotulo={s.nome} forma={s.k === "convertidos" && tipo === "oportunidades" ? "linha" : "rect"} />
      ))}
    >
      {vazio ? (
        <SemDados />
      ) : (
        <div className="h-64">
          <ResponsiveContainer width="100%" height="100%">
            <ComposedChart
              data={dados}
              margin={{ top: 8, right: 8, left: -12, bottom: 0 }}
              barGap={2}
              onClick={(s: CliqueGrafico) => {
                const i = indiceDo(s);
                if (i != null && dados[i] && onMes) onMes(dados[i].mes);
              }}
              className={onMes ? "cursor-pointer" : undefined}
            >
              <CartesianGrid vertical={false} {...GRADE} />
              <XAxis dataKey="rotulo" {...EIXO} interval="preserveStartEnd" />
              <YAxis {...EIXO} allowDecimals={false} width={36} />
              <Tooltip content={tt} cursor={{ fill: "var(--accent)", opacity: 0.5 }} />
              {series.map((s) =>
                s.k === "convertidos" && tipo === "oportunidades" ? (
                  <Line key={s.k} type="monotone" dataKey={s.k} stroke={s.cor} strokeWidth={2} dot={{ r: 3 }} />
                ) : (
                  <Bar key={s.k} dataKey={s.k} fill={s.cor} {...BARRA_V} />
                ),
              )}
            </ComposedChart>
          </ResponsiveContainer>
        </div>
      )}
    </ChartCard>
  );
}

// ============================================================================================ por responsável
export function PorResponsavel({ ind, sel, onResponsavel }: { ind: Indicadores; sel?: number | null; onResponsavel?: (id: number) => void }) {
  const dados = ind.por_responsavel.slice(0, 8);
  const tt = ({ active, payload }: TTProps<(typeof dados)[number]>) => {
    const p = payload?.[0]?.payload;
    if (!active || !p) return null;
    return (
      <TooltipCaixa
        titulo={p.nome}
        linhas={[
          { cor: "var(--viz-c7)", rotulo: "ponderado", valor: moeda(p.ponderado) },
          { cor: "var(--viz-muted)", rotulo: "em aberto", valor: moeda(p.valor) },
          { cor: "var(--viz-muted)", rotulo: "oportunidades", valor: numero(p.qtd) },
        ]}
        rodape={onResponsavel && p.responsavel_id ? "Clique para filtrar a lista" : undefined}
      />
    );
  };
  return (
    <ChartCard titulo="Ponderado por responsável" subtitulo="Valor em aberto × probabilidade da etapa">
      {dados.length === 0 ? (
        <SemDados texto="Nenhuma oportunidade em aberto." />
      ) : (
        <div style={{ height: Math.max(160, dados.length * 40) }}>
          <ResponsiveContainer width="100%" height="100%">
            <BarChart
              data={dados}
              layout="vertical"
              margin={{ top: 4, right: 72, left: 4, bottom: 0 }}
              onClick={(s: CliqueGrafico) => {
                const i = indiceDo(s);
                const r = i != null ? dados[i] : null;
                if (r?.responsavel_id && onResponsavel) onResponsavel(r.responsavel_id);
              }}
              className={onResponsavel ? "cursor-pointer" : undefined}
            >
              <CartesianGrid horizontal={false} {...GRADE} />
              <XAxis type="number" hide />
              <YAxis type="category" dataKey="nome" {...EIXO} width={120} />
              <Tooltip content={tt} cursor={{ fill: "var(--accent)", opacity: 0.5 }} />
              <Bar dataKey="ponderado" fill="var(--viz-c7)" {...BARRA_H}>
                {dados.map((d) => (
                  <Cell key={d.nome} fillOpacity={sel && sel !== d.responsavel_id ? 0.28 : 1} />
                ))}
                <LabelList dataKey="ponderado" position="right" className="fill-foreground text-[11px]" formatter={(v) => moedaCompacta(Number(v))} />
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>
      )}
    </ChartCard>
  );
}

// ============================================================================================ perdas por motivo
export function PerdasPorMotivo({ ind }: { ind: Indicadores }) {
  const dados = ind.perdas_por_motivo.slice(0, 8);
  const tt = ({ active, payload }: TTProps<(typeof dados)[number]>) => {
    const p = payload?.[0]?.payload;
    if (!active || !p) return null;
    return (
      <TooltipCaixa
        titulo={p.nome}
        linhas={[
          { cor: "var(--viz-c8)", rotulo: "perdidas", valor: numero(p.qtd) },
          { cor: "var(--viz-muted)", rotulo: "valor estimado", valor: moeda(p.valor) },
        ]}
      />
    );
  };
  return (
    <ChartCard titulo="Principais motivos de perda" subtitulo="Oportunidades perdidas no período">
      {dados.length === 0 ? (
        <SemDados texto="Nenhuma perda no período." />
      ) : (
        <div style={{ height: Math.max(140, dados.length * 36) }}>
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={dados} layout="vertical" margin={{ top: 4, right: 40, left: 4, bottom: 0 }}>
              <CartesianGrid horizontal={false} {...GRADE} />
              <XAxis type="number" hide allowDecimals={false} />
              <YAxis type="category" dataKey="nome" {...EIXO} width={150} />
              <Tooltip content={tt} cursor={{ fill: "var(--accent)", opacity: 0.5 }} />
              <Bar dataKey="qtd" fill="var(--viz-c8)" {...BARRA_H}>
                <LabelList dataKey="qtd" position="right" className="fill-foreground text-[11px]" />
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>
      )}
    </ChartCard>
  );
}

// ============================================================================================ ganhas por área
export function GanhasPorArea({ ind }: { ind: Indicadores }) {
  const dados = ind.ganhas_por_area.slice(0, 8);
  return (
    <ChartCard titulo="Ganhas por área" subtitulo="Valor fechado no período">
      {dados.length === 0 ? (
        <SemDados texto="Nenhuma oportunidade ganha no período." />
      ) : (
        <div style={{ height: Math.max(140, dados.length * 36) }}>
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={dados} layout="vertical" margin={{ top: 4, right: 72, left: 4, bottom: 0 }}>
              <CartesianGrid horizontal={false} {...GRADE} />
              <XAxis type="number" hide />
              <YAxis type="category" dataKey="nome" {...EIXO} width={130} />
              <Tooltip
                content={({ active, payload }: TTProps<(typeof dados)[number]>) => {
                  const p = payload?.[0]?.payload;
                  return active && p ? (
                    <TooltipCaixa titulo={p.nome} linhas={[{ cor: "var(--viz-c3)", rotulo: `${p.qtd} ganha(s)`, valor: moeda(p.valor) }]} />
                  ) : null;
                }}
                cursor={{ fill: "var(--accent)", opacity: 0.5 }}
              />
              <Bar dataKey="valor" {...BARRA_H}>
                {dados.map((d, i) => (
                  <Cell key={d.nome} fill={VIZ[i % 8]} />
                ))}
                <LabelList dataKey="valor" position="right" className="fill-foreground text-[11px]" formatter={(v) => moedaCompacta(Number(v))} />
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>
      )}
    </ChartCard>
  );
}
