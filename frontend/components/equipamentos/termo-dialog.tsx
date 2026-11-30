"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Copy, FileText, Loader2, Mail, Send, Trash2 } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { EmailChips } from "@/components/mayacorp/email-chips";
import { Field } from "@/components/mayacorp/form";
import { Pill } from "@/components/mayacorp/status-badge";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { Textarea } from "@/components/ui/textarea";
import { abrirArquivo, api } from "@/lib/api";
import { type EnvioOut, ROTULO_STATUS_TERMO, type TermoDetalhe } from "@/lib/equipamentos";
import { dataHora, moeda } from "@/lib/format";

/** Prévia do e-mail num quadro isolado (o HTML vem do servidor). */
export function PreviaEmail({ html }: { html: string }) {
  return (
    <iframe
      title="Prévia do e-mail"
      sandbox=""
      srcDoc={`<div style="font-family:system-ui,sans-serif;font-size:14px;color:#0f1729">${html}</div>`}
      className="h-72 w-full rounded-lg border bg-white"
    />
  );
}

const TOM = { rascunho: "neutral", enviado: "info", aceito: "success", recusado: "danger" } as const;

/** O termo de uma pessoa: lista, texto, PDF e o envio por e-mail com o link de aceite. */
export function TermoDialog({ termoId, onClose }: { termoId: number | null; onClose: () => void }) {
  const qc = useQueryClient();
  const q = useQuery({
    queryKey: ["equipamentos", "termo", termoId],
    queryFn: () => api.get<TermoDetalhe>(`/equipamentos/termos/${termoId}`),
    enabled: !!termoId,
  });
  const t = q.data;
  return (
    <Dialog open={!!termoId} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-h-[92dvh] gap-0 overflow-hidden p-0 sm:max-w-3xl">
        <DialogHeader className="border-b p-5">
          <DialogTitle className="flex flex-wrap items-center gap-2 text-lg">
            Termo nº {termoId}
            {t && <Pill tom={TOM[t.status]}>{ROTULO_STATUS_TERMO[t.status]}</Pill>}
          </DialogTitle>
          <DialogDescription>
            {t ? `${t.pessoa_nome} · ${t.qtd_itens} item(ns) · ${moeda(t.total)} · gerado em ${dataHora(t.criado_em)}` : "Carregando…"}
          </DialogDescription>
        </DialogHeader>
        <div className="max-h-[calc(92dvh-9rem)] overflow-y-auto p-5">
          {!t ? (
            <Skeleton className="h-64 w-full" />
          ) : (
            <Conteudo
              t={t}
              onMudou={() => qc.invalidateQueries({ queryKey: ["equipamentos"] })}
              onClose={onClose}
            />
          )}
        </div>
      </DialogContent>
    </Dialog>
  );
}

