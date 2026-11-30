"use client";

import { useQuery } from "@tanstack/react-query";

import { useFieldId } from "@/components/ui/field-id";
import { Input } from "@/components/ui/input";
import { api } from "@/lib/api";
import type { OpcoesRH } from "@/lib/rh";
import { cn } from "@/lib/utils";

// Todas as chaves começam com "rh": invalidar ["rh"] atualiza o módulo inteiro.
export function useOpcoesRH() {
  return useQuery({ queryKey: ["rh", "opcoes"], queryFn: () => api.get<OpcoesRH>("/rh/opcoes"), staleTime: 30_000 });
}

/** Seção com título dentro das abas da ficha. */
export function Secao({
  titulo,
  descricao,
  acoes,
  children,
  className,
}: {
  titulo: string;
  descricao?: React.ReactNode;
  acoes?: React.ReactNode;
  children: React.ReactNode;
  className?: string;
}) {
  return (
    <section className={cn("card-surface p-4 sm:p-5", className)}>
      <header className="mb-4 flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <h3 className="font-semibold">{titulo}</h3>
          {descricao && <p className="text-xs text-muted-foreground">{descricao}</p>}
        </div>
        {acoes && <div className="flex shrink-0 flex-wrap items-center gap-2">{acoes}</div>}
      </header>
      {children}
    </section>
  );
}

/** Campo de mês (competência). Valor "aaaa-mm". */
export function MesInput({ value, onChange, id, className }: { value: string; onChange: (v: string) => void; id?: string; className?: string }) {
  const fieldId = useFieldId();
  return <Input id={id ?? fieldId} type="month" value={value} onChange={(e) => onChange(e.target.value)} className={cn("w-44", className)} />;
}

/** Dado em modo leitura: rótulo pequeno, valor ou traço. */
export function Dado({ rotulo, valor, mono, className }: { rotulo: string; valor: React.ReactNode; mono?: boolean; className?: string }) {
  const vazio = valor === null || valor === undefined || valor === "";
  return (
    <div className={cn("min-w-0", className)}>
      <p className="text-[11px] font-medium tracking-wide text-muted-foreground uppercase">{rotulo}</p>
      <p className={cn("mt-0.5 text-sm break-words whitespace-pre-line", mono && "font-mono", vazio && "text-muted-foreground")}>{vazio ? "—" : valor}</p>
    </div>
  );
}

/** "R$ 1.234,56" digitado → "1234.56" para a API (vazio = null). */
export function paraDecimal(v: string): string | null {
  const t = v.trim();
  if (!t) return null;
  const n = t.includes(",") ? t.replace(/\./g, "").replace(",", ".") : t;
  return Number.isFinite(Number(n)) ? n : null;
}

/** "1234.56" da API → "1.234,56" para o campo. */
export const deDecimal = (v: string | number | null | undefined) =>
  v == null || v === "" ? "" : Number(v).toLocaleString("pt-BR", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
