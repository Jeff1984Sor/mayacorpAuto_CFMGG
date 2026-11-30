"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bell, CalendarClock, CheckCheck, Eye, MoreHorizontal, Trash2, Unlock, UserPlus, Users, Wand2 } from "lucide-react";
import { useMemo, useState } from "react";
import { toast } from "sonner";

import { ConfirmDialog } from "@/components/mayacorp/confirm-dialog";
import { SearchInput, Segmented, TableCard, TableSkeleton, Toolbar } from "@/components/mayacorp/data-table";
import { EmptyState } from "@/components/mayacorp/empty-state";
import { Field } from "@/components/mayacorp/form";
import { FormDialog } from "@/components/mayacorp/form-dialog";
import { Pill } from "@/components/mayacorp/status-badge";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuSeparator, DropdownMenuTrigger } from "@/components/ui/dropdown-menu";
import { Input } from "@/components/ui/input";
import { api } from "@/lib/api";
import { data, dataHora } from "@/lib/format";
import { type CursoOut, type MatriculaDetalhe, type MatriculaOut, notaFmt, type PessoaTrn, ROTULO_ORIGEM } from "@/lib/rh_treinamentos";

import { BarraProgresso, BotaoCertificado, NumeroCampo, StatusMatriculaBadge } from "./comum";

const BASE = "/rh/treinamentos";
type Filtro = "todos" | "pendente" | "atrasado" | "concluido";

