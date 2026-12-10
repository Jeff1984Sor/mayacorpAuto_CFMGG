"use client";

/**
 * Aviso do período de lançamento de timesheet nos formulários de horas (Timesheet, ficha do caso): mostra o que está
 * aberto hoje para o profissional e avisa quando a data escolhida está fechada. Sem períodos cadastrados não mostra nada.
 * A trava de verdade é do servidor (backend/app/modules/faturamento/ts_periodos.py).
 */

import { CalendarCheck, Lock } from "lucide-react";

import { cn } from "@/lib/utils";
import { dataFechada, faixa, usePeriodoAberto } from "@/lib/ts-periodos";

/** Mensagem de data fechada para o formulário bloquear o envio (null = pode lançar). */
export function useDataFechada(profissionalId: number | null | undefined, dataIso: string) {
  const aberto = usePeriodoAberto(profissionalId);
  return dataFechada(aberto.data, dataIso);
}

export function AvisoPeriodo({ profissionalId, data, className }: { profissionalId?: number | null; data: string; className?: string }) {
  const aberto = usePeriodoAberto(profissionalId);
  const a = aberto.data;
  if (!a?.ligado) return null;
  const fechado = dataFechada(a, data);
  if (fechado) {
    return (
      <p role="alert" className={cn("flex items-start gap-2 rounded-xl border border-danger/30 bg-danger/8 px-3 py-2 text-xs text-danger", className)}>
        <Lock className="mt-0.5 size-3.5 shrink-0" />
        {fechado}
      </p>
    );
  }
  return (
    <p className={cn("flex flex-wrap items-center gap-1.5 text-xs text-muted-foreground", className)}>
      <CalendarCheck className="size-3.5 text-success" />
      {a.janelas.length ? (
        <>
          Aberto para lançar:{" "}
          {a.janelas.map((j) => (
            <span key={`${j.origem}${j.de}`} className="rounded-full bg-muted px-2 py-0.5 font-mono text-[11px]">
              {faixa(j.de, j.ate)}
              {j.origem === "excecao" ? " (exceção)" : ""}
            </span>
          ))}
        </>
      ) : (
        "Nenhum período aberto: lançamento de horas fechado."
      )}
    </p>
  );
}
