"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CalendarClock, CheckCircle2 } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";
import { toast } from "sonner";

import { FavorecidoCombo, type FavorecidoValor } from "@/components/financeiro/comum";
import { Field, NativeSelect } from "@/components/mayacorp/form";
import { FormDialog } from "@/components/mayacorp/form-dialog";
import { Input } from "@/components/ui/input";
import { Switch } from "@/components/ui/switch";
import { Textarea } from "@/components/ui/textarea";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { DespesaContaOut, DespesaOut, EncaminharContaIn, EncaminharLoteOut, OpcoesContaPagar } from "@/lib/faturamento";
import { type FormaPagamento, ROTULO_FORMA } from "@/lib/financeiro";
import { data, moeda, toNum } from "@/lib/format";
import { cn } from "@/lib/utils";

/**
 * Despesa do caso → Contas a pagar. A despesa continua igual no faturamento (Itens a faturar → ND);
 * a conta a pagar é só o lado do pagamento. Encaminhar exige casos.editar + contas_pagar.editar
 * (a baixa "já paga", contas_pagar.pagar); o servidor confere de novo.
 */
export function usePodeEncaminhar() {
  const { pode } = useAuth();
  return pode("casos.editar") && pode("contas_pagar.editar");
}

export function useOpcoesContaPagar(enabled: boolean) {
  return useQuery({
    queryKey: ["fat", "despesas", "conta-pagar-opcoes"],
    queryFn: () => api.get<OpcoesContaPagar>("/faturamento/despesas/conta-pagar/opcoes"),
    enabled,
    staleTime: 60_000,
  });
}

export interface ConfigEncaminhar {
  fav: FavorecidoValor;
  reembolsar_quem_lancou: boolean;
  data_vencimento: string;
  categoria_id: number | null;
  subcategoria_id: number | null;
  conta_bancaria_id: number | null;
  forma_pagamento: FormaPagamento | "";
  documento: string;
  observacao: string;
  ja_paga: boolean;
  data_pagamento: string;
  conta_pagamento_id: number | null;
}

export const configVazia = (): ConfigEncaminhar => ({
  fav: { fornecedor_id: null, funcionario_id: null, favorecido: null },
  reembolsar_quem_lancou: false,
  data_vencimento: "",
  categoria_id: null,
  subcategoria_id: null,
  conta_bancaria_id: null,
  forma_pagamento: "",
  documento: "",
  observacao: "",
  ja_paga: false,
  data_pagamento: "",
  conta_pagamento_id: null,
});

export function encaminharParaApi(c: ConfigEncaminhar): EncaminharContaIn {
  return {
    ...(c.reembolsar_quem_lancou ? { reembolsar_quem_lancou: true } : c.fav),
    data_vencimento: c.data_vencimento || null,
    categoria_id: c.categoria_id,
    subcategoria_id: c.subcategoria_id,
    conta_bancaria_id: c.conta_bancaria_id,
    forma_pagamento: c.forma_pagamento || null,
    documento: c.documento.trim() || null,
    observacao: c.observacao.trim() || null,
    ja_paga: c.ja_paga,
    data_pagamento: c.ja_paga ? c.data_pagamento || null : null,
    conta_pagamento_id: c.ja_paga ? c.conta_pagamento_id : null,
  };
}

