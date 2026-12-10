"use client";

// Propostas de honorários: geradas a partir da oportunidade, PDF com a identidade do escritório, envio por e-mail e
// a resposta do cliente (aceita/recusada não fecha a oportunidade sozinha).

import { useMutation, useQuery } from "@tanstack/react-query";
import { Check, Eye, FileSignature, Plus, Send, X } from "lucide-react";
import { useEffect, useState } from "react";
import { toast } from "sonner";

import { useInvalidarCrm } from "@/components/crm/oportunidade";
import { Mono } from "@/components/mayacorp/brand";
import { EmailChips } from "@/components/mayacorp/email-chips";
import { EmptyState } from "@/components/mayacorp/empty-state";
import { Field, NativeSelect } from "@/components/mayacorp/form";
import { FormDialog } from "@/components/mayacorp/form-dialog";
import { Pill } from "@/components/mayacorp/status-badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { abrirArquivo, api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { type Oportunidade, type Proposta, ROTULO_PROPOSTA, TOM_PROPOSTA, useCrmConfig } from "@/lib/crm";
import { data, moeda } from "@/lib/format";

function PropostaDialog({ op, proposta, open, onClose }: { op: Oportunidade | null; proposta: Proposta | null; open: boolean; onClose: () => void }) {
  const cfg = useCrmConfig();
  const invalidar = useInvalidarCrm();
  const validade = () => {
    const d = new Date();
    d.setDate(d.getDate() + 15);
    return d.toISOString().slice(0, 10);
  };
  const vazio = { titulo: "", escopo: "", forma_cobranca: "fixo", valor: "", valor_hora: "", horas_estimadas: "", percentual_exito: "", parcelas: "", condicoes: "", validade: "" };
  const [f, setF] = useState(vazio);
  const set = (k: keyof typeof vazio, v: string) => setF((o) => ({ ...o, [k]: v }));
  /* eslint-disable react-hooks/set-state-in-effect -- carrega ao abrir */
  useEffect(() => {
    if (!open) return;
    setF(
      proposta
        ? {
            titulo: proposta.titulo,
            escopo: proposta.escopo,
            forma_cobranca: proposta.forma_cobranca,
            valor: proposta.valor ?? "",
            valor_hora: proposta.valor_hora ?? "",
            horas_estimadas: proposta.horas_estimadas ?? "",
            percentual_exito: proposta.percentual_exito ?? "",
            parcelas: proposta.parcelas ? String(proposta.parcelas) : "",
            condicoes: proposta.condicoes ?? "",
            validade: proposta.validade ?? "",
          }
        : {
            ...vazio,
            titulo: `Proposta de honorários — ${op?.titulo ?? ""}`.slice(0, 200),
            escopo: op?.descricao ?? "",
            valor: op?.valor_estimado ?? "",
            validade: validade(),
          },
    );
    // eslint-disable-next-line react-hooks/exhaustive-deps -- `vazio` é recriado a cada render
  }, [open, proposta, op]);
  /* eslint-enable react-hooks/set-state-in-effect */
  const salvar = useMutation({
    mutationFn: () => {
      const n = (v: string) => (v === "" ? null : v);
      const body = {
        titulo: f.titulo,
        escopo: f.escopo,
        forma_cobranca: f.forma_cobranca,
        valor: f.valor || "0",
        valor_hora: n(f.valor_hora),
        horas_estimadas: n(f.horas_estimadas),
        percentual_exito: n(f.percentual_exito),
        parcelas: f.parcelas ? Number(f.parcelas) : null,
        condicoes: n(f.condicoes),
        validade: n(f.validade),
      };
      return proposta ? api.put(`/crm/propostas/${proposta.id}`, body) : api.post(`/crm/oportunidades/${op!.id}/propostas`, body);
    },
    onSuccess: () => {
      toast.success(proposta ? "Proposta atualizada" : "Proposta criada");
      invalidar();
      onClose();
    },
  });
  const forma = f.forma_cobranca;
  return (
    <FormDialog
      open={open}
      onOpenChange={(o) => !o && onClose()}
      titulo={proposta ? `Proposta nº ${String(proposta.numero).padStart(4, "0")}` : "Nova proposta de honorários"}
      largura="lg"
      salvando={salvar.isPending}
      onSubmit={(e) => {
        e.preventDefault();
        if (f.titulo.trim().length < 2 || f.escopo.trim().length < 2) return toast.error("Informe o título e o escopo.");
        salvar.mutate();
      }}
    >
      <div className="grid min-w-0 grid-cols-1 gap-4 sm:grid-cols-6">
        <Field label="Título" obrigatorio className="sm:col-span-6">
          <Input value={f.titulo} onChange={(e) => set("titulo", e.target.value)} />
        </Field>
        <Field label="Escopo dos serviços" obrigatorio className="sm:col-span-6">
          <Textarea rows={5} value={f.escopo} onChange={(e) => set("escopo", e.target.value)} placeholder="O que está incluído (e o que não está)." />
        </Field>
        <Field label="Forma de cobrança" className="sm:col-span-2">
          <NativeSelect value={forma} onChange={(e) => set("forma_cobranca", e.target.value)}>
            {Object.entries(cfg.data?.formas_cobranca ?? { fixo: "Valor fixo" }).map(([k, v]) => (
              <option key={k} value={k}>
                {v}
              </option>
            ))}
          </NativeSelect>
        </Field>
        {(forma === "fixo" || forma === "mensal" || forma === "misto") && (
          <Field label={forma === "mensal" ? "Valor mensal (R$)" : forma === "misto" ? "Parte fixa (R$)" : "Valor (R$)"} className="sm:col-span-2">
            <Input type="number" min="0" step="0.01" value={f.valor} onChange={(e) => set("valor", e.target.value)} />
          </Field>
        )}
        {forma === "mensal" && (
          <Field label="Nº de meses" className="sm:col-span-2">
            <Input type="number" min="1" value={f.parcelas} onChange={(e) => set("parcelas", e.target.value)} />
          </Field>
        )}
        {forma === "hora" && (
          <>
            <Field label="Valor da hora (R$)" className="sm:col-span-2">
              <Input type="number" min="0" step="0.01" value={f.valor_hora} onChange={(e) => set("valor_hora", e.target.value)} />
            </Field>
            <Field label="Horas estimadas" className="sm:col-span-2">
              <Input type="number" min="0" step="0.5" value={f.horas_estimadas} onChange={(e) => set("horas_estimadas", e.target.value)} />
            </Field>
          </>
        )}
        {(forma === "exito" || forma === "misto") && (
          <Field label="Êxito (%)" className="sm:col-span-2">
            <Input type="number" min="0" max="100" step="0.5" value={f.percentual_exito} onChange={(e) => set("percentual_exito", e.target.value)} />
          </Field>
        )}
        <Field label="Validade" className="sm:col-span-2">
          <Input type="date" value={f.validade} onChange={(e) => set("validade", e.target.value)} />
        </Field>
        <Field label="Condições" className="sm:col-span-6">
          <Textarea rows={3} value={f.condicoes} onChange={(e) => set("condicoes", e.target.value)} placeholder="Ex.: 50% na assinatura e 50% em 30 dias; despesas à parte." />
        </Field>
      </div>
    </FormDialog>
  );
}

