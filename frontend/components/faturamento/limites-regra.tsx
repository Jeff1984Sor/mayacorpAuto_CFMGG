"use client";

/**
 * Limites da regra por hora (como no sistema antigo): "Limites por faturamento" (mínimo/máximo, banco de horas ou
 * desconto, complemento com ou sem crédito) e "Limites da regra" (limite de crédito do banco, limite/estimativa da regra).
 * Saldos e extrato do banco de horas e do crédito do cliente. O cálculo é do backend (faturamento/limites.py).
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, Gauge, Loader2, PiggyBank, ReceiptText, Wallet } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { Field, NativeSelect } from "@/components/mayacorp/form";
import { Pill } from "@/components/mayacorp/status-badge";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { LimitesRegraOut, RegraIn, RegraOut, ResumoLimites } from "@/lib/faturamento";
import { data, moeda, toNum } from "@/lib/format";
import { cn } from "@/lib/utils";

type Setter = <K extends keyof RegraIn>(k: K, v: RegraIn[K]) => void;

/** "1.500,00" → "1500" (vazio = null) */
export const valorParaApi = (v: string | null | undefined) => (v && v.trim() ? String(toNum(v.replace(/\./g, "").replace(",", "."))) : null);
/** 1500 → "1.500,00" para o campo */
export const valorParaCampo = (v: string | number | null | undefined) =>
  v == null || v === "" ? null : toNum(v).toLocaleString("pt-BR", { minimumFractionDigits: 2, maximumFractionDigits: 2 });

/** Campos dos limites que vão para o backend (regra por hora; nos outros tipos, tudo desligado). */
export function corpoLimites(f: RegraIn): Partial<RegraIn> {
  if (f.tipo !== "hora")
    return {
      limite_faturamento: false,
      limite_minimo: null,
      limite_maximo: null,
      limite_excedente: null,
      limite_desconto: null,
      limite_complemento: null,
      limite_banco: false,
      limite_banco_valor: null,
      limite_regra: false,
      limite_regra_valor: null,
      limite_regra_modo: null,
      limite_regra_forma: null,
    };
  return {
    limite_faturamento: !!f.limite_faturamento,
    limite_minimo: valorParaApi(f.limite_minimo),
    limite_maximo: valorParaApi(f.limite_maximo),
    limite_excedente: f.limite_excedente ?? null,
    limite_desconto: f.limite_desconto ?? null,
    limite_complemento: f.limite_complemento ?? null,
    limite_banco: !!f.limite_banco,
    limite_banco_valor: valorParaApi(f.limite_banco_valor),
    limite_regra: !!f.limite_regra,
    limite_regra_valor: valorParaApi(f.limite_regra_valor),
    limite_regra_modo: f.limite_regra_modo ?? null,
    limite_regra_forma: f.limite_regra_forma ?? null,
  };
}

/** Campos dos limites ao abrir uma regra para editar. */
export function limitesDaRegra(r: RegraOut): Partial<RegraIn> {
  return {
    limite_faturamento: !!r.limite_faturamento,
    limite_minimo: valorParaCampo(r.limite_minimo),
    limite_maximo: valorParaCampo(r.limite_maximo),
    limite_excedente: r.limite_excedente ?? null,
    limite_desconto: r.limite_desconto ?? null,
    limite_complemento: r.limite_complemento ?? null,
    limite_banco: !!r.limite_banco,
    limite_banco_valor: valorParaCampo(r.limite_banco_valor),
    limite_regra: !!r.limite_regra,
    limite_regra_valor: valorParaCampo(r.limite_regra_valor),
    limite_regra_modo: r.limite_regra_modo ?? null,
    limite_regra_forma: r.limite_regra_forma ?? null,
  };
}

