"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { FileDown, Loader2 } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { Field } from "@/components/mayacorp/form";
import { StatusBadge } from "@/components/mayacorp/status-badge";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { api, baixar } from "@/lib/api";
import { data as fmtData } from "@/lib/format";
import { type AvaliacaoOut, TOM_AVALIACAO } from "@/lib/rh_ponto";
import { cn } from "@/lib/utils";

export type ModoAvaliacao = "auto" | "gestor" | "ver";

function Notas({ valor, onChange, desabilitado, rotulo }: { valor: number | null; onChange: (n: number) => void; desabilitado?: boolean; rotulo: string }) {
  return (
    <div className="flex gap-1" role="radiogroup" aria-label={rotulo}>
      {[1, 2, 3, 4, 5].map((n) => (
        <button
          key={n}
          type="button"
          role="radio"
          aria-checked={valor === n}
          disabled={desabilitado}
          onClick={() => onChange(n)}
          className={cn(
            "grid size-8 place-items-center rounded-lg border text-sm font-semibold transition",
            valor === n ? "border-brand bg-brand text-white" : "bg-card hover:bg-muted",
            desabilitado && "cursor-default opacity-70 hover:bg-card",
          )}
        >
          {n}
        </button>
      ))}
    </div>
  );
}

/**
 * Avaliação de desempenho em modal. `base` é "/rh/eu/desempenho" (Meu RH: avaliado ou gestor) ou "/rh/desempenho" (RH).
 * modo "auto" = autoavaliação, "gestor" = notas do avaliador, "ver" = só leitura.
 */
