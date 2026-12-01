"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, Pencil } from "lucide-react";
import { Fragment, useEffect, useState } from "react";
import { toast } from "sonner";

import {
  ContaSelect,
  DinheiroInput,
  useConfigFinanceiro,
  useContasBancarias,
} from "@/components/financeiro/comum";
import { Field } from "@/components/mayacorp/form";
import { FormDialog } from "@/components/mayacorp/form-dialog";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { api } from "@/lib/api";
import { paraDecimalApi } from "@/lib/financeiro";
import { data, moeda, toNum } from "@/lib/format";
import { cn } from "@/lib/utils";

/** Uma fatura na baixa em lote (vem da tela de Faturas ou do Fluxo). `valor` = o que o cliente paga (líquido). */
export interface FaturaParaBaixa {
  id: number;
  codigo: string;
  cliente: string;
  vencimento: string | null;
  valor: number;
}

interface Ajuste {
  marcada: boolean;
  data: string; // vazio = a data do lote
  banco: number | null; // vazio = a conta de recebimento padrão
  valor: string; // vazio = o total da fatura
}

interface BaixaLoteOut {
  mensagem: string;
  pagas: number[];
  falhas: { id: number; codigo: string; motivo: string }[];
}

const hojeIso = () => {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
};

const padrao = (): Ajuste => ({
  marcada: true,
  data: "",
  banco: null,
  valor: "",
});

/**
 * Recebimentos em lote: todas marcadas, no mesmo dia, na conta de recebimento padrão (Configurações › Financeiro).
 * O lápis ajusta uma fatura (data, valor recebido, conta). A baixa é uma a uma no servidor
 * (POST /nfse/faturas/baixa-lote): cada fatura vira o seu crédito no extrato (valores quebrados) e a que falhar não
 * impede as outras.
 */