function EnviarDialog({ proposta, emails, onClose }: { proposta: Proposta | null; emails: string[]; onClose: () => void }) {
  const invalidar = useInvalidarCrm();
  const [para, setPara] = useState<string[]>([]);
  const [mensagem, setMensagem] = useState("");
  /* eslint-disable react-hooks/set-state-in-effect -- carrega ao abrir */
  useEffect(() => {
    if (proposta) {
      setPara(emails);
      setMensagem("");
    }
  }, [proposta, emails]);
  /* eslint-enable react-hooks/set-state-in-effect */
  const enviar = useMutation({
    mutationFn: () => api.post(`/crm/propostas/${proposta!.id}/enviar`, { para, mensagem: mensagem || null }),
    onSuccess: () => {
      toast.success("Proposta enviada");
      invalidar();
      onClose();
    },
  });
  return (
    <FormDialog
      open={!!proposta}
      onOpenChange={(o) => !o && onClose()}
      titulo="Enviar proposta por e-mail"
      descricao="Vai pelo e-mail do sistema (Configurações › Notificações e e-mail), com o PDF em anexo."
      salvando={enviar.isPending}
      rotuloSalvar="Enviar"
      onSubmit={(e) => {
        e.preventDefault();
        if (!para.length) return toast.error("Informe ao menos um e-mail.");
        enviar.mutate();
      }}
    >
      <div className="space-y-4">
        <Field label="Para">
          <EmailChips value={para} onChange={setPara} />
        </Field>
        <Field label="Mensagem" dica="Vazio = o texto padrão com o título e a validade.">
          <Textarea rows={5} value={mensagem} onChange={(e) => setMensagem(e.target.value)} />
        </Field>
      </div>
    </FormDialog>
  );
}

