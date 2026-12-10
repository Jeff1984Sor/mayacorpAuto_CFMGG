"use client";

// Oportunidade: formulário (criar/editar), ganhar (com "Converter em cliente agora?" e "Abrir o caso") e perder
// (motivo obrigatório). Nada é excluído: oportunidade só é encerrada ou reaberta.

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Briefcase, PartyPopper, Trophy, XCircle } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";
import { toast } from "sonner";

import { Field, NativeSelect } from "@/components/mayacorp/form";
import { FormDialog } from "@/components/mayacorp/form-dialog";
import { Input } from "@/components/ui/input";
import { Switch } from "@/components/ui/switch";
import { Textarea } from "@/components/ui/textarea";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useUsaContrato } from "@/lib/contrato";
import { hojeIso, type Oportunidade, useAreas, useCrmConfig, useProfissionais } from "@/lib/crm";
import { moeda } from "@/lib/format";

export function useInvalidarCrm() {
  const qc = useQueryClient();
  return () => {
    qc.invalidateQueries({ queryKey: ["crm"] });
    qc.invalidateQueries({ queryKey: ["tomadores"] });
  };
}

const vazio = {
  titulo: "",
  descricao: "",
  valor_estimado: "",
  area_id: "",
  tipo_servico: "",
  etapa_id: "",
  previsao_fechamento: "",
  responsavel_id: "",
  origem: "",
  proxima_acao: "",
  proxima_acao_data: "",
};

