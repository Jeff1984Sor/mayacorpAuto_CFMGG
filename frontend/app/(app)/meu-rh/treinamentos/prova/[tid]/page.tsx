"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Award, CheckCircle2, ChevronLeft, ClipboardCheck, Loader2, Send, Timer, XCircle } from "lucide-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { toast } from "sonner";

import { ConfirmDialog } from "@/components/mayacorp/confirm-dialog";
import { EmptyState } from "@/components/mayacorp/empty-state";
import { BotaoCertificado } from "@/components/rh_treinamentos/comum";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { api } from "@/lib/api";
import { notaFmt, type ProvaOut, type ResultadoOut } from "@/lib/rh_treinamentos";
import { cn } from "@/lib/utils";

const EU = "/rh/eu/treinamentos";

export default function ProvaPage() {
  const { tid } = useParams<{ tid: string }>();
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["trn", "prova", tid], queryFn: () => api.get<ProvaOut>(`${EU}/provas/${tid}`), retry: false });
  const resultado = useQuery({
    queryKey: ["trn", "resultado", tid],
    queryFn: () => api.get<ResultadoOut>(`${EU}/provas/${tid}/resultado`),
    enabled: !!q.data?.finalizada,
  });
  if (q.isLoading) return <Skeleton className="mx-auto h-96 max-w-3xl" />;
  if (!q.data) return <EmptyState icone={ClipboardCheck} titulo="Prova não encontrada" />;
  if (q.data.finalizada) {
    return resultado.data ? <Resultado r={resultado.data} /> : <Skeleton className="mx-auto h-96 max-w-3xl" />;
  }
  return (
    <Prova
      prova={q.data}
      onFinalizada={(r) => {
        qc.setQueryData(["trn", "resultado", tid], r);
        qc.invalidateQueries({ queryKey: ["trn"] });
      }}
    />
  );
}

function Relogio({ segundos, onAcabou }: { segundos: number; onAcabou: () => void }) {
  const [resta, setResta] = useState(segundos);
  useEffect(() => {
    const fim = Date.now() + segundos * 1000;
    const t = setInterval(() => {
      const s = Math.max(0, Math.round((fim - Date.now()) / 1000));
      setResta(s);
      if (s === 0) {
        clearInterval(t);
        onAcabou();
      }
    }, 1000);
    return () => clearInterval(t);
  }, [segundos, onAcabou]);
  const m = Math.floor(resta / 60);
  return (
    <span className={cn("inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1 font-mono text-sm tabular-nums", resta < 60 ? "bg-danger/10 text-danger-ink" : "bg-muted")}>
      <Timer className="size-4" /> {m}:{String(resta % 60).padStart(2, "0")}
    </span>
  );
}

