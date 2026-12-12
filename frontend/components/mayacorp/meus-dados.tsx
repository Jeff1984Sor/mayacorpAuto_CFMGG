"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Loader2, Lock, UserRound } from "lucide-react";
import { useEffect, useState } from "react";
import { toast } from "sonner";

import { Mono } from "@/components/mayacorp/brand";
import { CidadeInput } from "@/components/mayacorp/cidade-input";
import { Field, NativeSelect } from "@/components/mayacorp/form";
import { SenhaInput } from "@/components/mayacorp/senha-input";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { useCep } from "@/hooks/use-cep";
import { api } from "@/lib/api";
import { data } from "@/lib/format";

const UFS = "AC AL AP AM BA CE DF ES GO MA MT MS MG PA PB PR PE PI RJ RN RS RO RR SC SP SE TO".split(" ");
const LOGIN_RE = /^[a-z0-9._-]{3,60}$/;
const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
const dig = (v: string) => v.replace(/\D/g, "");
const mascaraCep = (v: string) => dig(v).slice(0, 8).replace(/(\d{5})(\d)/, "$1-$2");
const mascaraCpf = (v: string) => dig(v).replace(/(\d{3})(\d{3})(\d{3})(\d{2})/, "$1.$2.$3-$4");
const mascaraTelefone = (v: string) => {
  const d = dig(v).slice(0, 11);
  if (d.length <= 2) return d.length ? `(${d}` : "";
  if (d.length <= 6) return `(${d.slice(0, 2)}) ${d.slice(2)}`;
  if (d.length <= 10) return `(${d.slice(0, 2)}) ${d.slice(2, 6)}-${d.slice(6)}`;
  return `(${d.slice(0, 2)}) ${d.slice(2, 7)}-${d.slice(7)}`;
};

interface MeusDados {
  nome: string;
  email: string;
  login: string | null;
  telefone: string | null;
  cep: string | null;
  logradouro: string | null;
  numero_endereco: string | null;
  complemento: string | null;
  bairro: string | null;
  cidade: string | null;
  uf: string | null;
  cpf: string | null;
  oab: string | null;
  cargo: string | null;
  data_admissao: string | null;
}

const EDITAVEIS = ["nome", "email", "login", "telefone", "cep", "logradouro", "numero_endereco", "complemento", "bairro", "cidade", "uf"] as const;
type Form = Record<(typeof EDITAVEIS)[number], string>;

const paraForm = (d: MeusDados): Form => ({
  nome: d.nome,
  email: d.email,
  login: d.login ?? "",
  telefone: d.telefone ? mascaraTelefone(d.telefone) : "",
  cep: d.cep ? mascaraCep(d.cep) : "",
  logradouro: d.logradouro ?? "",
  numero_endereco: d.numero_endereco ?? "",
  complemento: d.complemento ?? "",
  bairro: d.bairro ?? "",
  cidade: d.cidade ?? "",
  uf: d.uf ?? "",
});

function SoLeitura({ label, valor, mono }: { label: string; valor: string | null; mono?: boolean }) {
  return (
    <Field label={label}>
      <div className="flex h-8 items-center gap-1.5 rounded-lg border bg-muted/50 px-2.5 text-sm text-muted-foreground">
        <Lock className="size-3 shrink-0" />
        {valor ? mono ? <Mono>{valor}</Mono> : <span className="truncate">{valor}</span> : "—"}
      </div>
    </Field>
  );
}

