"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Award, GraduationCap, PlayCircle, Plus } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { toast } from "sonner";

import { EmptyState } from "@/components/mayacorp/empty-state";
import { Pill } from "@/components/mayacorp/status-badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { api } from "@/lib/api";
import { data } from "@/lib/format";
import { cargaHoraria, type MeuCurso, type MeusOut, notaFmt } from "@/lib/rh_treinamentos";

import { BarraProgresso, BotaoCertificado, StatusMatriculaBadge } from "./comum";

const EU = "/rh/eu/treinamentos";

/** Seção "Treinamentos" do Meu RH: os cursos da pessoa, os abertos para inscrição e os certificados. */
export function MeusTreinamentos() {
  const q = useQuery({ queryKey: ["trn", "meus"], queryFn: () => api.get<MeusOut>(EU) });
  const qc = useQueryClient();
  const router = useRouter();
  const inscrever = useMutation({
    mutationFn: (id: number) => api.post(`${EU}/cursos/${id}/matricular`),
    onSuccess: (_, id) => {
      qc.invalidateQueries({ queryKey: ["trn"] });
      router.push(`/meu-rh/treinamentos/${id}`);
    },
    onError: (e: Error) => toast.error(e.message),
  });

  if (q.isLoading) return <Skeleton className="h-40 w-full" />;
  const d = q.data;
  if (!d) return null;
  const abertos = d.matriculas.filter((m) => m.status !== "aprovado");
  const feitos = d.matriculas.filter((m) => m.status === "aprovado");

  return (
    <div className="space-y-6">
      <section>
        <h3 className="mb-3 text-sm font-semibold">Para fazer</h3>
        {abertos.length === 0 ? (
          <div className="card-surface">
            <EmptyState icone={GraduationCap} titulo="Nenhum curso pendente" descricao="Quando o RH indicar um curso ou você se inscrever, ele aparece aqui." />
          </div>
        ) : (
          <div className="grid gap-3 md:grid-cols-2">
            {abertos.map((m) => (
              <CartaoCurso key={m.curso_id} m={m} />
            ))}
          </div>
        )}
      </section>

      {d.disponiveis.length > 0 && (
        <section>
          <h3 className="mb-3 text-sm font-semibold">Abertos para inscrição</h3>
          <div className="grid gap-3 md:grid-cols-2">
            {d.disponiveis.map((c) => (
              <div key={c.curso_id} className="card-surface flex flex-col gap-2 p-4">
                <div className="flex items-start justify-between gap-2">
                  <p className="font-medium">{c.titulo}</p>
                  <span className="shrink-0 text-xs text-muted-foreground">{cargaHoraria(c.carga_horaria_min)}</span>
                </div>
                {c.descricao && <p className="line-clamp-2 text-sm text-muted-foreground">{c.descricao}</p>}
                <div className="mt-auto flex justify-end gap-2">
                  <Button size="sm" variant="ghost" render={<Link href={`/meu-rh/treinamentos/${c.curso_id}`} />}>Ver curso</Button>
                  <Button size="sm" onClick={() => inscrever.mutate(c.curso_id)} disabled={inscrever.isPending}><Plus /> Inscrever-me</Button>
                </div>
              </div>
            ))}
          </div>
        </section>
      )}

      <section>
        <h3 className="mb-3 text-sm font-semibold">Concluídos e certificados</h3>
        {d.certificados.length === 0 && feitos.length === 0 ? (
          <p className="text-sm text-muted-foreground">Nenhum curso concluído ainda.</p>
        ) : (
          <div className="card-surface divide-y">
            {d.certificados.map((c) => (
              <div key={c.id} className="flex flex-wrap items-center gap-3 px-4 py-3">
                <Award className="size-5 text-success" />
                <div className="min-w-0 flex-1">
                  <p className="font-medium">{c.curso_titulo}</p>
                  <p className="text-xs text-muted-foreground">
                    Concluído em {data(c.concluido_em)}
                    {c.nota !== null && ` · nota ${notaFmt(c.nota)}`}
                    {c.valido_ate && ` · válido até ${data(c.valido_ate)}`}
                  </p>
                </div>
                <BotaoCertificado caminho={`${EU}/certificados/${c.id}/pdf`} />
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}

function CartaoCurso({ m }: { m: MeuCurso }) {
  return (
    <Link href={`/meu-rh/treinamentos/${m.curso_id}`} className="card-surface flex flex-col gap-2 p-4 transition-colors hover:bg-accent/30">
      <div className="flex items-start justify-between gap-2">
        <p className="font-medium">{m.titulo}</p>
        <StatusMatriculaBadge status={m.status} atrasada={m.atrasada} />
      </div>
      <div className="flex flex-wrap gap-1">
        {m.origem === "obrigatorio" && <Pill tom="warning">Obrigatório</Pill>}
        {m.origem === "atribuido" && <Pill tom="brand">Indicado pelo RH</Pill>}
        <span className="text-xs text-muted-foreground">{cargaHoraria(m.carga_horaria_min)}{m.prazo ? ` · prazo ${data(m.prazo)}` : ""}</span>
      </div>
      <BarraProgresso pct={m.progresso_pct} />
      <span className="mt-1 inline-flex items-center gap-1 self-end text-sm font-medium text-brand">
        <PlayCircle className="size-4" /> {m.progresso_pct > 0 ? "Continuar" : "Começar"}
      </span>
    </Link>
  );
}