function Prova({ prova, onFinalizada }: { prova: ProvaOut; onFinalizada: (r: ResultadoOut) => void }) {
  const [marcadas, setMarcadas] = useState<Record<number, number>>(() =>
    Object.fromEntries(prova.questoes.filter((q) => q.marcada !== null).map((q) => [q.idx, q.marcada as number])),
  );
  const [confirmar, setConfirmar] = useState(false);
  const responder = useMutation({
    mutationFn: ({ idx, alt }: { idx: number; alt: number }) => api.post(`${EU}/provas/${prova.id}/responder`, { idx, alternativa_id: alt }),
    onError: (e: Error) => toast.error(e.message),
  });
  const finalizar = useMutation({
    mutationFn: () => api.post<ResultadoOut>(`${EU}/provas/${prova.id}/finalizar`),
    onSuccess: onFinalizada,
    onError: (e: Error) => toast.error(e.message),
  });
  const respondidas = Object.keys(marcadas).length;
  const total = prova.questoes.length;

  return (
    <div className="mx-auto max-w-3xl">
      <div className="sticky top-0 z-10 -mx-4 mb-4 flex flex-wrap items-center justify-between gap-2 border-b bg-background/95 px-4 py-3 backdrop-blur">
        <div>
          <p className="text-xs text-muted-foreground">{prova.curso_titulo} · tentativa {prova.numero}</p>
          <p className="font-semibold">Prova final · {respondidas} de {total} respondidas</p>
        </div>
        <div className="flex items-center gap-2">
          {prova.segundos_restantes !== null && <Relogio segundos={prova.segundos_restantes} onAcabou={finalizar.mutate} />}
          <Button onClick={() => setConfirmar(true)} disabled={finalizar.isPending}>
            {finalizar.isPending ? <Loader2 className="animate-spin" /> : <Send />} Enviar prova
          </Button>
        </div>
      </div>
      <div className="space-y-4">
        {prova.questoes.map((q) => (
          <section key={q.idx} className="card-surface p-5">
            <p className="mb-3 font-medium">
              {q.idx + 1}. {q.enunciado}
            </p>
            <div className="grid gap-1.5">
              {q.alternativas.map((a) => (
                <button
                  key={a.id}
                  type="button"
                  onClick={() => {
                    setMarcadas((m) => ({ ...m, [q.idx]: a.id }));
                    responder.mutate({ idx: q.idx, alt: a.id });
                  }}
                  className={cn(
                    "flex items-center gap-2 rounded-lg border px-3 py-2 text-left text-sm transition-colors hover:bg-accent/50",
                    marcadas[q.idx] === a.id && "border-brand bg-brand/10",
                  )}
                >
                  <span className={cn("size-4 shrink-0 rounded-full border", marcadas[q.idx] === a.id && "border-4 border-brand")} />
                  {a.texto}
                </button>
              ))}
            </div>
          </section>
        ))}
      </div>
      <p className="mt-4 text-center text-xs text-muted-foreground">As respostas são salvas a cada clique. Em branco conta como errada.</p>
      <ConfirmDialog
        open={confirmar}
        onOpenChange={setConfirmar}
        titulo="Enviar a prova?"
        descricao={respondidas < total ? `Faltam ${total - respondidas} questão(ões); em branco conta como errada.` : "Depois de enviar não dá para mudar as respostas."}
        confirmar="Enviar"
        carregando={finalizar.isPending}
        onConfirm={() => {
          setConfirmar(false);
          finalizar.mutate();
        }}
      />
    </div>
  );
}

function Resultado({ r }: { r: ResultadoOut }) {
  return (
    <div className="mx-auto max-w-3xl">
      <Link href={`/meu-rh/treinamentos/${r.curso_id}`} className="mb-4 inline-flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground">
        <ChevronLeft className="size-4" /> {r.curso_titulo}
      </Link>
      <div className={cn("card-surface p-6 text-center", r.aprovado ? "ring-1 ring-success/30" : "ring-1 ring-danger/20")}>
        {r.aprovado ? <Award className="mx-auto size-12 text-success" /> : <XCircle className="mx-auto size-12 text-danger" />}
        <h1 className="mt-3 text-2xl font-semibold">{r.aprovado ? "Parabéns, você foi aprovado!" : "Não foi desta vez"}</h1>
        <p className="mt-1 text-muted-foreground">
          Nota {notaFmt(r.nota)} ({r.acertos} de {r.total}) · mínimo {r.nota_minima}%
        </p>
        <div className="mt-4 flex flex-wrap justify-center gap-2">
          {r.certificado_id && <BotaoCertificado caminho={`${EU}/certificados/${r.certificado_id}/pdf`} rotulo="Baixar certificado" size="sm" />}
          {!r.aprovado && (
            <p className="text-sm">
              {r.tentativas_restantes > 0 ? `Você ainda tem ${r.tentativas_restantes} tentativa(s). Revise as questões abaixo e tente de novo pelo curso.` : "Suas tentativas acabaram. O RH foi avisado e pode liberar uma nova."}
            </p>
          )}
        </div>
      </div>
      {r.erradas.length > 0 && (
        <section className="mt-6">
          <h2 className="mb-3 font-semibold">Questões que você errou</h2>
          <div className="space-y-3">
            {r.erradas.map((e) => (
              <div key={e.numero} className="card-surface p-4 text-sm">
                <p className="font-medium">{e.numero}. {e.enunciado}</p>
                <p className="mt-2 flex items-start gap-1.5 text-danger-ink"><XCircle className="mt-0.5 size-4 shrink-0" /> Sua resposta: {e.marcada ?? "em branco"}</p>
                <p className="mt-1 flex items-start gap-1.5 text-success-ink"><CheckCircle2 className="mt-0.5 size-4 shrink-0" /> Certa: {e.certa}</p>
                {e.explicacao && <p className="mt-2 text-muted-foreground">{e.explicacao}</p>}
              </div>
            ))}
          </div>
        </section>
      )}
    </div>
  );
}
