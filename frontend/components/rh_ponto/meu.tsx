"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, Clock, FileDown, Fingerprint, Loader2, MessageSquareHeart, Pencil, Plus, Target, X } from "lucide-react";
import { useEffect, useState } from "react";
import { toast } from "sonner";

import { ConfirmDialog } from "@/components/mayacorp/confirm-dialog";
import { TableCard } from "@/components/mayacorp/data-table";
import { EmptyState } from "@/components/mayacorp/empty-state";
import { Field, NativeSelect } from "@/components/mayacorp/form";
import { FormDialog } from "@/components/mayacorp/form-dialog";
import { Pill, StatusBadge } from "@/components/mayacorp/status-badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Switch } from "@/components/ui/switch";
import { Textarea } from "@/components/ui/textarea";
import { api, baixar } from "@/lib/api";
import { data as fmtData } from "@/lib/format";
import {
  type AjusteOut,
  type MeuDesempenho,
  type MeuPontoOut,
  PESO_META,
  type PessoaSimples,
  ROTULO_BATIDA,
  TIPOS_BATIDA,
  TOM_AVALIACAO,
  type TipoBatida,
} from "@/lib/rh_ponto";

import { AvaliacaoDialog, type ModoAvaliacao } from "./avaliacao";
import { EspelhoTabela, FechadoPill, MesNav, SaldoTexto, TotaisMes } from "./comum";

const TOM_AJUSTE = { pendente: "warning", aprovado: "success", recusado: "danger" } as const;
const ROTULO_AJUSTE = { pendente: "Pendente", aprovado: "Aprovado", recusado: "Recusado" } as const;

function Relogio() {
  const [agora, setAgora] = useState<Date | null>(null);
  useEffect(() => {
    const tick = () => setAgora(new Date());
    tick();
    const t = setInterval(tick, 1000);
    return () => clearInterval(t);
  }, []);
  return (
    <span className="font-mono text-4xl font-semibold tabular-nums" suppressHydrationWarning>
      {agora ? agora.toLocaleTimeString("pt-BR", { timeZone: "America/Sao_Paulo" }) : "--:--:--"}
    </span>
  );
}

/** Pedido de ajuste de um dia (o colaborador propõe os horários certos e justifica). */
export function AjusteDialog({ dia, atuais, onOpenChange }: { dia: string | null; atuais?: Partial<Record<TipoBatida, string | null>>; onOpenChange: (o: boolean) => void }) {
  const qc = useQueryClient();
  const [f, setF] = useState<{ chave: string | null; data: string; horas: Partial<Record<TipoBatida, string>>; justificativa: string }>({
    chave: null,
    data: "",
    horas: {},
    justificativa: "",
  });
  if (dia && f.chave !== dia) {
    setF({ chave: dia, data: dia, horas: Object.fromEntries(TIPOS_BATIDA.map((t) => [t, atuais?.[t] ?? ""])), justificativa: "" });
  }
  const enviar = useMutation({
    mutationFn: () =>
      api.post<AjusteOut>("/rh/eu/ponto/ajustes", {
        data: f.data,
        justificativa: f.justificativa,
        registros: TIPOS_BATIDA.filter((t) => f.horas[t]).map((t) => ({ tipo: t, hora: f.horas[t] })),
      }),
    onSuccess: () => {
      toast.success("Pedido de ajuste enviado");
      qc.invalidateQueries({ queryKey: ["rh-ponto"] });
      onOpenChange(false);
    },
  });
  return (
    <FormDialog
      open={!!dia}
      onOpenChange={onOpenChange}
      titulo="Pedir ajuste do ponto"
      descricao="Informe os horários corretos do dia. Aprovado pelo gestor ou pelo RH, eles substituem as batidas daquele dia."
      onSubmit={(e) => {
        e.preventDefault();
        enviar.mutate();
      }}
      salvando={enviar.isPending}
      rotuloSalvar="Enviar pedido"
    >
      <div className="grid gap-4">
        <Field label="Dia" obrigatorio>
          <Input type="date" value={f.data} onChange={(e) => setF((o) => ({ ...o, data: e.target.value }))} required />
        </Field>
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
          {TIPOS_BATIDA.map((t) => (
            <Field key={t} label={ROTULO_BATIDA[t]}>
              <Input type="time" value={f.horas[t] ?? ""} onChange={(e) => setF((o) => ({ ...o, horas: { ...o.horas, [t]: e.target.value } }))} />
            </Field>
          ))}
        </div>
        <Field label="Justificativa" obrigatorio>
          <Textarea rows={3} value={f.justificativa} onChange={(e) => setF((o) => ({ ...o, justificativa: e.target.value }))} required minLength={3} />
        </Field>
      </div>
    </FormDialog>
  );
}

