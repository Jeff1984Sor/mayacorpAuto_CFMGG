"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Banknote, Pencil, Plus, Trash2 } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { CategoriaSubSelect, DinheiroInput } from "@/components/financeiro/comum";
import { ConfirmDialog } from "@/components/mayacorp/confirm-dialog";
import { EmptyState } from "@/components/mayacorp/empty-state";
import { Field, NativeSelect } from "@/components/mayacorp/form";
import { FormDialog } from "@/components/mayacorp/form-dialog";
import { Pill } from "@/components/mayacorp/status-badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { api } from "@/lib/api";
import { data, moeda, toNum } from "@/lib/format";
import { type ItemPagamento, type PagamentosRealizados, type Recorrencia, type Remuneracao, ROTULO_RECORRENCIA } from "@/lib/rh";

import { deDecimal, paraDecimal, Secao } from "./comum";

interface Linha {
  categoria_id: number | null;
  subcategoria_id: number | null;
  valor: string;
}

interface Form {
  descricao: string;
  data_vencimento: string;
  recorrencia: Recorrencia;
  indeterminada: boolean;
  repeticoes: string;
  rateio: Linha[];
}

const novo = (): Form => ({
  descricao: "",
  data_vencimento: "",
  recorrencia: "mensal",
  indeterminada: true,
  repeticoes: "12",
  rateio: [{ categoria_id: null, subcategoria_id: null, valor: "" }],
});

const deItem = (i: ItemPagamento): Form => ({
  descricao: i.descricao,
  data_vencimento: i.data_vencimento,
  recorrencia: i.recorrencia,
  indeterminada: i.indeterminada,
  repeticoes: String(i.repeticoes),
  rateio: i.rateio.map((r) => ({ categoria_id: r.categoria_id, subcategoria_id: r.subcategoria_id, valor: deDecimal(r.valor) })),
});

function ItemDialog({ usuarioId, item, open, onOpenChange }: { usuarioId: number; item: ItemPagamento | null; open: boolean; onOpenChange: (o: boolean) => void }) {
  const qc = useQueryClient();
  const [f, setF] = useState<Form>(() => (item ? deItem(item) : novo()));
  const total = f.rateio.reduce((a, l) => a + toNum(paraDecimal(l.valor)), 0);
  const salvar = useMutation({
    mutationFn: () => {
      const corpo = {
        descricao: f.descricao.trim(),
        data_vencimento: f.data_vencimento,
        recorrencia: f.recorrencia,
        indeterminada: f.indeterminada,
        repeticoes: Number(f.repeticoes) || 1,
        rateio: f.rateio.filter((l) => l.categoria_id && paraDecimal(l.valor)).map((l) => ({ ...l, valor: paraDecimal(l.valor) })),
      };
      return item ? api.put<ItemPagamento>(`/rh/pagamentos/${item.id}`, corpo) : api.post<ItemPagamento>(`/rh/colaboradores/${usuarioId}/pagamentos`, corpo);
    },
    onSuccess: (r) => {
      toast.success(`${r.descricao}: ${r.contas_abertas} conta(s) em aberto em Contas a pagar.`);
      qc.invalidateQueries({ queryKey: ["rh"] });
      qc.invalidateQueries({ queryKey: ["fin"] });
      onOpenChange(false);
    },
  });
  const linha = (i: number, l: Partial<Linha>) => setF({ ...f, rateio: f.rateio.map((x, j) => (j === i ? { ...x, ...l } : x)) });
  return (
    <FormDialog
      open={open}
      onOpenChange={onOpenChange}
      titulo={item ? "Editar item de pagamento" : "Novo item de pagamento"}
      descricao={
        item
          ? "As contas ainda não pagas da série são refeitas; as já pagas ficam como estão."
          : "Gera as contas a pagar no Financeiro em nome do colaborador."
      }
      largura="lg"
      salvando={salvar.isPending}
      onSubmit={(e) => {
        e.preventDefault();
        if (!f.descricao.trim() || !f.data_vencimento || total <= 0) {
          toast.error("Preencha a descrição, o 1º vencimento e o valor de pelo menos uma categoria.");
          return;
        }
        salvar.mutate();
      }}
    >
      <div className="grid gap-3 sm:grid-cols-6">
        <Field label="Descrição" obrigatorio className="sm:col-span-4" dica="Ex.: Salário, Vale-transporte, Bônus">
          <Input value={f.descricao} onChange={(e) => setF({ ...f, descricao: e.target.value })} autoFocus />
        </Field>
        <Field label="1º vencimento" obrigatorio className="sm:col-span-2">
          <Input type="date" value={f.data_vencimento} onChange={(e) => setF({ ...f, data_vencimento: e.target.value })} />
        </Field>
        <Field label="Recorrência" className="sm:col-span-2">
          <NativeSelect value={f.recorrencia} onChange={(e) => setF({ ...f, recorrencia: e.target.value as Recorrencia })}>
            {Object.entries(ROTULO_RECORRENCIA).map(([k, v]) => (
              <option key={k} value={k}>
                {v}
              </option>
            ))}
          </NativeSelect>
        </Field>
        {f.recorrencia !== "unica" && (
          <>
            <Field label="Duração" className="sm:col-span-2">
              <NativeSelect value={f.indeterminada ? "s" : "n"} onChange={(e) => setF({ ...f, indeterminada: e.target.value === "s" })}>
                <option value="s">Indeterminada</option>
                <option value="n">Número de vezes</option>
              </NativeSelect>
            </Field>
            {!f.indeterminada && (
              <Field label="Quantas vezes" className="sm:col-span-2">
                <Input type="number" min={1} max={240} value={f.repeticoes} onChange={(e) => setF({ ...f, repeticoes: e.target.value })} />
              </Field>
            )}
          </>
        )}
      </div>
      <div className="mt-5">
        <p className="mb-2 text-sm font-medium">Rateio por categoria</p>
        <p className="mb-3 text-xs text-muted-foreground">
          Cada linha vira uma verba no recibo e no e-mail (o nome é o da subcategoria). O valor do item é a soma.
        </p>
        <div className="space-y-2">
          {f.rateio.map((l, i) => (
            <div key={i} className="grid items-center gap-2 sm:grid-cols-[1fr_9rem_auto]">
              <CategoriaSubSelect
                tipo="despesa"
                idBase={`rh-rateio-${i}`}
                categoriaId={l.categoria_id}
                subcategoriaId={l.subcategoria_id}
                onChange={(c, s) => linha(i, { categoria_id: c, subcategoria_id: s })}
                vazio="Categoria…"
              />
              <DinheiroInput aria-label="Valor" value={l.valor} onChange={(v) => linha(i, { valor: v })} />
              <Button
                type="button"
                variant="ghost"
                size="icon-sm"
                aria-label="Remover linha"
                disabled={f.rateio.length === 1}
                onClick={() => setF({ ...f, rateio: f.rateio.filter((_, j) => j !== i) })}
              >
                <Trash2 />
              </Button>
            </div>
          ))}
        </div>
        <div className="mt-2 flex items-center justify-between">
          <Button type="button" variant="outline" size="sm" onClick={() => setF({ ...f, rateio: [...f.rateio, { categoria_id: null, subcategoria_id: null, valor: "" }] })}>
            <Plus /> Linha
          </Button>
          <p className="text-sm">
            Total <strong className="font-mono">{moeda(total)}</strong>
          </p>
        </div>
      </div>
    </FormDialog>
  );
}

