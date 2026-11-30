"use client";

import { useQuery } from "@tanstack/react-query";
import { Palmtree, Plus } from "lucide-react";
import { useSearchParams } from "next/navigation";
import { useState } from "react";

import { PageHeader } from "@/components/mayacorp/page-header";
import { SemAcesso } from "@/components/mayacorp/sem-acesso";
import { DetalhePedidoDialog, PedidoDialog, usePessoasRH } from "@/components/rh_ausencias/comum";
import { FeriasDaPessoa } from "@/components/rh_ausencias/da-pessoa";
import { Calendario, Configuracoes, Pedidos, Saldos, VisaoGeral } from "@/components/rh_ausencias/ferias-abas";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { TipoAusencia } from "@/lib/rh_ausencias";

export default function FeriasPage() {
  const { pode } = useAuth();
  const podeVer = pode("rh_ausencias.ver");
  const podeEditar = pode("rh_ausencias.editar");
  const pedidoUrl = Number(useSearchParams().get("pedido")) || null;
  const [aberto, setAberto] = useState<number | null>(pedidoUrl);
  const [novo, setNovo] = useState(false);
  const [pessoa, setPessoa] = useState<number | null>(null);
  const pessoas = usePessoasRH("/rh/ferias", podeVer);
  const tipos = useQuery({ queryKey: ["rh-aus", "tipos"], queryFn: () => api.get<TipoAusencia[]>("/rh/tipos-ausencia"), enabled: podeVer });
  if (!podeVer) return <SemAcesso titulo="Férias e ausências" />;
  const listaPessoas = pessoas.data ?? [];
  const listaTipos = tipos.data ?? [];

  return (
    <div>
      <PageHeader
        titulo="Férias e ausências"
        descricao="Pedidos, aprovação, saldo de férias e quem está fora."
        icone={Palmtree}
        migalhas={[{ label: "RH", href: "/rh" }, { label: "Férias e ausências" }]}
        acoes={
          podeEditar && (
            <Button onClick={() => setNovo(true)}>
              <Plus /> Registrar ausência
            </Button>
          )
        }
      />
      <Tabs defaultValue="geral">
        <div className="-mx-1 overflow-x-auto px-1">
          <TabsList>
            <TabsTrigger value="geral">Visão geral</TabsTrigger>
            <TabsTrigger value="pedidos">Pedidos</TabsTrigger>
            <TabsTrigger value="calendario">Calendário</TabsTrigger>
            <TabsTrigger value="saldos">Saldo de férias</TabsTrigger>
            <TabsTrigger value="config">Tipos e regras</TabsTrigger>
          </TabsList>
        </div>
        <TabsContent value="geral" className="mt-4">
          <VisaoGeral onAbrir={setAberto} />
        </TabsContent>
        <TabsContent value="pedidos" className="mt-4">
          <Pedidos pessoas={listaPessoas} tipos={listaTipos} onAbrir={setAberto} onNovo={() => setNovo(true)} podeEditar={podeEditar} />
        </TabsContent>
        <TabsContent value="calendario" className="mt-4">
          <Calendario onAbrir={setAberto} />
        </TabsContent>
        <TabsContent value="saldos" className="mt-4">
          <Saldos onPessoa={setPessoa} />
        </TabsContent>
        <TabsContent value="config" className="mt-4">
          <Configuracoes pessoas={listaPessoas} tipos={listaTipos} podeEditar={podeEditar} />
        </TabsContent>
      </Tabs>

      <PedidoDialog open={novo} onOpenChange={setNovo} tipos={listaTipos.filter((t) => t.ativo)} pessoas={listaPessoas} />
      <DetalhePedidoDialog id={aberto} onOpenChange={(o) => !o && setAberto(null)} modo="rh" substitutos={listaPessoas} />
      <Dialog open={!!pessoa} onOpenChange={(o) => !o && setPessoa(null)}>
        <DialogContent className="max-h-[92dvh] overflow-y-auto sm:max-w-4xl">
          <DialogHeader>
            <DialogTitle>{listaPessoas.find((p) => p.id === pessoa)?.nome ?? "Colaborador"}</DialogTitle>
          </DialogHeader>
          {pessoa && <FeriasDaPessoa usuarioId={pessoa} />}
        </DialogContent>
      </Dialog>
    </div>
  );
}