export function AjustesLista({ itens, decidir }: { itens: AjusteOut[]; decidir?: (a: AjusteOut, aprovar: boolean) => void }) {
  return (
    <div className="divide-y">
      {itens.map((a) => (
        <div key={a.id} className="flex flex-col gap-2 px-4 py-3 sm:flex-row sm:items-center sm:justify-between">
          <div className="min-w-0 text-sm">
            <p className="font-medium">
              {decidir && <>{a.usuario} · </>}
              {fmtData(a.data)} <StatusBadge className="ml-1" label={ROTULO_AJUSTE[a.status]} tom={TOM_AJUSTE[a.status]} />
            </p>
            <p className="text-xs text-muted-foreground">
              Proposto: {a.registros.map((r) => `${ROTULO_BATIDA[r.tipo]} ${r.hora}`).join(" · ")}
            </p>
            {decidir && (
              <p className="text-xs text-muted-foreground">
                Hoje no sistema: {TIPOS_BATIDA.map((t) => `${ROTULO_BATIDA[t]} ${a.atuais[t] ?? "—"}`).join(" · ")}
              </p>
            )}
            <p className="text-xs">“{a.justificativa}”</p>
            {a.motivo_decisao && <p className="text-xs text-muted-foreground">Motivo: {a.motivo_decisao}</p>}
          </div>
          {decidir && a.status === "pendente" && (
            <div className="flex shrink-0 gap-2">
              <Button size="sm" variant="outline" onClick={() => decidir(a, false)}>
                <X /> Recusar
              </Button>
              <Button size="sm" onClick={() => decidir(a, true)}>
                <Check /> Aprovar
              </Button>
            </div>
          )}
        </div>
      ))}
    </div>
  );
}

/** Decisão de ajuste com motivo opcional (usada pelo gestor no Meu RH e pelo RH na tela do ponto). */
export function DecidirAjuste({ alvo, base, onClose }: { alvo: { a: AjusteOut; aprovar: boolean } | null; base: string; onClose: () => void }) {
  const qc = useQueryClient();
  const [motivo, setMotivo] = useState("");
  const decidir = useMutation({
    mutationFn: () => api.post<AjusteOut>(`${base}/${alvo!.a.id}/${alvo!.aprovar ? "aprovar" : "recusar"}`, { motivo: motivo || null }),
    onSuccess: (r) => {
      toast.success(r.status === "aprovado" ? "Ajuste aprovado: as batidas do dia foram corrigidas" : "Ajuste recusado");
      qc.invalidateQueries({ queryKey: ["rh-ponto"] });
      setMotivo("");
      onClose();
    },
  });
  return (
    <ConfirmDialog
      open={!!alvo}
      onOpenChange={(o) => !o && onClose()}
      titulo={alvo?.aprovar ? "Aprovar o ajuste?" : "Recusar o ajuste?"}
      descricao={alvo ? `${alvo.a.usuario} · ${fmtData(alvo.a.data)}` : undefined}
      confirmar={alvo?.aprovar ? "Aprovar" : "Recusar"}
      destrutivo={!alvo?.aprovar}
      carregando={decidir.isPending}
      onConfirm={() => decidir.mutate()}
    >
      <Field label="Motivo (opcional, vai no aviso ao colaborador)">
        <Input value={motivo} maxLength={255} onChange={(e) => setMotivo(e.target.value)} />
      </Field>
    </ConfirmDialog>
  );
}

