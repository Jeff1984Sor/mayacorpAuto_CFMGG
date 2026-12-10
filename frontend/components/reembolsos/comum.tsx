"use client";

/**
 * Pedidos de reembolso (o profissional pagou uma despesa do caso do próprio bolso). Backend: app/modules/faturamento/
 * reembolsos.py. O pedido é uma despesa do caso: vai para a ND do cliente igual. Só administradores aprovam.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { HandCoins, Paperclip, Plus, Receipt, Upload, X } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";
import { toast } from "sonner";

import { CasoCombo } from "@/components/faturamento/tarefas";
import { ConfirmDialog } from "@/components/mayacorp/confirm-dialog";
import { EmptyState } from "@/components/mayacorp/empty-state";
import { Field, NativeSelect } from "@/components/mayacorp/form";
import { FormDialog } from "@/components/mayacorp/form-dialog";
import { Pill } from "@/components/mayacorp/status-badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { abrirArquivo, api } from "@/lib/api";
import { ROTULO_DESPESA, type TipoDespesa } from "@/lib/faturamento";
import { data, moeda, tamanhoArquivo, toNum } from "@/lib/format";
import { ROTULO_REEMBOLSO, type RegrasReembolso, type ReembolsoOut, type SituacaoReembolso, TOM_REEMBOLSO } from "@/lib/reembolsos";

export function useRegrasReembolso(enabled = true) {
  return useQuery({ queryKey: ["reembolsos", "regras"], queryFn: () => api.get<RegrasReembolso>("/reembolsos/regras"), enabled, staleTime: 60_000 });
}

export function SeloReembolso({ situacao, nome }: { situacao: string; nome?: string | null }) {
  const s = situacao as SituacaoReembolso;
  return (
    <Pill tom={TOM_REEMBOLSO[s] ?? "neutral"}>
      <HandCoins className="size-3" /> Reembolso{nome ? ` a ${nome}` : ""}: {ROTULO_REEMBOLSO[s] ?? situacao}
    </Pill>
  );
}

const hoje = () => new Date().toLocaleDateString("sv-SE");
const paraApi = (s: string) => String(toNum(s.replace(/\./g, "").replace(",", ".")));

/** "Pedir reembolso": escolhe o caso, preenche a despesa e anexa o recibo (qualquer usuário; o pedido é dele). */
export function PedirReembolsoDialog({ open, onOpenChange }: { open: boolean; onOpenChange: (o: boolean) => void }) {
  const qc = useQueryClient();
  const regras = useRegrasReembolso(open);
  const [casoId, setCasoId] = useState<number | null>(null);
  const [f, setF] = useState({ data: hoje(), tipo: "deslocamento" as TipoDespesa, descricao: "", valor: "" });
  const [arquivo, setArquivo] = useState<File | null>(null);
  /* eslint-disable react-hooks/set-state-in-effect -- recomeça ao abrir */
  useEffect(() => {
    if (!open) return;
    setCasoId(null);
    setF({ data: hoje(), tipo: "deslocamento", descricao: "", valor: "" });
    setArquivo(null);
  }, [open]);
  /* eslint-enable react-hooks/set-state-in-effect */
  const salvar = useMutation({
    mutationFn: async () => {
      const r = await api.post<ReembolsoOut>("/reembolsos/pedidos", { caso_id: casoId, ...f, descricao: f.descricao.trim(), valor: paraApi(f.valor) });
      if (arquivo) {
        const fd = new FormData();
        fd.append("arquivo", arquivo);
        await api.post(`/reembolsos/${r.id}/comprovante`, fd);
      }
      return r;
    },
    onSuccess: () => {
      toast.success("Pedido de reembolso enviado", { description: "Um administrador aprova; você acompanha em Meus reembolsos." });
      qc.invalidateQueries({ queryKey: ["reembolsos"] });
      qc.invalidateQueries({ queryKey: ["fat"] });
      onOpenChange(false);
    },
  });
  return (
    <FormDialog
      open={open}
      onOpenChange={onOpenChange}
      titulo="Pedir reembolso"
      descricao="Despesa de um caso que você pagou do próprio bolso. Ela também entra na Nota de Despesas do cliente."
      salvando={salvar.isPending}
      rotuloSalvar="Enviar pedido"
      onSubmit={(e) => {
        e.preventDefault();
        if (!casoId) return toast.error("Escolha o caso.");
        if (f.descricao.trim().length < 2) return toast.error("Informe a descrição.");
        if (!(toNum(paraApi(f.valor)) > 0)) return toast.error("Informe o valor, ex.: 48,90.");
        if (regras.data?.exige_comprovante && !arquivo) return toast.error("Anexe o comprovante (PDF ou foto do recibo).");
        if (arquivo && arquivo.size > 15 * 1024 * 1024) return toast.error("O comprovante passa de 15 MB.");
        salvar.mutate();
      }}
    >
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Caso" obrigatorio htmlFor="pr-caso" className="sm:col-span-2">
          <CasoCombo id="pr-caso" value={casoId} onChange={setCasoId} rotuloVazio="Escolha o caso…" />
        </Field>
        <Field label="Data" htmlFor="pr-data">
          <Input id="pr-data" type="date" value={f.data} onChange={(e) => setF({ ...f, data: e.target.value })} />
        </Field>
        <Field label="Tipo" htmlFor="pr-tipo">
          <NativeSelect id="pr-tipo" value={f.tipo} onChange={(e) => setF({ ...f, tipo: e.target.value as TipoDespesa })}>
            {Object.entries(ROTULO_DESPESA).map(([k, l]) => (
              <option key={k} value={k}>
                {l}
              </option>
            ))}
          </NativeSelect>
        </Field>
        <Field label="Descrição" obrigatorio htmlFor="pr-desc" className="sm:col-span-2">
          <Input id="pr-desc" value={f.descricao} maxLength={300} onChange={(e) => setF({ ...f, descricao: e.target.value })} placeholder="ex.: Uber ida e volta ao fórum" />
        </Field>
        <Field label="Valor" obrigatorio htmlFor="pr-valor">
          <Input id="pr-valor" inputMode="decimal" className="font-mono" value={f.valor} placeholder="0,00" onChange={(e) => setF({ ...f, valor: e.target.value.replace(/[^\d,.]/g, "") })} />
        </Field>
        <Field label="Comprovante" obrigatorio={!!regras.data?.exige_comprovante} htmlFor="pr-arq" dica="PDF ou foto, até 15 MB.">
          <label htmlFor="pr-arq" className="flex h-9 cursor-pointer items-center gap-2 rounded-lg border border-dashed px-2.5 text-sm hover:bg-muted/40">
            {arquivo ? <Receipt className="size-4 text-info-ink" /> : <Upload className="size-4 text-info-ink" />}
            <span className="min-w-0 flex-1 truncate">{arquivo ? `${arquivo.name} · ${tamanhoArquivo(arquivo.size)}` : "Escolher o recibo"}</span>
          </label>
          <input id="pr-arq" type="file" accept="application/pdf,image/*" className="sr-only" onChange={(e) => setArquivo(e.target.files?.[0] ?? null)} />
        </Field>
      </div>
    </FormDialog>
  );
}

