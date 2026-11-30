"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowDown, ArrowUp, Briefcase, ChevronLeft, ChevronRight, ListOrdered, Pause, Pencil, Play, Plus, Square, Trash2, UserPlus } from "lucide-react";
import { useParams, useRouter } from "next/navigation";
import { useState } from "react";
import { toast } from "sonner";

import { ConfirmDialog } from "@/components/mayacorp/confirm-dialog";
import { TableCard } from "@/components/mayacorp/data-table";
import { EmptyState } from "@/components/mayacorp/empty-state";
import { FormDialog } from "@/components/mayacorp/form-dialog";
import { PageHeader } from "@/components/mayacorp/page-header";
import { SemAcesso } from "@/components/mayacorp/sem-acesso";
import { Pill, StatusBadge } from "@/components/mayacorp/status-badge";
import { Estrelas } from "@/components/rh_ponto/comum";
import { CandidatoNovoDialog, CandidaturaDialog, TOM_CANDIDATURA, useOpcoesRecrutamento, VagaDialog, vagaForm } from "@/components/rh_ponto/recrutamento";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { data as fmtData, moeda } from "@/lib/format";
import { type CandidaturaResumo, type FunilOut, TOM_VAGA } from "@/lib/rh_ponto";

function Cartao({ k, onAbrir, onMover, anterior, proxima }: { k: CandidaturaResumo; onAbrir: () => void; onMover?: (etapa: number) => void; anterior?: number; proxima?: number }) {
  return (
    <div className="rounded-xl border bg-card p-2.5 text-sm shadow-xs">
      <button type="button" className="w-full text-left" onClick={onAbrir}>
        <p className="truncate font-medium">{k.nome}</p>
        <p className="truncate text-[11px] text-muted-foreground">{[k.cidade, k.oab && `OAB ${k.oab}`].filter(Boolean).join(" · ") || k.email}</p>
        <p className="mt-1 text-xs">
          <Estrelas valor={k.avaliacao_interna} />
        </p>
      </button>
      {onMover && (
        <div className="mt-1.5 flex justify-between">
          <Button variant="ghost" size="icon-sm" aria-label={`Voltar ${k.nome}`} disabled={!anterior} onClick={() => anterior && onMover(anterior)}>
            <ChevronLeft />
          </Button>
          <Button variant="ghost" size="icon-sm" aria-label={`Avançar ${k.nome}`} disabled={!proxima} onClick={() => proxima && onMover(proxima)}>
            <ChevronRight />
          </Button>
        </div>
      )}
    </div>
  );
}

