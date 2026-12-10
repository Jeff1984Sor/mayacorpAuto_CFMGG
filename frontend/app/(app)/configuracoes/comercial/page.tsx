"use client";

// Configurações › Comercial: etapas do funil (nome, ordem, probabilidade e cor; pelo menos 2) e motivos de perda.
// Etapa ou motivo em uso nunca é apagado: sai da lista = desativado.

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { ArrowDown, ArrowUp, Plus, Save, Trash2 } from "lucide-react";
import { useEffect, useState } from "react";
import { toast } from "sonner";

import { FormSection } from "@/components/mayacorp/form";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Switch } from "@/components/ui/switch";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { type Etapa, type Motivo, useCrmConfig } from "@/lib/crm";

type EtapaEd = { id?: number; nome: string; probabilidade: number; cor: string; ativo: boolean };
type MotivoEd = { id?: number; nome: string; ativo: boolean };

function mover<T>(l: T[], i: number, d: number): T[] {
  const n = [...l];
  const j = i + d;
  if (j < 0 || j >= n.length) return l;
  [n[i], n[j]] = [n[j], n[i]];
  return n;
}

export default function ConfigComercialPage() {
  const cfg = useCrmConfig();
  const qc = useQueryClient();
  const { pode } = useAuth();
  const podeEditar = pode("crm_config.editar");
  const [etapas, setEtapas] = useState<EtapaEd[]>([]);
  const [motivos, setMotivos] = useState<MotivoEd[]>([]);
  /* eslint-disable react-hooks/set-state-in-effect -- carrega da API */
  useEffect(() => {
    if (!cfg.data) return;
    setEtapas(cfg.data.etapas.map((e: Etapa) => ({ id: e.id, nome: e.nome, probabilidade: e.probabilidade, cor: e.cor ?? "#7C8FFF", ativo: e.ativo })));
    setMotivos(cfg.data.motivos.map((m: Motivo) => ({ id: m.id, nome: m.nome, ativo: m.ativo })));
  }, [cfg.data]);
  /* eslint-enable react-hooks/set-state-in-effect */
  const salvarEtapas = useMutation({
    mutationFn: () => api.put("/crm/etapas", etapas),
    onSuccess: () => {
      toast.success("Funil salvo");
      qc.invalidateQueries({ queryKey: ["crm"] });
    },
  });
  const salvarMotivos = useMutation({
    mutationFn: () => api.put("/crm/motivos", motivos),
    onSuccess: () => {
      toast.success("Motivos de perda salvos");
      qc.invalidateQueries({ queryKey: ["crm"] });
    },
  });
  const ativas = etapas.filter((e) => e.ativo);
  return (
    <div className="space-y-6">
      <FormSection
        titulo="Etapas do funil"
        descricao="Na ordem em que a oportunidade avança. A probabilidade é parâmetro da etapa: o forecast ponderado é Σ valor × probabilidade. Ganha e Perdida são resultados, não etapas."
      >
        <div className="sm:col-span-2">
        <ul className="space-y-2">
          {etapas.map((e, i) => (
            <li key={e.id ?? `n${i}`} className="flex flex-wrap items-center gap-2 rounded-xl border p-2">
              <div className="flex flex-col">
                <Button type="button" size="icon-sm" variant="ghost" aria-label="Subir" disabled={i === 0} onClick={() => setEtapas(mover(etapas, i, -1))}>
                  <ArrowUp />
                </Button>
                <Button type="button" size="icon-sm" variant="ghost" aria-label="Descer" disabled={i === etapas.length - 1} onClick={() => setEtapas(mover(etapas, i, 1))}>
                  <ArrowDown />
                </Button>
              </div>
              <input
                type="color"
                aria-label="Cor"
                value={e.cor}
                onChange={(ev) => setEtapas(etapas.map((x, j) => (j === i ? { ...x, cor: ev.target.value.toUpperCase() } : x)))}
                className="size-8 cursor-pointer rounded-md border bg-transparent"
              />
              <Input className="min-w-40 flex-1" aria-label="Nome da etapa" value={e.nome} onChange={(ev) => setEtapas(etapas.map((x, j) => (j === i ? { ...x, nome: ev.target.value } : x)))} />
              <div className="flex items-center gap-1">
                <Input
                  type="number"
                  min={0}
                  max={100}
                  className="w-20"
                  aria-label="Probabilidade"
                  value={e.probabilidade}
                  onChange={(ev) => setEtapas(etapas.map((x, j) => (j === i ? { ...x, probabilidade: Number(ev.target.value) } : x)))}
                />
                <span className="text-sm text-muted-foreground">%</span>
              </div>
              <label className="flex items-center gap-2 text-sm">
                <Switch checked={e.ativo} onCheckedChange={(v) => setEtapas(etapas.map((x, j) => (j === i ? { ...x, ativo: v } : x)))} /> ativa
              </label>
              {!e.id && (
                <Button type="button" size="icon-sm" variant="ghost" aria-label="Tirar" onClick={() => setEtapas(etapas.filter((_, j) => j !== i))}>
                  <Trash2 />
                </Button>
              )}
            </li>
          ))}
        </ul>
        {podeEditar && (
          <div className="mt-3 flex flex-wrap items-center gap-2">
            <Button type="button" variant="outline" onClick={() => setEtapas([...etapas, { nome: "", probabilidade: 50, cor: "#7C8FFF", ativo: true }])}>
              <Plus /> Etapa
            </Button>
            <Button
              type="button"
              disabled={salvarEtapas.isPending}
              onClick={() => (ativas.length < 2 ? toast.error("O funil precisa de pelo menos 2 etapas ativas.") : salvarEtapas.mutate())}
            >
              <Save /> Salvar funil
            </Button>
          </div>
        )}
        </div>
      </FormSection>

      <FormSection titulo="Motivos de perda" descricao="Toda oportunidade perdida exige um motivo: é o que alimenta o gráfico de perdas.">
        <div className="sm:col-span-2">
        <ul className="space-y-2">
          {motivos.map((m, i) => (
            <li key={m.id ?? `n${i}`} className="flex flex-wrap items-center gap-2">
              <Input className="min-w-48 flex-1" aria-label="Motivo" value={m.nome} onChange={(ev) => setMotivos(motivos.map((x, j) => (j === i ? { ...x, nome: ev.target.value } : x)))} />
              <label className="flex items-center gap-2 text-sm">
                <Switch checked={m.ativo} onCheckedChange={(v) => setMotivos(motivos.map((x, j) => (j === i ? { ...x, ativo: v } : x)))} /> ativo
              </label>
            </li>
          ))}
        </ul>
        {podeEditar && (
          <div className="mt-3 flex flex-wrap items-center gap-2">
            <Button type="button" variant="outline" onClick={() => setMotivos([...motivos, { nome: "", ativo: true }])}>
              <Plus /> Motivo
            </Button>
            <Button type="button" disabled={salvarMotivos.isPending} onClick={() => salvarMotivos.mutate()}>
              <Save /> Salvar motivos
            </Button>
          </div>
        )}
        </div>
      </FormSection>
    </div>
  );
}