function Radio({ name, checked, disabled, onChange, children }: { name: string; checked: boolean; disabled?: boolean; onChange: () => void; children: React.ReactNode }) {
  return (
    <label className={cn("flex items-start gap-2 rounded-lg px-2 py-1 text-sm", disabled ? "cursor-not-allowed opacity-50" : "cursor-pointer", checked && !disabled && "bg-brand/10")}>
      <input type="radio" name={name} checked={checked} disabled={disabled} onChange={onChange} className="mt-1 accent-[var(--brand)]" />
      <span className={cn(checked && !disabled && "font-medium")}>{children}</span>
    </label>
  );
}

function Marcar({ checked, onChange, children, disabled }: { checked: boolean; onChange: (v: boolean) => void; children: React.ReactNode; disabled?: boolean }) {
  return (
    <label className={cn("flex items-center gap-2 text-sm font-medium", disabled ? "cursor-not-allowed opacity-50" : "cursor-pointer")}>
      <input type="checkbox" checked={checked} disabled={disabled} onChange={(e) => onChange(e.target.checked)} className="size-4 accent-[var(--brand)]" />
      {children}
    </label>
  );
}

/** Os dois blocos do formulário da regra por hora: "Limites por faturamento" e "Limites da regra". */
export function LimitesRegraCampos({ f, set }: { f: RegraIn; set: Setter }) {
  const porFat = !!f.limite_faturamento;
  const temMax = porFat && !!(f.limite_maximo ?? "").trim();
  const temMin = porFat && !!(f.limite_minimo ?? "").trim();
  const excedente = f.limite_excedente ?? "banco";
  const desconto = f.limite_desconto ?? "total";
  const complemento = f.limite_complemento ?? "credito";
  const usaBanco = temMax && excedente === "banco";
  const modoRegra = f.limite_regra_modo ?? "limitar";
  const formaRegra = f.limite_regra_forma ?? "desconto";
  return (
    <>
      <fieldset className="rounded-2xl border p-4">
        <legend className="px-1 text-xs font-semibold tracking-wider text-muted-foreground uppercase">Limites para concessão de desconto e banco de horas</legend>
        <Marcar checked={porFat} onChange={(v) => set("limite_faturamento", v)}>
          Utilizar limites de cobrança por faturamento
        </Marcar>
        <p className="mt-1 text-xs text-muted-foreground">
          Vale para o valor das horas desta regra que entram num mesmo faturamento (revisão ou fatura), já com as faixas. Moeda: Real.
        </p>
        <div className={cn("mt-3 grid gap-3 sm:grid-cols-2", !porFat && "pointer-events-none opacity-50")}>
          <Field label="Valor mínimo (R$)" htmlFor="lim-min">
            <Input id="lim-min" inputMode="decimal" disabled={!porFat} value={f.limite_minimo ?? ""} onChange={(e) => set("limite_minimo", e.target.value)} placeholder="0,00" className="font-mono" />
          </Field>
          <Field label="Valor máximo (R$)" htmlFor="lim-max">
            <Input id="lim-max" inputMode="decimal" disabled={!porFat} value={f.limite_maximo ?? ""} onChange={(e) => set("limite_maximo", e.target.value)} placeholder="0,00" className="font-mono" />
          </Field>
        </div>

        <div className={cn("mt-4 space-y-3", !porFat && "opacity-50")}>
          <p className="text-xs font-semibold text-muted-foreground">O que fazer com as diferenças</p>
          <div role="radiogroup" aria-label="Quando exceder o limite máximo" className="space-y-1">
            <p className="text-sm">No caso de <strong>exceder</strong> o limite máximo:</p>
            <Radio name="lim-exc" checked={excedente === "banco"} disabled={!temMax} onChange={() => set("limite_excedente", "banco")}>
              Acumular valores não cobrados para o banco de horas
              <span className="block text-xs font-normal text-muted-foreground">Nos próximos faturamentos abaixo do máximo, o banco é cobrado até completar o máximo.</span>
            </Radio>
            <Radio name="lim-exc" checked={excedente === "desconto"} disabled={!temMax} onChange={() => set("limite_excedente", "desconto")}>
              Conceder desconto no faturamento e:
            </Radio>
            <div role="radiogroup" aria-label="Como demonstrar o desconto" className="ml-7 space-y-0.5">
              {(
                [
                  ["total", "Demonstrar como desconto sobre o valor total"],
                  ["zero", "Demonstrar horas trabalhadas com valor zero"],
                  ["oculto", "Não demonstrar horas excedentes"],
                ] as const
              ).map(([v, l]) => (
                <Radio key={v} name="lim-desc" checked={desconto === v} disabled={!temMax || excedente !== "desconto"} onChange={() => set("limite_desconto", v)}>
                  {l}
                </Radio>
              ))}
            </div>
          </div>
          <div role="radiogroup" aria-label="Quando não atingir o limite mínimo" className="space-y-1">
            <p className="text-sm">No caso de <strong>não atingir</strong> o limite mínimo:</p>
            <Radio name="lim-comp" checked={complemento === "credito"} disabled={!temMin} onChange={() => set("limite_complemento", "credito")}>
              Lançar complemento na nota e lançar crédito para o cliente
              <span className="block text-xs font-normal text-muted-foreground">O crédito é abatido nos próximos faturamentos acima do mínimo.</span>
            </Radio>
            <Radio name="lim-comp" checked={complemento === "simples"} disabled={!temMin} onChange={() => set("limite_complemento", "simples")}>
              Complementar na nota sem lançar crédito para o cliente
            </Radio>
          </div>
        </div>
      </fieldset>

      <fieldset className="rounded-2xl border p-4">
        <legend className="px-1 text-xs font-semibold tracking-wider text-muted-foreground uppercase">Limites da regra</legend>
        <div className="space-y-2">
          <Marcar checked={!!f.limite_banco && usaBanco} disabled={!usaBanco} onChange={(v) => set("limite_banco", v)}>
            Utilizar limite de crédito do banco de horas
          </Marcar>
          <div className="ml-6 flex flex-wrap items-center gap-2">
            <Input
              aria-label="Limite de crédito do banco de horas (R$)"
              inputMode="decimal"
              disabled={!usaBanco || !f.limite_banco}
              value={f.limite_banco_valor ?? ""}
              onChange={(e) => set("limite_banco_valor", e.target.value)}
              placeholder="R$ 0,00"
              className="h-8 w-36 font-mono"
            />
            <span className="text-xs text-muted-foreground">
              {usaBanco ? "O banco não passa deste valor; o que passar vira desconto." : "Só com \"acumular no banco de horas\" no máximo por faturamento."}
            </span>
          </div>
        </div>

        <div className="mt-4 space-y-2">
          <Marcar checked={!!f.limite_regra} onChange={(v) => set("limite_regra", v)}>
            Utilizar limite para faturamento da regra de cobrança
          </Marcar>
          <div className={cn("ml-6 space-y-2", !f.limite_regra && "opacity-50")}>
            <Input
              aria-label="Limite para faturamento da regra (R$)"
              inputMode="decimal"
              disabled={!f.limite_regra}
              value={f.limite_regra_valor ?? ""}
              onChange={(e) => set("limite_regra_valor", e.target.value)}
              placeholder="R$ 0,00"
              className="h-8 w-36 font-mono"
            />
            <p className="text-xs text-muted-foreground">Soma de tudo o que a regra já faturou (faturas não canceladas).</p>
            <div role="radiogroup" aria-label="Uso do limite da regra" className="space-y-1">
              <Radio name="lim-regra" checked={modoRegra === "limitar"} disabled={!f.limite_regra} onChange={() => set("limite_regra_modo", "limitar")}>
                Para limitar a cobrança:
              </Radio>
              <div role="radiogroup" aria-label="Como demonstrar o que passar do limite" className="ml-7 space-y-0.5">
                {(
                  [
                    ["zero", "Demonstrar horas trabalhadas com valor = 0"],
                    ["oculto", "Não demonstrar horas excedentes"],
                    ["desconto", "Demonstrar na nota de honorários como desconto"],
                  ] as const
                ).map(([v, l]) => (
                  <Radio key={v} name="lim-regra-forma" checked={formaRegra === v} disabled={!f.limite_regra || modoRegra !== "limitar"} onChange={() => set("limite_regra_forma", v)}>
                    {l}
                  </Radio>
                ))}
              </div>
              <Radio name="lim-regra" checked={modoRegra === "estimativa"} disabled={!f.limite_regra} onChange={() => set("limite_regra_modo", "estimativa")}>
                Para estimativa de cobrança
                <span className="block text-xs font-normal text-muted-foreground">Não limita nada: só acompanha quanto já foi faturado, com aviso a partir de 80%.</span>
              </Radio>
            </div>
          </div>
        </div>
      </fieldset>
    </>
  );
}

