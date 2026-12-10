"use client";

import { Briefcase } from "lucide-react";
import Link from "next/link";

import type { DespesaDaConta } from "@/lib/financeiro";
import { cn } from "@/lib/utils";

/** "Despesa do caso #N" (a conta nasceu de uma despesa do caso): link para a aba Despesas do caso. */
export function DespesaDoCaso({ d, className }: { d: DespesaDaConta; className?: string }) {
  return (
    <Link
      href={`/faturamento/casos/${d.caso_id}?aba=despesas`}
      className={cn("inline-flex max-w-full items-center gap-1 truncate text-[11px] font-medium text-info-ink hover:underline", className)}
      title={`${d.caso_titulo}${d.cliente ? ` · ${d.cliente}` : ""}${d.faturada ? " · já faturada na ND" : ""}`}
    >
      <Briefcase className="size-3 shrink-0" /> Despesa do caso #{d.caso_numero}
      {d.reembolso && <span className="font-normal text-muted-foreground">· reembolso</span>}
      {d.faturada && <span className="font-normal text-muted-foreground">· faturada</span>}
    </Link>
  );
}
