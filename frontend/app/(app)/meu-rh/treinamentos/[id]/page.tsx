"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Award, CheckCircle2, Circle, ClipboardCheck, GraduationCap, Lock, PlayCircle, Plus } from "lucide-react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { toast } from "sonner";

import { EmptyState } from "@/components/mayacorp/empty-state";
import { PageHeader } from "@/components/mayacorp/page-header";
import { Pill } from "@/components/mayacorp/status-badge";
import { BarraProgresso, BotaoCertificado, StatusMatriculaBadge } from "@/components/rh_treinamentos/comum";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { api } from "@/lib/api";
import { data, dataHora } from "@/lib/format";
import { cargaHoraria, type MeuCursoDetalhe, notaFmt, type ProvaOut } from "@/lib/rh_treinamentos";
import { cn } from "@/lib/utils";

const EU = "/rh/eu/treinamentos";

export default function MeuCursoPage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["trn", "meu-curso", id], queryFn: () => api.get<MeuCursoDetalhe>(`${EU}/cursos/${id}`) });
  const inscrever = useMutation({
    mutationFn: () => api.post<MeuCursoDetalhe>(`${EU}/cursos/${id}/matricular`),
    onSuccess: (d) => {
      qc.setQueryData(["trn", "meu-curso", id], d);
      qc.invalidateQueries({ queryKey: ["trn", "meus"] });
      toast.success("Inscrição feita. Bom curso!");
    },
    onError: (e: Error) => toast.error(e.message),
  });
  const prova = useMutation({
    mutationFn: () => api.post<ProvaOut>(`${EU}/cursos/${id}/prova`),
    onSuccess: (p) => router.push(`/meu-rh/treinamentos/prova/${p.id}`),
    onError: (e: Error) => {
      toast.error(e.message);
      qc.invalidateQueries({ queryKey: ["trn", "meu-curso", id] });
    },
  });

  if (q.isLoading) return <Skeleton className="h-72 w-full" />;
  if (q.isError || !q.data) return <EmptyState icone={GraduationCap} titulo="Curso indisponível" descricao={(q.error as Error | null)?.message} acao={<Button variant="outline" render={<Link href="/meu-rh" />}>Voltar ao Meu RH</Button>} />;
  const d = q.data;
  const c = d.curso;
  const matriculado = c.matricula_id !== null;
  const p = d.prova;

  return (
    <div className="mx-auto max-w-4xl">
      <PageHeader
        titulo={c.titulo}
        descricao={[c.categoria, cargaHoraria(c.carga_horaria_min), c.prazo ? `prazo ${data(c.prazo)}` : null].filter(Boolean).join(" · ")}
        icone={GraduationCap}
        migalhas={[{ label: "Meu RH", href: "/meu-rh" }, { label: "Treinamentos" }, { label: c.titulo }]}
        analiseIA={false}
        acoes={
          !matriculado ? (
            <Button onClick={() => inscrever.mutate()} disabled={inscrever.isPending}><Plus /> Inscrever-me</Button>
          ) : d.proxima_aula_id ? (
            <Button render={<Link href={`/meu-rh/treinamentos/${id}/aula/${d.proxima_aula_id}`} />}>
              <PlayCircle /> {c.progresso_pct > 0 ? "Continuar" : "Começar"}
            </Button>
          ) : null
        }
      />
      {c.descricao && <p className="-mt-3 mb-5 text-sm text-muted-foreground">{c.descricao}</p>}

      {matriculado && (
        <div className="card-surface mb-5 flex flex-wrap items-center gap-4 p-4">
          <StatusMatriculaBadge status={c.status} atrasada={c.atrasada} />
          {c.origem === "obrigatorio" && <Pill tom="warning">Obrigatório</Pill>}
          <BarraProgresso pct={c.progresso_pct} className="min-w-48 flex-1" />
          {c.valido_ate && <span className="text-xs text-muted-foreground">Válido até {data(c.valido_ate)}</span>}
        </div>
      )}
      {!c.publicado && <p className="mb-5 rounded-xl bg-warning/10 px-4 py-2.5 text-sm text-warning-ink">Este curso foi tirado do ar pelo RH. Seus certificados continuam valendo.</p>}

      <div className="space-y-4">
        {d.modulos.map((m, i) => (
          <section key={m.id} className="card-surface overflow-hidden">
            <div className="border-b bg-muted/30 px-4 py-3">
              <h2 className="font-semibold">Módulo {i + 1}. {m.titulo}</h2>
              {m.descricao && <p className="text-xs text-muted-foreground">{m.descricao}</p>}
            </div>
            <ul className="divide-y">
              {m.aulas.map((a) => {
                const aberta = matriculado && c.publicado && a.estado !== "bloqueada";
                const Icone = a.estado === "concluida" ? CheckCircle2 : a.estado === "bloqueada" ? Lock : Circle;
                const conteudo = (
                  <>
                    <Icone className={cn("size-4 shrink-0", a.estado === "concluida" ? "text-success" : a.estado === "bloqueada" ? "text-muted-foreground" : "text-brand")} />
                    <span className="min-w-0 flex-1">{a.titulo}</span>
                    <span className="text-xs text-muted-foreground">{a.duracao_min} min</span>
                  </>
                );
                return (
                  <li key={a.id}>
                    {aberta ? (
                      <Link href={`/meu-rh/treinamentos/${id}/aula/${a.id}`} className="flex items-center gap-3 px-4 py-2.5 text-sm hover:bg-accent/40">{conteudo}</Link>
                    ) : (
                      <div className="flex items-center gap-3 px-4 py-2.5 text-sm text-muted-foreground">{conteudo}</div>
                    )}
                  </li>
                );
              })}
            </ul>
          </section>
        ))}
        {d.modulos.length === 0 && <p className="text-sm text-muted-foreground">Este curso ainda não tem aulas.</p>}

        {p && p.tem_prova && (
          <section className="card-surface p-4">
            <div className="flex flex-wrap items-start gap-3">
              <ClipboardCheck className="mt-0.5 size-5 text-brand" />
              <div className="min-w-0 flex-1">
                <h2 className="font-semibold">Prova final</h2>
                <p className="text-sm text-muted-foreground">
                  {p.questoes} questões · nota mínima {p.nota_minima}% · {p.tentativas_usadas} de {p.tentativas_total} tentativa(s) usada(s)
                  {p.tempo_min ? ` · ${p.tempo_min} min para responder` : ""}
                  {p.melhor_nota !== null && ` · melhor nota ${notaFmt(p.melhor_nota)}`}
                </p>
                <p className="mt-1 text-sm">{p.mensagem}</p>
              </div>
              {(p.situacao === "liberada" || p.situacao === "em_andamento") && c.publicado && (
                <Button onClick={() => (p.tentativa_aberta_id ? router.push(`/meu-rh/treinamentos/prova/${p.tentativa_aberta_id}`) : prova.mutate())} disabled={prova.isPending}>
                  {p.situacao === "em_andamento" ? "Continuar a prova" : "Fazer a prova"}
                </Button>
              )}
            </div>
            {d.tentativas.filter((t) => t.finalizada_em).length > 0 && (
              <ul className="mt-3 space-y-1 border-t pt-3 text-sm">
                {d.tentativas
                  .filter((t) => t.finalizada_em)
                  .map((t) => (
                    <li key={t.id} className="flex flex-wrap items-center gap-2">
                      <span>Tentativa {t.numero}{t.ciclo > 1 ? ` (${t.ciclo}º ciclo)` : ""}:</span>
                      <Pill tom={t.aprovado ? "success" : "danger"}>{notaFmt(t.nota)}</Pill>
                      <span className="text-xs text-muted-foreground">{dataHora(t.finalizada_em)}</span>
                      <Link href={`/meu-rh/treinamentos/prova/${t.id}`} className="text-xs text-brand hover:underline">ver resultado</Link>
                    </li>
                  ))}
              </ul>
            )}
          </section>
        )}

        {d.certificados.length > 0 && (
          <section className="card-surface flex flex-wrap items-center gap-3 p-4">
            <Award className="size-5 text-success" />
            <div className="min-w-0 flex-1">
              <h2 className="font-semibold">Certificado</h2>
              <p className="text-sm text-muted-foreground">Código {d.certificados[0].codigo} · concluído em {data(d.certificados[0].concluido_em)}</p>
            </div>
            {d.certificados.map((cert) => (
              <BotaoCertificado key={cert.id} caminho={`${EU}/certificados/${cert.id}/pdf`} rotulo={d.certificados.length > 1 ? `Certificado ${data(cert.concluido_em)}` : "Baixar certificado"} />
            ))}
          </section>
        )}
      </div>
    </div>
  );
}
