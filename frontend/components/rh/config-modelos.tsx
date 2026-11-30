"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { FileText, Mail, Pencil, Plus, Trash2 } from "lucide-react";
import { useRef, useState } from "react";
import { toast } from "sonner";

import { ConfirmDialog } from "@/components/mayacorp/confirm-dialog";
import { EmptyState } from "@/components/mayacorp/empty-state";
import { Field } from "@/components/mayacorp/form";
import { FormDialog } from "@/components/mayacorp/form-dialog";
import { Pill } from "@/components/mayacorp/status-badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Switch } from "@/components/ui/switch";
import { Textarea } from "@/components/ui/textarea";
import { api } from "@/lib/api";
import type { Marcador, ModeloEmail, ModeloRecibo } from "@/lib/rh";

import { Secao } from "./comum";

/** Lista de marcadores; clicar insere no texto (na posição do cursor). */
export function Marcadores({ onInserir }: { onInserir: (m: string) => void }) {
  const q = useQuery({ queryKey: ["rh", "marcadores"], queryFn: () => api.get<Marcador[]>("/rh/modelos-email/marcadores"), staleTime: Infinity });
  const grupos = Object.entries(
    (q.data ?? []).reduce<Record<string, Marcador[]>>((a, m) => {
      (a[m.grupo] ??= []).push(m);
      return a;
    }, {}),
  );
  return (
    <div className="max-h-[52dvh] space-y-3 overflow-y-auto pr-1">
      {grupos.map(([g, lista]) => (
        <div key={g}>
          <p className="mb-1 text-[11px] font-medium tracking-wide text-muted-foreground uppercase">{g}</p>
          <div className="flex flex-wrap gap-1">
            {lista.map((m) => (
              <button
                key={m.marcador}
                type="button"
                title={m.descricao}
                onClick={() => onInserir(m.marcador)}
                className="rounded-md border bg-muted/40 px-1.5 py-0.5 font-mono text-[11px] hover:border-brand/40 hover:bg-brand/10"
              >
                {m.marcador}
              </button>
            ))}
          </div>
        </div>
      ))}
    </div>
  );
}

function useInserir(valor: string, setValor: (v: string) => void) {
  const ref = useRef<HTMLTextAreaElement>(null);
  const inserir = (m: string) => {
    const el = ref.current;
    if (!el) return setValor(valor + m);
    const [a, b] = [el.selectionStart ?? valor.length, el.selectionEnd ?? valor.length];
    setValor(valor.slice(0, a) + m + valor.slice(b));
    requestAnimationFrame(() => {
      el.focus();
      el.setSelectionRange(a + m.length, a + m.length);
    });
  };
  return { ref, inserir };
}

// ---------------------------------------------------------------- e-mail
function ModeloEmailDialog({ modelo, onOpenChange }: { modelo: Partial<ModeloEmail>; onOpenChange: (o: boolean) => void }) {
  const qc = useQueryClient();
  const [f, setF] = useState({ nome: "", assunto: "", corpo: "", anexar_recibo: false, ativo: true, ...modelo });
  const { ref, inserir } = useInserir(f.corpo, (corpo) => setF({ ...f, corpo }));
  const salvar = useMutation({
    mutationFn: () => (modelo.id ? api.put(`/rh/modelos-email/${modelo.id}`, f) : api.post("/rh/modelos-email", f)),
    onSuccess: () => {
      toast.success("Modelo salvo.");
      qc.invalidateQueries({ queryKey: ["rh", "modelos-email"] });
      onOpenChange(false);
    },
  });
  return (
    <FormDialog
      open
      onOpenChange={onOpenChange}
      titulo={modelo.id ? "Editar modelo de e-mail" : "Novo modelo de e-mail"}
      largura="xl"
      salvando={salvar.isPending}
      onSubmit={(e) => {
        e.preventDefault();
        if (f.nome.trim() && f.assunto.trim() && f.corpo.trim()) salvar.mutate();
      }}
    >
      <div className="grid gap-5 lg:grid-cols-[1fr_16rem]">
        <div className="space-y-3">
          <Field label="Nome do modelo" obrigatorio>
            <Input value={f.nome} onChange={(e) => setF({ ...f, nome: e.target.value })} />
          </Field>
          <Field label="Assunto" obrigatorio>
            <Input value={f.assunto} onChange={(e) => setF({ ...f, assunto: e.target.value })} />
          </Field>
          <Field label="Mensagem" obrigatorio dica="Texto simples; {tabela_pagamentos} vira a tabela das verbas com o total.">
            <Textarea ref={ref} rows={12} value={f.corpo} onChange={(e) => setF({ ...f, corpo: e.target.value })} className="font-mono text-xs" />
          </Field>
          <div className="flex flex-wrap gap-5 text-sm">
            <label className="flex items-center gap-2">
              <Switch checked={f.anexar_recibo} onCheckedChange={(v) => setF({ ...f, anexar_recibo: v })} /> Anexar o recibo do mês
            </label>
            <label className="flex items-center gap-2">
              <Switch checked={f.ativo} onCheckedChange={(v) => setF({ ...f, ativo: v })} /> Ativo
            </label>
          </div>
        </div>
        <div>
          <p className="mb-2 text-sm font-medium">Marcadores</p>
          <Marcadores onInserir={inserir} />
        </div>
      </div>
    </FormDialog>
  );
}

