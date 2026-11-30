"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Ban, Check, Paperclip, Send, X } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { Field, NativeSelect } from "@/components/mayacorp/form";
import { FormDialog } from "@/components/mayacorp/form-dialog";
import { Pill } from "@/components/mayacorp/status-badge";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { Textarea } from "@/components/ui/textarea";
import { abrirArquivo, api } from "@/lib/api";
import { data, dataHora } from "@/lib/format";
import {
  type AusenciaDetalhe,
  type PeriodoOut,
  type PessoaRH,
  periodoTexto,
  ROTULO_STATUS,
  type StatusAusencia,
  TOM_PERIODO,
  TOM_STATUS,
  type TipoParaPedir,
  unidadeDias,
} from "@/lib/rh_ausencias";
import { cn } from "@/lib/utils";

/** Pessoas ativas (colaboradores) pela rota do assunto, que segue a permissão daquela tela. */
export function usePessoasRH(base: "/rh/ferias" | "/rh/beneficios" | "/rh/onboarding", enabled = true, todos = false) {
  return useQuery({ queryKey: ["rh-aus", "pessoas", base, todos], queryFn: () => api.get<PessoaRH[]>(`${base}/pessoas`, { todos }), enabled });
}

export function SituacaoPedido({ status }: { status: StatusAusencia }) {
  return <Pill tom={TOM_STATUS[status]}>{ROTULO_STATUS[status]}</Pill>;
}

export function CorTipo({ cor, nome }: { cor: string; nome: string }) {
  return (
    <span className="inline-flex items-center gap-1.5">
      <span className="size-2.5 shrink-0 rounded-full" style={{ background: cor }} />
      <span className="truncate">{nome}</span>
    </span>
  );
}

export const hojeIso = () => new Date().toLocaleDateString("sv-SE");

