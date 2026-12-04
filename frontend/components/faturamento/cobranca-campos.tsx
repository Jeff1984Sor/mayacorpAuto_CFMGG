"use client";

import { useQuery } from "@tanstack/react-query";

import { NativeSelect } from "@/components/mayacorp/form";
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
}: {
  id: string;
  valor: number | null;
  onChange: (v: number | null) => void;
  vazio?: string;
}) {
  const q = useQuery({
    queryKey: ["fat", "profissionais"],
    queryFn: () => api.get<ProfissionalOut[]>("/faturamento/profissionais"),
    staleTime: 60_000,
  });
  const lista = (q.data ?? []).filter((p) => (p.ativo && p.acesso_sistema) || p.id === valor);
  return (
    <NativeSelect id={id} value={valor ?? ""} onChange={(e) => onChange(e.target.value ? Number(e.target.value) : null)}>
      <option value="">{vazio}</option>
      {lista.map((p) => (
        <option key={p.id} value={p.id}>
          {p.nome}
        </option>
      ))}
    </NativeSelect>
  );
}
