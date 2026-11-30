"use client";

// Indicadores dos outros módulos do RH no Painel (/rh): cartões montados no servidor (GET /rh/painel/extras), só dos
// módulos que a pessoa pode ver.

import { useQuery } from "@tanstack/react-query";
import { ArrowRight } from "lucide-react";
import Link from "next/link";
import type React from "react";

import { api } from "@/lib/api";
import { moeda, numero } from "@/lib/format";
import { cn } from "@/lib/utils";

interface ItemPainel {
  rotulo: string;
  valor: number | string;
  formato: "numero" | "moeda" | "percentual" | "texto";
  alerta: boolean;
}
interface CartaoPainel {
  grupo: string;
  href: string;
  itens: ItemPainel[];
  lista?: { nome: string; detalhe: string; cor?: string | null }[];
}

function valor(i: ItemPainel) {
  if (i.formato === "moeda") return moeda(i.valor);
  if (i.formato === "percentual") return `${Number(i.valor).toLocaleString("pt-BR", { maximumFractionDigits: 1 })}%`;
  if (i.formato === "numero") return numero(Number(i.valor));
  return String(i.valor);
}

function PainelModulos() {
  const q = useQuery({ queryKey: ["rh", "painel", "extras"], queryFn: () => api.get<CartaoPainel[]>("/rh/painel/extras") });
  if (!q.data?.length) return null;
  return (
    <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
      {q.data.map((c) => (
        <div key={c.grupo} className="card-surface flex flex-col p-4">
          <div className="mb-3 flex items-center justify-between gap-2">
            <h3 className="font-semibold">{c.grupo}</h3>
            <Link href={c.href} className="inline-flex items-center gap-1 text-xs text-muted-foreground hover:text-foreground">
              Abrir <ArrowRight className="size-3" />
            </Link>
          </div>
          <dl className="grid grid-cols-2 gap-x-4 gap-y-2">
            {c.itens.map((i) => (
              <div key={i.rotulo} className="min-w-0">
                <dt className="truncate text-xs text-muted-foreground">{i.rotulo}</dt>
                <dd className={cn("text-lg font-semibold num", i.alerta && "text-danger-ink")}>{valor(i)}</dd>
              </div>
            ))}
          </dl>
          {!!c.lista?.length && (
            <ul className="mt-3 space-y-1 border-t pt-3 text-sm">
              {c.lista.slice(0, 6).map((p) => (
                <li key={p.nome + p.detalhe} className="flex items-center gap-2">
                  <span className="size-2 shrink-0 rounded-full" style={{ background: p.cor ?? "var(--muted-foreground)" }} />
                  <span className="truncate">{p.nome}</span>
                  <span className="ml-auto shrink-0 text-xs text-muted-foreground">{p.detalhe}</span>
                </li>
              ))}
            </ul>
          )}
        </div>
      ))}
    </div>
  );
}

export const PAINEL_EXTRAS: React.ComponentType[] = [PainelModulos];
