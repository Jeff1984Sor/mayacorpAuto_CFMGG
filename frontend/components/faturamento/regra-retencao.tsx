"use client";

/**
 * Regra de retenção de impostos federais (PIS, COFINS, CSLL, IR, INSS) das faturas de honorários e das NFS-e delas.
 * Escritório: Configurações › Faturamento › Impostos. Cliente: ficha do cliente (aba Casos). Prévia: Revisão.
 * Backend: app/modules/faturamento/retencao.py.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Landmark, Loader2 } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { Pill } from "@/components/mayacorp/status-badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { CHAVE_CONFIG_FATURAMENTO, type ConfigFaturamento } from "@/lib/contrato";
import type { PreviaRetencaoOut } from "@/lib/faturamento";
import { moeda } from "@/lib/format";
import { cn } from "@/lib/utils";

export type RegraRetencao = "sem" | "com" | "gross_up";

export const REGRAS_RETENCAO: { valor: RegraRetencao; titulo: string; texto: string; exemplo: string }[] = [
  {
    valor: "sem",
    titulo: "Sem retenção",
    texto: "A nota sai sem tributos federais retidos, mesmo que os Parâmetros fiscais tenham alíquotas. O cliente paga o valor cheio.",
    exemplo: "Honorários de R$ 10.000,00 → nota de R$ 10.000,00, nada retido, o cliente paga R$ 10.000,00.",
  },
  {
    valor: "com",
    titulo: "Com retenção",
    texto: "O valor lançado é o valor da nota. O cliente retém os tributos (pelos Parâmetros fiscais) e paga o líquido.",
    exemplo: "Honorários de R$ 10.000,00 com 6,15% retidos → nota de R$ 10.000,00, retenções de R$ 615,00, o cliente paga R$ 9.385,00.",
  },
  {
    valor: "gross_up",
    titulo: "Gross up",
    texto:
      "O valor lançado (horas, parcelas, avulsos) é o líquido que o escritório quer receber. A fatura e a nota sobem para o bruto que, depois das retenções, deixa esse líquido.",
    exemplo: "Líquido de R$ 10.000,00 com 6,15% retidos → nota de R$ 10.655,30, retenções de R$ 655,30, o cliente paga R$ 10.000,00.",
  },
];

export const ROTULO_RETENCAO: Record<string, string> = Object.fromEntries(REGRAS_RETENCAO.map((r) => [r.valor, r.titulo]));

function Opcoes({ atual, padrao, onEscolher, nome }: { atual: RegraRetencao | null; padrao?: RegraRetencao; onEscolher: (r: RegraRetencao) => void; nome: string }) {
  return (
    <div role="radiogroup" aria-label={nome} className="grid gap-2 sm:grid-cols-3">
      {REGRAS_RETENCAO.map((r) => {
        const marcado = atual === r.valor;
        return (
          <button
            key={r.valor}
            type="button"
            role="radio"
            aria-checked={marcado}
            onClick={() => onEscolher(r.valor)}
            className={cn("rounded-xl border p-3 text-left transition", marcado ? "border-brand bg-brand/8 ring-1 ring-brand/30" : "hover:border-brand/40 hover:bg-muted/30")}
          >
            <span className="flex items-center gap-2">
              <span className="text-sm font-medium">{r.titulo}</span>
              {padrao === r.valor && <Pill tom="neutral">padrão</Pill>}
            </span>
            <span className="mt-1 block text-xs text-muted-foreground">{r.texto}</span>
            <span className="mt-2 block rounded-lg bg-muted/50 px-2 py-1.5 font-mono text-[11px] leading-snug text-muted-foreground">{r.exemplo}</span>
          </button>
        );
      })}
    </div>
  );
}

/** Configurações › Faturamento: a regra do escritório (o PUT manda só a regra; a figura do contrato não muda). */
export function RegraRetencaoConfig() {
  const qc = useQueryClient();
  const cfg = useQuery({ queryKey: CHAVE_CONFIG_FATURAMENTO, queryFn: () => api.get<ConfigFaturamento>("/faturamento/config") });
  const salvar = useMutation({
    mutationFn: (regra: RegraRetencao) =>
      api.put<ConfigFaturamento>("/faturamento/config", { usa_contrato: cfg.data?.usa_contrato ?? true, regra_retencao: regra }),
    onSuccess: (r) => {
      toast.success(`Regra de retenção: ${ROTULO_RETENCAO[r.regra_retencao ?? "com"]}`, { description: "Vale para as próximas faturas. As que já existem não mudam." });
      qc.setQueryData(CHAVE_CONFIG_FATURAMENTO, r);
      qc.invalidateQueries({ queryKey: ["fat"] });
    },
  });
  const atual = (cfg.data?.regra_retencao ?? "com") as RegraRetencao;
  return (
    <section className="card-surface overflow-hidden" aria-labelledby="retencao-t">
      <header className="flex items-start gap-3 border-b p-4">
        <span className="grid size-10 shrink-0 place-items-center rounded-xl bg-brand/10 text-info-ink">
          <Landmark className="size-5" />
        </span>
        <div className="min-w-0 flex-1">
          <h2 id="retencao-t" className="flex items-center gap-2 font-semibold">
            Regra de retenção de impostos {salvar.isPending && <Loader2 className="size-4 animate-spin text-muted-foreground" />}
          </h2>
          <p className="text-sm text-muted-foreground">
            Como as faturas de honorários e as NFS-e delas tratam PIS, COFINS, CSLL, IR e INSS retidos pelo cliente. As alíquotas vêm de Configurações › Parâmetros fiscais e só
            pessoa jurídica retém. Cada cliente pode ter uma regra própria (ficha do cliente, aba Casos). Não muda as notas do arquivo TXT.
          </p>
        </div>
      </header>
      <div className="p-4">
        {cfg.isPending ? (
          <Skeleton className="h-36 rounded-xl" />
        ) : (
          <Opcoes nome="Regra de retenção do escritório" atual={atual} padrao="com" onEscolher={(r) => r !== atual && salvar.mutate(r)} />
        )}
      </div>
    </section>
  );
}

