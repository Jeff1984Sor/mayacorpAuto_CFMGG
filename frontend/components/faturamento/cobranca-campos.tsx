"use client";

import { useQuery } from "@tanstack/react-query";
import { Plus, X } from "lucide-react";
import { useState } from "react";

import { NativeSelect } from "@/components/mayacorp/form";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { api } from "@/lib/api";
import { FORMAS, type ModoVencimento, type Vencimento } from "@/lib/cobranca";
import type { ProfissionalOut } from "@/lib/faturamento";

/** Regra de vencimento da fatura. No contrato: padrão do escritório, na emissão, N dias ou dia N do mês.
 * Na revisão/fatura (`fatura`), também "como no contrato" (vazio) e uma data específica. */
export function VencimentoCampo({
  id,
  valor,
  onChange,
  fatura = false,
  herdaTexto,
}: {
  id: string;
  valor: Vencimento;
  onChange: (v: Vencimento) => void;
  fatura?: boolean;
  /** revisão: texto da opção "como no contrato" (vazio = herda). Sem ele, vazio = padrão do escritório. */
  herdaTexto?: string;
}) {
  const modos: { v: ModoVencimento | ""; l: string }[] = [
    ...(herdaTexto ? [{ v: "" as const, l: herdaTexto }] : []),
    { v: herdaTexto || fatura ? "padrao" : "", l: "Padrão do escritório" },
    { v: "emissao", l: "Na emissão" },
    { v: "dias", l: "Dias após a emissão" },
    { v: "dia_mes", l: "Dia fixo do mês" },
    ...(fatura ? [{ v: "data" as const, l: "Data específica" }] : []),
  ];
  const modo = valor.modo ?? "";
  return (
    <div className="flex flex-wrap items-center gap-2">
      <NativeSelect
        id={id}
        className="min-w-44 flex-1"
        value={modo}
        onChange={(e) => {
          const m = (e.target.value || null) as ModoVencimento | null;
          onChange({ modo: m, dia: m === "dias" ? (valor.dia ?? 10) : m === "dia_mes" ? (valor.dia ?? 10) : null, data: m === "data" ? valor.data : null });
        }}
      >
        {modos.map((m) => (
          <option key={m.v || "vazio"} value={m.v}>
            {m.l}
          </option>
        ))}
      </NativeSelect>
      {(modo === "dias" || modo === "dia_mes") && (
        <span className="flex items-center gap-1.5 text-sm text-muted-foreground">
          {modo === "dia_mes" && "dia"}
          <Input
            type="number"
            aria-label={modo === "dias" ? "Dias após a emissão" : "Dia do mês"}
            className="h-9 w-20"
            min={modo === "dias" ? 0 : 1}
            max={modo === "dias" ? 365 : 31}
            value={valor.dia ?? ""}
            onChange={(e) => onChange({ ...valor, dia: e.target.value === "" ? null : Number(e.target.value) })}
          />
          {modo === "dias" && "dia(s)"}
        </span>
      )}
      {modo === "data" && (
        <Input type="date" aria-label="Data de vencimento" className="h-9 w-40" value={valor.data ?? ""} onChange={(e) => onChange({ ...valor, data: e.target.value || null })} />
      )}
    </div>
  );
}

export function FormaPagamentoSelect({
  id,
  valor,
  onChange,
  vazio = "Não informada",
}: {
  id: string;
  valor: string | null;
  onChange: (v: string | null) => void;
  vazio?: string;
}) {
  return (
    <NativeSelect id={id} value={valor ?? ""} onChange={(e) => onChange(e.target.value || null)}>
      <option value="">{vazio}</option>
      {FORMAS.map((f) => (
        <option key={f.v} value={f.v}>
          {f.l}
        </option>
      ))}
    </NativeSelect>
  );
}

/** Usuário que revisa a fatura (vira o responsável da revisão). */
export function RevisorSelect({
  id,
  valor,
  onChange,
  vazio = "Quem enviar para revisão",
  menos = [],
  rotulo,
}: {
  id: string;
  valor: number | null;
  onChange: (v: number | null) => void;
  vazio?: string;
  /** quem não deve aparecer (já escolhido em outro campo) */
  menos?: number[];
  rotulo?: string;
}) {
  const q = useQuery({
    queryKey: ["fat", "profissionais"],
    queryFn: () => api.get<ProfissionalOut[]>("/faturamento/profissionais"),
    staleTime: 60_000,
  });
  const lista = (q.data ?? []).filter((p) => p.id === valor || (p.ativo && p.acesso_sistema && !menos.includes(p.id)));
  return (
    <NativeSelect
      id={id}
      aria-label={rotulo}
      value={valor ?? ""}
      onChange={(e) => onChange(e.target.value ? Number(e.target.value) : null)}
    >
      <option value="">{vazio}</option>
      {lista.map((p) => (
        <option key={p.id} value={p.id}>
          {p.nome}
        </option>
      ))}
    </NativeSelect>
  );
}

/** Revisores do contrato: o principal e, se houver, os demais (um por linha). */
export function RevisoresCampo({
  id,
  principal,
  outros,
  onChange,
}: {
  id: string;
  principal: number | null;
  outros: number[];
  onChange: (principal: number | null, outros: number[]) => void;
}) {
  const [novo, setNovo] = useState(false);
  const todos = principal ? [principal, ...outros] : outros;
  const remover = (uid: number) => onChange(principal, outros.filter((o) => o !== uid));
  return (
    <div className="space-y-2">
      {/* tirar o principal promove o próximo: nunca sobram revisores sem um principal */}
      <RevisorSelect
        id={id}
        valor={principal}
        menos={outros}
        onChange={(v) => (v ? onChange(v, outros) : onChange(outros[0] ?? null, outros.slice(1)))}
      />
      {outros.map((uid, i) => (
        <div key={uid} className="flex items-center gap-1">
          <div className="min-w-0 flex-1">
            <RevisorSelect
              id={`${id}-${i + 2}`}
              rotulo={`${i + 2}º revisor`}
              valor={uid}
              menos={todos}
              vazio="Remover"
              onChange={(v) => (v ? onChange(principal, outros.map((o) => (o === uid ? v : o))) : remover(uid))}
            />
          </div>
          <Button type="button" variant="ghost" size="icon" aria-label={`Remover o ${i + 2}º revisor`} onClick={() => remover(uid)}>
            <X />
          </Button>
        </div>
      ))}
      {principal && novo && (
        <RevisorSelect
          id={`${id}-novo`}
          rotulo="Novo revisor"
          valor={null}
          menos={todos}
          vazio="Escolha o revisor"
          onChange={(v) => {
            if (v) onChange(principal, [...outros, v]);
            setNovo(false);
          }}
        />
      )}
      {principal && !novo && (
        <Button type="button" variant="ghost" size="sm" className="-ml-2 h-7 text-xs" onClick={() => setNovo(true)}>
          <Plus /> Adicionar revisor
        </Button>
      )}
    </div>
  );
}
