"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CalendarPlus, Check, FileDown, Loader2, Trash2, UserPlus, X } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { toast } from "sonner";

import { ConfirmDialog } from "@/components/mayacorp/confirm-dialog";
import { Field, NativeSelect } from "@/components/mayacorp/form";
import { FormDialog } from "@/components/mayacorp/form-dialog";
import { StatusBadge } from "@/components/mayacorp/status-badge";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { api, baixar } from "@/lib/api";
import { dataHora } from "@/lib/format";
import type { CandidaturaOut, OpcoesRecrutamento, StatusCandidatura, VagaOut } from "@/lib/rh_ponto";

import { Estrelas, usePessoas } from "./comum";

export const TOM_CANDIDATURA: Record<StatusCandidatura, "info" | "success" | "danger" | "neutral"> = {
  em_processo: "info",
  aprovado: "success",
  reprovado: "danger",
  desistiu: "neutral",
};

export function useOpcoesRecrutamento() {
  return useQuery({ queryKey: ["rh-recrut", "opcoes"], queryFn: () => api.get<OpcoesRecrutamento>("/rh/recrutamento/opcoes"), staleTime: Infinity });
}

const inval = (qc: ReturnType<typeof useQueryClient>) => qc.invalidateQueries({ queryKey: ["rh-recrut"] });

type VagaForm = {
  id: number;
  titulo: string;
  cargo_id: string;
  departamento: string;
  descricao: string;
  requisitos: string;
  tipo_contrato: string;
  modalidade: string;
  cidade: string;
  salario_min: string;
  salario_max: string;
  exibir_salario: boolean;
  quantidade: number;
  gestor_id: string;
  publica: boolean;
};

export function vagaForm(v?: VagaOut | null): VagaForm {
  return {
    id: v?.id ?? 0,
    titulo: v?.titulo ?? "",
    cargo_id: v?.cargo_id ? String(v.cargo_id) : "",
    departamento: v?.departamento ?? "",
    descricao: v?.descricao ?? "",
    requisitos: v?.requisitos ?? "",
    tipo_contrato: v?.tipo_contrato ?? "clt",
    modalidade: v?.modalidade ?? "hibrido",
    cidade: v?.cidade ?? "",
    salario_min: v?.salario_min != null ? String(v.salario_min) : "",
    salario_max: v?.salario_max != null ? String(v.salario_max) : "",
    exibir_salario: v?.exibir_salario ?? false,
    quantidade: v?.quantidade ?? 1,
    gestor_id: v?.gestor_id ? String(v.gestor_id) : "",
    publica: v?.publica ?? true,
  };
}

