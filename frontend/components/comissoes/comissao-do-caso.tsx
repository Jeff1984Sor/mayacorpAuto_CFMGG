"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Percent, Pencil, Plus, RotateCcw, Trash2, UserRound } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { useProfissionais } from "@/components/faturamento/dialogos";
import { ConfirmDialog } from "@/components/mayacorp/confirm-dialog";
import { EmptyState } from "@/components/mayacorp/empty-state";
import { Field, NativeSelect } from "@/components/mayacorp/form";
import { FormDialog } from "@/components/mayacorp/form-dialog";
import { Pill } from "@/components/mayacorp/status-badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { api } from "@/lib/api";
import { type AlcanceComissao, type CasoRegraComissaoIn, type ComissaoDoCasoOut, pctFmt, type ProfissionalDoCaso, type RegraComissaoOut } from "@/lib/comissoes";
import { hhmm } from "@/lib/faturamento";
import { data, moeda } from "@/lib/format";
import { cn } from "@/lib/utils";

const TOM: Record<AlcanceComissao, string> = {
  geral: "bg-muted text-muted-foreground ring-border",
  cliente: "bg-brand/10 text-info-ink ring-brand/25",
  contrato: "bg-warning/12 text-warning-ink ring-warning/30",
  caso: "bg-success/10 text-success-ink ring-success/25",
};
const paraNumero = (v: string) => Number(v.replace(/\s|%/g, "").replace(",", "."));

interface Form {
  usuario_id: number | null;
  nome: string;
  regra: RegraComissaoOut | null;
  percentual: string;
  vigencia: string;
  /** Escolher o profissional (Adicionar profissional). */
  escolher: boolean;
}

/**
 * Aba Comissão do caso (só administradores). As regras são as mesmas da ficha do profissional
 * (Configurações › Profissionais): a regra "deste caso" criada aqui aparece lá, e vice-versa.
 */