export function OportunidadeDialog({
  open,
  onClose,
  tomadorId,
  tomadorNome,
  op,
  etapaInicial,
}: {
  open: boolean;
  onClose: () => void;
  tomadorId: number;
  tomadorNome?: string;
  op?: Oportunidade | null;
  etapaInicial?: number;
}) {
  const cfg = useCrmConfig();
  const areas = useAreas();
  const pessoas = useProfissionais();
  const { pode } = useAuth();
  const invalidar = useInvalidarCrm();
  const [f, setF] = useState(vazio);
  const set = (k: keyof typeof vazio, v: string) => setF((o) => ({ ...o, [k]: v }));
  /* eslint-disable react-hooks/set-state-in-effect -- carrega o formulário ao abrir */
  useEffect(() => {
    if (!open) return;
    setF(
      op
        ? {
            titulo: op.titulo,
            descricao: op.descricao ?? "",
            valor_estimado: op.valor_estimado ?? "",
            area_id: op.area_id ? String(op.area_id) : "",
            tipo_servico: op.tipo_servico ?? "",
            etapa_id: op.etapa_id ? String(op.etapa_id) : "",
            previsao_fechamento: op.previsao_fechamento ?? "",
            responsavel_id: op.responsavel_id ? String(op.responsavel_id) : "",
            origem: op.origem ?? "",
            proxima_acao: op.proxima_acao ?? "",
            proxima_acao_data: op.proxima_acao_data ?? "",
          }
        : { ...vazio, etapa_id: etapaInicial ? String(etapaInicial) : "" },
    );
  }, [open, op, etapaInicial]);
  /* eslint-enable react-hooks/set-state-in-effect */
  const salvar = useMutation({
    mutationFn: () => {
      const body = {
        tomador_id: tomadorId,
        titulo: f.titulo,
        descricao: f.descricao || null,
        valor_estimado: f.valor_estimado || "0",
        area_id: f.area_id ? Number(f.area_id) : null,
        tipo_servico: f.tipo_servico || null,
        etapa_id: f.etapa_id ? Number(f.etapa_id) : null,
        previsao_fechamento: f.previsao_fechamento || null,
        responsavel_id: f.responsavel_id ? Number(f.responsavel_id) : null,
        origem: f.origem || null,
        proxima_acao: f.proxima_acao || null,
        proxima_acao_data: f.proxima_acao_data || null,
      };
      return op ? api.put<Oportunidade>(`/crm/oportunidades/${op.id}`, body) : api.post<Oportunidade>("/crm/oportunidades", body);
    },
    onSuccess: () => {
      toast.success(op ? "Oportunidade atualizada" : "Oportunidade criada");
      invalidar();
      onClose();
    },
  });
  const podeEditar = pode("crm_oportunidades.editar");
  const etapas = (cfg.data?.etapas ?? []).filter((e) => e.ativo || e.id === op?.etapa_id);
  const prob = etapas.find((e) => String(e.id) === f.etapa_id)?.probabilidade ?? etapas[0]?.probabilidade ?? 0;
  return (
    <FormDialog
      open={open}
      onOpenChange={(o) => !o && onClose()}
      titulo={op ? op.titulo : "Nova oportunidade"}
      descricao={tomadorNome ? `De ${tomadorNome}` : undefined}
      largura="lg"
      salvando={salvar.isPending}
      rotuloSalvar={podeEditar ? "Salvar" : "Fechar"}
      onSubmit={(e) => {
        e.preventDefault();
        if (!podeEditar) return onClose();
        if (f.titulo.trim().length < 2) return toast.error("Dê um título à oportunidade.");
        salvar.mutate();
      }}
    >
      <fieldset disabled={!podeEditar} className="grid min-w-0 grid-cols-1 gap-4 sm:grid-cols-6">
        <Field label="Título" obrigatorio className="sm:col-span-6">
          <Input value={f.titulo} onChange={(e) => set("titulo", e.target.value)} placeholder="Ex.: Defesa em reclamação trabalhista" />
        </Field>
        <Field label="Valor estimado (R$)" className="sm:col-span-2" dica={`Ponderado: ${moeda((Number(f.valor_estimado) || 0) * prob / 100)} (${prob}%)`}>
          <Input type="number" min="0" step="0.01" value={f.valor_estimado} onChange={(e) => set("valor_estimado", e.target.value)} />
        </Field>
        <Field label="Etapa do funil" className="sm:col-span-2">
          <NativeSelect value={f.etapa_id} onChange={(e) => set("etapa_id", e.target.value)} disabled={!!op && op.situacao !== "aberta"}>
            {!op && <option value="">{etapas[0] ? `${etapas[0].nome} (primeira)` : "—"}</option>}
            {etapas.map((e) => (
              <option key={e.id} value={e.id}>
                {e.nome} · {e.probabilidade}%
              </option>
            ))}
          </NativeSelect>
        </Field>
        <Field label="Previsão de fechamento" className="sm:col-span-2">
          <Input type="date" value={f.previsao_fechamento} onChange={(e) => set("previsao_fechamento", e.target.value)} />
        </Field>
        <Field label="Área de atuação" className="sm:col-span-3">
          <NativeSelect value={f.area_id} onChange={(e) => set("area_id", e.target.value)}>
            <option value="">—</option>
            {(areas.data ?? []).filter((a) => a.ativo || String(a.id) === f.area_id).map((a) => (
              <option key={a.id} value={a.id}>
                {a.nome}
              </option>
            ))}
          </NativeSelect>
        </Field>
        <Field label="Tipo de serviço" className="sm:col-span-3">
          <Input value={f.tipo_servico} onChange={(e) => set("tipo_servico", e.target.value)} placeholder="Ex.: Consultoria, contencioso, parecer" />
        </Field>
        <Field label="Responsável" className="sm:col-span-3">
          <NativeSelect value={f.responsavel_id} onChange={(e) => set("responsavel_id", e.target.value)}>
            <option value="">Eu / o do prospect</option>
            {(pessoas.data ?? []).filter((p) => p.ativo).map((p) => (
              <option key={p.id} value={p.id}>
                {p.nome}
              </option>
            ))}
          </NativeSelect>
        </Field>
        <Field label="Origem" className="sm:col-span-3">
          <NativeSelect value={f.origem} onChange={(e) => set("origem", e.target.value)}>
            <option value="">A do prospect</option>
            {Object.entries(cfg.data?.origens ?? {}).map(([k, v]) => (
              <option key={k} value={k}>
                {v}
              </option>
            ))}
          </NativeSelect>
        </Field>
        <Field label="Próxima ação" className="sm:col-span-4" dica="Vira uma tarefa do responsável (Cadastros › Tarefas, etiqueta Comercial).">
          <Input value={f.proxima_acao} onChange={(e) => set("proxima_acao", e.target.value)} placeholder="Ex.: Ligar para marcar a reunião" />
        </Field>
        <Field label="Quando" className="sm:col-span-2">
          <Input type="date" value={f.proxima_acao_data} onChange={(e) => set("proxima_acao_data", e.target.value)} />
        </Field>
        <Field label="Descrição" className="sm:col-span-6">
          <Textarea rows={3} value={f.descricao} onChange={(e) => set("descricao", e.target.value)} />
        </Field>
      </fieldset>
    </FormDialog>
  );
}