export function VagaDialog({ vaga, onClose }: { vaga: VagaForm | null; onClose: () => void }) {
  const qc = useQueryClient();
  const op = useOpcoesRecrutamento();
  const pessoas = usePessoas();
  const cargos = useQuery({ queryKey: ["cargos"], queryFn: () => api.get<{ id: number; nome: string }[]>("/config/cargos"), enabled: !!vaga });
  const [f, setF] = useState<VagaForm | null>(null);
  if (vaga && (!f || f.id !== vaga.id)) setF(vaga);
  const salvar = useMutation({
    mutationFn: () => {
      const corpo = {
        ...f!,
        cargo_id: f!.cargo_id ? Number(f!.cargo_id) : null,
        gestor_id: f!.gestor_id ? Number(f!.gestor_id) : null,
        salario_min: f!.salario_min ? Number(f!.salario_min) : null,
        salario_max: f!.salario_max ? Number(f!.salario_max) : null,
      };
      return f!.id ? api.put<VagaOut>(`/rh/recrutamento/vagas/${f!.id}`, corpo) : api.post<VagaOut>("/rh/recrutamento/vagas", corpo);
    },
    onSuccess: () => {
      toast.success("Vaga salva");
      inval(qc);
      setF(null);
      onClose();
    },
  });
  const fechar = () => {
    setF(null);
    onClose();
  };
  return (
    <FormDialog
      open={!!vaga}
      onOpenChange={(o) => !o && fechar()}
      titulo={vaga?.id ? "Editar vaga" : "Nova vaga"}
      descricao="A vaga nasce como rascunho com as etapas padrão do funil. Abra quando quiser receber candidatos."
      onSubmit={(e) => {
        e.preventDefault();
        salvar.mutate();
      }}
      salvando={salvar.isPending}
      largura="lg"
    >
      {f && (
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Título" obrigatorio className="sm:col-span-2">
            <Input value={f.titulo} maxLength={160} onChange={(e) => setF({ ...f, titulo: e.target.value })} required />
          </Field>
          <Field label="Categoria do profissional">
            <NativeSelect value={f.cargo_id} onChange={(e) => setF({ ...f, cargo_id: e.target.value })}>
              <option value="">—</option>
              {cargos.data?.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.nome}
                </option>
              ))}
            </NativeSelect>
          </Field>
          <Field label="Área / departamento">
            <Input value={f.departamento} maxLength={120} onChange={(e) => setF({ ...f, departamento: e.target.value })} />
          </Field>
          <Field label="Contrato">
            <NativeSelect value={f.tipo_contrato} onChange={(e) => setF({ ...f, tipo_contrato: e.target.value })}>
              {Object.entries(op.data?.tipos_contrato ?? {}).map(([v, r]) => (
                <option key={v} value={v}>
                  {r}
                </option>
              ))}
            </NativeSelect>
          </Field>
          <Field label="Modalidade">
            <NativeSelect value={f.modalidade} onChange={(e) => setF({ ...f, modalidade: e.target.value })}>
              {Object.entries(op.data?.modalidades ?? {}).map(([v, r]) => (
                <option key={v} value={v}>
                  {r}
                </option>
              ))}
            </NativeSelect>
          </Field>
          <Field label="Cidade">
            <Input value={f.cidade} maxLength={100} onChange={(e) => setF({ ...f, cidade: e.target.value })} />
          </Field>
          <Field label="Quantidade de vagas">
            <Input type="number" min={1} value={f.quantidade} onChange={(e) => setF({ ...f, quantidade: Number(e.target.value) || 1 })} />
          </Field>
          <Field label="Salário mínimo (R$)">
            <Input type="number" min={0} step="0.01" value={f.salario_min} onChange={(e) => setF({ ...f, salario_min: e.target.value })} />
          </Field>
          <Field label="Salário máximo (R$)">
            <Input type="number" min={0} step="0.01" value={f.salario_max} onChange={(e) => setF({ ...f, salario_max: e.target.value })} />
          </Field>
          <Field label="Gestor da vaga" dica="Recebe aviso de candidatura nova pelo portal.">
            <NativeSelect value={f.gestor_id} onChange={(e) => setF({ ...f, gestor_id: e.target.value })}>
              <option value="">—</option>
              {pessoas.data?.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.nome}
                </option>
              ))}
            </NativeSelect>
          </Field>
          <div className="flex flex-col justify-end gap-2 text-sm">
            <label className="flex items-center gap-2">
              <input type="checkbox" checked={f.publica} onChange={(e) => setF({ ...f, publica: e.target.checked })} /> Publicar no portal de vagas
            </label>
            <label className="flex items-center gap-2">
              <input type="checkbox" checked={f.exibir_salario} onChange={(e) => setF({ ...f, exibir_salario: e.target.checked })} /> Mostrar o salário no portal
            </label>
          </div>
          <Field label="Descrição" className="sm:col-span-2">
            <Textarea rows={4} value={f.descricao} onChange={(e) => setF({ ...f, descricao: e.target.value })} />
          </Field>
          <Field label="Requisitos" className="sm:col-span-2">
            <Textarea rows={3} value={f.requisitos} onChange={(e) => setF({ ...f, requisitos: e.target.value })} />
          </Field>
        </div>
      )}
    </FormDialog>
  );
}

