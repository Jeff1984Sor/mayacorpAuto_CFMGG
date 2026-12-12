"use client";

import { useQuery } from "@tanstack/react-query";
import { ChevronRight, FilePlus2, FileSignature, Pencil, PencilLine } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { StatusBadge } from "@/components/mayacorp/status-badge";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { nomeEmissora, useEmissoras } from "@/hooks/use-nfse";
import { Skeleton } from "@/components/ui/skeleton";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { nomeForma, textoVencimento } from "@/lib/cobranca";
import { garantirContratoDoCliente, lerContratoDoCliente, useUsaContrato } from "@/lib/contrato";
import { type ContratoOut, nomesRevisores, textoPagadores } from "@/lib/faturamento";
import { data } from "@/lib/format";
import { cn } from "@/lib/utils";

import { AlterarContratosLote } from "./contratos-lote";
import { ContratoDialog } from "./dialogos";
import { RegrasCobranca } from "./regras";

/**
 * Aba "Cobrança" no cadastro do cliente, para o escritório que trabalha sem contratos (Configurações › Faturamento):
 * as regras de cobrança, quem paga, a empresa emissora e a tabela de preço ficam direto no cliente.
 */
export function CobrancaDoCliente({ tomadorId, vazioTexto }: { tomadorId: number; /** lista de regras vazia */ vazioTexto?: string }) {
  const { pode } = useAuth();
  const podeEditar = pode("contratos.editar");
  const podeCriar = pode("casos.editar");
  const [editar, setEditar] = useState(false);
  const emissoras = useEmissoras();
  const q = useQuery({
    queryKey: ["fat", "contratos", "do-cliente-unico", tomadorId, podeCriar],
    queryFn: async () => (await lerContratoDoCliente(tomadorId)) ?? (podeCriar ? garantirContratoDoCliente(tomadorId) : null),
  });
  const c = q.data;
  const emissora = (emissoras.data ?? []).find((e) => e.id === c?.emissora_id);
  if (q.isPending) return <Skeleton className="h-32 rounded-xl" />;
  if (!c)
    return (
      <div className="rounded-xl border border-dashed p-8 text-center">
        <FileSignature className="mx-auto size-7 text-muted-foreground/60" />
        <p className="mt-2 font-medium">Cobrança ainda não definida</p>
        <p className="text-sm text-muted-foreground">Quem cadastra casos define aqui como este cliente é cobrado.</p>
      </div>
    );
  const resumo: [string, string][] = [
    ["Quem paga", textoPagadores(c.pagadores) ?? "O próprio cliente"],
    ["Empresa emissora", emissora ? nomeEmissora(emissora) : "Padrão"],
    ["Tabela de preço", c.tabela_preco_nome ?? "Nenhuma"],
    ["Vencimento", textoVencimento(c.vencimento_modo, c.vencimento_dia)],
    ["Forma de pagamento", nomeForma(c.forma_pagamento) ?? "Não informada"],
    ["Revisor", nomesRevisores(c) || "Quem enviar"],
  ];
  return (
    // o diálogo é um portal, mas o submit dele sobe pela árvore do React até o formulário do cliente
    <div className="space-y-4" onSubmit={(e) => e.stopPropagation()}>
      <div className="flex flex-wrap items-center gap-x-6 gap-y-2 rounded-xl border bg-muted/30 px-4 py-3">
        {resumo.map(([rotulo, valor]) => (
          <div key={rotulo} className="min-w-0">
            <p className="text-[11px] text-muted-foreground">{rotulo}</p>
            <p className="truncate text-sm font-medium">{valor}</p>
          </div>
        ))}
        {podeEditar && (
          <Button type="button" size="sm" variant="outline" className="ml-auto" onClick={() => setEditar(true)}>
            <Pencil /> Alterar
          </Button>
        )}
      </div>
      <RegrasCobranca
        contratoId={c.id}
        vazioTexto={vazioTexto ?? "Defina como este cliente é cobrado: valor fixo, mensalidade recorrente ou por hora. Um caso pode ter regra própria."}
      />
      <ContratoDialog open={editar} onOpenChange={setEditar} contrato={c} simples />
    </div>
  );
}

