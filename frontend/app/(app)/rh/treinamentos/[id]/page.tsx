"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { BarChart3, Eye, EyeOff, GraduationCap, Pencil, Trash2 } from "lucide-react";
import { useParams, useRouter } from "next/navigation";
import { useState } from "react";
import { toast } from "sonner";

import { ConfirmDialog } from "@/components/mayacorp/confirm-dialog";
import { TableCard, TableSkeleton } from "@/components/mayacorp/data-table";
import { EmptyState } from "@/components/mayacorp/empty-state";
import { PageHeader } from "@/components/mayacorp/page-header";
import { Pill } from "@/components/mayacorp/status-badge";
import { BancoProva, EditorConteudo } from "@/components/rh_treinamentos/conteudo";
import { CursoDialog } from "@/components/rh_treinamentos/curso-dialog";
import { MatriculasDoCurso } from "@/components/rh_treinamentos/matriculas";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { type AcertoOut, cargaHoraria, type ConteudoOut, type CursoIn, notaFmt } from "@/lib/rh_treinamentos";
import { cn } from "@/lib/utils";

export default function CursoPage() {
  const { id } = useParams<{ id: string }>();
  const cursoId = Number(id);
  const { pode } = useAuth();
  const podeEditar = pode("rh_treinamentos.editar");
  const router = useRouter();
  const qc = useQueryClient();
  const [editar, setEditar] = useState(0);
  const [excluir, setExcluir] = useState(false);
  const q = useQuery({ queryKey: ["trn", "conteudo", cursoId], queryFn: () => api.get<ConteudoOut>(`/rh/treinamentos/cursos/${cursoId}/conteudo`) });

  const publicar = useMutation({
    mutationFn: (ativo: boolean) => {
      const c = q.data!.curso;
      const body: CursoIn = { titulo: c.titulo, descricao: c.descricao, categoria: c.categoria, carga_horaria_min: c.carga_horaria_min, ativo, aberto_a_todos: c.aberto_a_todos, obrigatorio: c.obrigatorio, obrigatorio_cargos: c.obrigatorio_cargos, prazo_dias: c.prazo_dias, validade_meses: c.validade_meses, nota_minima: c.nota_minima, max_tentativas: c.max_tentativas, questoes_prova: c.questoes_prova, tempo_prova_min: c.tempo_prova_min };
      return api.put(`/rh/treinamentos/cursos/${cursoId}`, body);
    },
    onSuccess: (_, ativo) => {
      toast.success(ativo ? "Curso publicado." : "Curso tirado do ar.");
      qc.invalidateQueries({ queryKey: ["trn"] });
    },
    onError: (e: Error) => toast.error(e.message),
  });
  const apagar = useMutation({
    mutationFn: () => api.del(`/rh/treinamentos/cursos/${cursoId}`),
    onSuccess: () => {
      toast.success("Curso excluído.");
      qc.invalidateQueries({ queryKey: ["trn"] });
      router.push("/rh/treinamentos");
    },
    onError: (e: Error) => {
      toast.error(e.message);
      setExcluir(false);
    },
  });

  if (q.isLoading) return <Skeleton className="h-64 w-full" />;
  if (!q.data) return <EmptyState icone={GraduationCap} titulo="Curso não encontrado" />;
  const c = q.data.curso;

  return (
    <>
      <PageHeader
        titulo={c.titulo}
        descricao={
          <span className="flex flex-wrap items-center gap-1.5">
            <Pill tom={c.ativo ? "success" : "neutral"}>{c.ativo ? "Publicado" : "Rascunho"}</Pill>
            {c.obrigatorio && <Pill tom="warning">{c.cargos_nomes.length ? `Obrigatório: ${c.cargos_nomes.join(", ")}` : "Obrigatório para todos"}</Pill>}
            <span>
              {[c.categoria, cargaHoraria(c.carga_horaria_min), c.prazo_dias ? `prazo ${c.prazo_dias} dias` : null, c.validade_meses ? `vale ${c.validade_meses} meses` : null].filter(Boolean).join(" · ")}
            </span>
          </span>
        }
        icone={GraduationCap}
        migalhas={[{ label: "RH", href: "/rh" }, { label: "Treinamentos", href: "/rh/treinamentos" }, { label: c.titulo }]}
        acoes={
          podeEditar && (
            <>
              <Button variant="outline" onClick={() => publicar.mutate(!c.ativo)} disabled={publicar.isPending}>
                {c.ativo ? <EyeOff /> : <Eye />} {c.ativo ? "Tirar do ar" : "Publicar"}
              </Button>
              <Button variant="outline" onClick={() => setEditar((n) => n + 1)}><Pencil /> Editar</Button>
              <Button variant="ghost" size="icon" aria-label="Excluir curso" onClick={() => setExcluir(true)}><Trash2 /></Button>
            </>
          )
        }
      />
      {c.descricao && <p className="-mt-3 mb-5 max-w-3xl text-sm text-muted-foreground">{c.descricao}</p>}

      <Tabs defaultValue="conteudo">
        <TabsList>
          <TabsTrigger value="conteudo">Conteúdo ({c.n_aulas} aulas)</TabsTrigger>
          <TabsTrigger value="prova">Prova final ({c.n_banco})</TabsTrigger>
          <TabsTrigger value="matriculas">Matrículas ({c.matriculados})</TabsTrigger>
          <TabsTrigger value="acerto">Acerto por questão</TabsTrigger>
        </TabsList>
        <TabsContent value="conteudo" className="mt-4">
          <EditorConteudo conteudo={q.data} podeEditar={podeEditar} />
        </TabsContent>
        <TabsContent value="prova" className="mt-4">
          <BancoProva conteudo={q.data} podeEditar={podeEditar} />
        </TabsContent>
        <TabsContent value="matriculas" className="mt-4">
          <MatriculasDoCurso curso={c} podeEditar={podeEditar} />
        </TabsContent>
        <TabsContent value="acerto" className="mt-4">
          <Acerto cursoId={cursoId} />
        </TabsContent>
      </Tabs>

      {editar > 0 && <CursoDialog key={editar} open curso={c} onOpenChange={(o) => !o && setEditar(0)} />}
      <ConfirmDialog
        open={excluir}
        onOpenChange={setExcluir}
        titulo="Excluir curso?"
        descricao="Só dá para excluir curso sem matrículas. Com matrículas, tire do ar para guardar o histórico."
        confirmar="Excluir"
        destrutivo
        carregando={apagar.isPending}
        onConfirm={() => apagar.mutate()}
      />
    </>
  );
}