/** Cadastro de candidato pelo RH (indicação, LinkedIn), com currículo e vaga opcional. */
export function CandidatoNovoDialog({ aberto, vagaId, onOpenChange }: { aberto: boolean; vagaId?: number; onOpenChange: (o: boolean) => void }) {
  const qc = useQueryClient();
  const op = useOpcoesRecrutamento();
  const vagas = useQuery({ queryKey: ["rh-recrut", "vagas", ""], queryFn: () => api.get<VagaOut[]>("/rh/recrutamento/vagas"), enabled: aberto && !vagaId });
  const vazio = { nome: "", email: "", telefone: "", cidade: "", linkedin: "", oab: "", origem: "indicacao", observacoes: "", vaga_id: "" };
  const [f, setF] = useState(vazio);
  const [cv, setCv] = useState<File | null>(null);
  const salvar = useMutation({
    mutationFn: () => {
      const fd = new FormData();
      Object.entries(f).forEach(([k, v]) => k !== "vaga_id" && fd.append(k, v));
      const vid = vagaId ?? (f.vaga_id ? Number(f.vaga_id) : null);
      if (vid) fd.append("vaga_id", String(vid));
      if (cv) fd.append("curriculo", cv);
      return api.post("/rh/recrutamento/candidatos", fd);
    },
    onSuccess: () => {
      toast.success("Candidato cadastrado");
      inval(qc);
      setF(vazio);
      setCv(null);
      onOpenChange(false);
    },
  });
  return (
    <FormDialog
      open={aberto}
      onOpenChange={onOpenChange}
      titulo="Novo candidato"
      onSubmit={(e) => {
        e.preventDefault();
        salvar.mutate();
      }}
      salvando={salvar.isPending}
      largura="lg"
    >
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Nome" obrigatorio>
          <Input value={f.nome} maxLength={160} onChange={(e) => setF({ ...f, nome: e.target.value })} required />
        </Field>
        <Field label="E-mail" obrigatorio>
          <Input type="email" value={f.email} onChange={(e) => setF({ ...f, email: e.target.value })} required />
        </Field>
        <Field label="Telefone">
          <Input value={f.telefone} onChange={(e) => setF({ ...f, telefone: e.target.value })} />
        </Field>
        <Field label="Cidade">
          <Input value={f.cidade} onChange={(e) => setF({ ...f, cidade: e.target.value })} />
        </Field>
        <Field label="OAB">
          <Input value={f.oab} onChange={(e) => setF({ ...f, oab: e.target.value })} />
        </Field>
        <Field label="LinkedIn">
          <Input value={f.linkedin} onChange={(e) => setF({ ...f, linkedin: e.target.value })} />
        </Field>
        <Field label="Origem">
          <NativeSelect value={f.origem} onChange={(e) => setF({ ...f, origem: e.target.value })}>
            {Object.entries(op.data?.origens ?? {}).map(([v, r]) => (
              <option key={v} value={v}>
                {r}
              </option>
            ))}
          </NativeSelect>
        </Field>
        {!vagaId && (
          <Field label="Colocar na vaga">
            <NativeSelect value={f.vaga_id} onChange={(e) => setF({ ...f, vaga_id: e.target.value })}>
              <option value="">Só no banco de talentos</option>
              {vagas.data
                ?.filter((v) => v.status !== "encerrada")
                .map((v) => (
                  <option key={v.id} value={v.id}>
                    {v.titulo}
                  </option>
                ))}
            </NativeSelect>
          </Field>
        )}
        <Field label="Currículo (PDF ou Word, até 5 MB)" className="sm:col-span-2">
          <Input type="file" accept=".pdf,.doc,.docx" onChange={(e) => setCv(e.target.files?.[0] ?? null)} />
        </Field>
        <Field label="Observações" className="sm:col-span-2">
          <Textarea rows={2} value={f.observacoes} onChange={(e) => setF({ ...f, observacoes: e.target.value })} />
        </Field>
      </div>
    </FormDialog>
  );
}

