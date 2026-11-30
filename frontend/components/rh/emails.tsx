"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Eye, Mail, Send } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { EmptyState } from "@/components/mayacorp/empty-state";
import { Field, NativeSelect } from "@/components/mayacorp/form";
import { FormDialog } from "@/components/mayacorp/form-dialog";
import { Pill } from "@/components/mayacorp/status-badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Switch } from "@/components/ui/switch";
import { Textarea } from "@/components/ui/textarea";
import { api } from "@/lib/api";
import { dataHora, moeda } from "@/lib/format";
import { competenciaRotulo, type EmailEnviado, mesAnterior, mesParaData, type ModeloEmail, type Previa } from "@/lib/rh";

import { MesInput, Secao } from "./comum";

function EnviarDialog({ usuarioId, open, onOpenChange }: { usuarioId: number; open: boolean; onOpenChange: (o: boolean) => void }) {
  const qc = useQueryClient();
  const modelos = useQuery({ queryKey: ["rh", "modelos-email"], queryFn: () => api.get<ModeloEmail[]>("/rh/modelos-email") });
  const [f, setF] = useState<{ modelo: string; assunto: string; corpo: string; mes: string; anexar: boolean } | null>(null);
  const ativos = (modelos.data ?? []).filter((m) => m.ativo);
  // o formulário nasce com o primeiro modelo, assim que a lista chega
  const form = f ?? (ativos[0] ? { modelo: String(ativos[0].id), assunto: ativos[0].assunto, corpo: ativos[0].corpo, mes: mesAnterior(), anexar: ativos[0].anexar_recibo } : null);
  const previa = useQuery({
    queryKey: ["rh", "previa-email", usuarioId, form?.assunto, form?.corpo, form?.mes],
    queryFn: () => api.post<Previa>(`/rh/colaboradores/${usuarioId}/emails/previa`, { assunto: form!.assunto, corpo: form!.corpo, competencia: mesParaData(form!.mes) }),
    enabled: !!form?.mes && !!form.corpo,
  });
  const enviar = useMutation({
    mutationFn: () =>
      api.post<EmailEnviado>(`/rh/colaboradores/${usuarioId}/emails`, {
        modelo_id: form!.modelo ? Number(form!.modelo) : null,
        assunto: form!.assunto,
        corpo: form!.corpo,
        competencia: mesParaData(form!.mes),
        anexar_recibo: form!.anexar,
      }),
    onSuccess: (r) => {
      if (r.sucesso) toast.success(`E-mail enviado para ${r.destinatario}.`);
      else toast.error(r.erro ?? "O e-mail não saiu.");
      qc.invalidateQueries({ queryKey: ["rh", "emails", usuarioId] });
      qc.invalidateQueries({ queryKey: ["rh", "recibos", usuarioId] });
      onOpenChange(false);
      setF(null);
    },
  });
  const set = (p: Partial<NonNullable<typeof f>>) => form && setF({ ...form, ...p });
  return (
    <FormDialog
      open={open}
      onOpenChange={onOpenChange}
      titulo="Enviar e-mail de pagamento"
      descricao="Confira a prévia antes de enviar. A cópia configurada no RH vai junto."
      largura="xl"
      salvando={enviar.isPending}
      rotuloSalvar="Enviar"
      onSubmit={(e) => {
        e.preventDefault();
        if (form) enviar.mutate();
      }}
    >
      {!form ? (
        <p className="text-sm text-muted-foreground">Carregando os modelos…</p>
      ) : (
        <div className="grid gap-5 lg:grid-cols-2">
          <div className="space-y-3">
            <div className="grid gap-3 sm:grid-cols-2">
              <Field label="Modelo">
                <NativeSelect
                  value={form.modelo}
                  onChange={(e) => {
                    const m = ativos.find((x) => String(x.id) === e.target.value);
                    set(m ? { modelo: String(m.id), assunto: m.assunto, corpo: m.corpo, anexar: m.anexar_recibo } : { modelo: "" });
                  }}
                >
                  <option value="">Sem modelo</option>
                  {ativos.map((m) => (
                    <option key={m.id} value={m.id}>
                      {m.nome}
                    </option>
                  ))}
                </NativeSelect>
              </Field>
              <Field label="Competência">
                <MesInput value={form.mes} onChange={(mes) => set({ mes })} />
              </Field>
            </div>
            <Field label="Assunto">
              <Input value={form.assunto} onChange={(e) => set({ assunto: e.target.value })} />
            </Field>
            <Field label="Mensagem" dica="Marcadores como {nome}, {competencia} e {tabela_pagamentos} são trocados no envio.">
              <Textarea rows={10} value={form.corpo} onChange={(e) => set({ corpo: e.target.value })} className="font-mono text-xs" />
            </Field>
            <label className="flex items-center gap-2 text-sm">
              <Switch checked={form.anexar} onCheckedChange={(v) => set({ anexar: v })} /> Anexar o recibo do mês (gera se ainda não houver)
            </label>
          </div>
          <div className="min-w-0 rounded-xl border bg-muted/30 p-4">
            <p className="mb-1 flex items-center gap-1.5 text-xs font-medium text-muted-foreground">
              <Eye className="size-3.5" /> Prévia
            </p>
            {previa.data ? (
              <>
                <p className="text-xs text-muted-foreground">
                  Para <strong>{previa.data.destinatario ?? "—"}</strong>
                  {previa.data.copia.length > 0 && <> · cópia {previa.data.copia.join(", ")}</>}
                </p>
                <p className="mt-2 font-semibold">{previa.data.assunto}</p>
                <div className="mt-3 rounded-lg bg-white p-3 text-sm text-[#0f1729]" dangerouslySetInnerHTML={{ __html: previa.data.html }} />
                <p className="mt-2 text-xs text-muted-foreground">
                  {previa.data.qtd_verbas} verba(s) no mês · total {moeda(previa.data.total)}
                </p>
              </>
            ) : (
              <p className="text-sm text-muted-foreground">{previa.isError ? "Não foi possível montar a prévia." : "Montando a prévia…"}</p>
            )}
          </div>
        </div>
      )}
    </FormDialog>
  );
}

