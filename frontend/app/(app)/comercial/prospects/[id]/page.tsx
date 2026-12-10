"use client";

// Ficha do prospect: Dados (o mesmo formulário do cliente + comercial), Oportunidades, Atividades, Propostas e
// Histórico, com o botão "Converter em cliente".

import { useMutation, useQuery } from "@tanstack/react-query";
import { ArrowRight, RotateCcw, Save, Target, UserCheck, XCircle } from "lucide-react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { toast } from "sonner";

import { CadastroAbas, useCadastroCliente } from "@/components/clientes/cadastro-form";
import { LinhaDoTempo, ListaAtividades } from "@/components/crm/atividades";
import { ListaOportunidades } from "@/components/crm/lista-oportunidades";
import { useInvalidarCrm } from "@/components/crm/oportunidade";
import { CamposComerciais, type Comercial, comercialDe, corpoProspect, type ProspectOut } from "@/components/crm/prospect-form";
import { ListaPropostas } from "@/components/crm/propostas";
import { Mono } from "@/components/mayacorp/brand";
import { ConfirmDialog } from "@/components/mayacorp/confirm-dialog";
import { EmptyState } from "@/components/mayacorp/empty-state";
import { PageHeader } from "@/components/mayacorp/page-header";
import { Pill } from "@/components/mayacorp/status-badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useLinkCliente } from "@/lib/contrato";
import type { Oportunidade } from "@/lib/crm";
import { data, documento, moeda } from "@/lib/format";