// ============================================================================================ ganhar
export function GanharDialog({ op, onClose }: { op: Oportunidade | null; onClose: () => void }) {
  const { pode } = useAuth();
  const usaContrato = useUsaContrato();
  const invalidar = useInvalidarCrm();
  const [valor, setValor] = useState("");
  const [dataF, setData] = useState(hojeIso());
  const [converter, setConverter] = useState(true);
  const [ganha, setGanha] = useState<Oportunidade | null>(null);
  /* eslint-disable react-hooks/set-state-in-effect -- carrega ao abrir */
  useEffect(() => {
    if (!op) return;
    setValor(op.valor_estimado ?? "");
    setData(hojeIso());
    setConverter(op.eh_prospect && pode("crm_prospects.converter"));
    setGanha(op.situacao === "ganha" ? op : null); // já ganha: só a etapa de abrir o caso
  }, [op, pode]);
  /* eslint-enable react-hooks/set-state-in-effect */
  const ganhar = useMutation({
    mutationFn: () => api.post<Oportunidade>(`/crm/oportunidades/${op!.id}/ganhar`, { valor_fechado: valor || null, data: dataF, converter }),
    onSuccess: (o) => {
      toast.success(converter && op?.eh_prospect ? `Ganha! ${o.tomador_nome} agora é cliente.` : "Oportunidade ganha!");
      invalidar();
      setGanha(o);
    },
  });
  const caso = useMutation({
    mutationFn: () => api.post<Oportunidade>(`/crm/oportunidades/${op!.id}/criar-caso`, { tipo_caso: "consultivo" }),
    onSuccess: (o) => {
      toast.success("Caso aberto. Nenhuma cobrança foi criada: configure as regras no caso quando quiser.");
      invalidar();
      setGanha(o);
    },
  });
  const fechar = () => {
    setGanha(null);
    onClose();
  };
  if (ganha) {
    const ehCliente = !ganha.eh_prospect;
    return (
      <FormDialog
        open={!!op}
        onOpenChange={(o) => !o && fechar()}
        titulo="Oportunidade ganha"
        rotuloSalvar="Concluir"
        onSubmit={(e) => (e.preventDefault(), fechar())}
      >
        <div className="space-y-4 text-sm">
          <div className="flex items-center gap-3 rounded-xl bg-success/10 p-3 text-success-ink">
            <PartyPopper className="size-5 shrink-0" />
            <p>
              <b>{ganha.titulo}</b> fechada por <b>{moeda(ganha.valor_fechado)}</b>.
            </p>
          </div>
          {ganha.caso_id ? (
            <Link href={`/faturamento/casos/${ganha.caso_id}`} className="inline-flex items-center gap-2 font-medium text-info-ink hover:underline">
              <Briefcase className="size-4" /> Abrir o caso criado
            </Link>
          ) : ehCliente && pode("casos.editar") && (!usaContrato || pode("contratos.editar")) ? (
            <div className="rounded-xl border p-3">
              <p className="mb-2">
                Quer abrir o caso agora, já com o título e a área da oportunidade?{" "}
                {usaContrato ? "Um contrato novo é criado para ele." : "Ele entra no cadastro de cobrança do cliente."} Nada é cobrado sozinho.
              </p>
              <button
                type="button"
                className="inline-flex h-8 items-center gap-2 rounded-md bg-primary px-3 text-sm font-medium text-primary-foreground disabled:opacity-60"
                disabled={caso.isPending}
                onClick={() => caso.mutate()}
              >
                <Briefcase className="size-4" /> {usaContrato ? "Criar contrato e caso" : "Criar caso"}
              </button>
            </div>
          ) : !ehCliente ? (
            <p className="text-muted-foreground">O prospect continua prospect. Converta-o em cliente para abrir contrato e caso.</p>
          ) : null}
        </div>
      </FormDialog>
    );
  }
  return (
    <FormDialog
      open={!!op}
      onOpenChange={(o) => !o && fechar()}
      titulo="Ganhar oportunidade"
      descricao={op ? `${op.titulo} · ${op.tomador_nome}` : undefined}
      salvando={ganhar.isPending}
      rotuloSalvar="Marcar como ganha"
      onSubmit={(e) => {
        e.preventDefault();
        ganhar.mutate();
      }}
    >
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <Field label="Valor fechado (R$)">
          <Input type="number" min="0" step="0.01" value={valor} onChange={(e) => setValor(e.target.value)} />
        </Field>
        <Field label="Data do fechamento">
          <Input type="date" value={dataF} onChange={(e) => setData(e.target.value)} />
        </Field>
        {op?.eh_prospect && (
          <label className="flex items-start gap-3 rounded-xl border bg-brand/5 p-3 text-sm sm:col-span-2">
            <Switch checked={converter} onCheckedChange={setConverter} disabled={!pode("crm_prospects.converter")} />
            <span>
              <b className="flex items-center gap-1.5">
                <Trophy className="size-4 text-warning-ink" /> Converter em cliente agora?
              </b>
              <span className="text-muted-foreground">
                {op.tomador_nome} passa a aparecer em Cadastros › Clientes e pode receber contrato, caso e faturas.
              </span>
            </span>
          </label>
        )}
      </div>
    </FormDialog>
  );
}

