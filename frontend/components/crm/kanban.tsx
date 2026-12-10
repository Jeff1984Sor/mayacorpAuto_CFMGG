"use client";

// Kanban genérico do Comercial (funil de oportunidades e estágios dos prospects): colunas com totais, cartões
// arrastáveis (HTML5 drag and drop, sem biblioteca) e rolagem horizontal no celular.

import { useState } from "react";

import { cn } from "@/lib/utils";

export interface ColunaKanban<T> {
  id: string;
  titulo: string;
  cor?: string | null;
  sub?: React.ReactNode;
  itens: T[];
  /** coluna que não recebe cartões (ex.: "Sem oportunidade") */
  bloqueada?: boolean;
}

export function Kanban<T>({
  colunas,
  chave,
  cartao,
  onMover,
  podeArrastar = true,
  vazio = "Arraste um cartão para cá",
}: {
  colunas: ColunaKanban<T>[];
  chave: (item: T) => string | number;
  cartao: (item: T) => React.ReactNode;
  onMover?: (item: T, destino: string, origem: string) => void;
  podeArrastar?: boolean;
  vazio?: string;
}) {
  const [arrastando, setArrastando] = useState<{ item: T; origem: string } | null>(null);
  const [sobre, setSobre] = useState<string | null>(null);
  return (
    <div className="-mx-1 overflow-x-auto px-1 pb-2">
      <div className="flex min-w-max gap-3">
        {colunas.map((c) => {
          const alvo = !!arrastando && arrastando.origem !== c.id && !c.bloqueada;
          return (
            <section
              key={c.id}
              aria-label={c.titulo}
              onDragOver={(e) => {
                if (!alvo) return;
                e.preventDefault();
                setSobre(c.id);
              }}
              onDragLeave={() => setSobre((s) => (s === c.id ? null : s))}
              onDrop={(e) => {
                e.preventDefault();
                if (arrastando && alvo) onMover?.(arrastando.item, c.id, arrastando.origem);
                setArrastando(null);
                setSobre(null);
              }}
              className={cn(
                "flex w-72 shrink-0 flex-col rounded-2xl border bg-muted/40 transition-colors",
                alvo && "border-dashed border-brand/50",
                sobre === c.id && "bg-brand/8 ring-2 ring-brand/40",
              )}
            >
              <header className="border-b px-3 pt-3 pb-2">
                <div className="flex items-center gap-2">
                  <span className="size-2.5 shrink-0 rounded-full" style={{ background: c.cor ?? "var(--viz-muted)" }} />
                  <h3 className="min-w-0 flex-1 truncate text-sm font-semibold">{c.titulo}</h3>
                  <span className="rounded-full bg-card px-2 text-xs font-medium text-muted-foreground num ring-1 ring-border">{c.itens.length}</span>
                </div>
                {c.sub && <div className="mt-1 text-xs text-muted-foreground num">{c.sub}</div>}
              </header>
              <div className="flex max-h-[65vh] min-h-24 flex-col gap-2 overflow-y-auto p-2">
                {c.itens.length === 0 ? (
                  <p className="grid flex-1 place-items-center px-2 py-6 text-center text-xs text-muted-foreground">{c.bloqueada ? "—" : vazio}</p>
                ) : (
                  c.itens.map((it) => (
                    <div
                      key={chave(it)}
                      draggable={podeArrastar}
                      onDragStart={(e) => {
                        e.dataTransfer.effectAllowed = "move";
                        setArrastando({ item: it, origem: c.id });
                      }}
                      onDragEnd={() => {
                        setArrastando(null);
                        setSobre(null);
                      }}
                      className={cn(podeArrastar && "cursor-grab active:cursor-grabbing")}
                    >
                      {cartao(it)}
                    </div>
                  ))
                )}
              </div>
            </section>
          );
        })}
      </div>
    </div>
  );
}
