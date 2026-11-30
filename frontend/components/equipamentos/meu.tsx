"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, Check, FileSignature, FileText, Laptop, Loader2 } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { Pill } from "@/components/mayacorp/status-badge";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Skeleton } from "@/components/ui/skeleton";
import { Textarea } from "@/components/ui/textarea";
import { abrirArquivo, api } from "@/lib/api";
import { type MeusEquipamentosOut, ROTULO_STATUS_TERMO } from "@/lib/equipamentos";
import { dataHora } from "@/lib/format";

import { FotoMini, SituacaoTermoPill } from "./comum";

const BASE = "/rh/eu/equipamentos";
const TOM = { rascunho: "neutral", enviado: "info", aceito: "success", recusado: "danger" } as const;

/** Seção "Meus equipamentos" do portal Meu RH: o que está comigo e o termo para aceitar (ou dizer que não confere). */
export function MeusEquipamentos() {
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["equipamentos", "meus"], queryFn: () => api.get<MeusEquipamentosOut>(BASE) });
  const [concordo, setConcordo] = useState(false);
  const [contestar, setContestar] = useState(false);
  const [obs, setObs] = useState("");
  const responder = useMutation({
    mutationFn: ({ acao, id }: { acao: "aceitar" | "recusar"; id: number }) =>
      api.post(`${BASE}/termos/${id}/${acao}`, { observacao: acao === "recusar" ? obs : null }),
    onSuccess: (_r, v) => {
      toast.success(v.acao === "aceitar" ? "Aceite registrado. Obrigado!" : "Recebido. O responsável foi avisado e vai corrigir a lista.");
      setContestar(false);
      setObs("");
      qc.invalidateQueries({ queryKey: ["equipamentos"] });
    },
    onError: (e: Error) => toast.error(e.message),
  });

  if (q.isPending) return <Skeleton className="h-40 w-full" />;
  if (!q.data) return null;
  const d = q.data;
  const t = d.pendente;

  return (
    <section className="card-surface space-y-4 p-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="flex items-center gap-2 text-base font-semibold">
          <Laptop className="size-4 text-navy dark:text-brand" /> Meus equipamentos
        </h2>
        {d.itens.length > 0 && <SituacaoTermoPill situacao={d.situacao} texto={d.situacao_texto} />}
      </div>

      {d.itens.length === 0 ? (
        <p className="text-sm text-muted-foreground">Nenhum equipamento do escritório está registrado com você.</p>
      ) : (
        <ul className="grid gap-2 sm:grid-cols-2">
          {d.itens.map((i) => (
            <li key={i.id} className="flex items-center gap-3 rounded-xl border p-2.5">
              <FotoMini id={i.fotos[0]} base={BASE} className="size-12" />
              <div className="min-w-0 text-sm">
                <p className="truncate font-medium">{i.nome}</p>
                <p className="truncate text-xs text-muted-foreground">
                  {[i.numero_item, i.marca, i.modelo].filter(Boolean).join(" · ") || "—"}
                  {i.numero_serie ? ` · série ${i.numero_serie}` : ""}
                </p>
              </div>
            </li>
          ))}
        </ul>
      )}

      {t && (
        <div className="space-y-3 rounded-xl border border-info/30 bg-info/5 p-4">
          <h3 className="flex items-center gap-2 text-sm font-semibold">
            <FileSignature className="size-4" /> Termo de uso nº {t.id}: aguardando o seu aceite
          </h3>
          <p className="text-sm text-muted-foreground">
            Confira se os {t.qtd_itens} item(ns) do termo estão mesmo com você e leia o texto. O aceite fica registrado com data, hora e IP.
          </p>
          <details className="rounded-lg border bg-card p-3 text-sm">
            <summary className="cursor-pointer font-medium">Ler o termo</summary>
            <ul className="mt-2 list-disc pl-5 text-muted-foreground">
              {t.itens.map((i) => (
                <li key={i.id}>
                  {i.nome}
                  {i.numero ? ` (${i.numero})` : ""}
                  {i.serie ? `, série ${i.serie}` : ""}
                </li>
              ))}
            </ul>
            <p className="mt-3 whitespace-pre-line text-muted-foreground">{t.texto}</p>
          </details>
          {!contestar ? (
            <>
              <label className="flex items-start gap-2 text-sm">
                <Checkbox checked={concordo} onCheckedChange={(v) => setConcordo(!!v)} className="mt-0.5" />
                <span>
                  Li o termo, conferi a lista e <b>confirmo que estes equipamentos estão comigo</b>, sob a minha guarda.
                </span>
              </label>
              <div className="flex flex-wrap gap-2">
                <Button disabled={!concordo || responder.isPending} onClick={() => responder.mutate({ acao: "aceitar", id: t.id })}>
                  {responder.isPending ? <Loader2 className="animate-spin" /> : <Check />} Dar o aceite
                </Button>
                <Button variant="outline" onClick={() => setContestar(true)}>
                  <AlertTriangle /> Não confere
                </Button>
                <Button variant="ghost" onClick={() => abrirArquivo(`${BASE}/termos/${t.id}/pdf`)}>
                  <FileText /> PDF
                </Button>
              </div>
            </>
          ) : (
            <div className="space-y-2">
              <Textarea
                value={obs}
                onChange={(e) => setObs(e.target.value)}
                rows={3}
                placeholder="Ex.: não estou com o monitor de 27 polegadas; falta o teclado."
                aria-label="O que não confere"
              />
              <div className="flex gap-2">
                <Button
                  variant="destructive"
                  className="bg-danger! text-white!"
                  disabled={!obs.trim() || responder.isPending}
                  onClick={() => responder.mutate({ acao: "recusar", id: t.id })}
                >
                  Avisar que não confere
                </Button>
                <Button variant="ghost" onClick={() => setContestar(false)}>
                  Voltar
                </Button>
              </div>
            </div>
          )}
        </div>
      )}

      {d.termos.filter((x) => x.id !== t?.id).length > 0 && (
        <div>
          <h3 className="mb-2 text-xs font-medium tracking-wide text-muted-foreground uppercase">Termos anteriores</h3>
          <ul className="divide-y text-sm">
            {d.termos
              .filter((x) => x.id !== t?.id)
              .map((x) => (
                <li key={x.id} className="flex items-center justify-between gap-2 py-2">
                  <span>
                    Termo nº {x.id} · {x.qtd_itens} item(ns)
                    <span className="block text-xs text-muted-foreground">{x.respondido_em ? dataHora(x.respondido_em) : dataHora(x.enviado_em)}</span>
                  </span>
                  <span className="flex items-center gap-2">
                    <Pill tom={TOM[x.status]}>{ROTULO_STATUS_TERMO[x.status]}</Pill>
                    <Button variant="ghost" size="icon-sm" aria-label={`PDF do termo ${x.id}`} onClick={() => abrirArquivo(`${BASE}/termos/${x.id}/pdf`)}>
                      <FileText />
                    </Button>
                  </span>
                </li>
              ))}
          </ul>
        </div>
      )}
    </section>
  );
}
