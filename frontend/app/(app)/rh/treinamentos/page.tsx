"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlarmClock, CalendarX2, ClipboardList, FileSpreadsheet, GraduationCap, Hourglass, Plus, Settings, Trophy } from "lucide-react";
import { useRouter } from "next/navigation";
import { useMemo, useState } from "react";
import { toast } from "sonner";

import { Stat } from "@/components/financeiro/ui";
import { SearchInput, Segmented, TableCard, TableSkeleton, Toolbar, linhaClicavel } from "@/components/mayacorp/data-table";
import { EmptyState } from "@/components/mayacorp/empty-state";
import { Field, NativeSelect, SwitchRow } from "@/components/mayacorp/form";
import { FormDialog } from "@/components/mayacorp/form-dialog";
import { PageHeader } from "@/components/mayacorp/page-header";
import { Pill } from "@/components/mayacorp/status-badge";
import { NumeroCampo } from "@/components/rh_treinamentos/comum";
import { CursoDialog } from "@/components/rh_treinamentos/curso-dialog";
import { TabelaMatriculas } from "@/components/rh_treinamentos/matriculas";
import { Button } from "@/components/ui/button";
import { Switch } from "@/components/ui/switch";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Textarea } from "@/components/ui/textarea";
import { api, baixar } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { cargaHoraria, type ConfigTrn, type CursoOut, type MatriculaOut, type ResumoTrn } from "@/lib/rh_treinamentos";

type Situacao = "todos" | "ativos" | "rascunhos";
type FiltroRel = "pendente" | "atrasado" | "concluido" | "vencendo" | "todos";

export default function TreinamentosPage() {
  const { pode } = useAuth();
  const podeEditar = pode("rh_treinamentos.editar");
  const router = useRouter();
  const [novo, setNovo] = useState(0);
  const [config, setConfig] = useState(false);
  const resumo = useQuery({ queryKey: ["trn", "resumo"], queryFn: () => api.get<ResumoTrn>("/rh/treinamentos/resumo") });
  const ind = resumo.data?.indicadores;

  return (
    <>
      <PageHeader
        titulo="Treinamentos"
        descricao="Cursos internos, quem precisa fazer, provas e certificados."
        icone={GraduationCap}
        migalhas={[{ label: "RH", href: "/rh" }, { label: "Treinamentos" }]}
        acoes={
          podeEditar && (
            <>
              <Button variant="outline" onClick={() => setConfig(true)}><Settings /> Avisos</Button>
              <Button onClick={() => setNovo((n) => n + 1)}><Plus /> Novo curso</Button>
            </>
          )
        }
      />
      <div className="mb-6 grid gap-3 sm:grid-cols-2 xl:grid-cols-5">
        <Stat rotulo="Cursos publicados" valor={ind?.cursos_ativos ?? "—"} icone={GraduationCap} tom="brand" />
        <Stat rotulo="Obrigatórios pendentes" valor={ind?.pendentes_obrigatorios ?? "—"} sub={ind ? `${ind.pessoas_com_pendencia} pessoa(s)` : undefined} icone={Hourglass} tom="warning" />
        <Stat rotulo="Atrasados" valor={ind?.atrasados ?? "—"} sub="prazo vencido" icone={AlarmClock} tom={ind?.atrasados ? "danger" : undefined} />
        <Stat rotulo="Concluídos em 12 meses" valor={ind?.concluidos_12_meses ?? "—"} sub="certificados emitidos" icone={Trophy} tom="success" />
        <Stat rotulo="Vencem em 30 dias" valor={ind?.vencendo_30_dias ?? "—"} sub="precisarão refazer" icone={CalendarX2} />
      </div>

      <Tabs defaultValue="cursos">
        <TabsList>
          <TabsTrigger value="cursos">Cursos</TabsTrigger>
          <TabsTrigger value="relatorio">Quem fez e quem falta</TabsTrigger>
        </TabsList>
        <TabsContent value="cursos" className="mt-4">
          <Cursos podeEditar={podeEditar} onNovo={() => setNovo((n) => n + 1)} onAbrir={(id) => router.push(`/rh/treinamentos/${id}`)} />
        </TabsContent>
        <TabsContent value="relatorio" className="mt-4">
          <Relatorio podeEditar={podeEditar} />
        </TabsContent>
      </Tabs>

      {novo > 0 && <CursoDialog key={novo} open onOpenChange={(o) => !o && setNovo(0)} onSalvo={(c) => router.push(`/rh/treinamentos/${c.id}`)} />}
      {config && <ConfigDialog onClose={() => setConfig(false)} />}
    </>
  );
}

