"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Loader2, Send, Settings2, Wand2, X } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { ConfirmDialog } from "@/components/mayacorp/confirm-dialog";
import { EmailChips } from "@/components/mayacorp/email-chips";
import { Field, NativeSelect } from "@/components/mayacorp/form";
import { PageHeader } from "@/components/mayacorp/page-header";
import { MesInput, Secao } from "@/components/rh/comum";
import { ModelosEmailConfig, ModelosReciboConfig } from "@/components/rh/config-modelos";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Switch } from "@/components/ui/switch";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Textarea } from "@/components/ui/textarea";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { type Agendamento, competenciaRotulo, type ConfigRH, mesAnterior, mesParaData, type ModeloEmail } from "@/lib/rh";

function AgendamentoConfig({ podeEditar }: { podeEditar: boolean }) {
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["rh", "agendamento"], queryFn: () => api.get<Agendamento>("/rh/agendamento-email") });
  const modelos = useQuery({ queryKey: ["rh", "modelos-email"], queryFn: () => api.get<ModeloEmail[]>("/rh/modelos-email") });
  const [f, setF] = useState<Agendamento | null>(null);
  const [agora, setAgora] = useState(false);
  const form = f ?? q.data ?? null;
  const salvar = useMutation({
    mutationFn: () => api.put<Agendamento>("/rh/agendamento-email", { ativo: form!.ativo, dia: form!.dia, hora: form!.hora, modelo_id: form!.modelo_id, copia: form!.copia }),
    onSuccess: (r) => {
      toast.success("Agendamento salvo.");
      qc.setQueryData(["rh", "agendamento"], r);
      setF(null);
    },
  });
  const enviar = useMutation({
    mutationFn: () => api.post<{ enviados: number; falhas: number }>("/rh/agendamento-email/enviar-agora"),
    onSuccess: (r) => {
      toast.success(`${r.enviados} e-mail(s) enviado(s)${r.falhas ? `, ${r.falhas} falha(s)` : ""}.`);
      setAgora(false);
      qc.invalidateQueries({ queryKey: ["rh"] });
    },
  });
  if (!form) return <Loader2 className="mx-auto my-10 animate-spin text-muted-foreground" />;
  const set = (p: Partial<Agendamento>) => setF({ ...form, ...p });
  return (
    <Secao
      titulo="E-mail de pagamento automático"
      descricao="No dia marcado, cada colaborador ativo com verba no mês recebe o extrato do mês anterior. Nunca sai duas vezes para a mesma competência."
      acoes={
        podeEditar && (
          <Button variant="outline" size="sm" onClick={() => setAgora(true)}>
            <Send /> Enviar agora
          </Button>
        )
      }
    >
      <form
        onSubmit={(e) => {
          e.preventDefault();
          salvar.mutate();
        }}
        className="space-y-4"
      >
        <label className="flex items-center gap-2 text-sm">
          <Switch checked={form.ativo} disabled={!podeEditar} onCheckedChange={(v) => set({ ativo: v })} /> Enviar automaticamente
        </label>
        <div className="grid gap-3 sm:grid-cols-4">
          <Field label="Dia do mês" dica="1 a 28 (fevereiro não tem 29 a 31).">
            <Input type="number" min={1} max={28} value={form.dia} disabled={!podeEditar} onChange={(e) => set({ dia: Number(e.target.value) })} />
          </Field>
          <Field label="A partir das">
            <NativeSelect value={form.hora} disabled={!podeEditar} onChange={(e) => set({ hora: Number(e.target.value) })}>
              {Array.from({ length: 24 }, (_, h) => (
                <option key={h} value={h}>
                  {String(h).padStart(2, "0")}:00
                </option>
              ))}
            </NativeSelect>
          </Field>
          <Field label="Modelo" className="sm:col-span-2">
            <NativeSelect value={form.modelo_id ?? ""} disabled={!podeEditar} onChange={(e) => set({ modelo_id: e.target.value ? Number(e.target.value) : null })}>
              <option value="">O primeiro modelo ativo</option>
              {modelos.data
                ?.filter((m) => m.ativo)
                .map((m) => (
                  <option key={m.id} value={m.id}>
                    {m.nome}
                  </option>
                ))}
            </NativeSelect>
          </Field>
        </div>
        <Field label="Sempre em cópia" dica="Vale também para o envio manual pela ficha.">
          <EmailChips value={form.copia} onChange={(copia) => set({ copia })} placeholder="financeiro@escritorio.com.br" />
        </Field>
        <p className="text-xs text-muted-foreground">
          Última competência enviada: <strong className="capitalize">{competenciaRotulo(form.ultima_competencia)}</strong> · próxima:{" "}
          <strong className="capitalize">{competenciaRotulo(form.proxima_competencia)}</strong>
        </p>
        {podeEditar && f && (
          <div className="flex justify-end gap-2">
            <Button type="button" variant="outline" onClick={() => setF(null)}>
              <X /> Descartar
            </Button>
            <Button type="submit" disabled={salvar.isPending}>
              {salvar.isPending && <Loader2 className="animate-spin" />}
              Salvar
            </Button>
          </div>
        )}
      </form>
      <ConfirmDialog
        open={agora}
        onOpenChange={setAgora}
        titulo={`Enviar agora o pagamento de ${competenciaRotulo(form.proxima_competencia)}?`}
        descricao="Todo colaborador ativo com e-mail e verba no mês recebe o extrato, mesmo que a competência já tenha saído."
        confirmar="Enviar"
        carregando={enviar.isPending}
        onConfirm={() => enviar.mutate()}
      />
    </Secao>
  );
}

