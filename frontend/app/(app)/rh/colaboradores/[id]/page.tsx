"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Camera, Loader2, RotateCcw, UserMinus, Users } from "lucide-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useRef, useState } from "react";
import { toast } from "sonner";

import { EmptyState } from "@/components/mayacorp/empty-state";
import { Field } from "@/components/mayacorp/form";
import { FormDialog } from "@/components/mayacorp/form-dialog";
import { PageHeader } from "@/components/mayacorp/page-header";
import { Pill } from "@/components/mayacorp/status-badge";
import { UserAvatar } from "@/components/mayacorp/user-avatar";
import { ABAS_EXTRAS } from "@/components/rh/abas-extras";
import { useOpcoesRH } from "@/components/rh/comum";
import { DocumentosColaborador } from "@/components/rh/documentos";
import { EmailsColaborador } from "@/components/rh/emails";
import { EmergenciaSecao } from "@/components/rh/emergencia";
import { type Campo, FichaSecao } from "@/components/rh/ficha-secao";
import { RecibosColaborador } from "@/components/rh/recibos";
import { RemuneracaoColaborador } from "@/components/rh/remuneracao";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { Switch } from "@/components/ui/switch";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Input } from "@/components/ui/input";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useRecursos } from "@/lib/recursos";
import { data, moeda } from "@/lib/format";
import { type Colaborador, ROTULO_CONTRATO } from "@/lib/rh";

const UFS = "AC AL AP AM BA CE DF ES GO MA MT MS MG PA PB PR PE PI RJ RN RS RO RR SC SP SE TO".split(" ").map((u) => ({ id: u, nome: u }));