/** Tabela de matrículas: usada na página do curso (com `curso`) e no relatório geral. */
export function TabelaMatriculas({ linhas, podeEditar, mostrarCurso, onMudou }: { linhas: MatriculaOut[]; podeEditar: boolean; mostrarCurso?: boolean; onMudou: () => void }) {
  const [detalhe, setDetalhe] = useState<MatriculaOut | null>(null);
  const [acao, setAcao] = useState<{ tipo: "liberar" | "concluir" | "prazo" | "cancelar"; m: MatriculaOut } | null>(null);
  const lembrete = useMutation({
    mutationFn: (m: MatriculaOut) => api.post<{ mensagem: string }>(`${BASE}/matriculas/${m.id}/lembrete`),
    onSuccess: (r) => {
      toast.success(r.mensagem);
      onMudou();
    },
    onError: (e: Error) => toast.error(e.message),
  });
  return (
    <>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="border-b bg-muted/40 text-left text-xs text-muted-foreground">
            <tr>
              <th className="px-4 py-2.5 font-medium">Pessoa</th>
              {mostrarCurso && <th className="px-3 py-2.5 font-medium">Curso</th>}
              <th className="px-3 py-2.5 font-medium">Situação</th>
              <th className="px-3 py-2.5 font-medium">Progresso</th>
              <th className="px-3 py-2.5 font-medium">Prova</th>
              <th className="px-3 py-2.5 font-medium">Prazo</th>
              <th className="px-3 py-2.5 font-medium">Conclusão</th>
              <th className="w-10 px-3 py-2.5" />
            </tr>
          </thead>
          <tbody className="divide-y">
            {linhas.map((m) => (
              <tr key={m.id} className="hover:bg-accent/30">
                <td className="px-4 py-2.5">
                  <button type="button" className="text-left font-medium hover:underline" onClick={() => setDetalhe(m)}>
                    {m.usuario_nome}
                  </button>
                  <p className="text-xs text-muted-foreground">
                    {[m.cargo, ROTULO_ORIGEM[m.origem], !m.acesso_sistema && "sem acesso ao sistema", !m.usuario_ativo && "inativo"].filter(Boolean).join(" · ")}
                  </p>
                </td>
                {mostrarCurso && <td className="px-3 py-2.5">{m.curso_titulo}</td>}
                <td className="px-3 py-2.5">
                  <StatusMatriculaBadge status={m.status} atrasada={m.atrasada} />
                </td>
                <td className="px-3 py-2.5" data-ordem={m.progresso_pct}>
                  <BarraProgresso pct={m.progresso_pct} className="w-32" />
                </td>
                <td className="px-3 py-2.5 text-xs tabular-nums">
                  {m.tentativas_usadas}/{m.tentativas_total}
                  {m.melhor_nota !== null && <span className="text-muted-foreground"> · melhor {notaFmt(m.melhor_nota)}</span>}
                </td>
                <td className="px-3 py-2.5 tabular-nums" data-ordem={m.prazo ?? ""}>
                  {data(m.prazo)}
                </td>
                <td className="px-3 py-2.5 tabular-nums" data-ordem={m.concluida_em ?? ""}>
                  {data(m.concluida_em)}
                  {m.valido_ate && <p className="text-xs text-muted-foreground">válido até {data(m.valido_ate)}</p>}
                </td>
                <td className="px-3 py-2.5 text-right">
                  <DropdownMenu>
                    <DropdownMenuTrigger render={<Button size="icon-sm" variant="ghost" aria-label="Ações" />}>
                      <MoreHorizontal />
                    </DropdownMenuTrigger>
                    <DropdownMenuContent align="end">
                      <DropdownMenuItem onClick={() => setDetalhe(m)}><Eye /> Ver andamento</DropdownMenuItem>
                      {podeEditar && m.status !== "aprovado" && (
                        <>
                          <DropdownMenuItem disabled={!m.acesso_sistema} onClick={() => lembrete.mutate(m)}><Bell /> Enviar lembrete</DropdownMenuItem>
                          <DropdownMenuItem onClick={() => setAcao({ tipo: "prazo", m })}><CalendarClock /> Mudar prazo</DropdownMenuItem>
                          {m.status === "reprovado" && <DropdownMenuItem onClick={() => setAcao({ tipo: "liberar", m })}><Unlock /> Liberar nova tentativa</DropdownMenuItem>}
                          <DropdownMenuItem onClick={() => setAcao({ tipo: "concluir", m })}><CheckCheck /> Registrar conclusão</DropdownMenuItem>
                        </>
                      )}
                      {podeEditar && !m.certificado_id && (
                        <>
                          <DropdownMenuSeparator />
                          <DropdownMenuItem variant="destructive" onClick={() => setAcao({ tipo: "cancelar", m })}><Trash2 /> Cancelar matrícula</DropdownMenuItem>
                        </>
                      )}
                    </DropdownMenuContent>
                  </DropdownMenu>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {detalhe && <DetalheMatricula m={detalhe} onClose={() => setDetalhe(null)} />}
      {acao?.tipo === "liberar" && <LiberarDialog m={acao.m} onClose={() => setAcao(null)} onFeito={onMudou} />}
      {acao?.tipo === "concluir" && <ConcluirDialog m={acao.m} onClose={() => setAcao(null)} onFeito={onMudou} />}
      {acao?.tipo === "prazo" && <PrazoDialog m={acao.m} onClose={() => setAcao(null)} onFeito={onMudou} />}
      {acao?.tipo === "cancelar" && <CancelarDialog m={acao.m} onClose={() => setAcao(null)} onFeito={onMudou} />}
    </>
  );
}

function useAcaoMatricula(onFeito: () => void, onClose: () => void, ok: string) {
  return useMutation({
    mutationFn: (f: () => Promise<unknown>) => f(),
    onSuccess: () => {
      toast.success(ok);
      onFeito();
      onClose();
    },
    onError: (e: Error) => toast.error(e.message),
  });
}

function LiberarDialog({ m, onClose, onFeito }: { m: MatriculaOut; onClose: () => void; onFeito: () => void }) {
  const [motivo, setMotivo] = useState("");
  const [qtd, setQtd] = useState(1);
  const acao = useAcaoMatricula(onFeito, onClose, "Tentativa liberada. A liberação ficou registrada.");
  return (
    <FormDialog open onOpenChange={(o) => !o && onClose()} titulo="Liberar nova tentativa" descricao={`${m.usuario_nome} usou todas as tentativas da prova.`} salvando={acao.isPending} rotuloSalvar="Liberar"
      onSubmit={(e) => { e.preventDefault(); acao.mutate(() => api.post(`${BASE}/matriculas/${m.id}/liberar-tentativa`, { motivo, quantidade: qtd })); }}>
      <div className="grid gap-4 sm:grid-cols-[1fr_120px]">
        <Field label="Motivo" dica="Fica registrado na matrícula e na auditoria."><Input value={motivo} onChange={(e) => setMotivo(e.target.value)} maxLength={300} /></Field>
        <Field label="Quantas"><NumeroCampo value={qtd} onChange={setQtd} min={1} max={10} /></Field>
      </div>
    </FormDialog>
  );
}

function ConcluirDialog({ m, onClose, onFeito }: { m: MatriculaOut; onClose: () => void; onFeito: () => void }) {
  const [dia, setDia] = useState(new Date().toISOString().slice(0, 10));
  const [nota, setNota] = useState("");
  const [obs, setObs] = useState("");
  const acao = useAcaoMatricula(onFeito, onClose, "Conclusão registrada e certificado emitido.");
  return (
    <FormDialog open onOpenChange={(o) => !o && onClose()} titulo="Registrar conclusão" descricao={`Para quando ${m.usuario_nome} fez o curso fora do sistema (turma presencial, curso externo...). O certificado é emitido.`} salvando={acao.isPending} rotuloSalvar="Registrar"
      onSubmit={(e) => { e.preventDefault(); acao.mutate(() => api.post(`${BASE}/matriculas/${m.id}/concluir`, { data: dia, nota: nota === "" ? null : Number(nota), observacao: obs })); }}>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Concluído em" obrigatorio><Input type="date" value={dia} onChange={(e) => setDia(e.target.value)} required className="h-9" /></Field>
        <Field label="Nota (%)" dica="Opcional."><Input type="number" min={0} max={100} value={nota} onChange={(e) => setNota(e.target.value)} className="h-9" /></Field>
        <Field label="Observação" className="sm:col-span-2"><Input value={obs} onChange={(e) => setObs(e.target.value)} maxLength={300} placeholder="Ex.: turma presencial de novembro" /></Field>
      </div>
    </FormDialog>
  );
}

function PrazoDialog({ m, onClose, onFeito }: { m: MatriculaOut; onClose: () => void; onFeito: () => void }) {
  const [prazo, setPrazo] = useState(m.prazo ?? "");
  const acao = useAcaoMatricula(onFeito, onClose, "Prazo atualizado.");
  return (
    <FormDialog open onOpenChange={(o) => !o && onClose()} titulo="Prazo para concluir" descricao={m.usuario_nome} salvando={acao.isPending}
      onSubmit={(e) => { e.preventDefault(); acao.mutate(() => api.put(`${BASE}/matriculas/${m.id}`, { prazo: prazo || null })); }}>
      <Field label="Prazo" dica="Em branco = sem prazo."><Input type="date" value={prazo} onChange={(e) => setPrazo(e.target.value)} className="h-9" /></Field>
    </FormDialog>
  );
}

function CancelarDialog({ m, onClose, onFeito }: { m: MatriculaOut; onClose: () => void; onFeito: () => void }) {
  const acao = useAcaoMatricula(onFeito, onClose, "Matrícula cancelada.");
  return (
    <ConfirmDialog open onOpenChange={(o) => !o && onClose()} titulo="Cancelar matrícula?" descricao={`${m.usuario_nome} sai do curso "${m.curso_titulo}" e o andamento é apagado.`} confirmar="Cancelar matrícula" destrutivo
      carregando={acao.isPending} onConfirm={() => acao.mutate(() => api.del(`${BASE}/matriculas/${m.id}`))} />
  );
}

const ICONE_ESTADO = { concluida: "✓", disponivel: "•", bloqueada: "–" } as const;

export function DetalheMatricula({ m, onClose }: { m: MatriculaOut; onClose: () => void }) {
  const q = useQuery({ queryKey: ["trn", "matricula", m.id], queryFn: () => api.get<MatriculaDetalhe>(`${BASE}/matriculas/${m.id}`) });
  const d = q.data;
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-h-[90dvh] overflow-y-auto sm:max-w-2xl">
        <DialogHeader>
          <DialogTitle>{m.usuario_nome} · {m.curso_titulo}</DialogTitle>
        </DialogHeader>
        {!d ? (
          <TableSkeleton linhas={4} colunas={2} />
        ) : (
          <div className="space-y-5 text-sm">
            <div className="flex flex-wrap items-center gap-2">
              <StatusMatriculaBadge status={d.matricula.status} atrasada={d.matricula.atrasada} />
              <Pill>{ROTULO_ORIGEM[d.matricula.origem]}</Pill>
              {d.matricula.ciclo > 1 && <Pill tom="warning">{d.matricula.ciclo}º ciclo</Pill>}
              <span className="text-muted-foreground">Matriculado em {data(d.matricula.matriculado_em)}{d.matricula.lembrete_em ? ` · último lembrete ${data(d.matricula.lembrete_em)}` : ""}</span>
            </div>
            {d.matricula.conclusao_manual && <p className="rounded-lg bg-muted/50 px-3 py-2">Conclusão registrada pelo RH: {d.matricula.conclusao_manual}</p>}
            <div>
              <h4 className="mb-2 font-semibold">Aulas</h4>
              <ul className="space-y-1">
                {d.aulas.map((a) => (
                  <li key={a.id} className={a.estado === "concluida" ? "text-success-ink" : a.estado === "bloqueada" ? "text-muted-foreground" : ""}>
                    {ICONE_ESTADO[a.estado]} {a.modulo} › {a.titulo}
                  </li>
                ))}
                {d.aulas.length === 0 && <li className="text-muted-foreground">Curso sem aulas.</li>}
              </ul>
            </div>
            {d.tentativas.length > 0 && (
              <div>
                <h4 className="mb-2 font-semibold">Tentativas da prova</h4>
                <ul className="space-y-1">
                  {d.tentativas.map((t) => (
                    <li key={t.id}>
                      Ciclo {t.ciclo}, tentativa {t.numero}: {t.finalizada_em ? `${notaFmt(t.nota)} ${t.aprovado ? "(aprovado)" : ""}` : "em andamento"} <span className="text-muted-foreground">· {dataHora(t.iniciada_em)}</span>
                    </li>
                  ))}
                </ul>
              </div>
            )}
            {d.liberacoes.length > 0 && (
              <div>
                <h4 className="mb-2 font-semibold">Tentativas liberadas pelo RH</h4>
                <ul className="space-y-1">
                  {d.liberacoes.map((l, i) => (
                    <li key={i}>{dataHora(l.criado_em)} · +{l.quantidade} por {l.liberado_por ?? "—"}{l.motivo ? `: ${l.motivo}` : ""}</li>
                  ))}
                </ul>
              </div>
            )}
            {d.certificados.length > 0 && (
              <div>
                <h4 className="mb-2 font-semibold">Certificados</h4>
                <div className="flex flex-wrap gap-2">
                  {d.certificados.map((c) => (
                    <BotaoCertificado key={c.id} caminho={`${BASE}/certificados/${c.id}/pdf`} rotulo={`${c.codigo} · ${data(c.concluido_em)}`} />
                  ))}
                </div>
              </div>
            )}
          </div>
        )}
      </DialogContent>
    </Dialog>
  );
}

/** Aba Matrículas da página do curso. */
export function MatriculasDoCurso({ curso, podeEditar }: { curso: CursoOut; podeEditar: boolean }) {
  const [filtro, setFiltro] = useState<Filtro>("todos");
  const [busca, setBusca] = useState("");
  const [novo, setNovo] = useState(false);
  const qc = useQueryClient();
  const q = useQuery({
    queryKey: ["trn", "matriculas", curso.id, filtro],
    queryFn: () => api.get<MatriculaOut[]>(`${BASE}/cursos/${curso.id}/matriculas`, { situacao: filtro === "todos" ? undefined : filtro }),
  });
  const mudou = () => qc.invalidateQueries({ queryKey: ["trn"] });
  const obrig = useMutation({
    mutationFn: () => api.post<{ criadas: number }>(`${BASE}/cursos/${curso.id}/obrigatorios`),
    onSuccess: (r) => {
      toast.success(r.criadas ? `${r.criadas} matrícula(s) criada(s).` : "Todos que precisam já estão matriculados.");
      mudou();
    },
    onError: (e: Error) => toast.error(e.message),
  });
  const linhas = useMemo(() => {
    const t = busca.trim().toLowerCase();
    return (q.data ?? []).filter((m) => !t || m.usuario_nome.toLowerCase().includes(t) || (m.cargo ?? "").toLowerCase().includes(t));
  }, [q.data, busca]);

  return (
    <TableCard>
      <Toolbar>
        <div className="flex flex-col gap-2 sm:flex-row sm:items-center">
          <SearchInput value={busca} onChange={setBusca} placeholder="Buscar pessoa ou cargo…" className="sm:w-64" />
          <Segmented
            value={filtro}
            onChange={setFiltro}
            opcoes={[
              { value: "todos", label: "Todos" },
              { value: "pendente", label: "Pendentes", contagem: curso.pendentes },
              { value: "atrasado", label: "Atrasados", contagem: curso.atrasados, tom: "danger" },
              { value: "concluido", label: "Concluídos", contagem: curso.aprovados, tom: "success" },
            ]}
          />
        </div>
        {podeEditar && (
          <div className="flex gap-2">
            {curso.obrigatorio && curso.ativo && (
              <Button variant="outline" onClick={() => obrig.mutate()} disabled={obrig.isPending}><Wand2 /> Conferir obrigatórios</Button>
            )}
            <Button onClick={() => setNovo(true)}><UserPlus /> Matricular</Button>
          </div>
        )}
      </Toolbar>
      {q.isLoading ? (
        <TableSkeleton />
      ) : linhas.length === 0 ? (
        <EmptyState icone={Users} titulo={filtro === "todos" && !busca ? "Ninguém matriculado" : "Nada encontrado"} descricao={filtro === "todos" && !busca ? "Matricule pessoas da equipe ou marque o curso como obrigatório." : "Mude o filtro ou a busca."} />
      ) : (
        <TabelaMatriculas linhas={linhas} podeEditar={podeEditar} onMudou={mudou} />
      )}
      {novo && <MatricularDialog curso={curso} onClose={() => setNovo(false)} onFeito={mudou} />}
    </TableCard>
  );
}

function MatricularDialog({ curso, onClose, onFeito }: { curso: CursoOut; onClose: () => void; onFeito: () => void }) {
  const pessoas = useQuery({ queryKey: ["trn", "pessoas"], queryFn: () => api.get<PessoaTrn[]>(`${BASE}/pessoas`) });
  const ja = useQuery({ queryKey: ["trn", "matriculas", curso.id, "todos"], queryFn: () => api.get<MatriculaOut[]>(`${BASE}/cursos/${curso.id}/matriculas`) });
  const [sel, setSel] = useState<Set<number>>(new Set());
  const [busca, setBusca] = useState("");
  const [prazo, setPrazo] = useState("");
  const matriculados = new Set((ja.data ?? []).map((m) => m.usuario_id));
  const lista = (pessoas.data ?? []).filter((p) => !busca.trim() || `${p.nome} ${p.cargo ?? ""}`.toLowerCase().includes(busca.trim().toLowerCase()));
  const acao = useMutation({
    mutationFn: () => api.post<{ criadas: number; ja_tinham: number }>(`${BASE}/cursos/${curso.id}/matriculas`, { usuario_ids: [...sel], prazo: prazo || null }),
    onSuccess: (r) => {
      toast.success(`${r.criadas} matrícula(s) criada(s)${r.ja_tinham ? `; ${r.ja_tinham} já estava(m) matriculada(s)` : ""}.`);
      onFeito();
      onClose();
    },
    onError: (e: Error) => toast.error(e.message),
  });
  const livres = lista.filter((p) => !matriculados.has(p.id));
  return (
    <FormDialog open onOpenChange={(o) => !o && onClose()} titulo="Matricular" descricao={curso.ativo ? "As pessoas recebem um e-mail com o link do curso." : "O curso ainda é rascunho: o e-mail sai quando ele for publicado."} largura="lg" salvando={acao.isPending} rotuloSalvar={`Matricular ${sel.size || ""}`.trim()}
      onSubmit={(e) => { e.preventDefault(); if (!sel.size) return toast.error("Escolha ao menos uma pessoa."); acao.mutate(); }}>
      <div className="grid gap-3">
        <div className="flex flex-col gap-2 sm:flex-row sm:items-end">
          <SearchInput value={busca} onChange={setBusca} placeholder="Buscar…" className="sm:w-auto sm:flex-1" />
          <Field label={curso.prazo_dias ? `Prazo (padrão: ${curso.prazo_dias} dias)` : "Prazo (opcional)"}>
            <Input type="date" value={prazo} onChange={(e) => setPrazo(e.target.value)} className="h-9" />
          </Field>
        </div>
        <label className="flex items-center gap-2 text-sm text-muted-foreground">
          <Checkbox checked={livres.length > 0 && livres.every((p) => sel.has(p.id))} onCheckedChange={(v) => setSel(v ? new Set([...sel, ...livres.map((p) => p.id)]) : new Set())} />
          Selecionar todos da lista
        </label>
        <div className="max-h-80 divide-y overflow-y-auto rounded-xl border">
          {lista.map((p) => {
            const tem = matriculados.has(p.id);
            return (
              <label key={p.id} className="flex items-center gap-3 px-3 py-2 text-sm">
                <Checkbox disabled={tem} checked={tem || sel.has(p.id)} onCheckedChange={(v) => setSel((s) => { const n = new Set(s); if (v) n.add(p.id); else n.delete(p.id); return n; })} />
                <span className="min-w-0 flex-1">
                  {p.nome}
                  <span className="block text-xs text-muted-foreground">{[p.cargo, !p.acesso_sistema && "sem acesso ao sistema (conclusão registrada pelo RH)"].filter(Boolean).join(" · ")}</span>
                </span>
                {tem && <Pill>Já matriculado</Pill>}
              </label>
            );
          })}
          {lista.length === 0 && <p className="p-3 text-sm text-muted-foreground">Ninguém encontrado.</p>}
        </div>
      </div>
    </FormDialog>
  );
}