/** "Meu ponto" (portal Meu RH): bater o ponto, o espelho do mês, o banco de horas e os pedidos de ajuste. */
export function MeuPonto() {
  const qc = useQueryClient();
  const hoje = new Date();
  const [mes, setMes] = useState({ ano: hoje.getFullYear(), mes: hoje.getMonth() + 1 });
  const [ajusteDia, setAjusteDia] = useState<{ dia: string; atuais?: Partial<Record<TipoBatida, string | null>> } | null>(null);
  const [decisao, setDecisao] = useState<{ a: AjusteOut; aprovar: boolean } | null>(null);
  const q = useQuery({ queryKey: ["rh-ponto", "meu", mes], queryFn: () => api.get<MeuPontoOut>("/rh/eu/ponto", mes) });
  const equipe = useQuery({ queryKey: ["rh-ponto", "equipe-ajustes"], queryFn: () => api.get<AjusteOut[]>("/rh/eu/equipe/ajustes") });
  const bater = useMutation({
    mutationFn: () => api.post<{ tipo_rotulo: string; hora: string }>("/rh/eu/ponto/bater"),
    onSuccess: (b) => {
      toast.success(`${b.tipo_rotulo} registrada às ${b.hora}`);
      qc.invalidateQueries({ queryKey: ["rh-ponto"] });
    },
  });
  const r = q.data;
  return (
    <div className="flex flex-col gap-4">
      <div className="card-surface flex flex-col gap-4 p-5 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex flex-col gap-1">
          <Relogio />
          <p className="text-sm text-muted-foreground">
            {r?.escala ? `Escala ${r.escala}` : "Sem escala definida (fale com o RH)"} · Banco de horas{" "}
            {r ? <SaldoTexto min={r.banco_min} /> : "…"}
          </p>
          {r && (
            <div className="mt-1 flex flex-wrap gap-2 text-xs">
              {TIPOS_BATIDA.map((t) => (
                <Pill key={t} tom={r.hoje[t] ? "success" : "neutral"}>
                  {ROTULO_BATIDA[t]} {r.hoje[t] ?? "--:--"}
                </Pill>
              ))}
            </div>
          )}
        </div>
        <Button size="lg" className="h-14 px-6 text-base" disabled={!r?.proximo || bater.isPending} onClick={() => bater.mutate()}>
          {bater.isPending ? <Loader2 className="animate-spin" /> : <Fingerprint />}
          {r?.proximo ? `Registrar ${r.proximo_rotulo?.toLowerCase()}` : "Batidas de hoje completas"}
        </Button>
      </div>

      {!!equipe.data?.length && (
        <TableCard>
          <div className="border-b px-4 py-3 text-sm font-semibold">Ajustes da minha equipe esperando decisão</div>
          <AjustesLista itens={equipe.data} decidir={(a, aprovar) => setDecisao({ a, aprovar })} />
        </TableCard>
      )}

      <TableCard>
        <div className="flex flex-col gap-2 border-b p-3 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex items-center gap-2">
            <MesNav ano={mes.ano} mes={mes.mes} onChange={setMes} />
            {r && <FechadoPill fechado={r.mes.fechado} />}
          </div>
          <div className="flex gap-2">
            <Button variant="outline" size="sm" onClick={() => baixar("/rh/eu/ponto/pdf", { query: mes }, "meu_ponto.pdf").catch(() => toast.error("Não foi possível gerar o PDF."))}>
              <FileDown /> Espelho em PDF
            </Button>
            <Button variant="outline" size="sm" onClick={() => setAjusteDia({ dia: new Date().toISOString().slice(0, 10) })}>
              <Pencil /> Pedir ajuste
            </Button>
          </div>
        </div>
        {r && (
          <div className="border-b p-3">
            <TotaisMes r={r.mes} />
          </div>
        )}
        {r ? (
          <EspelhoTabela
            r={r.mes}
            acao={(d) =>
              !r.mes.fechado && d.status !== "futuro" ? (
                <Button
                  variant="ghost"
                  size="icon-sm"
                  aria-label={`Pedir ajuste de ${fmtData(d.data)}`}
                  onClick={() => setAjusteDia({ dia: d.data, atuais: d })}
                >
                  <Pencil />
                </Button>
              ) : null
            }
          />
        ) : (
          <div className="grid place-items-center py-10">
            <Loader2 className="size-5 animate-spin text-muted-foreground" />
          </div>
        )}
      </TableCard>

      {!!r?.ajustes.length && (
        <TableCard>
          <div className="border-b px-4 py-3 text-sm font-semibold">Meus pedidos de ajuste</div>
          <AjustesLista itens={r.ajustes} />
        </TableCard>
      )}
      <AjusteDialog dia={ajusteDia?.dia ?? null} atuais={ajusteDia?.atuais} onOpenChange={(o) => !o && setAjusteDia(null)} />
      <DecidirAjuste alvo={decisao} base="/rh/eu/equipe/ajustes" onClose={() => setDecisao(null)} />
    </div>
  );
}