/** "Faturado R$ X de R$ Y (Z%)" com a barra e o aviso (80% / acima de 100%). */
export function AcompanhamentoRegra({ r, compacto }: { r: ResumoLimites; compacto?: boolean }) {
  if (r.teto == null) return null;
  const pct = toNum(r.pct_com_este ?? r.pct);
  const tom = r.alerta === "excedido" ? "bg-danger" : r.alerta === "atencao" ? "bg-warning" : "bg-success";
  return (
    <div className={cn("space-y-1", compacto ? "text-xs" : "text-sm")}>
      <div className="flex items-center gap-1.5">
        {r.alerta && <AlertTriangle className={cn("size-3.5 shrink-0", r.alerta === "excedido" ? "text-danger-ink" : "text-warning-ink")} />}
        <span className={cn(r.alerta === "excedido" ? "text-danger-ink" : r.alerta === "atencao" ? "text-warning-ink" : "text-muted-foreground")}>{r.texto}</span>
      </div>
      <div className="h-1.5 overflow-hidden rounded-full bg-muted" role="progressbar" aria-valuenow={Math.round(pct)} aria-valuemin={0} aria-valuemax={100} aria-label="Faturado da regra">
        <div className={cn("h-full rounded-full", tom)} style={{ width: `${Math.min(pct, 100)}%` }} />
      </div>
    </div>
  );
}

