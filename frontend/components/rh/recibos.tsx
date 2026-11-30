"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, FileSignature, FileText, MoreHorizontal, Receipt, Trash2, Upload, Wand2 } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { ConfirmDialog } from "@/components/mayacorp/confirm-dialog";
import { EmptyState } from "@/components/mayacorp/empty-state";
import { Field, NativeSelect } from "@/components/mayacorp/form";
import { FormDialog } from "@/components/mayacorp/form-dialog";
import { Pill } from "@/components/mayacorp/status-badge";
import { Button } from "@/components/ui/button";
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from "@/components/ui/dropdown-menu";
import { Input } from "@/components/ui/input";
import { abrirArquivo, api } from "@/lib/api";
import { data, moeda } from "@/lib/format";
import { competenciaRotulo, mesAnterior, mesParaData, type ModeloRecibo, type Recibo } from "@/lib/rh";

import { MesInput, paraDecimal, Secao } from "./comum";

/** Recibos do colaborador. `usuarioId` = visão do RH (gera, sobe assinado, marca entregue); sem ele = Meu RH (só abre). */
export function RecibosColaborador({ usuarioId, podeEditar = false }: { usuarioId?: number; podeEditar?: boolean }) {
  const qc = useQueryClient();
  const chave = ["rh", "recibos", usuarioId ?? "eu"];
  const q = useQuery({
    queryKey: chave,
    queryFn: () => api.get<Recibo[]>(usuarioId ? `/rh/colaboradores/${usuarioId}/recibos` : "/rh/eu/recibos"),
  });
  const modelos = useQuery({
    queryKey: ["rh", "modelos-recibo"],
    queryFn: () => api.get<ModeloRecibo[]>("/rh/modelos-recibo"),
    enabled: !!usuarioId && podeEditar,
  });
  const [gerar, setGerar] = useState<{ mes: string; modelo: string } | null>(null);
  const [subir, setSubir] = useState<{ mes: string; valor: string; arquivo: File | null } | null>(null);
  const [excluir, setExcluir] = useState<Recibo | null>(null);
  const atualizar = () => qc.invalidateQueries({ queryKey: chave });
  const arquivo = (r: Recibo, assinado?: boolean) =>
    abrirArquivo(`${usuarioId ? `/rh/recibos/${r.id}` : `/rh/eu/recibos/${r.id}`}${assinado === undefined ? "" : `?assinado=${assinado}`}`).catch(() =>
      toast.error("Não foi possível abrir o recibo."),
    );

  const gerarM = useMutation({
    mutationFn: () => api.post<Recibo>(`/rh/colaboradores/${usuarioId}/recibos/gerar`, { competencia: mesParaData(gerar!.mes), modelo_id: gerar!.modelo ? Number(gerar!.modelo) : null }),
    onSuccess: (r) => {
      toast.success(`Recibo de ${competenciaRotulo(r.competencia)} gerado: ${moeda(r.valor)}.`);
      setGerar(null);
      atualizar();
      arquivo(r, false);
    },
  });
  const subirM = useMutation({
    mutationFn: () => {
      const fd = new FormData();
      fd.append("competencia", mesParaData(subir!.mes));
      fd.append("arquivo", subir!.arquivo!);
      const v = paraDecimal(subir!.valor);
      if (v) fd.append("valor", v);
      return api.post<Recibo>(`/rh/colaboradores/${usuarioId}/recibos/arquivo`, fd);
    },
    onSuccess: () => {
      toast.success("Recibo enviado.");
      setSubir(null);
      atualizar();
    },
  });
  const enviado = useMutation({
    mutationFn: (r: Recibo) => api.post(`/rh/recibos/${r.id}/enviado`, { enviado: !r.enviado }),
    onSuccess: atualizar,
  });
  const remover = useMutation({
    mutationFn: (id: number) => api.del(`/rh/recibos/${id}`),
    onSuccess: () => {
      toast.success("Recibo excluído.");
      setExcluir(null);
      atualizar();
    },
  });
  const lista = q.data ?? [];

  return (
    <Secao
      titulo="Recibos"
      descricao={usuarioId ? "Um por mês: o PDF gerado pelo sistema e o assinado, quando houver." : "Seus recibos de pagamento."}
      acoes={
        usuarioId &&
        podeEditar && (
          <>
            <Button variant="outline" size="sm" onClick={() => setSubir({ mes: mesAnterior(), valor: "", arquivo: null })}>
              <Upload /> Subir assinado
            </Button>
            <Button size="sm" onClick={() => setGerar({ mes: mesAnterior(), modelo: "" })}>
              <Wand2 /> Gerar recibo
            </Button>
          </>
        )
      }
    >
      {lista.length === 0 ? (
        <EmptyState icone={Receipt} titulo="Nenhum recibo" descricao={usuarioId ? "Gere o recibo do mês a partir dos itens de pagamento." : undefined} className="py-8" />
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[600px] text-sm">
            <thead className="border-b text-left text-xs text-muted-foreground">
              <tr>
                <th className="py-2 pr-3 font-medium">Competência</th>
                <th className="px-3 py-2 text-right font-medium">Valor</th>
                <th className="px-3 py-2 font-medium">Arquivos</th>
                <th className="px-3 py-2 font-medium">Entregue</th>
                {usuarioId && podeEditar && <th className="w-12 px-3 py-2" />}
              </tr>
            </thead>
            <tbody className="divide-y">
              {lista.map((r) => (
                <tr key={r.id}>
                  <td className="py-2 pr-3 font-medium capitalize" data-ordem={r.competencia}>
                    {competenciaRotulo(r.competencia)}
                  </td>
                  <td className="px-3 py-2 text-right font-mono tabular-nums">{moeda(r.valor)}</td>
                  <td className="px-3 py-2">
                    <div className="flex flex-wrap gap-1.5">
                      {r.tem_pdf && (
                        <Button variant="outline" size="xs" onClick={() => arquivo(r, false)}>
                          <FileText /> Recibo
                        </Button>
                      )}
                      {r.tem_assinado && (
                        <Button variant="outline" size="xs" onClick={() => arquivo(r, true)}>
                          <FileSignature /> Assinado
                        </Button>
                      )}
                    </div>
                  </td>
                  <td className="px-3 py-2">
                    {r.enviado ? <Pill tom="success">Em {data(r.data_envio)}</Pill> : <Pill tom="neutral">Não</Pill>}
                  </td>
                  {usuarioId && podeEditar && (
                    <td className="px-3 py-2 text-right">
                      <DropdownMenu>
                        <DropdownMenuTrigger render={<Button variant="ghost" size="icon-sm" aria-label="Ações do recibo" />}>
                          <MoreHorizontal />
                        </DropdownMenuTrigger>
                        <DropdownMenuContent align="end">
                          <DropdownMenuItem onClick={() => enviado.mutate(r)}>
                            <CheckCircle2 /> {r.enviado ? "Marcar como não entregue" : "Marcar como entregue"}
                          </DropdownMenuItem>
                          <DropdownMenuItem onClick={() => setGerar({ mes: r.competencia.slice(0, 7), modelo: r.modelo_id ? String(r.modelo_id) : "" })}>
                            <Wand2 /> Gerar de novo
                          </DropdownMenuItem>
                          <DropdownMenuItem onClick={() => setSubir({ mes: r.competencia.slice(0, 7), valor: "", arquivo: null })}>
                            <Upload /> Subir assinado
                          </DropdownMenuItem>
                          <DropdownMenuItem variant="destructive" onClick={() => setExcluir(r)}>
                            <Trash2 /> Excluir
                          </DropdownMenuItem>
                        </DropdownMenuContent>
                      </DropdownMenu>
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <FormDialog
        open={!!gerar}
        onOpenChange={(o) => !o && setGerar(null)}
        titulo="Gerar recibo"
        descricao="Usa as verbas que vencem no mês. Gerar de novo refaz o PDF; o assinado, se houver, fica."
        salvando={gerarM.isPending}
        rotuloSalvar="Gerar"
        onSubmit={(e) => {
          e.preventDefault();
          if (gerar?.mes) gerarM.mutate();
        }}
      >
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Competência" obrigatorio>
            <MesInput value={gerar?.mes ?? ""} onChange={(mes) => gerar && setGerar({ ...gerar, mes })} />
          </Field>
          <Field label="Modelo">
            <NativeSelect value={gerar?.modelo ?? ""} onChange={(e) => gerar && setGerar({ ...gerar, modelo: e.target.value })}>
              <option value="">O padrão</option>
              {modelos.data
                ?.filter((m) => m.ativo)
                .map((m) => (
                  <option key={m.id} value={m.id}>
                    {m.nome}
                  </option>
                ))}
            </NativeSelect>
          </Field>
        </div>
      </FormDialog>

      <FormDialog
        open={!!subir}
        onOpenChange={(o) => !o && setSubir(null)}
        titulo="Subir recibo assinado"
        descricao="Fica junto do recibo do mês (ou cria o registro, se ainda não houver)."
        salvando={subirM.isPending}
        rotuloSalvar="Enviar"
        onSubmit={(e) => {
          e.preventDefault();
          if (!subir?.mes || !subir.arquivo) {
            toast.error("Escolha a competência e o arquivo.");
            return;
          }
          subirM.mutate();
        }}
      >
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Competência" obrigatorio>
            <MesInput value={subir?.mes ?? ""} onChange={(mes) => subir && setSubir({ ...subir, mes })} />
          </Field>
          <Field label="Valor" dica="Em branco: o total das verbas do mês.">
            <Input inputMode="decimal" value={subir?.valor ?? ""} onChange={(e) => subir && setSubir({ ...subir, valor: e.target.value })} />
          </Field>
          <Field label="Arquivo (PDF ou imagem)" obrigatorio className="sm:col-span-2">
            <Input type="file" accept=".pdf,.png,.jpg,.jpeg" onChange={(e) => subir && setSubir({ ...subir, arquivo: e.target.files?.[0] ?? null })} />
          </Field>
        </div>
      </FormDialog>

      <ConfirmDialog
        open={!!excluir}
        onOpenChange={(o) => !o && setExcluir(null)}
        titulo={`Excluir o recibo de ${competenciaRotulo(excluir?.competencia)}?`}
        descricao="O PDF gerado e o assinado são apagados."
        confirmar="Excluir"
        destrutivo
        carregando={remover.isPending}
        onConfirm={() => excluir && remover.mutate(excluir.id)}
      />
    </Secao>
  );
}
