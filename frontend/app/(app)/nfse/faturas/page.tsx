"use client";

import { useQuery } from "@tanstack/react-query";
import { AlarmClock, CheckCircle2, CircleSlash, Download, FolderDown, Loader2, ReceiptText, Wallet, X } from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { toast } from "sonner";

import { AnimatedNumber } from "@/components/mayacorp/animated-number";
import { Mono } from "@/components/mayacorp/brand";
import { Pagination, SearchInput, TableCard, TableSkeleton, Toolbar, linhaClicavel } from "@/components/mayacorp/data-table";
import { EmptyState } from "@/components/mayacorp/empty-state";
import { PageHeader } from "@/components/mayacorp/page-header";
import { Pill, StatusBadge } from "@/components/mayacorp/status-badge";
import { GerarBoletosBotao } from "@/components/boletos/gerar-lote";
import { useEmitirNfse } from "@/components/faturamento/emitir";
import { AcoesNfse } from "@/components/faturamento/acoes-nfse";
import { BotaoEmailFatura } from "@/components/email/enviar-nota";
import { BaixaRecebimentosLote, type FaturaParaBaixa } from "@/components/faturamento/baixa-lote";
import { type ClienteEscolhido, ClientesMulti } from "@/components/faturamento/clientes-multi";
import { FiltroDocumento, type TipoDocumento } from "@/components/faturamento/filtro-documento";
import { useZipFaturas } from "@/components/nfse/acoes-fatura";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { usePaginado } from "@/hooks/use-paginado";
import { api } from "@/lib/api";
import { useUsaContrato } from "@/lib/contrato";
import { salvarNaRede } from "@/lib/salvar-na-rede";
import { useAuth } from "@/lib/auth";
import { useRecurso } from "@/lib/recursos";
import { data, documento, moeda, numero, toNum } from "@/lib/format";
import type { FaturaOut, ResumoFaturas, SituacaoFatura } from "@/lib/types";
import { cn } from "@/lib/utils";
import { ThOrdem } from "@/components/mayacorp/ordem";

const CARDS: { s: SituacaoFatura; l: string; i: React.ComponentType<{ className?: string }>; tom: string }[] = [
  { s: "aberta", l: "Emitidas", i: Wallet, tom: "bg-brand/12 text-info-ink" },
  { s: "vencida", l: "Vencidas", i: AlarmClock, tom: "bg-danger/10 text-danger-ink" },
  { s: "paga", l: "Pagas", i: CheckCircle2, tom: "bg-success/10 text-success-ink" },
  { s: "cancelada", l: "Canceladas", i: CircleSlash, tom: "bg-muted text-muted-foreground" },
];

