"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Info, Loader2, PencilLine } from "lucide-react";
import { useEffect, useState } from "react";
import { toast } from "sonner";

import { type ClienteEscolhido, ClientesMulti } from "@/components/faturamento/clientes-multi";
import { FormaPagamentoSelect, RevisorSelect, VencimentoCampo } from "@/components/faturamento/cobranca-campos";
import { erroPagadores, PagadoresCampo } from "@/components/faturamento/pagadores";
import { Field } from "@/components/mayacorp/form";
import { FormDialog } from "@/components/mayacorp/form-dialog";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Skeleton } from "@/components/ui/skeleton";
import { Textarea } from "@/components/ui/textarea";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { type CobrancaIn, type CobrancaOut, erroVencimento, nomeForma, textoVencimento, type Vencimento } from "@/lib/cobranca";
import { useUsaContrato } from "@/lib/contrato";
import type { PagadorIn } from "@/lib/faturamento";
import { data, toNum } from "@/lib/format";

interface Form {
  pagadores: PagadorIn[];
  tomador: ClienteEscolhido[];
  responsavel_id: number | null;
  venc: Vencimento;
  forma: string | null;
  observacao: string;
}

/** Pagadores do servidor no formato do campo: vazio = o próprio cliente paga tudo. */
function paraCampo(c: CobrancaOut): PagadorIn[] {
  const p = c.pagadores.map((x) => ({ tomador_id: x.tomador_id, percentual: x.percentual }));
  return p.length === 1 && p[0].tomador_id === c.cliente_id ? [] : p;
}

function inicial(c: CobrancaOut): Form {
  return {
    pagadores: paraCampo(c),
    tomador: c.pagadores[0] ? [{ id: c.pagadores[0].tomador_id, nome: c.pagadores[0].tomador_nome }] : [],
    responsavel_id: c.responsavel_id,
    venc: { modo: c.vencimento_modo, dia: c.vencimento_dia, data: c.vencimento_data },
    forma: c.forma_pagamento,
    observacao: c.observacao ?? "",
  };
}

const mesmosPagadores = (a: PagadorIn[], b: PagadorIn[]) =>
  a.length === b.length && a.every((x, i) => x.tomador_id === b[i].tomador_id && toNum(x.percentual) === toNum(b[i].percentual));

/** "Alterar" do Fluxo de Faturamento: pagadores/tomador, revisor, vencimento, forma de pagamento e observação de uma
 * revisão em andamento ou de uma fatura aberta. Mudou o que também existe no contrato? Pergunta se vai para lá. */
export function AlterarCobranca({ tipo, id, titulo }: { tipo: "revisao" | "fatura"; id: number; titulo: string }) {
  const { pode } = useAuth();
  const [aberto, setAberto] = useState(false);
  if (!pode(tipo === "revisao" ? "revisoes.editar" : "faturas.editar")) return null;
  return (
    <>
      <Tooltip>
        <TooltipTrigger
          render={
            <button
              type="button"
              aria-label={`Alterar ${titulo}`}
              onClick={() => setAberto(true)}
              className="grid size-8 place-items-center rounded-full border text-muted-foreground transition hover:scale-105 hover:text-foreground [&_svg]:size-4"
            />
          }
        >
          <PencilLine />
        </TooltipTrigger>
        <TooltipContent>Alterar pagador, revisor, vencimento…</TooltipContent>
      </Tooltip>
      {aberto && <AlterarCobrancaDialog tipo={tipo} id={id} onClose={() => setAberto(false)} />}
    </>
  );
}