/** Aba E-mails da ficha: envio manual com prévia e o histórico (manuais e agendados). */
export function EmailsColaborador({ usuarioId, podeEditar }: { usuarioId: number; podeEditar: boolean }) {
  const q = useQuery({ queryKey: ["rh", "emails", usuarioId], queryFn: () => api.get<EmailEnviado[]>(`/rh/colaboradores/${usuarioId}/emails`) });
  const [enviar, setEnviar] = useState(false);
  const [ver, setVer] = useState<EmailEnviado | null>(null);
  const lista = q.data ?? [];
  return (
    <Secao
      titulo="E-mails de pagamento"
      descricao="O que saiu para o colaborador, pelo botão ou pelo agendamento."
      acoes={
        podeEditar && (
          <Button size="sm" onClick={() => setEnviar(true)}>
            <Send /> Enviar e-mail
          </Button>
        )
      }
    >
      {lista.length === 0 ? (
        <EmptyState icone={Mail} titulo="Nenhum e-mail enviado" className="py-8" />
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[640px] text-sm">
            <thead className="border-b text-left text-xs text-muted-foreground">
              <tr>
                <th className="py-2 pr-3 font-medium">Quando</th>
                <th className="px-3 py-2 font-medium">Assunto</th>
                <th className="px-3 py-2 font-medium">Competência</th>
                <th className="px-3 py-2 font-medium">Situação</th>
              </tr>
            </thead>
            <tbody className="divide-y">
              {lista.map((e) => (
                <tr key={e.id} className="cursor-pointer hover:bg-accent/50" onClick={() => setVer(e)}>
                  <td className="py-2 pr-3 whitespace-nowrap tabular-nums">{dataHora(e.criado_em)}</td>
                  <td className="max-w-80 px-3 py-2">
                    <p className="truncate">{e.assunto}</p>
                    <p className="truncate text-[11px] text-muted-foreground">
                      {e.automatico ? "Agendado" : (e.enviado_por ?? "—")} · para {e.destinatario}
                    </p>
                  </td>
                  <td className="px-3 py-2 capitalize">{competenciaRotulo(e.competencia)}</td>
                  <td className="px-3 py-2">{e.sucesso ? <Pill tom="success">Enviado</Pill> : <Pill tom="danger">Falhou</Pill>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <EnviarDialog usuarioId={usuarioId} open={enviar} onOpenChange={setEnviar} />
      <FormDialog
        open={!!ver}
        onOpenChange={(o) => !o && setVer(null)}
        titulo={ver?.assunto ?? ""}
        descricao={ver ? `Para ${ver.destinatario}${ver.copia.length ? ` · cópia ${ver.copia.join(", ")}` : ""}` : undefined}
        rotuloSalvar="Fechar"
        onSubmit={(e) => {
          e.preventDefault();
          setVer(null);
        }}
      >
        {ver?.erro && <p className="mb-3 rounded-lg bg-danger/10 p-2 text-sm text-danger-ink">{ver.erro}</p>}
        <pre className="text-sm whitespace-pre-wrap font-sans">{ver?.corpo}</pre>
      </FormDialog>
    </Secao>
  );
}