// ======================================================================== desempenho
function MetaDialog({ aberto, onOpenChange, equipe }: { aberto: boolean; onOpenChange: (o: boolean) => void; equipe: PessoaSimples[] }) {
  const qc = useQueryClient();
  const vazio = { usuario_id: "", titulo: "", descricao: "", prazo: "", peso: "1" };
  const [f, setF] = useState(vazio);
  const salvar = useMutation({
    mutationFn: () =>
      api.post("/rh/eu/desempenho/metas", {
        usuario_id: f.usuario_id ? Number(f.usuario_id) : null,
        titulo: f.titulo,
        descricao: f.descricao || null,
        prazo: f.prazo || null,
        peso: Number(f.peso),
      }),
    onSuccess: () => {
      toast.success("Meta criada");
      qc.invalidateQueries({ queryKey: ["rh-desempenho"] });
      setF(vazio);
      onOpenChange(false);
    },
  });
  return (
    <FormDialog
      open={aberto}
      onOpenChange={onOpenChange}
      titulo="Nova meta"
      onSubmit={(e) => {
        e.preventDefault();
        salvar.mutate();
      }}
      salvando={salvar.isPending}
    >
      <div className="grid gap-4">
        {equipe.length > 0 && (
          <Field label="Para quem">
            <NativeSelect value={f.usuario_id} onChange={(e) => setF({ ...f, usuario_id: e.target.value })}>
              <option value="">Para mim</option>
              {equipe.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.nome}
                </option>
              ))}
            </NativeSelect>
          </Field>
        )}
        <Field label="Meta" obrigatorio>
          <Input value={f.titulo} maxLength={160} onChange={(e) => setF({ ...f, titulo: e.target.value })} required />
        </Field>
        <Field label="Descrição">
          <Textarea rows={2} value={f.descricao} onChange={(e) => setF({ ...f, descricao: e.target.value })} />
        </Field>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Prazo">
            <Input type="date" value={f.prazo} onChange={(e) => setF({ ...f, prazo: e.target.value })} />
          </Field>
          <Field label="Peso">
            <NativeSelect value={f.peso} onChange={(e) => setF({ ...f, peso: e.target.value })}>
              {Object.entries(PESO_META).map(([v, r]) => (
                <option key={v} value={v}>
                  {r}
                </option>
              ))}
            </NativeSelect>
          </Field>
        </div>
      </div>
    </FormDialog>
  );
}