function GerarRecibosMes() {
  const qc = useQueryClient();
  const [mes, setMes] = useState(mesAnterior());
  const gerar = useMutation({
    mutationFn: () => api.post<{ gerados: number }>("/rh/recibos/gerar-todos", { competencia: mesParaData(mes) }),
    onSuccess: (r) => {
      toast.success(`${r.gerados} recibo(s) gerado(s).`);
      qc.invalidateQueries({ queryKey: ["rh"] });
    },
  });
  return (
    <Secao titulo="Recibos do mês" descricao="Gera (ou refaz) o recibo de todo colaborador ativo com verba na competência, com o modelo padrão.">
      <div className="flex flex-wrap items-end gap-2">
        <Field label="Competência">
          <MesInput value={mes} onChange={setMes} />
        </Field>
        <Button disabled={!mes || gerar.isPending} onClick={() => gerar.mutate()}>
          {gerar.isPending ? <Loader2 className="animate-spin" /> : <Wand2 />} Gerar recibos
        </Button>
      </div>
    </Secao>
  );
}

function GeraisConfig({ podeEditar }: { podeEditar: boolean }) {
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["rh", "configuracoes"], queryFn: () => api.get<ConfigRH>("/rh/configuracoes") });
  const [f, setF] = useState<ConfigRH | null>(null);
  const [novo, setNovo] = useState("");
  const form = f ?? q.data ?? null;
  const salvar = useMutation({
    mutationFn: () => api.put<ConfigRH>("/rh/configuracoes", form),
    onSuccess: (r) => {
      toast.success("Configurações salvas.");
      qc.setQueryData(["rh", "configuracoes"], r);
      qc.invalidateQueries({ queryKey: ["rh", "opcoes"] });
      setF(null);
    },
  });
  if (!form) return <Loader2 className="mx-auto my-10 animate-spin text-muted-foreground" />;
  const set = (p: Partial<ConfigRH>) => setF({ ...form, ...p });
  const addDepto = () => {
    const d = novo.trim();
    if (d && !form.departamentos.includes(d)) set({ departamentos: [...form.departamentos, d] });
    setNovo("");
  };
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        salvar.mutate();
      }}
      className="space-y-4"
    >
      <Secao titulo="Avisos de comemoração" descricao="Um e-mail para a equipe ativa no dia: aniversário de vida e de casa. Cada aviso sai uma vez só.">
        <div className="space-y-3">
          <label className="flex items-center gap-2 text-sm">
            <Switch checked={form.aviso_aniversario} disabled={!podeEditar} onCheckedChange={(v) => set({ aviso_aniversario: v })} /> Aniversário (data de nascimento)
          </label>
          <label className="flex items-center gap-2 text-sm">
            <Switch checked={form.aviso_tempo_casa} disabled={!podeEditar} onCheckedChange={(v) => set({ aviso_tempo_casa: v })} /> Tempo de casa (data de admissão)
          </label>
          <Field label="Mensagem de aniversário" dica="Em branco, vai a mensagem padrão. Uma linha por parágrafo.">
            <Textarea rows={4} value={form.aviso_mensagem ?? ""} disabled={!podeEditar} onChange={(e) => set({ aviso_mensagem: e.target.value })} />
          </Field>
        </div>
      </Secao>
      <Secao titulo="Departamentos" descricao="Sugestões na ficha do colaborador (os que já estão em uso aparecem sozinhos).">
        <div className="flex flex-wrap gap-1.5">
          {form.departamentos.map((d) => (
            <span key={d} className="inline-flex items-center gap-1 rounded-lg border bg-muted/40 px-2 py-1 text-sm">
              {d}
              {podeEditar && (
                <button type="button" aria-label={`Remover ${d}`} onClick={() => set({ departamentos: form.departamentos.filter((x) => x !== d) })}>
                  <X className="size-3.5" />
                </button>
              )}
            </span>
          ))}
          {!form.departamentos.length && <p className="text-sm text-muted-foreground">Nenhum departamento cadastrado.</p>}
        </div>
        {podeEditar && (
          <div className="mt-3 flex gap-2">
            <Input
              value={novo}
              onChange={(e) => setNovo(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter") {
                  e.preventDefault();
                  addDepto();
                }
              }}
              placeholder="Ex.: Contencioso"
              className="w-64"
            />
            <Button type="button" variant="outline" onClick={addDepto}>
              Adicionar
            </Button>
          </div>
        )}
      </Secao>
      <Secao titulo="Documentos">
        <Field label="Cidade dos recibos" dica={'Sai antes da data: "São Paulo, 05 de junho de 2026".'} className="max-w-sm">
          <Input value={form.cidade_documentos ?? ""} disabled={!podeEditar} onChange={(e) => set({ cidade_documentos: e.target.value })} />
        </Field>
      </Secao>
      {podeEditar && f && (
        <div className="flex justify-end gap-2">
          <Button type="button" variant="outline" onClick={() => setF(null)}>
            Descartar
          </Button>
          <Button type="submit" disabled={salvar.isPending}>
            {salvar.isPending && <Loader2 className="animate-spin" />}
            Salvar
          </Button>
        </div>
      )}
    </form>
  );
}

