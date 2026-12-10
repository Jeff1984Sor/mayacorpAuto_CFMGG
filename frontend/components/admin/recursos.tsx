"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Gem, Loader2, Save } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { SwitchRow } from "@/components/mayacorp/form";
import { Pill } from "@/components/mayacorp/status-badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { Switch } from "@/components/ui/switch";
import { api } from "@/lib/api";
import { cn } from "@/lib/utils";

interface RecursoFicha {
  chave: string;
  rotulo: string;
  /** núcleo do MayaJus: sempre liberado */
  base: boolean;
  no_plano: boolean;
  liberado: boolean;
}

interface RecursosCliente {
  todos: boolean;
  extras: string[];
  retirados: string[];
  plano: string | null;
  /** null = tudo liberado */
  efetivos: string[] | null;
  catalogo: RecursoFicha[];
}

interface Form {
  todos: boolean;
  extras: string[];
  retirados: string[];
}

/**
 * Ficha do cliente › Recursos: o que o plano libera (marcado, em cinza) e as exceções só deste cliente (liberar um
 * recurso fora do plano ou tirar um que está nele), ou "Liberar todos os recursos". O servidor aplica no próximo clique
 * do escritório (menu e rotas; backend em app/controle/planos.py e core/permissoes.py).
 */
export function AbaRecursos({ cid }: { cid: number }) {
  const q = useQuery({
    queryKey: ["admin", "recursos", cid],
    queryFn: () => api.get<RecursosCliente>(`/admin/clientes/${cid}/recursos`),
  });
  if (!q.data) return <Skeleton className="h-96 max-w-3xl rounded-2xl" />;
  // a chave recria o formulário com o que o servidor devolveu (depois de salvar ou trocar o plano)
  return <FormRecursos key={JSON.stringify([q.data.todos, q.data.extras, q.data.retirados, q.data.plano])} cid={cid} dados={q.data} />;
}

function FormRecursos({ cid, dados }: { cid: number; dados: RecursosCliente }) {
  const qc = useQueryClient();
  const [f, setF] = useState<Form>({ todos: dados.todos, extras: dados.extras, retirados: dados.retirados });
  const salvar = useMutation({
    mutationFn: () => api.put<RecursosCliente>(`/admin/clientes/${cid}/recursos`, f),
    onSuccess: (r) => {
      toast.success(r.efetivos === null ? "Todos os recursos liberados para este cliente" : "Recursos do cliente salvos");
      qc.setQueryData(["admin", "recursos", cid], r);
    },
  });

  const ligado = (r: RecursoFicha) =>
    f.todos || r.base || (r.no_plano ? !f.retirados.includes(r.chave) : f.extras.includes(r.chave));
  const alternar = (r: RecursoFicha, v: boolean) => {
    if (r.no_plano)
      setF({ ...f, retirados: v ? f.retirados.filter((x) => x !== r.chave) : [...f.retirados, r.chave] });
    else setF({ ...f, extras: v ? [...f.extras, r.chave] : f.extras.filter((x) => x !== r.chave) });
  };
  const total = dados.catalogo.filter(ligado).length;
  const mudou =
    f.todos !== dados.todos ||
    [...f.extras].sort().join() !== [...dados.extras].sort().join() ||
    [...f.retirados].sort().join() !== [...dados.retirados].sort().join();

  return (
    <form
      className="card-surface max-w-3xl space-y-4 p-5"
      onSubmit={(e) => {
        e.preventDefault();
        salvar.mutate();
      }}
    >
      <div className="flex flex-wrap items-center gap-2">
        <Gem className="size-5 text-brand" />
        <p className="font-medium">Recursos do escritório</p>
        <Pill tom={f.todos ? "success" : "neutral"}>
          {f.todos ? "todos liberados" : `${total} de ${dados.catalogo.length} liberados`}
        </Pill>
      </div>
      <p className="text-sm text-muted-foreground">
        {dados.plano ? (
          <>
            O plano <b>{dados.plano}</b> libera os marcados em cinza.
          </>
        ) : (
          "Sem plano definido: só a base está liberada."
        )}{" "}
        Ligue ou desligue para abrir uma exceção só para este cliente. Sem o recurso, o menu some e o sistema recusa as
        telas do módulo. Os planos são editados em MayaCorp › Planos e indicação.
      </p>
      <SwitchRow
        titulo="Liberar todos os recursos (ignorar o plano)"
        descricao="Os escritórios que já existiam quando os planos passaram a valer começam assim. Desligue para seguir o plano."
      >
        <Switch checked={f.todos} onCheckedChange={(v) => setF({ ...f, todos: v })} aria-label="Liberar todos os recursos" />
      </SwitchRow>
      <ul className="divide-y rounded-xl border">
        {dados.catalogo.map((r) => {
          const on = ligado(r);
          const excecao = !f.todos && !r.base && (r.no_plano ? f.retirados.includes(r.chave) : f.extras.includes(r.chave));
          return (
            <li key={r.chave} className={cn("flex items-center justify-between gap-4 p-3", !on && "opacity-70")}>
              <div className="min-w-0">
                <p className="text-sm font-medium">{r.rotulo}</p>
                <div className="mt-1 flex flex-wrap gap-1">
                  {r.base ? (
                    <Pill>base · sempre liberado</Pill>
                  ) : r.no_plano ? (
                    <Pill>no plano</Pill>
                  ) : (
                    <Pill className="opacity-70">fora do plano</Pill>
                  )}
                  {excecao &&
                    (r.no_plano ? (
                      <Pill tom="warning">retirado só deste cliente</Pill>
                    ) : (
                      <Pill tom="success">liberado só para este cliente</Pill>
                    ))}
                </div>
              </div>
              <Switch
                checked={on}
                disabled={f.todos || r.base}
                onCheckedChange={(v) => alternar(r, v)}
                aria-label={`${r.rotulo}: ${on ? "liberado" : "não liberado"}`}
                className={cn((r.base || (r.no_plano && !excecao)) && "data-checked:bg-muted-foreground")}
              />
            </li>
          );
        })}
      </ul>
      <Button type="submit" disabled={salvar.isPending || !mudou}>
        {salvar.isPending ? <Loader2 className="animate-spin" /> : <Save />} Salvar
      </Button>
    </form>
  );
}
