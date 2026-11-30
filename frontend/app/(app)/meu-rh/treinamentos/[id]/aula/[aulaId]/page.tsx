"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { BookOpen } from "lucide-react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";

import { EmptyState } from "@/components/mayacorp/empty-state";
import { PlayerAula } from "@/components/rh_treinamentos/player";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { api } from "@/lib/api";
import type { AulaPlayer } from "@/lib/rh_treinamentos";

export default function AulaPage() {
  const { id, aulaId } = useParams<{ id: string; aulaId: string }>();
  const qc = useQueryClient();
  const router = useRouter();
  const chave = ["trn", "aula", aulaId];
  const q = useQuery({ queryKey: chave, queryFn: () => api.get<AulaPlayer>(`/rh/eu/treinamentos/aulas/${aulaId}`), retry: false });
  if (q.isLoading) return <Skeleton className="mx-auto h-96 max-w-3xl" />;
  if (!q.data)
    return (
      <EmptyState
        icone={BookOpen}
        titulo="Aula indisponível"
        descricao={(q.error as Error | null)?.message}
        acao={<Button variant="outline" render={<Link href={`/meu-rh/treinamentos/${id}`} />}>Voltar ao curso</Button>}
      />
    );
  return (
    <PlayerAula
      aula={q.data}
      base="/rh/eu/treinamentos"
      linkAula={(a) => `/meu-rh/treinamentos/${id}/aula/${a}`}
      linkCurso={`/meu-rh/treinamentos/${id}`}
      onMudou={(a) => qc.setQueryData(chave, a)}
      onConcluida={(r) => {
        qc.invalidateQueries({ queryKey: ["trn"] });
        router.push(r.proxima_id && !r.aprovado ? `/meu-rh/treinamentos/${id}/aula/${r.proxima_id}` : `/meu-rh/treinamentos/${id}`);
      }}
    />
  );
}