export function BaixaRecebimentosLote({
  faturas,
  onClose,
  onFeito,
}: {
  faturas: FaturaParaBaixa[];
  onClose: () => void;
  onFeito?: () => void;
}) {
  const qc = useQueryClient();
  const bancos = useContasBancarias();
  const cfg = useConfigFinanceiro();
  const [dataLote, setDataLote] = useState(hojeIso());
  const [bancoLote, setBancoLote] = useState<number | null>(null);
  const [aj, setAj] = useState<Record<number, Ajuste>>({});
  const [editando, setEditando] = useState<number | null>(null);

  /* eslint-disable react-hooks/set-state-in-effect -- monta o popup a cada nova seleção */
  useEffect(() => {
    if (!faturas.length) return;
    setDataLote(hojeIso());
    setBancoLote(null);
    setEditando(null);
    setAj(Object.fromEntries(faturas.map((f) => [f.id, padrao()])));
  }, [faturas]);
  /* eslint-enable react-hooks/set-state-in-effect */

  const de = (f: FaturaParaBaixa) => aj[f.id] ?? padrao();
  const set = (f: FaturaParaBaixa, p: Partial<Ajuste>) =>
    setAj((o) => ({ ...o, [f.id]: { ...(o[f.id] ?? padrao()), ...p } }));
  const padraoId = bancoLote ?? cfg.data?.conta_recebimento_id ?? null;
  const nomeBanco = (id: number | null) =>
    bancos.data?.find((b) => b.id === id)?.nome ?? null;
  const recebido = (f: FaturaParaBaixa) =>
    de(f).valor ? toNum(paraDecimalApi(de(f).valor)) : f.valor;
  const marcadas = faturas.filter((f) => de(f).marcada);
  const total = marcadas.reduce((s, f) => s + recebido(f), 0);
  const todas = marcadas.length === faturas.length;
  const semConta = marcadas.filter((f) => !(de(f).banco ?? padraoId)).length;

  const baixar = useMutation({
    mutationFn: () =>
      api.post<BaixaLoteOut>("/nfse/faturas/baixa-lote", {
        data: dataLote,
        conta_bancaria_id: bancoLote,
        itens: marcadas.map((f) => {
          const x = de(f);
          return {
            id: f.id,
            data: x.data || null,
            conta_bancaria_id: x.banco,
            valor: x.valor ? paraDecimalApi(x.valor) : null,
          };
        }),
      }),
    onSuccess: (r) => {
      qc.invalidateQueries({ queryKey: ["fat"] });
      qc.invalidateQueries({ queryKey: ["faturas"] });
      qc.invalidateQueries({ queryKey: ["fin"] });
      if (r.pagas.length) toast.success(r.mensagem);
      for (const f of r.falhas)
        toast.error(`${f.codigo}: ${f.motivo}`, { duration: 10000 });
      onFeito?.();
      onClose();
    },
  });

  return (
    <FormDialog
      open={faturas.length > 0}
      onOpenChange={(o) => !o && onClose()}
      titulo={`Dar baixa em ${faturas.length} fatura(s)`}
      descricao="Todas recebidas no mesmo dia; cada fatura entra como um crédito separado no extrato. Use o lápis para ajustar uma delas."
      rotuloSalvar={`Dar baixa em ${marcadas.length}`}
      salvando={baixar.isPending}
      largura="xl"
      onSubmit={(e) => {
        e.preventDefault();
        if (!marcadas.length) return toast.error("Marque ao menos uma fatura.");
        if (!dataLote) return toast.error("Informe a data do recebimento.");
        baixar.mutate();
      }}
    >
      <div className="space-y-4">
        <div className="grid items-end gap-4 sm:grid-cols-[200px_260px_1fr]">
          <Field label="Data do recebimento" htmlFor="bl-data" obrigatorio>
            <Input
              id="bl-data"
              type="date"
              value={dataLote}
              onChange={(e) => setDataLote(e.target.value)}
            />
          </Field>
          <Field
            label="Conta bancária"
            htmlFor="bl-banco"
            dica="Vazio = a conta de recebimento padrão."
          >
            <ContaSelect
              id="bl-banco"
              value={bancoLote}
              onChange={setBancoLote}
              vazio={`Padrão${nomeBanco(cfg.data?.conta_recebimento_id ?? null) ? ` (${nomeBanco(cfg.data?.conta_recebimento_id ?? null)})` : ""}`}
            />
          </Field>
          <p className="pb-2 text-sm text-muted-foreground sm:text-right">
            <span className="tabular-nums">{marcadas.length}</span> de{" "}
            {faturas.length} marcada(s) · total{" "}
            <strong className="font-mono text-foreground tabular-nums">
              {moeda(total)}
            </strong>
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
                    onCheckedChange={(v) =>
                      setAj(
                        Object.fromEntries(
                          faturas.map((f) => [
                            f.id,
                            { ...de(f), marcada: !!v },
                          ]),
                        ),
                      )
                    }
                    aria-label="Marcar todas"
                  />
                </th>
                <th className="px-2 py-2 font-medium">Fatura</th>
                <th className="px-2 py-2 font-medium">Cliente</th>
                <th className="px-2 py-2 font-medium">Vencimento</th>
                <th className="px-2 py-2 font-medium">Conta bancária</th>
                <th className="px-2 py-2 text-right font-medium">Recebido</th>
                <th className="w-10 px-2 py-2" />
              </tr>
            </thead>
            <tbody className="divide-y">
              {faturas.map((f) => {
                const x = de(f);
                const aberto = editando === f.id;
                const banco = x.banco ?? padraoId;
                const ajustada = !!x.data || !!x.valor || x.banco !== null;
                return (
                  <Fragment key={f.id}>
                    <tr className={cn(!x.marcada && "opacity-50")}>
                      <td className="px-3 py-2">
                        <Checkbox
                          checked={x.marcada}
                          onCheckedChange={(v) => set(f, { marcada: !!v })}
                          aria-label={`Marcar ${f.codigo}`}
                        />
                      </td>
                      <td className="px-2 py-2 font-mono text-xs">
                        {f.codigo}
                      </td>
                      <td className="max-w-60 truncate px-2 py-2">
                        {f.cliente}
                      </td>
                      <td className="px-2 py-2 font-mono text-xs text-muted-foreground">
                        {f.vencimento ? data(f.vencimento) : "—"}
                      </td>
                      <td className="px-2 py-2">
                        {banco ? (
                          <span>{nomeBanco(banco)}</span>
                        ) : (
                          <span className="inline-flex items-center gap-1 text-xs text-warning-ink">
                            <AlertTriangle className="size-3.5" /> sem conta
                          </span>
                        )}
                        {x.data && (
                          <p className="text-xs text-muted-foreground">
                            recebido em {data(x.data)}
                          </p>
                        )}
                      </td>
                      <td className="px-2 py-2 text-right font-mono tabular-nums">
                        {moeda(recebido(f))}
                        {recebido(f) !== f.valor && (
                          <p className="text-xs text-muted-foreground line-through">
                            {moeda(f.valor)}
                          </p>
                        )}
                      </td>
                      <td className="px-2 py-2">
                        <Button
                          type="button"
                          variant={aberto ? "secondary" : "ghost"}
                          size="icon-sm"
                          onClick={() => setEditando(aberto ? null : f.id)}
                          aria-label="Ajustar esta fatura"
                          title="Ajustar data, valor recebido ou conta bancária"
                          className={cn(ajustada && "text-brand")}
                        >
                          <Pencil />
                        </Button>
                      </td>
                    </tr>
                    {aberto && (
                      <tr className="bg-muted/30">
                        <td colSpan={7} className="px-3 py-3">
                          <div className="grid gap-3 sm:grid-cols-3">
                            <Field
                              label="Data (só desta)"
                              htmlFor={`bl-d-${f.id}`}
                              dica="Vazio = a data acima."
                            >
                              <Input
                                id={`bl-d-${f.id}`}
                                type="date"
                                value={x.data}
                                onChange={(e) =>
                                  set(f, { data: e.target.value })
                                }
                              />
                            </Field>
                            <Field
                              label="Valor recebido"
                              htmlFor={`bl-v-${f.id}`}
                              dica={`Vazio = ${moeda(f.valor)}.`}
                            >
                              <DinheiroInput
                                id={`bl-v-${f.id}`}
                                value={x.valor}
                                onChange={(v) => set(f, { valor: v })}
                              />
                            </Field>
                            <Field
                              label="Conta bancária"
                              htmlFor={`bl-b-${f.id}`}
                            >
                              <ContaSelect
                                id={`bl-b-${f.id}`}
                                value={x.banco}
                                onChange={(v) => set(f, { banco: v })}
                                vazio="A conta escolhida acima"
                              />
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
            <AlertTriangle className="size-3.5 shrink-0" /> {semConta}{" "}
            marcada(s) sem conta bancária: a baixa é feita, mas sem crédito no
            extrato. Escolha a conta acima ou defina a conta de recebimento em
            Configurações › Financeiro.
          </p>
        )}
      </div>
    </FormDialog>
  );
}