/** Aba "Contratos" no cadastro do cliente. */
export function ContratosDoCliente({ tomadorId }: { tomadorId: number }) {
  const router = useRouter();
  const { pode } = useAuth();
  const podeEditar = pode("contratos.editar");
  const usaContrato = useUsaContrato();
  const [novo, setNovo] = useState(false);
  const [sel, setSel] = useState<Set<number>>(new Set());
  const [lote, setLote] = useState(false);
  const q = useQuery({ queryKey: ["fat", "contratos", "cliente", tomadorId], queryFn: () => api.get<ContratoOut[]>("/faturamento/contratos", { tomador_id: tomadorId }) });
  const lista = q.data ?? [];
  // alteração em lote: só com a figura do contrato (sem ela o cliente tem um contrato só, na aba Cobrança)
  const emLote = podeEditar && usaContrato && lista.length > 1;
  const marcados = lista.filter((c) => sel.has(c.id));
  const todos = marcados.length > 0 && marcados.length === lista.length;
  const marcar = (id: number, v: boolean) =>
    setSel((s) => {
      const n = new Set(s);
      if (v) n.add(id);
      else n.delete(id);
      return n;
    });
  return (
    // o diálogo é um portal, mas o submit dele sobe pela árvore do React até o formulário do cliente
    <div onSubmit={(e) => e.stopPropagation()}>
      {q.isPending ? (
        <Skeleton className="h-32 rounded-xl" />
      ) : lista.length === 0 ? (
        <div className="rounded-xl border border-dashed p-8 text-center">
          <FileSignature className="mx-auto size-7 text-muted-foreground/60" />
          <p className="mt-2 font-medium">Nenhum contrato com este cliente</p>
          <p className="text-sm text-muted-foreground">O contrato define como o cliente é cobrado: valor fixo, mensalidade ou horas.</p>
          {podeEditar && (
            <Button type="button" className="mt-4" onClick={() => setNovo(true)}>
              <FilePlus2 /> Novo contrato
            </Button>
          )}
        </div>
      ) : (
        <div className="space-y-3">
          {podeEditar && (
            <div className="flex flex-wrap items-center justify-end gap-2">
              {emLote && (
                <label className="mr-auto flex items-center gap-2 pl-3 text-sm text-muted-foreground">
                  <Checkbox
                    checked={todos}
                    indeterminate={marcados.length > 0 && !todos}
                    onCheckedChange={(v) => setSel(v ? new Set(lista.map((c) => c.id)) : new Set())}
                    aria-label="Selecionar todos os contratos"
                  />
                  {marcados.length ? `${marcados.length} selecionado(s)` : "Selecionar todos"}
                </label>
              )}
              {emLote && marcados.length > 0 && (
                <Button type="button" size="sm" variant="outline" onClick={() => setLote(true)}>
                  <PencilLine /> Alterar selecionados
                </Button>
              )}
              <Button type="button" size="sm" onClick={() => setNovo(true)}>
                <FilePlus2 /> Novo contrato
              </Button>
            </div>
          )}
          <ul className="divide-y rounded-xl border">
            {lista.map((c) => (
              <li key={c.id} className={cn("flex items-center", sel.has(c.id) && "bg-brand/5")}>
                {emLote && (
                  <span className="pl-3">
                    <Checkbox checked={sel.has(c.id)} onCheckedChange={(v) => marcar(c.id, !!v)} aria-label={`Selecionar contrato #${c.numero}`} />
                  </span>
                )}
                <Link href={`/faturamento/contratos/${c.id}`} className="flex min-w-0 flex-1 items-center gap-3 px-3 py-2.5 transition hover:bg-accent/40">
                  <span className="font-mono text-xs text-muted-foreground">#{c.numero}</span>
                  <span className="min-w-0 flex-1">
                    <span className="block truncate text-sm font-medium">{c.nome}</span>
                    <span className="block text-xs text-muted-foreground">
                      {c.qtd_casos} caso(s) · {c.qtd_regras} regra(s){c.data_inicio && ` · desde ${data(c.data_inicio)}`}
                      {c.vencimento_modo && ` · vence: ${textoVencimento(c.vencimento_modo, c.vencimento_dia).toLowerCase()}`}
                      {c.forma_pagamento && ` · ${nomeForma(c.forma_pagamento)}`}
                      {c.revisor_nome && ` · ${c.revisores?.length ? "revisores" : "revisor"}: ${nomesRevisores(c)}`}
                      {textoPagadores(c.pagadores) && ` · ${textoPagadores(c.pagadores)}`}
                    </span>
                  </span>
                  <StatusBadge status={c.ativo ? "ativo" : "descartado"} label={c.ativo ? "Ativo" : "Encerrado"} />
                  <ChevronRight className="size-4 text-muted-foreground" />
                </Link>
              </li>
            ))}
          </ul>
        </div>
      )}
      <ContratoDialog open={novo} onOpenChange={setNovo} tomadorId={tomadorId} onSalvo={(c) => router.push(`/faturamento/contratos/${c.id}`)} />
      {emLote && (
        <AlterarContratosLote
          open={lote}
          onOpenChange={setLote}
          contratos={marcados}
          tomadorId={tomadorId}
          tomadorNome={lista[0]?.tomador_nome}
          onFeito={() => setSel(new Set())}
        />
      )}
    </div>
  );
}