// ============================================================================================ perder
export function PerderDialog({ ops, onClose, titulo }: { ops: Oportunidade[] | null; onClose: () => void; titulo?: string }) {
  const cfg = useCrmConfig();
  const invalidar = useInvalidarCrm();
  const [motivo, setMotivo] = useState("");
  const [obs, setObs] = useState("");
  /* eslint-disable react-hooks/set-state-in-effect -- limpa ao abrir */
  useEffect(() => {
    if (ops) {
      setMotivo("");
      setObs("");
    }
  }, [ops]);
  /* eslint-enable react-hooks/set-state-in-effect */
  const perder = useMutation({
    mutationFn: async () => {
      for (const o of ops ?? []) await api.post(`/crm/oportunidades/${o.id}/perder`, { motivo_id: Number(motivo), observacao: obs || null });
    },
    onSuccess: () => {
      toast.success((ops?.length ?? 0) > 1 ? "Oportunidades marcadas como perdidas" : "Oportunidade marcada como perdida");
      invalidar();
      onClose();
    },
  });
  return (
    <FormDialog
      open={!!ops}
      onOpenChange={(o) => !o && onClose()}
      titulo={titulo ?? "Marcar como perdida"}
      descricao={ops?.length === 1 ? `${ops[0].titulo} · ${ops[0].tomador_nome}` : ops ? `${ops.length} oportunidades em aberto` : undefined}
      salvando={perder.isPending}
      rotuloSalvar="Marcar como perdida"
      onSubmit={(e) => {
        e.preventDefault();
        if (!motivo) return toast.error("Escolha o motivo da perda.");
        perder.mutate();
      }}
    >
      <div className="space-y-4">
        <p className="flex items-center gap-2 text-sm text-muted-foreground">
          <XCircle className="size-4 text-danger" /> Nada é apagado: a oportunidade fica no histórico e pode ser reaberta.
        </p>
        <Field label="Motivo da perda" obrigatorio>
          <NativeSelect value={motivo} onChange={(e) => setMotivo(e.target.value)}>
            <option value="">Escolha…</option>
            {(cfg.data?.motivos ?? []).filter((m) => m.ativo).map((m) => (
              <option key={m.id} value={m.id}>
                {m.nome}
              </option>
            ))}
          </NativeSelect>
        </Field>
        <Field label="Observação">
          <Textarea rows={3} value={obs} onChange={(e) => setObs(e.target.value)} placeholder="Ex.: fechou com o escritório X por 20% menos" />
        </Field>
      </div>
    </FormDialog>
  );
}