function Realizados({ usuarioId }: { usuarioId: number }) {
  const [ano, setAno] = useState<number | null>(null);
  const q = useQuery({
    queryKey: ["rh", "realizados", usuarioId, ano],
    queryFn: () => api.get<PagamentosRealizados>(`/rh/colaboradores/${usuarioId}/pagamentos/realizados`, { ano: ano ?? undefined }),
  });
  const d = q.data;
  return (
    <Secao
      titulo="Pagamentos realizados"
      descricao="Contas a pagar em nome do colaborador já baixadas no Financeiro."
      acoes={
        d && d.anos.length > 0 && (
          <NativeSelect aria-label="Ano" value={d.ano ?? ""} onChange={(e) => setAno(Number(e.target.value))} className="w-28">
            {d.anos.map((a) => (
              <option key={a} value={a}>
                {a}
              </option>
            ))}
          </NativeSelect>
        )
      }
    >
      {!d?.pagamentos.length ? (
        <p className="text-sm text-muted-foreground">Nenhum pagamento baixado ainda.</p>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[560px] text-sm">
            <thead className="border-b text-left text-xs text-muted-foreground">
              <tr>
                <th className="py-2 pr-3 font-medium">Pago em</th>
                <th className="px-3 py-2 font-medium">Descrição</th>
                <th className="px-3 py-2 font-medium">Categoria</th>
                <th className="px-3 py-2 text-right font-medium">Valor</th>
              </tr>
            </thead>
            <tbody className="divide-y">
              {d.pagamentos.map((p) => (
                <tr key={p.conta_id}>
                  <td className="py-2 pr-3 tabular-nums">{data(p.pago_em)}</td>
                  <td className="px-3 py-2">{p.descricao}</td>
                  <td className="px-3 py-2">{p.categoria ?? "—"}</td>
                  <td className="px-3 py-2 text-right font-mono tabular-nums">{moeda(p.valor)}</td>
                </tr>
              ))}
            </tbody>
            <tfoot>
              <tr className="border-t font-medium">
                <td colSpan={3} className="py-2 pr-3">
                  Total de {d.ano}
                </td>
                <td className="px-3 py-2 text-right font-mono tabular-nums">{moeda(d.total)}</td>
              </tr>
            </tfoot>
          </table>
        </div>
      )}
    </Secao>
  );
}

