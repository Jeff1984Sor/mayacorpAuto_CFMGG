"use client";

// Cadastro do prospect = o MESMO formulário do cliente (components/clientes/cadastro-form.tsx) + os dados comerciais.

import { useMutation } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { toast } from "sonner";

import { CadastroAbas, type CorpoCadastro, useCadastroCliente } from "@/components/clientes/cadastro-form";
import { useInvalidarCrm } from "@/components/crm/oportunidade";
import { PreencherIA } from "@/components/ia/preencher-ia";
import { Field, NativeSelect } from "@/components/mayacorp/form";
import { FormDialog } from "@/components/mayacorp/form-dialog";
import { Input } from "@/components/ui/input";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useCrmConfig, useProfissionais } from "@/lib/crm";
import type { TomadorOut } from "@/lib/types";

export interface ProspectOut extends TomadorOut {
  prospect_origem: string | null;
  prospect_responsavel_id: number | null;
  prospect_responsavel_nome: string | null;
  prospect_segmento: string | null;
  prospect_desde: string | null;
  convertido_por_nome: string | null;
}

export interface Comercial {
  prospect_origem: string;
  prospect_responsavel_id: string;
  prospect_segmento: string;
}

export function CamposComerciais({ v, onChange, desabilitado }: { v: Comercial; onChange: (v: Comercial) => void; desabilitado?: boolean }) {
  const cfg = useCrmConfig();
  const pessoas = useProfissionais();
  return (
    <fieldset disabled={desabilitado} className="mb-4 grid min-w-0 grid-cols-1 gap-4 rounded-xl border bg-brand/4 p-3 sm:grid-cols-3">
      <Field label="Origem">
        <NativeSelect value={v.prospect_origem} onChange={(e) => onChange({ ...v, prospect_origem: e.target.value })}>
          <option value="">Não informada</option>
          {Object.entries(cfg.data?.origens ?? {}).map(([k, r]) => (
            <option key={k} value={k}>
              {r}
            </option>
          ))}
        </NativeSelect>
      </Field>
      <Field label="Responsável comercial">
        <NativeSelect value={v.prospect_responsavel_id} onChange={(e) => onChange({ ...v, prospect_responsavel_id: e.target.value })}>
          <option value="">—</option>
          {(pessoas.data ?? []).filter((p) => p.ativo).map((p) => (
            <option key={p.id} value={p.id}>
              {p.nome}
            </option>
          ))}
        </NativeSelect>
      </Field>
      <Field label="Segmento">
        <Input value={v.prospect_segmento} onChange={(e) => onChange({ ...v, prospect_segmento: e.target.value })} placeholder="Ex.: Construção civil" />
      </Field>
    </fieldset>
  );
}

export const comercialDe = (p: ProspectOut | null, eu?: number): Comercial => ({
  prospect_origem: p?.prospect_origem ?? "",
  prospect_responsavel_id: p?.prospect_responsavel_id ? String(p.prospect_responsavel_id) : eu ? String(eu) : "",
  prospect_segmento: p?.prospect_segmento ?? "",
});

export const corpoProspect = (corpo: CorpoCadastro, c: Comercial) => ({
  ...corpo,
  prospect_origem: c.prospect_origem || null,
  prospect_responsavel_id: c.prospect_responsavel_id ? Number(c.prospect_responsavel_id) : null,
  prospect_segmento: c.prospect_segmento || null,
});

/** "Novo prospect": o cadastro do cliente + origem/responsável/segmento. */
export function NovoProspectDialog({ open, onClose, onCriado }: { open: boolean; onClose: () => void; onCriado?: (p: ProspectOut) => void }) {
  const { pode, usuario } = useAuth();
  const invalidar = useInvalidarCrm();
  const cad = useCadastroCliente({ cliente: null, ativo: open, podeEditar: true, raiz: "form-prospect" });
  const [com, setCom] = useState<Comercial>(comercialDe(null));
  /* eslint-disable react-hooks/set-state-in-effect -- limpa ao abrir */
  useEffect(() => {
    if (open) setCom(comercialDe(null, usuario?.id));
  }, [open, usuario?.id]);
  /* eslint-enable react-hooks/set-state-in-effect */
  const salvar = useMutation({
    mutationFn: (body: CorpoCadastro) => api.post<ProspectOut>("/crm/prospects", corpoProspect(body, com)),
    onSuccess: (p) => {
      toast.success(`${p.nome} cadastrado como prospect`);
      invalidar();
      onClose();
      onCriado?.(p);
    },
  });
  return (
    <FormDialog
      open={open}
      onOpenChange={(o) => !o && onClose()}
      titulo="Novo prospect"
      descricao="Os mesmos dados do cadastro de cliente. Ele só aparece como cliente depois de convertido."
      formId="form-prospect"
      acaoCabecalho={pode("ia.usar") && <PreencherIA endpoint="/ia/preencher/cliente" aplicar={cad.aplicarIA} />}
      largura="xl"
      salvando={salvar.isPending}
      onSubmit={cad.aoEnviar((body) => salvar.mutate(body))}
    >
      <CamposComerciais v={com} onChange={setCom} />
      <CadastroAbas cad={cad} />
    </FormDialog>
  );
}
