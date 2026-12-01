"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, Pencil } from "lucide-react";
import { Fragment, useEffect, useState } from "react";
import { toast } from "sonner";

import { Field } from "@/components/mayacorp/form";
import { FormDialog } from "@/components/mayacorp/form-dialog";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { api } from "@/lib/api";
import { type ContaPagarOut, paraDecimalApi } from "@/lib/financeiro";
import { data, moeda, toNum } from "@/lib/format";
import { cn } from "@/lib/utils";

import { ContaSelect, DinheiroInput, useContasBancarias } from "../comum";

interface AjusteLote {
  marcada: boolean;
  data: string; // vazio = a data do lote
  banco: number | null; // a conta bancária indicada no lançamento; a pessoa pode trocar
  juros: string;
  desconto: string;
}

interface PagarLoteOut {
  mensagem: string;
  pagas: number[];
  sem_conta_bancaria: number[];
  falhas: { id: number; descricao: string; motivo: string }[];
}

const hojeIso = () => {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
};

const padrao = (c: ContaPagarOut): AjusteLote => ({ marcada: true, data: "", banco: c.conta_bancaria_id, juros: "", desconto: "" });

/**
 * "Pagar selecionadas": todas vêm marcadas, no mesmo dia, cada uma na conta bancária indicada no lançamento. O lápis
 * abre o ajuste daquela conta (data, conta bancária, juros, desconto). A baixa é uma a uma no servidor
 * (POST /financeiro/contas-pagar/pagar-lote com `itens`): a que falhar não impede as outras e volta com o motivo.
 */
