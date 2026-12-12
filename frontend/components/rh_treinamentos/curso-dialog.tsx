"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { toast } from "sonner";

import { Field, FormSection, SwitchRow } from "@/components/mayacorp/form";
import { FormDialog } from "@/components/mayacorp/form-dialog";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Switch } from "@/components/ui/switch";
import { Textarea } from "@/components/ui/textarea";
import { api } from "@/lib/api";
import type { CursoIn, CursoOut } from "@/lib/rh_treinamentos";

import { NumeroCampo } from "./comum";

const VAZIO: CursoIn = {
  titulo: "",
  descricao: "",
  categoria: "",
  carga_horaria_min: 60,
  ativo: false,
  aberto_a_todos: true,
  obrigatorio: false,
  obrigatorio_cargos: [],
  prazo_dias: 0,
  validade_meses: 0,
  nota_minima: 70,
  max_tentativas: 3,
  questoes_prova: 10,
  tempo_prova_min: 0,
};

function inicial(curso?: CursoOut | null): CursoIn {
  if (!curso) return VAZIO;
  const { titulo, descricao, categoria, carga_horaria_min, ativo, aberto_a_todos, obrigatorio, obrigatorio_cargos, prazo_dias, validade_meses, nota_minima, max_tentativas, questoes_prova, tempo_prova_min } = curso;
  return { titulo, descricao, categoria, carga_horaria_min, ativo, aberto_a_todos, obrigatorio, obrigatorio_cargos, prazo_dias, validade_meses, nota_minima, max_tentativas, questoes_prova, tempo_prova_min };
}

export function CursoDialog({ open, onOpenChange, curso, onSalvo }: { open: boolean; onOpenChange: (o: boolean) => void; curso?: CursoOut | null; onSalvo?: (c: CursoOut) => void }) {
  // o pai monta o diálogo com `key` diferente a cada abertura, então o estado inicial basta
  const [f, setF] = useState<CursoIn>(() => inicial(curso));
  const qc = useQueryClient();
  const cargos = useQuery({ queryKey: ["trn", "cargos"], queryFn: () => api.get<{ id: number; nome: string }[]>("/rh/treinamentos/cargos"), enabled: open });
  const set = <K extends keyof CursoIn>(k: K, v: CursoIn[K]) => setF((x) => ({ ...x, [k]: v }));

  const salvar = useMutation({
    mutationFn: () => (curso ? api.put<CursoOut>(`/rh/treinamentos/cursos/${curso.id}`, f) : api.post<CursoOut>("/rh/treinamentos/cursos", f)),
    onSuccess: (c) => {
      toast.success(curso ? "Curso salvo." : "Curso criado. Agora monte o conteúdo.");
      qc.invalidateQueries({ queryKey: ["trn"] });
      onOpenChange(false);
      onSalvo?.(c);
    },
    onError: (e: Error) => toast.error(e.message),
  });

  return (
    <FormDialog
      open={open}
      onOpenChange={onOpenChange}
      titulo={curso ? "Editar curso" : "Novo curso"}
      descricao="Dados gerais, quem precisa fazer e as regras da prova."
      largura="xl"
      salvando={salvar.isPending}
      onSubmit={(e) => {
        e.preventDefault();
        salvar.mutate();
      }}
    >
      <div className="divide-y">
        <FormSection titulo="Curso" descricao="O que a equipe vê no catálogo.">
          <Field label="Título" obrigatorio className="sm:col-span-2">
            <Input value={f.titulo} onChange={(e) => set("titulo", e.target.value)} required minLength={2} maxLength={160} />
          </Field>
          <Field label="Categoria" dica="Ex.: Compliance, Integração, Sistemas">
            <Input value={f.categoria ?? ""} onChange={(e) => set("categoria", e.target.value)} maxLength={80} />
          </Field>
          <Field label="Carga horária (minutos)" dica="Sai no certificado.">
            <NumeroCampo value={f.carga_horaria_min} onChange={(n) => set("carga_horaria_min", n)} min={1} />
          </Field>
          <Field label="Descrição" className="sm:col-span-2">
            <Textarea value={f.descricao ?? ""} onChange={(e) => set("descricao", e.target.value)} rows={3} />
          </Field>
          <div className="sm:col-span-2 grid gap-2">
            <SwitchRow titulo="Publicado" descricao="Desligado = rascunho: ninguém vê nem faz.">
              <Switch checked={f.ativo} onCheckedChange={(v) => set("ativo", v)} />
            </SwitchRow>
            <SwitchRow titulo="Qualquer pessoa pode se inscrever" descricao="Aparece em Meu RH › Treinamentos para quem quiser fazer.">
              <Switch checked={f.aberto_a_todos} onCheckedChange={(v) => set("aberto_a_todos", v)} />
            </SwitchRow>
          </div>
        </FormSection>

        <FormSection titulo="Obrigatoriedade e prazos" descricao="Curso obrigatório matricula sozinho quem precisa, inclusive quem entrar depois.">
          <div className="sm:col-span-2">
            <SwitchRow titulo="Obrigatório" descricao="Sem categoria marcada, vale para toda a equipe.">
              <Switch checked={f.obrigatorio} onCheckedChange={(v) => set("obrigatorio", v)} />
            </SwitchRow>
          </div>
          {f.obrigatorio && (
            <div className="sm:col-span-2 rounded-xl border p-3">
              <p className="mb-2 text-xs text-muted-foreground">Obrigatório só para as categorias:</p>
              <div className="grid gap-2 sm:grid-cols-3">
                {(cargos.data ?? []).map((c) => (
                  <label key={c.id} className="flex items-center gap-2 text-sm">
                    <Checkbox
                      checked={f.obrigatorio_cargos.includes(c.id)}
                      onCheckedChange={(v) => set("obrigatorio_cargos", v ? [...f.obrigatorio_cargos, c.id] : f.obrigatorio_cargos.filter((x) => x !== c.id))}
                    />
                    {c.nome}
                  </label>
                ))}
                {cargos.data?.length === 0 && <p className="text-sm text-muted-foreground">Nenhuma categoria cadastrada.</p>}
              </div>
            </div>
          )}
          <Field label="Prazo para concluir (dias)" dica="Contado da matrícula. 0 = sem prazo.">
            <NumeroCampo value={f.prazo_dias} onChange={(n) => set("prazo_dias", n)} />
          </Field>
          <Field label="Validade (meses)" dica="Depois disso precisa refazer. 0 = não vence.">
            <NumeroCampo value={f.validade_meses} onChange={(n) => set("validade_meses", n)} max={120} />
          </Field>
        </FormSection>

        <FormSection titulo="Prova final" descricao="Só vale se o curso tiver questões no banco da prova; sem banco, o curso é concluído na última aula.">
          <Field label="Nota mínima (%)">
            <NumeroCampo value={f.nota_minima} onChange={(n) => set("nota_minima", n)} max={100} />
          </Field>
          <Field label="Tentativas">
            <NumeroCampo value={f.max_tentativas} onChange={(n) => set("max_tentativas", n)} min={1} max={50} />
          </Field>
          <Field label="Questões sorteadas" dica="0 = todas as do banco.">
            <NumeroCampo value={f.questoes_prova} onChange={(n) => set("questoes_prova", n)} />
          </Field>
          <Field label="Tempo da prova (min)" dica="0 = sem cronômetro.">
            <NumeroCampo value={f.tempo_prova_min} onChange={(n) => set("tempo_prova_min", n)} max={600} />
          </Field>
        </FormSection>
      </div>
    </FormDialog>
  );
}
