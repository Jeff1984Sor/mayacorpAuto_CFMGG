"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, Laptop, Loader2, Pencil, Trash2, Wand2 } from "lucide-react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useState } from "react";
import { toast } from "sonner";

import { garantiaPill } from "@/components/equipamentos/comum";
import { EquipamentoDialog } from "@/components/equipamentos/equipamento-dialog";
import { FotosEquipamento } from "@/components/equipamentos/fotos";
import { ConfirmDialog } from "@/components/mayacorp/confirm-dialog";
import { EmptyState } from "@/components/mayacorp/empty-state";
import { PageHeader } from "@/components/mayacorp/page-header";
import { Pill } from "@/components/mayacorp/status-badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { type EquipamentoOut, type PagoPor, ROTULO_PAGO_POR } from "@/lib/equipamentos";
import { data, dataHora, moeda } from "@/lib/format";

function Dado({ rotulo, children, mono }: { rotulo: string; children: React.ReactNode; mono?: boolean }) {
  return (
    <div>
      <dt className="text-xs text-muted-foreground">{rotulo}</dt>
      <dd className={mono ? "font-mono text-sm" : "text-sm"}>{children || "—"}</dd>
    </div>
  );
}

function Bloco({ titulo, children }: { titulo: string; children: React.ReactNode }) {
  return (
    <section className="card-surface p-5">
      <h2 className="mb-4 text-sm font-semibold">{titulo}</h2>
      {children}
    </section>
  );
}