function Acerto({ cursoId }: { cursoId: number }) {
  const q = useQuery({ queryKey: ["trn", "acerto", cursoId], queryFn: () => api.get<AcertoOut>(`/rh/treinamentos/cursos/${cursoId}/questoes`) });
  if (q.isLoading) return <TableSkeleton />;
  const d = q.data;
  if (!d || d.questoes.length === 0)
    return (
      <TableCard>
        <EmptyState icone={BarChart3} titulo="Ninguém fez a prova ainda" descricao="Aqui aparece o acerto de cada questão: as primeiras (com menos acertos) mostram onde a equipe tem lacuna." />
      </TableCard>
    );
  return (
    <TableCard>
      <div className="border-b p-4 text-sm text-muted-foreground">
        {d.tentativas} prova(s) enviada(s) · média {notaFmt(d.media)} · {d.banco} questão(ões) ativas no banco
      </div>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="border-b bg-muted/40 text-left text-xs text-muted-foreground">
            <tr>
              <th className="px-4 py-2.5 font-medium">Questão</th>
              <th className="px-3 py-2.5 font-medium">Módulo</th>
              <th className="px-3 py-2.5 text-right font-medium">Respostas</th>
              <th className="w-56 px-3 py-2.5 font-medium">Acerto</th>
            </tr>
          </thead>
          <tbody className="divide-y">
            {d.questoes.map((x) => (
              <tr key={x.pergunta_id}>
                <td className="px-4 py-2.5">{x.enunciado}</td>
                <td className="px-3 py-2.5 text-muted-foreground">{x.modulo ?? "—"}</td>
                <td className="px-3 py-2.5 text-right tabular-nums">{x.respostas}</td>
                <td className="px-3 py-2.5" data-ordem={x.pct}>
                  <div className="flex items-center gap-2">
                    <div className="h-2 flex-1 overflow-hidden rounded-full bg-muted">
                      <div className={cn("h-full", x.pct < 50 ? "bg-danger" : x.pct < 75 ? "bg-warning" : "bg-success")} style={{ width: `${x.pct}%` }} />
                    </div>
                    <span className="w-10 text-right font-medium tabular-nums">{x.pct}%</span>
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </TableCard>
  );
}
