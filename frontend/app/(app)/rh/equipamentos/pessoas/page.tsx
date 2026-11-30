"use client";

import { useQuery } from "@tanstack/react-query";
import { Laptop, Users } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useMemo, useState } from "react";

import { SituacaoTermoPill } from "@/components/equipamentos/comum";
import { linhaClicavel, SearchInput, Segmented, TableCard, TableSkeleton, Toolbar } from "@/components/mayacorp/data-table";
import { EmptyState } from "@/components/mayacorp/empty-state";
import { PageHeader } from "@/components/mayacorp/page-header";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";
import type { LinhaPessoa } from "@/lib/equipamentos";
import { moeda } from "@/lib/format";
import { cn } from "@/lib/utils";

type Filtro = "com" | "pendente" | "todos";

export default function EquipamentosPorPessoaPage() {
  const router = useRouter();
  const [q, setQ] = useState("");
  const [filtro, setFiltro] = useState<Filtro>("com");
  const dados = useQuery({
    queryKey: ["equipamentos", "pessoas"],
    queryFn: () => api.get<{ linhas: LinhaPessoa[]; sem_dono: number }>("/equipamentos/pessoas"),
  });
  const linhas = useMemo(() => dados.data?.linhas ?? [], [dados.data]);
  const pendente = (l: LinhaPessoa) => l.qtd > 0 && l.situacao !== "aceito";
  const visiveis = linhas.filter(
    (l) =>
      (filtro === "todos" || (filtro === "com" ? l.qtd > 0 : pendente(l))) &&
      (!q || l.nome.toLowerCase().includes(q.toLowerCase())),
  );

  return (
    <div>
      <PageHeader
        titulo="Equipamentos por pessoa"
        descricao="Quem está com o quê e a situação do termo de responsabilidade de cada um."
        icone={Users}
        migalhas={[{ label: "RH", href: "/rh" }, { label: "Equipamentos", href: "/rh/equipamentos" }, { label: "Por pessoa" }]}
        acoes={
          <Button variant="outline" nativeButton={false} render={<Link href="/rh/equipamentos" />}>
            <Laptop /> Todos os itens
          </Button>
        }
      />
      <TableCard>
        <Toolbar>
          <SearchInput value={q} onChange={setQ} placeholder="Buscar pessoa" />
          <Segmented
            value={filtro}
            onChange={setFiltro}
            opcoes={[
              { value: "com", label: "Com itens", contagem: linhas.filter((l) => l.qtd > 0).length },
              { value: "pendente", label: "Termo pendente", contagem: linhas.filter(pendente).length, tom: "warning" },
              { value: "todos", label: "Todas", contagem: linhas.length },
            ]}
          />
        </Toolbar>
        {dados.isPending ? (
          <TableSkeleton colunas={5} />
        ) : visiveis.length === 0 ? (
          <EmptyState icone={Users} titulo="Ninguém aqui" descricao={q ? "Troque a busca." : "Nenhuma pessoa neste filtro."} />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[720px] text-sm">
              <thead className="border-b bg-muted/40 text-left text-xs text-muted-foreground">
                <tr>
                  <th className="px-4 py-2.5 font-medium">Pessoa</th>
                  <th className="px-3 py-2.5 text-right font-medium">Itens</th>
                  <th className="px-3 py-2.5 text-right font-medium">Valor</th>
                  <th className="px-3 py-2.5 text-right font-medium">Sem foto</th>
                  <th className="px-3 py-2.5 font-medium">Termo</th>
                </tr>
              </thead>
              <tbody className="divide-y">
                {visiveis.map((l) => (
                  <tr
                    key={l.usuario_id}
                    className={cn(linhaClicavel, !l.ativo && "opacity-70")}
                    onClick={() => router.push(`/rh/equipamentos/pessoas/${l.usuario_id}`)}
                  >
                    <td className="px-4 py-2.5">
                      <p className="font-medium">
                        {l.nome}
                        {!l.ativo && <span className="ml-1 text-xs text-danger">(inativo, ainda com itens)</span>}
                      </p>
                      <p className="text-xs text-muted-foreground">{l.cargo ?? l.email}</p>
                    </td>
                    <td className="px-3 py-2.5 text-right tabular-nums">{l.qtd}</td>
                    <td className="px-3 py-2.5 text-right font-mono tabular-nums">{l.qtd ? moeda(l.total) : "—"}</td>
                    <td className="px-3 py-2.5 text-right tabular-nums">{l.sem_foto || "—"}</td>
                    <td className="px-3 py-2.5">
                      <SituacaoTermoPill situacao={l.situacao} texto={l.situacao_texto} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {!!dados.data?.sem_dono && (
          <div className="border-t px-4 py-3 text-sm text-muted-foreground">
            {dados.data.sem_dono} item(ns) sem ninguém da equipe.{" "}
            <Link href="/rh/equipamentos" className="text-navy underline dark:text-brand">
              Ver na lista
            </Link>
          </div>
        )}
      </TableCard>
    </div>
  );
}
