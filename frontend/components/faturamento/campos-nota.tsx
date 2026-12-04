"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  ArrowDown,
  ArrowUp,
  ClipboardList,
  Loader2,
  Plus,
  Trash2,
} from "lucide-react";
import { useEffect, useState } from "react";
import { toast } from "sonner";

import { NativeSelect } from "@/components/mayacorp/form";
import { Pill } from "@/components/mayacorp/status-badge";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { api } from "@/lib/api";
import { useUsaContrato } from "@/lib/contrato";
import type { CampoOut } from "@/lib/faturamento";

import { useCampos } from "./campos-adicionais";

/* Campos da fatura e da nota, por cliente (backend: faturamento/campos_nota.py). */

export type FonteCampoNota =
  | "livre"
  | "caso_titulo"
  | "caso_numero"
  | "caso_processo"
  | "campo_caso"
  | "valor_liquido"
  | "contrato_numero";
export type SaidaCampoNota = "ambos" | "nh" | "nota";

export interface CampoNota {
  id: string | null;
  rotulo: string;
  fonte: FonteCampoNota;
  campo_id: number | null;
  saida: SaidaCampoNota;
  obrigatorio: boolean;
}

interface ConfigCamposOut {
  tomador_id: number;
  campos: CampoNota[];
  fontes: Record<FonteCampoNota, string>;
  saidas: Record<SaidaCampoNota, string>;
}

interface CampoValor extends CampoNota {
  id: string;
  valor: string;
}

interface ValoresOut {
  editavel: boolean;
  motivo: string | null;
  campos: CampoValor[];
  faltando: string[];
}

const ROTULO_SAIDA: Record<SaidaCampoNota, string> = {
  ambos: "fatura e nota",
  nh: "fatura",
  nota: "nota fiscal",
};

const NOVO: CampoNota = {
  id: null,
  rotulo: "",
  fonte: "livre",
  campo_id: null,
  saida: "ambos",
  obrigatorio: false,
};