/** Os pedidos do próprio usuário (Meus reembolsos e a seção no Meu RH). */
export function MeusReembolsos({ compacto }: { compacto?: boolean }) {
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["reembolsos", "meus"], queryFn: () => api.get<ReembolsoOut[]>("/reembolsos/meus") });
  const [pedir, setPedir] = useState(false);
  const [cancelar, setCancelar] = useState<ReembolsoOut | null>(null);
  const cancela = useMutation({
    mutationFn: (id: number) => api.post(`/reembolsos/${id}/cancelar`),
    onSuccess: () => {
      toast.success("Pedido cancelado");
      setCancelar(null);
      qc.invalidateQueries({ queryKey: ["reembolsos"] });
    },
  });
  const lista = q.data ?? [];
  const soma = (s: string) => lista.filter((x) => x.situacao === s).reduce((a, x) => a + toNum(x.valor), 0);
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-x-6 gap-y-2 text-sm text-muted-foreground">
        <span>
          Aguardando aprovação <strong className="font-mono text-warning-ink">{moeda(soma("pendente"))}</strong>
        </span>
        <span>
          Aprovado, a receber <strong className="font-mono text-info-ink">{moeda(soma("aprovado"))}</strong>
        </span>
        <span>
          Recebido <strong className="font-mono text-success-ink">{moeda(soma("pago"))}</strong>
        </span>
        <Button size="sm" className="ml-auto" onClick={() => setPedir(true)}>
          <Plus /> Pedir reembolso
        </Button>
      </div>
      {q.isPending ? (
        <Skeleton className="h-40 rounded-2xl" />
      ) : lista.length === 0 ? (
        <div className="card-surface">
          <EmptyState icone={HandCoins} titulo="Nenhum pedido de reembolso" descricao="Pagou uma despesa de um caso do próprio bolso? Peça o reembolso com o recibo." />
        </div>
      ) : (
        <div className="card-surface overflow-x-auto">
          <table className="w-full min-w-[720px] text-sm">
            <thead className="border-b bg-muted/40 text-left text-xs text-muted-foreground">
              <tr>
                <th className="px-4 py-2.5 font-medium">Data</th>
                <th className="px-3 py-2.5 font-medium">Caso</th>
                <th className="px-3 py-2.5 font-medium">Descrição</th>
                <th className="px-3 py-2.5 text-right font-medium">Valor</th>
                <th className="px-3 py-2.5 font-medium">Situação</th>
                <th className="w-24 px-3 py-2.5" />
              </tr>
            </thead>
            <tbody className="divide-y">
              {(compacto ? lista.slice(0, 10) : lista).map((x) => (
                <tr key={x.id}>
                  <td className="px-4 py-3 font-mono text-xs whitespace-nowrap">{data(x.data)}</td>
                  <td className="max-w-56 px-3 py-3">
                    <p className="truncate">
                      #{x.caso_numero} {x.caso_titulo}
                    </p>
                    {x.cliente && <p className="truncate text-[11px] text-muted-foreground">{x.cliente}</p>}
                  </td>
                  <td className="max-w-sm px-3 py-3">
                    <p>{x.descricao}</p>
                    {x.situacao === "recusado" && x.motivo && <p className="text-[11px] text-danger-ink">Motivo: {x.motivo}</p>}
                  </td>
                  <td className="px-3 py-3 text-right font-mono font-semibold whitespace-nowrap tabular-nums">{moeda(x.valor)}</td>
                  <td className="px-3 py-3">
                    <Pill tom={TOM_REEMBOLSO[x.situacao]}>{ROTULO_REEMBOLSO[x.situacao]}</Pill>
                    {x.situacao === "pago" && x.conta_pagar?.data_pagamento && <p className="mt-0.5 text-[11px] text-muted-foreground">em {data(x.conta_pagar.data_pagamento)}</p>}
                  </td>
                  <td className="px-3 py-3">
                    <div className="flex justify-end gap-0.5">
                      {x.tem_comprovante && (
                        <Button variant="ghost" size="icon-sm" aria-label="Ver comprovante" onClick={() => abrirArquivo(`/reembolsos/${x.id}/comprovante`)}>
                          <Paperclip />
                        </Button>
                      )}
                      {x.situacao === "pendente" && (
                        <Button variant="ghost" size="icon-sm" aria-label="Cancelar pedido" onClick={() => setCancelar(x)}>
                          <X />
                        </Button>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          {compacto && lista.length > 10 && (
            <p className="border-t px-4 py-2 text-xs">
              <Link href="/reembolsos" className="text-info-ink hover:underline">
                Ver todos os {lista.length} pedidos
              </Link>
            </p>
          )}
        </div>
      )}
      <PedirReembolsoDialog open={pedir} onOpenChange={setPedir} />
      <ConfirmDialog
        open={!!cancelar}
        onOpenChange={(o) => !o && setCancelar(null)}
        titulo="Cancelar este pedido de reembolso?"
        descricao={cancelar ? `${cancelar.descricao} · ${moeda(cancelar.valor)}. A despesa continua no caso (e no faturamento do cliente).` : ""}
        confirmar="Cancelar pedido"
        destrutivo
        carregando={cancela.isPending}
        onConfirm={() => cancelar && cancela.mutate(cancelar.id)}
      />
    </div>
  );
}

/** A seção "Reembolsos" do Meu RH (os 10 mais recentes). */
export function MeusReembolsosCompacto() {
  return <MeusReembolsos compacto />;
}