interface RegraCliente {
  tomador_id: number;
  regra_retencao: RegraRetencao | null;
  regra_escritorio: RegraRetencao;
  regra_valendo: RegraRetencao;
}

/** Ficha do cliente: a regra só dele (vazio = a do escritório). Salva sozinha, ao escolher. */
export function RegraRetencaoCliente({ tomadorId, nomeCliente }: { tomadorId: number; nomeCliente: string }) {
  const qc = useQueryClient();
  const podeEditar = useAuth().pode("clientes.editar");
  const chave = ["fat", "regra-retencao", tomadorId];
  const q = useQuery({ queryKey: chave, queryFn: () => api.get<RegraCliente>(`/faturamento/clientes/${tomadorId}/regra-retencao`) });
  const [salvando, setSalvando] = useState(false);
  const salvar = useMutation({
    mutationFn: (regra: RegraRetencao | null) => api.put<RegraCliente>(`/faturamento/clientes/${tomadorId}/regra-retencao`, { regra_retencao: regra }),
    onMutate: () => setSalvando(true),
    onSuccess: (r) => {
      qc.setQueryData(chave, r);
      toast.success(r.regra_retencao ? `${nomeCliente}: ${ROTULO_RETENCAO[r.regra_retencao]}` : `${nomeCliente} segue a regra do escritório`, {
        description: "Vale para as próximas faturas deste cliente.",
      });
    },
    onSettled: () => setSalvando(false),
  });
  const d = q.data;
  return (
    <section className="rounded-2xl border p-4">
      <div className="mb-3 flex items-start gap-3">
        <span className="grid size-9 shrink-0 place-items-center rounded-xl bg-brand/10 text-info-ink">
          <Landmark className="size-4" />
        </span>
        <div className="min-w-0 flex-1">
          <h3 className="flex items-center gap-2 text-sm font-semibold">
            Regra de retenção de impostos {salvando && <Loader2 className="size-3.5 animate-spin text-muted-foreground" />}
          </h3>
          <p className="text-xs text-muted-foreground">
            Como as faturas de {nomeCliente} tratam os tributos federais retidos.
            {d && ` Padrão do escritório: ${ROTULO_RETENCAO[d.regra_escritorio]}.`}
          </p>
        </div>
        {d?.regra_retencao && podeEditar && (
          <Button type="button" variant="ghost" size="sm" disabled={salvando} onClick={() => salvar.mutate(null)}>
            Usar o padrão do escritório
          </Button>
        )}
      </div>
      {q.isPending ? (
        <Skeleton className="h-28 rounded-xl" />
      ) : (
        <fieldset disabled={!podeEditar || salvando} className="min-w-0">
          <Opcoes
            nome={`Regra de retenção de ${nomeCliente}`}
            atual={d?.regra_retencao ?? null}
            padrao={d?.regra_escritorio}
            onEscolher={(r) => r !== d?.regra_retencao && salvar.mutate(r)}
          />
          {!d?.regra_retencao && <p className="mt-2 text-xs text-muted-foreground">Nenhuma escolhida: vale o padrão do escritório ({ROTULO_RETENCAO[d?.regra_escritorio ?? "com"]}).</p>}
        </fieldset>
      )}
    </section>
  );
}

/** Revisão: o que a fatura vai ser (bruto, tributos retidos e o que o cliente paga) antes de aprovar. */
export function PreviaRetencao({ previa, className }: { previa: PreviaRetencaoOut | null | undefined; className?: string }) {
  if (!previa) return null;
  const grossUp = Number(previa.gross_up) > 0;
  const linhas: [string, string, boolean?][] = [
    ...(grossUp ? ([["Valores lançados (líquido)", moeda(previa.lancado)], ["Tributos retidos (gross up)", "+ " + moeda(previa.gross_up)]] as [string, string][]) : []),
    ["Valor da fatura e da nota (bruto)", moeda(previa.bruto), true],
    ...Object.entries(previa.retencoes).map(([k, v]) => [`${k} retido`, "− " + moeda(v)] as [string, string]),
    ["O cliente paga (líquido)", moeda(previa.liquido), true],
  ];
  return (
    <section className={cn("rounded-xl border p-3", className)} aria-label="Retenção de impostos">
      <p className="mb-2 flex items-center gap-2 text-xs font-semibold">
        <Landmark className="size-3.5 text-info-ink" /> Impostos retidos
        <Pill tom={previa.regra === "gross_up" ? "info" : "neutral"}>{previa.regra_rotulo}</Pill>
      </p>
      <dl className="space-y-1 text-sm">
        {linhas.map(([rot, val, forte]) => (
          <div key={rot} className={cn("flex justify-between gap-3", forte && "font-semibold")}>
            <dt className={cn(!forte && "text-muted-foreground")}>{rot}</dt>
            <dd className="font-mono tabular-nums">{val}</dd>
          </div>
        ))}
      </dl>
      {previa.regra === "sem" && <p className="mt-2 text-xs text-muted-foreground">Nada é retido na nota, mesmo com alíquotas nos Parâmetros fiscais.</p>}
    </section>
  );
}
