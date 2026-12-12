"use client";

import { useQuery } from "@tanstack/react-query";
import { ChevronDown, ChevronRight, Network } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { EmptyState } from "@/components/mayacorp/empty-state";
import { PageHeader } from "@/components/mayacorp/page-header";
import { UserAvatar } from "@/components/mayacorp/user-avatar";
import { Skeleton } from "@/components/ui/skeleton";
import { api } from "@/lib/api";
import type { NoOrganograma } from "@/lib/rh";
import { cn } from "@/lib/utils";

function contar(n: NoOrganograma): number {
  return n.filhos.reduce((a, f) => a + 1 + contar(f), 0);
}

function Cartao({ no }: { no: NoOrganograma }) {
  return (
    <Link
      href={`/rh/colaboradores/${no.id}`}
      className="card-surface flex w-56 items-center gap-3 p-3 transition-all hover:-translate-y-0.5 hover:border-brand/40"
    >
      <UserAvatar nome={no.nome} fotoUrl={no.foto_url} className="size-10" />
      <div className="min-w-0">
        <p className="truncate text-sm font-medium">{no.nome}</p>
        <p className="truncate text-xs text-muted-foreground">{no.cargo ?? "Sem categoria"}</p>
        {no.departamento && <p className="truncate text-[11px] text-muted-foreground/80">{no.departamento}</p>}
      </div>
    </Link>
  );
}

/** Um nó e a equipe abaixo dele, em árvore recolhível (funciona em qualquer largura de tela). */
function Ramo({ no, nivel }: { no: NoOrganograma; nivel: number }) {
  const [aberto, setAberto] = useState(nivel < 2);
  const total = contar(no);
  return (
    <li className="relative">
      <div className="flex items-center gap-2">
        {no.filhos.length > 0 ? (
          <button
            type="button"
            onClick={() => setAberto(!aberto)}
            className="grid size-6 shrink-0 place-items-center rounded-md text-muted-foreground hover:bg-accent"
            aria-label={aberto ? "Recolher equipe" : "Mostrar equipe"}
          >
            {aberto ? <ChevronDown className="size-4" /> : <ChevronRight className="size-4" />}
          </button>
        ) : (
          <span className="size-6 shrink-0" />
        )}
        <Cartao no={no} />
        {no.filhos.length > 0 && (
          <span className="text-xs text-muted-foreground">
            {no.filhos.length} direto(s){total > no.filhos.length ? ` · ${total} no total` : ""}
          </span>
        )}
      </div>
      {aberto && no.filhos.length > 0 && (
        <ul className={cn("mt-2 ml-3 space-y-2 border-l border-dashed pl-6")}>
          {no.filhos.map((f) => (
            <Ramo key={f.id} no={f} nivel={nivel + 1} />
          ))}
        </ul>
      )}
    </li>
  );
}

export default function OrganogramaPage() {
  const q = useQuery({ queryKey: ["rh", "organograma"], queryFn: () => api.get<{ raizes: NoOrganograma[]; total: number }>("/rh/organograma") });
  return (
    <div>
      <PageHeader
        titulo="Organograma"
        descricao="Quem reporta a quem, pelo gestor de cada ficha. Sem gestor, a pessoa aparece no topo."
        icone={Network}
        migalhas={[{ label: "RH" }, { label: "Organograma" }]}
      />
      {q.isPending ? (
        <Skeleton className="h-96 rounded-2xl" />
      ) : !q.data?.total ? (
        <div className="card-surface">
          <EmptyState icone={Network} titulo="Ninguém na equipe ainda" descricao="Cadastre os colaboradores e informe o gestor de cada um." />
        </div>
      ) : (
        <div className="card-surface overflow-x-auto p-4 sm:p-6">
          <ul className="space-y-3">
            {q.data.raizes.map((r) => (
              <Ramo key={r.id} no={r} nivel={0} />
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
