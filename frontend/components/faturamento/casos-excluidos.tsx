"use client";

import { useQuery } from "@tanstack/react-query";
import { Trash2 } from "lucide-react";
import Link from "next/link";

import { EmptyState } from "@/components/mayacorp/empty-state";
import { Skeleton } from "@/components/ui/skeleton";
import { api } from "@/lib/api";
import { useUsaContrato } from "@/lib/contrato";
import type { CasoOut } from "@/lib/faturamento";
import { data } from "@/lib/format";

/** Aba "Casos excluídos" do cliente: o único lugar em que eles aparecem. Para voltar, muda-se a situação na ficha. */
export function CasosExcluidosDoCliente({ tomadorId }: { tomadorId: number }) {
  const usaContrato = useUsaContrato();
  const q = useQuery({
    queryKey: ["fat", "casos", "excluidos", tomadorId],
    queryFn: () => api.get<CasoOut[]>("/faturamento/casos", { tomador_id: tomadorId, status: "excluido" }),
  });
  if (q.isPending) return <Skeleton className="h-32 rounded-2xl" />;
  if (q.isError) return <p className="text-sm text-danger-ink">Não consegui carregar os casos excluídos.</p>;
  if (!q.data.length)
    return (
      <EmptyState
        icone={Trash2}
        titulo="Nenhum caso excluído"
        descricao="Os casos com a situação Excluído ficam só aqui: não aparecem nas listas, nos relatórios nem na cobrança."
      />
    );
  return (
    <div className="space-y-2">
      <p className="text-xs text-muted-foreground">
        {q.data.length === 1 ? "1 caso excluído" : `${q.data.length} casos excluídos`}. Eles só aparecem aqui. Para voltar a usar um deles, abra
        o caso e mude a situação.
      </p>
      <div className="overflow-x-auto rounded-xl border">
        <table className="w-full min-w-[560px] text-sm">
          <thead className="border-b bg-muted/40 text-left text-xs text-muted-foreground">
            <tr>
              <th className="px-3 py-2 font-medium">Nº</th>
              <th className="px-3 py-2 font-medium">Caso</th>
              {usaContrato && <th className="px-3 py-2 font-medium">Contrato</th>}
              <th className="px-3 py-2 font-medium">Responsável</th>
              <th className="px-3 py-2 font-medium">Abertura</th>
            </tr>
          </thead>
          <tbody className="divide-y">
            {q.data.map((c) => (
              <tr key={c.id}>
                <td className="px-3 py-2 font-mono text-[13px]">#{c.numero}</td>
                <td className="px-3 py-2">
                  <Link href={`/faturamento/casos/${c.id}`} className="font-medium hover:underline">
                    {c.titulo}
                  </Link>
                  {c.area_nome && <p className="text-xs text-muted-foreground">{c.area_nome}</p>}
                </td>
                {usaContrato && <td className="px-3 py-2 text-muted-foreground">{c.contrato_nome}</td>}
                <td className="px-3 py-2 text-muted-foreground">{c.responsavel_nome ?? "—"}</td>
                <td className="px-3 py-2 whitespace-nowrap text-muted-foreground">{c.data_abertura ? data(c.data_abertura) : "—"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