export default function FunilPage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const qc = useQueryClient();
  const { pode } = useAuth();
  const op = useOpcoesRecrutamento();
  const podeEditar = pode("rh_recrutamento.editar");
  const q = useQuery({ queryKey: ["rh-recrut", "funil", id], queryFn: () => api.get<FunilOut>(`/rh/recrutamento/vagas/${id}/funil`), enabled: pode("rh_recrutamento.ver") });
  const [aberta, setAberta] = useState<number | null>(null);
  const [editar, setEditar] = useState(false);
  const [novo, setNovo] = useState(false);
  const [etapas, setEtapas] = useState<{ id?: number; nome: string }[] | null>(null);
  const [acao, setAcao] = useState<"abrir" | "pausar" | "encerrar" | "excluir" | null>(null);
  const inval = () => qc.invalidateQueries({ queryKey: ["rh-recrut"] });
  const mover = useMutation({
    mutationFn: ({ k, etapa }: { k: number; etapa: number }) => api.post(`/rh/recrutamento/candidaturas/${k}/mover`, { etapa_id: etapa, avisar_candidato: true }),
    onSuccess: () => {
      toast.success("Candidato movido (avisado por e-mail)");
      inval();
    },
  });
  const status = useMutation({
    mutationFn: () => (acao === "excluir" ? api.del(`/rh/recrutamento/vagas/${id}`) : api.post(`/rh/recrutamento/vagas/${id}/${acao}`)),
    onSuccess: () => {
      toast.success(acao === "excluir" ? "Vaga excluída" : "Vaga atualizada");
      setAcao(null);
      inval();
      if (acao === "excluir") router.push("/rh/recrutamento");
    },
  });
  const salvarEtapas = useMutation({
    mutationFn: () => api.put(`/rh/recrutamento/vagas/${id}/etapas`, etapas),
    onSuccess: () => {
      toast.success("Etapas salvas");
      setEtapas(null);
      inval();
    },
  });
  if (!pode("rh_recrutamento.ver")) return <SemAcesso />;
  const d = q.data;
  const v = d?.vaga;
  const ids = d?.colunas.map((c) => c.etapa.id) ?? [];
  return (
    <div>
      <PageHeader
        titulo={v?.titulo ?? "Vaga"}
        descricao={
          v ? (
            <span className="flex flex-wrap items-center gap-2">
              <StatusBadge label={op.data?.status_vaga[v.status] ?? v.status} tom={TOM_VAGA[v.status]} />
              {[v.cargo, op.data?.modalidades[v.modalidade], op.data?.tipos_contrato[v.tipo_contrato], v.cidade].filter(Boolean).join(" · ")}
              {v.salario_min != null && ` · ${moeda(v.salario_min)}${v.salario_max != null ? ` a ${moeda(v.salario_max)}` : ""}`}
              {v.aberta_em && ` · aberta em ${fmtData(v.aberta_em)} (${v.dias_aberta} dias)`}
            </span>
          ) : undefined
        }
        icone={Briefcase}
        migalhas={[{ label: "RH", href: "/rh" }, { label: "Recrutamento", href: "/rh/recrutamento" }, { label: v?.titulo ?? "Vaga" }]}
        acoes={
          podeEditar &&
          v && (
            <>
              <Button variant="outline" onClick={() => setEditar(true)}>
                <Pencil /> Editar
              </Button>
              <Button variant="outline" onClick={() => setEtapas(v.etapas.map((e) => ({ id: e.id, nome: e.nome })))}>
                <ListOrdered /> Etapas
              </Button>
              {v.status !== "aberta" && (
                <Button variant="outline" onClick={() => setAcao("abrir")}>
                  <Play /> Abrir
                </Button>
              )}
              {v.status === "aberta" && (
                <Button variant="outline" onClick={() => setAcao("pausar")}>
                  <Pause /> Pausar
                </Button>
              )}
              {v.status !== "encerrada" && (
                <Button variant="outline" onClick={() => setAcao("encerrar")}>
                  <Square /> Encerrar
                </Button>
              )}
              {v.total_candidaturas === 0 && (
                <Button variant="outline" onClick={() => setAcao("excluir")}>
                  <Trash2 /> Excluir
                </Button>
              )}
              <Button onClick={() => setNovo(true)}>
                <UserPlus /> Candidato
              </Button>
            </>
          )
        }
      />
      {!d ? (
        <p className="text-sm text-muted-foreground">Carregando…</p>
      ) : d.colunas.every((c) => c.candidaturas.length === 0) && d.fora.length === 0 ? (
        <TableCard>
          <EmptyState icone={UserPlus} titulo="Nenhum candidato ainda" descricao={v?.status === "aberta" ? "Divulgue o link do portal de vagas ou cadastre um candidato." : "Abra a vaga para recebê-los pelo portal."} />
        </TableCard>
      ) : (
        <div className="flex gap-3 overflow-x-auto pb-2">
          {d.colunas.map((c, i) => (
            <div key={c.etapa.id} className="w-60 shrink-0 rounded-2xl bg-muted/40 p-2">
              <p className="mb-2 flex items-center justify-between px-1 text-xs font-semibold">
                {c.etapa.nome} <Pill>{c.candidaturas.length}</Pill>
              </p>
              <div className="flex flex-col gap-2">
                {c.candidaturas.map((k) => (
                  <Cartao
                    key={k.id}
                    k={k}
                    onAbrir={() => setAberta(k.id)}
                    onMover={podeEditar ? (etapa) => mover.mutate({ k: k.id, etapa }) : undefined}
                    anterior={ids[i - 1]}
                    proxima={ids[i + 1]}
                  />
                ))}
              </div>
            </div>
          ))}
          {d.fora.length > 0 && (
            <div className="w-60 shrink-0 rounded-2xl border border-dashed p-2">
              <p className="mb-2 px-1 text-xs font-semibold">Fora do processo</p>
              <div className="flex flex-col gap-2">
                {d.fora.map((k) => (
                  <button key={k.id} type="button" className="rounded-xl border bg-card p-2.5 text-left text-sm" onClick={() => setAberta(k.id)}>
                    <p className="truncate font-medium">{k.nome}</p>
                    <StatusBadge label={k.status_rotulo} tom={TOM_CANDIDATURA[k.status]} />
                  </button>
                ))}
              </div>
            </div>
          )}
        </div>
      )}
      {v && (v.descricao || v.requisitos) && (
        <TableCard className="mt-4 p-4 text-sm">
          {v.descricao && <p className="whitespace-pre-wrap">{v.descricao}</p>}
          {v.requisitos && (
            <>
              <p className="mt-3 text-xs font-medium text-muted-foreground">Requisitos</p>
              <p className="whitespace-pre-wrap">{v.requisitos}</p>
            </>
          )}
        </TableCard>
      )}
      <CandidaturaDialog id={aberta} onOpenChange={(o) => !o && setAberta(null)} podeEditar={podeEditar} />
      <VagaDialog vaga={editar && v ? vagaForm(v) : null} onClose={() => setEditar(false)} />
      {v && <CandidatoNovoDialog aberto={novo} vagaId={v.id} onOpenChange={setNovo} />}
      <FormDialog
        open={!!etapas}
        onOpenChange={(o) => !o && setEtapas(null)}
        titulo="Etapas do funil"
        descricao="Na ordem. Etapa com candidato não pode ser removida (mova-os antes). A última etapa é a de contratação."
        onSubmit={(e) => {
          e.preventDefault();
          salvarEtapas.mutate();
        }}
        salvando={salvarEtapas.isPending}
      >
        {etapas && (
          <div className="flex flex-col gap-2">
            {etapas.map((e, i) => (
              <div key={e.id ?? `n${i}`} className="flex items-center gap-1">
                <Input aria-label={`Etapa ${i + 1}`} value={e.nome} maxLength={60} required onChange={(ev) => setEtapas(etapas.map((x, j) => (j === i ? { ...x, nome: ev.target.value } : x)))} />
                <Button type="button" variant="ghost" size="icon-sm" aria-label="Subir" disabled={i === 0} onClick={() => setEtapas(etapas.map((x, j) => (j === i - 1 ? etapas[i] : j === i ? etapas[i - 1] : x)))}>
                  <ArrowUp />
                </Button>
                <Button
                  type="button"
                  variant="ghost"
                  size="icon-sm"
                  aria-label="Descer"
                  disabled={i === etapas.length - 1}
                  onClick={() => setEtapas(etapas.map((x, j) => (j === i + 1 ? etapas[i] : j === i ? etapas[i + 1] : x)))}
                >
                  <ArrowDown />
                </Button>
                <Button type="button" variant="ghost" size="icon-sm" aria-label="Remover" disabled={etapas.length === 1} onClick={() => setEtapas(etapas.filter((_, j) => j !== i))}>
                  <Trash2 />
                </Button>
              </div>
            ))}
            <Button type="button" variant="outline" size="sm" className="self-start" onClick={() => setEtapas([...etapas, { nome: "" }])}>
              <Plus /> Etapa
            </Button>
          </div>
        )}
      </FormDialog>
      <ConfirmDialog
        open={!!acao}
        onOpenChange={(o) => !o && setAcao(null)}
        titulo={{ abrir: "Abrir a vaga?", pausar: "Pausar a vaga?", encerrar: "Encerrar a vaga?", excluir: "Excluir a vaga?" }[acao ?? "abrir"]}
        descricao={
          {
            abrir: "Ela aparece no portal de vagas (se publicada) e passa a receber candidaturas.",
            pausar: "Sai do portal; os candidatos continuam no funil.",
            encerrar: "Sai do portal e conta no tempo médio de preenchimento.",
            excluir: "A vaga ainda não tem candidatos e será apagada.",
          }[acao ?? "abrir"]
        }
        confirmar="Confirmar"
        destrutivo={acao === "excluir" || acao === "encerrar"}
        carregando={status.isPending}
        onConfirm={() => status.mutate()}
      />
    </div>
  );
}