export function FeedbackDialog({ aberto, onOpenChange }: { aberto: boolean; onOpenChange: (o: boolean) => void }) {
  const qc = useQueryClient();
  const colegas = useQuery({ queryKey: ["rh-desempenho", "colegas"], queryFn: () => api.get<PessoaSimples[]>("/rh/eu/desempenho/colegas"), enabled: aberto });
  const vazio = { para_id: "", tipo: "reconhecimento", texto: "", visivel: true };
  const [f, setF] = useState(vazio);
  const salvar = useMutation({
    mutationFn: () => api.post("/rh/eu/desempenho/feedbacks", { ...f, para_id: Number(f.para_id) }),
    onSuccess: () => {
      toast.success("Feedback registrado");
      qc.invalidateQueries({ queryKey: ["rh-desempenho"] });
      setF(vazio);
      onOpenChange(false);
    },
  });
  return (
    <FormDialog
      open={aberto}
      onOpenChange={onOpenChange}
      titulo="Dar feedback"
      onSubmit={(e) => {
        e.preventDefault();
        salvar.mutate();
      }}
      salvando={salvar.isPending}
      rotuloSalvar="Enviar"
    >
      <div className="grid gap-4">
        <Field label="Para" obrigatorio>
          <NativeSelect value={f.para_id} onChange={(e) => setF({ ...f, para_id: e.target.value })} required>
            <option value="">Escolha…</option>
            {colegas.data?.map((p) => (
              <option key={p.id} value={p.id}>
                {p.nome}
              </option>
            ))}
          </NativeSelect>
        </Field>
        <Field label="Tipo">
          <NativeSelect value={f.tipo} onChange={(e) => setF({ ...f, tipo: e.target.value })}>
            <option value="reconhecimento">Reconhecimento</option>
            <option value="construtivo">Construtivo</option>
          </NativeSelect>
        </Field>
        <Field label="Feedback" obrigatorio>
          <Textarea rows={4} value={f.texto} onChange={(e) => setF({ ...f, texto: e.target.value })} required minLength={2} />
        </Field>
        <label className="flex items-center gap-2 text-sm">
          <Switch checked={f.visivel} onCheckedChange={(v) => setF({ ...f, visivel: v })} /> A pessoa vê este feedback (e recebe por e-mail)
        </label>
      </div>
    </FormDialog>
  );
}

