"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { toast } from "sonner";

import { FormaPagamentoSelect, RevisorSelect, VencimentoCampo } from "@/components/faturamento/cobranca-campos";
import { TabelaPrecoSelect } from "@/components/faturamento/dialogos";
import { erroPagadores, PagadoresCampo } from "@/components/faturamento/pagadores";
import { NativeSelect } from "@/components/mayacorp/form";
import { FormDialog } from "@/components/mayacorp/form-dialog";
import { Input } from "@/components/ui/input";
import { Switch } from "@/components/ui/switch";
import { Textarea } from "@/components/ui/textarea";
import { nomeEmissora, useEmissoras } from "@/hooks/use-nfse";
import { api } from "@/lib/api";
import { type CamposLote, erroVencimento, type LoteContratosOut, type Vencimento } from "@/lib/cobranca";
import type { ContratoOut, PagadorIn } from "@/lib/faturamento";
import { cn } from "@/lib/utils";

type Campo = "emissora" | "tabela" | "vencimento" | "forma" | "revisor" | "fim" | "ativo" | "observacao" | "pagadores";

const ROTULOS: Record<Campo, string> = {
  pagadores: "Quem paga",
  emissora: "Empresa emissora",
  tabela: "Tabela de preço",
  vencimento: "Vencimento da fatura",
  forma: "Forma de pagamento",
  revisor: "Revisor principal",
  fim: "Data de fim",
  ativo: "Situação",
  observacao: "Observação",
};

/** Linha do popup: o interruptor "alterar este campo" e, ligado, o campo. Desligado, cada contrato fica como está. */
function Linha({ campo, ligado, onLigar, children }: { campo: Campo; ligado: boolean; onLigar: (v: boolean) => void; children: React.ReactNode }) {
  return (
    <div className={cn("rounded-lg border px-3 py-2.5 transition", ligado ? "border-brand/40 bg-brand/5" : "bg-muted/20")}>
      <label className="flex items-center justify-between gap-3 text-sm font-medium">
        {ROTULOS[campo]}
        <span className="flex items-center gap-2 text-xs font-normal text-muted-foreground">
          {ligado ? "Alterar" : "Manter como está"}
          <Switch checked={ligado} onCheckedChange={onLigar} aria-label={`Alterar ${ROTULOS[campo].toLowerCase()}`} />
        </span>
      </label>
      {ligado && <div className="mt-2">{children}</div>}
    </div>
  );
}

