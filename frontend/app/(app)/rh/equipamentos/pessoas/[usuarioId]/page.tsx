"use client";

import { useQuery } from "@tanstack/react-query";
import { UserRound } from "lucide-react";
import { useParams } from "next/navigation";

import { PainelEquipamentosPessoa } from "@/components/equipamentos/painel-pessoa";
import { PageHeader } from "@/components/mayacorp/page-header";
import { api } from "@/lib/api";
import type { PainelPessoa } from "@/lib/equipamentos";

export default function EquipamentosDaPessoaPage() {
  const { usuarioId } = useParams<{ usuarioId: string }>();
  const uid = Number(usuarioId);
  // mesma chave do painel: a consulta é uma só
  const q = useQuery({
    queryKey: ["equipamentos", "pessoa", uid],
    queryFn: () => api.get<PainelPessoa>(`/equipamentos/pessoas/${uid}`),
  });
  const p = q.data?.pessoa;
  return (
    <div>
      <PageHeader
        titulo={p?.nome ?? "Equipamentos da pessoa"}
        descricao={p ? [p.cargo, p.email, !p.ativo && "inativo"].filter(Boolean).join(" · ") : undefined}
        icone={UserRound}
        migalhas={[
          { label: "RH", href: "/rh" },
          { label: "Equipamentos", href: "/rh/equipamentos" },
          { label: "Por pessoa", href: "/rh/equipamentos/pessoas" },
          { label: p?.nome ?? "…" },
        ]}
      />
      <PainelEquipamentosPessoa usuarioId={uid} />
    </div>
  );
}
