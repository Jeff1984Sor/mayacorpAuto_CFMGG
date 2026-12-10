"use client";

// Comercial › Hoje: minhas próximas ações (atrasadas, hoje, nesta semana), oportunidades paradas e sem próxima ação.

import { useMutation, useQuery } from "@tanstack/react-query";
import { AlarmClock, CalendarDays, Check, Clock, Flag, Sun, Target } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { toast } from "sonner";

import { ICONE_ATIVIDADE } from "@/components/crm/atividades";
import { useInvalidarCrm } from "@/components/crm/oportunidade";
import { Segmented } from "@/components/mayacorp/data-table";
import { EmptyState } from "@/components/mayacorp/empty-state";
import { PageHeader } from "@/components/mayacorp/page-header";
import { Pill } from "@/components/mayacorp/status-badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { Oportunidade } from "@/lib/crm";
import { data, moeda } from "@/lib/format";
import { cn } from "@/lib/utils";

interface Acao {
  tipo: string;
  id: number;
  data: string;
  hora?: string | null;
  texto: string;
  tomador_id: number;
  tomador_nome: string;
  eh_prospect: boolean;
  oportunidade_id: number | null;
  oportunidade_titulo: string | null;
  responsavel_nome: string | null;
}
interface Hoje {
  atrasadas: Acao[];
  hoje: Acao[];
  semana: Acao[];
  paradas: Oportunidade[];
  sem_proxima_acao: Oportunidade[];
  dias_parada: number;
  abertas: number;
  valor_aberto: string;
  ponderado: string;
}

export default function HojePage() {
  const { pode } = useAuth();
  const invalidar = useInvalidarCrm();
  const [quem, setQuem] = useState<"eu" | "todos">("eu");
  const q = useQuery({ queryKey: ["crm", "hoje", quem], queryFn: () => api.get<Hoje>("/crm/hoje", { todos: quem === "todos" }) });
  const concluir = useMutation({
    mutationFn: (a: Acao) => api.post(`/crm/atividades/${a.id}/concluir`, {}),
    onSuccess: () => {
      toast.success("Feito!");
      invalidar();
    },
  });
  const d = q.data;
  return (
    <div>
      <PageHeader
        titulo="Hoje no comercial"
        descricao="Próximas ações e oportunidades que precisam de atenção."
        icone={Sun}
        migalhas={[{ label: "Comercial" }, { label: "Hoje" }]}
        acoes={
          <Segmented
            value={quem}
            onChange={setQuem}
            opcoes={[
              { value: "eu", label: "Minhas" },
              { value: "todos", label: "Da equipe" },
            ]}
          />
        }
      />
      {!d ? (
        <Skeleton className="h-96 rounded-2xl" />
      ) : (
        <>
          <div className="mb-5 grid grid-cols-2 gap-3 lg:grid-cols-4">
            <Numero r="Atrasadas" v={String(d.atrasadas.length)} tom={d.atrasadas.length ? "danger" : undefined} />
            <Numero r="Para hoje" v={String(d.hoje.length)} />
            <Numero r="Em aberto" v={moeda(d.valor_aberto)} s={`${d.abertas} oportunidade(s)`} />
            <Numero r="Forecast ponderado" v={moeda(d.ponderado)} s="Σ valor × probabilidade" />
          </div>
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
            <Bloco titulo="Atrasadas" icone={AlarmClock} itens={d.atrasadas} tom="danger" onConcluir={pode("crm_oportunidades.editar") ? (a) => concluir.mutate(a) : undefined} />
            <Bloco titulo="Hoje" icone={Sun} itens={d.hoje} onConcluir={pode("crm_oportunidades.editar") ? (a) => concluir.mutate(a) : undefined} />
            <Bloco titulo="Nesta semana" icone={CalendarDays} itens={d.semana} onConcluir={pode("crm_oportunidades.editar") ? (a) => concluir.mutate(a) : undefined} />
          </div>
          <div className="mt-4 grid grid-cols-1 gap-4 lg:grid-cols-2">
            <ListaOps titulo={`Paradas há mais de ${d.dias_parada} dias`} icone={Clock} ops={d.paradas} detalhe={(o) => `${o.dias_parada} dias sem movimento`} />
            <ListaOps titulo="Sem próxima ação" icone={Flag} ops={d.sem_proxima_acao} detalhe={(o) => `${o.etapa_nome} · ${moeda(o.valor_estimado)}`} />
          </div>
        </>
      )}
    </div>
  );
}

