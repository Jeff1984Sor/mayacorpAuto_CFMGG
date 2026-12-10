"use client";

// Oportunidades de um prospect ou cliente (ficha do prospect e aba "Oportunidades" da ficha do cliente).

import { useMutation } from "@tanstack/react-query";
import { Pencil, Plus, RotateCcw, Target, Trophy, XCircle } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { GanharDialog, OportunidadeDialog, PerderDialog, useInvalidarCrm } from "@/components/crm/oportunidade";
import { EmptyState } from "@/components/mayacorp/empty-state";
import { Pill } from "@/components/mayacorp/status-badge";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { type Oportunidade, ROTULO_SITUACAO, TOM_SITUACAO } from "@/lib/crm";
import { data, moeda } from "@/lib/format";

export function ListaOportunidades({ tomadorId, tomadorNome, ops }: { tomadorId: number; tomadorNome: string; ops: Oportunidade[] }) {
  const { pode } = useAuth();
  const invalidar = useInvalidarCrm();
  const [nova, setNova] = useState(false);
  const [editar, setEditar] = useState<Oportunidade | null>(null);
  const [ganhar, setGanhar] = useState<Oportunidade | null>(null);
  const [perder, setPerder] = useState<Oportunidade[] | null>(null);
  const reabrir = useMutation({
    mutationFn: (o: Oportunidade) => api.post(`/crm/oportunidades/${o.id}/reabrir`),
    onSuccess: () => {
      toast.success("Oportunidade reaberta");
      invalidar();
    },
  });
  const podeEditar = pode("crm_oportunidades.editar");
  return (
    <div className="card-surface p-4">
      <div className="mb-3 flex items-center justify-between gap-2">
        <p className="text-sm text-muted-foreground">Um prospect ou cliente pode ter várias oportunidades (ex.: um caso novo).</p>
        {podeEditar && (
          <Button size="sm" onClick={() => setNova(true)}>
            <Plus /> Oportunidade
          </Button>
        )}
      </div>
      {ops.length === 0 ? (
        <EmptyState icone={Target} titulo="Nenhuma oportunidade" descricao="Crie a primeira para acompanhar no funil." className="py-8" />
      ) : (
        <ul className="divide-y rounded-xl border">
          {ops.map((o) => (
            <li key={o.id} className="flex flex-wrap items-center gap-3 px-3 py-3">
              <span className="size-2.5 shrink-0 rounded-full" style={{ background: o.situacao === "aberta" ? (o.etapa_cor ?? "var(--viz-c1)") : o.situacao === "ganha" ? "var(--viz-c3)" : "var(--viz-c8)" }} />
              <button type="button" className="min-w-0 flex-1 text-left" onClick={() => setEditar(o)}>
                <p className="flex flex-wrap items-center gap-1.5 text-sm font-medium">
                  {o.titulo}
                  <Pill tom={TOM_SITUACAO[o.situacao]}>{o.situacao === "aberta" ? `${o.etapa_nome} · ${o.probabilidade}%` : ROTULO_SITUACAO[o.situacao]}</Pill>
                  {o.caso_id && <Pill tom="brand">caso aberto</Pill>}
                </p>
                <p className="truncate text-xs text-muted-foreground">
                  {moeda(o.situacao === "ganha" ? o.valor_fechado : o.valor_estimado)}
                  {o.situacao === "aberta" && ` · ponderado ${moeda(o.ponderado)}`}
                  {o.area_nome && ` · ${o.area_nome}`}
                  {o.responsavel_nome && ` · ${o.responsavel_nome}`}
                  {o.situacao === "aberta" && o.proxima_acao && ` · próxima: ${o.proxima_acao_data ? data(o.proxima_acao_data) + " " : ""}${o.proxima_acao}`}
                  {o.situacao === "perdida" && o.motivo_perda_nome && ` · ${o.motivo_perda_nome}`}
                  {o.fechada_em && ` · fechada em ${data(o.fechada_em)}`}
                </p>
              </button>
              {podeEditar && (
                <div className="flex items-center gap-1">
                  {o.situacao === "aberta" ? (
                    <>
                      <Button size="sm" variant="outline" onClick={() => setGanhar(o)}>
                        <Trophy /> Ganhar
                      </Button>
                      <Button size="sm" variant="ghost" onClick={() => setPerder([o])}>
                        <XCircle /> Perder
                      </Button>
                    </>
                  ) : (
                    <>
                      {o.situacao === "ganha" && !o.caso_id && (
                        <Button size="sm" variant="outline" onClick={() => setGanhar(o)}>
                          Abrir caso
                        </Button>
                      )}
                      <Button size="sm" variant="ghost" onClick={() => reabrir.mutate(o)}>
                        <RotateCcw /> Reabrir
                      </Button>
                    </>
                  )}
                  <Button size="icon-sm" variant="ghost" aria-label="Editar" onClick={() => setEditar(o)}>
                    <Pencil />
                  </Button>
                </div>
              )}
            </li>
          ))}
        </ul>
      )}
      <OportunidadeDialog
        open={nova || !!editar}
        op={editar}
        tomadorId={tomadorId}
        tomadorNome={tomadorNome}
        onClose={() => {
          setNova(false);
          setEditar(null);
        }}
      />
      <GanharDialog op={ganhar} onClose={() => setGanhar(null)} />
      <PerderDialog ops={perder} onClose={() => setPerder(null)} />
    </div>
  );
}