export function ModelosEmailConfig({ podeEditar }: { podeEditar: boolean }) {
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["rh", "modelos-email"], queryFn: () => api.get<ModeloEmail[]>("/rh/modelos-email") });
  const [dlg, setDlg] = useState<Partial<ModeloEmail> | null>(null);
  const [excluir, setExcluir] = useState<ModeloEmail | null>(null);
  const remover = useMutation({
    mutationFn: (id: number) => api.del(`/rh/modelos-email/${id}`),
    onSuccess: () => {
      toast.success("Modelo excluído.");
      setExcluir(null);
      qc.invalidateQueries({ queryKey: ["rh", "modelos-email"] });
    },
  });
  return (
    <Secao
      titulo="Modelos de e-mail"
      descricao="Usados no envio manual pela ficha e no envio agendado."
      acoes={
        podeEditar && (
          <Button size="sm" onClick={() => setDlg({})}>
            <Plus /> Novo modelo
          </Button>
        )
      }
    >
      {!q.data?.length ? (
        <EmptyState icone={Mail} titulo="Nenhum modelo" className="py-8" />
      ) : (
        <ul className="divide-y">
          {q.data.map((m) => (
            <li key={m.id} className="flex items-center gap-3 py-2.5">
              <Mail className="size-4 shrink-0 text-muted-foreground" />
              <div className="min-w-0 flex-1">
                <p className="truncate text-sm font-medium">
                  {m.nome} {!m.ativo && <Pill tom="neutral">Inativo</Pill>} {m.anexar_recibo && <Pill tom="info">Anexa recibo</Pill>}
                </p>
                <p className="truncate font-mono text-xs text-muted-foreground">{m.assunto}</p>
              </div>
              {podeEditar && (
                <>
                  <Button variant="ghost" size="icon-sm" aria-label="Editar" onClick={() => setDlg(m)}>
                    <Pencil />
                  </Button>
                  <Button variant="ghost" size="icon-sm" aria-label="Excluir" onClick={() => setExcluir(m)}>
                    <Trash2 />
                  </Button>
                </>
              )}
            </li>
          ))}
        </ul>
      )}
      {dlg && <ModeloEmailDialog modelo={dlg} onOpenChange={(o) => !o && setDlg(null)} />}
      <ConfirmDialog
        open={!!excluir}
        onOpenChange={(o) => !o && setExcluir(null)}
        titulo={`Excluir o modelo ${excluir?.nome ?? ""}?`}
        descricao="O histórico de e-mails já enviados fica."
        confirmar="Excluir"
        destrutivo
        carregando={remover.isPending}
        onConfirm={() => excluir && remover.mutate(excluir.id)}
      />
    </Secao>
  );
}