/** Alterar contratos selecionados (aba Contratos do cliente): só os campos ligados mudam, em todos de uma vez. */
export function AlterarContratosLote({
  contratos,
  tomadorId,
  tomadorNome,
  open,
  onOpenChange,
  onFeito,
}: {
  contratos: ContratoOut[];
  tomadorId: number;
  tomadorNome?: string;
  open: boolean;
  onOpenChange: (o: boolean) => void;
  onFeito?: () => void;
}) {
  const qc = useQueryClient();
  const emissoras = useEmissoras();
  const [lig, setLig] = useState<Set<Campo>>(new Set());
  const [emissora, setEmissora] = useState<number | null>(null);
  const [tabela, setTabela] = useState<number | null>(null);
  const [venc, setVenc] = useState<Vencimento>({ modo: null, dia: null, data: null });
  const [forma, setForma] = useState<string | null>(null);
  const [revisor, setRevisor] = useState<number | null>(null);
  const [fim, setFim] = useState<string | null>(null);
  const [ativo, setAtivo] = useState(true);
  const [obs, setObs] = useState("");
  const [pagadores, setPagadores] = useState<PagadorIn[]>([]);

  /* eslint-disable react-hooks/set-state-in-effect -- limpa o formulário ao abrir */
  useEffect(() => {
    if (!open) return;
    setLig(new Set());
    setEmissora(null);
    setTabela(null);
    setVenc({ modo: null, dia: null, data: null });
    setForma(null);
    setRevisor(null);
    setFim(null);
    setAtivo(true);
    setObs("");
    setPagadores([]);
  }, [open]);
  /* eslint-enable react-hooks/set-state-in-effect */

  const ligar = (c: Campo) => (v: boolean) =>
    setLig((s) => {
      const n = new Set(s);
      if (v) n.add(c);
      else n.delete(c);
      return n;
    });
  const nomes: Record<number, string> = {
    ...(tomadorNome ? { [tomadorId]: tomadorNome } : {}),
    ...Object.fromEntries(contratos.flatMap((c) => c.pagadores.map((p) => [p.tomador_id, p.tomador_nome]))),
  };

  const salvar = useMutation({
    mutationFn: () => {
      const campos: CamposLote = {};
      if (lig.has("emissora")) campos.emissora_id = emissora;
      if (lig.has("tabela")) campos.tabela_preco_id = tabela;
      if (lig.has("vencimento")) {
        campos.vencimento_modo = venc.modo || null;
        campos.vencimento_dia = venc.dia;
      }
      if (lig.has("forma")) campos.forma_pagamento = forma;
      if (lig.has("revisor")) campos.revisor_id = revisor;
      if (lig.has("fim")) campos.data_fim = fim;
      if (lig.has("ativo")) campos.ativo = ativo;
      if (lig.has("observacao")) campos.observacao = obs.trim() || null;
      if (lig.has("pagadores")) campos.pagadores = pagadores;
      return api.post<LoteContratosOut>("/faturamento/contratos/alterar-lote", { ids: contratos.map((c) => c.id), campos });
    },
    onSuccess: (r) => {
      toast.success(r.mensagem, {
        description: r.contratos
          .filter((c) => c.mudancas.length)
          .slice(0, 6)
          .map((c) => `#${c.numero}: ${c.mudancas.join(", ")}`)
          .join(" · "),
      });
      qc.invalidateQueries({ queryKey: ["fat"] });
      onFeito?.();
      onOpenChange(false);
    },
  });

  const emissorasAtivas = (emissoras.data ?? []).filter((e) => e.ativa);
  return (
    <FormDialog
      open={open}
      onOpenChange={onOpenChange}
      titulo={`Alterar ${contratos.length} contrato(s)`}
      descricao="Ligue só o que quer mudar: o valor escolhido vale para todos os selecionados. O que ficar desligado continua como está em cada contrato."
      largura="lg"
      salvando={salvar.isPending}
      rotuloSalvar={lig.size ? `Alterar ${lig.size} campo(s)` : "Alterar"}
      onSubmit={(e) => {
        e.preventDefault();
        if (!lig.size) return toast.error("Ligue ao menos um campo para alterar.");
        const erro =
          (lig.has("pagadores") ? erroPagadores(pagadores) : null) ?? (lig.has("vencimento") ? erroVencimento(venc) : null);
        if (erro) return toast.error(erro);
        salvar.mutate();
      }}
    >
      <div className="space-y-2">
        <p className="line-clamp-2 text-xs text-muted-foreground" title={contratos.map((c) => `#${c.numero} ${c.nome}`).join(" · ")}>
          {contratos
            .slice(0, 6)
            .map((c) => `#${c.numero} ${c.nome}`)
            .join(" · ")}
          {contratos.length > 6 && ` · e mais ${contratos.length - 6}`}
        </p>
        <Linha campo="pagadores" ligado={lig.has("pagadores")} onLigar={ligar("pagadores")}>
          <PagadoresCampo tomadorId={tomadorId} nomes={nomes} valor={pagadores} onChange={setPagadores} />
          <p className="mt-1 text-[11px] text-muted-foreground">Substitui a lista de pagadores de todos os selecionados.</p>
        </Linha>
        <Linha campo="emissora" ligado={lig.has("emissora")} onLigar={ligar("emissora")}>
          <NativeSelect aria-label="Empresa emissora" value={emissora ?? ""} onChange={(e) => setEmissora(e.target.value ? Number(e.target.value) : null)}>
            <option value="">Padrão</option>
            {emissorasAtivas.map((e) => (
              <option key={e.id} value={e.id}>
                {nomeEmissora(e)}
              </option>
            ))}
          </NativeSelect>
        </Linha>
        <Linha campo="tabela" ligado={lig.has("tabela")} onLigar={ligar("tabela")}>
          <TabelaPrecoSelect id="lote-tabela" valor={tabela} onChange={setTabela} vazio="Nenhuma" />
        </Linha>
        <Linha campo="vencimento" ligado={lig.has("vencimento")} onLigar={ligar("vencimento")}>
          <VencimentoCampo id="lote-vencimento" valor={venc} onChange={setVenc} />
        </Linha>
        <Linha campo="forma" ligado={lig.has("forma")} onLigar={ligar("forma")}>
          <FormaPagamentoSelect id="lote-forma" valor={forma} onChange={setForma} />
        </Linha>
        <Linha campo="revisor" ligado={lig.has("revisor")} onLigar={ligar("revisor")}>
          <RevisorSelect id="lote-revisor" valor={revisor} onChange={setRevisor} />
        </Linha>
        <Linha campo="fim" ligado={lig.has("fim")} onLigar={ligar("fim")}>
          <Input type="date" aria-label="Data de fim" className="w-44" value={fim ?? ""} onChange={(e) => setFim(e.target.value || null)} />
        </Linha>
        <Linha campo="ativo" ligado={lig.has("ativo")} onLigar={ligar("ativo")}>
          <NativeSelect aria-label="Situação" value={ativo ? "1" : "0"} onChange={(e) => setAtivo(e.target.value === "1")}>
            <option value="1">Ativo</option>
            <option value="0">Encerrado</option>
          </NativeSelect>
        </Linha>
        <Linha campo="observacao" ligado={lig.has("observacao")} onLigar={ligar("observacao")}>
          <Textarea rows={2} aria-label="Observação" value={obs} onChange={(e) => setObs(e.target.value)} placeholder="Vazio apaga a observação" />
        </Linha>
      </div>
    </FormDialog>
  );
}