/** Ficha da candidatura: dados, currículo, etapa, avaliação interna, entrevistas, histórico e contratação. */
export function CandidaturaDialog({ id, onOpenChange, podeEditar }: { id: number | null; onOpenChange: (o: boolean) => void; podeEditar: boolean }) {
  const qc = useQueryClient();
  const pessoas = usePessoas();
  const q = useQuery({ queryKey: ["rh-recrut", "candidatura", id], queryFn: () => api.get<CandidaturaOut>(`/rh/recrutamento/candidaturas/${id}`), enabled: !!id });
  const k = q.data;
  const [aval, setAval] = useState<{ id: number; avaliacao_interna: number; observacoes: string; responsavel_id: string } | null>(null);
  if (k && aval?.id !== k.id)
    setAval({ id: k.id, avaliacao_interna: k.avaliacao_interna ?? 0, observacoes: k.observacoes ?? "", responsavel_id: k.responsavel_id ? String(k.responsavel_id) : "" });
  const [ent, setEnt] = useState<{ data_hora: string; tipo: string; entrevistador_id: string; local_ou_link: string } | null>(null);
  const [fb, setFb] = useState<{ id: number; feedback: string; nota: number } | null>(null);
  const [situacao, setSituacao] = useState<{ status: "reprovado" | "desistiu" | "em_processo"; motivo: string } | null>(null);
  const [contratar, setContratar] = useState(false);
  const [contratado, setContratado] = useState<Record<string, string | number | null> | null>(null);
  const atualizar = (r: CandidaturaOut) => {
    qc.setQueryData(["rh-recrut", "candidatura", id], r);
    inval(qc);
  };
  const salvarAval = useMutation({
    mutationFn: () =>
      api.patch<CandidaturaOut>(`/rh/recrutamento/candidaturas/${id}`, {
        avaliacao_interna: aval!.avaliacao_interna || null,
        observacoes: aval!.observacoes,
        responsavel_id: aval!.responsavel_id ? Number(aval!.responsavel_id) : null,
      }),
    onSuccess: (r) => {
      toast.success("Avaliação salva");
      atualizar(r);
    },
  });
  const mover = useMutation({
    mutationFn: (etapa_id: number) => api.post<CandidaturaOut>(`/rh/recrutamento/candidaturas/${id}/mover`, { etapa_id, avisar_candidato: true }),
    onSuccess: (r) => {
      toast.success(`Movido para “${r.etapa}” (candidato avisado por e-mail)`);
      atualizar(r);
    },
  });
  const marcar = useMutation({
    mutationFn: () =>
      api.post<CandidaturaOut>(`/rh/recrutamento/candidaturas/${id}/entrevistas`, {
        ...ent,
        data_hora: `${ent!.data_hora}:00-03:00`,
        entrevistador_id: ent!.entrevistador_id ? Number(ent!.entrevistador_id) : null,
      }),
    onSuccess: (r) => {
      toast.success("Entrevista marcada e candidato avisado");
      setEnt(null);
      atualizar(r);
    },
  });
  const registrar = useMutation({
    mutationFn: () => api.put<CandidaturaOut>(`/rh/recrutamento/entrevistas/${fb!.id}`, { feedback: fb!.feedback, nota: fb!.nota || null, realizada: true }),
    onSuccess: (r) => {
      toast.success("Feedback da entrevista salvo");
      setFb(null);
      atualizar(r);
    },
  });
  const desmarcar = useMutation({
    mutationFn: (eid: number) => api.del<CandidaturaOut>(`/rh/recrutamento/entrevistas/${eid}`),
    onSuccess: atualizar,
  });
  const mudarSituacao = useMutation({
    mutationFn: () => api.post<CandidaturaOut>(`/rh/recrutamento/candidaturas/${id}/situacao`, situacao),
    onSuccess: (r) => {
      toast.success(r.status_rotulo);
      setSituacao(null);
      atualizar(r);
    },
  });
  const contratarM = useMutation({
    mutationFn: () => api.post<CandidaturaOut>(`/rh/recrutamento/candidaturas/${id}/contratar`),
    onSuccess: (r) => {
      toast.success(`${r.nome} contratado(a)`);
      setContratar(false);
      setContratado(r.novo_colaborador ?? null);
      atualizar(r);
    },
  });
  const linkNovo = contratado
    ? `/rh/colaboradores?${new URLSearchParams(Object.fromEntries(Object.entries({ novo: "1", ...contratado }).filter(([, v]) => v != null && v !== "").map(([a, v]) => [a, String(v)])))}`
    : "";
  const emProcesso = k?.status === "em_processo";
  return (
    <Dialog
      open={!!id}
      onOpenChange={(o) => {
        if (!o) setContratado(null);
        onOpenChange(o);
      }}
    >
      <DialogContent className="max-h-[92dvh] gap-0 overflow-hidden p-0 sm:max-w-3xl">
        <DialogHeader className="border-b p-5">
          <DialogTitle className="text-lg">{k?.nome ?? "Candidatura"}</DialogTitle>
          {k && (
            <DialogDescription className="flex flex-wrap items-center gap-2">
              <span>{k.vaga}</span>
              <StatusBadge label={k.status_rotulo} tom={TOM_CANDIDATURA[k.status]} />
              {k.etapa && <span>· etapa {k.etapa}</span>}
            </DialogDescription>
          )}
        </DialogHeader>
        <div className="max-h-[70dvh] overflow-y-auto p-5">
          {!k || !aval ? (
            <div className="grid place-items-center py-10">
              <Loader2 className="size-5 animate-spin text-muted-foreground" />
            </div>
          ) : (
            <div className="flex flex-col gap-5 text-sm">
              {contratado && (
                <div className="rounded-xl border border-success/40 bg-success/10 p-3">
                  <p className="font-medium">Contratação registrada.</p>
                  <p className="text-muted-foreground">Cadastre agora o colaborador (os dados do candidato já vão preenchidos) e inicie o onboarding.</p>
                  <Button size="sm" className="mt-2" render={<Link href={linkNovo} />}>
                    <UserPlus /> Novo colaborador
                  </Button>
                </div>
              )}
              <div className="grid gap-1 sm:grid-cols-2">
                <p>
                  <span className="text-muted-foreground">E-mail:</span> {k.email}
                </p>
                <p>
                  <span className="text-muted-foreground">Telefone:</span> {k.telefone ?? "—"}
                </p>
                <p>
                  <span className="text-muted-foreground">Cidade:</span> {k.cidade ?? "—"}
                </p>
                <p>
                  <span className="text-muted-foreground">OAB:</span> {k.oab ?? "—"}
                </p>
                {k.candidato.linkedin && (
                  <p className="sm:col-span-2">
                    <a className="text-brand underline" href={k.candidato.linkedin} target="_blank" rel="noreferrer">
                      LinkedIn
                    </a>
                  </p>
                )}
                {k.candidato.tem_curriculo && (
                  <div className="sm:col-span-2">
                    <Button
                      variant="outline"
                      size="sm"
                      onClick={() => baixar(`/rh/recrutamento/candidatos/${k.candidato_id}/curriculo`, {}, k.candidato.curriculo_nome ?? "curriculo.pdf").catch(() => toast.error("Não foi possível baixar."))}
                    >
                      <FileDown /> Currículo
                    </Button>
                  </div>
                )}
                {k.candidato.candidaturas.length > 1 && (
                  <p className="text-xs text-muted-foreground sm:col-span-2">
                    Outras candidaturas: {k.candidato.candidaturas.filter((c) => c.id !== k.id).map((c) => `${c.vaga} (${c.status_rotulo})`).join(" · ")}
                  </p>
                )}
              </div>

              {podeEditar && emProcesso && (
                <div>
                  <p className="mb-1.5 text-xs font-medium text-muted-foreground">Mover para a etapa</p>
                  <div className="flex flex-wrap gap-1.5">
                    {k.etapas.map((e) => (
                      <Button key={e.id} size="sm" variant={e.id === k.etapa_id ? "default" : "outline"} disabled={e.id === k.etapa_id || mover.isPending} onClick={() => mover.mutate(e.id)}>
                        {e.nome}
                      </Button>
                    ))}
                  </div>
                </div>
              )}

              <div className="grid gap-3 rounded-xl border p-3 sm:grid-cols-2">
                <Field label="Avaliação interna">
                  <div className="flex gap-1">
                    {[1, 2, 3, 4, 5].map((n) => (
                      <button
                        key={n}
                        type="button"
                        disabled={!podeEditar}
                        aria-label={`${n} estrela(s)`}
                        className={`text-xl ${n <= aval.avaliacao_interna ? "text-amber-500" : "text-muted-foreground/30"}`}
                        onClick={() => setAval({ ...aval, avaliacao_interna: n === aval.avaliacao_interna ? 0 : n })}
                      >
                        ★
                      </button>
                    ))}
                  </div>
                </Field>
                <Field label="Responsável">
                  <NativeSelect value={aval.responsavel_id} disabled={!podeEditar} onChange={(e) => setAval({ ...aval, responsavel_id: e.target.value })}>
                    <option value="">—</option>
                    {pessoas.data?.map((p) => (
                      <option key={p.id} value={p.id}>
                        {p.nome}
                      </option>
                    ))}
                  </NativeSelect>
                </Field>
                <Field label="Observações" className="sm:col-span-2">
                  <Textarea rows={2} value={aval.observacoes} disabled={!podeEditar} onChange={(e) => setAval({ ...aval, observacoes: e.target.value })} />
                </Field>
                {podeEditar && (
                  <div className="sm:col-span-2">
                    <Button size="sm" variant="outline" disabled={salvarAval.isPending} onClick={() => salvarAval.mutate()}>
                      Salvar avaliação
                    </Button>
                  </div>
                )}
              </div>

              <div>
                <div className="mb-1.5 flex items-center justify-between">
                  <p className="text-xs font-medium text-muted-foreground">Entrevistas</p>
                  {podeEditar && emProcesso && (
                    <Button size="sm" variant="outline" onClick={() => setEnt({ data_hora: "", tipo: "rh", entrevistador_id: "", local_ou_link: "" })}>
                      <CalendarPlus /> Marcar entrevista
                    </Button>
                  )}
                </div>
                {k.entrevistas.length === 0 ? (
                  <p className="text-muted-foreground">Nenhuma entrevista.</p>
                ) : (
                  <div className="divide-y rounded-xl border">
                    {k.entrevistas.map((e) => (
                      <div key={e.id} className="flex flex-col gap-1 px-3 py-2 sm:flex-row sm:items-center sm:justify-between">
                        <div>
                          <p>
                            <strong>{dataHora(e.data_hora)}</strong> · {e.tipo_rotulo} {e.entrevistador && `· ${e.entrevistador}`} {e.local_ou_link && `· ${e.local_ou_link}`}
                          </p>
                          {e.realizada && (
                            <p className="text-xs text-muted-foreground">
                              <Estrelas valor={e.nota} /> {e.feedback}
                            </p>
                          )}
                        </div>
                        {podeEditar && (
                          <div className="flex gap-1">
                            <Button size="sm" variant="ghost" onClick={() => setFb({ id: e.id, feedback: e.feedback ?? "", nota: e.nota ?? 0 })}>
                              {e.realizada ? "Editar feedback" : "Registrar feedback"}
                            </Button>
                            {!e.realizada && (
                              <Button size="icon-sm" variant="ghost" aria-label="Desmarcar entrevista" onClick={() => desmarcar.mutate(e.id)}>
                                <Trash2 />
                              </Button>
                            )}
                          </div>
                        )}
                      </div>
                    ))}
                  </div>
                )}
              </div>

              <div>
                <p className="mb-1.5 text-xs font-medium text-muted-foreground">Histórico</p>
                <ol className="flex flex-col gap-1 border-l pl-3">
                  {k.historico.map((h) => (
                    <li key={h.id} className="text-xs">
                      <span className="text-muted-foreground">{dataHora(h.quando)} · {h.quem}:</span>{" "}
                      {h.para_etapa && (
                        <>
                          {h.de_etapa ? `${h.de_etapa} → ` : ""}
                          <strong>{h.para_etapa}</strong>{" "}
                        </>
                      )}
                      {h.comentario}
                    </li>
                  ))}
                </ol>
              </div>
            </div>
          )}
        </div>
        <DialogFooter className="m-0 items-center rounded-none p-4">
          {k && podeEditar && (
            <div className="mr-auto flex flex-wrap gap-2">
              {emProcesso ? (
                <>
                  <Button variant="outline" size="sm" onClick={() => setSituacao({ status: "reprovado", motivo: "" })}>
                    <X /> Reprovar
                  </Button>
                  <Button variant="outline" size="sm" onClick={() => setSituacao({ status: "desistiu", motivo: "" })}>
                    Desistiu
                  </Button>
                  <Button size="sm" onClick={() => setContratar(true)}>
                    <Check /> Contratar
                  </Button>
                </>
              ) : (
                k.status !== "aprovado" && (
                  <Button variant="outline" size="sm" onClick={() => setSituacao({ status: "em_processo", motivo: "" })}>
                    Reabrir candidatura
                  </Button>
                )
              )}
            </div>
          )}
          <Button variant="outline" onClick={() => onOpenChange(false)}>
            Fechar
          </Button>
        </DialogFooter>
      </DialogContent>
      <FormDialog
        open={!!ent}
        onOpenChange={(o) => !o && setEnt(null)}
        titulo="Marcar entrevista"
        descricao="O candidato recebe um e-mail com a data, o horário e o local."
        onSubmit={(e) => {
          e.preventDefault();
          marcar.mutate();
        }}
        salvando={marcar.isPending}
      >
        {ent && (
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Data e hora (Brasília)" obrigatorio>
              <Input type="datetime-local" value={ent.data_hora} onChange={(e) => setEnt({ ...ent, data_hora: e.target.value })} required />
            </Field>
            <Field label="Tipo">
              <NativeSelect value={ent.tipo} onChange={(e) => setEnt({ ...ent, tipo: e.target.value })}>
                <option value="rh">RH</option>
                <option value="tecnica">Técnica</option>
                <option value="gestor">Gestor</option>
              </NativeSelect>
            </Field>
            <Field label="Entrevistador">
              <NativeSelect value={ent.entrevistador_id} onChange={(e) => setEnt({ ...ent, entrevistador_id: e.target.value })}>
                <option value="">—</option>
                {pessoas.data?.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.nome}
                  </option>
                ))}
              </NativeSelect>
            </Field>
            <Field label="Local ou link">
              <Input value={ent.local_ou_link} maxLength={200} onChange={(e) => setEnt({ ...ent, local_ou_link: e.target.value })} />
            </Field>
          </div>
        )}
      </FormDialog>
      <FormDialog
        open={!!fb}
        onOpenChange={(o) => !o && setFb(null)}
        titulo="Feedback da entrevista"
        onSubmit={(e) => {
          e.preventDefault();
          registrar.mutate();
        }}
        salvando={registrar.isPending}
      >
        {fb && (
          <div className="grid gap-4">
            <Field label="Nota (1 a 5)">
              <Input type="number" min={0} max={5} value={fb.nota} onChange={(e) => setFb({ ...fb, nota: Number(e.target.value) })} />
            </Field>
            <Field label="Feedback">
              <Textarea rows={4} value={fb.feedback} onChange={(e) => setFb({ ...fb, feedback: e.target.value })} />
            </Field>
          </div>
        )}
      </FormDialog>
      <ConfirmDialog
        open={!!situacao}
        onOpenChange={(o) => !o && setSituacao(null)}
        titulo={situacao?.status === "reprovado" ? "Reprovar o candidato?" : situacao?.status === "desistiu" ? "Registrar desistência?" : "Reabrir a candidatura?"}
        confirmar="Confirmar"
        destrutivo={situacao?.status === "reprovado"}
        carregando={mudarSituacao.isPending}
        onConfirm={() => mudarSituacao.mutate()}
      >
        {situacao && situacao.status !== "em_processo" && (
          <Field label="Motivo (opcional)">
            <Input value={situacao.motivo} maxLength={200} onChange={(e) => setSituacao({ ...situacao, motivo: e.target.value })} />
          </Field>
        )}
      </ConfirmDialog>
      <ConfirmDialog
        open={contratar}
        onOpenChange={setContratar}
        titulo={`Contratar ${k?.nome ?? ""}?`}
        descricao="A candidatura vai para a última etapa como contratada. Em seguida, cadastre o colaborador em RH › Colaboradores (os dados já vão preenchidos)."
        confirmar="Contratar"
        carregando={contratarM.isPending}
        onConfirm={() => contratarM.mutate()}
      />
    </Dialog>
  );
}
