"use client";

import { useQuery } from "@tanstack/react-query";
import { ChevronLeft, ChevronRight } from "lucide-react";

import { Pill, StatusBadge } from "@/components/mayacorp/status-badge";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";
import { data as fmtData } from "@/lib/format";
import { type DiaPonto, hhmm, MESES, type MesPonto, mesAnterior, mesSeguinte, TIPOS_BATIDA, TOM_DIA } from "@/lib/rh_ponto";
import { cn } from "@/lib/utils";

/** Colaboradores ativos (todo funcionário é um usuário), para os selects das telas do RH. */
export function usePessoas() {
  return useQuery({
    queryKey: ["rh-ponto", "pessoas"],
    queryFn: () => api.get<{ id: number; nome: string; cargo_nome: string | null }[]>("/faturamento/profissionais"),
    staleTime: 5 * 60_000,
  });
}

export function MesNav({ ano, mes, onChange }: { ano: number; mes: number; onChange: (v: { ano: number; mes: number }) => void }) {
  return (
    <div className="flex items-center gap-1">
      <Button variant="outline" size="icon-sm" aria-label="Mês anterior" onClick={() => onChange(mesAnterior(ano, mes))}>
        <ChevronLeft />
      </Button>
      <span className="w-36 text-center text-sm font-medium capitalize">
        {MESES[mes - 1]} de {ano}
      </span>
      <Button variant="outline" size="icon-sm" aria-label="Próximo mês" onClick={() => onChange(mesSeguinte(ano, mes))}>
        <ChevronRight />
      </Button>
    </div>
  );
}

export function SaldoTexto({ min, className }: { min: number; className?: string }) {
  return (
    <span className={cn("font-mono tabular-nums", min > 0 && "text-success", min < 0 && "text-danger", className)}>
      {hhmm(min, true)}
    </span>
  );
}

export function StatusDia({ d }: { d: Pick<DiaPonto, "status" | "status_rotulo"> }) {
  if (d.status === "futuro") return <span className="text-muted-foreground">—</span>;
  return <StatusBadge label={d.status_rotulo} tom={TOM_DIA[d.status]} />;
}

/** Totais do mês em cartões pequenos. */
export function TotaisMes({ r, banco }: { r: MesPonto; banco?: number }) {
  const itens: [string, React.ReactNode][] = [
    ["Previsto", <span key="p" className="font-mono">{hhmm(r.previsto_min)}</span>],
    ["Trabalhado", <span key="t" className="font-mono">{hhmm(r.trabalhado_min)}</span>],
    ["Saldo do mês", <SaldoTexto key="s" min={r.saldo_min} />],
    ["Extras", <span key="e" className="font-mono">{hhmm(r.extras_min)}</span>],
    ["Faltas", r.faltas],
    ["Atrasos", `${r.atrasos_min} min`],
  ];
  if (banco !== undefined) itens.push(["Banco de horas", <SaldoTexto key="b" min={banco} />]);
  return (
    <div className="grid grid-cols-2 gap-2 sm:grid-cols-4 lg:grid-cols-7">
      {itens.map(([rot, val]) => (
        <div key={rot} className="card-surface px-3 py-2">
          <p className="text-[11px] text-muted-foreground">{rot}</p>
          <p className="text-sm font-semibold">{val}</p>
        </div>
      ))}
    </div>
  );
}

/** O espelho do mês: um dia por linha. `acao` aparece no fim da linha (ex.: pedir ajuste, lançar batida). */
export function EspelhoTabela({ r, acao }: { r: MesPonto; acao?: (d: DiaPonto) => React.ReactNode }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[820px] text-sm">
        <thead className="border-b bg-muted/40 text-left text-xs text-muted-foreground">
          <tr>
            <th className="px-4 py-2.5 font-medium">Dia</th>
            <th className="px-3 py-2.5 font-medium">Entrada</th>
            <th className="px-3 py-2.5 font-medium">Intervalo</th>
            <th className="px-3 py-2.5 font-medium">Volta</th>
            <th className="px-3 py-2.5 font-medium">Saída</th>
            <th className="px-3 py-2.5 text-right font-medium">Trabalhado</th>
            <th className="px-3 py-2.5 text-right font-medium">Saldo</th>
            <th className="px-3 py-2.5 font-medium">Situação</th>
            {acao && <th className="w-10 px-3 py-2.5" />}
          </tr>
        </thead>
        <tbody className="divide-y">
          {r.dias.map((d) => (
            <tr key={d.data} className={cn((d.status === "folga" || d.status === "futuro") && "text-muted-foreground")}>
              <td className="px-4 py-2 whitespace-nowrap">
                <span className="font-mono">{fmtData(d.data).slice(0, 5)}</span> <span className="text-xs capitalize">{d.dia_semana}</span>
              </td>
              {TIPOS_BATIDA.map((t) => (
                <td key={t} className="px-3 py-2 font-mono tabular-nums">
                  {d[t] ?? "—"}
                </td>
              ))}
              <td className="px-3 py-2 text-right font-mono tabular-nums">{d.trabalhado_min ? hhmm(d.trabalhado_min) : "—"}</td>
              <td className="px-3 py-2 text-right">{d.saldo_min ? <SaldoTexto min={d.saldo_min} /> : <span className="text-muted-foreground">—</span>}</td>
              <td className="px-3 py-2">
                <StatusDia d={d} />
                {d.atraso_min > 0 && <span className="ml-1 text-[11px] text-muted-foreground">{d.atraso_min} min</span>}
              </td>
              {acao && <td className="px-3 py-1 text-right">{acao(d)}</td>}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function Estrelas({ valor, max = 5 }: { valor: number | null | undefined; max?: number }) {
  if (!valor) return <span className="text-muted-foreground">—</span>;
  return (
    <span className="text-amber-500" aria-label={`${valor} de ${max}`}>
      {"★".repeat(valor)}
      <span className="text-muted-foreground/40">{"★".repeat(max - valor)}</span>
    </span>
  );
}

export function FechadoPill({ fechado }: { fechado: boolean }) {
  return fechado ? <Pill tom="info">Mês fechado</Pill> : null;
}
