"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { CalendarClock, Laptop, MoreHorizontal, Package, Pencil, Plus, Settings, Trash2, Upload, UserX, Users, Wallet } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { toast } from "sonner";

import { FotoMini, garantiaPill, useOpcoesEquip } from "@/components/equipamentos/comum";
import { EquipamentoDialog } from "@/components/equipamentos/equipamento-dialog";
import { ImportarAtivosDialog } from "@/components/equipamentos/importar-dialog";
import { ConfirmDialog } from "@/components/mayacorp/confirm-dialog";
import { linhaClicavel, Pagination, SearchInput, TableCard, TableSkeleton, Toolbar } from "@/components/mayacorp/data-table";
import { EmptyState } from "@/components/mayacorp/empty-state";
import { NativeSelect } from "@/components/mayacorp/form";
import { KpiCard } from "@/components/mayacorp/kpi-card";
import { ThOrdem } from "@/components/mayacorp/ordem";
import { PageHeader } from "@/components/mayacorp/page-header";
import { Pill } from "@/components/mayacorp/status-badge";
import { Button } from "@/components/ui/button";
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from "@/components/ui/dropdown-menu";
import { usePaginado } from "@/hooks/use-paginado";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { Catalogo, EquipamentoOut, ListaEquipamentos } from "@/lib/equipamentos";
import { moeda, numero } from "@/lib/format";
import type { Pagina } from "@/lib/types";

