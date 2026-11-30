"use client";

import { ArrowDown, ArrowUp, Loader2, Pencil, Phone, Plus, Trash2 } from "lucide-react";
import { useState } from "react";

import { Field, NativeSelect } from "@/components/mayacorp/form";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import type { ContatoEmergencia } from "@/lib/rh";

import { Dado, Secao } from "./comum";

export interface DadosEmergencia {
  contatos: ContatoEmergencia[];
  alergias: string | null;
  reside_sozinho: string | null;
}

/** Saúde e emergência: contatos (lista ordenada), alergias e se mora sozinho. Usado na ficha e no Meu RH. */
export function EmergenciaSecao({
  dados,
  podeEditar,
  salvando,
  onSalvar,
  descricao,
}: {
  dados: DadosEmergencia;
  podeEditar: boolean;
  salvando?: boolean;
  onSalvar: (d: DadosEmergencia) => Promise<unknown>;
  descricao?: string;
}) {
  const [form, setForm] = useState<DadosEmergencia | null>(null);
  const contatos = form?.contatos ?? [];
  const setContato = (i: number, k: keyof ContatoEmergencia, v: string) =>
    form && setForm({ ...form, contatos: contatos.map((c, j) => (j === i ? { ...c, [k]: v } : c)) });
  const mover = (i: number, d: -1 | 1) => {
    if (!form) return;
    const l = [...contatos];
    [l[i], l[i + d]] = [l[i + d], l[i]];
    setForm({ ...form, contatos: l });
  };

  return (
    <Secao
      titulo="Saúde e emergência"
      descricao={descricao ?? "Quem avisar numa emergência, na ordem de prioridade."}
      acoes={
        podeEditar &&
        !form && (
          <Button variant="outline" size="sm" onClick={() => setForm({ ...dados, contatos: dados.contatos.map((c) => ({ ...c })) })}>
            <Pencil /> Editar
          </Button>
        )
      }
    >
      {form ? (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            onSalvar({
              contatos: contatos.filter((c) => c.nome.trim()),
              alergias: form.alergias?.trim() || null,
              reside_sozinho: form.reside_sozinho || null,
            }).then(() => setForm(null));
          }}
          className="space-y-4"
        >
          <div className="space-y-2">
            {contatos.map((c, i) => (
              <div key={i} className="grid items-end gap-2 sm:grid-cols-[1fr_10rem_10rem_auto]">
                <Field label={i === 0 ? "Nome" : ""}>
                  <Input value={c.nome} onChange={(e) => setContato(i, "nome", e.target.value)} placeholder="Nome do contato" />
                </Field>
                <Field label={i === 0 ? "Parentesco" : ""}>
                  <Input value={c.parentesco ?? ""} onChange={(e) => setContato(i, "parentesco", e.target.value)} />
                </Field>
                <Field label={i === 0 ? "Telefone" : ""}>
                  <Input value={c.telefone ?? ""} onChange={(e) => setContato(i, "telefone", e.target.value)} />
                </Field>
                <div className="flex gap-1">
                  <Button type="button" variant="ghost" size="icon-sm" disabled={i === 0} onClick={() => mover(i, -1)} aria-label="Subir">
                    <ArrowUp />
                  </Button>
                  <Button type="button" variant="ghost" size="icon-sm" disabled={i === contatos.length - 1} onClick={() => mover(i, 1)} aria-label="Descer">
                    <ArrowDown />
                  </Button>
                  <Button
                    type="button"
                    variant="ghost"
                    size="icon-sm"
                    onClick={() => setForm({ ...form, contatos: contatos.filter((_, j) => j !== i) })}
                    aria-label="Remover contato"
                  >
                    <Trash2 />
                  </Button>
                </div>
              </div>
            ))}
            <Button type="button" variant="outline" size="sm" onClick={() => setForm({ ...form, contatos: [...contatos, { nome: "", parentesco: null, telefone: null }] })}>
              <Plus /> Contato
            </Button>
          </div>
          <div className="grid gap-3 sm:grid-cols-[1fr_12rem]">
            <Field label="Alergias">
              <Textarea rows={2} value={form.alergias ?? ""} onChange={(e) => setForm({ ...form, alergias: e.target.value })} />
            </Field>
            <Field label="Mora sozinho(a)?">
              <NativeSelect value={form.reside_sozinho ?? ""} onChange={(e) => setForm({ ...form, reside_sozinho: e.target.value })}>
                <option value="">Não informado</option>
                <option value="sim">Sim</option>
                <option value="nao">Não</option>
              </NativeSelect>
            </Field>
          </div>
          <div className="flex justify-end gap-2">
            <Button type="button" variant="outline" onClick={() => setForm(null)}>
              Cancelar
            </Button>
            <Button type="submit" disabled={salvando}>
              {salvando && <Loader2 className="animate-spin" />}
              Salvar
            </Button>
          </div>
        </form>
      ) : (
        <div className="space-y-4">
          {dados.contatos.length ? (
            <ol className="space-y-2">
              {dados.contatos.map((c, i) => (
                <li key={c.id ?? i} className="flex flex-wrap items-center gap-x-3 gap-y-1 rounded-lg border px-3 py-2 text-sm">
                  <span className="grid size-6 place-items-center rounded-full bg-brand/12 text-xs font-semibold text-navy dark:text-brand">{i + 1}</span>
                  <span className="font-medium">{c.nome}</span>
                  {c.parentesco && <span className="text-muted-foreground">{c.parentesco}</span>}
                  {c.telefone && (
                    <a href={`tel:${c.telefone}`} className="ml-auto inline-flex items-center gap-1 font-mono text-xs hover:underline">
                      <Phone className="size-3.5" /> {c.telefone}
                    </a>
                  )}
                </li>
              ))}
            </ol>
          ) : (
            <p className="text-sm text-muted-foreground">Nenhum contato de emergência cadastrado.</p>
          )}
          <div className="grid gap-4 sm:grid-cols-2">
            <Dado rotulo="Alergias" valor={dados.alergias} />
            <Dado rotulo="Mora sozinho(a)?" valor={dados.reside_sozinho === "sim" ? "Sim" : dados.reside_sozinho === "nao" ? "Não" : null} />
          </div>
        </div>
      )}
    </Secao>
  );
}