/** Ficha do cliente: quais campos a fatura (PDF) e a NFS-e deste cliente levam. */
export function CamposNotaCliente({
  tomadorId,
  nomeCliente,
}: {
  tomadorId: number;
  nomeCliente: string;
}) {
  const usaContrato = useUsaContrato();
  const qc = useQueryClient();
  const url = `/faturamento/clientes/${tomadorId}/campos-nota`;
  const cfg = useQuery({
    queryKey: ["fat", "campos-nota", "cliente", tomadorId],
    queryFn: () => api.get<ConfigCamposOut>(url),
  });
  const gerais = useCampos();
  const doCliente = useQuery({
    queryKey: ["fat", "campos", "cliente", tomadorId],
    queryFn: () =>
      api.get<CampoOut[]>("/faturamento/campos", { tomador_id: tomadorId }),
  });
  const camposCaso = [
    ...(gerais.data ?? []).filter((c) => c.ativo && !c.tomador_id),
    ...(doCliente.data ?? []).filter((c) => c.ativo),
  ];
  const [lista, setLista] = useState<CampoNota[]>([]);

  /* eslint-disable react-hooks/set-state-in-effect -- carrega a configuração salva */
  useEffect(() => {
    if (cfg.data) setLista(cfg.data.campos);
  }, [cfg.data]);
  /* eslint-enable react-hooks/set-state-in-effect */

  const mudou = JSON.stringify(cfg.data?.campos ?? []) !== JSON.stringify(lista);
  const fontes = Object.entries(cfg.data?.fontes ?? {}) as [FonteCampoNota, string][];
  const saidas = Object.entries(cfg.data?.saidas ?? {}) as [SaidaCampoNota, string][];

  const mudar = (i: number, patch: Partial<CampoNota>) =>
    setLista((l) => l.map((c, k) => (k === i ? { ...c, ...patch } : c)));
  const mover = (i: number, d: -1 | 1) =>
    setLista((l) => {
      const j = i + d;
      if (j < 0 || j >= l.length) return l;
      const n = [...l];
      [n[i], n[j]] = [n[j], n[i]];
      return n;
    });

  const salvar = useMutation({
    mutationFn: () => api.put<ConfigCamposOut>(url, { campos: lista }),
    onSuccess: (r) => {
      qc.setQueryData(["fat", "campos-nota", "cliente", tomadorId], r);
      qc.invalidateQueries({ queryKey: ["fat", "campos-nota"] });
      toast.success("Campos da fatura e da nota salvos");
    },
  });

  return (
    <section className="rounded-2xl border p-4">
      <div className="mb-3 flex flex-wrap items-start gap-3">
        <span className="grid size-9 shrink-0 place-items-center rounded-xl bg-brand/10 text-info-ink">
          <ClipboardList className="size-4" />
        </span>
        <div className="min-w-0 flex-1">
          <h3 className="text-sm font-semibold">Campos da fatura e da nota</h3>
          <p className="text-xs text-muted-foreground">
            Informações que {nomeCliente} pede na fatura ou no corpo da nota
            fiscal, como “Nº de autorização”. Saem como “Rótulo: valor”. O
            campo digitado é preenchido na revisão ou na fatura, antes da NFS-e.
          </p>
        </div>
        <Button
          type="button"
          size="sm"
          variant="outline"
          onClick={() => setLista((l) => [...l, { ...NOVO }])}
          disabled={lista.length >= 15}
        >
          <Plus /> Adicionar campo
        </Button>
      </div>

      {cfg.isPending ? (
        <p className="text-sm text-muted-foreground">Carregando…</p>
      ) : lista.length === 0 ? (
        <p className="rounded-xl bg-muted/30 px-3 py-3 text-sm text-muted-foreground">
          Nenhum campo: a fatura e a nota saem como hoje.
        </p>
      ) : (
        <ul className="space-y-2">
          {lista.map((c, i) => (
            <li
              key={c.id ?? `novo-${i}`}
              className="grid gap-2 rounded-xl bg-muted/30 p-2.5 md:grid-cols-[minmax(0,1.3fr)_minmax(0,1.3fr)_minmax(0,1fr)_auto_auto]"
            >
              <Input
                aria-label="Rótulo do campo"
                placeholder="Rótulo, ex.: Nº de autorização"
                value={c.rotulo}
                maxLength={60}
                onChange={(e) => mudar(i, { rotulo: e.target.value })}
              />
              <div className="flex gap-2">
                <NativeSelect
                  aria-label="De onde vem o valor"
                  value={c.fonte}
                  onChange={(e) => {
                    const fonte = e.target.value as FonteCampoNota;
                    mudar(i, {
                      fonte,
                      campo_id: fonte === "campo_caso" ? c.campo_id : null,
                      obrigatorio: fonte === "livre" ? c.obrigatorio : false,
                    });
                  }}
                >
                  {fontes
                    .filter(([f]) => usaContrato || f !== "contrato_numero" || c.fonte === f)
                    .map(([f, l]) => (
                      <option key={f} value={f}>
                        {l}
                      </option>
                    ))}
                </NativeSelect>
                {c.fonte === "campo_caso" && (
                  <NativeSelect
                    aria-label="Campo adicional do caso"
                    value={c.campo_id ?? ""}
                    onChange={(e) =>
                      mudar(i, {
                        campo_id: e.target.value ? Number(e.target.value) : null,
                      })
                    }
                  >
                    <option value="">— escolha —</option>
                    {camposCaso.map((cp) => (
                      <option key={cp.id} value={cp.id}>
                        {cp.nome}
                      </option>
                    ))}
                  </NativeSelect>
                )}
              </div>
              <NativeSelect
                aria-label="Onde o campo sai"
                value={c.saida}
                onChange={(e) =>
                  mudar(i, { saida: e.target.value as SaidaCampoNota })
                }
              >
                {saidas.map(([s, l]) => (
                  <option key={s} value={s}>
                    {l}
                  </option>
                ))}
              </NativeSelect>
              <label
                className="flex items-center gap-1.5 px-1 text-xs whitespace-nowrap"
                title={
                  c.fonte === "livre"
                    ? "Sem preencher, a revisão não é aprovada e a NFS-e não é emitida"
                    : "Só o campo digitado pode ser obrigatório"
                }
              >
                <Checkbox
                  checked={c.obrigatorio}
                  disabled={c.fonte !== "livre"}
                  onCheckedChange={(v) => mudar(i, { obrigatorio: !!v })}
                  aria-label="Obrigatório"
                />
                Obrigatório
              </label>
              <div className="flex items-center justify-end gap-0.5">
                <Button
                  type="button"
                  variant="ghost"
                  size="icon-sm"
                  aria-label="Subir"
                  onClick={() => mover(i, -1)}
                  disabled={i === 0}
                >
                  <ArrowUp />
                </Button>
                <Button
                  type="button"
                  variant="ghost"
                  size="icon-sm"
                  aria-label="Descer"
                  onClick={() => mover(i, 1)}
                  disabled={i === lista.length - 1}
                >
                  <ArrowDown />
                </Button>
                <Button
                  type="button"
                  variant="ghost"
                  size="icon-sm"
                  aria-label={`Remover ${c.rotulo || "campo"}`}
                  onClick={() => setLista((l) => l.filter((_, k) => k !== i))}
                >
                  <Trash2 />
                </Button>
              </div>
            </li>
          ))}
        </ul>
      )}

      {lista.some((c) => c.saida !== "nh" && c.rotulo.trim()) && (
        <div className="mt-3 rounded-xl bg-muted/40 px-3 py-2 text-xs">
          <p className="mb-1 text-muted-foreground">
            No fim do texto da nota fiscal (na Prefeitura de São Paulo, sem
            acento; texto longo demais é cortado na descrição dos itens, nunca
            nos campos):
          </p>
          <pre className="font-mono whitespace-pre-wrap">
            {lista
              .filter((c) => c.saida !== "nh" && c.rotulo.trim())
              .map((c) => `${c.rotulo.trim()}: [${c.fonte === "livre" ? "digitado" : (cfg.data?.fontes[c.fonte] ?? "")}]`)
              .join("\n")}
          </pre>
        </div>
      )}

      <div className="mt-3 flex items-center justify-end gap-2">
        {mudou && (
          <span className="text-xs text-warning-ink">Alteração não salva</span>
        )}
        <Button
          type="button"
          onClick={() => salvar.mutate()}
          disabled={!mudou || salvar.isPending}
        >
          {salvar.isPending && <Loader2 className="animate-spin" />} Salvar
          campos da fatura
        </Button>
      </div>
    </section>
  );
}