function AlterarCobrancaDialog({ tipo, id, onClose }: { tipo: "revisao" | "fatura"; id: number; onClose: () => void }) {
  const qc = useQueryClient();
  const usaContrato = useUsaContrato();
  const url = `/faturamento/${tipo === "revisao" ? "revisoes" : "faturas"}/${id}/cobranca`;
  const q = useQuery({ queryKey: ["fat", "cobranca", tipo, id], queryFn: () => api.get<CobrancaOut>(url) });
  const c = q.data;
  const [f, setF] = useState<Form | null>(null);
  const [pergunta, setPergunta] = useState<CobrancaIn | null>(null);
  const [noContrato, setNoContrato] = useState(true);
  const [noCaso, setNoCaso] = useState(true);

  /* eslint-disable react-hooks/set-state-in-effect -- carrega o formulário quando chegam os dados */
  useEffect(() => {
    if (c) setF(inicial(c));
  }, [c]);
  /* eslint-enable react-hooks/set-state-in-effect */

  const salvar = useMutation({
    mutationFn: (body: CobrancaIn) => api.put<{ mensagem: string; cobranca: CobrancaOut }>(url, body),
    onSuccess: (r) => {
      toast.success(r.mensagem);
      qc.invalidateQueries({ queryKey: ["fat"] });
      qc.invalidateQueries({ queryKey: ["nfse"] });
      setPergunta(null);
      onClose();
    },
  });

  const doContrato = usaContrato ? `no contrato ${c?.contrato_titulo ?? ""}` : "no cadastro de cobrança do cliente";
  const set = <K extends keyof Form>(k: K, v: Form[K]) => setF((o) => (o ? { ...o, [k]: v } : o));

  /** Só o que mudou vai no pedido. */
  const mudancas = (): CobrancaIn | null => {
    if (!c || !f) return null;
    const ini = inicial(c);
    const b: CobrancaIn = {};
    if (tipo === "revisao" && !mesmosPagadores(f.pagadores, ini.pagadores)) b.pagadores = f.pagadores;
    if (tipo === "fatura" && f.tomador[0] && f.tomador[0].id !== ini.tomador[0]?.id) b.tomador_id = f.tomador[0].id;
    if (tipo === "revisao" && f.responsavel_id !== ini.responsavel_id) b.responsavel_id = f.responsavel_id;
    if (f.venc.modo !== ini.venc.modo || f.venc.dia !== ini.venc.dia || f.venc.data !== ini.venc.data) {
      b.vencimento_modo = f.venc.modo;
      b.vencimento_dia = f.venc.dia;
      b.vencimento_data = f.venc.data;
    }
    if (f.forma !== ini.forma) b.forma_pagamento = f.forma;
    if (f.observacao.trim() !== ini.observacao.trim()) b.observacao = f.observacao.trim() || null;
    return b;
  };

  const enviar = (e: React.FormEvent) => {
    e.preventDefault();
    if (!c || !f) return;
    const b = mudancas();
    if (!b || !Object.keys(b).length) return toast.info("Nada foi alterado.");
    const erro = (b.pagadores ? erroPagadores(b.pagadores) : null) ?? (b.vencimento_modo !== undefined ? erroVencimento(f.venc) : null);
    if (erro) return toast.error(erro);
    if (tipo === "fatura" && f.tomador.length === 0) return toast.error("Escolha o tomador.");
    const doContratoMudou = b.pagadores !== undefined || b.tomador_id !== undefined || b.responsavel_id !== undefined || b.vencimento_modo !== undefined || b.forma_pagamento !== undefined;
    const casoPossivel = b.responsavel_id !== undefined && !!c.caso_id && c.pode_caso;
    if (doContratoMudou && ((c.contrato_id && c.pode_contrato) || casoPossivel)) {
      setNoContrato(!!(c.contrato_id && c.pode_contrato));
      setNoCaso(casoPossivel);
      setPergunta(b);
      return;
    }
    salvar.mutate(b);
  };

  const travado = !!c?.tomador_travado;
  return (
    <>
      <FormDialog
        open
        onOpenChange={(o) => !o && onClose()}
        titulo={`Alterar ${c?.titulo ?? (tipo === "revisao" ? "revisão" : "fatura")}`}
        descricao={tipo === "revisao" ? "Vale para a fatura que esta revisão vai gerar." : "Vale para esta fatura; o PDF é gerado de novo."}
        largura="lg"
        salvando={salvar.isPending && !pergunta}
        onSubmit={enviar}
      >
        {q.isPending || !f || !c ? (
          <Skeleton className="h-48 rounded-xl" />
        ) : !c.editavel ? (
          <p className="rounded-lg border border-warning/40 bg-warning/10 p-3 text-sm">{c.motivo}</p>
        ) : (
          <div className="grid gap-4 sm:grid-cols-2">
            {tipo === "revisao" ? (
              <Field label="Quem paga" className="sm:col-span-2" dica={c.pagadores_proprios ? "Mudado só nesta revisão." : `Como ${doContrato}.`}>
                <PagadoresCampo
                  tomadorId={c.cliente_id ?? 0}
                  nomes={{
                    ...(c.cliente_id && c.cliente_nome ? { [c.cliente_id]: c.cliente_nome } : {}),
                    ...Object.fromEntries(c.pagadores.map((p) => [p.tomador_id, p.tomador_nome])),
                    ...Object.fromEntries((c.contrato?.pagadores ?? []).map((p) => [p.tomador_id, p.tomador_nome])),
                  }}
                  valor={f.pagadores}
                  onChange={(v) => set("pagadores", v)}
                />
              </Field>
            ) : (
              <Field label="Tomador (quem paga)" className="sm:col-span-2">
                {travado ? (
                  <div className="space-y-1.5">
                    <p className="text-sm font-medium">{c.pagadores[0]?.tomador_nome}</p>
                    <p className="flex gap-1.5 rounded-lg bg-muted/50 p-2 text-xs text-muted-foreground">
                      <Info className="mt-0.5 size-3.5 shrink-0" /> {c.motivo_tomador}
                    </p>
                  </div>
                ) : (
                  <ClientesMulti unico id="cobranca-tomador" valor={f.tomador} onChange={(v) => set("tomador", v)} />
                )}
              </Field>
            )}
            {tipo === "revisao" && (
              <Field label="Revisor (responsável)" htmlFor="cobranca-revisor" dica={c.contrato?.revisor_nome ? `No contrato: ${c.contrato.revisor_nome}` : undefined}>
                <RevisorSelect id="cobranca-revisor" valor={f.responsavel_id} onChange={(v) => set("responsavel_id", v)} vazio="Ninguém" />
              </Field>
            )}
            <Field label="Forma de pagamento" htmlFor="cobranca-forma" dica={c.contrato?.forma_pagamento ? `No contrato: ${nomeForma(c.contrato.forma_pagamento)}` : undefined}>
              <FormaPagamentoSelect
                id="cobranca-forma"
                valor={f.forma}
                onChange={(v) => set("forma", v)}
                vazio={tipo === "revisao" ? "Como no contrato" : "Não informada"}
              />
            </Field>
            <Field
              label="Vencimento"
              htmlFor="cobranca-vencimento"
              className="sm:col-span-2"
              dica={
                tipo === "revisao"
                  ? `Previsto para ${data(c.vencimento_previsto)} se aprovada hoje. No contrato: ${(c.contrato?.vencimento_texto ?? "padrão do escritório").toLowerCase()}.`
                  : `Contado a partir da emissão. No contrato: ${(c.contrato?.vencimento_texto ?? "padrão do escritório").toLowerCase()}.`
              }
            >
              <VencimentoCampo
                id="cobranca-vencimento"
                fatura
                herdaTexto={tipo === "revisao" ? `Como no contrato (${textoVencimento(c.contrato?.vencimento_modo, c.contrato?.vencimento_dia).toLowerCase()})` : undefined}
                valor={f.venc}
                onChange={(v) => set("venc", v)}
              />
            </Field>
            <Field label="Observação" htmlFor="cobranca-obs" className="sm:col-span-2" dica="Sai na fatura.">
              <Textarea id="cobranca-obs" rows={2} value={f.observacao} onChange={(e) => set("observacao", e.target.value)} />
            </Field>
            {travado && (
              <p className="text-xs text-muted-foreground sm:col-span-2">
                Com a NFS-e emitida, valores e tomador ficam como estão; vencimento, forma de pagamento e observação ainda podem mudar.
              </p>
            )}
          </div>
        )}
      </FormDialog>

      <Dialog open={!!pergunta} onOpenChange={(o) => !o && setPergunta(null)}>
        <DialogContent className="sm:max-w-md">
          <DialogHeader>
            <DialogTitle>Aplicar também no cadastro?</DialogTitle>
            <DialogDescription>
              Você mudou {resumo(pergunta)}. Quer gravar também {doContrato}, para as próximas faturas?
            </DialogDescription>
          </DialogHeader>
          <div className="space-y-2 text-sm">
            {c?.contrato_id && c.pode_contrato && (
              <label className="flex items-center gap-2">
                <Checkbox checked={noContrato} onCheckedChange={(v) => setNoContrato(!!v)} />
                {usaContrato ? `Contrato ${c.contrato_titulo}` : "Cobrança do cliente"}
              </label>
            )}
            {pergunta?.responsavel_id !== undefined && c?.caso_id && c.pode_caso && (
              <label className="flex items-center gap-2">
                <Checkbox checked={noCaso} onCheckedChange={(v) => setNoCaso(!!v)} />
                Revisor também no caso {c.caso_titulo}
              </label>
            )}
            {pergunta?.vencimento_modo === "data" && (
              <p className="text-xs text-muted-foreground">A data específica de vencimento vale só para esta fatura.</p>
            )}
          </div>
          <DialogFooter>
            <Button variant="outline" disabled={salvar.isPending} onClick={() => pergunta && salvar.mutate(pergunta)}>
              Só nesta fatura
            </Button>
            <Button
              disabled={salvar.isPending || (!noContrato && !noCaso)}
              onClick={() => pergunta && salvar.mutate({ ...pergunta, aplicar_contrato: noContrato && !!c?.pode_contrato && !!c?.contrato_id, aplicar_caso: noCaso && pergunta.responsavel_id !== undefined && !!c?.caso_id })}
            >
              {salvar.isPending && <Loader2 className="animate-spin" />}
              {noContrato ? (usaContrato ? "Também no contrato" : "Também no cliente") : "Também no caso"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  );
}

function resumo(b: CobrancaIn | null): string {
  if (!b) return "";
  const itens = [
    (b.pagadores !== undefined || b.tomador_id !== undefined) && "quem paga",
    b.responsavel_id !== undefined && "o revisor",
    b.vencimento_modo !== undefined && "o vencimento",
    b.forma_pagamento !== undefined && "a forma de pagamento",
  ].filter(Boolean) as string[];
  return itens.length > 1 ? `${itens.slice(0, -1).join(", ")} e ${itens[itens.length - 1]}` : (itens[0] ?? "a cobrança");
}
