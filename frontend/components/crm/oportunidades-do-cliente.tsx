"use client";

// Aba "Oportunidades" da ficha do cliente: o histórico comercial (inclusive as novas oportunidades de um cliente).

import { useQuery } from "@tanstack/react-query";
import { ArrowRight } from "lucide-react";
import Link from "next/link";

import { ListaOportunidades } from "@/components/crm/lista-oportunidades";
import { api } from "@/lib/api";
import type { Oportunidade } from "@/lib/crm";

export function OportunidadesDoCliente({ tomadorId, nome }: { tomadorId: number; nome: string }) {
  const q = useQuery({
    queryKey: ["crm", "oportunidades", { cliente: tomadorId }],
    queryFn: () => api.get<Oportunidade[]>(`/crm/clientes/${tomadorId}/oportunidades`),
  });
  return (
    <div className="space-y-2">
      <ListaOportunidades tomadorId={tomadorId} tomadorNome={nome} ops={q.data ?? []} />
      <Link href={`/comercial/prospects/${tomadorId}`} className="inline-flex items-center gap-1 text-sm text-info-ink hover:underline">
        Ficha comercial (atividades, propostas e histórico) <ArrowRight className="size-3.5" />
      </Link>
    </div>
  );
}