/** Os campos da conta a pagar. `reembolsavel` null = várias despesas (a categoria sugerida segue cada uma). */
export function CamposEncaminhar({
  valor,
  onChange,
  reembolsavel,
  lote,
  idBase,
}: {
  valor: ConfigEncaminhar;
  onChange: (v: ConfigEncaminhar) => void;
  reembolsavel: boolean | null;
  lote?: boolean;
  idBase: string;
}) {
  const opc = useOpcoesContaPagar(true);
  const o = opc.data;
  const set = <K extends keyof ConfigEncaminhar>(k: K, v: ConfigEncaminhar[K]) => onChange({ ...valor, [k]: v });
  const nomeCat = (id: number | undefined) => o?.categorias.find((c) => c.id === id)?.nome ?? "";
  const sugerida =
    reembolsavel === null ? "conforme a despesa" : nomeCat(reembolsavel ? o?.categoria_reembolsavel_id : o?.categoria_nao_reembolsavel_id);
  const subs = o?.categorias.find((c) => c.id === valor.categoria_id)?.subcategorias ?? [];
  const contas = o?.contas_bancarias ?? [];
  return (
    <div className="grid gap-3 sm:grid-cols-2">
      <Field label="Favorecido" htmlFor={`${idBase}-fav`} className="sm:col-span-2" dica="Fornecedor (cartório, perito…), o profissional a reembolsar ou um nome livre.">
        {valor.reembolsar_quem_lancou ? (
          <p className="flex h-9 items-center rounded-lg border bg-muted/40 px-2.5 text-sm text-muted-foreground">Quem lançou cada despesa</p>
        ) : (
          <FavorecidoCombo id={`${idBase}-fav`} valor={valor.fav} onChange={(v) => set("fav", v)} />
        )}
        <label className="mt-1.5 flex items-center gap-2 text-xs text-muted-foreground">
          <Switch size="sm" checked={valor.reembolsar_quem_lancou} onCheckedChange={(v) => set("reembolsar_quem_lancou", v)} aria-label="Reembolsar quem lançou" />
          Reembolsar o profissional que lançou {lote ? "cada despesa" : "a despesa"}
        </label>
      </Field>
      <Field label="Vencimento" htmlFor={`${idBase}-venc`} dica="Vazio = a data da despesa.">
        <Input id={`${idBase}-venc`} type="date" value={valor.data_vencimento} onChange={(e) => set("data_vencimento", e.target.value)} />
      </Field>
      <Field label="Forma de pagamento" htmlFor={`${idBase}-forma`}>
        <NativeSelect id={`${idBase}-forma`} value={valor.forma_pagamento} onChange={(e) => set("forma_pagamento", e.target.value as FormaPagamento | "")}>
          <option value="">Não informada</option>
          {Object.entries(ROTULO_FORMA).map(([k, l]) => (
            <option key={k} value={k}>
              {l}
            </option>
          ))}
        </NativeSelect>
      </Field>
      <Field label="Categoria" htmlFor={`${idBase}-cat`} className={cn(subs.length === 0 && "sm:col-span-2")}>
        <NativeSelect
          id={`${idBase}-cat`}
          value={valor.categoria_id ?? ""}
          onChange={(e) => onChange({ ...valor, categoria_id: e.target.value ? Number(e.target.value) : null, subcategoria_id: null })}
        >
          <option value="">{opc.isPending ? "Carregando…" : `Sugerida: ${sugerida}`}</option>
          {o?.categorias.map((c) => (
            <option key={c.id} value={c.id}>
              {c.nome}
            </option>
          ))}
        </NativeSelect>
      </Field>
      {subs.length > 0 && (
        <Field label="Subcategoria" htmlFor={`${idBase}-sub`}>
          <NativeSelect id={`${idBase}-sub`} value={valor.subcategoria_id ?? ""} onChange={(e) => set("subcategoria_id", e.target.value ? Number(e.target.value) : null)}>
            <option value="">Sem subcategoria</option>
            {subs.map((s) => (
              <option key={s.id} value={s.id}>
                {s.nome}
              </option>
            ))}
          </NativeSelect>
        </Field>
      )}
      <Field label="Conta bancária preferida" htmlFor={`${idBase}-banco`}>
        <NativeSelect id={`${idBase}-banco`} value={valor.conta_bancaria_id ?? ""} onChange={(e) => set("conta_bancaria_id", e.target.value ? Number(e.target.value) : null)}>
          <option value="">Não informada</option>
          {contas.map((c) => (
            <option key={c.id} value={c.id}>
              {c.nome}
            </option>
          ))}
        </NativeSelect>
      </Field>
      <Field label="Documento" htmlFor={`${idBase}-doc`}>
        <Input id={`${idBase}-doc`} value={valor.documento} maxLength={80} onChange={(e) => set("documento", e.target.value)} placeholder="nº da guia, recibo…" />
      </Field>
      <Field label="Observação" htmlFor={`${idBase}-obs`} className="sm:col-span-2">
        <Textarea id={`${idBase}-obs`} rows={2} value={valor.observacao} onChange={(e) => set("observacao", e.target.value)} />
      </Field>
      {o?.pode_pagar && (
        <div className="space-y-3 rounded-xl border p-3 sm:col-span-2">
          <label className="flex items-center gap-2 text-sm">
            <Switch checked={valor.ja_paga} onCheckedChange={(v) => set("ja_paga", v)} aria-label="Já paga" />
            Já foi paga (dá a baixa e lança o débito no extrato)
          </label>
          {valor.ja_paga && (
            <div className="grid gap-3 sm:grid-cols-2">
              <Field label="Data do pagamento" htmlFor={`${idBase}-dpag`} dica="Vazio = a data da despesa.">
                <Input id={`${idBase}-dpag`} type="date" value={valor.data_pagamento} onChange={(e) => set("data_pagamento", e.target.value)} />
              </Field>
              <Field label="Conta bancária do pagamento" htmlFor={`${idBase}-cpag`} dica="Vazio = a conta preferida.">
                <NativeSelect id={`${idBase}-cpag`} value={valor.conta_pagamento_id ?? ""} onChange={(e) => set("conta_pagamento_id", e.target.value ? Number(e.target.value) : null)}>
                  <option value="">A conta preferida</option>
                  {contas.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.nome}
                    </option>
                  ))}
                </NativeSelect>
              </Field>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

/** Selo "No contas a pagar: em aberto / paga em dd/mm/aaaa" (link para a conta, se o perfil vê contas a pagar). */
export function SeloContaPagar({ conta }: { conta: DespesaContaOut }) {
  const { pode } = useAuth();
  const paga = conta.status === "pago";
  const texto = paga ? `paga em ${data(conta.data_pagamento)}` : conta.status === "atrasado" ? `vencida em ${data(conta.data_vencimento)}` : "em aberto";
  const classe = cn(
    "inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-medium",
    paga ? "bg-success/10 text-success-ink" : conta.status === "atrasado" ? "bg-danger/10 text-danger-ink" : "bg-info/10 text-info-ink",
  );
  const conteudo = (
    <>
      {paga ? <CheckCircle2 className="size-3" /> : <CalendarClock className="size-3" />} No contas a pagar: {texto}
    </>
  );
  return pode("contas_pagar.ver") ? (
    <Link href={`/financeiro/pagar/${conta.id}`} className={cn(classe, "hover:underline")} title={`Conta a pagar #${conta.id} · ${moeda(conta.valor)}`}>
      {conteudo}
    </Link>
  ) : (
    <span className={classe} title={`Conta a pagar #${conta.id}`}>
      {conteudo}
    </span>
  );
}

/** Encaminhar despesas já lançadas (uma ou várias): uma conta a pagar por despesa, com a mesma configuração. */
export function EncaminharDialog({ despesas, onClose, onFeito }: { despesas: DespesaOut[]; onClose: () => void; onFeito?: () => void }) {
  const qc = useQueryClient();
  const [cfg, setCfg] = useState<ConfigEncaminhar>(configVazia());
  const open = despesas.length > 0;
  /* eslint-disable react-hooks/set-state-in-effect -- recomeça ao abrir */
  useEffect(() => {
    if (open) setCfg(configVazia());
  }, [open]);
  /* eslint-enable react-hooks/set-state-in-effect */
  const reemb = new Set(despesas.map((d) => d.reembolsavel));
  const total = despesas.reduce((a, d) => a + toNum(d.valor), 0);
  const enviar = useMutation({
    mutationFn: () =>
      api.post<EncaminharLoteOut>("/faturamento/despesas/conta-pagar", { despesa_ids: despesas.map((d) => d.id), conta: encaminharParaApi(cfg) }),
    onSuccess: (r) => {
      if (r.falhas.length) toast.warning(r.mensagem, { description: r.falhas.map((f) => `${f.descricao}: ${f.motivo}`).join(" · ") });
      else toast.success(r.mensagem);
      qc.invalidateQueries({ queryKey: ["fat"] });
      qc.invalidateQueries({ queryKey: ["fin"] });
      onFeito?.();
      onClose();
    },
  });
  const um = despesas.length === 1 ? despesas[0] : null;
  return (
    <FormDialog
      open={open}
      onOpenChange={(o) => !o && onClose()}
      titulo="Encaminhar para Contas a pagar"
      descricao={
        um
          ? `${um.descricao} · ${moeda(um.valor)}. A despesa continua no faturamento do cliente como está.`
          : `${despesas.length} despesas · ${moeda(total)}: uma conta a pagar para cada uma. As despesas continuam no faturamento do cliente como estão.`
      }
      largura="lg"
      salvando={enviar.isPending}
      rotuloSalvar={um ? "Encaminhar" : `Encaminhar ${despesas.length}`}
      onSubmit={(e) => {
        e.preventDefault();
        enviar.mutate();
      }}
    >
      <CamposEncaminhar valor={cfg} onChange={setCfg} reembolsavel={reemb.size === 1 ? [...reemb][0] : null} lote={!um} idBase="enc" />
    </FormDialog>
  );
}