// ------------------------------------------------------------------ pedir ausência
/** Pedido de férias/ausência. Sem `pessoas`, é o próprio usuário (Meu RH); com elas, o RH escolhe o colaborador. */
export function PedidoDialog({
  open,
  onOpenChange,
  tipos,
  pessoas,
  usuarioFixo,
  saldo,
  contagem = "corridos",
}: {
  open: boolean;
  onOpenChange: (o: boolean) => void;
  tipos: TipoParaPedir[];
  pessoas?: PessoaRH[];
  usuarioFixo?: number;
  saldo?: number;
  contagem?: "corridos" | "uteis";
}) {
  const qc = useQueryClient();
  const rh = !!pessoas;
  const [f, setF] = useState({ usuario_id: usuarioFixo ?? 0, tipo_id: 0, data_inicio: "", data_fim: "", meio_periodo: false, observacao: "" });
  const [arquivo, setArquivo] = useState<File | null>(null);
  const tipo = tipos.find((t) => t.id === f.tipo_id);
  const salvar = useMutation({
    mutationFn: () => {
      const fd = new FormData();
      if (rh) fd.set("usuario_id", String(f.usuario_id));
      fd.set("tipo_id", String(f.tipo_id));
      fd.set("data_inicio", f.data_inicio);
      fd.set("data_fim", f.meio_periodo ? f.data_inicio : f.data_fim);
      fd.set("meio_periodo", String(f.meio_periodo));
      if (f.observacao.trim()) fd.set("observacao", f.observacao.trim());
      if (arquivo) fd.set("anexo", arquivo);
      return api.post<AusenciaDetalhe>(rh ? "/rh/ausencias" : "/rh/eu/ausencias", fd);
    },
    onSuccess: (a) => {
      toast.success(a.status === "aprovada" ? `${a.tipo_nome} registrada.` : "Pedido enviado para aprovação.");
      qc.invalidateQueries({ queryKey: ["rh-aus"] });
      onOpenChange(false);
      setF({ usuario_id: usuarioFixo ?? 0, tipo_id: 0, data_inicio: "", data_fim: "", meio_periodo: false, observacao: "" });
      setArquivo(null);
    },
  });
  return (
    <FormDialog
      open={open}
      onOpenChange={onOpenChange}
      titulo={rh ? "Registrar ausência" : "Pedir férias ou ausência"}
      descricao={rh ? "O pedido segue o mesmo fluxo de aprovação do tipo escolhido." : "Quem aprova recebe o pedido por e-mail."}
      salvando={salvar.isPending}
      rotuloSalvar={rh ? "Registrar" : "Enviar pedido"}
      onSubmit={(e) => {
        e.preventDefault();
        if (rh && !f.usuario_id) return toast.error("Escolha o colaborador.");
        if (!f.tipo_id) return toast.error("Escolha o tipo.");
        if (!f.data_inicio || (!f.meio_periodo && !f.data_fim)) return toast.error("Informe as datas.");
        if (tipo?.exige_anexo && !arquivo) return toast.error(`${tipo.nome} exige anexo.`);
        salvar.mutate();
      }}
    >
      <div className="grid gap-4 sm:grid-cols-2">
        {rh && (
          <Field label="Colaborador" obrigatorio className="sm:col-span-2">
            <NativeSelect value={f.usuario_id || ""} onChange={(e) => setF({ ...f, usuario_id: Number(e.target.value) })}>
              <option value="">Escolha…</option>
              {pessoas!.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.nome}
                </option>
              ))}
            </NativeSelect>
          </Field>
        )}
        <Field label="Tipo" obrigatorio className="sm:col-span-2" dica={
          tipo?.reserva_de_ferias
            ? "Reserva: garante datas de um período que ainda não fechou. O RH confere e, ao aprovar, vira Férias."
            : tipo?.desconta_ferias && saldo != null
              ? `Disponível para pedir hoje: ${saldo} ${unidadeDias(contagem)}.`
              : tipo && !tipo.exige_aprovacao
                ? "Este tipo entra aprovado na hora."
                : undefined
        }>
          <NativeSelect value={f.tipo_id || ""} onChange={(e) => setF({ ...f, tipo_id: Number(e.target.value) })}>
            <option value="">Escolha…</option>
            {tipos.map((t) => (
              <option key={t.id} value={t.id}>
                {t.nome}
              </option>
            ))}
          </NativeSelect>
        </Field>
        <Field label={f.meio_periodo ? "Dia" : "Início"} obrigatorio>
          <Input type="date" value={f.data_inicio} onChange={(e) => setF({ ...f, data_inicio: e.target.value, data_fim: f.data_fim || e.target.value })} />
        </Field>
        {!f.meio_periodo && (
          <Field label="Fim" obrigatorio>
            <Input type="date" value={f.data_fim} min={f.data_inicio || undefined} onChange={(e) => setF({ ...f, data_fim: e.target.value })} />
          </Field>
        )}
        <label className="flex items-center gap-2 text-sm sm:col-span-2">
          <Checkbox checked={f.meio_periodo} onCheckedChange={(v) => setF({ ...f, meio_periodo: !!v })} /> Meio período (um dia só)
        </label>
        <Field label="Observação" className="sm:col-span-2">
          <Textarea rows={3} value={f.observacao} onChange={(e) => setF({ ...f, observacao: e.target.value })} />
        </Field>
        <Field label={tipo?.exige_anexo ? "Anexo (obrigatório)" : "Anexo"} className="sm:col-span-2" dica="PDF, imagem ou Word, até 15 MB.">
          <Input type="file" accept=".pdf,.png,.jpg,.jpeg,.webp,.heic,.doc,.docx" onChange={(e) => setArquivo(e.target.files?.[0] ?? null)} />
        </Field>
      </div>
    </FormDialog>
  );
}