export function PagarLoteDialog({ contas, onClose, onPago }: { contas: ContaPagarOut[]; onClose: () => void; onPago: () => void }) {
  const qc = useQueryClient();
  const bancos = useContasBancarias();
  const [dataLote, setDataLote] = useState(hojeIso());
  const [aj, setAj] = useState<Record<number, AjusteLote>>({});
  const [editando, setEditando] = useState<number | null>(null);

  /* eslint-disable react-hooks/set-state-in-effect -- monta o popup a cada nova seleção */
  useEffect(() => {
    if (!contas.length) return;
    setDataLote(hojeIso());
    setEditando(null);
    setAj(Object.fromEntries(contas.map((c) => [c.id, padrao(c)])));
  }, [contas]);
  /* eslint-enable react-hooks/set-state-in-effect */

  const de = (c: ContaPagarOut) => aj[c.id] ?? padrao(c);
  const set = (c: ContaPagarOut, p: Partial<AjusteLote>) => setAj((o) => ({ ...o, [c.id]: { ...(o[c.id] ?? padrao(c)), ...p } }));
  const nomeBanco = (id: number | null) => bancos.data?.find((b) => b.id === id)?.nome ?? null;
  const aPagar = (c: ContaPagarOut) => toNum(c.valor) + toNum(paraDecimalApi(de(c).juros)) - toNum(paraDecimalApi(de(c).desconto));
  const marcadas = contas.filter((c) => de(c).marcada);
  const total = marcadas.reduce((s, c) => s + aPagar(c), 0);
  const semConta = marcadas.filter((c) => !de(c).banco).length;
  const todas = marcadas.length === contas.length;

  const pagar = useMutation({
    mutationFn: () =>
      api.post<PagarLoteOut>("/financeiro/contas-pagar/pagar-lote", {
        data: dataLote || null,
        itens: marcadas.map((c) => {
          const x = de(c);
          return { id: c.id, data: x.data || null, conta_bancaria_id: x.banco, juros: paraDecimalApi(x.juros), desconto: paraDecimalApi(x.desconto) };
        }),
      }),
    onSuccess: (r) => {
      qc.invalidateQueries({ queryKey: ["fin"] });
      if (r.pagas.length) toast.success(r.mensagem);
      for (const f of r.falhas) toast.error(`${f.descricao}: ${f.motivo}`, { duration: 10000 });
      if (r.sem_conta_bancaria.length) toast.warning(`${r.sem_conta_bancaria.length} paga(s) sem conta bancária: não entraram no extrato.`);
      onPago();
      onClose();
    },
  });

  return (
    <FormDialog
      open={contas.length > 0}
      onOpenChange={(o) => !o && onClose()}
      titulo={`Pagar ${contas.length} conta(s)`}
      descricao="Todas no mesmo dia, cada uma na conta bancária do lançamento. Use o lápis para ajustar uma delas."
      rotuloSalvar={`Pagar ${marcadas.length} marcada(s)`}
      salvando={pagar.isPending}
      largura="xl"
      onSubmit={(e) => {
        e.preventDefault();
        if (!marcadas.length) return toast.error("Marque ao menos uma conta.");
        if (!dataLote && marcadas.some((c) => !de(c).data)) return toast.error("Informe a data do pagamento.");
        pagar.mutate();
      }}
    >
      <div className="space-y-4">
        <div className="grid items-end gap-4 sm:grid-cols-[220px_1fr]">
          <Field label="Data do pagamento" htmlFor="pgl-data" obrigatorio>
            <Input id="pgl-data" type="date" value={dataLote} onChange={(e) => setDataLote(e.target.value)} />
          </Field>
          <p className="pb-2 text-sm text-muted-foreground sm:text-right">
            <span className="tabular-nums">{marcadas.length}</span> de {contas.length} marcada(s) · total{" "}
            <strong className="font-mono text-foreground tabular-nums">{moeda(total)}</strong>
          </p>
        </div>

        <div className="max-h-[55vh] overflow-auto rounded-xl border">
          <table className="w-full text-sm" data-sem-ordem>
            <thead className="sticky top-0 z-10 border-b bg-muted text-left text-xs text-muted-foreground">
              <tr>
                <th className="w-10 px-3 py-2">
                  <Checkbox
                    checked={todas}
                    indeterminate={!todas && marcadas.length > 0}
                    onCheckedChange={(v) => setAj(Object.fromEntries(contas.map((c) => [c.id, { ...de(c), marcada: !!v }])))}
                    aria-label="Marcar todas"
                  />
                </th>
                <th className="px-2 py-2 font-medium">Vencimento</th>
                <th className="px-2 py-2 font-medium">Favorecido</th>
                <th className="px-2 py-2 font-medium">Conta bancária</th>
                <th className="px-2 py-2 text-right font-medium">A pagar</th>
                <th className="w-10 px-2 py-2" />
              </tr>
            </thead>
            <tbody className="divide-y">
              {contas.map((c) => {
                const x = de(c);
                const aberto = editando === c.id;
                const ajustada = !!x.data || x.banco !== c.conta_bancaria_id || aPagar(c) !== toNum(c.valor);
                return (
                  <Fragment key={c.id}>
                    <tr className={cn(!x.marcada && "opacity-50")}>
                      <td className="px-3 py-2">
                        <Checkbox checked={x.marcada} onCheckedChange={(v) => set(c, { marcada: !!v })} aria-label={`Marcar ${c.favorecido_nome || c.descricao}`} />
                      </td>
                      <td className="px-2 py-2 font-mono text-xs text-muted-foreground">{data(c.data_vencimento)}</td>
                      <td className="max-w-60 px-2 py-2">
                        <p className="truncate">{c.favorecido_nome || c.descricao}</p>
                        {c.favorecido_nome && c.descricao !== c.favorecido_nome && <p className="truncate text-xs text-muted-foreground">{c.descricao}</p>}
                      </td>
                      <td className="px-2 py-2">
                        {x.banco ? (
                          <span>{nomeBanco(x.banco) ?? c.conta_bancaria_nome}</span>
                        ) : (
                          <span className="inline-flex items-center gap-1 text-xs text-warning-ink">
                            <AlertTriangle className="size-3.5" /> sem conta
                          </span>
                        )}
                        {x.data && <p className="text-xs text-muted-foreground">pago em {data(x.data)}</p>}
                      </td>
                      <td className="px-2 py-2 text-right font-mono tabular-nums">
                        {moeda(aPagar(c))}
                        {aPagar(c) !== toNum(c.valor) && <p className="text-xs text-muted-foreground line-through">{moeda(c.valor)}</p>}
                      </td>
                      <td className="px-2 py-2">
                        <Button
                          type="button"
                          variant={aberto ? "secondary" : "ghost"}
                          size="icon-sm"
                          onClick={() => setEditando(aberto ? null : c.id)}
                          aria-label="Ajustar esta conta"
                          title="Ajustar data, conta bancária, juros ou desconto"
                          className={cn(ajustada && "text-brand")}
                        >
                          <Pencil />
                        </Button>
                      </td>
                    </tr>
                    {aberto && (
                      <tr className="bg-muted/30">
                        <td colSpan={6} className="px-3 py-3">
                          <div className="grid gap-3 sm:grid-cols-4">
                            <Field label="Data (só desta)" htmlFor={`pgl-d-${c.id}`} dica="Vazio = a data acima.">
                              <Input id={`pgl-d-${c.id}`} type="date" value={x.data} onChange={(e) => set(c, { data: e.target.value })} />
                            </Field>
                            <Field label="Conta bancária" htmlFor={`pgl-b-${c.id}`}>
                              <ContaSelect id={`pgl-b-${c.id}`} value={x.banco} onChange={(v) => set(c, { banco: v })} vazio="Sem conta (não lança no extrato)" />
                            </Field>
                            <Field label="Juros / multa" htmlFor={`pgl-j-${c.id}`}>
                              <DinheiroInput id={`pgl-j-${c.id}`} value={x.juros} onChange={(v) => set(c, { juros: v })} />
                            </Field>
                            <Field label="Desconto" htmlFor={`pgl-x-${c.id}`}>
                              <DinheiroInput id={`pgl-x-${c.id}`} value={x.desconto} onChange={(v) => set(c, { desconto: v })} />
                            </Field>
                          </div>
                        </td>
                      </tr>
                    )}
                  </Fragment>
                );
              })}
            </tbody>
          </table>
        </div>
        {semConta > 0 && (
          <p className="flex items-center gap-1.5 text-xs text-warning-ink">
            <AlertTriangle className="size-3.5 shrink-0" /> {semConta} marcada(s) sem conta bancária: serão dadas como pagas, mas não entram no extrato. Use
            o lápis para escolher a conta.
          </p>
        )}
      </div>
    </FormDialog>
  );
}
