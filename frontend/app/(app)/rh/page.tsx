"use client";

import { useQuery } from "@tanstack/react-query";
import { Cake, LayoutDashboard, PartyPopper, TrendingDown, UserMinus, UserPlus, Users, Wallet } from "lucide-react";
import Link from "next/link";
import { Bar, CartesianGrid, ComposedChart, Line, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

import { ChartCard, EIXO, GRADE, LegendaItem, TooltipCaixa } from "@/components/dashboard/ui";
import { KpiCard } from "@/components/mayacorp/kpi-card";
import { PageHeader } from "@/components/mayacorp/page-header";
import { UserAvatar } from "@/components/mayacorp/user-avatar";
import { PAINEL_EXTRAS } from "@/components/rh/painel-extras";
import { Skeleton } from "@/components/ui/skeleton";
import { api } from "@/lib/api";
import { moeda, numero } from "@/lib/format";
import { MESES, type PainelRH } from "@/lib/rh";

const CORES = ["var(--viz-c1)", "var(--viz-c2)", "var(--viz-c3)", "var(--viz-c4)", "var(--viz-c5)", "var(--viz-c6)", "var(--viz-c7)", "var(--viz-c8)"];

/** Barras horizontais simples (até 8 categorias; o resto vira "Outros"). */
function Distribuicao({ dados, vazio = "Sem dados" }: { dados: { nome: string; valor: number }[]; vazio?: string }) {
  const lista = dados.length > 8 ? [...dados.slice(0, 7), { nome: "Outros", valor: dados.slice(7).reduce((a, d) => a + d.valor, 0) }] : dados;
  const max = Math.max(1, ...lista.map((d) => d.valor));
  const total = lista.reduce((a, d) => a + d.valor, 0);
  if (!total) return <p className="grid h-32 place-items-center text-sm text-muted-foreground">{vazio}</p>;
  return (
    <ul className="space-y-2.5">
      {lista.map((d, i) => (
        <li key={d.nome} className="text-sm">
          <div className="mb-1 flex items-center justify-between gap-2">
            <span className="truncate">{d.nome}</span>
            <span className="shrink-0 tabular-nums text-muted-foreground">
              <strong className="text-foreground">{d.valor}</strong> · {Math.round((d.valor / total) * 100)}%
            </span>
          </div>
          <div className="h-2 rounded-full bg-muted">
            <div className="h-2 rounded-full" style={{ width: `${(d.valor / max) * 100}%`, background: d.nome === "Outros" ? "var(--viz-muted)" : CORES[i % 8] }} />
          </div>
        </li>
      ))}
    </ul>
  );
}

const rotuloMes = (iso: string) => {
  const [a, m] = iso.split("-");
  return `${MESES[Number(m) - 1].slice(0, 3)}/${a.slice(2)}`;
};

export default function PainelRHPage() {
  const q = useQuery({ queryKey: ["rh", "painel"], queryFn: () => api.get<PainelRH>("/rh/painel") });
  const d = q.data;
  const serie = (d?.serie ?? []).map((s) => ({ ...s, rotulo: rotuloMes(s.mes) }));

  return (
    <div>
      <PageHeader titulo="Painel de RH" descricao="Equipe, movimentação dos últimos 12 meses e custo mensal." icone={LayoutDashboard} migalhas={[{ label: "RH" }, { label: "Painel" }]} />
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-6">
        <KpiCard titulo="Ativos" valor={numero(d?.ativos)} icone={Users} carregando={q.isPending} indice={0} dica="Colaboradores ativos hoje" />
        <KpiCard titulo="Admissões (12m)" valor={numero(d?.admissoes_12m)} icone={UserPlus} carregando={q.isPending} indice={1} />
        <KpiCard titulo="Desligamentos (12m)" valor={numero(d?.desligamentos_12m)} icone={UserMinus} carregando={q.isPending} indice={2} />
        <KpiCard
          titulo="Turnover (12m)"
          valor={`${(d?.turnover_12m ?? 0).toLocaleString("pt-BR")}%`}
          icone={TrendingDown}
          carregando={q.isPending}
          indice={3}
          dica="(admissões + desligamentos) ÷ 2 ÷ média do headcount"
        />
        <KpiCard titulo="Custo mensal" valor={moeda(d?.custo_mensal)} icone={Wallet} carregando={q.isPending} indice={4} dica="Itens de pagamento recorrentes ativos" />
        <KpiCard titulo="Custo médio" valor={moeda(d?.custo_medio)} icone={Wallet} carregando={q.isPending} indice={5} dica="Custo mensal ÷ ativos" />
      </div>

      {q.isPending ? (
        <Skeleton className="mt-4 h-80 rounded-2xl" />
      ) : (
        d && (
          <div className="mt-4 grid gap-4 lg:grid-cols-3">
            <ChartCard
              titulo="Headcount e movimentação"
              subtitulo="Pessoas na equipe no fim de cada mês; admissões e desligamentos no mês"
              className="lg:col-span-2"
              legenda={
                <>
                  <LegendaItem cor="var(--viz-c1)" rotulo="Headcount" forma="linha" />
                  <LegendaItem cor="var(--viz-c3)" rotulo="Admissões" />
                  <LegendaItem cor="var(--viz-c8)" rotulo="Desligamentos" />
                </>
              }
            >
              <div className="h-72">
                <ResponsiveContainer width="100%" height="100%">
                  <ComposedChart data={serie} margin={{ top: 8, right: 8, left: 0, bottom: 0 }} barGap={2}>
                    <CartesianGrid vertical={false} {...GRADE} />
                    <XAxis dataKey="rotulo" {...EIXO} />
                    <YAxis {...EIXO} width={32} allowDecimals={false} />
                    <Tooltip
                      cursor={{ fill: "var(--accent)", opacity: 0.5 }}
                      content={({ active, payload }) => {
                        const p = payload?.[0]?.payload as (typeof serie)[number] | undefined;
                        if (!active || !p) return null;
                        return (
                          <TooltipCaixa
                            titulo={p.rotulo}
                            linhas={[
                              { cor: "var(--viz-c1)", rotulo: "Headcount", valor: String(p.headcount) },
                              { cor: "var(--viz-c3)", rotulo: "Admissões", valor: String(p.admissoes) },
                              { cor: "var(--viz-c8)", rotulo: "Desligamentos", valor: String(p.desligamentos) },
                            ]}
                          />
                        );
                      }}
                    />
                    <Bar dataKey="admissoes" fill="var(--viz-c3)" maxBarSize={18} radius={[4, 4, 0, 0]} />
                    <Bar dataKey="desligamentos" fill="var(--viz-c8)" maxBarSize={18} radius={[4, 4, 0, 0]} />
                    <Line type="monotone" dataKey="headcount" stroke="var(--viz-c1)" strokeWidth={2.5} dot={{ r: 3 }} isAnimationActive={false} />
                  </ComposedChart>
                </ResponsiveContainer>
              </div>
            </ChartCard>

            <ChartCard titulo="Aniversariantes do mês" subtitulo={MESES[Number(d.hoje.slice(5, 7)) - 1]}>
              {d.aniversariantes.length === 0 ? (
                <p className="grid h-32 place-items-center text-sm text-muted-foreground">Ninguém faz aniversário este mês.</p>
              ) : (
                <ul className="space-y-2">
                  {d.aniversariantes.map((a) => (
                    <li key={a.usuario_id}>
                      <Link href={`/rh/colaboradores/${a.usuario_id}`} className="flex items-center gap-3 rounded-lg p-1.5 hover:bg-accent">
                        <span className="grid size-9 shrink-0 place-items-center rounded-lg bg-brand/12 text-sm font-semibold text-navy tabular-nums dark:text-brand">
                          {a.dia}
                        </span>
                        <span className="min-w-0">
                          <span className="block truncate text-sm font-medium">{a.nome}</span>
                          <span className="block truncate text-xs text-muted-foreground">{a.cargo ?? "—"}</span>
                        </span>
                        <Cake className="ml-auto size-4 text-muted-foreground" />
                      </Link>
                    </li>
                  ))}
                </ul>
              )}
            </ChartCard>

            <ChartCard titulo="Por categoria do profissional">
              <Distribuicao dados={d.por_cargo} />
            </ChartCard>
            <ChartCard titulo="Por tipo de contrato">
              <Distribuicao dados={d.por_contrato} />
            </ChartCard>
            <ChartCard titulo="Tempo de casa" subtitulo="Ativos com data de admissão">
              <Distribuicao dados={d.antiguidade} />
            </ChartCard>

            <ChartCard titulo="Por departamento" subtitulo="Pessoas e custo mensal (itens de pagamento)" className="lg:col-span-2">
              {d.por_departamento.length === 0 ? (
                <p className="grid h-32 place-items-center text-sm text-muted-foreground">Sem dados</p>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full min-w-[420px] text-sm">
                    <thead className="border-b text-left text-xs text-muted-foreground">
                      <tr>
                        <th className="py-2 pr-3 font-medium">Departamento</th>
                        <th className="px-3 py-2 text-right font-medium">Pessoas</th>
                        <th className="px-3 py-2 text-right font-medium">Custo mensal</th>
                        <th className="px-3 py-2 text-right font-medium">Custo médio</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y">
                      {d.por_departamento.map((x) => (
                        <tr key={x.nome}>
                          <td className="py-2 pr-3">{x.nome}</td>
                          <td className="px-3 py-2 text-right tabular-nums">{x.pessoas}</td>
                          <td className="px-3 py-2 text-right font-mono tabular-nums">{moeda(x.custo)}</td>
                          <td className="px-3 py-2 text-right font-mono tabular-nums">{moeda(Number(x.custo) / (x.pessoas || 1))}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </ChartCard>

            <ChartCard titulo="Próximas comemorações" subtitulo="Aniversários de vida e de casa, 30 dias">
              {d.proximas_comemoracoes.length === 0 ? (
                <p className="grid h-32 place-items-center text-sm text-muted-foreground">Nada nos próximos 30 dias.</p>
              ) : (
                <ul className="space-y-2">
                  {d.proximas_comemoracoes.slice(0, 8).map((c) => (
                    <li key={`${c.usuario_id}-${c.tipo}`} className="flex items-center gap-2.5 text-sm">
                      <UserAvatar nome={c.nome} fotoUrl={c.foto_url} className="size-7" textoClassName="text-[10px]" />
                      <span className="min-w-0 flex-1 truncate">
                        {c.nome}
                        <span className="text-xs text-muted-foreground">
                          {" "}
                          · {c.tipo === "nascimento" ? "aniversário" : `${c.anos} ano(s) de casa`}
                        </span>
                      </span>
                      <span className="shrink-0 text-xs tabular-nums text-muted-foreground">{c.dia.slice(8, 10)}/{c.dia.slice(5, 7)}</span>
                      {c.tipo === "casa" ? <PartyPopper className="size-3.5 text-muted-foreground" /> : <Cake className="size-3.5 text-muted-foreground" />}
                    </li>
                  ))}
                </ul>
              )}
            </ChartCard>
          </div>
        )
      )}

      {PAINEL_EXTRAS.length > 0 && (
        <div className="mt-4 space-y-4">
          {PAINEL_EXTRAS.map((Extra, i) => (
            <Extra key={i} />
          ))}
        </div>
      )}
    </div>
  );
}