/** Minha conta › Meus dados: o próprio usuário muda nome, e-mail, login, telefone e endereço. */
export function MeusDadosCard() {
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["me", "dados"], queryFn: () => api.get<MeusDados>("/auth/me/dados") });
  const [f, setF] = useState<Form | null>(null);
  const [senha, setSenha] = useState("");
  const [erros, setErros] = useState<Partial<Record<keyof Form, string>>>({});
  const cepApi = useCep();

  /* eslint-disable react-hooks/set-state-in-effect -- carrega o formulário quando os dados chegam */
  useEffect(() => {
    if (q.data) setF(paraForm(q.data));
  }, [q.data]);
  /* eslint-enable react-hooks/set-state-in-effect */

  const salvar = useMutation({
    mutationFn: (corpo: Record<string, string | null>) => api.put<MeusDados>("/auth/me/dados", corpo),
    onSuccess: (d) => {
      qc.setQueryData(["me", "dados"], d);
      qc.invalidateQueries({ queryKey: ["me"] });
      qc.invalidateQueries({ queryKey: ["usuarios"] });
      setSenha("");
      toast.success("Seus dados foram salvos");
    },
  });

  if (!q.data || !f) {
    return (
      <div className="card-surface grid h-40 place-items-center">
        <Loader2 className="size-5 animate-spin text-muted-foreground" />
      </div>
    );
  }

  const original = paraForm(q.data);
  const set = (k: keyof Form, v: string) => setF({ ...f, [k]: v });
  const alterado = EDITAVEIS.some((k) => f[k] !== original[k]);
  const trocaAcesso = f.email.trim().toLowerCase() !== original.email || f.login.trim().toLowerCase() !== original.login;

  const buscarCep = async (v: string) => {
    const r = await cepApi.buscar(v);
    if (r)
      setF((o) =>
        o && {
          ...o,
          logradouro: r.logradouro || o.logradouro,
          bairro: r.bairro || o.bairro,
          cidade: r.localidade || o.cidade,
          uf: r.uf || o.uf,
          complemento: o.complemento || r.complemento,
        },
      );
  };

  const enviar = (e: React.FormEvent) => {
    e.preventDefault();
    const er: typeof erros = {};
    if (f.nome.trim().length < 2) er.nome = "Informe o seu nome.";
    if (!EMAIL_RE.test(f.email.trim())) er.email = "E-mail inválido.";
    if (f.login.trim() && !LOGIN_RE.test(f.login.trim())) er.login = "De 3 a 60 caracteres: letras minúsculas, números, ponto, hífen ou _.";
    if (f.cep && dig(f.cep).length !== 8) er.cep = "CEP com 8 dígitos.";
    setErros(er);
    if (Object.keys(er).length) return;
    if (trocaAcesso && !senha) return toast.error("Para trocar o e-mail ou o login, digite a sua senha atual.");
    const n = (v: string) => v.trim() || null;
    salvar.mutate({
      nome: f.nome.trim(),
      email: f.email.trim().toLowerCase(),
      login: n(f.login.toLowerCase()),
      telefone: n(f.telefone),
      cep: dig(f.cep) || null,
      logradouro: n(f.logradouro),
      numero_endereco: n(f.numero_endereco),
      complemento: n(f.complemento),
      bairro: n(f.bairro),
      cidade: n(f.cidade),
      uf: n(f.uf),
      senha_atual: trocaAcesso ? senha : null,
    });
  };

  const d = q.data;
  return (
    <form className="card-surface space-y-5 p-5" onSubmit={enviar}>
      <h3 className="flex items-center gap-2 font-semibold">
        <UserRound className="size-4 text-info-ink" /> Meus dados
      </h3>

      <div className="grid gap-4 sm:grid-cols-6">
        <Field label="Nome" obrigatorio htmlFor="eu-nome" erro={erros.nome} className="sm:col-span-6">
          <Input id="eu-nome" value={f.nome} onChange={(e) => set("nome", e.target.value)} maxLength={150} autoComplete="name" />
        </Field>
        <Field label="E-mail" obrigatorio htmlFor="eu-email" erro={erros.email} dica="Usado para entrar e para recuperar a senha." className="sm:col-span-3">
          <Input id="eu-email" type="email" value={f.email} onChange={(e) => set("email", e.target.value)} autoComplete="email" />
        </Field>
        <Field label="Usuário (login)" htmlFor="eu-login" erro={erros.login} dica="Opcional: para entrar sem digitar o e-mail." className="sm:col-span-3">
          <Input
            id="eu-login"
            className="font-mono"
            autoComplete="off"
            spellCheck={false}
            value={f.login}
            onChange={(e) => set("login", e.target.value.toLowerCase())}
            placeholder="ex.: ana.silva"
          />
        </Field>
        {trocaAcesso && (
          <Field label="Sua senha atual" obrigatorio dica="Pedimos a senha para trocar o e-mail ou o login." className="sm:col-span-3">
            <SenhaInput value={senha} onChange={setSenha} autoComplete="current-password" />
          </Field>
        )}
        <Field label="Telefone" htmlFor="eu-telefone" className={trocaAcesso ? "sm:col-span-3" : "sm:col-span-2"}>
          <Input
            id="eu-telefone"
            inputMode="tel"
            className="num"
            value={f.telefone}
            onChange={(e) => set("telefone", mascaraTelefone(e.target.value))}
            placeholder="(11) 90000-0000"
            autoComplete="tel"
          />
        </Field>
      </div>

      <div className="grid gap-4 border-t pt-4 sm:grid-cols-6">
        <Field label="CEP" htmlFor="eu-cep" erro={erros.cep} className="sm:col-span-2">
          <div className="relative">
            <Input
              id="eu-cep"
              inputMode="numeric"
              className="num pr-8"
              value={f.cep}
              onChange={(e) => {
                const v = mascaraCep(e.target.value);
                set("cep", v);
                if (dig(v).length === 8 && dig(v) !== dig(f.cep)) buscarCep(v);
              }}
              placeholder="00000-000"
            />
            {cepApi.carregando && <Loader2 className="absolute top-1/2 right-2.5 size-4 -translate-y-1/2 animate-spin text-muted-foreground" />}
          </div>
        </Field>
        <Field label="Logradouro" htmlFor="eu-logradouro" className="sm:col-span-4">
          <Input id="eu-logradouro" value={f.logradouro} onChange={(e) => set("logradouro", e.target.value)} maxLength={150} />
        </Field>
        <Field label="Número" htmlFor="eu-numero" className="sm:col-span-2">
          <Input id="eu-numero" value={f.numero_endereco} onChange={(e) => set("numero_endereco", e.target.value)} maxLength={10} />
        </Field>
        <Field label="Complemento" htmlFor="eu-complemento" className="sm:col-span-4">
          <Input id="eu-complemento" value={f.complemento} onChange={(e) => set("complemento", e.target.value)} maxLength={60} />
        </Field>
        <Field label="Bairro" htmlFor="eu-bairro" className="sm:col-span-2">
          <Input id="eu-bairro" value={f.bairro} onChange={(e) => set("bairro", e.target.value)} maxLength={80} />
        </Field>
        <Field label="Cidade" htmlFor="eu-cidade" className="sm:col-span-3">
          <CidadeInput uf={f.uf} id="eu-cidade" value={f.cidade} onChange={(e) => set("cidade", e.target.value)} maxLength={80} />
        </Field>
        <Field label="UF" htmlFor="eu-uf" className="sm:col-span-1">
          <NativeSelect id="eu-uf" value={f.uf} onChange={(e) => set("uf", e.target.value)}>
            <option value="">—</option>
            {UFS.map((u) => (
              <option key={u} value={u}>
                {u}
              </option>
            ))}
          </NativeSelect>
        </Field>
      </div>

      <div className="grid gap-4 border-t pt-4 sm:grid-cols-4">
        <SoLeitura label="CPF" valor={d.cpf ? mascaraCpf(d.cpf) : null} mono />
        <SoLeitura label="OAB" valor={d.oab} mono />
        <SoLeitura label="Categoria do profissional" valor={d.cargo} />
        <SoLeitura label="Admissão" valor={d.data_admissao ? data(d.data_admissao) : null} />
        <p className="-mt-2 text-xs text-muted-foreground sm:col-span-4">CPF, OAB, categoria e admissão são alterados por um administrador.</p>
      </div>

      <div className="flex justify-end gap-2">
        {alterado && (
          <Button
            type="button"
            variant="ghost"
            onClick={() => {
              setF(original);
              setSenha("");
              setErros({});
            }}
          >
            Desfazer
          </Button>
        )}
        <Button type="submit" disabled={!alterado || salvar.isPending}>
          {salvar.isPending && <Loader2 className="animate-spin" />} Salvar meus dados
        </Button>
      </div>
    </form>
  );
}
