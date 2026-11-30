"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Banknote, FilePlus2, FileText, Laptop, Loader2, Plus, Wand2 } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { toast } from "sonner";

import { EmptyState } from "@/components/mayacorp/empty-state";
import { Pill } from "@/components/mayacorp/status-badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { type PainelPessoa, ROTULO_STATUS_TERMO, type TermoDetalhe } from "@/lib/equipamentos";
import { dataHora, moeda } from "@/lib/format";
import { cn } from "@/lib/utils";

import { FotoMini, SituacaoTermoPill } from "./comum";
import { EquipamentoDialog } from "./equipamento-dialog";
import { FinanceiroDialog, TermoDialog } from "./termo-dialog";

const TOM = { rascunho: "neutral", enviado: "info", aceito: "success", recusado: "danger" } as const;

/** Os equipamentos de uma pessoa: itens em posse, completar dados, termo de responsabilidade e avisos enviados. */
export function PainelEquipamentosPessoa({ usuarioId }: { usuarioId: number }) {
  const qc = useQueryClient();
  const { pode } = useAuth();
  const podeEditar = pode("equipamentos.editar");
  const [novo, setNovo] = useState(false);
  const [termoId, setTermoId] = useState<number | null>(null);
  const [financeiro, setFinanceiro] = useState(false);
  const q = useQuery({
    queryKey: ["equipamentos", "pessoa", usuarioId],
    queryFn: () => api.get<PainelPessoa>(`/equipamentos/pessoas/${usuarioId}`),
  });
  const invalidar = () => qc.invalidateQueries({ queryKey: ["equipamentos"] });
  const gerar = useMutation({
    mutationFn: () => api.post<TermoDetalhe>(`/equipamentos/pessoas/${usuarioId}/termo`),
    onSuccess: (t) => {
      invalidar();
      setTermoId(t.id);
    },
    onError: (e: Error) => toast.error(e.message),
  });
  const completar = useMutation({
    mutationFn: () => api.post<{ itens: { id: number; nome: string; feito: string[] }[] }>(`/equipamentos/pessoas/${usuarioId}/completar`),
    onSuccess: (r) => {
      if (!r.itens.length) toast.info("Não achei nada novo para completar nos itens desta pessoa.");
      r.itens.forEach((i) => toast.success(`${i.nome}: preenchi ${i.feito.join(", ")}.`));
      invalidar();
    },
  });

  if (q.isPending) return <Skeleton className="h-72 w-full" />;
  if (q.isError || !q.data) return <p className="text-sm text-danger">{q.error?.message ?? "Não consegui carregar."}</p>;
  const p = q.data;

  return (
    <div className="space-y-5">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex flex-wrap items-center gap-3 text-sm">
          <SituacaoTermoPill situacao={p.situacao} texto={p.situacao_texto} />
          <span className="text-muted-foreground">
            <b className="text-foreground num">{p.itens.length}</b> item(ns) · <b className="text-foreground num">{moeda(p.total)}</b>
            {p.sem_foto > 0 && <> · {p.sem_foto} sem foto</>}
          </span>
        </div>
        {podeEditar && (
          <div className="flex flex-wrap gap-2">
            <Button variant="outline" size="sm" onClick={() => setNovo(true)}>
              <Plus /> Novo item
            </Button>
            <Button variant="outline" size="sm" disabled={!p.itens.length || completar.isPending} onClick={() => completar.mutate()}>
              {completar.isPending ? <Loader2 className="animate-spin" /> : <Wand2 />} Completar dados
            </Button>
            <Button variant="outline" size="sm" disabled={!p.itens.length} onClick={() => setFinanceiro(true)}>
              <Banknote /> Avisar o financeiro
            </Button>
            {p.rascunho ? (
              <Button size="sm" onClick={() => setTermoId(p.rascunho!.id)}>
                <FileText /> Abrir rascunho do termo
              </Button>
            ) : (
              <Button size="sm" disabled={!p.itens.length || gerar.isPending} onClick={() => gerar.mutate()}>
                {gerar.isPending ? <Loader2 className="animate-spin" /> : <FilePlus2 />} Gerar termo
              </Button>
            )}
          </div>
        )}
      </div>

      <div className="card-surface overflow-hidden">
        {p.itens.length === 0 ? (
          <EmptyState icone={Laptop} titulo="Nenhum equipamento com esta pessoa" descricao="Cadastre um item e escolha esta pessoa em “Com quem está”." />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[640px] text-sm">
              <thead className="border-b bg-muted/40 text-left text-xs text-muted-foreground">
                <tr>
                  <th className="px-4 py-2.5 font-medium">Equipamento</th>
                  <th className="px-3 py-2.5 font-medium">Marca / modelo</th>
                  <th className="px-3 py-2.5 font-medium">Nº de série</th>
                  <th className="px-3 py-2.5 font-medium">Status</th>
                  <th className="px-3 py-2.5 text-right font-medium">Valor</th>
                </tr>
              </thead>
              <tbody className="divide-y">
                {p.itens.map((e) => (
                  <tr key={e.id} className="transition-colors hover:bg-accent/50">
                    <td className="px-4 py-2.5">
                      <Link href={`/rh/equipamentos/${e.id}`} className="flex items-center gap-3">
                        <FotoMini id={e.fotos[0]?.id} />
                        <span className="min-w-0">
                          <span className="block truncate font-medium hover:underline">{e.nome}</span>
                          <span className="block font-mono text-[11px] text-muted-foreground">{e.numero_item || "sem número"}</span>
                        </span>
                      </Link>
                    </td>
                    <td className="px-3 py-2.5">{[e.marca_nome, e.modelo].filter(Boolean).join(" ") || "—"}</td>
                    <td className="px-3 py-2.5 font-mono text-xs">{e.numero_serie || "—"}</td>
                    <td className="px-3 py-2.5">{e.status_nome ? <Pill tom="neutral">{e.status_nome}</Pill> : "—"}</td>
                    <td className="px-3 py-2.5 text-right font-mono">{e.valor_pago ? moeda(e.valor_pago) : "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <div className="card-surface p-4">
          <h3 className="mb-3 text-sm font-semibold">Termos</h3>
          {p.termos.length === 0 ? (
            <p className="text-sm text-muted-foreground">Nenhum termo enviado ainda.</p>
          ) : (
            <ul className="divide-y text-sm">
              {p.termos.map((t) => (
                <li key={t.id}>
                  <button type="button" onClick={() => setTermoId(t.id)} className="flex w-full items-center justify-between gap-2 py-2 text-left hover:text-navy dark:hover:text-brand">
                    <span>
                      Termo nº {t.id} · {t.qtd_itens} item(ns)
                      <span className="block text-xs text-muted-foreground">
                        {t.respondido_em ? `Respondido em ${dataHora(t.respondido_em)}` : t.enviado_em ? `Enviado em ${dataHora(t.enviado_em)}` : ""}
                      </span>
                    </span>
                    <Pill tom={TOM[t.status]}>{ROTULO_STATUS_TERMO[t.status]}</Pill>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
        <div className="card-surface p-4">
          <h3 className="mb-3 text-sm font-semibold">E-mails enviados</h3>
          {p.envios.length === 0 ? (
            <p className="text-sm text-muted-foreground">Nada enviado ainda.</p>
          ) : (
            <ul className="divide-y text-sm">
              {p.envios.map((e) => (
                <li key={e.id} className="py-2">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-medium">{e.tipo === "termo" ? "Termo à pessoa" : "Aviso ao financeiro"}</span>
                    <Pill tom={e.sucesso ? "success" : "danger"}>{e.sucesso ? "Enviado" : "Falhou"}</Pill>
                  </div>
                  <p className={cn("text-xs text-muted-foreground", !e.sucesso && "text-danger")}>
                    {dataHora(e.enviado_em)} · para {e.para}
                    {e.enviado_por_nome ? ` · por ${e.enviado_por_nome}` : ""}
                    {e.erro ? ` · ${e.erro}` : ""}
                  </p>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>

      <EquipamentoDialog open={novo} onOpenChange={setNovo} equipamento={null} usuarioId={usuarioId} />
      <TermoDialog termoId={termoId} onClose={() => setTermoId(null)} />
      <FinanceiroDialog usuarioId={usuarioId} open={financeiro} onOpenChange={setFinanceiro} />
    </div>
  );
}
