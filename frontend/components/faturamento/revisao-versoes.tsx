"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { GitCompare, History, RotateCcw } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { ConfirmDialog } from "@/components/mayacorp/confirm-dialog";
import { Pill } from "@/components/mayacorp/status-badge";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogTitle } from "@/components/ui/dialog";
import { Skeleton } from "@/components/ui/skeleton";
import { api, ApiError } from "@/lib/api";
import { data, dataHora, moeda, numero, relativo } from "@/lib/format";
import { cn } from "@/lib/utils";

/** Espelha `routes_revisao_versoes.py`. */
export type VersaoTipo = "original" | "edicao" | "restaurada" | "aprovada";
export type VersaoResumo = {
  numero: number;
  tipo: VersaoTipo;
  rotulo: string;
  criado_em: string;
  atualizado_em: string;
  usuario_nome: string | null;
  resumo: string[];
  total: string;
  qtd_itens: number;
  fatura_id: number | null;
  fatura_codigo: string | null;
  reconstruida: boolean;
  atual: boolean;
};
export type Mudanca = "novo" | "alterado" | "excluido" | "reincluido" | "removido" | null;
export type VersaoItem = {
  id: number | null;
  chave: string;
  tipo: string;
  data: string | null;
  descricao: string | null;
  profissional: string | null;
  caso_id: number | null;
  caso_numero: number | null;
  caso_titulo: string | null;
  parcela: string | null;
  quantidade: string | null;
  valor_unitario: string | null;
  valor: string;
  valor_original: string | null;
  excluido: boolean;
  manual: boolean;
  detalhe: string | null;
  mudanca: Mudanca;
  campos: string[];
  anterior: Record<string, string | number | boolean | null>;
};
export type VersaoOut = VersaoResumo & {
  observacao: string | null;
  observacao_anterior: string | null;
  comparada_com: number | null;
  itens: VersaoItem[];
  pode_restaurar: boolean;
};

const TOM_TIPO: Record<VersaoTipo, "neutral" | "info" | "warning" | "success"> = {
  original: "info",
  edicao: "neutral",
  restaurada: "warning",
  aprovada: "success",
};
const MUDANCA: Record<Exclude<Mudanca, null>, { l: string; tom: "success" | "warning" | "danger" | "info" | "neutral"; linha: string }> = {
  novo: { l: "Novo", tom: "success", linha: "bg-success/6" },
  alterado: { l: "Alterado", tom: "warning", linha: "bg-warning/6" },
  excluido: { l: "Excluído", tom: "danger", linha: "bg-danger/5" },
  reincluido: { l: "Reincluído", tom: "info", linha: "bg-info/6" },
  removido: { l: "Retirado", tom: "neutral", linha: "opacity-60" },
};
const NOME_CAMPO: Record<string, string> = {
  data: "data",
  descricao: "descrição",
  profissional: "profissional",
  quantidade: "horas",
  valor_unitario: "valor/hora",
  valor: "valor",
  caso_id: "caso",
};

function antes(campo: string, v: string | number | boolean | null | undefined) {
  if (v == null || v === "") return "—";
  if (campo === "valor" || campo === "valor_unitario") return moeda(String(v));
  if (campo === "data") return data(String(v));
  if (campo === "quantidade") return `${numero(String(v))} h`;
  return String(v);
}

/** Botão "Histórico de versões" + janela com a lista, os lançamentos de cada versão e "Restaurar esta versão". */
export function HistoricoVersoes({
  rid,
  podeRestaurar,
  abertoInicial = false,
  onRestaurada,
}: {
  rid: number;
  podeRestaurar: boolean;
  abertoInicial?: boolean;
  onRestaurada?: () => void;
}) {
  const [aberto, setAberto] = useState(abertoInicial);
  return (
    <>
      <Button size="sm" variant="outline" onClick={() => setAberto(true)}>
        <History /> Histórico de versões
      </Button>
      <Dialog open={aberto} onOpenChange={setAberto}>
        <DialogContent className="flex max-h-[90vh] flex-col gap-0 p-0 sm:max-w-6xl">
          {aberto && <Janela rid={rid} podeRestaurar={podeRestaurar} onRestaurada={onRestaurada} />}
        </DialogContent>
      </Dialog>
    </>
  );
}