// ---------------------------------------------------------------- recibo
function ModeloReciboDialog({ modelo, onOpenChange }: { modelo: Partial<ModeloRecibo>; onOpenChange: (o: boolean) => void }) {
  const qc = useQueryClient();
  const [f, setF] = useState({ nome: "", titulo: "RECIBO DE PAGAMENTO", corpo: "", incluir_tabela: true, padrao: false, ativo: true, ...modelo });
  const { ref, inserir } = useInserir(f.corpo, (corpo) => setF({ ...f, corpo }));
  const salvar = useMutation({
    mutationFn: () => (modelo.id ? api.put(`/rh/modelos-recibo/${modelo.id}`, f) : api.post("/rh/modelos-recibo", f)),
    onSuccess: () => {
      toast.success("Modelo salvo.");
      qc.invalidateQueries({ queryKey: ["rh", "modelos-recibo"] });
      onOpenChange(false);
    },
  });
  return (
    <FormDialog
      open
      onOpenChange={onOpenChange}
      titulo={modelo.id ? "Editar modelo de recibo" : "Novo modelo de recibo"}
      largura="xl"
      salvando={salvar.isPending}
      onSubmit={(e) => {
        e.preventDefault();
        if (f.nome.trim() && f.titulo.trim() && f.corpo.trim()) salvar.mutate();
      }}
    >
      <div className="grid gap-5 lg:grid-cols-[1fr_16rem]">
        <div className="space-y-3">
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label="Nome do modelo" obrigatorio>
              <Input value={f.nome} onChange={(e) => setF({ ...f, nome: e.target.value })} />
            </Field>
            <Field label="Título do documento" obrigatorio>
              <Input value={f.titulo} onChange={(e) => setF({ ...f, titulo: e.target.value })} />
            </Field>
          </div>
          <Field label="Texto do recibo" obrigatorio dica="Linha em branco separa parágrafos. Local, data e assinatura entram sozinhos no fim.">
            <Textarea ref={ref} rows={12} value={f.corpo} onChange={(e) => setF({ ...f, corpo: e.target.value })} />
          </Field>
          <div className="flex flex-wrap gap-5 text-sm">
            <label className="flex items-center gap-2">
              <Switch checked={f.incluir_tabela} onCheckedChange={(v) => setF({ ...f, incluir_tabela: v })} /> Tabela das verbas depois do texto
            </label>
            <label className="flex items-center gap-2">
              <Switch checked={f.padrao} onCheckedChange={(v) => setF({ ...f, padrao: v })} /> Modelo padrão
            </label>
            <label className="flex items-center gap-2">
              <Switch checked={f.ativo} onCheckedChange={(v) => setF({ ...f, ativo: v })} /> Ativo
            </label>
          </div>
        </div>
        <div>
          <p className="mb-2 text-sm font-medium">Marcadores</p>
          <Marcadores onInserir={inserir} />
        </div>
      </div>
    </FormDialog>
  );
}

export function ModelosReciboConfig({ podeEditar }: { podeEditar: boolean }) {
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["rh", "modelos-recibo"], queryFn: () => api.get<ModeloRecibo[]>("/rh/modelos-recibo") });
  const [dlg, setDlg] = useState<Partial<ModeloRecibo> | null>(null);
  const [excluir, setExcluir] = useState<ModeloRecibo | null>(null);
  const remover = useMutation({
    mutationFn: (id: number) => api.del(`/rh/modelos-recibo/${id}`),
    onSuccess: () => {
      toast.success("Modelo excluído.");
      setExcluir(null);
      qc.invalidateQueries({ queryKey: ["rh", "modelos-recibo"] });
    },
  });
  return (
    <Secao
      titulo="Modelos de recibo"
      descricao="O texto do PDF do recibo do mês. O padrão é o usado quando ninguém escolhe outro."
      acoes={
        podeEditar && (
          <Button size="sm" onClick={() => setDlg({})}>
            <Plus /> Novo modelo
          </Button>
        )
      }
    >
      {!q.data?.length ? (
        <EmptyState icone={FileText} titulo="Nenhum modelo" className="py-8" />
      ) : (
        <ul className="divide-y">
          {q.data.map((m) => (
            <li key={m.id} className="flex items-center gap-3 py-2.5">
              <FileText className="size-4 shrink-0 text-muted-foreground" />
              <div className="min-w-0 flex-1">
                <p className="truncate text-sm font-medium">
                  {m.nome} {m.padrao && <Pill tom="brand">Padrão</Pill>} {!m.ativo && <Pill tom="neutral">Inativo</Pill>}
                </p>
                <p className="truncate text-xs text-muted-foreground">{m.titulo}</p>
              </div>
              {podeEditar && (
                <>
                  <Button variant="ghost" size="icon-sm" aria-label="Editar" onClick={() => setDlg(m)}>
                    <Pencil />
                  </Button>
                  <Button variant="ghost" size="icon-sm" aria-label="Excluir" onClick={() => setExcluir(m)}>
                    <Trash2 />
                  </Button>
                </>
              )}
            </li>
          ))}
        </ul>
      )}
      {dlg && <ModeloReciboDialog modelo={dlg} onOpenChange={(o) => !o && setDlg(null)} />}
      <ConfirmDialog
        open={!!excluir}
        onOpenChange={(o) => !o && setExcluir(null)}
        titulo={`Excluir o modelo ${excluir?.nome ?? ""}?`}
        descricao="Os recibos já gerados ficam."
        confirmar="Excluir"
        destrutivo
        carregando={remover.isPending}
        onConfirm={() => excluir && remover.mutate(excluir.id)}
      />
    </Secao>
  );
}
