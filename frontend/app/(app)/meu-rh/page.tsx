"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { IdCard } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { PageHeader } from "@/components/mayacorp/page-header";
import { UserAvatar } from "@/components/mayacorp/user-avatar";
import { Dado, Secao } from "@/components/rh/comum";
import { DocumentosColaborador } from "@/components/rh/documentos";
import { EmergenciaSecao } from "@/components/rh/emergencia";
import { MEU_RH_EXTRAS } from "@/components/rh/meu-rh-extras";
import { RecibosColaborador } from "@/components/rh/recibos";
import { Skeleton } from "@/components/ui/skeleton";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { api } from "@/lib/api";
import { data } from "@/lib/format";
import { useRecursos } from "@/lib/recursos";
import { type Colaborador, ROTULO_CONTRATO } from "@/lib/rh";

/** Portal do colaborador: os próprios dados (leitura), emergência (editável), recibos, documentos e as seções dos outros módulos. */
export default function MeuRHPage() {
  const qc = useQueryClient();
  const [aba, setAba] = useState("dados");
  const tem = useRecursos();
  const extras = MEU_RH_EXTRAS.filter((e) => tem(e.recurso)); // só as seções dos módulos do plano
  const q = useQuery({
    queryKey: ["rh", "eu"],
    queryFn: () => api.get<Colaborador>("/rh/eu"),
  });
  const salvar = useMutation({
    mutationFn: (d: {
      contatos: unknown[];
      alergias: string | null;
      reside_sozinho: string | null;
    }) => api.put<Colaborador>("/rh/eu/emergencia", d),
    onSuccess: (c) => {
      toast.success("Dados de emergência salvos.");
      qc.setQueryData(["rh", "eu"], c);
    },
  });
  const c = q.data;
  const endereco = c
    ? [
        c.logradouro &&
          `${c.logradouro}${c.numero_endereco ? `, ${c.numero_endereco}` : ""}`,
        c.complemento,
        c.bairro,
        c.cidade && `${c.cidade}${c.uf ? `/${c.uf}` : ""}`,
      ]
        .filter(Boolean)
        .join(" · ")
    : "";

  return (
    <div className="mx-auto max-w-5xl">
      <PageHeader
        titulo="Meu RH"
        descricao="Seus dados, recibos, ponto, férias, treinamentos, avaliações, benefícios e equipamentos."
        icone={IdCard}
        migalhas={[{ label: "RH" }, { label: "Meu RH" }]}
        analiseIA={false}
      />
      {q.isPending || !c ? (
        <Skeleton className="h-96 rounded-2xl" />
      ) : (
        <Tabs value={aba} onValueChange={(v) => setAba(String(v))}>
          <div className="-mx-1 overflow-x-auto px-1 pb-1">
            <TabsList className="h-auto flex-wrap justify-start">
              <TabsTrigger value="dados">Meus dados</TabsTrigger>
              <TabsTrigger value="recibos">Recibos e documentos</TabsTrigger>
              {extras.map((e) => (
                <TabsTrigger key={e.id} value={e.id}>
                  {e.titulo}
                </TabsTrigger>
              ))}
            </TabsList>
          </div>
          <TabsContent value="dados" className="space-y-4 pt-4">
            <Secao
              titulo="Meus dados"
              descricao="Algo errado? Peça a correção ao RH."
            >
              <div className="mb-4 flex items-center gap-3">
                <UserAvatar
                  nome={c.nome}
                  fotoUrl={c.foto_url}
                  className="size-12"
                  textoClassName="text-base"
                />
                <div className="min-w-0">
                  <p className="truncate font-semibold">{c.nome}</p>
                  <p className="truncate text-sm text-muted-foreground">
                    {[c.cargo_nome, c.departamento]
                      .filter(Boolean)
                      .join(" · ") || "—"}
                  </p>
                </div>
              </div>
              <div className="grid gap-x-4 gap-y-3 sm:grid-cols-4">
                <Dado
                  rotulo="E-mail"
                  valor={c.email}
                  className="sm:col-span-2"
                />
                <Dado rotulo="Telefone" valor={c.telefone} />
                <Dado rotulo="CPF" valor={c.cpf} mono />
                <Dado
                  rotulo="Nascimento"
                  valor={c.data_nascimento ? data(c.data_nascimento) : null}
                />
                <Dado
                  rotulo="Admissão"
                  valor={c.data_admissao ? data(c.data_admissao) : null}
                />
                <Dado
                  rotulo="Contrato"
                  valor={
                    c.tipo_contrato ? ROTULO_CONTRATO[c.tipo_contrato] : null
                  }
                />
                <Dado rotulo="Gestor" valor={c.gestor_nome} />
                <Dado rotulo="Jornada" valor={c.jornada} />
                <Dado
                  rotulo="Endereço"
                  valor={endereco}
                  className="sm:col-span-3"
                />
                <Dado rotulo="Chave PIX" valor={c.pix} mono />
                <Dado
                  rotulo="Banco"
                  valor={[
                    c.banco,
                    c.agencia && `ag. ${c.agencia}`,
                    c.conta && `c/c ${c.conta}`,
                  ]
                    .filter(Boolean)
                    .join(" · ")}
                  className="sm:col-span-3"
                />
              </div>
            </Secao>
            <EmergenciaSecao
              dados={{
                contatos: c.contatos,
                alergias: c.alergias,
                reside_sozinho: c.reside_sozinho,
              }}
              podeEditar
              salvando={salvar.isPending}
              onSalvar={(d) => salvar.mutateAsync(d)}
              descricao="Quem o escritório deve avisar numa emergência. Mantenha atualizado."
            />
          </TabsContent>
          <TabsContent value="recibos" className="space-y-4 pt-4">
            {aba === "recibos" && (
              <>
                <RecibosColaborador />
                <DocumentosColaborador />
              </>
            )}
          </TabsContent>
          {extras.map(({ id, titulo, Componente }) => (
            <TabsContent key={id} value={id} className="pt-4">
              {aba === id && (
                <section aria-label={titulo}>
                  <Componente />
                </section>
              )}
            </TabsContent>
          ))}
        </Tabs>
      )}
    </div>
  );
}