function Numero({ r, v, s, tom }: { r: string; v: string; s?: string; tom?: "danger" }) {
  return (
    <div className="card-surface p-3.5">
      <p className="text-xs text-muted-foreground">{r}</p>
      <p className={cn("mt-1 text-xl font-semibold num", tom === "danger" && "text-danger-ink")}>{v}</p>
      {s && <p className="text-[11px] text-muted-foreground">{s}</p>}
    </div>
  );
}

function Bloco({
  titulo,
  icone: I,
  itens,
  tom,
  onConcluir,
}: {
  titulo: string;
  icone: React.ComponentType<{ className?: string }>;
  itens: Acao[];
  tom?: "danger";
  onConcluir?: (a: Acao) => void;
}) {
  return (
    <section className="card-surface p-4">
      <h3 className="mb-3 flex items-center gap-2 font-semibold">
        <I className={cn("size-4", tom === "danger" ? "text-danger-ink" : "text-info-ink")} />
        {titulo}
        <span className="text-xs font-normal text-muted-foreground">{itens.length}</span>
      </h3>
      {itens.length === 0 ? (
        <p className="py-6 text-center text-sm text-muted-foreground">Nada pendente.</p>
      ) : (
        <ul className="space-y-2">
          {itens.map((a) => {
            const Ic = ICONE_ATIVIDADE[a.tipo] ?? Flag;
            return (
              <li key={`${a.tipo}-${a.id}`} className="flex items-start gap-2.5 rounded-xl border p-2.5">
                <Ic className="mt-0.5 size-4 shrink-0 text-muted-foreground" />
                <Link href={`/comercial/prospects/${a.tomador_id}`} className="min-w-0 flex-1">
                  <p className="text-sm leading-snug font-medium">{a.texto}</p>
                  <p className="truncate text-xs text-muted-foreground">
                    {data(a.data)}
                    {a.hora && ` ${a.hora}`} · {a.tomador_nome}
                    {a.oportunidade_titulo && ` · ${a.oportunidade_titulo}`}
                    {a.responsavel_nome && ` · ${a.responsavel_nome}`}
                  </p>
                </Link>
                {a.tipo === "proxima_acao" ? (
                  <Pill tom="brand">próxima ação</Pill>
                ) : (
                  onConcluir && (
                    <Button size="icon-sm" variant="ghost" title="Concluir" aria-label="Concluir" onClick={() => onConcluir(a)}>
                      <Check />
                    </Button>
                  )
                )}
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}

function ListaOps({ titulo, icone: I, ops, detalhe }: { titulo: string; icone: React.ComponentType<{ className?: string }>; ops: Oportunidade[]; detalhe: (o: Oportunidade) => string }) {
  return (
    <section className="card-surface p-4">
      <h3 className="mb-3 flex items-center gap-2 font-semibold">
        <I className="size-4 text-warning-ink" /> {titulo}
        <span className="text-xs font-normal text-muted-foreground">{ops.length}</span>
      </h3>
      {ops.length === 0 ? (
        <EmptyState icone={Target} titulo="Tudo em dia" className="py-6" />
      ) : (
        <ul className="divide-y text-sm">
          {ops.slice(0, 20).map((o) => (
            <li key={o.id}>
              <Link href={`/comercial/prospects/${o.tomador_id}`} className="flex items-center gap-3 px-1 py-2 hover:bg-accent/50">
                <span className="size-2 shrink-0 rounded-full" style={{ background: o.etapa_cor ?? "var(--viz-c1)" }} />
                <span className="min-w-0 flex-1 truncate">
                  <b className="font-medium">{o.titulo}</b> <span className="text-muted-foreground">· {o.tomador_nome}</span>
                </span>
                <span className="shrink-0 text-xs text-muted-foreground">{detalhe(o)}</span>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
