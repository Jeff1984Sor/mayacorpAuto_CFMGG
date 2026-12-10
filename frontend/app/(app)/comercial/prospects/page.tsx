"use client";

// Comercial › Prospects: indicadores e gráficos do período (recolhíveis, clicáveis = filtram a lista), lista ⇄ kanban
// (a escolha fica nas preferências do usuário) e o cadastro de prospects.

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertCircle,
  Building,
  ChevronDown,
  Clock,
  Columns3,
  Download,
  Plus,
  Target,
  User,
  X,
} from "lucide-react";
import { useRouter } from "next/navigation";
import { useMemo, useState } from "react";
import { toast } from "sonner";

import { FaixaKpis, EvolucaoMensal, FunilEtapas, PeriodoSelect, PorOrigem, PorResponsavel, rotuloPeriodo } from "@/components/crm/graficos";
import { Kanban, type ColunaKanban } from "@/components/crm/kanban";
import { OportunidadeDialog, PerderDialog, useInvalidarCrm } from "@/components/crm/oportunidade";
import { NovoProspectDialog } from "@/components/crm/prospect-form";
import { Mono } from "@/components/mayacorp/brand";
import { ConfirmDialog } from "@/components/mayacorp/confirm-dialog";
import { Pagination, SearchInput, Segmented, TableCard, TableSkeleton, Toolbar, linhaClicavel } from "@/components/mayacorp/data-table";
import { EmptyState } from "@/components/mayacorp/empty-state";
import { NativeSelect } from "@/components/mayacorp/form";
import { PageHeader } from "@/components/mayacorp/page-header";
import { Pill } from "@/components/mayacorp/status-badge";
import { UserAvatar } from "@/components/mayacorp/user-avatar";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { api, baixar } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { type Oportunidade, type Periodo, type ProspectResumo, queryPeriodo, useCrmConfig, useIndicadores, useProfissionais } from "@/lib/crm";
import { data, documento, moeda, moedaCompacta, numero } from "@/lib/format";
import type { UsuarioMe } from "@/lib/types";
import { cn } from "@/lib/utils";

type Situacao = "prospects" | "convertidos" | "todos";
type Visao = "lista" | "kanban";
const POR_PAGINA = 25;

