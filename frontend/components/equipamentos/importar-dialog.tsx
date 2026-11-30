"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { FileSpreadsheet, Loader2 } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { Pill } from "@/components/mayacorp/status-badge";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { api } from "@/lib/api";
import type { PreviaImportacao } from "@/lib/equipamentos";
import { moeda } from "@/lib/format";

/** Importa a planilha de ativos (.xlsx): primeiro a prévia (nada é gravado), depois a confirmação. */
export function ImportarAtivosDialog({ open, onOpenChange }: { open: boolean; onOpenChange: (o: boolean) => void }) {
  const qc = useQueryClient();
  const [arquivo, setArquivo] = useState<File | null>(null);
  const [previa, setPrevia] = useState<PreviaImportacao | null>(null);
  const enviar = (gravar: boolean) => {
    const fd = new FormData();
    fd.append("arquivo", arquivo!);
    fd.append("gravar", gravar ? "true" : "false");
    return api.post<PreviaImportacao>("/equipamentos/importar", fd);
  };
  const ler = useMutation({
    mutationFn: () => enviar(false),
    onSuccess: setPrevia,
    onError: (e: Error) => toast.error(e.message),
  });
  const gravar = useMutation({
    mutationFn: () => enviar(true),
    onSuccess: (r) => {
      toast.success(`${r.gravados} equipamento(s) importado(s), ${r.vinculados} com alguém da equipe.`);
      qc.invalidateQueries({ queryKey: ["equipamentos"] });
      fechar();
    },
    onError: (e: Error) => toast.error(e.message),
  });
  const fechar = () => {
    setArquivo(null);
    setPrevia(null);
    onOpenChange(false);
  };

  return (
    <Dialog open={open} onOpenChange={(o) => (o ? onOpenChange(true) : fechar())}>
      <DialogContent className="max-h-[92dvh] overflow-y-auto sm:max-w-3xl">
        <DialogHeader>
          <DialogTitle>Importar planilha de ativos</DialogTitle>
          <DialogDescription>
            Uma linha por item, com as colunas Nº do Item, Tipo do Item, Categoria, Marca, Modelo, Data da compra, Loja, Valor pago, Pago
            por, Telefone, Status do item e Posse. Item com o mesmo número é atualizado, não duplicado.
          </DialogDescription>
        </DialogHeader>
        <label className="flex cursor-pointer items-center gap-3 rounded-xl border border-dashed p-4 text-sm hover:bg-muted/40">
          <FileSpreadsheet className="size-6 text-success" />
          <span className="min-w-0 flex-1 truncate">{arquivo ? arquivo.name : "Escolha o arquivo .xlsx"}</span>
          <input
            type="file"
            accept=".xlsx,.xlsm"
            hidden
            onChange={(e) => {
              setArquivo(e.target.files?.[0] ?? null);
              setPrevia(null);
              e.target.value = "";
            }}
          />
        </label>

        {previa && (
          <div className="space-y-3 text-sm">
            <div className="flex flex-wrap gap-2">
              <Pill tom="brand">{previa.qtd} item(ns)</Pill>
              <Pill tom="success">{previa.novos} novo(s)</Pill>
              <Pill tom="info">{previa.atualizados} a atualizar</Pill>
              <Pill tom="neutral">{previa.vinculados} com alguém da equipe</Pill>
              <Pill tom="neutral">Total {moeda(previa.total_valor)}</Pill>
            </div>
            {previa.nao_vinculados.length > 0 && (
              <p className="rounded-lg bg-warning/10 p-3 text-xs">
                Sem correspondência na equipe (ficam no texto de posse): <b>{previa.nao_vinculados.join(", ")}</b>
              </p>
            )}
            <div className="overflow-x-auto rounded-xl border">
              <table className="w-full text-xs">
                <thead className="bg-muted/40 text-left text-muted-foreground">
                  <tr>
                    <th className="px-3 py-2 font-medium">Nº</th>
                    <th className="px-3 py-2 font-medium">Item</th>
                    <th className="px-3 py-2 font-medium">Marca / modelo</th>
                    <th className="px-3 py-2 font-medium">Posse</th>
                    <th className="px-3 py-2 text-right font-medium">Valor</th>
                    <th className="px-3 py-2 font-medium" />
                  </tr>
                </thead>
                <tbody className="divide-y">
                  {previa.amostra.map((i, n) => (
                    <tr key={n}>
                      <td className="px-3 py-1.5 font-mono">{i.numero_item || "—"}</td>
                      <td className="px-3 py-1.5">{i.nome}</td>
                      <td className="px-3 py-1.5">{[i.marca, i.modelo].filter(Boolean).join(" ") || "—"}</td>
                      <td className="px-3 py-1.5">{i.usuario_nome ? <b>{i.usuario_nome}</b> : i.posse || "—"}</td>
                      <td className="px-3 py-1.5 text-right font-mono">{i.valor ? moeda(i.valor) : "—"}</td>
                      <td className="px-3 py-1.5">
                        <Pill tom={i.acao === "criar" ? "success" : "info"}>{i.acao === "criar" ? "Novo" : "Atualiza"}</Pill>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {previa.qtd > previa.amostra.length && <p className="text-xs text-muted-foreground">Mostrando os {previa.amostra.length} primeiros.</p>}
          </div>
        )}

        <DialogFooter>
          <Button variant="outline" onClick={fechar}>
            Cancelar
          </Button>
          {!previa ? (
            <Button disabled={!arquivo || ler.isPending} onClick={() => ler.mutate()}>
              {ler.isPending && <Loader2 className="animate-spin" />} Ver a prévia
            </Button>
          ) : (
            <Button disabled={gravar.isPending || previa.qtd === 0} onClick={() => gravar.mutate()}>
              {gravar.isPending && <Loader2 className="animate-spin" />} Importar {previa.qtd} item(ns)
            </Button>
          )}
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