/** Faixa por regra com limites (Itens a faturar e revisão): saldos e acompanhamento. */
export function ResumosLimites({ resumos }: { resumos?: ResumoLimites[] | null }) {
  if (!resumos?.length) return null;
  return (
    <div className="space-y-2">
      {resumos.map((r) => (
        <div key={r.regra_id} className={cn("rounded-xl border px-3 py-2", r.alerta === "excedido" ? "border-danger/30 bg-danger/5" : r.alerta === "atencao" ? "border-warning/30 bg-warning/6" : "bg-muted/30")}>
          <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs">
            <span className="inline-flex items-center gap-1 font-semibold">
              <Gauge className="size-3.5 text-info-ink" /> Limites · {r.descricao.split("\n")[0]}
            </span>
            {toNum(r.banco) !== 0 && (
              <span className="inline-flex items-center gap-1 text-muted-foreground">
                <PiggyBank className="size-3.5" /> Banco de horas <strong className="font-mono text-foreground">{moeda(r.banco)}</strong>
              </span>
            )}
            {toNum(r.credito) !== 0 && (
              <span className="inline-flex items-center gap-1 text-muted-foreground">
                <Wallet className="size-3.5" /> Crédito do cliente <strong className="font-mono text-foreground">{moeda(r.credito)}</strong>
              </span>
            )}
          </div>
          {r.teto != null && (
            <div className="mt-1.5">
              <AcompanhamentoRegra r={r} compacto />
            </div>
          )}
        </div>
      ))}
    </div>
  );
}

