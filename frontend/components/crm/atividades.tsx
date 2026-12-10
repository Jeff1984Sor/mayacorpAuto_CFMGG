"use client";

// Atividades (follow-up) e a linha do tempo do prospect/oportunidade.

import { useMutation, useQuery } from "@tanstack/react-query";
import {
  CalendarCheck,
  Check,
  CheckCircle2,
  FileSignature,
  Flag,
  Mail,
  MessageCircle,
  NotebookPen,
  Phone,
  Plus,
  RotateCcw,
  Sparkles,
  Trophy,
  Users,
  XCircle,
} from "lucide-react";
import { useEffect, useState } from "react";
import { toast } from "sonner";

import { useInvalidarCrm } from "@/components/crm/oportunidade";
import { EmptyState } from "@/components/mayacorp/empty-state";
import { Field, NativeSelect } from "@/components/mayacorp/form";
import { FormDialog } from "@/components/mayacorp/form-dialog";
import { Pill } from "@/components/mayacorp/status-badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { type Atividade, type Evento, hojeIso, type Oportunidade, useCrmConfig, useProfissionais } from "@/lib/crm";
import { data, dataHora } from "@/lib/format";
import { cn } from "@/lib/utils";

export const ICONE_ATIVIDADE: Record<string, React.ComponentType<{ className?: string }>> = {
  ligacao: Phone,
  reuniao: Users,
  email: Mail,
  whatsapp: MessageCircle,
  tarefa: Flag,
  nota: NotebookPen,
};

