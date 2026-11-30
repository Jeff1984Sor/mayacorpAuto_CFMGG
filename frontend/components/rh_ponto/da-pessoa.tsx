"use client";

import { useQuery } from "@tanstack/react-query";
import { FileDown, Loader2 } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { toast } from "sonner";

import { TableCard } from "@/components/mayacorp/data-table";
import { StatusBadge } from "@/components/mayacorp/status-badge";
import { Button } from "@/components/ui/button";
import { api, baixar } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { data as fmtData } from "@/lib/format";
import { type AvaliacaoResumo, type EspelhoOut, type FeedbackOut, type MetaOut, PESO_META, TOM_AVALIACAO, type VinculoOut } from "@/lib/rh_ponto";

import { AvaliacaoDialog } from "./avaliacao";
import { EspelhoTabela, FechadoPill, MesNav, TotaisMes } from "./comum";

function Carregando() {
  return (
    <div className="grid place-items-center py-10">
      <Loader2 className="size-5 animate-spin text-muted-foreground" />
    </div>
  );
}

/** Aba "Ponto" da ficha do colaborador: escala, banco de horas e o espelho do mês. */
export function PontoDaPessoa({ usuarioId }: { usuarioId: number }) {
  const { pode } = useAuth();
  const hoje = new Date();
  const [mes, setMes] = useState({ ano: hoje.getFullYear(), mes: hoje.getMonth() + 1 });
  const pode_ver = pode("rh_ponto.ver");
  const esp = useQuery({
    queryKey: ["rh-ponto", "espelho", usuarioId, mes],
    queryFn: () => api.get<EspelhoOut>("/rh/ponto/espelho", { usuario_id: usuarioId, ...mes }),
    enabled: pode_ver,
  });
  const vinc = useQuery({
    queryKey: ["rh-ponto", "vinculos", usuarioId],
    queryFn: () => api.get<VinculoOut[]>("/rh/ponto/vinculos", { usuario_id: usuarioId }),
    enabled: pode_ver,
  });
  if (!pode_ver) return <p className="p-4 text-sm text-muted-foreground">Seu perfil não libera o ponto.</p>;
  const atual = vinc.data?.find((v) => v.vigente);
  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <MesNav ano={mes.ano} mes={mes.mes} onChange={setMes} />
          {esp.data && <FechadoPill fechado={esp.data.fechado} />}
        </div>
        <div className="flex items-center gap-2 text-sm text-muted-foreground">
          Escala: <strong className="text-foreground">{atual ? `${atual.escala} (desde ${fmtData(atual.vigente_desde)})` : "sem escala"}</strong>
          <Button
            variant="outline"
            size="sm"
            onClick={() => baixar("/rh/ponto/espelho/pdf", { query: { usuario_id: usuarioId, ...mes } }, "espelho.pdf").catch(() => toast.error("Não foi possível gerar o PDF."))}
          >
            <FileDown /> PDF
          </Button>
          <Button variant="outline" size="sm" render={<Link href={`/rh/ponto?usuario=${usuarioId}`} />}>
            Abrir no Ponto
          </Button>
        </div>
      </div>
      {esp.data ? (
        <>
          <TotaisMes r={esp.data} banco={esp.data.banco_min} />
          <TableCard>
            <EspelhoTabela r={esp.data} />
          </TableCard>
        </>
      ) : (
        <Carregando />
      )}
    </div>
  );
}

/** Aba "Desempenho" da ficha do colaborador: avaliações, metas e feedbacks recebidos. */
export function DesempenhoDaPessoa({ usuarioId }: { usuarioId: number }) {
  const { pode } = useAuth();
  const [aberta, setAberta] = useState<number | null>(null);
  const q = useQuery({
    queryKey: ["rh-desempenho", "pessoa", usuarioId],
    queryFn: () => api.get<{ avaliacoes: AvaliacaoResumo[]; metas: MetaOut[]; feedbacks: FeedbackOut[] }>(`/rh/desempenho/pessoa/${usuarioId}`),
    enabled: pode("rh_desempenho.ver"),
  });
  if (!pode("rh_desempenho.ver")) return <p className="p-4 text-sm text-muted-foreground">Seu perfil não libera o desempenho.</p>;
  const d = q.data;
  if (!d) return <Carregando />;
  return (
    <div className="grid gap-3 lg:grid-cols-2">
      <TableCard className="lg:col-span-2">
        <div className="border-b px-4 py-2.5 text-sm font-semibold">Avaliações</div>
        {d.avaliacoes.length === 0 ? (
          <p className="p-4 text-sm text-muted-foreground">Nenhuma avaliação ainda.</p>
        ) : (
          <div className="divide-y">
            {d.avaliacoes.map((a) => (
              <button key={a.id} type="button" onClick={() => setAberta(a.id)} className="flex w-full items-center justify-between gap-2 px-4 py-2 text-left text-sm hover:bg-accent/50">
                <span>
                  Ciclo {a.ciclo} · avaliador {a.avaliador ?? "RH"}
                </span>
                <span className="flex items-center gap-2">
                  <StatusBadge label={a.status_rotulo} tom={TOM_AVALIACAO[a.status]} />
                  <strong className="w-10 text-right">{a.nota_final != null ? Number(a.nota_final).toFixed(2) : "—"}</strong>
                </span>
              </button>
            ))}
          </div>
        )}
      </TableCard>
      <TableCard>
        <div className="border-b px-4 py-2.5 text-sm font-semibold">Metas</div>
        {d.metas.length === 0 ? (
          <p className="p-4 text-sm text-muted-foreground">Sem metas.</p>
        ) : (
          <div className="divide-y">
            {d.metas.map((m) => (
              <div key={m.id} className="px-4 py-2 text-sm">
                <p className="font-medium">{m.titulo}</p>
                <p className="text-xs text-muted-foreground">
                  {PESO_META[m.peso]} · {m.progresso}% · {m.status === "concluida" ? "Concluída" : m.status === "cancelada" ? "Cancelada" : "Em andamento"}
                  {m.prazo && ` · até ${fmtData(m.prazo)}`}
                </p>
              </div>
            ))}
          </div>
        )}
      </TableCard>
      <TableCard>
        <div className="border-b px-4 py-2.5 text-sm font-semibold">Feedbacks recebidos</div>
        {d.feedbacks.length === 0 ? (
          <p className="p-4 text-sm text-muted-foreground">Nenhum feedback.</p>
        ) : (
          <div className="divide-y">
            {d.feedbacks.map((f) => (
              <div key={f.id} className="px-4 py-2 text-sm">
                <p className="text-xs text-muted-foreground">
                  {fmtData(f.data)} · {f.de} · {f.tipo === "reconhecimento" ? "Reconhecimento" : "Construtivo"}
                  {!f.visivel && " · privado"}
                </p>
                <p className="whitespace-pre-wrap">{f.texto}</p>
              </div>
            ))}
          </div>
        )}
      </TableCard>
      <AvaliacaoDialog id={aberta} modo="ver" base="/rh/desempenho" onOpenChange={(o) => !o && setAberta(null)} />
    </div>
  );
}
