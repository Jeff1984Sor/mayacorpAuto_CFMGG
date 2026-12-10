"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, CheckCircle2, Download, FileSpreadsheet, Loader2, Upload } from "lucide-react";
import { useEffect, useState } from "react";
import { useDropzone } from "react-dropzone";
import { toast } from "sonner";

import { Pill } from "@/components/mayacorp/status-badge";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogTitle } from "@/components/ui/dialog";
import { api, baixar } from "@/lib/api";
import { type GrupoDre, ROTULO_GRUPO_DRE, type TipoCategoria } from "@/lib/financeiro";
import { cn } from "@/lib/utils";

interface ItemPrevia {
  linha: number;
  categoria: string;
  subcategoria: string | null;
  tipo: TipoCategoria;
  grupo_dre: GrupoDre | null;
  situacao: "nova" | "existente";
  inativa: boolean;
  grupo_preenchido: boolean;
}

interface ResumoImportacao {
  categorias_novas: number;
  subcategorias_novas: number;
  ja_existiam: number;
  grupos_preenchidos: number;
  ignoradas: { linha: number; motivo: string }[];
  avisos: string[];
  previa: ItemPrevia[];
  simulacao: boolean;
}

/** Importa categorias e subcategorias do sistema anterior (.xlsx/.csv): simula, mostra a prévia e só então grava. */
export function ImportarCategoriasDialog({ open, onOpenChange }: { open: boolean; onOpenChange: (o: boolean) => void }) {
  const qc = useQueryClient();
  const [arquivo, setArquivo] = useState<File | null>(null);
  const [previa, setPrevia] = useState<ResumoImportacao | null>(null);
  /* eslint-disable react-hooks/set-state-in-effect -- limpa ao abrir */
  useEffect(() => {
    if (open) {
      setArquivo(null);
      setPrevia(null);
    }
  }, [open]);
  /* eslint-enable react-hooks/set-state-in-effect */
  const enviar = useMutation({
    mutationFn: ({ f, simular }: { f: File; simular: boolean }) => {
      const fd = new FormData();
      fd.append("arquivo", f);
      return api.post<ResumoImportacao>("/financeiro/categorias/importar", fd, { query: { simular } });
    },
    onSuccess: (r) => {
      if (r.simulacao) setPrevia(r);
      else {
        toast.success(`${r.categorias_novas} categoria(s) e ${r.subcategorias_novas} subcategoria(s) importada(s)`);
        qc.invalidateQueries({ queryKey: ["fin"] });
        onOpenChange(false);
      }
    },
  });
  const dz = useDropzone({
    multiple: false,
    accept: {
      "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": [".xlsx"],
      "text/csv": [".csv"],
      "text/plain": [".txt"],
    },
    onDrop: (fs) => {
      if (!fs[0]) return;
      setArquivo(fs[0]);
      setPrevia(null);
      enviar.mutate({ f: fs[0], simular: true });
    },
    onDropRejected: () => toast.error("Envie uma planilha .xlsx ou .csv."),
  });
  const novas = previa ? previa.categorias_novas + previa.subcategorias_novas : 0;
  const mudaAlgo = previa ? novas + previa.grupos_preenchidos > 0 : false;

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-3xl">
        <DialogTitle>Importar categorias</DialogTitle>
        <DialogDescription>
          Traga o plano de categorias e subcategorias do sistema anterior (.xlsx ou .csv). Nada é duplicado nem alterado: o que já existe fica como está. Antes de gravar,
          mostramos o que vai entrar.
        </DialogDescription>
        <div
          {...dz.getRootProps()}
          className={cn(
            "flex cursor-pointer flex-col items-center gap-2 rounded-2xl border-2 border-dashed p-6 text-center transition",
            dz.isDragActive ? "border-brand bg-brand/6" : "hover:border-brand/50 hover:bg-muted/40",
          )}
        >
          <input {...dz.getInputProps()} aria-label="Planilha de categorias" />
          {enviar.isPending && !previa ? <Loader2 className="size-7 animate-spin text-info-ink" /> : <FileSpreadsheet className="size-7 text-info-ink" />}
          <p className="text-sm font-medium">{arquivo ? arquivo.name : "Arraste a planilha ou clique para escolher"}</p>
          <p className="text-xs text-muted-foreground">
            Colunas: Categoria, Subcategoria, Tipo (Despesa/Receita) e Grupo DRE. Aceita também o plano de contas com código (3.1 Administrativas, 3.1.01 Aluguel).
          </p>
        </div>
        <Button variant="link" size="sm" className="-mt-2 self-start px-0" onClick={() => baixar("/financeiro/categorias/modelo.xlsx", {}, "modelo_categorias.xlsx")}>
          <Download /> Baixar o modelo
        </Button>
        {previa && (
          <div className="space-y-3 rounded-xl border bg-muted/30 p-4 text-sm">
            <p className="flex items-center gap-2 font-medium">
              <CheckCircle2 className="size-4 text-success-ink" /> Prévia (nada foi gravado ainda)
            </p>
            <dl className="grid grid-cols-2 gap-x-4 gap-y-1.5 sm:grid-cols-4">
              <div>
                <dt className="text-xs text-muted-foreground">Categorias novas</dt>
                <dd className="font-semibold tabular-nums">{previa.categorias_novas}</dd>
              </div>
              <div>
                <dt className="text-xs text-muted-foreground">Subcategorias novas</dt>
                <dd className="font-semibold tabular-nums">{previa.subcategorias_novas}</dd>
              </div>
              <div>
                <dt className="text-xs text-muted-foreground">Já existiam</dt>
                <dd className="tabular-nums">{previa.ja_existiam}</dd>
              </div>
              <div>
                <dt className="text-xs text-muted-foreground">Linhas ignoradas</dt>
                <dd className="tabular-nums">{previa.ignoradas.length}</dd>
              </div>
            </dl>
            {previa.previa.length > 0 && (
              <div className="max-h-72 overflow-auto rounded-lg border bg-background">
                <table className="w-full text-xs">
                  <thead className="sticky top-0 bg-muted text-left text-muted-foreground">
                    <tr>
                      <th className="px-2 py-1.5 font-medium">Linha</th>
                      <th className="px-2 py-1.5 font-medium">Categoria</th>
                      <th className="px-2 py-1.5 font-medium">Subcategoria</th>
                      <th className="px-2 py-1.5 font-medium">Tipo</th>
                      <th className="px-2 py-1.5 font-medium">Grupo DRE</th>
                      <th className="px-2 py-1.5 font-medium">Situação</th>
                    </tr>
                  </thead>
                  <tbody>
                    {previa.previa.map((p, i) => (
                      <tr key={i} className="border-t">
                        <td className="px-2 py-1 font-mono text-muted-foreground tabular-nums">{p.linha}</td>
                        <td className={cn("px-2 py-1", p.subcategoria ? "text-muted-foreground" : "font-medium")}>{p.categoria}</td>
                        <td className="px-2 py-1">{p.subcategoria ?? "—"}</td>
                        <td className="px-2 py-1">{p.tipo === "receita" ? "Receita" : "Despesa"}</td>
                        <td className="px-2 py-1">{p.subcategoria ? "" : p.grupo_dre ? ROTULO_GRUPO_DRE[p.grupo_dre] : "—"}</td>
                        <td className="px-2 py-1">
                          <span className="flex flex-wrap gap-1">
                            {p.situacao === "nova" ? <Pill tom="success">Nova</Pill> : <Pill>Já existe</Pill>}
                            {p.inativa && <Pill tom="warning">Desativada</Pill>}
                            {p.grupo_preenchido && <Pill tom="info">Ganha grupo DRE</Pill>}
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            {previa.ignoradas.length > 0 && (
              <details className="text-xs">
                <summary className="cursor-pointer font-medium">Linhas ignoradas ({previa.ignoradas.length})</summary>
                <ul className="mt-1 max-h-32 space-y-0.5 overflow-auto text-muted-foreground">
                  {previa.ignoradas.map((ig, i) => (
                    <li key={i}>
                      Linha {ig.linha}: {ig.motivo}
                    </li>
                  ))}
                </ul>
              </details>
            )}
            {previa.avisos.length > 0 && (
              <ul className="space-y-0.5 text-xs text-warning-ink">
                {previa.avisos.map((a, i) => (
                  <li key={i} className="flex gap-1.5">
                    <AlertTriangle className="mt-0.5 size-3.5 shrink-0" /> {a}
                  </li>
                ))}
              </ul>
            )}
          </div>
        )}
        <div className="flex justify-end gap-2">
          <Button variant="outline" onClick={() => onOpenChange(false)}>
            Cancelar
          </Button>
          <Button disabled={!previa || !arquivo || !mudaAlgo || enviar.isPending} onClick={() => arquivo && enviar.mutate({ f: arquivo, simular: false })}>
            {enviar.isPending && previa ? <Loader2 className="animate-spin" /> : <Upload />} Importar {previa ? novas : ""} {novas === 1 ? "item" : "itens"}
          </Button>
        </div>
      </DialogContent>
    </Dialog>
  );
}
