"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { toast } from "sonner";

import { mascaraCpf, mascaraTelefone } from "@/components/funcionarios/funcionario-dialog";
import { Field, NativeSelect } from "@/components/mayacorp/form";
import { FormDialog } from "@/components/mayacorp/form-dialog";
import { Input } from "@/components/ui/input";
import { api } from "@/lib/api";
import type { Colaborador } from "@/lib/rh";

import { useOpcoesRH } from "./comum";

const vazio = { nome: "", email: "", cpf: "", telefone: "", cargo_id: "", departamento: "", tipo_contrato: "", data_admissao: "", gestor_id: "" };

/** Novo colaborador: entra na equipe sem acesso ao sistema (o acesso é dado em Configurações › Profissionais). */
export type NovoColaboradorInicial = Partial<typeof vazio>;

/** `inicial`: dados que já vêm preenchidos (ex.: candidato contratado no Recrutamento). */
export function NovoColaboradorDialog({
  open,
  onOpenChange,
  inicial,
}: {
  open: boolean;
  onOpenChange: (o: boolean) => void;
  inicial?: NovoColaboradorInicial | null;
}) {
  const qc = useQueryClient();
  const router = useRouter();
  const op = useOpcoesRH();
  const [f, setF] = useState(vazio);
  /* eslint-disable react-hooks/set-state-in-effect -- preenche ao abrir com dados vindos de outra tela */
  useEffect(() => {
    if (open && inicial) setF({ ...vazio, ...inicial });
  }, [open, inicial]);
  /* eslint-enable react-hooks/set-state-in-effect */
  const salvar = useMutation({
    mutationFn: () =>
      api.post<Colaborador>("/rh/colaboradores", {
        nome: f.nome.trim(),
        email: f.email.trim(),
        cpf: f.cpf || null,
        telefone: f.telefone || null,
        cargo_id: f.cargo_id ? Number(f.cargo_id) : null,
        departamento: f.departamento || null,
        tipo_contrato: f.tipo_contrato || null,
        data_admissao: f.data_admissao || null,
        gestor_id: f.gestor_id ? Number(f.gestor_id) : null,
      }),
    onSuccess: (c) => {
      toast.success(`${c.nome} entrou na equipe.`);
      qc.invalidateQueries({ queryKey: ["rh"] });
      onOpenChange(false);
      setF(vazio);
      router.push(`/rh/colaboradores/${c.id}`);
    },
  });
  return (
    <FormDialog
      open={open}
      onOpenChange={onOpenChange}
      titulo="Novo colaborador"
      descricao="Entra na equipe sem acesso ao sistema. Para dar login, use Configurações › Profissionais."
      largura="lg"
      salvando={salvar.isPending}
      rotuloSalvar="Cadastrar"
      onSubmit={(e) => {
        e.preventDefault();
        if (f.nome.trim().length < 2 || !f.email.includes("@")) {
          toast.error("Informe o nome e um e-mail válido.");
          return;
        }
        salvar.mutate();
      }}
    >
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Nome completo" obrigatorio className="sm:col-span-2">
          <Input value={f.nome} onChange={(e) => setF({ ...f, nome: e.target.value })} autoFocus />
        </Field>
        <Field label="E-mail" obrigatorio dica="Recebe o extrato de pagamento e os avisos.">
          <Input type="email" value={f.email} onChange={(e) => setF({ ...f, email: e.target.value })} />
        </Field>
        <Field label="CPF">
          <Input value={f.cpf} className="font-mono" onChange={(e) => setF({ ...f, cpf: mascaraCpf(e.target.value) })} />
        </Field>
        <Field label="Telefone">
          <Input value={f.telefone} onChange={(e) => setF({ ...f, telefone: mascaraTelefone(e.target.value) })} />
        </Field>
        <Field label="Admissão">
          <Input type="date" value={f.data_admissao} onChange={(e) => setF({ ...f, data_admissao: e.target.value })} />
        </Field>
        <Field label="Categoria do profissional">
          <NativeSelect value={f.cargo_id} onChange={(e) => setF({ ...f, cargo_id: e.target.value })}>
            <option value="">—</option>
            {op.data?.cargos.map((c) => (
              <option key={c.id} value={c.id}>
                {c.nome}
              </option>
            ))}
          </NativeSelect>
        </Field>
        <Field label="Tipo de contrato">
          <NativeSelect value={f.tipo_contrato} onChange={(e) => setF({ ...f, tipo_contrato: e.target.value })}>
            <option value="">—</option>
            {op.data?.tipos_contrato.map((c) => (
              <option key={c.id} value={c.id}>
                {c.nome}
              </option>
            ))}
          </NativeSelect>
        </Field>
        <Field label="Departamento">
          <Input list="rh-departamentos" value={f.departamento} onChange={(e) => setF({ ...f, departamento: e.target.value })} />
          <datalist id="rh-departamentos">
            {op.data?.departamentos.map((d) => <option key={d} value={d} />)}
          </datalist>
        </Field>
        <Field label="Gestor (reporta a)">
          <NativeSelect value={f.gestor_id} onChange={(e) => setF({ ...f, gestor_id: e.target.value })}>
            <option value="">—</option>
            {op.data?.pessoas
              .filter((p) => p.ativo)
              .map((p) => (
                <option key={p.id} value={p.id}>
                  {p.nome}
                </option>
              ))}
          </NativeSelect>
        </Field>
      </div>
    </FormDialog>
  );
}