/** Revisão e fatura: preencher os campos digitados e ver os automáticos. Sem campos no cliente, não aparece. */
export function CamposDaFatura({
  alvo,
  id,
  podeEditar,
  onSalvo,
}: {
  alvo: "revisao" | "fatura";
  id: number;
  podeEditar: boolean;
  onSalvo?: () => void;
}) {
  const qc = useQueryClient();
  const url = `/faturamento/${alvo === "revisao" ? "revisoes" : "faturas"}/${id}/campos-nota`;
  const chave = ["fat", "campos-nota", alvo, id];
  const q = useQuery({ queryKey: chave, queryFn: () => api.get<ValoresOut>(url) });
  const [valores, setValores] = useState<Record<string, string>>({});

  /* eslint-disable react-hooks/set-state-in-effect -- carrega os valores salvos */
  useEffect(() => {
    if (!q.data) return;
    setValores(
      Object.fromEntries(
        q.data.campos.filter((c) => c.fonte === "livre").map((c) => [c.id, c.valor]),
      ),
    );
  }, [q.data]);
  /* eslint-enable react-hooks/set-state-in-effect */

  const salvar = useMutation({
    mutationFn: () => api.put<ValoresOut>(url, { valores }),
    onSuccess: (r) => {
      qc.setQueryData(chave, r);
      toast.success("Campos salvos");
      onSalvo?.();
    },
  });

  const d = q.data;
  if (!d || d.campos.length === 0) return null;
  const editavel = d.editavel && podeEditar;
  const livres = d.campos.filter((c) => c.fonte === "livre");
  const mudou = livres.some((c) => (valores[c.id] ?? "") !== c.valor);

  return (
    <section aria-labelledby={`campos-${alvo}`} className="card-surface p-4">
      <h2 id={`campos-${alvo}`} className="mb-1 flex items-center gap-2 font-semibold">
        <ClipboardList className="size-4 text-muted-foreground" /> Campos do
        cliente
      </h2>
      <p className="mb-3 text-xs text-muted-foreground">
        {d.motivo ??
          "Saem como “Rótulo: valor” na fatura e/ou no corpo da nota fiscal, como configurado na ficha do cliente."}
      </p>
      {d.faltando.length > 0 && (
        <p className="mb-3 flex items-start gap-2 rounded-lg bg-warning/10 px-3 py-2 text-xs text-warning-ink">
          <AlertTriangle className="mt-0.5 size-3.5 shrink-0" />
          Obrigatório sem preencher: {d.faltando.join(", ")}.{" "}
          {alvo === "revisao"
            ? "A revisão não é aprovada sem ele."
            : "A NFS-e não é emitida sem ele."}
        </p>
      )}
      <dl className="space-y-2.5">
        {d.campos.map((c) => (
          <div key={c.id} className="grid gap-1">
            <dt className="flex flex-wrap items-center gap-1.5 text-xs font-medium">
              {c.rotulo}
              {c.obrigatorio && <span className="text-danger">*</span>}
              <Pill tom="neutral">{ROTULO_SAIDA[c.saida]}</Pill>
              {c.fonte !== "livre" && <Pill tom="info">automático</Pill>}
            </dt>
            <dd>
              {c.fonte === "livre" ? (
                <Input
                  aria-label={c.rotulo}
                  value={valores[c.id] ?? ""}
                  maxLength={200}
                  disabled={!editavel}
                  onChange={(e) =>
                    setValores((v) => ({ ...v, [c.id]: e.target.value }))
                  }
                />
              ) : (
                <p className="text-sm">
                  {c.valor || (
                    <span className="text-muted-foreground">— vazio, não sai —</span>
                  )}
                </p>
              )}
            </dd>
          </div>
        ))}
      </dl>
      {editavel && livres.length > 0 && (
        <div className="mt-3 flex justify-end">
          <Button
            type="button"
            size="sm"
            onClick={() => salvar.mutate()}
            disabled={!mudou || salvar.isPending}
          >
            {salvar.isPending && <Loader2 className="animate-spin" />} Salvar
            campos
          </Button>
        </div>
      )}
    </section>
  );
}