export default function FaturasPage() {
  const usaContrato = useUsaContrato();
  const router = useRouter();
  const lista = usePaginado<FaturaOut>("faturas", "/nfse/faturas", {}, 25);

  const zip = useZipFaturas();
  const emitir = useEmitirNfse();
  const { pode } = useAuth();
  const temBoletos = useRecurso("boletos"); // Boletos no plano do escritório
  const podeEmitir = pode("nfse_emissao.emitir");
  const podeEmail = pode("nfse_notas.enviar_email");
  const tipo = ((lista.filtros.tipo as string | undefined) ?? "") as TipoDocumento;
  const resumo = useQuery({
    queryKey: ["faturas-resumo", tipo, lista.filtros.tomador_id ?? null],
    queryFn: () =>
      api.get<ResumoFaturas>("/nfse/faturas/resumo", {
        tipo: tipo || undefined,
        tomador_id: (lista.filtros.tomador_id as number | undefined) ?? undefined,
      }),
  });
  const [sel, setSel] = useState<Set<number>>(new Set());
  const [baixaLote, setBaixaLote] = useState<FaturaParaBaixa[]>([]);
  const [salvandoRede, setSalvandoRede] = useState(false);
  const [clienteSel, setClienteSel] = useState<ClienteEscolhido[]>([]);
  const situacao = (lista.filtros.situacao as SituacaoFatura | undefined) ?? null;
  const { setFiltro } = lista;

  // ?lote=ID / ?situacao= vindos do lote e do painel
  useEffect(() => {
    const u = new URLSearchParams(window.location.search);
    const l = u.get("lote");
    const sit = u.get("situacao");
    if (l) setFiltro("lote_id", Number(l));
    if (sit && ["aberta", "vencida", "paga", "cancelada"].includes(sit)) setFiltro("situacao", sit);
    // eslint-disable-next-line react-hooks/exhaustive-deps -- leitura única da URL
  }, []);

  const marcar = (id: number, v: boolean) =>
    setSel((s) => {
      const n = new Set(s);
      if (v) n.add(id);
      else n.delete(id);
      return n;
    });
  const todos = lista.itens.length > 0 && lista.itens.every((f) => sel.has(f.id));
  const alguns = lista.itens.some((f) => sel.has(f.id));
  const filtrando = !!(
    lista.q || situacao || lista.filtros.de || lista.filtros.ate || lista.filtros.lote_id || tipo || lista.filtros.sem_nfse ||
    lista.filtros.tomador_id
  );
  const emitiveis = lista.itens.filter((f) => sel.has(f.id) && f.pode_emitir_nfse).map((f) => f.id);
  // abertas (ou vencidas) selecionadas nesta página: as que podem receber baixa
  const abertasSel: FaturaParaBaixa[] = lista.itens
    .filter((f) => sel.has(f.id) && (f.situacao === "aberta" || f.situacao === "vencida"))
    .map((f) => ({ id: f.id, codigo: f.codigo, cliente: f.tomador_nome, vencimento: f.data_vencimento, valor: toNum(f.valor_liquido ?? f.total) }));

  return (
    <div>
      <PageHeader
        titulo="Faturas"
        icone={ReceiptText}
        migalhas={[{ label: "NFS-e", href: "/nfse" }, { label: "Faturas" }]}
      />

      <div className="mb-5 grid grid-cols-2 gap-3 lg:grid-cols-4">
        {CARDS.map((c, i) => {
          const r = resumo.data?.[c.s];
          const on = situacao === c.s;
          return (
            <motion.button
              key={c.s}
              type="button"
              initial={{ opacity: 0, y: 8 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ delay: i * 0.05 }}
              onClick={() => lista.setFiltro("situacao", on ? undefined : c.s)}
              className={cn(
                "card-surface flex items-start gap-3 p-4 text-left transition-all hover:-translate-y-0.5",
                on && "ring-2 ring-brand",
              )}
            >
              <span className={cn("grid size-10 shrink-0 place-items-center rounded-xl", c.tom)}>
                <c.i className="size-5" />
              </span>
              <span className="min-w-0">
                <span className="block text-[13px] text-muted-foreground">{c.l}</span>
                {r ? (
                  <>
                    <AnimatedNumber value={r.valor} format={(n) => moeda(n)} className="block truncate text-lg font-semibold num" />
                    <span className="text-xs text-muted-foreground">
                      <span className="num">{numero(r.qtd)}</span> fatura(s)
                    </span>
                  </>
                ) : (
                  <Skeleton className="mt-1 h-6 w-24" />
                )}
              </span>
            </motion.button>
          );
        })}
      </div>

      <TableCard>
        <Toolbar>
          <SearchInput value={lista.q} onChange={lista.setQ} placeholder="Cliente, caso, nº da fatura, NFS-e ou CPF/CNPJ" className="sm:w-96" />
          <div className="flex flex-wrap items-center gap-2">
            {lista.filtros.lote_id ? (
              <button
                type="button"
                onClick={() => lista.setFiltro("lote_id", undefined)}
                className="inline-flex h-8 items-center gap-1 rounded-lg bg-brand/10 px-2.5 text-xs font-medium text-info-ink"
              >
                Lote #{String(lista.filtros.lote_id).padStart(4, "0")} <X className="size-3" />
              </button>
            ) : null}
            <FiltroDocumento valor={tipo} onChange={(v) => lista.setFiltro("tipo", v || undefined)} />
            <div className="w-64">
              <ClientesMulti
                unico
                id="faturas-cliente"
                valor={clienteSel}
                onChange={(v) => {
                  setClienteSel(v);
                  lista.setFiltro("tomador_id", v[0]?.id);
                }}
              />
            </div>
            <label className="flex h-9 items-center gap-1.5 rounded-lg border px-2.5 text-xs">
              <Checkbox checked={!!lista.filtros.sem_nfse} onCheckedChange={(v) => lista.setFiltro("sem_nfse", v ? true : undefined)} aria-label="Só sem NFS-e" /> Sem NFS-e
            </label>
            <Input type="date" value={String(lista.filtros.de ?? "")} onChange={(e) => lista.setFiltro("de", e.target.value)} className="h-9 w-38" aria-label="De" />
            <span className="text-xs text-muted-foreground">até</span>
            <Input type="date" value={String(lista.filtros.ate ?? "")} onChange={(e) => lista.setFiltro("ate", e.target.value)} className="h-9 w-38" aria-label="Até" />
          </div>
        </Toolbar>
        {lista.isPending ? (
          <TableSkeleton colunas={8} />
        ) : lista.itens.length === 0 ? (
          <EmptyState
            icone={ReceiptText}
            titulo={filtrando ? "Nenhuma fatura encontrada" : "Nenhuma fatura ainda"}
            descricao={filtrando ? "Ajuste a busca ou os filtros." : "Cada NFS-e emitida ganha automaticamente sua Nota de Honorários."}
          />
        ) : (
          <div className="overflow-x-auto">
            <table data-ordem-servidor className="w-full text-sm">
              <thead className="border-b bg-muted/40 text-left text-xs text-muted-foreground">
                <tr>
                  <th className="w-10 px-4 py-2.5">
                    <Checkbox
                      checked={todos}
                      indeterminate={!todos && alguns}
                      onCheckedChange={(v) => lista.itens.forEach((f) => marcar(f.id, !!v))}
                      aria-label="Selecionar página"
                    />
                  </th>
                  <ThOrdem campo="codigo" ordem={lista.ordem} onOrdem={lista.ordenar} className="px-3 py-2.5 font-medium">Fatura</ThOrdem>
                  <ThOrdem campo="nfse_numero" ordem={lista.ordem} onOrdem={lista.ordenar} className="hidden px-3 py-2.5 font-medium md:table-cell">NFS-e</ThOrdem>
                  <ThOrdem campo="tomador_nome" ordem={lista.ordem} onOrdem={lista.ordenar} className="px-3 py-2.5 font-medium">Cliente</ThOrdem>
                  <ThOrdem campo="data_emissao" ordem={lista.ordem} onOrdem={lista.ordenar} className="hidden px-3 py-2.5 font-medium lg:table-cell">Emissão</ThOrdem>
                  <ThOrdem campo="data_vencimento" ordem={lista.ordem} onOrdem={lista.ordenar} className="px-3 py-2.5 font-medium">Vencimento</ThOrdem>
                  <ThOrdem campo="total" ordem={lista.ordem} onOrdem={lista.ordenar} className="px-3 py-2.5 text-right font-medium">Valor bruto</ThOrdem>
                  <th className="px-3 py-2.5 text-right font-medium" title="Valor bruto menos as retenções federais da nota (IR, PIS, COFINS, CSLL)">
                    Valor líquido
                  </th>
                  <ThOrdem campo="situacao" ordem={lista.ordem} onOrdem={lista.ordenar} className="px-3 py-2.5 font-medium">Situação</ThOrdem>
                  <th className="w-10 px-2 py-2.5" aria-label="Enviar por e-mail" />
                </tr>
              </thead>
              <tbody className="divide-y">
                {lista.itens.map((f) => (
                  <tr key={f.id} className={linhaClicavel} onClick={() => router.push(`/nfse/faturas/${f.id}`)}>
                    <td className="px-4 py-3" onClick={(e) => e.stopPropagation()}>
                      <Checkbox checked={sel.has(f.id)} onCheckedChange={(v) => marcar(f.id, !!v)} aria-label={`Selecionar ${f.codigo}`} />
                    </td>
                    <td className="px-3 py-3 font-semibold whitespace-nowrap">
                      <Pill tom={f.tipo === "despesas" ? "info" : "brand"} className="mr-1.5">
                        {f.tipo === "despesas" ? "ND" : "NH"}
                      </Pill>
                      <Mono>{f.codigo}</Mono>
                      {f.simulada && (
                        <Pill tom="warning" className="ml-1.5">
                          Simulação
                        </Pill>
                      )}
                    </td>
                    <td className="hidden px-3 py-3 text-muted-foreground md:table-cell" onClick={(e) => f.pode_emitir_nfse && e.stopPropagation()}>
                      {f.nfse_numero && f.nfse_id ? (
                        <div>
                          <Mono>{f.nfse_numero}</Mono>
                          <div className="-ml-1.5">
                            <AcoesNfse nfseId={f.nfse_id} numero={f.nfse_numero} link={f.nfse_link} />
                          </div>
                        </div>
                      ) : f.nfse_numero ? (
                        <Mono>{f.nfse_numero}</Mono>
                      ) : f.pode_emitir_nfse && podeEmitir ? (
                        <Button size="xs" variant="outline" onClick={() => emitir.mutate([f.id])} disabled={emitir.isPending}>
                          <ReceiptText /> Emitir NFS-e
                        </Button>
                      ) : (
                        <span className="text-xs">{f.tipo === "despesas" ? "—" : "Sem NFS-e"}</span>
                      )}
                    </td>
                    <td className="max-w-60 px-3 py-3">
                      <p className="truncate">{f.tomador_nome}</p>
                      {f.caso_titulo && (
                        <p className="truncate text-xs text-foreground/80" title={f.caso_titulo}>
                          {f.caso_titulo}
                        </p>
                      )}
                      <p className="truncate text-[11px] text-muted-foreground">
                        <span className="num">{documento(f.tomador_doc)}</span>
                        {usaContrato && f.contrato_nome && ` · ${f.contrato_nome}`}
                      </p>
                    </td>
                    <td className="hidden px-3 py-3 text-muted-foreground lg:table-cell">
                      <Mono>{data(f.data_emissao)}</Mono>
                    </td>
                    <td className={cn("px-3 py-3", f.situacao === "vencida" ? "font-medium text-danger-ink" : "text-muted-foreground")}>
                      <Mono>{data(f.data_vencimento)}</Mono>
                    </td>
                    <td className="px-3 py-3 text-right whitespace-nowrap">
                      <Mono>{moeda(f.total)}</Mono>
                    </td>
                    <td className="px-3 py-3 text-right whitespace-nowrap">
                      <Mono>{moeda(f.valor_liquido ?? f.total)}</Mono>
                      {toNum(f.retencoes ?? 0) > 0 && (
                        <span className="block text-[11px] text-muted-foreground" title="Retenções federais da nota">
                          − {moeda(f.retencoes ?? 0)} retidos
                        </span>
                      )}
                      {toNum(f.gross_up ?? 0) > 0 && (
                        <span className="block text-[11px] text-info-ink" title="Gross up: o líquido é o valor lançado; a fatura e a nota foram ao bruto">
                          gross up + {moeda(f.gross_up ?? 0)}
                        </span>
                      )}
                    </td>
                    <td className="px-3 py-3">
                      <StatusBadge status={f.situacao} />
                      {f.pago_em && <p className="mt-0.5 text-[11px] text-muted-foreground num">em {data(f.pago_em)}</p>}
                    </td>
                    <td className="w-10 px-2 py-3">
                      {podeEmail && f.situacao !== "cancelada" && <BotaoEmailFatura faturaId={f.id} codigo={f.codigo} />}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <Pagination pagina={lista.pagina} porPagina={lista.porPagina} total={lista.total} onChange={lista.setPagina} />
      </TableCard>

      <AnimatePresence>
        {sel.size > 0 && (
          <motion.div
            initial={{ y: 80, opacity: 0 }}
            animate={{ y: 0, opacity: 1 }}
            exit={{ y: 80, opacity: 0 }}
            className="fixed inset-x-0 bottom-5 z-30 flex justify-center px-4 lg:pl-(--sb)"
          >
            <div className="flex items-center gap-2 rounded-2xl bg-dark-maya p-2 pl-4 text-white shadow-2xl ring-1 ring-white/10">
              <span className="text-sm">
                <strong className="num">{numero(sel.size)}</strong> selecionada(s)
              </span>
              <Button size="sm" className="bg-white text-navy hover:bg-white/90" onClick={() => zip.mutate({ ids: [...sel] })} disabled={zip.isPending}>
                {zip.isPending ? <Loader2 className="animate-spin" /> : <Download />} Baixar PDFs (ZIP)
              </Button>
              <Button
                size="sm"
                variant="ghost"
                className="text-white hover:bg-white/10 hover:text-white"
                disabled={salvandoRede}
                title="Grava a NH e a NF na pasta de cada caso, dentro da pasta da rede que você escolher"
                onClick={() => {
                  setSalvandoRede(true);
                  salvarNaRede([...sel])
                    .catch((e: Error) => toast.error(e.message))
                    .finally(() => setSalvandoRede(false));
                }}
              >
                {salvandoRede ? <Loader2 className="animate-spin" /> : <FolderDown />} Salvar na Rede
              </Button>
              {podeEmitir && emitiveis.length > 0 && (
                <Button size="sm" variant="ghost" className="text-white hover:bg-white/10 hover:text-white" onClick={() => emitir.mutate(emitiveis)} disabled={emitir.isPending}>
                  {emitir.isPending ? <Loader2 className="animate-spin" /> : <ReceiptText />} Emitir NFS-e ({emitiveis.length})
                </Button>
              )}
              {pode("faturas.baixar") && abertasSel.length > 0 && (
                <Button size="sm" variant="ghost" className="text-white hover:bg-white/10 hover:text-white" onClick={() => setBaixaLote(abertasSel)}>
                  <Wallet /> Dar baixa ({abertasSel.length})
                </Button>
              )}
              {temBoletos && pode("boletos.editar") && (
                <GerarBoletosBotao faturaIds={[...sel]} onConcluido={() => setSel(new Set())} className="text-white hover:bg-white/10 hover:text-white" />
              )}
              <Button size="icon-sm" variant="ghost" className="text-white/70 hover:bg-white/10 hover:text-white" onClick={() => setSel(new Set())} aria-label="Limpar seleção">
                <X />
              </Button>
            </div>
          </motion.div>
        )}
      </AnimatePresence>
      <BaixaRecebimentosLote faturas={baixaLote} onClose={() => setBaixaLote([])} onFeito={() => setSel(new Set())} />
    </div>
  );
}
