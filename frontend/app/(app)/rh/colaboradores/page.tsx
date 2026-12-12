"use client";

import { useQuery } from "@tanstack/react-query";
import { Plus, Users } from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { linhaClicavel, SearchInput, Segmented, TableCard, TableSkeleton, Toolbar } from "@/components/mayacorp/data-table";
import { EmptyState } from "@/components/mayacorp/empty-state";
import { NativeSelect } from "@/components/mayacorp/form";
import { PageHeader } from "@/components/mayacorp/page-header";
import { Pill } from "@/components/mayacorp/status-badge";
import { UserAvatar } from "@/components/mayacorp/user-avatar";
import { useOpcoesRH } from "@/components/rh/comum";
import { NovoColaboradorDialog, type NovoColaboradorInicial } from "@/components/rh/novo-colaborador";
import { Button } from "@/components/ui/button";
import { useDebounce } from "@/hooks/use-debounce";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { data } from "@/lib/format";
import { type ColaboradorResumo, ROTULO_CONTRATO } from "@/lib/rh";
import { cn } from "@/lib/utils";

type Situacao = "ativos" | "desligados" | "todos";

export default function ColaboradoresPage() {
  const router = useRouter();
  const { pode } = useAuth();
  const podeEditar = pode("rh_colaboradores.editar");
  const op = useOpcoesRH();
  const [q, setQ] = useState("");
  const busca = useDebounce(q, 300);
  const [situacao, setSituacao] = useState<Situacao>("ativos");
  const [departamento, setDepartamento] = useState("");
  const [cargo, setCargo] = useState("");
  const [contrato, setContrato] = useState("");
  const [novo, setNovo] = useState(false);
  const [inicial, setInicial] = useState<NovoColaboradorInicial | null>(null);
  // ?novo=1&nome=...: candidato contratado no Recrutamento abre o cadastro já preenchido
  /* eslint-disable react-hooks/set-state-in-effect -- lê a URL uma vez ao abrir */
  useEffect(() => {
    const p = new URLSearchParams(window.location.search);
    if (p.get("novo") !== "1") return;
    const campos = ["nome", "email", "telefone", "cargo_id", "departamento", "tipo_contrato", "gestor_id", "data_admissao"] as const;
    setInicial(Object.fromEntries(campos.filter((k) => p.get(k)).map((k) => [k, p.get(k) as string])));
    setNovo(true);
    window.history.replaceState(null, "", window.location.pathname);
  }, []);
  /* eslint-enable react-hooks/set-state-in-effect */
  const lista = useQuery({
    queryKey: ["rh", "colaboradores", busca, situacao, departamento, cargo, contrato],
    queryFn: () =>
      api.get<ColaboradorResumo[]>("/rh/colaboradores", {
        q: busca || undefined,
        situacao,
        departamento: departamento || undefined,
        cargo_id: cargo || undefined,
        tipo_contrato: contrato || undefined,
      }),
  });
  const itens = lista.data ?? [];
  const filtrando = !!(busca || departamento || cargo || contrato);

  return (
    <div>
      <PageHeader
        titulo="Colaboradores"
        descricao="A equipe do escritório: ficha de RH, documentos, remuneração e recibos."
        icone={Users}
        migalhas={[{ label: "RH" }, { label: "Colaboradores" }]}
        acoes={
          podeEditar && (
            <Button onClick={() => setNovo(true)}>
              <Plus /> Novo colaborador
            </Button>
          )
        }
      />
      <TableCard>
        <Toolbar className="flex-wrap">
          <SearchInput value={q} onChange={setQ} placeholder="Nome, e-mail ou CPF" />
          <div className="flex flex-wrap items-center gap-2">
            <NativeSelect aria-label="Departamento" value={departamento} onChange={(e) => setDepartamento(e.target.value)} className="w-44">
              <option value="">Departamento</option>
              {op.data?.departamentos.map((d) => (
                <option key={d} value={d}>
                  {d}
                </option>
              ))}
            </NativeSelect>
            <NativeSelect aria-label="Categoria do profissional" value={cargo} onChange={(e) => setCargo(e.target.value)} className="w-40">
              <option value="">Categoria</option>
              {op.data?.cargos.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.nome}
                </option>
              ))}
            </NativeSelect>
            <NativeSelect aria-label="Tipo de contrato" value={contrato} onChange={(e) => setContrato(e.target.value)} className="w-36">
              <option value="">Contrato</option>
              {op.data?.tipos_contrato.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.nome}
                </option>
              ))}
            </NativeSelect>
            <Segmented
              value={situacao}
              onChange={setSituacao}
              opcoes={[
                { value: "ativos", label: "Ativos" },
                { value: "desligados", label: "Desligados" },
                { value: "todos", label: "Todos" },
              ]}
            />
          </div>
        </Toolbar>
        {lista.isPending ? (
          <TableSkeleton colunas={6} />
        ) : itens.length === 0 ? (
          <EmptyState
            icone={Users}
            titulo={filtrando ? "Ninguém encontrado" : situacao === "desligados" ? "Nenhum desligamento" : "Nenhum colaborador"}
            descricao={filtrando ? "Troque a busca ou os filtros." : "Cadastre a equipe para montar fichas, organograma e pagamentos."}
            acao={
              podeEditar &&
              !filtrando &&
              situacao !== "desligados" && (
                <Button onClick={() => setNovo(true)}>
                  <Plus /> Novo colaborador
                </Button>
              )
            }
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[860px] text-sm">
              <thead className="border-b bg-muted/40 text-left text-xs text-muted-foreground">
                <tr>
                  <th className="px-4 py-2.5 font-medium">Nome</th>
                  <th className="px-3 py-2.5 font-medium">Categoria</th>
                  <th className="px-3 py-2.5 font-medium">Departamento</th>
                  <th className="px-3 py-2.5 font-medium">Contrato</th>
                  <th className="px-3 py-2.5 font-medium">Gestor</th>
                  <th className="px-3 py-2.5 font-medium">Admissão</th>
                  <th className="px-3 py-2.5 font-medium">Situação</th>
                </tr>
              </thead>
              <tbody className="divide-y">
                {itens.map((c) => (
                  <tr key={c.id} className={cn(linhaClicavel, !c.ativo && "opacity-70")} onClick={() => router.push(`/rh/colaboradores/${c.id}`)}>
                    <td className="px-4 py-2.5">
                      <div className="flex items-center gap-3">
                        <UserAvatar nome={c.nome} fotoUrl={c.foto_url} inativo={!c.ativo} className="size-8" />
                        <div className="min-w-0">
                          <p className="truncate font-medium">{c.nome}</p>
                          <p className="truncate text-[11px] text-muted-foreground">{c.email}</p>
                        </div>
                      </div>
                    </td>
                    <td className="px-3 py-2.5">{c.cargo_nome ?? "—"}</td>
                    <td className="px-3 py-2.5">{c.departamento ?? "—"}</td>
                    <td className="px-3 py-2.5">{c.tipo_contrato ? <Pill tom="neutral">{ROTULO_CONTRATO[c.tipo_contrato] ?? c.tipo_contrato}</Pill> : "—"}</td>
                    <td className="px-3 py-2.5">{c.gestor_nome ?? "—"}</td>
                    <td className="px-3 py-2.5 tabular-nums" data-ordem={c.data_admissao ?? ""}>
                      {data(c.data_admissao)}
                    </td>
                    <td className="px-3 py-2.5">
                      {c.ativo ? (
                        <Pill tom="success">{c.acesso_sistema ? "Ativo · acessa o sistema" : "Ativo"}</Pill>
                      ) : (
                        <Pill tom="neutral">Desligado{c.data_demissao ? ` em ${data(c.data_demissao)}` : ""}</Pill>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </TableCard>
      <NovoColaboradorDialog
        open={novo}
        onOpenChange={(o) => {
          setNovo(o);
          if (!o) setInicial(null);
        }}
        inicial={inicial}
      />
    </div>
  );
}