export function AvaliacaoDialog({
  id,
  modo,
  base,
  onOpenChange,
}: {
  id: number | null;
  modo: ModoAvaliacao;
  base: "/rh/eu/desempenho" | "/rh/desempenho";
  onOpenChange: (o: boolean) => void;
}) {
  const qc = useQueryClient();
  const q = useQuery({
    queryKey: ["rh-desempenho", "avaliacao", base, id],
    queryFn: () => api.get<AvaliacaoOut>(`${base}/avaliacoes/${id}`),
    enabled: !!id,
  });
  const av = q.data;
  const [ed, setEd] = useState<{ id: number | null; notas: Record<number, { nota: number | null; comentario: string }>; textos: Record<string, string>; metas: Record<number, string> }>({
    id: null,
    notas: {},
    textos: {},
    metas: {},
  });
  // carrega o rascunho quando a avaliação chega (uma vez por avaliação)
  if (av && ed.id !== av.id) {
    const auto = modo === "auto";
    setEd({
      id: av.id,
      notas: Object.fromEntries(
        av.notas.map((n) => [n.id, { nota: auto ? n.nota_auto : n.nota_gestor, comentario: (auto ? n.comentario_auto : n.comentario_gestor) ?? "" }]),
      ),
      textos: {
        comentario: av.comentario_avaliado ?? "",
        comentario_gestor: av.comentario_gestor ?? "",
        pontos_fortes: av.pontos_fortes ?? "",
        pontos_melhoria: av.pontos_melhoria ?? "",
        plano_desenvolvimento: av.plano_desenvolvimento ?? "",
      },
      metas: Object.fromEntries(av.metas.map((m) => [m.id, m.avaliacao_gestor ?? ""])),
    });
  }
  const editavel = !!av && !av.travada && av.ciclo_status === "aberto" && (modo === "gestor" || (modo === "auto" && av.status === "pendente_auto"));

  const salvar = useMutation({
    mutationFn: (final: boolean) => {
      const notas = Object.entries(ed.notas).map(([nid, v]) => ({ id: Number(nid), nota: v.nota, comentario: v.comentario || null }));
      if (modo === "auto") return api.put<AvaliacaoOut>(`${base}/avaliacoes/${id}/auto`, { notas, comentario: ed.textos.comentario, enviar: final });
      return api.put<AvaliacaoOut>(`${base}/avaliacoes/${id}/gestor`, {
        notas,
        comentario_gestor: ed.textos.comentario_gestor,
        pontos_fortes: ed.textos.pontos_fortes,
        pontos_melhoria: ed.textos.pontos_melhoria,
        plano_desenvolvimento: ed.textos.plano_desenvolvimento,
        metas: Object.entries(ed.metas).map(([mid, t]) => ({ id: Number(mid), avaliacao_gestor: t })),
        concluir: final,
      });
    },
    onSuccess: (_r, final) => {
      toast.success(final ? (modo === "auto" ? "Autoavaliação enviada ao avaliador" : "Avaliação concluída") : "Rascunho salvo");
      qc.invalidateQueries({ queryKey: ["rh-desempenho"] });
      if (final) onOpenChange(false);
    },
  });

  const setNota = (nid: number, campo: "nota" | "comentario", v: number | string) =>
    setEd((o) => ({ ...o, notas: { ...o.notas, [nid]: { ...o.notas[nid], [campo]: v } } }));
  const setTexto = (k: string, v: string) => setEd((o) => ({ ...o, textos: { ...o.textos, [k]: v } }));
  const verGestor = modo !== "auto" || av?.status === "concluida";

  return (
    <Dialog open={!!id} onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[92dvh] gap-0 overflow-hidden p-0 sm:max-w-3xl">
        <DialogHeader className="border-b p-5">
          <DialogTitle className="text-lg">
            {modo === "auto" ? "Minha autoavaliação" : `Avaliação de ${av?.avaliado ?? "…"}`}
            {av && <span className="ml-2 text-sm font-normal text-muted-foreground">ciclo {av.ciclo}</span>}
          </DialogTitle>
          {av && (
            <DialogDescription className="flex flex-wrap items-center gap-2">
              <StatusBadge label={av.status_rotulo} tom={TOM_AVALIACAO[av.status]} />
              <span>
                Autoavaliação até {fmtData(av.prazo_auto)} · avaliador até {fmtData(av.prazo_gestor)} · avaliador: {av.avaliador ?? "RH"}
              </span>
              {av.nota_final != null && <strong className="text-foreground">Nota final {Number(av.nota_final).toFixed(2)}</strong>}
            </DialogDescription>
          )}
        </DialogHeader>
        <div className="max-h-[68dvh] overflow-y-auto p-5">
          {!av ? (
            <div className="grid place-items-center py-10">
              <Loader2 className="size-5 animate-spin text-muted-foreground" />
            </div>
          ) : (
            <div className="flex flex-col gap-5">
              <p className="text-xs text-muted-foreground">
                Escala: {Object.entries(av.escala).map(([n, r]) => `${n} ${r}`).join(" · ")}
              </p>
              {av.notas.map((n) => (
                <div key={n.id} className="rounded-xl border p-3">
                  <div className="mb-2 flex flex-wrap items-start justify-between gap-2">
                    <div>
                      <p className="font-medium">{n.competencia}</p>
                      {n.descricao && <p className="text-xs text-muted-foreground">{n.descricao}</p>}
                    </div>
                    {modo !== "auto" && (
                      <span className="text-xs text-muted-foreground">
                        Autoavaliação: <strong className="text-foreground">{n.nota_auto ?? "—"}</strong>
                        {n.comentario_auto && <> · “{n.comentario_auto}”</>}
                      </span>
                    )}
                  </div>
                  {modo === "ver" ? (
                    <p className="text-sm">
                      Nota do avaliador: <strong>{n.nota_gestor ?? "—"}</strong>
                      {n.comentario_gestor && <span className="text-muted-foreground"> · {n.comentario_gestor}</span>}
                    </p>
                  ) : (
                    <div className="flex flex-col gap-2 sm:flex-row sm:items-center">
                      <Notas rotulo={n.competencia} valor={ed.notas[n.id]?.nota ?? null} desabilitado={!editavel} onChange={(v) => setNota(n.id, "nota", v)} />
                      <Input
                        aria-label={`Comentário sobre ${n.competencia}`}
                        placeholder="Comentário (opcional)"
                        value={ed.notas[n.id]?.comentario ?? ""}
                        disabled={!editavel}
                        maxLength={300}
                        onChange={(e) => setNota(n.id, "comentario", e.target.value)}
                      />
                    </div>
                  )}
                  {modo === "auto" && verGestor && n.nota_gestor != null && (
                    <p className="mt-2 text-xs text-muted-foreground">
                      Avaliador: <strong className="text-foreground">{n.nota_gestor}</strong>
                      {n.comentario_gestor && <> · {n.comentario_gestor}</>}
                    </p>
                  )}
                </div>
              ))}
              {modo === "auto" ? (
                <Field label="Comentário geral">
                  <Textarea rows={3} value={ed.textos.comentario ?? ""} disabled={!editavel} onChange={(e) => setTexto("comentario", e.target.value)} />
                </Field>
              ) : (
                av.comentario_avaliado && (
                  <div className="rounded-xl bg-muted/50 p-3 text-sm">
                    <p className="mb-1 text-xs font-medium text-muted-foreground">Comentário do avaliado</p>
                    {av.comentario_avaliado}
                  </div>
                )
              )}
              {verGestor &&
                (
                  [
                    ["pontos_fortes", "Pontos fortes"],
                    ["pontos_melhoria", "Pontos de melhoria"],
                    ["plano_desenvolvimento", "Plano de desenvolvimento"],
                    ["comentario_gestor", "Comentário do avaliador"],
                  ] as const
                ).map(([k, rot]) =>
                  modo === "gestor" ? (
                    <Field key={k} label={rot}>
                      <Textarea rows={2} value={ed.textos[k] ?? ""} disabled={!editavel} onChange={(e) => setTexto(k, e.target.value)} />
                    </Field>
                  ) : av[k] ? (
                    <div key={k} className="text-sm">
                      <p className="text-xs font-medium text-muted-foreground">{rot}</p>
                      <p className="whitespace-pre-wrap">{av[k]}</p>
                    </div>
                  ) : null,
                )}
              {av.metas.length > 0 && (
                <div className="flex flex-col gap-2">
                  <p className="text-sm font-medium">Metas do ciclo</p>
                  {av.metas.map((m) => (
                    <div key={m.id} className="rounded-xl border p-3 text-sm">
                      <p className="font-medium">
                        {m.titulo} <span className="text-xs font-normal text-muted-foreground">· {m.progresso}%</span>
                      </p>
                      {modo === "gestor" ? (
                        <Input
                          className="mt-2"
                          aria-label={`Avaliação da meta ${m.titulo}`}
                          placeholder="Avaliação do gestor sobre a meta"
                          value={ed.metas[m.id] ?? ""}
                          disabled={!editavel}
                          onChange={(e) => setEd((o) => ({ ...o, metas: { ...o.metas, [m.id]: e.target.value } }))}
                        />
                      ) : (
                        m.avaliacao_gestor && <p className="mt-1 text-muted-foreground">{m.avaliacao_gestor}</p>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>
        <DialogFooter className="m-0 items-center rounded-none p-4">
          {av && (av.status === "concluida" || modo !== "auto") && (
            <Button
              variant="ghost"
              className="mr-auto"
              onClick={() => baixar(`${base}/avaliacoes/${av.id}/pdf`, {}, "avaliacao.pdf").catch(() => toast.error("Não foi possível gerar o PDF."))}
            >
              <FileDown /> PDF
            </Button>
          )}
          <Button variant="outline" onClick={() => onOpenChange(false)}>
            Fechar
          </Button>
          {editavel && (
            <>
              <Button variant="outline" disabled={salvar.isPending} onClick={() => salvar.mutate(false)}>
                Salvar rascunho
              </Button>
              <Button disabled={salvar.isPending} onClick={() => salvar.mutate(true)}>
                {salvar.isPending && <Loader2 className="animate-spin" />}
                {modo === "auto" ? "Enviar ao avaliador" : "Concluir avaliação"}
              </Button>
            </>
          )}
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