export function ListaPropostas({ tomadorId, oportunidades, emails }: { tomadorId: number; oportunidades: Oportunidade[]; emails: string[] }) {
  const { pode } = useAuth();
  const invalidar = useInvalidarCrm();
  const q = useQuery({ queryKey: ["crm", "propostas", tomadorId], queryFn: () => api.get<Proposta[]>(`/crm/prospects/${tomadorId}/propostas`) });
  const [nova, setNova] = useState<Oportunidade | null>(null);
  const [editar, setEditar] = useState<Proposta | null>(null);
  const [enviar, setEnviar] = useState<Proposta | null>(null);
  const [escolhida, setEscolhida] = useState("");
  const status = useMutation({
    mutationFn: ({ p, s }: { p: Proposta; s: string }) => api.post(`/crm/propostas/${p.id}/status`, { status: s }),
    onSuccess: (_, { s }) => {
      toast.success(s === "aceita" ? "Proposta aceita. A oportunidade continua aberta: marque como ganha quando fechar." : "Resposta registrada");
      invalidar();
    },
  });
  const podeEditar = pode("crm_oportunidades.editar");
  const abertas = oportunidades.filter((o) => o.situacao === "aberta");
  const titulo = (id: number) => oportunidades.find((o) => o.id === id)?.titulo;
  const opDe = (p: Proposta | null) => (p ? (oportunidades.find((o) => o.id === p.oportunidade_id) ?? null) : null);
  return (
    <div>
      {podeEditar && abertas.length > 0 && (
        <div className="mb-3 flex flex-wrap items-center gap-2">
          <NativeSelect className="h-8 max-w-72" value={escolhida} onChange={(e) => setEscolhida(e.target.value)} aria-label="Oportunidade">
            {abertas.length > 1 && <option value="">Da oportunidade…</option>}
            {abertas.map((o) => (
              <option key={o.id} value={o.id}>
                {o.titulo}
              </option>
            ))}
          </NativeSelect>
          <Button
            size="sm"
            onClick={() => {
              const op = abertas.find((o) => String(o.id) === escolhida) ?? (abertas.length === 1 ? abertas[0] : null);
              if (!op) return toast.error("Escolha a oportunidade.");
              setNova(op);
            }}
          >
            <Plus /> Proposta
          </Button>
        </div>
      )}
      {(q.data ?? []).length === 0 ? (
        <EmptyState
          icone={FileSignature}
          titulo="Nenhuma proposta"
          descricao={abertas.length ? "Gere a proposta de honorários em PDF a partir de uma oportunidade." : "Crie uma oportunidade para fazer a proposta."}
          className="py-8"
        />
      ) : (
        <ul className="divide-y rounded-xl border">
          {(q.data ?? []).map((p) => (
            <li key={p.id} className="flex flex-wrap items-center gap-3 px-3 py-2.5">
              <Mono className="text-xs text-muted-foreground">Nº {String(p.numero).padStart(4, "0")}</Mono>
              <button type="button" className="min-w-0 flex-1 text-left" onClick={() => setEditar(p)}>
                <p className="truncate text-sm font-medium">{p.titulo}</p>
                <p className="truncate text-xs text-muted-foreground">
                  {titulo(p.oportunidade_id)} · {moeda(p.valor)}
                  {p.validade && ` · válida até ${data(p.validade)}`}
                  {p.enviada_para && ` · enviada para ${p.enviada_para}`}
                </p>
              </button>
              <Pill tom={TOM_PROPOSTA[p.status]}>{ROTULO_PROPOSTA[p.status]}</Pill>
              <div className="flex items-center gap-1">
                <Button variant="ghost" size="icon-sm" title="Ver PDF" aria-label="Ver PDF" onClick={() => abrirArquivo(`/crm/propostas/${p.id}/pdf`)}>
                  <Eye />
                </Button>
                {podeEditar && (
                  <>
                    <Button variant="ghost" size="icon-sm" title="Enviar por e-mail" aria-label="Enviar por e-mail" onClick={() => setEnviar(p)}>
                      <Send />
                    </Button>
                    {p.status !== "aceita" && (
                      <Button variant="ghost" size="icon-sm" title="Cliente aceitou" aria-label="Aceita" onClick={() => status.mutate({ p, s: "aceita" })}>
                        <Check />
                      </Button>
                    )}
                    {p.status !== "recusada" && (
                      <Button variant="ghost" size="icon-sm" title="Cliente recusou" aria-label="Recusada" onClick={() => status.mutate({ p, s: "recusada" })}>
                        <X />
                      </Button>
                    )}
                  </>
                )}
              </div>
            </li>
          ))}
        </ul>
      )}
      <PropostaDialog
        open={!!nova || !!editar}
        op={nova ?? opDe(editar)}
        proposta={editar}
        onClose={() => {
          setNova(null);
          setEditar(null);
        }}
      />
      <EnviarDialog proposta={enviar} emails={emails} onClose={() => setEnviar(null)} />
    </div>
  );
}