export default function EquipamentosPage() {
  const qc = useQueryClient();
  const router = useRouter();
  const { pode } = useAuth();
  const podeEditar = pode("equipamentos.editar");
  const podeExcluir = pode("equipamentos.excluir");
  const op = useOpcoesEquip();
  const lista = usePaginado<EquipamentoOut>("equipamentos", "/equipamentos");
  const totais = (lista.data as (Pagina<EquipamentoOut> & Pick<ListaEquipamentos, "totais">) | undefined)?.totais;
  const [dlg, setDlg] = useState<{ e: EquipamentoOut | null } | null>(null);
  const [excluir, setExcluir] = useState<EquipamentoOut | null>(null);
  const [importar, setImportar] = useState(false);
  const remover = useMutation({
    mutationFn: (id: number) => api.del<{ mensagem: string }>(`/equipamentos/${id}`),
    onSuccess: (r) => {
      toast.success(r.mensagem);
      setExcluir(null);
      qc.invalidateQueries({ queryKey: ["equipamentos"] });
    },
    onError: (e: Error) => toast.error(e.message),
  });

  const posse = lista.filtros.sem_dono ? "sem" : lista.filtros.usuario_id ? String(lista.filtros.usuario_id) : "";
  const filtrado = !!(lista.q || Object.values(lista.filtros).some((v) => v !== undefined && v !== null && v !== ""));
  const selCat = (cat: Catalogo, campo: string, rotulo: string) => (
    <NativeSelect
      aria-label={rotulo}
      className="h-9 w-full sm:w-40"
      value={String(lista.filtros[campo] ?? "")}
      onChange={(e) => lista.setFiltro(campo, e.target.value ? Number(e.target.value) : undefined)}
    >
      <option value="">{rotulo}: todos</option>
      {(op.data?.catalogos[cat] ?? []).map((c) => (
        <option key={c.id} value={c.id}>
          {c.nome}
        </option>
      ))}
    </NativeSelect>
  );

  return (
    <div>
      <PageHeader
        titulo="Equipamentos"
        descricao="Inventário do escritório: o que existe, com quem está e o termo de responsabilidade."
        icone={Laptop}
        migalhas={[{ label: "RH", href: "/rh" }, { label: "Equipamentos" }]}
        acoes={
          <>
            <Button variant="outline" nativeButton={false} render={<Link href="/rh/equipamentos/pessoas" />}>
              <Users /> Por pessoa
            </Button>
            {podeEditar && (
              <>
                <Button variant="outline" nativeButton={false} render={<Link href="/rh/equipamentos/configuracoes" />}>
                  <Settings /> Configurações
                </Button>
                <Button variant="outline" onClick={() => setImportar(true)}>
                  <Upload /> Importar planilha
                </Button>
                <Button onClick={() => setDlg({ e: null })}>
                  <Plus /> Novo equipamento
                </Button>
              </>
            )}
          </>
        }
      />

      <div className="mb-5 grid grid-cols-2 gap-3 lg:grid-cols-4">
        <KpiCard titulo={filtrado ? "Itens (filtro)" : "Itens"} valor={numero(totais?.qtd ?? 0)} icone={Package} carregando={lista.isPending} indice={0} />
        <KpiCard titulo="Valor pago" valor={moeda(totais?.valor ?? 0)} icone={Wallet} carregando={lista.isPending} indice={1} />
        <KpiCard titulo="Sem ninguém" valor={numero(totais?.sem_dono ?? 0)} icone={UserX} carregando={lista.isPending} indice={2} dica="Itens sem pessoa da equipe" />
        <KpiCard
          titulo="Garantia vencendo"
          valor={numero(totais?.garantia_vencendo ?? 0)}
          icone={CalendarClock}
          carregando={lista.isPending}
          indice={3}
          dica="Nos próximos 60 dias"
        />
      </div>

      <TableCard>
        <Toolbar className="flex-wrap">
          <SearchInput value={lista.q} onChange={lista.setQ} placeholder="Nº, nome, modelo, série, hostname ou pessoa" />
          <div className="flex flex-wrap gap-2">
            {selCat("tipo", "tipo_id", "Tipo")}
            {selCat("categoria", "categoria_id", "Categoria")}
            {selCat("status", "status_id", "Status")}
            <NativeSelect
              aria-label="Com quem está"
              className="h-9 w-full sm:w-48"
              value={posse}
              onChange={(e) => {
                const v = e.target.value;
                lista.setFiltro("sem_dono", v === "sem" ? true : undefined);
                lista.setFiltro("usuario_id", v && v !== "sem" ? Number(v) : undefined);
              }}
            >
              <option value="">Com quem está: todos</option>
              <option value="sem">Sem ninguém da equipe</option>
              {(op.data?.pessoas ?? []).map((p) => (
                <option key={p.id} value={p.id}>
                  {p.nome}
                </option>
              ))}
            </NativeSelect>
            <NativeSelect
              aria-label="Garantia"
              className="h-9 w-full sm:w-44"
              value={String(lista.filtros.garantia ?? "")}
              onChange={(e) => lista.setFiltro("garantia", e.target.value || undefined)}
            >
              <option value="">Garantia: todas</option>
              <option value="vencendo">Vencendo (60 dias)</option>
              <option value="vencida">Vencida</option>
            </NativeSelect>
          </div>
        </Toolbar>
        {lista.isPending ? (
          <TableSkeleton colunas={7} />
        ) : lista.itens.length === 0 ? (
          <EmptyState
            icone={Laptop}
            titulo={filtrado ? "Nenhum equipamento encontrado" : "Nenhum equipamento cadastrado"}
            descricao={filtrado ? "Troque a busca ou os filtros." : "Cadastre os itens um a um ou importe a planilha de ativos."}
            acao={
              podeEditar &&
              !filtrado && (
                <div className="flex gap-2">
                  <Button variant="outline" onClick={() => setImportar(true)}>
                    <Upload /> Importar planilha
                  </Button>
                  <Button onClick={() => setDlg({ e: null })}>
                    <Plus /> Novo equipamento
                  </Button>
                </div>
              )
            }
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[900px] text-sm" data-ordem-servidor>
              <thead className="border-b bg-muted/40 text-left text-xs text-muted-foreground">
                <tr>
                  <ThOrdem campo="nome" ordem={lista.ordem} onOrdem={lista.ordenar} className="px-4 py-2.5 font-medium">
                    Equipamento
                  </ThOrdem>
                  <ThOrdem campo="tipo" ordem={lista.ordem} onOrdem={lista.ordenar} className="px-3 py-2.5 font-medium">
                    Tipo / categoria
                  </ThOrdem>
                  <ThOrdem campo="modelo" ordem={lista.ordem} onOrdem={lista.ordenar} className="px-3 py-2.5 font-medium">
                    Marca / modelo
                  </ThOrdem>
                  <ThOrdem campo="posse" ordem={lista.ordem} onOrdem={lista.ordenar} className="px-3 py-2.5 font-medium">
                    Com quem está
                  </ThOrdem>
                  <ThOrdem campo="status" ordem={lista.ordem} onOrdem={lista.ordenar} className="px-3 py-2.5 font-medium">
                    Status
                  </ThOrdem>
                  <ThOrdem campo="valor" ordem={lista.ordem} onOrdem={lista.ordenar} className="px-3 py-2.5 text-right font-medium">
                    Valor
                  </ThOrdem>
                  <th className="w-12 px-3 py-2.5" />
                </tr>
              </thead>
              <tbody className="divide-y">
                {lista.itens.map((e) => (
                  <tr key={e.id} className={linhaClicavel} onClick={() => router.push(`/rh/equipamentos/${e.id}`)}>
                    <td className="max-w-80 px-4 py-2.5">
                      <div className="flex items-center gap-3">
                        <FotoMini id={e.fotos[0]?.id} />
                        <div className="min-w-0">
                          <p className="truncate font-medium">{e.nome}</p>
                          <p className="truncate font-mono text-[11px] text-muted-foreground">
                            {e.numero_item || "sem número"}
                            {e.numero_serie ? ` · S/N ${e.numero_serie}` : ""}
                          </p>
                        </div>
                      </div>
                    </td>
                    <td className="px-3 py-2.5 text-xs">
                      <p>{e.tipo_nome ?? "—"}</p>
                      <p className="text-muted-foreground">{e.categoria_nome ?? ""}</p>
                    </td>
                    <td className="max-w-56 truncate px-3 py-2.5">{[e.marca_nome, e.modelo].filter(Boolean).join(" ") || "—"}</td>
                    <td className="px-3 py-2.5">
                      {e.usuario_id ? (
                        <Link
                          href={`/rh/equipamentos/pessoas/${e.usuario_id}`}
                          onClick={(ev) => ev.stopPropagation()}
                          className="hover:underline"
                        >
                          {e.usuario_nome}
                        </Link>
                      ) : (
                        <span className="text-muted-foreground">{e.posse || "—"}</span>
                      )}
                    </td>
                    <td className="px-3 py-2.5">
                      <div className="flex flex-wrap gap-1">
                        {e.status_nome && <Pill tom="neutral">{e.status_nome}</Pill>}
                        {garantiaPill(e.garantia)}
                      </div>
                    </td>
                    <td className="px-3 py-2.5 text-right font-mono tabular-nums">{e.valor_pago ? moeda(e.valor_pago) : "—"}</td>
                    <td className="px-3 py-2.5" onClick={(ev) => ev.stopPropagation()}>
                      {(podeEditar || podeExcluir) && (
                        <DropdownMenu>
                          <DropdownMenuTrigger render={<Button variant="ghost" size="icon-sm" aria-label={`Ações de ${e.nome}`} />}>
                            <MoreHorizontal />
                          </DropdownMenuTrigger>
                          <DropdownMenuContent align="end">
                            {podeEditar && (
                              <DropdownMenuItem onClick={() => setDlg({ e })}>
                                <Pencil /> Editar
                              </DropdownMenuItem>
                            )}
                            {podeExcluir && (
                              <DropdownMenuItem variant="destructive" onClick={() => setExcluir(e)}>
                                <Trash2 /> Excluir
                              </DropdownMenuItem>
                            )}
                          </DropdownMenuContent>
                        </DropdownMenu>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {lista.total > lista.porPagina && (
          <Pagination pagina={lista.pagina} porPagina={lista.porPagina} total={lista.total} onChange={lista.setPagina} />
        )}
      </TableCard>

      <EquipamentoDialog open={!!dlg} onOpenChange={(o) => !o && setDlg(null)} equipamento={dlg?.e ?? null} />
      <ImportarAtivosDialog open={importar} onOpenChange={setImportar} />
      <ConfirmDialog
        open={!!excluir}
        onOpenChange={(o) => !o && setExcluir(null)}
        titulo={`Excluir ${excluir?.nome ?? ""}?`}
        descricao="O item e as fotos dele são apagados. Os termos já gerados guardam a lista como estava."
        confirmar="Excluir"
        destrutivo
        carregando={remover.isPending}
        onConfirm={() => excluir && remover.mutate(excluir.id)}
      />
    </div>
  );
}