function Janela({ rid, podeRestaurar, onRestaurada }: { rid: number; podeRestaurar: boolean; onRestaurada?: () => void }) {
  const qc = useQueryClient();
  const lista = useQuery({
    queryKey: ["fat", "revisao", rid, "versoes"],
    queryFn: () => api.get<VersaoResumo[]>(`/faturamento/revisoes/${rid}/versoes`),
    refetchOnMount: "always",
  });
  const [sel, setSel] = useState<number | null>(null);
  const [comparar, setComparar] = useState<"anterior" | "original">("anterior");
  const numeroSel = sel ?? lista.data?.[0]?.numero ?? null;
  const det = useQuery({
    queryKey: ["fat", "revisao", rid, "versoes", numeroSel, comparar],
    queryFn: () => api.get<VersaoOut>(`/faturamento/revisoes/${rid}/versoes/${numeroSel}?comparar=${comparar}`),
    enabled: numeroSel != null,
    refetchOnMount: "always",
  });
  const [confirmar, setConfirmar] = useState(false);
  const restaurar = useMutation({
    mutationFn: () => api.post<{ mensagem: string; versao: number | null; avisos: string[] }>(`/faturamento/revisoes/${rid}/versoes/${numeroSel}/restaurar`),
    onSuccess: (r) => {
      setConfirmar(false);
      if (r.avisos.length) toast.warning(r.mensagem, { description: r.avisos.join(" ") });
      else toast.success(r.mensagem);
      qc.invalidateQueries({ queryKey: ["fat", "revisao", rid] });
      qc.invalidateQueries({ queryKey: ["fat", "revisoes"] });
      qc.invalidateQueries({ queryKey: ["fat", "itens"] });
      if (r.versao) setSel(r.versao);
      onRestaurada?.();
    },
    onError: (e) => {
      setConfirmar(false);
      toast.error(e instanceof ApiError ? e.message : "Não foi possível restaurar.");
    },
  });

  const v = det.data;
  const mudou = (v?.itens ?? []).filter((i) => i.mudanca).length;
  return (
    <>
      <div className="border-b px-5 py-4">
        <DialogTitle className="flex items-center gap-2 text-lg">
          <History className="size-5 text-muted-foreground" /> Histórico de versões
        </DialogTitle>
        <DialogDescription>
          A versão 1 é o que veio de Itens a faturar. Alterações seguidas da mesma pessoa, em poucos minutos, ficam numa versão só.
        </DialogDescription>
      </div>
      <div className="grid min-h-0 flex-1 md:grid-cols-[280px_minmax(0,1fr)]">
        {/* lista */}
        <ol className="max-h-[30vh] overflow-y-auto border-b p-2 md:max-h-none md:border-r md:border-b-0" aria-label="Versões">
          {lista.isPending &&
            Array.from({ length: 4 }).map((_, k) => <Skeleton key={k} className="mb-2 h-16 rounded-xl" />)}
          {lista.data?.map((x) => (
            <li key={x.numero}>
              <button
                type="button"
                onClick={() => setSel(x.numero)}
                aria-current={x.numero === numeroSel}
                className={cn(
                  "mb-1 w-full rounded-xl px-3 py-2 text-left transition-colors hover:bg-muted",
                  x.numero === numeroSel && "bg-brand/8 ring-1 ring-brand/30",
                )}
              >
                <span className="flex items-center gap-1.5">
                  <span className="font-mono text-xs text-muted-foreground">v{x.numero}</span>
                  <Pill tom={TOM_TIPO[x.tipo]}>{x.rotulo}</Pill>
                  {x.atual && <span className="text-[11px] text-muted-foreground">atual</span>}
                  <span className="ml-auto font-mono text-xs font-semibold tabular-nums">{moeda(x.total)}</span>
                </span>
                <span className="mt-1 line-clamp-2 block text-xs">{x.resumo[x.resumo.length - 1] ?? ""}</span>
                <span className="mt-0.5 block text-[11px] text-muted-foreground" title={dataHora(x.atualizado_em)}>
                  {x.usuario_nome ?? "Sistema"} · {relativo(x.atualizado_em)}
                  {x.reconstruida && " · reconstruída"}
                </span>
              </button>
            </li>
          ))}
        </ol>

        {/* detalhe */}
        <div className="flex min-h-0 flex-col">
          {!v ? (
            <div className="space-y-2 p-5">
              <Skeleton className="h-8 rounded-lg" />
              <Skeleton className="h-40 rounded-lg" />
            </div>
          ) : (
            <>
              <div className="flex flex-wrap items-center gap-2 border-b px-5 py-3">
                <div className="mr-auto min-w-0">
                  <p className="font-semibold">
                    Versão {v.numero} · {v.rotulo}
                    {v.fatura_codigo && <span className="ml-2 font-mono text-sm text-success-ink">{v.fatura_codigo}</span>}
                  </p>
                  <p className="text-xs text-muted-foreground">
                    {v.usuario_nome ?? "Sistema"} · {dataHora(v.atualizado_em)} · {v.qtd_itens} item(ns) · {moeda(v.total)}
                  </p>
                </div>
                <div className="flex rounded-lg border p-0.5 text-xs" role="group" aria-label="Comparar com">
                  {(["anterior", "original"] as const).map((c) => (
                    <button
                      key={c}
                      type="button"
                      onClick={() => setComparar(c)}
                      aria-pressed={comparar === c}
                      className={cn("rounded-md px-2 py-1", comparar === c ? "bg-muted font-medium" : "text-muted-foreground")}
                    >
                      <GitCompare className="mr-1 inline size-3" />
                      {c === "anterior" ? "vs anterior" : "vs original"}
                    </button>
                  ))}
                </div>
                {podeRestaurar && v.pode_restaurar && (
                  <Button size="sm" variant="outline" onClick={() => setConfirmar(true)}>
                    <RotateCcw /> Restaurar esta versão
                  </Button>
                )}
              </div>

              <div className="min-h-0 flex-1 overflow-y-auto px-5 py-3">
                {v.reconstruida && (
                  <p className="mb-3 rounded-lg bg-info/8 px-3 py-2 text-xs">
                    Versão reconstruída: a revisão é anterior ao histórico. Os valores originais são conhecidos; textos e horas podem ser os de depois.
                  </p>
                )}
                {v.resumo.length > 0 && (
                  <ul className="mb-3 list-disc space-y-0.5 pl-5 text-xs text-muted-foreground">
                    {v.resumo.map((t, k) => (
                      <li key={k}>{t}</li>
                    ))}
                  </ul>
                )}
                <p className="mb-2 text-xs text-muted-foreground">
                  {v.comparada_com == null
                    ? "Primeira versão: nada para comparar."
                    : mudou === 0
                      ? `Nenhum lançamento mudou em relação à versão ${v.comparada_com}.`
                      : `${mudou} lançamento(s) diferente(s) da versão ${v.comparada_com}.`}
                </p>
                <div className="overflow-x-auto rounded-xl border">
                  <table className="w-full text-sm">
                    <thead className="bg-muted/50 text-left text-xs text-muted-foreground">
                      <tr>
                        <th className="px-3 py-2 font-medium">Data</th>
                        <th className="px-3 py-2 font-medium">Descrição</th>
                        <th className="px-3 py-2 text-right font-medium">Horas</th>
                        <th className="px-3 py-2 text-right font-medium">Valor</th>
                        <th className="px-3 py-2 font-medium">Mudança</th>
                      </tr>
                    </thead>
                    <tbody>
                      {v.itens.map((i) => {
                        const m = i.mudanca ? MUDANCA[i.mudanca] : null;
                        const fora = i.excluido || i.mudanca === "removido";
                        return (
                          <tr key={i.chave} className={cn("border-t align-top", m?.linha)}>
                            <td className="px-3 py-2 whitespace-nowrap tabular-nums">{data(i.data)}</td>
                            <td className={cn("px-3 py-2", fora && "line-through decoration-muted-foreground/60")}>
                              <span className="block">{i.descricao}</span>
                              <span className="block text-[11px] text-muted-foreground">
                                {[i.profissional, i.caso_numero != null ? `Caso ${i.caso_numero} ${i.caso_titulo ?? ""}` : null, i.parcela]
                                  .filter(Boolean)
                                  .join(" · ")}
                              </span>
                              {i.campos.includes("descricao") && (
                                <span className="mt-1 block text-[11px] text-muted-foreground">
                                  Antes: <span className="italic">{antes("descricao", i.anterior.descricao)}</span>
                                </span>
                              )}
                            </td>
                            <td className="px-3 py-2 text-right font-mono tabular-nums">
                              {i.quantidade != null ? numero(i.quantidade) : "—"}
                              {i.campos.includes("quantidade") && (
                                <span className="block text-[11px] text-muted-foreground line-through">{antes("quantidade", i.anterior.quantidade)}</span>
                              )}
                            </td>
                            <td className="px-3 py-2 text-right font-mono tabular-nums">
                              {moeda(i.valor)}
                              {i.campos.includes("valor") && (
                                <span className="block text-[11px] text-muted-foreground line-through">{antes("valor", i.anterior.valor)}</span>
                              )}
                            </td>
                            <td className="px-3 py-2">
                              {m && <Pill tom={m.tom}>{m.l}</Pill>}
                              {i.mudanca === "alterado" && (
                                <span className="mt-0.5 block text-[11px] text-muted-foreground">
                                  {i.campos.map((c) => NOME_CAMPO[c] ?? c).join(", ")}
                                </span>
                              )}
                              {!m && i.excluido && <span className="text-[11px] text-muted-foreground">fora da fatura</span>}
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
                {(v.observacao || v.observacao_anterior) && (
                  <div className="mt-3 rounded-xl border px-3 py-2 text-sm">
                    <p className="text-xs text-muted-foreground">Observação da fatura</p>
                    <p className="whitespace-pre-wrap">{v.observacao || "—"}</p>
                    {v.comparada_com != null && (v.observacao ?? "") !== (v.observacao_anterior ?? "") && (
                      <p className="mt-1 text-[11px] text-muted-foreground">
                        Antes: <span className="italic">{v.observacao_anterior || "—"}</span>
                      </p>
                    )}
                  </div>
                )}
              </div>
            </>
          )}
        </div>
      </div>

      <ConfirmDialog
        open={confirmar}
        onOpenChange={setConfirmar}
        titulo={`Restaurar a versão ${numeroSel}?`}
        descricao="Os lançamentos voltam a ficar como nesta versão e isso vira uma versão nova (nada se perde). Itens que já foram para outra revisão ou fatura, ou lançamentos apagados do caso, não voltam; você verá o aviso."
        confirmar="Restaurar"
        carregando={restaurar.isPending}
        onConfirm={() => restaurar.mutate()}
      />
    </>
  );
}
