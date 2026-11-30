"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Briefcase, CalendarClock, Copy, ExternalLink, FileDown, Hourglass, Plus, UserPlus, Users } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { toast } from "sonner";

import { linhaClicavel, SearchInput, Segmented, TableCard, TableSkeleton, Toolbar } from "@/components/mayacorp/data-table";
import { EmptyState } from "@/components/mayacorp/empty-state";
import { NativeSelect } from "@/components/mayacorp/form";
import { KpiCard } from "@/components/mayacorp/kpi-card";
import { PageHeader } from "@/components/mayacorp/page-header";
import { SemAcesso } from "@/components/mayacorp/sem-acesso";
import { Pill, StatusBadge } from "@/components/mayacorp/status-badge";
import { CandidatoNovoDialog, CandidaturaDialog, TOM_CANDIDATURA, useOpcoesRecrutamento, VagaDialog, vagaForm } from "@/components/rh_ponto/recrutamento";
import { Button } from "@/components/ui/button";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useDebounce } from "@/hooks/use-debounce";
import { api, baixar } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { data as fmtData, dataHora } from "@/lib/format";
import { type CandidatoOut, type ResumoRecrutamento, type StatusVaga, TOM_VAGA, type VagaOut } from "@/lib/rh_ponto";

function PortalLink() {
  const q = useQuery({ queryKey: ["rh-recrut", "portal"], queryFn: () => api.get<{ token: string }>("/rh/recrutamento/portal"), staleTime: Infinity });
  const link = q.data && typeof window !== "undefined" ? `${window.location.origin}/vagas?token=${q.data.token}` : "";
  return (
    <div className="card-surface flex flex-col gap-2 p-3 text-sm sm:flex-row sm:items-center sm:justify-between">
      <div className="min-w-0">
        <p className="font-medium">Portal de vagas (sem login)</p>
        <p className="truncate text-xs text-muted-foreground">Divulgue este link: mostra as vagas abertas e publicadas e recebe currículos em PDF.</p>
      </div>
      <div className="flex shrink-0 gap-2">
        <Button
          variant="outline"
          size="sm"
          disabled={!link}
          onClick={() => navigator.clipboard.writeText(link).then(() => toast.success("Link copiado"), () => toast.error("Não foi possível copiar."))}
        >
          <Copy /> Copiar link
        </Button>
        <Button variant="outline" size="sm" disabled={!link} render={<a href={link} target="_blank" rel="noreferrer" />}>
          <ExternalLink /> Abrir
        </Button>
      </div>
    </div>
  );
}