export default function ProspectsPage() {
  const router = useRouter();
  const qc = useQueryClient();
  const { pode, usuario } = useAuth();
  const cfg = useCrmConfig();
  const pessoas = useProfissionais();
  const invalidar = useInvalidarCrm();
  const [periodo, setPeriodo] = useState<Periodo>({ preset: "mes" });
  const [graficos, setGraficos] = useState(true);
  const [q, setQ] = useState("");
  const [situacao, setSituacao] = useState<Situacao>("prospects");
  const [origem, setOrigem] = useState("");
  const [responsavel, setResponsavel] = useState("");
  const [estagio, setEstagio] = useState("");
  const [pagina, setPagina] = useState(1);
  const [ordem, setOrdem] = useState<Ordem>({ campo: "nome", desc: false });
  const [novo, setNovo] = useState(false);
  const visaoSalva = (usuario?.preferencias?.crm_prospects_visao as Visao | undefined) ?? "lista";
  const [visaoLocal, setVisaoLocal] = useState<Visao | null>(null);
  const visao = visaoLocal ?? visaoSalva;
  const trocarVisao = (v: Visao) => {
    setVisaoLocal(v);
    api
      .put<UsuarioMe>("/auth/me/preferencias", { crm_prospects_visao: v })
      .then((u) => qc.setQueryData(["me"], u))
      .catch(() => {}); // preferência visual: falhar ao salvar não atrapalha
  };

  const filtrosInd = { responsavel_id: responsavel || undefined, origem: origem && origem !== "nao_informada" ? origem : undefined };
  const ind = useIndicadores(periodo, filtrosInd);
  const de = ind.data?.de;
  const ate = ind.data?.ate;
  // no kanban a coluna "Convertido" mostra os convertidos do período: a lista pede "todos"
  const sit: Situacao = visao === "kanban" ? "todos" : situacao;
  const lista = useQuery({
    queryKey: ["crm", "prospects", { q, sit, origem, responsavel, de, ate }],
    queryFn: () =>
      api.get<ProspectResumo[]>("/crm/prospects", {
        q: q || undefined,
        situacao: sit,
        origem: origem || undefined,
        responsavel_id: responsavel || undefined,
        de: sit !== "prospects" ? de : undefined,
        ate: sit !== "prospects" ? ate : undefined,
      }),
    enabled: sit === "prospects" || !!de,
  });
  const itens = useMemo(() => (lista.data ?? []).filter((x) => !estagio || x.estagio === estagio), [lista.data, estagio]);
  const ordenados = useMemo(() => {
    const v = (x: ProspectResumo) => {
      const k = x[ordem.campo];
      return typeof k === "string" && /^-?\d+(\.\d+)?$/.test(k) ? Number(k) : (k ?? "");
    };
    return [...itens].sort((a, b) => {
      const x = v(a);
      const y = v(b);
      const r = typeof x === "number" && typeof y === "number" ? x - y : String(x).localeCompare(String(y), "pt-BR");
      return ordem.desc ? -r : r;
    });
  }, [itens, ordem]);
  const pag = ordenados.slice((pagina - 1) * POR_PAGINA, pagina * POR_PAGINA);

  const etapas = useMemo(() => (cfg.data?.etapas ?? []).filter((e) => e.ativo), [cfg.data]);
  const nomeEstagio = (s: string) =>
    s === "sem_oportunidade" ? "Sem oportunidade" : s === "perdido" ? "Perdido" : s === "convertido" ? "Convertido" : (etapas.find((e) => `etapa:${e.id}` === s)?.nome ?? "—");

  // ------------------------------------------------------------------ kanban: arrastar
  const [mover, setMover] = useState<{ p: ProspectResumo; etapa: number } | null>(null);
  const [converter, setConverter] = useState<ProspectResumo | null>(null);
  const [perder, setPerder] = useState<Oportunidade[] | null>(null);
  const [criarOp, setCriarOp] = useState<{ p: ProspectResumo; etapa: number } | null>(null);
  const moverOp = useMutation({
    mutationFn: ({ p, etapa }: { p: ProspectResumo; etapa: number }) =>
      api.post(`/crm/oportunidades/${p.oportunidade_principal_id}/mover`, { etapa_id: etapa }),
    onSuccess: () => {
      toast.success("Oportunidade movida");
      setMover(null);
      invalidar();
    },
  });
  const converterM = useMutation({
    mutationFn: (p: ProspectResumo) => api.post(`/crm/prospects/${p.id}/converter`, {}),
    onSuccess: (_, p) => {
      toast.success(`${p.nome} agora é cliente`);
      setConverter(null);
      invalidar();
    },
  });
  const aoMover = async (p: ProspectResumo, destino: string) => {
    if (!pode("crm_oportunidades.editar")) return toast.error("Seu perfil de acesso não permite mover oportunidades.");
    if (!p.eh_prospect) return toast.info(`${p.nome} já é cliente.`);
    if (destino === "convertido") {
      if (!pode("crm_prospects.converter")) return toast.error("Seu perfil de acesso não permite converter prospects.");
      return setConverter(p);
    }
    if (destino === "perdido") {
      const abertas = await api.get<Oportunidade[]>("/crm/oportunidades", { tomador_id: p.id, situacao: "aberta" });
      if (!abertas.length) return toast.info("Este prospect não tem oportunidade em aberto para perder.");
      return setPerder(abertas);
    }
    if (destino.startsWith("etapa:")) {
      const etapa = Number(destino.slice(6));
      if (!p.oportunidade_principal_id) return setCriarOp({ p, etapa });
      if (p.oportunidades_abertas > 1) return setMover({ p, etapa });
      moverOp.mutate({ p, etapa });
    }
  };
  const colunas: ColunaKanban<ProspectResumo>[] = useMemo(() => {
    const por = (s: string) => itens.filter((x) => x.estagio === s);
    const tot = (xs: ProspectResumo[]) => (
      <>
        {moedaCompacta(xs.reduce((s, x) => s + Number(x.valor_aberto), 0))} · pond. {moedaCompacta(xs.reduce((s, x) => s + Number(x.ponderado), 0))}
      </>
    );
    return [
      { id: "sem_oportunidade", titulo: "Sem oportunidade", cor: "var(--viz-muted)", itens: por("sem_oportunidade"), bloqueada: true },
      ...etapas.map((e) => ({ id: `etapa:${e.id}`, titulo: `${e.nome} · ${e.probabilidade}%`, cor: e.cor, itens: por(`etapa:${e.id}`), sub: tot(por(`etapa:${e.id}`)) })),
      { id: "convertido", titulo: "Convertido no período", cor: "var(--viz-c3)", itens: por("convertido") },
      { id: "perdido", titulo: "Perdido", cor: "var(--viz-c8)", itens: por("perdido") },
    ];
  }, [itens, etapas]);

  const limpar = () => {
    setOrigem("");
    setResponsavel("");
    setEstagio("");
    setPagina(1);
  };
  const temFiltro = !!(origem || responsavel || estagio);
  const nomeResp = (id: string) => pessoas.data?.find((p) => String(p.id) === id)?.nome;

  return (
    <div>
      <PageHeader
        titulo="Prospects"
        descricao="Quem ainda não é cliente: o mesmo cadastro do cliente, com o funil de oportunidades. Convertido, aparece em Clientes."
        icone={Target}
        migalhas={[{ label: "Comercial", href: "/comercial" }, { label: "Prospects" }]}
        acoes={
          <>
            <Button variant="outline" onClick={() => baixar("/crm/indicadores/excel", { query: { ...queryPeriodo(periodo), ...filtrosInd } }, "comercial.xlsx")}>
              <Download /> Excel
            </Button>
            {pode("crm_prospects.editar") && (
              <Button onClick={() => setNovo(true)}>
                <Plus /> Novo prospect
              </Button>
            )}
          </>
        }
      />

      {/* ------------------------------------------------------------ período + indicadores */}
      <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
        <PeriodoSelect valor={periodo} onChange={(p) => (setPeriodo(p), setPagina(1))} />
        <div className="flex items-center gap-3">
          {ind.data && <span className="hidden text-xs text-muted-foreground md:inline">{rotuloPeriodo(ind.data)}</span>}
          <Button variant="ghost" size="sm" onClick={() => setGraficos((g) => !g)} aria-expanded={graficos}>
            <ChevronDown className={cn("transition-transform", !graficos && "-rotate-90")} /> {graficos ? "Recolher gráficos" : "Mostrar gráficos"}
          </Button>
        </div>
      </div>
      {graficos && (
        <div className="mb-6 space-y-4">
          {ind.isPending || !ind.data ? (
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
              {Array.from({ length: 6 }).map((_, i) => (
                <Skeleton key={i} className="h-28 rounded-2xl" />
              ))}
            </div>
          ) : (
            <>
              <FaixaKpis ind={ind.data} />
              <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
                <EvolucaoMensal
                  ind={ind.data}
                  onMes={(m) => {
                    const [a, mm] = m.split("-").map(Number);
                    const fim = new Date(a, mm, 0).getDate();
                    setPeriodo({ preset: "personalizado", de: `${m}-01`, ate: `${m}-${String(fim).padStart(2, "0")}` });
                    setSituacao("convertidos");
                    if (visao === "kanban") trocarVisao("lista");
                  }}
                />
                <PorOrigem ind={ind.data} sel={origem || null} onOrigem={(o) => (setOrigem(origem === o ? "" : o), setPagina(1))} />
                <FunilEtapas ind={ind.data} sel={estagio || null} onEtapa={(id) => (setEstagio(estagio === `etapa:${id}` ? "" : `etapa:${id}`), setPagina(1))} />
                <PorResponsavel
                  ind={ind.data}
                  sel={responsavel ? Number(responsavel) : null}
                  onResponsavel={(id) => (setResponsavel(responsavel === String(id) ? "" : String(id)), setPagina(1))}
                />
                <ListasDoPeriodo ind={ind.data} onAbrir={(id) => router.push(`/comercial/prospects/${id}`)} />
              </div>
            </>
          )}
        </div>
      )}

      {/* ------------------------------------------------------------ lista / kanban */}
      <TableCard className={cn(visao === "kanban" && "overflow-visible")}>
        <Toolbar>
          <SearchInput value={q} onChange={(v) => (setQ(v), setPagina(1))} placeholder="Nome ou CPF/CNPJ" />
          {visao === "lista" && (
            <Segmented
              value={situacao}
              onChange={(v) => (setSituacao(v), setPagina(1))}
              opcoes={[
                { value: "prospects", label: "Prospects" },
                { value: "convertidos", label: "Convertidos no período", tom: "success" },
                { value: "todos", label: "Todos" },
              ]}
            />
          )}
          <NativeSelect className="h-8 w-40" aria-label="Origem" value={origem} onChange={(e) => (setOrigem(e.target.value), setPagina(1))}>
            <option value="">Todas as origens</option>
            {Object.entries(cfg.data?.origens ?? {}).map(([k, v]) => (
              <option key={k} value={k}>
                {v}
              </option>
            ))}
            <option value="nao_informada">Não informada</option>
          </NativeSelect>
          <NativeSelect className="h-8 w-44" aria-label="Responsável" value={responsavel} onChange={(e) => (setResponsavel(e.target.value), setPagina(1))}>
            <option value="">Todos os responsáveis</option>
            {(pessoas.data ?? []).filter((p) => p.ativo).map((p) => (
              <option key={p.id} value={p.id}>
                {p.nome}
              </option>
            ))}
          </NativeSelect>
          <div className="ml-auto">
            <Segmented
              value={visao}
              onChange={trocarVisao}
              opcoes={[
                { value: "lista", label: "Lista" },
                { value: "kanban", label: "Kanban" },
              ]}
            />
          </div>
        </Toolbar>
        {temFiltro && (
          <div className="flex flex-wrap items-center gap-2 border-b px-4 py-2 text-xs">
            <span className="text-muted-foreground">Filtrando:</span>
            {estagio && <Chip onX={() => setEstagio("")}>Estágio: {nomeEstagio(estagio)}</Chip>}
            {origem && <Chip onX={() => setOrigem("")}>Origem: {cfg.data?.origens[origem] ?? "Não informada"}</Chip>}
            {responsavel && <Chip onX={() => setResponsavel("")}>Responsável: {nomeResp(responsavel)}</Chip>}
            <button type="button" className="text-info-ink hover:underline" onClick={limpar}>
              Limpar
            </button>
          </div>
        )}
        {lista.isPending ? (
          <TableSkeleton colunas={6} />
        ) : visao === "kanban" ? (
          <div className="p-3">
            <p className="mb-2 flex items-center gap-1.5 text-xs text-muted-foreground">
              {visao === "kanban" && <Columns3 className="size-3.5" />}A coluna é a etapa da oportunidade aberta mais avançada. Arraste para mover a
              oportunidade principal, converter ou marcar como perdido.
            </p>
            <Kanban
              colunas={colunas}
              chave={(p) => p.id}
              podeArrastar={pode("crm_oportunidades.editar")}
              onMover={(p, destino) => aoMover(p, destino)}
              cartao={(p) => <CartaoProspect p={p} onAbrir={() => router.push(`/comercial/prospects/${p.id}`)} />}
            />
          </div>
        ) : itens.length === 0 ? (
          <EmptyState
            icone={Target}
            titulo={q || temFiltro ? "Nenhum prospect encontrado" : situacao === "convertidos" ? "Ninguém converteu no período" : "Nenhum prospect ainda"}
            descricao={q || temFiltro ? "Ajuste a busca ou os filtros." : "Cadastre quem você está prospectando e acompanhe as oportunidades até virar cliente."}
            acao={
              pode("crm_prospects.editar") &&
              !q &&
              !temFiltro && (
                <Button onClick={() => setNovo(true)}>
                  <Plus /> Cadastrar prospect
                </Button>
              )
            }
          />
        ) : (
          <>
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead className="border-b bg-muted/40 text-left text-xs text-muted-foreground">
                  <tr>
                    <Th ordem={ordem} setOrdem={setOrdem} campo="nome" className="px-4">Prospect</Th>
                    <Th ordem={ordem} setOrdem={setOrdem} campo="estagio">Estágio</Th>
                    <Th ordem={ordem} setOrdem={setOrdem} campo="responsavel_nome" className="hidden md:table-cell">Responsável</Th>
                    <Th ordem={ordem} setOrdem={setOrdem} campo="valor_aberto" className="text-right">Em aberto</Th>
                    <Th ordem={ordem} setOrdem={setOrdem} campo="ponderado" className="hidden text-right lg:table-cell">Ponderado</Th>
                    <Th ordem={ordem} setOrdem={setOrdem} campo="proxima_acao_data" className="hidden xl:table-cell">Próxima ação</Th>
                    <Th ordem={ordem} setOrdem={setOrdem} campo="dias_parado" className="hidden text-right sm:table-cell">Parado</Th>
                  </tr>
                </thead>
                <tbody className="divide-y">
                  {pag.map((p) => (
                    <tr key={p.id} className={linhaClicavel} onClick={() => router.push(`/comercial/prospects/${p.id}`)}>
                      <td className="max-w-72 px-4 py-3">
                        <div className="flex items-center gap-3">
                          <div className="grid size-8 shrink-0 place-items-center rounded-lg bg-muted text-muted-foreground">
                            {p.tipo === "PF" ? <User className="size-4" /> : <Building className="size-4" />}
                          </div>
                          <div className="min-w-0">
                            <p className="flex items-center gap-1.5 truncate font-medium">
                              <span className="truncate">{p.nome}</span>
                              {!p.eh_prospect && <Pill tom="success">cliente desde {data(p.convertido_em)}</Pill>}
                            </p>
                            <p className="truncate text-[11px] text-muted-foreground">
                              {p.cpf_cnpj ? <Mono>{documento(p.cpf_cnpj)}</Mono> : (p.email ?? "—")}
                              {p.origem && ` · ${cfg.data?.origens[p.origem] ?? p.origem}`}
                              {p.segmento && ` · ${p.segmento}`}
                            </p>
                          </div>
                        </div>
                      </td>
                      <td className="px-3 py-3">
                        <EstagioPill estagio={p.estagio} nome={nomeEstagio(p.estagio)} cor={etapas.find((e) => `etapa:${e.id}` === p.estagio)?.cor} />
                      </td>
                      <td className="hidden px-3 py-3 md:table-cell">
                        {p.responsavel_nome ? (
                          <span className="inline-flex items-center gap-2">
                            <UserAvatar nome={p.responsavel_nome} className="size-6" textoClassName="text-[10px]" />
                            <span className="truncate">{p.responsavel_nome}</span>
                          </span>
                        ) : (
                          "—"
                        )}
                      </td>
                      <td className="px-3 py-3 text-right whitespace-nowrap">
                        <Mono>{moeda(p.valor_aberto)}</Mono>
                        <p className="text-[11px] text-muted-foreground">{numero(p.oportunidades_abertas)} aberta(s)</p>
                      </td>
                      <td className="hidden px-3 py-3 text-right lg:table-cell">
                        <Mono>{moeda(p.ponderado)}</Mono>
                      </td>
                      <td className="hidden max-w-56 px-3 py-3 xl:table-cell">
                        {p.proxima_acao ? (
                          <span className={cn("block truncate", p.atrasada && "text-danger-ink")}>
                            {p.atrasada && <AlertCircle className="mr-1 inline size-3.5" />}
                            {p.proxima_acao_data && <b className="font-medium">{data(p.proxima_acao_data)} · </b>}
                            {p.proxima_acao}
                          </span>
                        ) : (
                          <span className="text-muted-foreground">—</span>
                        )}
                      </td>
                      <td className="hidden px-3 py-3 text-right text-muted-foreground sm:table-cell">
                        {p.dias_parado != null ? `${p.dias_parado} d` : "—"}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <Pagination pagina={pagina} porPagina={POR_PAGINA} total={ordenados.length} onChange={setPagina} />
          </>
        )}
      </TableCard>

      <NovoProspectDialog open={novo} onClose={() => setNovo(false)} onCriado={(p) => router.push(`/comercial/prospects/${p.id}`)} />
      <ConfirmDialog
        open={!!mover}
        onOpenChange={(o) => !o && setMover(null)}
        titulo="Mover a oportunidade principal?"
        descricao={
          mover &&
          `${mover.p.nome} tem ${mover.p.oportunidades_abertas} oportunidades em aberto. A mais avançada vai para “${nomeEstagio(`etapa:${mover.etapa}`)}”; as outras ficam como estão (mude-as na ficha).`
        }
        confirmar="Mover"
        carregando={moverOp.isPending}
        onConfirm={() => mover && moverOp.mutate(mover)}
      />
      <ConfirmDialog
        open={!!converter}
        onOpenChange={(o) => !o && setConverter(null)}
        titulo={`Converter ${converter?.nome ?? ""} em cliente?`}
        descricao="Ele passa a aparecer em Cadastros › Clientes e em tudo de cliente (contratos, casos, faturas). A data e quem converteu ficam registrados."
        confirmar="Converter em cliente"
        carregando={converterM.isPending}
        onConfirm={() => converter && converterM.mutate(converter)}
      />
      <PerderDialog ops={perder} titulo="Marcar como perdido" onClose={() => setPerder(null)} />
      {criarOp && (
        <OportunidadeDialog
          open
          tomadorId={criarOp.p.id}
          tomadorNome={criarOp.p.nome}
          etapaInicial={criarOp.etapa}
          onClose={() => setCriarOp(null)}
        />
      )}
    </div>
  );
}

type Ordem = { campo: keyof ProspectResumo; desc: boolean };

function Th({
  campo,
  children,
  className,
  ordem,
  setOrdem,
}: {
  campo: keyof ProspectResumo;
  children: React.ReactNode;
  className?: string;
  ordem: Ordem;
  setOrdem: React.Dispatch<React.SetStateAction<Ordem>>;
}) {
  return (
    <th className={cn("px-3 py-2.5 font-medium", className)}>
      <button
        type="button"
        className="inline-flex items-center gap-1 hover:text-foreground"
        onClick={() => setOrdem((o) => ({ campo, desc: o.campo === campo ? !o.desc : false }))}
      >
        {children}
        {ordem.campo === campo && <ChevronDown className={cn("size-3 transition-transform", !ordem.desc && "rotate-180")} />}
      </button>
    </th>
  );
}

function Chip({ children, onX }: { children: React.ReactNode; onX: () => void }) {
  return (
    <span className="inline-flex items-center gap-1 rounded-full bg-brand/10 px-2 py-0.5 font-medium text-info-ink">
      {children}
      <button type="button" aria-label="Tirar filtro" onClick={onX} className="hover:text-foreground">
        <X className="size-3" />
      </button>
    </span>
  );
}

function EstagioPill({ estagio, nome, cor }: { estagio: string; nome: string; cor?: string | null }) {
  if (estagio === "convertido") return <Pill tom="success">Convertido</Pill>;
  if (estagio === "perdido") return <Pill tom="danger">Perdido</Pill>;
  if (estagio === "sem_oportunidade") return <Pill>Sem oportunidade</Pill>;
  return (
    <span className="inline-flex items-center gap-1.5 rounded-full px-2 py-0.5 text-xs font-medium ring-1 ring-border">
      <span className="size-2 rounded-full" style={{ background: cor ?? "var(--viz-c1)" }} />
      {nome}
    </span>
  );
}

function CartaoProspect({ p, onAbrir }: { p: ProspectResumo; onAbrir: () => void }) {
  return (
    <button type="button" onClick={onAbrir} className="block w-full rounded-xl border bg-card p-3 text-left shadow-xs transition-shadow hover:shadow-md">
      <div className="flex items-start gap-2">
        <p className="min-w-0 flex-1 text-sm leading-snug font-medium">{p.nome}</p>
        {p.responsavel_nome && <UserAvatar nome={p.responsavel_nome} className="size-6 shrink-0" textoClassName="text-[10px]" />}
      </div>
      <p className="mt-1 text-sm font-semibold num">{moeda(p.valor_aberto)}</p>
      {p.proxima_acao && (
        <p className={cn("mt-1 truncate text-xs", p.atrasada ? "font-medium text-danger-ink" : "text-muted-foreground")}>
          {p.atrasada && <AlertCircle className="mr-1 inline size-3" />}
          {p.proxima_acao_data && `${data(p.proxima_acao_data)} · `}
          {p.proxima_acao}
        </p>
      )}
      <div className="mt-2 flex items-center justify-between text-[11px] text-muted-foreground">
        <span>{p.oportunidades_abertas > 1 ? `${p.oportunidades_abertas} oportunidades` : p.convertido_em ? `cliente desde ${data(p.convertido_em)}` : ""}</span>
        {p.dias_parado != null && (
          <span className={cn("inline-flex items-center gap-1", p.dias_parado > 15 && "text-warning-ink")}>
            <Clock className="size-3" /> {p.dias_parado} d parado
          </span>
        )}
      </div>
    </button>
  );
}

function ListasDoPeriodo({ ind, onAbrir }: { ind: NonNullable<ReturnType<typeof useIndicadores>["data"]>; onAbrir: (id: number) => void }) {
  const [aba, setAba] = useState<"conv" | "ganhas">("conv");
  const conv = ind.convertidos_lista;
  const ganhas = ind.ganhas_lista;
  return (
    <section className="card-surface flex min-w-0 flex-col p-4 sm:p-5 lg:col-span-2">
      <header className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <h3 className="font-semibold">No período</h3>
        <Segmented
          value={aba}
          onChange={setAba}
          opcoes={[
            { value: "conv", label: "Convertidos", contagem: conv.length },
            { value: "ganhas", label: "Ganhas", contagem: ganhas.length },
          ]}
        />
      </header>
      <ul className="max-h-64 divide-y overflow-y-auto text-sm">
        {(aba === "conv" ? conv : ganhas).length === 0 && <li className="py-6 text-center text-muted-foreground">Nada no período.</li>}
        {aba === "conv"
          ? conv.map((c) => (
              <li key={c.id}>
                <button type="button" onClick={() => onAbrir(c.id)} className="flex w-full items-center gap-3 px-1 py-2 text-left hover:bg-accent/50">
                  <span className="min-w-0 flex-1 truncate font-medium">{c.nome}</span>
                  <span className="text-xs text-muted-foreground">{c.responsavel ?? ""}</span>
                  <span className="text-xs num">{data(c.convertido_em)}</span>
                </button>
              </li>
            ))
          : ganhas.map((g) => (
              <li key={g.id}>
                <button type="button" onClick={() => onAbrir(g.tomador_id)} className="flex w-full items-center gap-3 px-1 py-2 text-left hover:bg-accent/50">
                  <span className="min-w-0 flex-1 truncate">
                    <b className="font-medium">{g.titulo}</b> <span className="text-muted-foreground">· {g.cliente}</span>
                  </span>
                  <span className="text-xs num">{moeda(g.valor_fechado)}</span>
                  <span className="text-xs text-muted-foreground num">{data(g.fechada_em)}</span>
                </button>
              </li>
            ))}
      </ul>
    </section>
  );
}