export function AtividadeDialog({
  open,
  onClose,
  tomadorId,
  oportunidades,
  oportunidadeId,
  atividade,
}: {
  open: boolean;
  onClose: () => void;
  tomadorId: number;
  oportunidades?: Oportunidade[];
  oportunidadeId?: number | null;
  atividade?: Atividade | null;
}) {
  const cfg = useCrmConfig();
  const pessoas = useProfissionais();
  const invalidar = useInvalidarCrm();
  const vazio = { tipo: "ligacao", assunto: "", descricao: "", data: hojeIso(), hora_inicio: "", hora_fim: "", responsavel_id: "", oportunidade_id: "", feita: false, resultado: "" };
  const [f, setF] = useState(vazio);
  const set = <K extends keyof typeof vazio>(k: K, v: (typeof vazio)[K]) => setF((o) => ({ ...o, [k]: v }));
  /* eslint-disable react-hooks/set-state-in-effect -- carrega ao abrir */
  useEffect(() => {
    if (!open) return;
    setF(
      atividade
        ? {
            tipo: atividade.tipo,
            assunto: atividade.assunto,
            descricao: atividade.descricao ?? "",
            data: atividade.data,
            hora_inicio: atividade.hora_inicio ?? "",
            hora_fim: atividade.hora_fim ?? "",
            responsavel_id: atividade.responsavel_id ? String(atividade.responsavel_id) : "",
            oportunidade_id: atividade.oportunidade_id ? String(atividade.oportunidade_id) : "",
            feita: atividade.feita,
            resultado: atividade.resultado ?? "",
          }
        : { ...vazio, oportunidade_id: oportunidadeId ? String(oportunidadeId) : "" },
    );
    // eslint-disable-next-line react-hooks/exhaustive-deps -- `vazio` é recriado a cada render
  }, [open, atividade, oportunidadeId]);
  /* eslint-enable react-hooks/set-state-in-effect */
  const salvar = useMutation({
    mutationFn: () => {
      const body = {
        tomador_id: tomadorId,
        oportunidade_id: f.oportunidade_id ? Number(f.oportunidade_id) : null,
        tipo: f.tipo,
        assunto: f.assunto,
        descricao: f.descricao || null,
        data: f.data,
        hora_inicio: f.hora_inicio || null,
        hora_fim: f.hora_fim || null,
        responsavel_id: f.responsavel_id ? Number(f.responsavel_id) : null,
        feita: f.feita,
        resultado: f.resultado || null,
      };
      return atividade ? api.put(`/crm/atividades/${atividade.id}`, body) : api.post("/crm/atividades", body);
    },
    onSuccess: () => {
      toast.success(atividade ? "Atividade atualizada" : "Atividade registrada");
      invalidar();
      onClose();
    },
  });
  const reuniao = f.tipo === "reuniao";
  return (
    <FormDialog
      open={open}
      onOpenChange={(o) => !o && onClose()}
      titulo={atividade ? "Atividade" : "Nova atividade"}
      largura="lg"
      salvando={salvar.isPending}
      onSubmit={(e) => {
        e.preventDefault();
        if (f.assunto.trim().length < 2) return toast.error("Informe o assunto.");
        if (reuniao && (!f.hora_inicio || !f.hora_fim)) return toast.error("Reunião precisa de início e fim.");
        if (reuniao && f.hora_fim <= f.hora_inicio) return toast.error("O fim da reunião deve ser depois do início.");
        salvar.mutate();
      }}
    >
      <div className="grid min-w-0 grid-cols-1 gap-4 sm:grid-cols-6">
        <div className="flex flex-wrap gap-1.5 sm:col-span-6">
          {Object.entries(cfg.data?.tipos_atividade ?? {}).map(([k, v]) => {
            const I = ICONE_ATIVIDADE[k] ?? Flag;
            return (
              <button
                key={k}
                type="button"
                onClick={() => set("tipo", k)}
                className={cn(
                  "inline-flex h-8 items-center gap-1.5 rounded-full border px-3 text-sm",
                  f.tipo === k ? "border-brand bg-brand/10 font-medium text-info-ink" : "text-muted-foreground hover:bg-accent",
                )}
              >
                <I className="size-3.5" /> {v}
              </button>
            );
          })}
        </div>
        <Field label="Assunto" obrigatorio className="sm:col-span-6">
          <Input value={f.assunto} onChange={(e) => set("assunto", e.target.value)} />
        </Field>
        <Field label="Data" className="sm:col-span-2">
          <Input type="date" value={f.data} onChange={(e) => set("data", e.target.value)} />
        </Field>
        <Field label={reuniao ? "Início" : "Hora"} className="sm:col-span-2" obrigatorio={reuniao}>
          <Input type="time" value={f.hora_inicio} onChange={(e) => set("hora_inicio", e.target.value)} />
        </Field>
        <Field label="Fim" className="sm:col-span-2" obrigatorio={reuniao}>
          <Input type="time" value={f.hora_fim} onChange={(e) => set("hora_fim", e.target.value)} disabled={!reuniao} />
        </Field>
        {oportunidades && oportunidades.length > 0 && (
          <Field label="Oportunidade" className="sm:col-span-3">
            <NativeSelect value={f.oportunidade_id} onChange={(e) => set("oportunidade_id", e.target.value)}>
              <option value="">Nenhuma (do prospect)</option>
              {oportunidades.map((o) => (
                <option key={o.id} value={o.id}>
                  {o.titulo}
                </option>
              ))}
            </NativeSelect>
          </Field>
        )}
        <Field label="Responsável" className="sm:col-span-3">
          <NativeSelect value={f.responsavel_id} onChange={(e) => set("responsavel_id", e.target.value)}>
            <option value="">Eu</option>
            {(pessoas.data ?? []).filter((p) => p.ativo).map((p) => (
              <option key={p.id} value={p.id}>
                {p.nome}
              </option>
            ))}
          </NativeSelect>
        </Field>
        <Field label="Descrição" className="sm:col-span-6">
          <Textarea rows={2} value={f.descricao} onChange={(e) => set("descricao", e.target.value)} />
        </Field>
        {f.tipo !== "nota" && (
          <label className="flex items-center gap-2 text-sm sm:col-span-6">
            <input type="checkbox" checked={f.feita} onChange={(e) => set("feita", e.target.checked)} className="size-4 accent-[var(--brand)]" />
            Já foi feita (registro)
          </label>
        )}
        {(f.feita || f.tipo === "nota") && f.tipo !== "nota" && (
          <Field label="Resultado" className="sm:col-span-6">
            <Textarea rows={2} value={f.resultado} onChange={(e) => set("resultado", e.target.value)} placeholder="O que ficou combinado?" />
          </Field>
        )}
      </div>
    </FormDialog>
  );
}