export default function FichaProspectPage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const { pode, administrador } = useAuth();
  const invalidar = useInvalidarCrm();
  const linkCliente = useLinkCliente();
  const p = useQuery({ queryKey: ["crm", "prospect", id], queryFn: () => api.get<ProspectOut>(`/crm/prospects/${id}`) });
  const ops = useQuery({ queryKey: ["crm", "oportunidades", { tomador: id }], queryFn: () => api.get<Oportunidade[]>("/crm/oportunidades", { tomador_id: id }) });
  const [aba, setAba] = useState("oportunidades");
  const [converter, setConverter] = useState(false);
  const [voltar, setVoltar] = useState(false);
  const [excluir, setExcluir] = useState(false);
  const pr = p.data ?? null;
  const ehProspect = !!pr?.eh_prospect;
  const podeEditar = ehProspect && pode("crm_prospects.editar");
  const cad = useCadastroCliente({ cliente: pr, ativo: !!pr, podeEditar, raiz: "ficha-prospect" });
  const [com, setCom] = useState<Comercial>(comercialDe(null));
  /* eslint-disable react-hooks/set-state-in-effect -- carrega ao abrir */
  useEffect(() => {
    if (pr) setCom(comercialDe(pr));
  }, [pr]);
  /* eslint-enable react-hooks/set-state-in-effect */
  const salvar = useMutation({
    mutationFn: (body: Parameters<typeof corpoProspect>[0]) => api.put<ProspectOut>(`/crm/prospects/${id}`, corpoProspect(body, com)),
    onSuccess: () => {
      toast.success("Prospect atualizado");
      invalidar();
    },
  });
  const salvarComercial = useMutation({
    mutationFn: () => api.put<ProspectOut>(`/crm/prospects/${id}`, { ...pr, ...corpoProspect({} as Parameters<typeof corpoProspect>[0], com) }),
    onSuccess: () => {
      toast.success("Dados comerciais atualizados");
      invalidar();
    },
  });
  const converterM = useMutation({
    mutationFn: () => api.post(`/crm/prospects/${id}/converter`, {}),
    onSuccess: () => {
      toast.success(`${pr?.nome} agora é cliente: já aparece em Cadastros › Clientes.`);
      setConverter(false);
      invalidar();
    },
  });
  const voltarM = useMutation({
    mutationFn: () => api.post(`/crm/prospects/${id}/voltar-a-prospect`),
    onSuccess: () => {
      toast.success("Voltou a ser prospect");
      setVoltar(false);
      invalidar();
    },
  });
  const excluirM = useMutation({
    mutationFn: () => api.del(`/crm/prospects/${id}`),
    onSuccess: () => {
      toast.success("Prospect excluído");
      invalidar();
      router.push("/comercial/prospects");
    },
  });

  if (p.isPending) return <Skeleton className="h-96 rounded-2xl" />;
  if (!pr) return <EmptyState icone={Target} titulo="Prospect não encontrado" />;
  const lista = ops.data ?? [];
  const abertas = lista.filter((o) => o.situacao === "aberta");
  return (
    <div>
      <PageHeader
        titulo={
          <span className="flex flex-wrap items-center gap-2">
            {pr.nome}
            {ehProspect ? <Pill tom="brand">prospect</Pill> : <Pill tom="success">cliente{pr.convertido_em ? ` desde ${data(pr.convertido_em)}` : ""}</Pill>}
            {pr.ativo === false && <Pill>inativo</Pill>}
          </span>
        }
        descricao={
          <>
            {pr.cpf_cnpj && <Mono>{documento(pr.cpf_cnpj)} · </Mono>}
            {pr.prospect_responsavel_nome ? `Responsável: ${pr.prospect_responsavel_nome}` : "Sem responsável comercial"}
            {pr.prospect_desde && ` · no comercial desde ${data(pr.prospect_desde)}`}
            {pr.convertido_por_nome && ` · convertido por ${pr.convertido_por_nome}`}
          </>
        }
        icone={Target}
        migalhas={[{ label: "Comercial", href: "/comercial" }, { label: "Prospects", href: "/comercial/prospects" }, { label: pr.nome }]}
        acoes={
          <>
            {!ehProspect && (
              <Button variant="outline" render={<Link href={pode("clientes.ver") ? `${linkCliente(pr.id)}` : "#"} />}>
                Ficha do cliente <ArrowRight />
              </Button>
            )}
            {!ehProspect && administrador && (
              <Button variant="ghost" onClick={() => setVoltar(true)}>
                <RotateCcw /> Voltar a prospect
              </Button>
            )}
            {ehProspect && pode("crm_prospects.excluir") && lista.length === 0 && (
              <Button variant="ghost" onClick={() => setExcluir(true)}>
                <XCircle /> Excluir
              </Button>
            )}
            {ehProspect && pode("crm_prospects.converter") && (
              <Button onClick={() => setConverter(true)}>
                <UserCheck /> Converter em cliente
              </Button>
            )}
          </>
        }
      />

      <Resumo ops={lista} />

      <Tabs value={aba} onValueChange={(v) => setAba(String(v))}>
        <div className="-mx-1 mb-4 overflow-x-auto px-1">
          <TabsList>
            <TabsTrigger value="oportunidades">Oportunidades {lista.length > 0 && <span className="text-xs text-muted-foreground">{lista.length}</span>}</TabsTrigger>
            <TabsTrigger value="atividades">Atividades</TabsTrigger>
            <TabsTrigger value="propostas">Propostas</TabsTrigger>
            <TabsTrigger value="historico">Histórico</TabsTrigger>
            <TabsTrigger value="dados">Dados</TabsTrigger>
          </TabsList>
        </div>
        <TabsContent value="oportunidades">
          <ListaOportunidades tomadorId={pr.id} tomadorNome={pr.nome} ops={lista} />
        </TabsContent>
        <TabsContent value="atividades">
          <div className="card-surface p-4">
            <ListaAtividades tomadorId={pr.id} oportunidades={abertas} />
          </div>
        </TabsContent>
        <TabsContent value="propostas">
          <div className="card-surface p-4">
            <ListaPropostas tomadorId={pr.id} oportunidades={lista} emails={pr.emails ?? []} />
          </div>
        </TabsContent>
        <TabsContent value="historico">
          <div className="card-surface p-4">
            <LinhaDoTempo tomadorId={pr.id} />
          </div>
        </TabsContent>
        <TabsContent value="dados">
          <div className="card-surface p-4">
            <CamposComerciais v={com} onChange={setCom} desabilitado={!pode("crm_prospects.editar")} />
            {ehProspect ? (
              <form id="ficha-prospect" onSubmit={cad.aoEnviar((body) => salvar.mutate(body))}>
                <CadastroAbas cad={cad} rotuloDados="Cadastro" />
                {podeEditar && (
                  <div className="mt-4 flex justify-end">
                    <Button type="submit" disabled={salvar.isPending}>
                      <Save /> Salvar
                    </Button>
                  </div>
                )}
              </form>
            ) : (
              <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border p-3 text-sm">
                <span className="text-muted-foreground">Já é cliente: o cadastro é editado em Cadastros › Clientes. Aqui ficam só os dados comerciais.</span>
                {pode("crm_prospects.editar") && (
                  <Button size="sm" onClick={() => salvarComercial.mutate()} disabled={salvarComercial.isPending}>
                    <Save /> Salvar dados comerciais
                  </Button>
                )}
              </div>
            )}
          </div>
        </TabsContent>
      </Tabs>

      <ConfirmDialog
        open={converter}
        onOpenChange={setConverter}
        titulo={`Converter ${pr.nome} em cliente?`}
        descricao="Ele sai de Prospects e passa a aparecer em Cadastros › Clientes e em tudo de cliente (contratos, casos, faturas, NFS-e). A data e quem converteu ficam registrados. Nada é cobrado sozinho."
        confirmar="Converter em cliente"
        carregando={converterM.isPending}
        onConfirm={() => converterM.mutate()}
      />
      <ConfirmDialog
        open={voltar}
        onOpenChange={setVoltar}
        titulo="Voltar a prospect?"
        descricao="Só é possível se o cliente não tem contrato, fatura nem nota fiscal. Ele some das telas de cliente."
        confirmar="Voltar a prospect"
        carregando={voltarM.isPending}
        onConfirm={() => voltarM.mutate()}
      />
      <ConfirmDialog
        open={excluir}
        onOpenChange={setExcluir}
        titulo={`Excluir ${pr.nome}?`}
        descricao="O prospect não tem oportunidades. A exclusão não pode ser desfeita."
        confirmar="Excluir"
        destrutivo
        carregando={excluirM.isPending}
        onConfirm={() => excluirM.mutate()}
      />
    </div>
  );
}

