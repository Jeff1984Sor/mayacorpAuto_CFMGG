"use client";

import { useQuery } from "@tanstack/react-query";
import { BookOpen } from "lucide-react";
import { useParams } from "next/navigation";

import { EmptyState } from "@/components/mayacorp/empty-state";
import { PlayerAula } from "@/components/rh_treinamentos/player";
import { Skeleton } from "@/components/ui/skeleton";
import { api } from "@/lib/api";
import type { AulaPlayer } from "@/lib/rh_treinamentos";

/** Prévia da aula para o RH: mostra como a equipe vê, sem gravar nada. */
export default function PreviaAulaPage() {
  const { id, aulaId } = useParams<{ id: string; aulaId: string }>();
  const q = useQuery({
    queryKey: ["trn", "previa", id, aulaId],
    queryFn: () => api.get<AulaPlayer>(`/rh/treinamentos/cursos/${id}/previa/aulas/${aulaId}`),
  });
  if (q.isLoading) return <Skeleton className="mx-auto h-96 max-w-3xl" />;
  if (!q.data) return <EmptyState icone={BookOpen} titulo="Aula não encontrada" />;
  return (
    <PlayerAula
      aula={q.data}
      base="/rh/treinamentos"
      linkAula={(a) => `/rh/treinamentos/${id}/previa/${a}`}
      linkCurso={`/rh/treinamentos/${id}`}
    />
  );
}
