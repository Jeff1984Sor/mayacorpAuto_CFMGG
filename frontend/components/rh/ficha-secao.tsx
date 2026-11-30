"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Loader2, Pencil } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { DinheiroInput } from "@/components/financeiro/comum";
import { Field, NativeSelect } from "@/components/mayacorp/form";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { api } from "@/lib/api";
import { data as fmtData, moeda } from "@/lib/format";
import type { Colaborador, ColaboradorIn } from "@/lib/rh";
import { cn } from "@/lib/utils";

import { Dado, deDecimal, paraDecimal, Secao } from "./comum";

export type TipoCampo = "texto" | "data" | "select" | "longo" | "moeda" | "email";

export interface Campo {
  k: keyof ColaboradorIn & keyof Colaborador;
  label: string;
  tipo?: TipoCampo;
  opcoes?: { id: string | number; nome: string }[];
  /** largura no grid de 6 colunas */
  span?: 1 | 2 | 3 | 6;
  mono?: boolean;
  dica?: string;
  desabilitado?: boolean;
  /** texto mostrado na leitura (ex.: nome do gestor em vez do id) */
  exibir?: (c: Colaborador) => React.ReactNode;
}

const SPAN = { 1: "sm:col-span-1", 2: "sm:col-span-2", 3: "sm:col-span-3", 6: "sm:col-span-6" } as const;

function valorInicial(c: Colaborador, campo: Campo): string {
  const v = c[campo.k];
  if (v == null) return "";
  if (campo.tipo === "moeda") return deDecimal(v as string);
  return String(v);
}

function paraApi(campo: Campo, v: string): unknown {
  if (campo.tipo === "moeda") return paraDecimal(v);
  if (campo.tipo === "select" && campo.opcoes?.length && typeof campo.opcoes[0].id === "number") return v ? Number(v) : null;
  return v.trim() === "" ? null : v.trim();
}

/** Bloco da ficha: lê os campos e, com "Editar", vira formulário que manda só o que mudou (PATCH). */
export function FichaSecao({
  colaborador,
  titulo,
  descricao,
  campos,
  podeEditar,
  url,
  chave,
  extraLeitura,
}: {
  colaborador: Colaborador;
  titulo: string;
  descricao?: string;
  campos: Campo[];
  podeEditar: boolean;
  /** onde salvar (padrão: a ficha do RH) */
  url?: string;
  chave?: unknown[];
  extraLeitura?: React.ReactNode;
}) {
  const qc = useQueryClient();
  const [editando, setEditando] = useState(false);
  const [form, setForm] = useState<Record<string, string>>({});
  const abrir = () => {
    setForm(Object.fromEntries(campos.map((c) => [c.k, valorInicial(colaborador, c)])));
    setEditando(true);
  };
  const salvar = useMutation({
    mutationFn: () => {
      const mud: Record<string, unknown> = {};
      for (const c of campos) {
        if (c.desabilitado) continue;
        if (form[c.k] !== valorInicial(colaborador, c)) mud[c.k] = paraApi(c, form[c.k] ?? "");
      }
      if (!Object.keys(mud).length) return Promise.resolve(null);
      return api.patch<Colaborador>(url ?? `/rh/colaboradores/${colaborador.id}`, mud);
    },
    onSuccess: (r) => {
      setEditando(false);
      if (!r) return;
      toast.success("Dados salvos.");
      qc.setQueryData(chave ?? ["rh", "colaborador", colaborador.id], r);
      qc.invalidateQueries({ queryKey: ["rh"] });
    },
  });

  return (
    <Secao
      titulo={titulo}
      descricao={descricao}
      acoes={
        podeEditar &&
        !editando && (
          <Button variant="outline" size="sm" onClick={abrir}>
            <Pencil /> Editar
          </Button>
        )
      }
    >
      {editando ? (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            salvar.mutate();
          }}
        >
          <div className="grid gap-3 sm:grid-cols-6">
            {campos.map((c) => (
              <Field key={c.k} label={c.label} dica={c.dica} className={cn("col-span-full", SPAN[c.span ?? 2])}>
                {c.tipo === "select" ? (
                  <NativeSelect value={form[c.k] ?? ""} disabled={c.desabilitado} onChange={(e) => setForm({ ...form, [c.k]: e.target.value })}>
                    <option value="">—</option>
                    {c.opcoes?.map((o) => (
                      <option key={o.id} value={o.id}>
                        {o.nome}
                      </option>
                    ))}
                  </NativeSelect>
                ) : c.tipo === "longo" ? (
                  <Textarea rows={3} value={form[c.k] ?? ""} disabled={c.desabilitado} onChange={(e) => setForm({ ...form, [c.k]: e.target.value })} />
                ) : c.tipo === "moeda" ? (
                  <DinheiroInput value={form[c.k] ?? ""} disabled={c.desabilitado} onChange={(v) => setForm({ ...form, [c.k]: v })} />
                ) : (
                  <Input
                    type={c.tipo === "data" ? "date" : c.tipo === "email" ? "email" : "text"}
                    value={form[c.k] ?? ""}
                    disabled={c.desabilitado}
                    className={c.mono ? "font-mono" : undefined}
                    onChange={(e) => setForm({ ...form, [c.k]: e.target.value })}
                  />
                )}
              </Field>
            ))}
          </div>
          <div className="mt-4 flex justify-end gap-2">
            <Button type="button" variant="outline" onClick={() => setEditando(false)}>
              Cancelar
            </Button>
            <Button type="submit" disabled={salvar.isPending}>
              {salvar.isPending && <Loader2 className="animate-spin" />}
              Salvar
            </Button>
          </div>
        </form>
      ) : (
        <>
          <div className="grid gap-x-4 gap-y-3 sm:grid-cols-6">
            {campos.map((c) => {
              const v = colaborador[c.k];
              const texto = c.exibir
                ? c.exibir(colaborador)
                : v == null || v === ""
                  ? null
                  : c.tipo === "data"
                    ? fmtData(String(v))
                    : c.tipo === "moeda"
                      ? moeda(v as string)
                      : c.tipo === "select"
                        ? (c.opcoes?.find((o) => String(o.id) === String(v))?.nome ?? String(v))
                        : String(v);
              return <Dado key={c.k} rotulo={c.label} valor={texto} mono={c.mono} className={cn("col-span-full", SPAN[c.span ?? 2])} />;
            })}
          </div>
          {extraLeitura}
        </>
      )}
    </Secao>
  );
}