function Resumo({ ops }: { ops: Oportunidade[] }) {
  const abertas = ops.filter((o) => o.situacao === "aberta");
  const soma = (xs: Oportunidade[], k: "valor_estimado" | "ponderado" | "valor_fechado") => xs.reduce((s, o) => s + Number(o[k] ?? 0), 0);
  const itens = [
    { r: "Em aberto", v: moeda(soma(abertas, "valor_estimado")), s: `${abertas.length} oportunidade(s)` },
    { r: "Ponderado", v: moeda(soma(abertas, "ponderado")), s: "valor × probabilidade da etapa" },
    { r: "Ganho", v: moeda(soma(ops.filter((o) => o.situacao === "ganha"), "valor_fechado")), s: `${ops.filter((o) => o.situacao === "ganha").length} ganha(s)` },
    { r: "Perdidas", v: String(ops.filter((o) => o.situacao === "perdida").length), s: "nada é apagado" },
  ];
  return (
    <div className="mb-5 grid grid-cols-2 gap-3 lg:grid-cols-4">
      {itens.map((i) => (
        <div key={i.r} className="card-surface p-3.5">
          <p className="text-xs text-muted-foreground">{i.r}</p>
          <p className="mt-1 text-lg font-semibold num">{i.v}</p>
          <p className="text-[11px] text-muted-foreground">{i.s}</p>
        </div>
      ))}
    </div>
  );
}