export default function ConfiguracoesRHPage() {
  const { pode } = useAuth();
  const remuneracao = pode("rh_remuneracao.ver");
  const editaRemuneracao = pode("rh_remuneracao.editar");
  const [aba, setAba] = useState(remuneracao ? "emails" : "gerais");
  return (
    <div>
      <PageHeader
        titulo="Configurações do RH"
        descricao="Modelos de e-mail e de recibo, envio automático do pagamento, avisos e listas."
        icone={Settings2}
        migalhas={[{ label: "RH" }, { label: "Configurações" }]}
      />
      <Tabs value={aba} onValueChange={(v) => setAba(String(v))}>
        <TabsList>
          {remuneracao && <TabsTrigger value="emails">Modelos de e-mail</TabsTrigger>}
          {remuneracao && <TabsTrigger value="recibos">Modelos de recibo</TabsTrigger>}
          {remuneracao && <TabsTrigger value="agendamento">Envio automático</TabsTrigger>}
          <TabsTrigger value="gerais">Avisos e listas</TabsTrigger>
        </TabsList>
        {remuneracao && (
          <>
            <TabsContent value="emails" className="pt-4">
              <ModelosEmailConfig podeEditar={editaRemuneracao} />
            </TabsContent>
            <TabsContent value="recibos" className="space-y-4 pt-4">
              <ModelosReciboConfig podeEditar={editaRemuneracao} />
              {editaRemuneracao && <GerarRecibosMes />}
            </TabsContent>
            <TabsContent value="agendamento" className="pt-4">
              <AgendamentoConfig podeEditar={editaRemuneracao} />
            </TabsContent>
          </>
        )}
        <TabsContent value="gerais" className="pt-4">
          <GeraisConfig podeEditar={pode("rh_colaboradores.editar")} />
        </TabsContent>
      </Tabs>
    </div>
  );
}