function Cursos({ podeEditar, onNovo, onAbrir }: { podeEditar: boolean; onNovo: () => void; onAbrir: (id: number) => void }) {
  const [busca, setBusca] = useState("");
  const [situacao, setSituacao] = useState<Situacao>("todos");
  const q = useQuery({
    queryKey: ["trn", "cursos", busca, situacao],
    queryFn: () => api.get<CursoOut[]>("/rh/treinamentos/cursos", { busca, situacao: situacao === "todos" ? undefined : situacao }),
  });
  const cursos = q.data ?? [];
  return (
    <TableCard>
      <Toolbar>
        <div className="flex flex-col gap-2 sm:flex-row sm:items-center">
          <SearchInput value={busca} onChange={setBusca} placeholder="Buscar curso ou categoria…" />
          <Segmented value={situacao} onChange={setSituacao} opcoes={[{ value: "todos", label: "Todos" }, { value: "ativos", label: "Publicados" }, { value: "rascunhos", label: "Rascunhos" }]} />
        </div>
        {podeEditar && <Button onClick={onNovo}><Plus /> Novo curso</Button>}
      </Toolbar>
      {q.isLoading ? (
        <TableSkeleton />
      ) : cursos.length === 0 ? (
        <EmptyState
          icone={GraduationCap}
          titulo={busca || situacao !== "todos" ? "Nenhum curso encontrado" : "Nenhum curso ainda"}
          descricao="Monte um curso com aulas (texto, vídeo, arquivos), quiz, prova final e certificado. Marque como obrigatório para matricular a equipe sozinho."
          acao={podeEditar && !busca && <Button onClick={onNovo}><Plus /> Criar o primeiro curso</Button>}
        />
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="border-b bg-muted/40 text-left text-xs text-muted-foreground">
              <tr>
                <th className="px-4 py-2.5 font-medium">Curso</th>
                <th className="px-3 py-2.5 font-medium">Situação</th>
                <th className="px-3 py-2.5 font-medium">Conteúdo</th>
                <th className="px-3 py-2.5 text-right font-medium">Matriculados</th>
                <th className="px-3 py-2.5 text-right font-medium">Concluíram</th>
                <th className="px-3 py-2.5 text-right font-medium">Pendentes</th>
              </tr>
            </thead>
            <tbody className="divide-y">
              {cursos.map((c) => (
                <tr key={c.id} className={linhaClicavel} onClick={() => onAbrir(c.id)}>
                  <td className="px-4 py-3">
                    <p className="font-medium">{c.titulo}</p>
                    <p className="text-xs text-muted-foreground">{[c.categoria, cargaHoraria(c.carga_horaria_min)].filter(Boolean).join(" · ")}</p>
                  </td>
                  <td className="px-3 py-3">
                    <div className="flex flex-wrap gap-1">
                      <Pill tom={c.ativo ? "success" : "neutral"}>{c.ativo ? "Publicado" : "Rascunho"}</Pill>
                      {c.obrigatorio && <Pill tom="warning">{c.cargos_nomes.length ? `Obrigatório: ${c.cargos_nomes.join(", ")}` : "Obrigatório para todos"}</Pill>}
                    </div>
                  </td>
                  <td className="px-3 py-3 text-xs text-muted-foreground">
                    {c.n_aulas} aula(s) · {c.n_banco ? `prova com ${c.n_banco} questões` : "sem prova"}
                    {c.validade_meses ? ` · vale ${c.validade_meses} meses` : ""}
                  </td>
                  <td className="px-3 py-3 text-right tabular-nums">{c.matriculados}</td>
                  <td className="px-3 py-3 text-right tabular-nums text-success-ink">{c.aprovados}</td>
                  <td className="px-3 py-3 text-right tabular-nums">
                    {c.pendentes}
                    {c.atrasados > 0 && <span className="ml-1 text-xs text-danger-ink">({c.atrasados} atrasado{c.atrasados > 1 ? "s" : ""})</span>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </TableCard>
  );
}

function Relatorio({ podeEditar }: { podeEditar: boolean }) {
  const qc = useQueryClient();
  const [filtro, setFiltro] = useState<FiltroRel>("pendente");
  const [cursoId, setCursoId] = useState("");
  const [busca, setBusca] = useState("");
  const cursos = useQuery({ queryKey: ["trn", "cursos", "", "todos"], queryFn: () => api.get<CursoOut[]>("/rh/treinamentos/cursos") });
  const params = { situacao: filtro === "todos" ? undefined : filtro, curso_id: cursoId || undefined, busca: busca || undefined };
  const q = useQuery({ queryKey: ["trn", "relatorio", params], queryFn: () => api.get<MatriculaOut[]>("/rh/treinamentos/relatorio", params) });
  const linhas = useMemo(() => q.data ?? [], [q.data]);
  const [baixando, setBaixando] = useState(false);
  return (
    <TableCard>
      <Toolbar>
        <div className="flex flex-col gap-2 lg:flex-row lg:items-center">
          <SearchInput value={busca} onChange={setBusca} placeholder="Buscar pessoa ou curso…" className="sm:w-64" />
          <NativeSelect value={cursoId} onChange={(e) => setCursoId(e.target.value)} className="sm:w-56">
            <option value="">Todos os cursos</option>
            {(cursos.data ?? []).map((c) => (
              <option key={c.id} value={c.id}>{c.titulo}</option>
            ))}
          </NativeSelect>
          <Segmented
            value={filtro}
            onChange={setFiltro}
            opcoes={[
              { value: "pendente", label: "Pendentes" },
              { value: "atrasado", label: "Atrasados", tom: "danger" },
              { value: "concluido", label: "Concluídos", tom: "success" },
              { value: "vencendo", label: "Vencem em 30 dias", tom: "warning" },
              { value: "todos", label: "Todos" },
            ]}
          />
        </div>
        <Button
          variant="outline"
          disabled={baixando}
          onClick={async () => {
            setBaixando(true);
            try {
              await baixar("/rh/treinamentos/relatorio.xlsx", { query: params }, "treinamentos.xlsx");
            } catch (e) {
              toast.error((e as Error).message);
            } finally {
              setBaixando(false);
            }
          }}
        >
          <FileSpreadsheet /> Excel
        </Button>
      </Toolbar>
      {q.isLoading ? (
        <TableSkeleton />
      ) : linhas.length === 0 ? (
        <EmptyState icone={ClipboardList} titulo="Nada por aqui" descricao="Nenhuma matrícula com esse filtro." />
      ) : (
        <TabelaMatriculas linhas={linhas} podeEditar={podeEditar} mostrarCurso onMudou={() => qc.invalidateQueries({ queryKey: ["trn"] })} />
      )}
    </TableCard>
  );
}

function ConfigDialog({ onClose }: { onClose: () => void }) {
  const q = useQuery({ queryKey: ["trn", "config"], queryFn: () => api.get<ConfigTrn>("/rh/treinamentos/config") });
  return q.data ? <ConfigForm inicial={q.data} onClose={onClose} /> : null;
}

function ConfigForm({ inicial, onClose }: { inicial: ConfigTrn; onClose: () => void }) {
  const [f, setF] = useState(inicial);
  const [emails, setEmails] = useState(inicial.emails_rh.join("\n"));
  const qc = useQueryClient();
  const salvar = useMutation({
    mutationFn: () => api.put<ConfigTrn>("/rh/treinamentos/config", { ...f, emails_rh: emails.split(/[\n,;]/).map((e) => e.trim()).filter(Boolean) }),
    onSuccess: () => {
      toast.success("Configuração salva.");
      qc.invalidateQueries({ queryKey: ["trn", "config"] });
      onClose();
    },
    onError: (e: Error) => toast.error(e.message),
  });
  return (
    <FormDialog open onOpenChange={(o) => !o && onClose()} titulo="Avisos dos treinamentos" descricao="E-mails que a rotina diária envia." salvando={salvar.isPending} onSubmit={(e) => { e.preventDefault(); salvar.mutate(); }}>
      <div className="grid gap-4">
        <SwitchRow titulo="Boas-vindas ao matricular" descricao="E-mail com o link do curso para quem foi matriculado (obrigatório ou pelo RH).">
          <Switch checked={f.avisar_matricula} onCheckedChange={(v) => setF({ ...f, avisar_matricula: v })} />
        </SwitchRow>
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Lembrar quem não concluiu a cada (dias)" dica="0 = não lembra.">
            <NumeroCampo value={f.lembrete_dias} onChange={(n) => setF({ ...f, lembrete_dias: n })} max={365} />
          </Field>
          <Field label="Avisar antes do prazo (dias)" dica="Também avisa no dia seguinte ao vencimento. 0 = não avisa.">
            <NumeroCampo value={f.aviso_prazo_dias} onChange={(n) => setF({ ...f, aviso_prazo_dias: n })} max={90} />
          </Field>
        </div>
        <Field label="E-mails do RH" dica="Recebem aviso de curso concluído e de tentativas esgotadas. Um por linha.">
          <Textarea value={emails} onChange={(e) => setEmails(e.target.value)} rows={3} />
        </Field>
      </div>
    </FormDialog>
  );
}