/** Bloco do card da regra (ficha do contrato/caso): saldos, faturado × limite e o botão do extrato. */
export function SaldosRegraCard({ regra }: { regra: RegraOut }) {
  const [aberto, setAberto] = useState(false);
  const r = regra.limites;
  if (!r) return null;
  return (
    <div className="mt-3 space-y-2 rounded-xl border bg-muted/30 p-3 text-sm">
      <div className="grid grid-cols-2 gap-2">
        <div>
          <p className="text-[11px] text-muted-foreground">Banco de horas</p>
          <p className="font-mono font-semibold tabular-nums">
            {moeda(r.banco)}
            {r.banco_limite != null && <span className="ml-1 text-[11px] font-normal text-muted-foreground">de {moeda(r.banco_limite)}</span>}
          </p>
        </div>
        <div>
          <p className="text-[11px] text-muted-foreground">Crédito do cliente</p>
          <p className="font-mono font-semibold tabular-nums">{moeda(r.credito)}</p>
        </div>
      </div>
      <AcompanhamentoRegra r={r} compacto />
      <Button type="button" variant="outline" size="sm" onClick={() => setAberto(true)}>
        <ReceiptText /> Extrato
      </Button>
      <ExtratoLimitesDialog regra={regra} open={aberto} onOpenChange={setAberto} />
    </div>
  );
}