function AbaVagas({ podeEditar }: { podeEditar: boolean }) {
  const router = useRouter();
  const op = useOpcoesRecrutamento();
  const [status, setStatus] = useState<"" | StatusVaga>("");
  const [nova, setNova] = useState(false);
  const resumo = useQuery({ queryKey: ["rh-recrut", "resumo"], queryFn: () => api.get<ResumoRecrutamento>("/rh/recrutamento/resumo") });
  const vagas = useQuery({ queryKey: ["rh-recrut", "vagas", status], queryFn: () => api.get<VagaOut[]>("/rh/recrutamento/vagas", { status: status || undefined }) });
  const r = resumo.data;
  return (
    <div className="flex flex-col gap-4">
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <KpiCard titulo="Vagas abertas" valor={r?.abertas ?? "—"} icone={Briefcase} carregando={!r} indice={0} />
        <KpiCard titulo="Candidatos no funil" valor={r?.no_funil ?? "—"} icone={Users} carregando={!r} indice={1} />
        <KpiCard titulo="Entrevistas (7 dias)" valor={r?.entrevistas.length ?? "—"} icone={CalendarClock} carregando={!r} indice={2} />
        <KpiCard titulo="Tempo médio de vaga" valor={r?.tempo_medio_dias != null ? `${r.tempo_medio_dias} dias` : "—"} icone={Hourglass} carregando={!r} indice={3} />
      </div>
      <PortalLink />
      {!!r?.entrevistas.length && (
        <TableCard>
          <div className="border-b px-4 py-2.5 text-sm font-semibold">Próximas entrevistas</div>
          <div className="divide-y">
            {r.entrevistas.map((e) => (
              <div key={e.id} className="px-4 py-2 text-sm">
                <strong>{dataHora(e.data_hora)}</strong> · {e.candidato} · {e.vaga}
                <span className="text-muted-foreground">{[e.entrevistador, e.local_ou_link].filter(Boolean).map((x) => ` · ${x}`)}</span>
              </div>
            ))}
          </div>
        </TableCard>
      )}
      <TableCard>
        <Toolbar>
          <Segmented
            value={status}
            onChange={setStatus}
            opcoes={[
              { value: "", label: "Todas" },
              { value: "aberta", label: "Abertas" },
              { value: "rascunho", label: "Rascunho" },
              { value: "pausada", label: "Pausadas" },
              { value: "encerrada", label: "Encerradas" },
            ]}
          />
          {podeEditar && (
            <Button size="sm" onClick={() => setNova(true)}>
              <Plus /> Nova vaga
            </Button>
          )}
        </Toolbar>
        {!vagas.data ? (
          <TableSkeleton colunas={6} />
        ) : vagas.data.length === 0 ? (
          <EmptyState
            icone={Briefcase}
            titulo="Nenhuma vaga"
            descricao="Cadastre a vaga, abra e divulgue o link do portal."
            acao={
              podeEditar && (
                <Button onClick={() => setNova(true)}>
                  <Plus /> Nova vaga
                </Button>
              )
            }
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[760px] text-sm">
              <thead className="border-b bg-muted/40 text-left text-xs text-muted-foreground">
                <tr>
                  <th className="px-4 py-2.5 font-medium">Vaga</th>
                  <th className="px-3 py-2.5 font-medium">Situação</th>
                  <th className="px-3 py-2.5 text-right font-medium">No funil</th>
                  <th className="px-3 py-2.5 text-right font-medium">Candidaturas</th>
                  <th className="px-3 py-2.5 text-right font-medium">Contratados</th>
                  <th className="px-3 py-2.5 text-right font-medium">Dias aberta</th>
                </tr>
              </thead>
              <tbody className="divide-y">
                {vagas.data.map((v) => (
                  <tr key={v.id} className={linhaClicavel} onClick={() => router.push(`/rh/recrutamento/${v.id}`)}>
                    <td className="px-4 py-2.5">
                      <Link href={`/rh/recrutamento/${v.id}`} className="font-medium hover:underline" onClick={(e) => e.stopPropagation()}>
                        {v.titulo}
                      </Link>
                      <p className="text-[11px] text-muted-foreground">
                        {[v.cargo, op.data?.modalidades[v.modalidade], op.data?.tipos_contrato[v.tipo_contrato], v.cidade].filter(Boolean).join(" · ")}
                        {!v.publica && " · fora do portal"}
                      </p>
                    </td>
                    <td className="px-3 py-2.5">
                      <StatusBadge label={op.data?.status_vaga[v.status] ?? v.status} tom={TOM_VAGA[v.status]} />
                    </td>
                    <td className="px-3 py-2.5 text-right tabular-nums">{v.em_processo}</td>
                    <td className="px-3 py-2.5 text-right tabular-nums">{v.total_candidaturas}</td>
                    <td className="px-3 py-2.5 text-right tabular-nums">
                      {v.contratados}/{v.quantidade}
                    </td>
                    <td className="px-3 py-2.5 text-right tabular-nums">{v.aberta_em ? v.dias_aberta : "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </TableCard>
      <VagaDialog vaga={nova ? vagaForm(null) : null} onClose={() => setNova(false)} />
    </div>
  );
}

function AbaTalentos({ podeEditar }: { podeEditar: boolean }) {
  const qc = useQueryClient();
  const [q, setQ] = useState("");
  const busca = useDebounce(q, 300);
  const [novo, setNovo] = useState(false);
  const [aberta, setAberta] = useState<number | null>(null);
  const [vagaPara, setVagaPara] = useState<Record<number, string>>({});
  const lista = useQuery({ queryKey: ["rh-recrut", "candidatos", busca], queryFn: () => api.get<CandidatoOut[]>("/rh/recrutamento/candidatos", { q: busca || undefined }) });
  const abertas = useQuery({ queryKey: ["rh-recrut", "vagas", "aberta"], queryFn: () => api.get<VagaOut[]>("/rh/recrutamento/vagas", { status: "aberta" }) });
  const adicionar = useMutation({
    mutationFn: ({ candidato_id, vaga_id }: { candidato_id: number; vaga_id: number }) => api.post<{ id: number }>("/rh/recrutamento/candidaturas", { candidato_id, vaga_id }),
    onSuccess: (r) => {
      toast.success("Adicionado à vaga");
      qc.invalidateQueries({ queryKey: ["rh-recrut"] });
      setAberta(r.id);
    },
  });
  const itens = lista.data ?? [];
  return (
    <TableCard>
      <Toolbar>
        <SearchInput value={q} onChange={setQ} placeholder="Nome, e-mail, cidade ou OAB" />
        <div className="flex gap-2">
          <Button variant="outline" size="sm" onClick={() => baixar("/rh/recrutamento/exportar", {}, "candidaturas.xlsx").catch(() => toast.error("Não foi possível exportar."))}>
            <FileDown /> Exportar
          </Button>
          {podeEditar && (
            <Button size="sm" onClick={() => setNovo(true)}>
              <UserPlus /> Novo candidato
            </Button>
          )}
        </div>
      </Toolbar>
      {lista.isPending ? (
        <TableSkeleton colunas={4} />
      ) : itens.length === 0 ? (
        <EmptyState icone={Users} titulo={busca ? "Ninguém encontrado" : "Banco de talentos vazio"} descricao="Quem se candidata pelo portal ou é cadastrado pelo RH fica aqui." />
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[820px] text-sm">
            <thead className="border-b bg-muted/40 text-left text-xs text-muted-foreground">
              <tr>
                <th className="px-4 py-2.5 font-medium">Candidato</th>
                <th className="px-3 py-2.5 font-medium">Contato</th>
                <th className="px-3 py-2.5 font-medium">Candidaturas</th>
                <th className="px-3 py-2.5 font-medium">Cadastro</th>
                {podeEditar && <th className="px-3 py-2.5 font-medium">Colocar em vaga</th>}
              </tr>
            </thead>
            <tbody className="divide-y">
              {itens.map((c) => (
                <tr key={c.id}>
                  <td className="px-4 py-2.5">
                    <p className="font-medium">{c.nome}</p>
                    <p className="text-[11px] text-muted-foreground">{[c.cidade, c.oab && `OAB ${c.oab}`, c.tem_curriculo && "com currículo"].filter(Boolean).join(" · ")}</p>
                  </td>
                  <td className="px-3 py-2.5 text-xs">
                    <p>{c.email}</p>
                    {c.telefone && <p className="text-muted-foreground">{c.telefone}</p>}
                  </td>
                  <td className="px-3 py-2.5">
                    <div className="flex flex-wrap gap-1">
                      {c.candidaturas.map((k) => (
                        <button key={k.id} type="button" onClick={() => setAberta(k.id)}>
                          <Pill tom={TOM_CANDIDATURA[k.status]}>{k.vaga}</Pill>
                        </button>
                      ))}
                      {c.candidaturas.length === 0 && <span className="text-xs text-muted-foreground">—</span>}
                    </div>
                  </td>
                  <td className="px-3 py-2.5 text-xs text-muted-foreground">{fmtData(c.criado_em)}</td>
                  {podeEditar && (
                    <td className="px-3 py-2.5">
                      <div className="flex gap-1">
                        <NativeSelect aria-label={`Vaga para ${c.nome}`} className="h-8 w-44 text-xs" value={vagaPara[c.id] ?? ""} onChange={(e) => setVagaPara({ ...vagaPara, [c.id]: e.target.value })}>
                          <option value="">Vaga…</option>
                          {abertas.data
                            ?.filter((v) => !c.candidaturas.some((k) => k.vaga_id === v.id))
                            .map((v) => (
                              <option key={v.id} value={v.id}>
                                {v.titulo}
                              </option>
                            ))}
                        </NativeSelect>
                        <Button size="sm" variant="outline" disabled={!vagaPara[c.id] || adicionar.isPending} onClick={() => adicionar.mutate({ candidato_id: c.id, vaga_id: Number(vagaPara[c.id]) })}>
                          <Plus />
                        </Button>
                      </div>
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <CandidatoNovoDialog aberto={novo} onOpenChange={setNovo} />
      <CandidaturaDialog id={aberta} onOpenChange={(o) => !o && setAberta(null)} podeEditar={podeEditar} />
    </TableCard>
  );
}

export default function RecrutamentoPage() {
  const { pode } = useAuth();
  if (!pode("rh_recrutamento.ver")) return <SemAcesso />;
  const podeEditar = pode("rh_recrutamento.editar");
  return (
    <div>
      <PageHeader
        titulo="Recrutamento"
        descricao="Vagas, funil de seleção, entrevistas e banco de talentos."
        icone={Briefcase}
        migalhas={[{ label: "RH", href: "/rh" }, { label: "Recrutamento" }]}
      />
      <Tabs defaultValue="vagas">
        <TabsList className="mb-4">
          <TabsTrigger value="vagas">Vagas</TabsTrigger>
          <TabsTrigger value="talentos">Banco de talentos</TabsTrigger>
        </TabsList>
        <TabsContent value="vagas">
          <AbaVagas podeEditar={podeEditar} />
        </TabsContent>
        <TabsContent value="talentos">
          <AbaTalentos podeEditar={podeEditar} />
        </TabsContent>
      </Tabs>
    </div>
  );
}
