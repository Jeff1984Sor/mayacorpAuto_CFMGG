"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { toast } from "sonner";

import { Field, NativeSelect } from "@/components/mayacorp/form";
import { FormDialog } from "@/components/mayacorp/form-dialog";
import { Input } from "@/components/ui/input";
import { Switch } from "@/components/ui/switch";
import type { UsuarioCliente } from "@/lib/admin";
import { api } from "@/lib/api";
import { dataHora } from "@/lib/format";

/** Ficha do usuário de um cliente no admin: nome, e-mail, login, perfil e se entra no sistema (a senha tem botões próprios). */
export function UsuarioFicha({
  clienteId,
  usuario,
  onOpenChange,
}: {
  clienteId: number;
  usuario: UsuarioCliente | null;
  onOpenChange: (o: boolean) => void;
}) {
  const qc = useQueryClient();
  const [f, setF] = useState({ nome: "", email: "", login: "", perfil: "", acesso_sistema: true });
  const perfis = useQuery({
    queryKey: ["admin", "usuarios-perfis", clienteId],
    queryFn: () => api.get<string[]>(`/admin/clientes/${clienteId}/usuarios/perfis`),
    enabled: !!usuario,
  });

  /* eslint-disable react-hooks/set-state-in-effect -- carrega a ficha ao abrir */
  useEffect(() => {
    if (!usuario) return;
    setF({
      nome: usuario.nome,
      email: usuario.email,
      login: usuario.login ?? "",
      perfil: usuario.perfil,
      acesso_sistema: usuario.acesso_sistema,
    });
  }, [usuario]);
  /* eslint-enable react-hooks/set-state-in-effect */

  const salvar = useMutation({
    mutationFn: () =>
      api.put<UsuarioCliente>(`/admin/clientes/${clienteId}/usuarios/${usuario!.id}`, {
        ...f,
        nome: f.nome.trim(),
        email: f.email.trim(),
        login: f.login.trim() || null,
      }),
    onSuccess: (u) => {
      toast.success(`Ficha de ${u.nome} salva`);
      qc.invalidateQueries({ queryKey: ["admin", "usuarios", clienteId] });
      onOpenChange(false);
    },
  });

  const opcoes = [...new Set([...(perfis.data ?? []), f.perfil].filter(Boolean))];

  return (
    <FormDialog
      open={!!usuario}
      onOpenChange={onOpenChange}
      titulo={usuario ? usuario.nome : ""}
      descricao={
        usuario
          ? `Último acesso: ${usuario.ultimo_acesso ? dataHora(usuario.ultimo_acesso) : "nunca"}${usuario.convite_pendente ? " · convite pendente" : ""}. A senha se define pelos botões da lista.`
          : undefined
      }
      salvando={salvar.isPending}
      rotuloSalvar="Salvar"
      onSubmit={(e) => {
        e.preventDefault();
        if (f.nome.trim().length < 2) return toast.error("Informe o nome.");
        if (!f.email.trim()) return toast.error("Informe o e-mail.");
        salvar.mutate();
      }}
    >
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Nome" obrigatorio htmlFor="usu-f-nome" className="sm:col-span-2">
          <Input id="usu-f-nome" value={f.nome} onChange={(e) => setF({ ...f, nome: e.target.value })} />
        </Field>
        <Field label="E-mail" obrigatorio htmlFor="usu-f-email">
          <Input id="usu-f-email" type="email" value={f.email} onChange={(e) => setF({ ...f, email: e.target.value })} />
        </Field>
        <Field label="Login" htmlFor="usu-f-login" dica="Opcional: para entrar sem digitar o e-mail.">
          <Input
            id="usu-f-login"
            className="font-mono"
            autoComplete="off"
            spellCheck={false}
            value={f.login}
            onChange={(e) => setF({ ...f, login: e.target.value.toLowerCase() })}
            placeholder="ex.: ana.silva"
          />
        </Field>
        <Field label="Perfil de acesso" htmlFor="usu-f-perfil">
          <NativeSelect id="usu-f-perfil" value={f.perfil} onChange={(e) => setF({ ...f, perfil: e.target.value })}>
            {opcoes.map((p) => (
              <option key={p} value={p}>
                {p}
              </option>
            ))}
          </NativeSelect>
        </Field>
        <Field label="Acesso ao sistema" htmlFor="usu-f-acesso" dica={f.acesso_sistema ? "Entra no sistema com e-mail ou login e senha." : "Só aparece na equipe (lança horas pelos outros); não entra no sistema."}>
          <label className="flex h-9 items-center gap-2 text-sm">
            <Switch id="usu-f-acesso" checked={f.acesso_sistema} onCheckedChange={(v) => setF({ ...f, acesso_sistema: v })} />
            {f.acesso_sistema ? "Com acesso" : "Sem acesso"}
          </label>
        </Field>
      </div>
    </FormDialog>
  );
}