export default function FichaEquipamentoPage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const qc = useQueryClient();
  const { pode } = useAuth();
  const podeEditar = pode("equipamentos.editar");
  const podeExcluir = pode("equipamentos.excluir");
  const [editar, setEditar] = useState(false);
  const [excluir, setExcluir] = useState(false);
  const q = useQuery({ queryKey: ["equipamentos", "item", id], queryFn: () => api.get<EquipamentoOut>(`/equipamentos/${id}`) });
  const completar = useMutation({
    mutationFn: () => api.post<{ feito: string[] }>(`/equipamentos/${id}/completar`),
    onSuccess: (r) => {
      if (r.feito.length) toast.success(`Preenchi ${r.feito.join(", ")}.`);
      else toast.info("Não achei nada novo. Escreva a configuração no modelo ou na ficha (ex.: Core i5-1345U, RAM 16GB, SSD 512GB).");
      qc.invalidateQueries({ queryKey: ["equipamentos"] });
    },
  });
  const remover = useMutation({
    mutationFn: () => api.del<{ mensagem: string }>(`/equipamentos/${id}`),
    onSuccess: (r) => {
      toast.success(r.mensagem);
      qc.invalidateQueries({ queryKey: ["equipamentos"] });
      router.push("/rh/equipamentos");
    },
  });

  if (q.isPending) return <Skeleton className="h-96 w-full" />;
  if (!q.data)
    return (
      <EmptyState
        icone={Laptop}
        titulo="Equipamento não encontrado"
        acao={
          <Button variant="outline" nativeButton={false} render={<Link href="/rh/equipamentos" />}>
            <ArrowLeft /> Voltar
          </Button>
        }
      />
    );
  const e = q.data;

  return (
    <div>
      <PageHeader
        titulo={e.nome}
        descricao={
          <span className="flex flex-wrap items-center gap-2">
            <span className="font-mono">{e.numero_item || "sem número"}</span>
            {e.status_nome && <Pill tom="neutral">{e.status_nome}</Pill>}
            {garantiaPill(e.garantia)}
          </span>
        }
        icone={Laptop}
        migalhas={[{ label: "RH", href: "/rh" }, { label: "Equipamentos", href: "/rh/equipamentos" }, { label: e.nome }]}
        acoes={
          <>
            {podeEditar && (
              <>
                <Button variant="outline" disabled={completar.isPending} onClick={() => completar.mutate()}>
                  {completar.isPending ? <Loader2 className="animate-spin" /> : <Wand2 />} Completar dados
                </Button>
                <Button onClick={() => setEditar(true)}>
                  <Pencil /> Editar
                </Button>
              </>
            )}
            {podeExcluir && (
              <Button variant="outline" className="text-danger" onClick={() => setExcluir(true)}>
                <Trash2 /> Excluir
              </Button>
            )}
          </>
        }
      />

      <div className="grid gap-4 lg:grid-cols-2">
        <Bloco titulo="Identificação">
          <dl className="grid grid-cols-2 gap-4">
            <Dado rotulo="Tipo">{e.tipo_nome}</Dado>
            <Dado rotulo="Categoria">{e.categoria_nome}</Dado>
            <Dado rotulo="Marca">{e.marca_nome}</Dado>
            <Dado rotulo="Modelo">{e.modelo}</Dado>
            <Dado rotulo="Etiqueta de serviço / S/N" mono>
              {e.numero_serie}
            </Dado>
            <Dado rotulo="Hostname" mono>
              {e.hostname}
            </Dado>
          </dl>
        </Bloco>
        <Bloco titulo="Com quem está">
          <dl className="grid grid-cols-2 gap-4">
            <Dado rotulo="Pessoa">
              {e.usuario_id ? (
                <Link href={`/rh/equipamentos/pessoas/${e.usuario_id}`} className="font-medium hover:underline">
                  {e.usuario_nome}
                  {e.usuario_ativo === false ? " (inativo)" : ""}
                </Link>
              ) : (
                e.posse
              )}
            </Dado>
            <Dado rotulo="Telefone">{e.telefone}</Dado>
            <Dado rotulo="AnyDesk" mono>
              {e.anydesk}
            </Dado>
          </dl>
        </Bloco>
        <Bloco titulo="Compra">
          <dl className="grid grid-cols-2 gap-4">
            <Dado rotulo="Data da compra">{e.data_compra ? data(e.data_compra) : null}</Dado>
            <Dado rotulo="Loja">{e.loja_compra}</Dado>
            <Dado rotulo="Valor pago" mono>
              {e.valor_pago ? moeda(e.valor_pago) : null}
            </Dado>
            <Dado rotulo="Pago por">{e.pago_por ? ROTULO_PAGO_POR[e.pago_por as PagoPor] : null}</Dado>
            <Dado rotulo="Garantia até">{e.garantia_ate ? data(e.garantia_ate) : null}</Dado>
          </dl>
        </Bloco>
        <Bloco titulo="Configuração">
          <dl className="grid grid-cols-2 gap-4">
            <Dado rotulo="Sistema operacional">{e.sistema_operacional}</Dado>
            <Dado rotulo="Processador">{e.processador}</Dado>
            <Dado rotulo="Memória RAM">{e.memoria_ram}</Dado>
            <Dado rotulo="Disco">{e.espaco_disco}</Dado>
            <Dado rotulo="Tela">{e.tela}</Dado>
            <Dado rotulo="Última leitura">{e.ultima_leitura ? dataHora(e.ultima_leitura) : null}</Dado>
          </dl>
        </Bloco>
        {(e.observacao || e.ficha_tecnica || e.softwares_instalados) && (
          <Bloco titulo="Observações">
            <dl className="space-y-4">
              {e.observacao && <Dado rotulo="Estado e observações"><span className="whitespace-pre-line">{e.observacao}</span></Dado>}
              {e.ficha_tecnica && <Dado rotulo="Ficha técnica"><span className="whitespace-pre-line">{e.ficha_tecnica}</span></Dado>}
              {e.softwares_instalados && (
                <Dado rotulo="Softwares instalados">
                  <span className="block max-h-48 overflow-y-auto font-mono text-xs whitespace-pre-line">{e.softwares_instalados}</span>
                </Dado>
              )}
            </dl>
          </Bloco>
        )}
        <div className={e.observacao || e.ficha_tecnica || e.softwares_instalados ? "" : "lg:col-span-2"}>
          <Bloco titulo="Fotos">
            <FotosEquipamento eq={e} podeEditar={podeEditar} podeExcluir={podeExcluir} />
          </Bloco>
        </div>
      </div>

      <EquipamentoDialog open={editar} onOpenChange={setEditar} equipamento={e} />
      <ConfirmDialog
        open={excluir}
        onOpenChange={setExcluir}
        titulo={`Excluir ${e.nome}?`}
        descricao="O item e as fotos dele são apagados. Os termos já gerados guardam a lista como estava."
        confirmar="Excluir"
        destrutivo
        carregando={remover.isPending}
        onConfirm={() => remover.mutate()}
      />
    </div>
  );
}
