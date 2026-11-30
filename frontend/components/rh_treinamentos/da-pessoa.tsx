"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { GraduationCap } from "lucide-react";
import Link from "next/link";

import { TableCard, TableSkeleton } from "@/components/mayacorp/data-table";
import { EmptyState } from "@/components/mayacorp/empty-state";
import { useAuth } from "@/lib/auth";
import { api } from "@/lib/api";
import type { MatriculaOut } from "@/lib/rh_treinamentos";

import { BotaoCertificado } from "./comum";
import { TabelaMatriculas } from "./matriculas";

/** Aba Treinamentos da ficha do colaborador: cursos da pessoa, andamento e certificados. */
export function TreinamentosDaPessoa({ usuarioId }: { usuarioId: number }) {
  const { pode } = useAuth();
  const qc = useQueryClient();
  const q = useQuery({
    queryKey: ["trn", "pessoa", usuarioId],
    queryFn: () => api.get<MatriculaOut[]>(`/rh/treinamentos/pessoa/${usuarioId}`),
    enabled: pode("rh_treinamentos.ver"),
  });
  if (!pode("rh_treinamentos.ver")) return <p className="text-sm text-muted-foreground">Seu perfil não vê os treinamentos.</p>;
  if (q.isLoading) return <TableSkeleton />;
  const linhas = q.data ?? [];
  const certificados = linhas.filter((m) => m.certificado_id);
  return (
    <div className="space-y-4">
      <TableCard>
        {linhas.length === 0 ? (
          <EmptyState
            icone={GraduationCap}
            titulo="Nenhum treinamento"
            descricao="Matricule esta pessoa num curso em RH › Treinamentos."
            acao={<Link href="/rh/treinamentos" className="text-sm font-medium text-brand hover:underline">Ir para Treinamentos</Link>}
          />
        ) : (
          <TabelaMatriculas linhas={linhas} podeEditar={pode("rh_treinamentos.editar")} mostrarCurso onMudou={() => qc.invalidateQueries({ queryKey: ["trn"] })} />
        )}
      </TableCard>
      {certificados.length > 0 && (
        <div className="flex flex-wrap gap-2">
          {certificados.map((m) => (
            <BotaoCertificado key={m.id} caminho={`/rh/treinamentos/certificados/${m.certificado_id}/pdf`} rotulo={`Certificado · ${m.curso_titulo}`} />
          ))}
        </div>
      )}
    </div>
  );
}