export function ListaAtividades({
  tomadorId,
  oportunidadeId,
  oportunidades,
}: {
  tomadorId: number;
  oportunidadeId?: number;
  oportunidades?: Oportunidade[];
}) {
  const { pode } = useAuth();
  const invalidar = useInvalidarCrm();
  const q = useQuery({
    queryKey: ["crm", "atividades", tomadorId, oportunidadeId ?? null],
    queryFn: () => api.get<Atividade[]>("/crm/atividades", { tomador_id: tomadorId, oportunidade_id: oportunidadeId }),
  });
  const [nova, setNova] = useState(false);
  const [editar, setEditar] = useState<Atividade | null>(null);
  const concluir = useMutation({
    mutationFn: (a: Atividade) => api.post(`/crm/atividades/${a.id}/concluir`, {}),
    onSuccess: () => {
      toast.success("Atividade concluída");
      invalidar();
    },
  });
  const podeEditar = pode("crm_oportunidades.editar");
  const itens = q.data ?? [];
  return (
    <div>
      <div className="mb-3 flex items-center justify-between gap-2">
        <p className="text-sm text-muted-foreground">Ligações, reuniões, e-mails e notas. Pendentes aparecem em Comercial › Hoje.</p>
        {podeEditar && (
          <Button size="sm" onClick={() => setNova(true)}>
            <Plus /> Atividade
          </Button>
        )}
      </div>
      {itens.length === 0 ? (
        <EmptyState icone={CalendarCheck} titulo="Nenhuma atividade" descricao="Registre a primeira ligação ou reunião." className="py-8" />
      ) : (
        <ul className="divide-y rounded-xl border">
          {itens.map((a) => {
            const I = ICONE_ATIVIDADE[a.tipo] ?? Flag;
            return (
              <li key={a.id} className="flex items-start gap-3 px-3 py-2.5">
                <div className={cn("mt-0.5 grid size-8 shrink-0 place-items-center rounded-lg", a.feita ? "bg-success/10 text-success-ink" : a.atrasada ? "bg-danger/10 text-danger-ink" : "bg-brand/10 text-info-ink")}>
                  <I className="size-4" />
                </div>
                <button type="button" className="min-w-0 flex-1 text-left" onClick={() => setEditar(a)}>
                  <p className="flex flex-wrap items-center gap-1.5 text-sm font-medium">
                    <span className={cn(a.feita && "text-muted-foreground")}>{a.assunto}</span>
                    {a.atrasada && <Pill tom="danger">atrasada</Pill>}
                    {a.feita && <Pill tom="success">feita</Pill>}
                  </p>
                  <p className="truncate text-xs text-muted-foreground">
                    {data(a.data)}
                    {a.hora_inicio && ` · ${a.hora_inicio}${a.hora_fim ? `–${a.hora_fim}` : ""}`}
                    {a.responsavel_nome && ` · ${a.responsavel_nome}`}
                    {a.oportunidade_titulo && ` · ${a.oportunidade_titulo}`}
                  </p>
                  {a.resultado && <p className="mt-0.5 text-xs">{a.resultado}</p>}
                </button>
                {!a.feita && podeEditar && (
                  <Button variant="ghost" size="icon-sm" aria-label="Concluir" title="Concluir" onClick={() => concluir.mutate(a)}>
                    <Check />
                  </Button>
                )}
              </li>
            );
          })}
        </ul>
      )}
      <AtividadeDialog
        open={nova || !!editar}
        atividade={editar}
        tomadorId={tomadorId}
        oportunidades={oportunidades}
        oportunidadeId={oportunidadeId}
        onClose={() => {
          setNova(false);
          setEditar(null);
        }}
      />
    </div>
  );
}

const ICONE_EVENTO: Record<string, React.ComponentType<{ className?: string }>> = {
  criado: Sparkles,
  criada: Sparkles,
  etapa: Flag,
  ganha: Trophy,
  perdida: XCircle,
  reaberta: RotateCcw,
  reaberto: RotateCcw,
  convertido: CheckCircle2,
  proposta: FileSignature,
  atividade: CalendarCheck,
  atividade_concluida: Check,
  proxima_acao: Flag,
  caso: FileSignature,
};

export function LinhaDoTempo({ tomadorId }: { tomadorId: number }) {
  const q = useQuery({
    queryKey: ["crm", "linha", tomadorId],
    queryFn: () => api.get<Evento[]>(`/crm/prospects/${tomadorId}/linha-do-tempo`),
  });
  const itens = q.data ?? [];
  if (!itens.length) return <EmptyState icone={Sparkles} titulo="Sem histórico ainda" className="py-8" />;
  return (
    <ol className="relative ml-3 space-y-4 border-l pl-5">
      {itens.map((e, i) => {
        const I = ICONE_EVENTO[e.tipo] ?? Flag;
        return (
          <li key={i} className="relative">
            <span
              className={cn(
                "absolute -left-[31px] grid size-6 place-items-center rounded-full border bg-card",
                e.tipo === "ganha" || e.tipo === "convertido" ? "text-success-ink" : e.tipo === "perdida" ? "text-danger-ink" : "text-info-ink",
              )}
            >
              <I className="size-3.5" />
            </span>
            <p className="text-sm">{e.texto}</p>
            <p className="text-xs text-muted-foreground">
              {dataHora(e.quando)}
              {e.usuario_nome && ` · ${e.usuario_nome}`}
              {e.oportunidade_titulo && ` · ${e.oportunidade_titulo}`}
            </p>
          </li>
        );
      })}
    </ol>
  );
}