// ------------------------------------------------------------------ detalhe do pedido (histórico, decisão, conversa)
export function DetalhePedidoDialog({
  id,
  onOpenChange,
  modo,
  substitutos,
}: {
  id: number | null;
  onOpenChange: (o: boolean) => void;
  /** "rh" usa as rotas do RH; "eu" as do Meu RH (colaborador e quem aprova pelo portal). */
  modo: "rh" | "eu";
  substitutos?: PessoaRH[];
}) {
  const qc = useQueryClient();
  const base = modo === "rh" ? "/rh/ausencias" : "/rh/eu/ausencias";
  const q = useQuery({ queryKey: ["rh-aus", "pedido", modo, id], queryFn: () => api.get<AusenciaDetalhe>(`${base}/${id}`), enabled: !!id });
  const [motivo, setMotivo] = useState("");
  const [substituto, setSubstituto] = useState(0);
  const [texto, setTexto] = useState("");
  const [arquivo, setArquivo] = useState<File | null>(null);
  const atualizar = (a: AusenciaDetalhe) => {
    qc.setQueryData(["rh-aus", "pedido", modo, id], a);
    qc.invalidateQueries({ queryKey: ["rh-aus"] });
  };
  const decidir = useMutation({
    mutationFn: (acao: "aprovar" | "recusar" | "cancelar") => {
      const url =
        acao === "cancelar" ? `${base}/${id}/cancelar` : modo === "rh" ? `/rh/ausencias/${id}/${acao}` : `/rh/eu/aprovacoes/${id}/${acao}`;
      return api.post<AusenciaDetalhe>(url, { motivo: motivo.trim() || null, substituto_id: substituto || null });
    },
    onSuccess: (a) => {
      toast.success(`Pedido ${ROTULO_STATUS[a.status].toLowerCase()}.`);
      setMotivo("");
      atualizar(a);
    },
  });
  const enviar = useMutation({
    mutationFn: () => {
      const fd = new FormData();
      if (texto.trim()) fd.set("texto", texto.trim());
      if (arquivo) fd.set("anexo", arquivo);
      return api.post<AusenciaDetalhe>(`${base}/${id}/mensagens`, fd);
    },
    onSuccess: (a) => {
      setTexto("");
      setArquivo(null);
      atualizar(a);
    },
  });
  const a = q.data;
  const anexoUrl = (anid: number) => (modo === "rh" ? `/rh/ausencias/andamentos/${anid}/anexo` : `/rh/eu/andamentos/${anid}/anexo`);
  return (
    <Dialog open={!!id} onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[92dvh] overflow-y-auto sm:max-w-2xl">
        <DialogHeader>
          <DialogTitle>{a ? `${a.tipo_nome} · ${a.usuario_nome}` : "Pedido"}</DialogTitle>
          {a && (
            <DialogDescription>
              {periodoTexto(a)} · {a.dias_corridos} dia(s) corrido(s), {a.dias_uteis} útil(eis)
            </DialogDescription>
          )}
        </DialogHeader>
        {!a ? (
          <Skeleton className="h-40" />
        ) : (
          <div className="space-y-4">
            <div className="flex flex-wrap items-center gap-2 text-sm">
              <SituacaoPedido status={a.status} />
              {a.decidido_por_nome && <span className="text-muted-foreground">por {a.decidido_por_nome} em {dataHora(a.decidido_em)}</span>}
              {a.substituto_nome && <span className="text-muted-foreground">· substituto: {a.substituto_nome}</span>}
            </div>
            <ol className="space-y-2 border-l pl-4">
              {a.andamentos.map((an) => (
                <li key={an.id} className="relative">
                  <span
                    className={cn(
                      "absolute top-1.5 -left-[21px] size-2.5 rounded-full",
                      an.tipo === "aprovado" ? "bg-success" : an.tipo === "recusado" ? "bg-danger" : an.tipo === "cancelado" ? "bg-muted-foreground" : "bg-brand",
                    )}
                  />
                  <p className="text-xs text-muted-foreground">
                    {an.autor_nome ?? "Sistema"} · {dataHora(an.quando)}
                  </p>
                  {an.texto && <p className="text-sm whitespace-pre-line">{an.texto}</p>}
                  {an.anexo_nome && (
                    <button
                      type="button"
                      className="mt-1 inline-flex items-center gap-1 text-xs text-info-ink hover:underline"
                      onClick={() => abrirArquivo(anexoUrl(an.id)).catch((e) => toast.error(e.message))}
                    >
                      <Paperclip className="size-3" /> {an.anexo_nome}
                    </button>
                  )}
                </li>
              ))}
            </ol>
            {(a.pode_decidir || a.pode_cancelar) && (
              <div className="space-y-3 rounded-xl border bg-muted/30 p-3">
                <Field label={a.pode_decidir ? "Motivo (obrigatório para recusar)" : "Motivo do cancelamento"}>
                  <Input value={motivo} onChange={(e) => setMotivo(e.target.value)} maxLength={255} />
                </Field>
                {a.pode_decidir && substitutos && (
                  <Field label="Substituto enquanto estiver fora (opcional)">
                    <NativeSelect value={substituto || ""} onChange={(e) => setSubstituto(Number(e.target.value))}>
                      <option value="">Ninguém</option>
                      {substitutos
                        .filter((p) => p.id !== a.usuario_id)
                        .map((p) => (
                          <option key={p.id} value={p.id}>
                            {p.nome}
                          </option>
                        ))}
                    </NativeSelect>
                  </Field>
                )}
                <div className="flex flex-wrap justify-end gap-2">
                  {a.pode_cancelar && (
                    <Button variant="outline" disabled={decidir.isPending} onClick={() => decidir.mutate("cancelar")}>
                      <Ban /> Cancelar pedido
                    </Button>
                  )}
                  {a.pode_decidir && (
                    <>
                      <Button
                        variant="outline"
                        className="text-danger"
                        disabled={decidir.isPending}
                        onClick={() => (motivo.trim() ? decidir.mutate("recusar") : toast.error("Informe o motivo da recusa."))}
                      >
                        <X /> Recusar
                      </Button>
                      <Button disabled={decidir.isPending} onClick={() => decidir.mutate("aprovar")}>
                        <Check /> Aprovar
                      </Button>
                    </>
                  )}
                </div>
              </div>
            )}
            <form
              className="space-y-2"
              onSubmit={(e) => {
                e.preventDefault();
                if (!texto.trim() && !arquivo) return toast.error("Escreva a mensagem ou anexe um arquivo.");
                enviar.mutate();
              }}
            >
              <Textarea rows={2} placeholder="Escreva uma mensagem no pedido…" value={texto} onChange={(e) => setTexto(e.target.value)} />
              <div className="flex flex-wrap items-center justify-between gap-2">
                <Input type="file" className="max-w-xs" onChange={(e) => setArquivo(e.target.files?.[0] ?? null)} />
                <Button type="submit" variant="outline" disabled={enviar.isPending}>
                  <Send /> Enviar
                </Button>
              </div>
            </form>
          </div>
        )}
      </DialogContent>
    </Dialog>
  );
}