/** Extrato do banco de horas e do crédito do cliente, com o ajuste manual do administrador. */
export function ExtratoLimitesDialog({ regra, open, onOpenChange }: { regra: RegraOut; open: boolean; onOpenChange: (o: boolean) => void }) {
  const qc = useQueryClient();
  const { administrador } = useAuth();
  const q = useQuery({
    queryKey: ["fat", "regra-limites", regra.id],
    queryFn: () => api.get<LimitesRegraOut>(`/faturamento/regras/${regra.id}/limites`),
    enabled: open,
  });
  const [aj, setAj] = useState<{ tipo: "banco" | "credito"; sentido: "entrada" | "saida"; valor: string; motivo: string }>({
    tipo: "banco",
    sentido: "entrada",
    valor: "",
    motivo: "",
  });
  const ajustar = useMutation({
    mutationFn: () => api.post<LimitesRegraOut>(`/faturamento/regras/${regra.id}/limites/ajuste`, { ...aj, valor: valorParaApi(aj.valor) }),
    onSuccess: () => {
      toast.success("Saldo ajustado");
      setAj((o) => ({ ...o, valor: "", motivo: "" }));
      qc.invalidateQueries({ queryKey: ["fat"] });
    },
  });
  const r = q.data?.resumo;
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[90dvh] overflow-y-auto sm:max-w-2xl">
        <DialogTitle>Banco de horas e crédito do cliente</DialogTitle>
        <DialogDescription>{regra.descricao.split("\n")[0]} · o saldo é sempre a soma dos movimentos.</DialogDescription>
        {q.isPending ? (
          <Skeleton className="h-40 rounded-xl" />
        ) : (
          <div className="space-y-4">
            {r && (
              <div className="grid gap-3 sm:grid-cols-2">
                <div className="rounded-xl border p-3">
                  <p className="text-xs text-muted-foreground">Banco de horas</p>
                  <p className="font-mono text-lg font-semibold">{moeda(r.banco)}</p>
                  {r.banco_limite != null && <p className="text-xs text-muted-foreground">limite de crédito {moeda(r.banco_limite)}</p>}
                </div>
                <div className="rounded-xl border p-3">
                  <p className="text-xs text-muted-foreground">Crédito do cliente</p>
                  <p className="font-mono text-lg font-semibold">{moeda(r.credito)}</p>
                </div>
                {r.teto != null && (
                  <div className="sm:col-span-2">
                    <AcompanhamentoRegra r={r} />
                  </div>
                )}
              </div>
            )}
            <div className="overflow-x-auto rounded-xl border">
              <table className="w-full text-sm">
                <thead className="bg-muted/40 text-left text-xs text-muted-foreground">
                  <tr>
                    <th className="px-3 py-2">Data</th>
                    <th className="px-3 py-2">Saldo</th>
                    <th className="px-3 py-2">Descrição</th>
                    <th className="px-3 py-2 text-right">Valor</th>
                  </tr>
                </thead>
                <tbody>
                  {(q.data?.movimentos ?? []).length === 0 && (
                    <tr>
                      <td colSpan={4} className="px-3 py-6 text-center text-muted-foreground">
                        Nenhum movimento ainda. Os movimentos nascem quando uma fatura da regra é gerada.
                      </td>
                    </tr>
                  )}
                  {(q.data?.movimentos ?? []).map((m) => (
                    <tr key={m.id} className="border-t">
                      <td className="px-3 py-2 font-mono text-xs whitespace-nowrap">{data(m.data)}</td>
                      <td className="px-3 py-2 whitespace-nowrap">
                        <Pill tom={m.tipo === "banco" ? "info" : "brand"}>{m.tipo === "banco" ? "Banco" : "Crédito"}</Pill>
                        {m.estorno && <Pill tom="neutral" className="ml-1">estorno</Pill>}
                        {m.manual && <Pill tom="warning" className="ml-1">manual</Pill>}
                      </td>
                      <td className="px-3 py-2 text-xs">
                        {m.descricao}
                        {m.usuario_nome && <span className="block text-muted-foreground">por {m.usuario_nome}</span>}
                      </td>
                      <td className={cn("px-3 py-2 text-right font-mono whitespace-nowrap", m.sentido === "entrada" ? "text-success-ink" : "text-danger-ink")}>
                        {m.sentido === "entrada" ? "+" : "−"} {moeda(m.valor)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {administrador && (
              <form
                className="space-y-3 rounded-xl border border-dashed p-3"
                onSubmit={(e) => {
                  e.preventDefault();
                  ajustar.mutate();
                }}
              >
                <p className="text-xs font-semibold text-muted-foreground">Ajuste manual (só administrador; fica na auditoria)</p>
                <div className="grid gap-2 sm:grid-cols-3">
                  <Field label="Saldo" htmlFor="aj-tipo">
                    <NativeSelect id="aj-tipo" value={aj.tipo} onChange={(e) => setAj((o) => ({ ...o, tipo: e.target.value as "banco" | "credito" }))}>
                      <option value="banco">Banco de horas</option>
                      <option value="credito">Crédito do cliente</option>
                    </NativeSelect>
                  </Field>
                  <Field label="Movimento" htmlFor="aj-sentido">
                    <NativeSelect id="aj-sentido" value={aj.sentido} onChange={(e) => setAj((o) => ({ ...o, sentido: e.target.value as "entrada" | "saida" }))}>
                      <option value="entrada">Entrada (soma)</option>
                      <option value="saida">Saída (tira)</option>
                    </NativeSelect>
                  </Field>
                  <Field label="Valor (R$)" htmlFor="aj-valor">
                    <Input id="aj-valor" inputMode="decimal" value={aj.valor} onChange={(e) => setAj((o) => ({ ...o, valor: e.target.value }))} placeholder="0,00" className="font-mono" />
                  </Field>
                </div>
                <Field label="Motivo" obrigatorio htmlFor="aj-motivo">
                  <Input id="aj-motivo" value={aj.motivo} maxLength={500} onChange={(e) => setAj((o) => ({ ...o, motivo: e.target.value }))} placeholder="ex.: combinado com o cliente na reunião de 10/12" />
                </Field>
                <div className="flex justify-end">
                  <Button type="submit" size="sm" disabled={ajustar.isPending || !aj.valor.trim() || aj.motivo.trim().length < 3}>
                    {ajustar.isPending && <Loader2 className="animate-spin" />} Lançar ajuste
                  </Button>
                </div>
              </form>
            )}
          </div>
        )}
      </DialogContent>
    </Dialog>
  );
}