export default function FichaColaboradorPage() {
  const { id } = useParams<{ id: string }>();
  const uid = Number(id);
  const qc = useQueryClient();
  const { pode } = useAuth();
  const podeEditar = pode("rh_colaboradores.editar");
  const tem = useRecursos();
  const abasExtras = ABAS_EXTRAS.filter((a) => pode(a.permissao) && tem(a.recurso));
  const podeExcluir = pode("rh_colaboradores.excluir");
  const veRemuneracao = pode("rh_remuneracao.ver");
  const editaRemuneracao = pode("rh_remuneracao.editar");
  const op = useOpcoesRH();
  const chave = ["rh", "colaborador", uid];
  const q = useQuery({ queryKey: chave, queryFn: () => api.get<Colaborador>(`/rh/colaboradores/${uid}`) });
  const [aba, setAba] = useState("dados");
  const [desligar, setDesligar] = useState<{ data: string; encerrar: boolean } | null>(null);
  const fotoRef = useRef<HTMLInputElement>(null);

  const atualizar = (c: Colaborador) => {
    qc.setQueryData(chave, c);
    qc.invalidateQueries({ queryKey: ["rh"] });
  };
  const desligarM = useMutation({
    mutationFn: () => api.post<Colaborador>(`/rh/colaboradores/${uid}/desligar`, { data_demissao: desligar!.data, encerrar_pagamentos: desligar!.encerrar }),
    onSuccess: (c) => {
      toast.success(`${c.nome} foi desligado(a).`);
      setDesligar(null);
      atualizar(c);
      qc.invalidateQueries({ queryKey: ["fin"] });
    },
  });
  const reativar = useMutation({
    mutationFn: () => api.post<Colaborador>(`/rh/colaboradores/${uid}/reativar`),
    onSuccess: (c) => {
      toast.success(`${c.nome} voltou à equipe.`);
      atualizar(c);
    },
  });
  const foto = useMutation({
    mutationFn: (f: File) => {
      const fd = new FormData();
      fd.append("arquivo", f);
      return api.post(`/rh/colaboradores/${uid}/foto`, fd);
    },
    onSuccess: () => {
      toast.success("Foto atualizada.");
      qc.invalidateQueries({ queryKey: ["rh"] });
    },
  });
  const emergencia = useMutation({
    mutationFn: (d: { contatos: unknown[]; alergias: string | null; reside_sozinho: string | null }) => api.patch<Colaborador>(`/rh/colaboradores/${uid}`, d),
    onSuccess: (c) => {
      toast.success("Dados de emergência salvos.");
      atualizar(c);
    },
  });

  if (q.isPending) return <Skeleton className="h-96 rounded-2xl" />;
  const c = q.data;
  if (!c)
    return (
      <EmptyState
        icone={Users}
        titulo="Colaborador não encontrado"
        acao={<Button variant="outline" render={<Link href="/rh/colaboradores" />}>Voltar</Button>}
      />
    );

  const opcoes = op.data;
  const pessoais: Campo[] = [
    { k: "nome", label: "Nome completo", span: 3 },
    { k: "email", label: "E-mail", tipo: "email", span: 3, desabilitado: !c.pode_alterar_email, dica: c.pode_alterar_email ? undefined : "É o login: troca em Configurações › Usuários." },
    { k: "cpf", label: "CPF", mono: true },
    { k: "rg", label: "RG", mono: true },
    { k: "rg_orgao", label: "Órgão emissor" },
    { k: "data_nascimento", label: "Nascimento", tipo: "data" },
    { k: "sexo", label: "Sexo", tipo: "select", opcoes: opcoes?.sexos, dica: "Define o “Caro/Cara” dos e-mails." },
    { k: "estado_civil", label: "Estado civil", tipo: "select", opcoes: opcoes?.estados_civis },
    { k: "nacionalidade", label: "Nacionalidade" },
    { k: "profissao", label: "Profissão" },
    { k: "oab", label: "OAB" },
    { k: "telefone", label: "Telefone" },
    { k: "cep", label: "CEP", mono: true },
    { k: "logradouro", label: "Logradouro", span: 3 },
    { k: "numero_endereco", label: "Número", span: 1 },
    { k: "complemento", label: "Complemento" },
    { k: "bairro", label: "Bairro" },
    { k: "cidade", label: "Cidade" },
    { k: "uf", label: "UF", tipo: "select", opcoes: UFS, span: 1 },
  ];
  const contrato: Campo[] = [
    { k: "cargo_id", label: "Categoria do profissional", tipo: "select", opcoes: opcoes?.cargos, exibir: (x) => x.cargo_nome },
    { k: "departamento", label: "Departamento" },
    { k: "tipo_contrato", label: "Tipo de contrato", tipo: "select", opcoes: opcoes?.tipos_contrato },
    { k: "data_admissao", label: "Admissão", tipo: "data" },
    { k: "jornada", label: "Jornada", dica: "Ex.: 44h semanais, 9h às 18h" },
    {
      k: "gestor_id",
      label: "Gestor (reporta a)",
      tipo: "select",
      opcoes: opcoes?.pessoas.filter((p) => p.ativo && p.id !== c.id),
      exibir: (x) => x.gestor_nome,
    },
    ...(veRemuneracao ? [{ k: "salario", label: "Salário da ficha", tipo: "moeda", desabilitado: !editaRemuneracao, dica: "Vale só sem item de pagamento mensal." } as Campo] : []),
    { k: "nome_documentos", label: "Nome nos documentos", span: 3, dica: "Em branco, usa o nome do cadastro." },
    { k: "cargo_documentos", label: "Cargo nos documentos", span: 3, dica: "Ex.: Advogado Associado Pleno" },
    { k: "endereco_documentos", label: "Endereço nos documentos", span: 6, dica: "Em branco, é montado a partir do endereço." },
    { k: "observacao", label: "Observação", tipo: "longo", span: 6 },
  ];
  const bancario: Campo[] = [
    { k: "pix", label: "Chave PIX", span: 6, mono: true },
    { k: "banco", label: "Banco" },
    { k: "agencia", label: "Agência", mono: true },
    { k: "conta", label: "Conta", mono: true },
  ];
  const abaRemuneracao = veRemuneracao;

  return (
    <div>
      <PageHeader
        titulo={
          <span className="flex items-center gap-3">
            <span className="group relative">
              <UserAvatar nome={c.nome} fotoUrl={c.foto_url} inativo={!c.ativo} className="size-12" textoClassName="text-base" />
              {podeEditar && (
                <button
                  type="button"
                  onClick={() => fotoRef.current?.click()}
                  className="absolute inset-0 grid place-items-center rounded-full bg-black/40 text-white opacity-0 transition-opacity group-hover:opacity-100"
                  aria-label="Trocar foto"
                >
                  {foto.isPending ? <Loader2 className="size-4 animate-spin" /> : <Camera className="size-4" />}
                </button>
              )}
              <input
                ref={fotoRef}
                type="file"
                accept=".png,.jpg,.jpeg,.webp"
                className="hidden"
                onChange={(e) => e.target.files?.[0] && foto.mutate(e.target.files[0])}
              />
            </span>
            <span className="min-w-0">
              <span className="block truncate">{c.nome}</span>
              <span className="mt-0.5 flex flex-wrap items-center gap-1.5 text-sm font-normal text-muted-foreground">
                {[c.cargo_nome, c.departamento].filter(Boolean).join(" · ") || "Sem categoria"}
                {c.tipo_contrato && <Pill tom="neutral">{ROTULO_CONTRATO[c.tipo_contrato]}</Pill>}
                {c.ativo ? <Pill tom="success">Ativo</Pill> : <Pill tom="neutral">Desligado {c.data_demissao ? `em ${data(c.data_demissao)}` : ""}</Pill>}
                {c.acesso_sistema && <Pill tom="brand">Acessa o sistema</Pill>}
              </span>
            </span>
          </span>
        }
        migalhas={[{ label: "RH" }, { label: "Colaboradores", href: "/rh/colaboradores" }, { label: c.nome }]}
        acoes={
          podeEditar &&
          (c.ativo ? (
            <Button variant="outline" onClick={() => setDesligar({ data: new Date().toLocaleDateString("sv-SE"), encerrar: editaRemuneracao })}>
              <UserMinus /> Desligar
            </Button>
          ) : (
            <Button variant="outline" disabled={reativar.isPending} onClick={() => reativar.mutate()}>
              <RotateCcw /> Reativar
            </Button>
          ))
        }
      />

      <Tabs value={aba} onValueChange={(v) => setAba(String(v))}>
        <div className="overflow-x-auto">
          <TabsList className="h-auto flex-wrap justify-start">
            <TabsTrigger value="dados">Dados pessoais</TabsTrigger>
            <TabsTrigger value="contrato">Contrato</TabsTrigger>
            <TabsTrigger value="bancario">Bancário</TabsTrigger>
            <TabsTrigger value="saude">Saúde e emergência</TabsTrigger>
            <TabsTrigger value="documentos">Documentos</TabsTrigger>
            {abaRemuneracao && <TabsTrigger value="remuneracao">Remuneração</TabsTrigger>}
            {abaRemuneracao && <TabsTrigger value="recibos">Recibos</TabsTrigger>}
            {abaRemuneracao && <TabsTrigger value="emails">E-mails</TabsTrigger>}
            {abasExtras.map((a) => (
              <TabsTrigger key={a.id} value={a.id}>
                {a.label}
              </TabsTrigger>
            ))}
          </TabsList>
        </div>
        <TabsContent value="dados" className="pt-4">
          <FichaSecao key={`p-${c.id}`} colaborador={c} titulo="Dados pessoais" campos={pessoais} podeEditar={podeEditar} />
        </TabsContent>
        <TabsContent value="contrato" className="space-y-4 pt-4">
          <FichaSecao
            key={`c-${c.id}`}
            colaborador={c}
            titulo="Contrato"
            campos={contrato}
            podeEditar={podeEditar}
            extraLeitura={
              c.ve_remuneracao && (
                <p className="mt-4 rounded-lg bg-muted/50 p-3 text-sm">
                  Salário atual <strong className="font-mono">{c.salario_atual ? moeda(c.salario_atual) : "—"}</strong> · custo mensal{" "}
                  <strong className="font-mono">{moeda(c.custo_mensal)}</strong>
                  <span className="text-muted-foreground"> (pelos itens de pagamento)</span>
                </p>
              )
            }
          />
          {c.equipe.length > 0 && (
            <div className="card-surface p-4 sm:p-5">
              <h3 className="mb-3 font-semibold">Equipe ({c.equipe.length})</h3>
              <div className="flex flex-wrap gap-2">
                {c.equipe.map((p) => (
                  <Link key={p.id} href={`/rh/colaboradores/${p.id}`} className="flex items-center gap-2 rounded-lg border px-2.5 py-1.5 text-sm hover:bg-accent">
                    <UserAvatar nome={p.nome} fotoUrl={p.foto_url} className="size-6" textoClassName="text-[10px]" />
                    {p.nome}
                  </Link>
                ))}
              </div>
            </div>
          )}
        </TabsContent>
        <TabsContent value="bancario" className="pt-4">
          <FichaSecao key={`b-${c.id}`} colaborador={c} titulo="Dados bancários" descricao="Para os pagamentos e o recibo." campos={bancario} podeEditar={podeEditar} />
        </TabsContent>
        <TabsContent value="saude" className="pt-4">
          <EmergenciaSecao
            dados={{ contatos: c.contatos, alergias: c.alergias, reside_sozinho: c.reside_sozinho }}
            podeEditar={podeEditar}
            salvando={emergencia.isPending}
            onSalvar={(d) => emergencia.mutateAsync(d)}
          />
        </TabsContent>
        <TabsContent value="documentos" className="pt-4">
          <DocumentosColaborador usuarioId={c.id} podeEditar={podeEditar} podeExcluir={podeExcluir} />
        </TabsContent>
        {abaRemuneracao && (
          <>
            <TabsContent value="remuneracao" className="pt-4">
              <RemuneracaoColaborador usuarioId={c.id} podeEditar={editaRemuneracao} />
            </TabsContent>
            <TabsContent value="recibos" className="pt-4">
              <RecibosColaborador usuarioId={c.id} podeEditar={editaRemuneracao} />
            </TabsContent>
            <TabsContent value="emails" className="pt-4">
              <EmailsColaborador usuarioId={c.id} podeEditar={editaRemuneracao} />
            </TabsContent>
          </>
        )}
        {abasExtras.map(({ id: abaId, Componente }) => (
          <TabsContent key={abaId} value={abaId} className="pt-4">
            {aba === abaId && <Componente usuarioId={c.id} />}
          </TabsContent>
        ))}
      </Tabs>

      <FormDialog
        open={!!desligar}
        onOpenChange={(o) => !o && setDesligar(null)}
        titulo={`Desligar ${c.nome}?`}
        descricao="A pessoa sai das listas e do organograma e, se acessa o sistema, perde o login. Dá para reativar depois."
        rotuloSalvar="Desligar"
        salvando={desligarM.isPending}
        onSubmit={(e) => {
          e.preventDefault();
          if (desligar?.data) desligarM.mutate();
        }}
      >
        <div className="space-y-4">
          <Field label="Data do desligamento" obrigatorio>
            <Input type="date" value={desligar?.data ?? ""} onChange={(e) => desligar && setDesligar({ ...desligar, data: e.target.value })} />
          </Field>
          {editaRemuneracao && (
            <label className="flex items-start gap-2 text-sm">
              <Switch checked={desligar?.encerrar ?? false} onCheckedChange={(v) => desligar && setDesligar({ ...desligar, encerrar: v })} />
              <span>
                Encerrar os pagamentos
                <span className="block text-xs text-muted-foreground">
                  Os itens de pagamento ficam inativos e as contas em aberto que vencem depois da data saem de Contas a pagar.
                </span>
              </span>
            </label>
          )}
        </div>
      </FormDialog>
    </div>
  );
}