/** "Minhas avaliações" (portal Meu RH): autoavaliação, avaliar a equipe, metas e feedback. */
export function MinhasAvaliacoes() {
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["rh-desempenho", "meu"], queryFn: () => api.get<MeuDesempenho>("/rh/eu/desempenho") });
  const [aberta, setAberta] = useState<{ id: number; modo: ModoAvaliacao } | null>(null);
  const [novaMeta, setNovaMeta] = useState(false);
  const [feedback, setFeedback] = useState(false);
  const progresso = useMutation({
    mutationFn: ({ id, progresso }: { id: number; progresso: number }) => api.patch(`/rh/eu/desempenho/metas/${id}`, { progresso }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["rh-desempenho"] }),
  });
  const d = q.data;
  if (!d)
    return (
      <div className="grid place-items-center py-10">
        <Loader2 className="size-5 animate-spin text-muted-foreground" />
      </div>
    );
  return (
    <div className="flex flex-col gap-4">
      <TableCard>
        <div className="border-b px-4 py-3 text-sm font-semibold">Minha avaliação</div>
        {d.aberta ? (
          <div className="flex flex-col gap-2 p-4 sm:flex-row sm:items-center sm:justify-between">
            <div className="text-sm">
              <p className="font-medium">
                Ciclo {d.aberta.ciclo} <StatusBadge className="ml-1" label={d.aberta.status_rotulo} tom={TOM_AVALIACAO[d.aberta.status]} />
              </p>
              <p className="text-xs text-muted-foreground">
                Autoavaliação até {fmtData(d.aberta.prazo_auto)} · avaliador: {d.aberta.avaliador ?? "RH"}
              </p>
            </div>
            <Button onClick={() => setAberta({ id: d.aberta!.id, modo: d.aberta!.status === "pendente_auto" ? "auto" : "ver" })}>
              {d.aberta.status === "pendente_auto" ? "Fazer autoavaliação" : "Ver"}
            </Button>
          </div>
        ) : (
          <p className="p-4 text-sm text-muted-foreground">Nenhum ciclo de avaliação aberto agora.</p>
        )}
        {d.historico.length > 0 && (
          <div className="divide-y border-t">
            {d.historico.map((h) => (
              <button key={h.id} type="button" className="flex w-full items-center justify-between px-4 py-2 text-left text-sm hover:bg-accent/50" onClick={() => setAberta({ id: h.id, modo: "auto" })}>
                <span>Ciclo {h.ciclo}</span>
                <strong>{h.nota_final != null ? Number(h.nota_final).toFixed(2) : "—"}</strong>
              </button>
            ))}
          </div>
        )}
      </TableCard>

      {d.a_avaliar.length > 0 && (
        <TableCard>
          <div className="border-b px-4 py-3 text-sm font-semibold">Minha equipe: avaliações a fazer</div>
          <div className="divide-y">
            {d.a_avaliar.map((a) => (
              <div key={a.id} className="flex items-center justify-between gap-2 px-4 py-2 text-sm">
                <span>
                  {a.avaliado} <StatusBadge className="ml-1" label={a.status_rotulo} tom={TOM_AVALIACAO[a.status]} />
                </span>
                <Button size="sm" variant={a.status === "concluida" ? "outline" : "default"} onClick={() => setAberta({ id: a.id, modo: a.travada ? "ver" : "gestor" })}>
                  {a.travada ? "Ver" : "Avaliar"}
                </Button>
              </div>
            ))}
          </div>
        </TableCard>
      )}

      <TableCard>
        <div className="flex items-center justify-between border-b px-4 py-2.5">
          <span className="text-sm font-semibold">Metas</span>
          <Button size="sm" variant="outline" onClick={() => setNovaMeta(true)}>
            <Plus /> Nova meta
          </Button>
        </div>
        {[...d.metas, ...d.metas_equipe].length === 0 ? (
          <EmptyState icone={Target} titulo="Sem metas" descricao="Combine metas com o seu gestor e acompanhe o progresso aqui." className="py-8" />
        ) : (
          <div className="divide-y">
            {[...d.metas, ...d.metas_equipe].map((m) => (
              <div key={m.id} className="flex flex-col gap-2 px-4 py-2.5 text-sm sm:flex-row sm:items-center sm:justify-between">
                <div className="min-w-0">
                  <p className="font-medium">
                    {m.titulo} {m.usuario && <span className="text-xs font-normal text-muted-foreground">· {m.usuario}</span>}
                  </p>
                  <p className="text-xs text-muted-foreground">
                    {PESO_META[m.peso]}
                    {m.prazo && ` · até ${fmtData(m.prazo)}`} · {m.status === "concluida" ? "Concluída" : "Em andamento"}
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  <input
                    type="range"
                    min={0}
                    max={100}
                    step={10}
                    defaultValue={m.progresso}
                    aria-label={`Progresso de ${m.titulo}`}
                    className="w-32 accent-[var(--brand)]"
                    onMouseUp={(e) => progresso.mutate({ id: m.id, progresso: Number(e.currentTarget.value) })}
                    onKeyUp={(e) => progresso.mutate({ id: m.id, progresso: Number(e.currentTarget.value) })}
                    onTouchEnd={(e) => progresso.mutate({ id: m.id, progresso: Number(e.currentTarget.value) })}
                  />
                  <span className="w-10 text-right font-mono text-xs">{m.progresso}%</span>
                </div>
              </div>
            ))}
          </div>
        )}
      </TableCard>

      <TableCard>
        <div className="flex items-center justify-between border-b px-4 py-2.5">
          <span className="text-sm font-semibold">Feedbacks recebidos</span>
          <Button size="sm" variant="outline" onClick={() => setFeedback(true)}>
            <MessageSquareHeart /> Dar feedback
          </Button>
        </div>
        {d.feedbacks_recebidos.length === 0 ? (
          <p className="p-4 text-sm text-muted-foreground">Nenhum feedback ainda.</p>
        ) : (
          <div className="divide-y">
            {d.feedbacks_recebidos.map((f) => (
              <div key={f.id} className="px-4 py-2.5 text-sm">
                <p className="text-xs text-muted-foreground">
                  <Clock className="mr-1 inline size-3" />
                  {fmtData(f.data)} · {f.de} · {f.tipo === "reconhecimento" ? "Reconhecimento" : "Construtivo"}
                </p>
                <p className="whitespace-pre-wrap">{f.texto}</p>
              </div>
            ))}
          </div>
        )}
      </TableCard>
      <AvaliacaoDialog id={aberta?.id ?? null} modo={aberta?.modo ?? "ver"} base="/rh/eu/desempenho" onOpenChange={(o) => !o && setAberta(null)} />
      <MetaDialog aberto={novaMeta} onOpenChange={setNovaMeta} equipe={d.equipe} />
      <FeedbackDialog aberto={feedback} onOpenChange={setFeedback} />
    </div>
  );
}