// ------------------------------------------------------------------ períodos aquisitivos
export function PeriodosTabela({ periodos, contagem }: { periodos: PeriodoOut[]; contagem: "corridos" | "uteis" }) {
  if (!periodos.length) return <p className="p-4 text-sm text-muted-foreground">Sem data de admissão na ficha: não há períodos de férias.</p>;
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[560px] text-sm">
        <thead className="border-b bg-muted/40 text-left text-xs text-muted-foreground">
          <tr>
            <th className="px-4 py-2 font-medium">Período</th>
            <th className="px-3 py-2 text-right font-medium">Direito</th>
            <th className="px-3 py-2 text-right font-medium">Usados</th>
            <th className="px-3 py-2 text-right font-medium">Saldo</th>
            <th className="px-3 py-2 font-medium">Tirar até</th>
            <th className="px-3 py-2 font-medium">Situação</th>
          </tr>
        </thead>
        <tbody className="divide-y">
          {[...periodos].reverse().map((p) => (
            <tr key={p.id}>
              <td className="px-4 py-2.5 tabular-nums">
                {data(p.inicio)} a {data(p.fim)}
              </td>
              <td className="px-3 py-2.5 text-right tabular-nums">{p.dias_direito}</td>
              <td className="px-3 py-2.5 text-right tabular-nums">{p.dias_usados}</td>
              <td className="px-3 py-2.5 text-right font-semibold tabular-nums">{p.saldo}</td>
              <td className="px-3 py-2.5 tabular-nums">{data(p.limite)}</td>
              <td className="px-3 py-2.5">
                <Pill tom={TOM_PERIODO[p.status]}>{p.status_rotulo}</Pill>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="px-4 py-2 text-[11px] text-muted-foreground">Contagem em {unidadeDias(contagem)}. Cada período deve ser tirado nos 12 meses seguintes ao fim.</p>
    </div>
  );
}