function Conteudo({ t, onMudou, onClose }: { t: TermoDetalhe; onMudou: () => void; onClose: () => void }) {
  const [para, setPara] = useState<string[]>(t.email_para);
  const [assunto, setAssunto] = useState(t.email_assunto);
  const [recado, setRecado] = useState("");
  const podeEnviar = t.status === "rascunho" || t.status === "enviado";
  const enviar = useMutation({
    mutationFn: () => api.post<TermoDetalhe>(`/equipamentos/termos/${t.id}/enviar`, { para, assunto, recado }),
    onSuccess: () => {
      toast.success(`Termo enviado para ${para.join(", ")}. Quando a pessoa responder, a situação muda aqui.`);
      onMudou();
      onClose();
    },
    onError: (e: Error) => (toast.error(e.message), onMudou()),
  });
  const descartar = useMutation({
    mutationFn: () => api.post(`/equipamentos/termos/${t.id}/descartar`),
    onSuccess: () => (toast.success("Rascunho descartado"), onMudou(), onClose()),
  });

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap gap-2">
        <Button variant="outline" size="sm" onClick={() => abrirArquivo(`/equipamentos/termos/${t.id}/pdf`).catch(() => toast.error("Não consegui abrir o PDF."))}>
          <FileText /> Ver o PDF
        </Button>
        {t.link && (
          <Button
            variant="outline"
            size="sm"
            onClick={() => navigator.clipboard.writeText(t.link!).then(() => toast.success("Link de aceite copiado"))}
          >
            <Copy /> Copiar o link de aceite
          </Button>
        )}
        {t.status === "rascunho" && (
          <Button variant="ghost" size="sm" className="text-danger" disabled={descartar.isPending} onClick={() => descartar.mutate()}>
            <Trash2 /> Descartar rascunho
          </Button>
        )}
      </div>

      {(t.status === "aceito" || t.status === "recusado") && (
        <div className={t.status === "aceito" ? "rounded-xl bg-success/10 p-3 text-sm" : "rounded-xl bg-danger/10 p-3 text-sm"}>
          {t.status === "aceito" ? (
            <>
              Aceito por <b>{t.aceito_nome ?? t.pessoa_nome}</b> em {dataHora(t.respondido_em)}{" "}
              {t.aceito_via === "link" ? "pelo link do e-mail" : "no sistema (Meu RH)"}
              {t.aceito_ip ? `, IP ${t.aceito_ip}` : ""}.
            </>
          ) : (
            <>
              Em {dataHora(t.respondido_em)}, a pessoa disse que a lista não confere: <i>“{t.observacao}”</i>. Corrija os itens e gere um
              termo novo.
            </>
          )}
        </div>
      )}

      <div className="overflow-x-auto rounded-xl border">
        <table className="w-full text-sm">
          <thead className="bg-muted/40 text-left text-xs text-muted-foreground">
            <tr>
              <th className="px-3 py-2 font-medium">Nº</th>
              <th className="px-3 py-2 font-medium">Equipamento</th>
              <th className="px-3 py-2 font-medium">Marca / modelo</th>
              <th className="px-3 py-2 font-medium">Série</th>
              <th className="px-3 py-2 text-right font-medium">Valor</th>
            </tr>
          </thead>
          <tbody className="divide-y">
            {t.itens.map((i) => (
              <tr key={i.id}>
                <td className="px-3 py-2 font-mono text-xs">{i.numero || "—"}</td>
                <td className="px-3 py-2">{i.nome}</td>
                <td className="px-3 py-2">{[i.marca, i.modelo].filter(Boolean).join(" ") || "—"}</td>
                <td className="px-3 py-2 font-mono text-xs">{i.serie || "—"}</td>
                <td className="px-3 py-2 text-right font-mono">{i.valor ? moeda(i.valor) : "—"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <details className="rounded-xl border p-3 text-sm">
        <summary className="cursor-pointer font-medium">Texto do termo</summary>
        <p className="mt-3 whitespace-pre-line text-muted-foreground">{t.texto}</p>
      </details>

      {podeEnviar && (
        <div className="space-y-3 rounded-xl border bg-muted/20 p-4">
          <h3 className="flex items-center gap-2 text-sm font-semibold">
            <Mail className="size-4" /> {t.status === "enviado" ? "Reenviar (lembrete)" : "Enviar por e-mail"}
          </h3>
          <Field label="Para" obrigatorio>
            <EmailChips value={para} onChange={setPara} placeholder="e-mail da pessoa" />
          </Field>
          <Field label="Assunto">
            <Input value={assunto} onChange={(e) => setAssunto(e.target.value)} maxLength={255} />
          </Field>
          <Field label="Recado (opcional, vai no começo do e-mail)">
            <Textarea value={recado} onChange={(e) => setRecado(e.target.value)} rows={2} />
          </Field>
          <PreviaEmail html={t.email_corpo} />
          <p className="text-xs text-muted-foreground">O PDF vai em anexo. O link permite conferir e aceitar sem entrar no sistema.</p>
          <DialogFooter className="m-0 bg-transparent p-0">
            <Button disabled={enviar.isPending || para.length === 0} onClick={() => enviar.mutate()}>
              {enviar.isPending ? <Loader2 className="animate-spin" /> : <Send />} Enviar o termo
            </Button>
          </DialogFooter>
        </div>
      )}
    </div>
  );
}

/** Aviso ao financeiro: e-mail com os itens que estão com a pessoa (como o RCA faz). */
export function FinanceiroDialog({ usuarioId, open, onOpenChange }: { usuarioId: number; open: boolean; onOpenChange: (o: boolean) => void }) {
  const q = useQuery({
    queryKey: ["equipamentos", "aviso-financeiro", usuarioId],
    queryFn: () => api.get<{ para: string[]; assunto: string; corpo: string; qtd: number }>(`/equipamentos/pessoas/${usuarioId}/aviso-financeiro`),
    enabled: open,
  });
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[92dvh] overflow-y-auto sm:max-w-2xl">
        <DialogHeader>
          <DialogTitle>Avisar o financeiro</DialogTitle>
          <DialogDescription>E-mail com a lista de equipamentos que está com a pessoa, com os valores.</DialogDescription>
        </DialogHeader>
        {q.data ? <FinanceiroForm key={usuarioId} usuarioId={usuarioId} previa={q.data} onFeito={() => onOpenChange(false)} /> : <Skeleton className="h-64" />}
      </DialogContent>
    </Dialog>
  );
}

function FinanceiroForm({
  usuarioId,
  previa,
  onFeito,
}: {
  usuarioId: number;
  previa: { para: string[]; assunto: string; corpo: string; qtd: number };
  onFeito: () => void;
}) {
  const qc = useQueryClient();
  const [para, setPara] = useState(previa.para);
  const [assunto, setAssunto] = useState(previa.assunto);
  const [recado, setRecado] = useState("");
  const enviar = useMutation({
    mutationFn: () => api.post<EnvioOut>(`/equipamentos/pessoas/${usuarioId}/aviso-financeiro`, { para, assunto, recado }),
    onSuccess: () => {
      toast.success(`Financeiro avisado (${para.join(", ")}).`);
      qc.invalidateQueries({ queryKey: ["equipamentos"] });
      onFeito();
    },
    onError: (e: Error) => (toast.error(e.message), qc.invalidateQueries({ queryKey: ["equipamentos"] })),
  });
  return (
    <div className="space-y-3">
      <Field label="Para" obrigatorio dica={previa.para.length ? undefined : "Dica: deixe os e-mails do financeiro salvos em Equipamentos › Configurações."}>
        <EmailChips value={para} onChange={setPara} placeholder="e-mail do financeiro" />
      </Field>
      <Field label="Assunto">
        <Input value={assunto} onChange={(e) => setAssunto(e.target.value)} maxLength={255} />
      </Field>
      <Field label="Recado (opcional)">
        <Textarea value={recado} onChange={(e) => setRecado(e.target.value)} rows={2} />
      </Field>
      <PreviaEmail html={previa.corpo} />
      <DialogFooter>
        <Button disabled={enviar.isPending || para.length === 0} onClick={() => enviar.mutate()}>
          {enviar.isPending ? <Loader2 className="animate-spin" /> : <Send />} Enviar ao financeiro
        </Button>
      </DialogFooter>
    </div>
  );
}
