"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Download, FileText, Folder, FolderPlus, Loader2, Trash2, Upload } from "lucide-react";
import { useState } from "react";
import { useDropzone } from "react-dropzone";
import { toast } from "sonner";

import { ConfirmDialog } from "@/components/mayacorp/confirm-dialog";
import { EmptyState } from "@/components/mayacorp/empty-state";
import { Field, NativeSelect } from "@/components/mayacorp/form";
import { FormDialog } from "@/components/mayacorp/form-dialog";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { abrirArquivo, api, baixar } from "@/lib/api";
import { data, tamanhoArquivo } from "@/lib/format";
import type { DocumentoRH, Documentos } from "@/lib/rh";
import { cn } from "@/lib/utils";

import { Secao } from "./comum";

const TIPOS = ["RG", "CPF", "CTPS", "Contrato", "Comprovante de endereço", "Diploma", "Carteira da OAB", "Exame admissional", "Outro"];

/** Documentos do colaborador em pastas. `usuarioId` = visão do RH (envia, move, exclui); sem ele = Meu RH (só baixa). */
export function DocumentosColaborador({ usuarioId, podeEditar = false, podeExcluir = false }: { usuarioId?: number; podeEditar?: boolean; podeExcluir?: boolean }) {
  const qc = useQueryClient();
  const base = usuarioId ? `/rh/colaboradores/${usuarioId}` : "/rh/eu";
  const arquivo = (d: DocumentoRH) => (usuarioId ? `/rh/documentos/${d.id}` : `/rh/eu/documentos/${d.id}`);
  const chave = ["rh", "documentos", usuarioId ?? "eu"];
  const q = useQuery({ queryKey: chave, queryFn: () => api.get<Documentos>(`${base}/documentos`) });
  const [pasta, setPasta] = useState<number | "todas" | "sem">("todas");
  const [novaPasta, setNovaPasta] = useState<string | null>(null);
  const [enviar, setEnviar] = useState<File[] | null>(null);
  const [meta, setMeta] = useState({ tipo: "", descricao: "", data: "", pasta_id: "" });
  const [excluir, setExcluir] = useState<DocumentoRH | null>(null);
  const [excluirPasta, setExcluirPasta] = useState(false);
  const atualizar = () => qc.invalidateQueries({ queryKey: chave });

  const criarPasta = useMutation({
    mutationFn: (nome: string) => api.post(`${base}/pastas`, { nome }),
    onSuccess: () => {
      setNovaPasta(null);
      atualizar();
    },
  });
  const removerPasta = useMutation({
    mutationFn: (id: number) => api.del<{ mensagem: string }>(`/rh/pastas/${id}`),
    onSuccess: (r) => {
      toast.success(r.mensagem);
      setExcluirPasta(false);
      setPasta("todas");
      atualizar();
    },
  });
  const upload = useMutation({
    mutationFn: () => {
      const fd = new FormData();
      (enviar ?? []).forEach((f) => fd.append("arquivos", f));
      if (meta.pasta_id) fd.append("pasta_id", meta.pasta_id);
      if (meta.tipo) fd.append("tipo", meta.tipo);
      if (meta.descricao) fd.append("descricao", meta.descricao);
      if (meta.data) fd.append("data", meta.data);
      return api.post(`${base}/documentos`, fd);
    },
    onSuccess: () => {
      toast.success("Documento(s) enviado(s).");
      setEnviar(null);
      atualizar();
    },
  });
  const mover = useMutation({
    mutationFn: ({ d, pasta_id }: { d: DocumentoRH; pasta_id: number | null }) => api.patch(`/rh/documentos/${d.id}`, { pasta_id }),
    onSuccess: atualizar,
  });
  const remover = useMutation({
    mutationFn: (id: number) => api.del(`/rh/documentos/${id}`),
    onSuccess: () => {
      toast.success("Documento excluído.");
      setExcluir(null);
      atualizar();
    },
  });
  const drop = useDropzone({
    noClick: true,
    disabled: !podeEditar,
    onDrop: (files) => {
      if (!files.length) return;
      setMeta({ tipo: "", descricao: "", data: "", pasta_id: typeof pasta === "number" ? String(pasta) : "" });
      setEnviar(files);
    },
  });

  const pastas = q.data?.pastas ?? [];
  const docs = (q.data?.documentos ?? []).filter((d) => (pasta === "todas" ? true : pasta === "sem" ? !d.pasta_id : d.pasta_id === pasta));
  const pastaSel = typeof pasta === "number" ? pastas.find((p) => p.id === pasta) : null;

  return (
    <Secao
      titulo="Documentos"
      descricao={podeEditar ? "Arraste arquivos para cá ou use Enviar." : undefined}
      acoes={
        podeEditar && (
          <>
            <Button variant="outline" size="sm" onClick={() => setNovaPasta("")}>
              <FolderPlus /> Pasta
            </Button>
            <Button size="sm" onClick={drop.open}>
              <Upload /> Enviar
            </Button>
          </>
        )
      }
    >
      <div {...drop.getRootProps()} className={cn("rounded-xl outline-none", drop.isDragActive && "ring-2 ring-brand")}>
        <input {...drop.getInputProps()} />
        <div className="mb-3 flex flex-wrap items-center gap-1.5">
          {[
            { id: "todas" as const, nome: "Todas", qtd: q.data?.documentos.length ?? 0 },
            ...pastas,
            { id: "sem" as const, nome: "Sem pasta", qtd: (q.data?.documentos ?? []).filter((d) => !d.pasta_id).length },
          ].map((p) => (
            <button
              key={p.id}
              type="button"
              onClick={() => setPasta(p.id)}
              className={cn(
                "inline-flex h-8 items-center gap-1.5 rounded-lg border px-2.5 text-xs font-medium text-muted-foreground transition-colors hover:bg-accent",
                pasta === p.id && "border-brand/40 bg-brand/10 text-foreground",
              )}
            >
              <Folder className="size-3.5" /> {p.nome} <span className="tabular-nums opacity-70">{p.qtd}</span>
            </button>
          ))}
          {pastaSel && podeExcluir && (
            <Button variant="ghost" size="sm" className="text-danger" onClick={() => setExcluirPasta(true)}>
              <Trash2 /> Excluir pasta
            </Button>
          )}
        </div>
        {q.isPending ? (
          <Loader2 className="mx-auto my-8 animate-spin text-muted-foreground" />
        ) : docs.length === 0 ? (
          <EmptyState icone={FileText} titulo="Nenhum documento" descricao={podeEditar ? "Arraste arquivos aqui (PDF, imagem, Word, Excel)." : undefined} className="py-8" />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[640px] text-sm">
              <thead className="border-b text-left text-xs text-muted-foreground">
                <tr>
                  <th className="py-2 pr-3 font-medium">Documento</th>
                  <th className="px-3 py-2 font-medium">Tipo</th>
                  <th className="px-3 py-2 font-medium">Data</th>
                  {podeEditar && <th className="px-3 py-2 font-medium">Pasta</th>}
                  <th className="w-24 px-3 py-2" />
                </tr>
              </thead>
              <tbody className="divide-y">
                {docs.map((d) => (
                  <tr key={d.id}>
                    <td className="max-w-72 py-2 pr-3">
                      <button type="button" className="truncate text-left font-medium hover:underline" onClick={() => abrirArquivo(arquivo(d))}>
                        {d.nome}
                      </button>
                      <p className="truncate text-[11px] text-muted-foreground">
                        {[d.descricao, tamanhoArquivo(d.tamanho), d.enviado_por && `por ${d.enviado_por}`].filter(Boolean).join(" · ")}
                      </p>
                    </td>
                    <td className="px-3 py-2">{d.tipo ?? "—"}</td>
                    <td className="px-3 py-2 tabular-nums">{data(d.data ?? d.criado_em)}</td>
                    {podeEditar && (
                      <td className="px-3 py-2">
                        <NativeSelect
                          aria-label="Pasta"
                          value={d.pasta_id ?? ""}
                          className="h-8 w-40"
                          onChange={(e) => mover.mutate({ d, pasta_id: e.target.value ? Number(e.target.value) : null })}
                        >
                          <option value="">Sem pasta</option>
                          {pastas.map((p) => (
                            <option key={p.id} value={p.id}>
                              {p.nome}
                            </option>
                          ))}
                        </NativeSelect>
                      </td>
                    )}
                    <td className="px-3 py-2 text-right whitespace-nowrap">
                      <Button variant="ghost" size="icon-sm" aria-label="Baixar" onClick={() => baixar(`${arquivo(d)}?download=true`, {}, d.nome)}>
                        <Download />
                      </Button>
                      {podeExcluir && (
                        <Button variant="ghost" size="icon-sm" aria-label="Excluir" onClick={() => setExcluir(d)}>
                          <Trash2 />
                        </Button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <FormDialog
        open={novaPasta !== null}
        onOpenChange={(o) => !o && setNovaPasta(null)}
        titulo="Nova pasta"
        salvando={criarPasta.isPending}
        onSubmit={(e) => {
          e.preventDefault();
          if (novaPasta?.trim()) criarPasta.mutate(novaPasta.trim());
        }}
      >
        <Field label="Nome da pasta" obrigatorio>
          <Input value={novaPasta ?? ""} onChange={(e) => setNovaPasta(e.target.value)} autoFocus placeholder="Ex.: Admissão" />
        </Field>
      </FormDialog>

      <FormDialog
        open={!!enviar}
        onOpenChange={(o) => !o && setEnviar(null)}
        titulo={`Enviar ${enviar?.length ?? 0} arquivo(s)`}
        descricao={enviar?.map((f) => f.name).join(", ")}
        salvando={upload.isPending}
        rotuloSalvar="Enviar"
        onSubmit={(e) => {
          e.preventDefault();
          upload.mutate();
        }}
      >
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Tipo">
            <Input list="rh-tipos-doc" value={meta.tipo} onChange={(e) => setMeta({ ...meta, tipo: e.target.value })} />
            <datalist id="rh-tipos-doc">
              {TIPOS.map((t) => (
                <option key={t} value={t} />
              ))}
            </datalist>
          </Field>
          <Field label="Data do documento">
            <Input type="date" value={meta.data} onChange={(e) => setMeta({ ...meta, data: e.target.value })} />
          </Field>
          <Field label="Pasta">
            <NativeSelect value={meta.pasta_id} onChange={(e) => setMeta({ ...meta, pasta_id: e.target.value })}>
              <option value="">Sem pasta</option>
              {pastas.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.nome}
                </option>
              ))}
            </NativeSelect>
          </Field>
          <Field label="Descrição">
            <Input value={meta.descricao} onChange={(e) => setMeta({ ...meta, descricao: e.target.value })} />
          </Field>
        </div>
      </FormDialog>

      <ConfirmDialog
        open={!!excluir}
        onOpenChange={(o) => !o && setExcluir(null)}
        titulo={`Excluir ${excluir?.nome ?? ""}?`}
        descricao="O arquivo é apagado do servidor."
        confirmar="Excluir"
        destrutivo
        carregando={remover.isPending}
        onConfirm={() => excluir && remover.mutate(excluir.id)}
      />
      <ConfirmDialog
        open={excluirPasta}
        onOpenChange={setExcluirPasta}
        titulo={`Excluir a pasta ${pastaSel?.nome ?? ""}?`}
        descricao='Os documentos dela não somem: ficam em "Sem pasta".'
        confirmar="Excluir pasta"
        destrutivo
        carregando={removerPasta.isPending}
        onConfirm={() => pastaSel && removerPasta.mutate(pastaSel.id)}
      />
    </Secao>
  );
}