export function ComissaoDoCaso({ casoId }: { casoId: number }) {
  const qc = useQueryClient();
  const chave = ["comissoes", "caso", casoId];
  const q = useQuery({ queryKey: chave, queryFn: () => api.get<ComissaoDoCasoOut>(`/financeiro/comissoes/caso/${casoId}`) });
  const [form, setForm] = useState<Form | null>(null);
  const [excluir, setExcluir] = useState<{ regra: RegraComissaoOut; nome: string } | null>(null);
  const profissionais = useProfissionais(!!form?.escolher);

  const depois = (msg: string) => {
    qc.invalidateQueries({ queryKey: chave });
    qc.invalidateQueries({ queryKey: ["usuarios"] });
    toast.success(msg);
  };
  const salvar = useMutation({
    mutationFn: (f: Form) => {
      const corpo: CasoRegraComissaoIn = { percentual: paraNumero(f.percentual), vigencia_inicio: f.vigencia || null, ativo: true };
      return f.regra
        ? api.put<RegraComissaoOut>(`/financeiro/comissoes/caso/${casoId}/regras/${f.regra.id}`, { ...corpo, ativo: f.regra.ativo, observacao: f.regra.observacao })
        : api.post<RegraComissaoOut>(`/financeiro/comissoes/caso/${casoId}/profissional/${f.usuario_id}`, corpo);
    },
    onSuccess: () => {
      setForm(null);
      depois("Comissão do caso salva");
    },
  });
  const remover = useMutation({
    mutationFn: (r: RegraComissaoOut) => api.del(`/financeiro/comissoes/caso/${casoId}/regras/${r.id}`),
    onSuccess: () => {
      setExcluir(null);
      depois("Regra do caso excluída: vale de novo a regra herdada");
    },
  });

  if (q.isPending) return <Skeleton className="h-40 rounded-2xl" />;
  const d = q.data;
  if (!d) return null;
  const naLista = new Set(d.profissionais.map((p) => p.usuario_id));
  const pct = form ? paraNumero(form.percentual) : NaN;
  const pctValido = !Number.isNaN(pct) && pct >= 0 && pct <= 100 && form?.percentual.trim() !== "";

  const abrirNovo = (p: ProfissionalDoCaso | null) =>
    setForm({ usuario_id: p?.usuario_id ?? null, nome: p?.nome ?? "", regra: null, percentual: p?.percentual ? String(Number(p.percentual)).replace(".", ",") : "", vigencia: "", escolher: !p });

  return (
    <div className="space-y-4">
      <div className="grid gap-3 sm:grid-cols-3">
        <Resumo titulo="Recebido neste caso" valor={moeda(d.recebido)} dica="Honorários (NH) já pagos pelo cliente" />
        <Resumo titulo="Comissão calculada" valor={moeda(d.comissao)} dica="Pelas regras de hoje, como em Financeiro › Comissões" />
        <Resumo titulo="Profissionais" valor={String(d.profissionais.filter((p) => p.percentual && Number(p.percentual) > 0).length)} dica="Com comissão neste caso" />
      </div>

      <div className="card-surface overflow-hidden">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b px-4 py-3">
          <div>
            <h3 className="text-sm font-semibold">Comissão por profissional</h3>
            <p className="text-xs text-muted-foreground">Vale a regra mais específica: este caso, depois o contrato, o cliente e a regra geral do profissional.</p>
          </div>
          <Button size="sm" variant="outline" onClick={() => abrirNovo(null)}>
            <Plus /> Adicionar profissional
          </Button>
        </div>
        {d.profissionais.length === 0 ? (
          <EmptyState icone={Percent} titulo="Ninguém ganha comissão neste caso" descricao="Adicione um profissional para definir o percentual só deste caso." />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="bg-muted/40 text-left text-xs text-muted-foreground">
                <tr>
                  <th className="px-4 py-2 font-medium">Profissional</th>
                  <th className="px-4 py-2 text-right font-medium">% neste caso</th>
                  <th className="px-4 py-2 font-medium">De onde vem</th>
                  <th className="px-4 py-2 text-right font-medium">Comissão</th>
                  <th className="px-4 py-2" />
                </tr>
              </thead>
              <tbody className="divide-y">
                {d.profissionais.map((p) => {
                  const doCaso = p.regras_do_caso;
                  return (
                    <tr key={p.usuario_id} className="align-top">
                      <td className="px-4 py-2.5">
                        <span className="font-medium">{p.nome}</span>
                        <div className="mt-0.5 flex flex-wrap items-center gap-1.5 text-xs text-muted-foreground">
                          {p.cargo && <span>{p.cargo}</span>}
                          {p.responsavel && <Pill tom="brand">Responsável</Pill>}
                          {p.minutos > 0 && <span className="tabular-nums">{hhmm(p.minutos)} no caso</span>}
                          {!p.ativo && <Pill tom="neutral">Inativo</Pill>}
                        </div>
                      </td>
                      <td className="px-4 py-2.5 text-right font-mono tabular-nums">{p.percentual == null ? <span className="text-muted-foreground">—</span> : pctFmt(p.percentual)}</td>
                      <td className="px-4 py-2.5">
                        {p.alcance ? (
                          <span className={cn("inline-flex items-center rounded-md px-1.5 py-0.5 text-xs ring-1 ring-inset", TOM[p.alcance])}>{p.origem}</span>
                        ) : (
                          <span className="text-xs text-muted-foreground">Sem regra que alcance este caso</span>
                        )}
                        {doCaso.map((r) => (
                          <div key={r.id} className="mt-1 flex items-center gap-1 text-xs text-muted-foreground">
                            <span>
                              Regra do caso: {pctFmt(r.percentual)}
                              {r.vigencia_inicio && ` a partir de ${data(r.vigencia_inicio)}`}
                              {!r.ativo && " (inativa)"}
                            </span>
                            <Button variant="ghost" size="icon-xs" aria-label="Alterar a regra do caso" onClick={() => setForm({ usuario_id: p.usuario_id, nome: p.nome, regra: r, percentual: String(Number(r.percentual)).replace(".", ","), vigencia: r.vigencia_inicio ?? "", escolher: false })}>
                              <Pencil />
                            </Button>
                            <Button variant="ghost" size="icon-xs" aria-label="Excluir a regra do caso" onClick={() => setExcluir({ regra: r, nome: p.nome })}>
                              <Trash2 />
                            </Button>
                          </div>
                        ))}
                      </td>
                      <td className="px-4 py-2.5 text-right tabular-nums">
                        {Number(p.comissao) > 0 ? moeda(p.comissao) : <span className="text-muted-foreground">—</span>}
                        {Number(p.base) > 0 && <div className="text-xs text-muted-foreground">sobre {moeda(p.base)}</div>}
                      </td>
                      <td className="px-4 py-2.5 text-right whitespace-nowrap">
                        {doCaso.length === 0 ? (
                          <Button size="sm" variant="ghost" onClick={() => abrirNovo(p)}>
                            <Percent /> Definir só neste caso
                          </Button>
                        ) : (
                          <Button size="sm" variant="ghost" onClick={() => setExcluir({ regra: doCaso[doCaso.length - 1], nome: p.nome })}>
                            <RotateCcw /> Voltar à herdada
                          </Button>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <FormDialog
        open={!!form}
        onOpenChange={(o) => !o && setForm(null)}
        titulo={form?.escolher ? "Comissão neste caso" : `Comissão de ${form?.nome ?? ""} só neste caso`}
        descricao="Vale só para os recebimentos deste caso e aparece também na ficha do profissional. 0% = sem comissão neste caso."
        salvando={salvar.isPending}
        onSubmit={(e) => {
          e.preventDefault();
          if (form && form.usuario_id && pctValido) salvar.mutate(form);
        }}
      >
        {form && (
          <div className="grid gap-3 sm:grid-cols-2">
            {form.escolher ? (
              <Field label="Profissional" htmlFor="com-caso-prof" obrigatorio className="sm:col-span-2">
                <NativeSelect
                  id="com-caso-prof"
                  value={form.usuario_id ?? ""}
                  onChange={(e) => {
                    const u = (profissionais.data ?? []).find((x) => x.id === Number(e.target.value));
                    setForm({ ...form, usuario_id: u?.id ?? null, nome: u?.nome ?? "" });
                  }}
                >
                  <option value="">Escolha…</option>
                  {(profissionais.data ?? [])
                    .filter((u) => u.ativo && !naLista.has(u.id))
                    .map((u) => (
                      <option key={u.id} value={u.id}>
                        {u.nome}
                        {u.cargo_nome ? ` · ${u.cargo_nome}` : ""}
                      </option>
                    ))}
                </NativeSelect>
              </Field>
            ) : (
              <div className="flex items-center gap-2 text-sm sm:col-span-2">
                <UserRound className="size-4 text-muted-foreground" /> {form.nome}
              </div>
            )}
            <Field label="Percentual" htmlFor="com-caso-pct" obrigatorio dica="0% = sem comissão neste caso">
              <Input id="com-caso-pct" inputMode="decimal" placeholder="Ex.: 10" value={form.percentual} onChange={(e) => setForm({ ...form, percentual: e.target.value })} aria-invalid={form.percentual.trim() !== "" && !pctValido} />
            </Field>
            <Field label="Vale a partir de" htmlFor="com-caso-vig" dica="Opcional: pela data do pagamento">
              <Input id="com-caso-vig" type="date" value={form.vigencia} onChange={(e) => setForm({ ...form, vigencia: e.target.value })} />
            </Field>
          </div>
        )}
      </FormDialog>

      <ConfirmDialog
        open={!!excluir}
        onOpenChange={(o) => !o && setExcluir(null)}
        titulo="Excluir a regra deste caso?"
        descricao={excluir ? `${excluir.nome} volta a seguir a regra do contrato, do cliente ou a geral. A regra some também da ficha do profissional.` : undefined}
        confirmar="Excluir"
        destrutivo
        carregando={remover.isPending}
        onConfirm={() => excluir && remover.mutate(excluir.regra)}
      />
    </div>
  );
}

function Resumo({ titulo, valor, dica }: { titulo: string; valor: string; dica: string }) {
  return (
    <div className="card-surface p-4">
      <div className="text-xs text-muted-foreground">{titulo}</div>
      <div className="mt-1 text-xl font-semibold tabular-nums">{valor}</div>
      <div className="mt-0.5 text-xs text-muted-foreground">{dica}</div>
    </div>
  );
}