/** Aba Remuneração: itens de pagamento recorrentes (→ contas a pagar), custo mensal e o que já foi pago. */
export function RemuneracaoColaborador({ usuarioId, podeEditar }: { usuarioId: number; podeEditar: boolean }) {
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["rh", "remuneracao", usuarioId], queryFn: () => api.get<Remuneracao>(`/rh/colaboradores/${usuarioId}/pagamentos`) });
  const [dlg, setDlg] = useState<{ item: ItemPagamento | null } | null>(null);
  const [excluir, setExcluir] = useState<ItemPagamento | null>(null);
  const remover = useMutation({
    mutationFn: (id: number) => api.del<{ mensagem: string }>(`/rh/pagamentos/${id}`),
    onSuccess: (r) => {
      toast.success(r.mensagem);
      setExcluir(null);
      qc.invalidateQueries({ queryKey: ["rh"] });
      qc.invalidateQueries({ queryKey: ["fin"] });
    },
  });
  const r = q.data;
  return (
    <div className="space-y-4">
      <div className="grid gap-3 sm:grid-cols-3">
        {[
          { rotulo: "Custo mensal", valor: moeda(r?.custo_mensal), dica: "Itens recorrentes ativos, por mês (anual ÷ 12)" },
          { rotulo: "Salário atual", valor: r?.salario_atual ? moeda(r.salario_atual) : "—", dica: "Soma dos itens mensais (ou o salário da ficha)" },
          { rotulo: "Itens ativos", valor: String(r?.itens.filter((i) => i.ativo).length ?? 0), dica: "Cada item gera a sua série de contas" },
        ].map((k) => (
          <div key={k.rotulo} className="card-surface p-4" title={k.dica}>
            <p className="text-[13px] text-muted-foreground">{k.rotulo}</p>
            <p className="mt-1 font-mono text-xl font-semibold tabular-nums">{k.valor}</p>
          </div>
        ))}
      </div>
      <Secao
        titulo="Itens de pagamento"
        descricao="Viram contas a pagar no Financeiro em nome do colaborador."
        acoes={
          podeEditar && (
            <Button size="sm" onClick={() => setDlg({ item: null })}>
              <Plus /> Novo item
            </Button>
          )
        }
      >
        {!r?.itens.length ? (
          <EmptyState icone={Banknote} titulo="Nenhum item de pagamento" descricao="Cadastre salário, benefícios e bônus para gerar as contas." className="py-8" />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[720px] text-sm">
              <thead className="border-b text-left text-xs text-muted-foreground">
                <tr>
                  <th className="py-2 pr-3 font-medium">Item</th>
                  <th className="px-3 py-2 font-medium">Recorrência</th>
                  <th className="px-3 py-2 font-medium">Próximo vencimento</th>
                  <th className="px-3 py-2 font-medium">Contas</th>
                  <th className="px-3 py-2 text-right font-medium">Valor</th>
                  {podeEditar && <th className="w-20 px-3 py-2" />}
                </tr>
              </thead>
              <tbody className="divide-y">
                {r.itens.map((i) => (
                  <tr key={i.id} className={i.ativo ? undefined : "opacity-60"}>
                    <td className="py-2 pr-3">
                      <p className="font-medium">{i.descricao}</p>
                      <p className="text-[11px] text-muted-foreground">
                        {i.rateio.map((l) => `${l.subcategoria ?? l.categoria ?? "?"} ${moeda(l.valor)}`).join(" · ")}
                      </p>
                    </td>
                    <td className="px-3 py-2">
                      {ROTULO_RECORRENCIA[i.recorrencia]}
                      {i.recorrencia !== "unica" && (
                        <span className="text-xs text-muted-foreground"> · {i.indeterminada ? "sem fim" : `${i.repeticoes}x`}</span>
                      )}
                      {!i.ativo && (
                        <Pill tom="neutral" className="ml-2">
                          Encerrado
                        </Pill>
                      )}
                    </td>
                    <td className="px-3 py-2 tabular-nums">{data(i.proximo_vencimento)}</td>
                    <td className="px-3 py-2 text-xs">
                      {i.contas_abertas} em aberto · {i.contas_pagas} paga(s)
                    </td>
                    <td className="px-3 py-2 text-right font-mono tabular-nums">{moeda(i.valor)}</td>
                    {podeEditar && (
                      <td className="px-3 py-2 text-right whitespace-nowrap">
                        <Button variant="ghost" size="icon-sm" aria-label="Editar" onClick={() => setDlg({ item: i })}>
                          <Pencil />
                        </Button>
                        <Button variant="ghost" size="icon-sm" aria-label="Excluir" onClick={() => setExcluir(i)}>
                          <Trash2 />
                        </Button>
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Secao>
      <Realizados usuarioId={usuarioId} />
      {dlg && <ItemDialog key={dlg.item?.id ?? "novo"} usuarioId={usuarioId} item={dlg.item} open onOpenChange={(o) => !o && setDlg(null)} />}
      <ConfirmDialog
        open={!!excluir}
        onOpenChange={(o) => !o && setExcluir(null)}
        titulo={`Excluir ${excluir?.descricao ?? ""}?`}
        descricao="As contas ainda não pagas deste item saem de Contas a pagar. As já pagas ficam no histórico."
        confirmar="Excluir"
        destrutivo
        carregando={remover.isPending}
        onConfirm={() => excluir && remover.mutate(excluir.id)}
      />
    </div>
  );
}
