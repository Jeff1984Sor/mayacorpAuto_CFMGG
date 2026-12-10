"use client";

/**
 * Financeiro › Reembolsos: os pedidos de todos os profissionais. Ver e pagar = permissão `reembolsos`; aprovar, recusar
 * e gerar a conta = só administradores (o servidor confere). Backend: app/modules/faturamento/routes_reembolsos.py.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, Banknote, Check, CheckCircle2, Clock, Download, FilePlus2, HandCoins, Paperclip, Plus, X } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { toast } from "sonner";

import { SeloContaPagar } from "@/components/faturamento/despesa-conta-pagar";
import { Stat } from "@/components/financeiro/ui";
import { FormDialog } from "@/components/mayacorp/form-dialog";
import { Field, NativeSelect } from "@/components/mayacorp/form";
import { EmptyState } from "@/components/mayacorp/empty-state";
import { PageHeader } from "@/components/mayacorp/page-header";
import { SearchInput, Segmented, TableSkeleton } from "@/components/mayacorp/data-table";
import { Pill } from "@/components/mayacorp/status-badge";
import { PedirReembolsoDialog } from "@/components/reembolsos/comum";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Switch } from "@/components/ui/switch";
import { Textarea } from "@/components/ui/textarea";
import { abrirArquivo, api, baixar } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { data, moeda, toNum } from "@/lib/format";
import { type LoteReembolsoOut, ROTULO_REEMBOLSO, type ReembolsoOut, type ReembolsosOut, TOM_REEMBOLSO } from "@/lib/reembolsos";
import { cn } from "@/lib/utils";

type Aba = "pendente" | "aprovado" | "pago" | "recusado" | "todos";
interface Opcoes {
  colaboradores: { id: number; nome: string }[];
  clientes: { id: number; nome: string }[];
  contas_bancarias: { id: number; nome: string }[];
}
const hoje = () => new Date().toLocaleDateString("sv-SE");

export default function ReembolsosPage() {
  const qc = useQueryClient();
  const { administrador: admin, pode } = useAuth();
  const podePagar = pode("reembolsos.pagar");
  const [aba, setAba] = useState<Aba>("pendente");
  const [colab, setColab] = useState("");
  const [cliente, setCliente] = useState("");
  const [de, setDe] = useState("");
  const [ate, setAte] = useState("");
  const [q, setQ] = useState("");
  const [sel, setSel] = useState<Set<number>>(new Set());
  const [pedir, setPedir] = useState(false);
  const [recusar, setRecusar] = useState<number[] | null>(null);
  const [motivo, setMotivo] = useState("");
  const [pagar, setPagar] = useState<number[] | null>(null);
  const [pagto, setPagto] = useState({ data: hoje(), conta: "" });
  const [aprovar, setAprovar] = useState<number[] | null>(null);
  const [agrupar, setAgrupar] = useState(true);

  const filtros = { situacao: aba === "todos" ? undefined : aba, usuario_id: colab || undefined, cliente_id: cliente || undefined, de: de || undefined, ate: ate || undefined, q: q || undefined };
  const lista = useQuery({ queryKey: ["reembolsos", "lista", filtros], queryFn: () => api.get<ReembolsosOut>("/reembolsos", filtros) });
  const opc = useQuery({ queryKey: ["reembolsos", "opcoes"], queryFn: () => api.get<Opcoes>("/reembolsos/opcoes"), staleTime: 60_000 });
  const itens = lista.data?.itens ?? [];
  const marcados = itens.filter((x) => sel.has(x.id));
  const pendentes = marcados.filter((x) => x.situacao === "pendente");
  const semConta = marcados.filter((x) => x.situacao === "aprovado" && !x.conta_pagar);
  const aPagar = marcados.filter((x) => x.situacao === "aprovado" && x.conta_pagar);

  const feito = (r: LoteReembolsoOut) => {
    if (r.falhas.length) toast.warning(r.mensagem, { description: r.falhas.join(" · ") });
    else toast.success(r.mensagem);
    setSel(new Set());
    qc.invalidateQueries({ queryKey: ["reembolsos"] });
    qc.invalidateQueries({ queryKey: ["fin"] });
    qc.invalidateQueries({ queryKey: ["fat"] });
  };
  const acao = useMutation({
    mutationFn: ({ rota, corpo }: { rota: string; corpo: unknown }) => api.post<LoteReembolsoOut>(`/reembolsos/${rota}`, corpo),
    onSuccess: (r) => {
      feito(r);
      setRecusar(null);
      setPagar(null);
      setAprovar(null);
    },
  });
  const marcar = (id: number, v: boolean) =>
    setSel((s) => {
      const n = new Set(s);
      if (v) n.add(id);
      else n.delete(id);
      return n;
    });
  const abrirAprovar = (ids: number[]) => {
    setAgrupar(true);
    setAprovar(ids);
  };
  const umPorColab = (ids: number[]) => new Set(itens.filter((x) => ids.includes(x.id)).map((x) => x.usuario_id)).size < ids.length;

  return (
    <div>
      <PageHeader
        titulo="Reembolsos"
        descricao="Pedidos dos profissionais que pagaram despesas de casos do próprio bolso. A despesa vai para a Nota de Despesas do cliente de qualquer jeito; aqui é o reembolso ao profissional. Só administradores aprovam."
        icone={HandCoins}
        migalhas={[{ label: "Contas a Pagar" }, { label: "Reembolsos" }]}
        acoes={
          <div className="flex gap-2">
            <Button variant="outline" onClick={() => baixar("/reembolsos/exportar.xlsx", { query: filtros }, "reembolsos.xlsx")}>
              <Download /> Excel
            </Button>
            <Button onClick={() => setPedir(true)}>
              <Plus /> Pedir reembolso
            </Button>
          </div>
        }
      />
      <div className="mb-4 grid gap-3 sm:grid-cols-3">
        <Stat rotulo="Aguardando aprovação" valor={moeda(lista.data?.pendente.valor ?? 0)} sub={`${lista.data?.pendente.qtd ?? 0} pedido(s)`} tom="warning" icone={Clock} />
        <Stat rotulo="Aprovado, a pagar" valor={moeda(lista.data?.a_pagar.valor ?? 0)} sub={`${lista.data?.a_pagar.qtd ?? 0} pedido(s)`} tom="brand" icone={Banknote} />
        <Stat rotulo="Pago no mês" valor={moeda(lista.data?.pago_mes.valor ?? 0)} sub={`${lista.data?.pago_mes.qtd ?? 0} pedido(s)`} tom="success" icone={CheckCircle2} />
      </div>

      <div className="mb-3 flex flex-wrap items-end gap-2">
        <Segmented<Aba>
          value={aba}
          onChange={(v) => {
            setAba(v);
            setSel(new Set());
          }}
          opcoes={[
            { value: "pendente", label: "Pendentes", tom: "warning" },
            { value: "aprovado", label: "Aprovados a pagar" },
            { value: "pago", label: "Pagos", tom: "success" },
            { value: "recusado", label: "Recusados", tom: "danger" },
            { value: "todos", label: "Todos" },
          ]}
        />
        <NativeSelect aria-label="Colaborador" value={colab} onChange={(e) => setColab(e.target.value)} className="w-48">
          <option value="">Todos os colaboradores</option>
          {opc.data?.colaboradores.map((c) => (
            <option key={c.id} value={c.id}>
              {c.nome}
            </option>
          ))}
        </NativeSelect>
        <NativeSelect aria-label="Cliente" value={cliente} onChange={(e) => setCliente(e.target.value)} className="w-48">
          <option value="">Todos os clientes</option>
          {opc.data?.clientes.map((c) => (
            <option key={c.id} value={c.id}>
              {c.nome}
            </option>
          ))}
        </NativeSelect>
        <Input type="date" aria-label="De" value={de} onChange={(e) => setDe(e.target.value)} className="w-36" />
        <Input type="date" aria-label="Até" value={ate} onChange={(e) => setAte(e.target.value)} className="w-36" />
        <SearchInput value={q} onChange={setQ} placeholder="Buscar na descrição" />
      </div>

      {(lista.data?.por_colaborador.length ?? 0) > 1 && (
        <div className="card-surface mb-3 overflow-x-auto">
          <table className="w-full min-w-[600px] text-sm">
            <thead className="border-b bg-muted/40 text-left text-xs text-muted-foreground">
              <tr>
                <th className="px-4 py-2 font-medium">Por colaborador</th>
                <th className="px-3 py-2 text-right font-medium">Pedidos</th>
                <th className="px-3 py-2 text-right font-medium">Pendente</th>
                <th className="px-3 py-2 text-right font-medium">A pagar</th>
                <th className="px-3 py-2 text-right font-medium">Pago</th>
                <th className="px-3 py-2 text-right font-medium">Total</th>
              </tr>
            </thead>
            <tbody className="divide-y">
              {lista.data?.por_colaborador.map((c) => (
                <tr key={c.usuario_id ?? 0}>
                  <td className="px-4 py-2">
                    <button type="button" className="font-medium hover:underline" onClick={() => setColab(String(c.usuario_id ?? ""))}>
                      {c.nome}
                    </button>
                  </td>
                  <td className="px-3 py-2 text-right tabular-nums">{c.qtd}</td>
                  <td className="px-3 py-2 text-right font-mono tabular-nums">{moeda(c.pendente)}</td>
                  <td className="px-3 py-2 text-right font-mono tabular-nums">{moeda(c.a_pagar)}</td>
                  <td className="px-3 py-2 text-right font-mono tabular-nums">{moeda(c.pago)}</td>
                  <td className="px-3 py-2 text-right font-mono font-semibold tabular-nums">{moeda(c.total)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {marcados.length > 0 && (
        <div className="mb-3 flex flex-wrap items-center gap-2 rounded-xl border bg-brand/5 px-3 py-2 text-sm">
          <span className="mr-auto">
            {marcados.length} selecionado(s) · <strong className="font-mono">{moeda(marcados.reduce((a, x) => a + toNum(x.valor), 0))}</strong>
          </span>
          {admin && pendentes.length > 0 && (
            <>
              <Button size="sm" onClick={() => abrirAprovar(pendentes.map((x) => x.id))}>
                <Check /> Aprovar {pendentes.length}
              </Button>
              <Button size="sm" variant="outline" onClick={() => { setMotivo(""); setRecusar(pendentes.map((x) => x.id)); }}>
                <X /> Recusar {pendentes.length}
              </Button>
            </>
          )}
          {admin && semConta.length > 0 && (
            <Button size="sm" variant="outline" onClick={() => acao.mutate({ rota: "gerar-conta", corpo: { ids: semConta.map((x) => x.id), agrupar: true } })}>
              <FilePlus2 /> Gerar conta a pagar ({semConta.length})
            </Button>
          )}
          {podePagar && aPagar.length > 0 && (
            <Button size="sm" variant="outline" onClick={() => setPagar(aPagar.map((x) => x.id))}>
              <Banknote /> Pagar {aPagar.length}
            </Button>
          )}
        </div>
      )}

      {lista.isPending ? (
        <TableSkeleton />
      ) : itens.length === 0 ? (
        <div className="card-surface">
          <EmptyState icone={HandCoins} titulo="Nenhum pedido aqui" descricao="Troque a aba ou os filtros." />
        </div>
      ) : (
        <div className="card-surface overflow-x-auto">
          <table className="w-full min-w-[980px] text-sm">
            <thead className="border-b bg-muted/40 text-left text-xs text-muted-foreground">
              <tr>
                <th className="w-8 pl-4">
                  <Checkbox
                    checked={itens.length > 0 && marcados.length === itens.length}
                    onCheckedChange={(v) => setSel(v ? new Set(itens.map((x) => x.id)) : new Set())}
                    aria-label="Selecionar todos"
                  />
                </th>
                <th className="px-3 py-2.5 font-medium">Data</th>
                <th className="px-3 py-2.5 font-medium">Colaborador</th>
                <th className="px-3 py-2.5 font-medium">Caso</th>
                <th className="px-3 py-2.5 font-medium">Descrição</th>
                <th className="px-3 py-2.5 text-right font-medium">Valor</th>
                <th className="px-3 py-2.5 font-medium">Situação</th>
                <th className="w-28 px-3 py-2.5" />
              </tr>
            </thead>
            <tbody className="divide-y">
              {itens.map((x) => (
                <Linha
                  key={x.id}
                  x={x}
                  marcado={sel.has(x.id)}
                  onMarcar={(v) => marcar(x.id, v)}
                  onAprovar={() => abrirAprovar([x.id])}
                  onRecusar={() => {
                    setMotivo("");
                    setRecusar([x.id]);
                  }}
                  onPagar={podePagar ? () => setPagar([x.id]) : undefined}
                />
              ))}
            </tbody>
          </table>
        </div>
      )}

      <PedirReembolsoDialog open={pedir} onOpenChange={setPedir} />
      <FormDialog
        open={!!aprovar}
        onOpenChange={(o) => !o && setAprovar(null)}
        titulo={`Aprovar ${aprovar?.length ?? 0} pedido(s)`}
        descricao="Aprovar cria a conta a pagar ao profissional em Contas a pagar (categoria Reembolso de despesas)."
        rotuloSalvar="Aprovar"
        salvando={acao.isPending}
        onSubmit={(e) => {
          e.preventDefault();
          if (aprovar) acao.mutate({ rota: "aprovar", corpo: { ids: aprovar, agrupar } });
        }}
      >
        {aprovar && umPorColab(aprovar) ? (
          <label className="flex items-start gap-2 text-sm">
            <Switch checked={agrupar} onCheckedChange={setAgrupar} aria-label="Agrupar por profissional" />
            <span>
              Uma conta a pagar só por profissional
              <span className="block text-xs text-muted-foreground">“Reembolso de &lt;nome&gt; — N despesas”. Desligado, uma conta para cada pedido.</span>
            </span>
          </label>
        ) : (
          <p className="text-sm text-muted-foreground">Uma conta a pagar para cada pedido.</p>
        )}
      </FormDialog>
      <FormDialog
        open={!!recusar}
        onOpenChange={(o) => !o && setRecusar(null)}
        titulo={`Recusar ${recusar?.length ?? 0} pedido(s)`}
        descricao="O profissional vê o motivo em Meus reembolsos. A despesa continua no caso e no faturamento do cliente."
        rotuloSalvar="Recusar"
        salvando={acao.isPending}
        onSubmit={(e) => {
          e.preventDefault();
          if (motivo.trim().length < 3) return toast.error("Informe o motivo da recusa.");
          if (recusar) acao.mutate({ rota: "recusar", corpo: { ids: recusar, motivo: motivo.trim() } });
        }}
      >
        <Field label="Motivo" obrigatorio htmlFor="rb-motivo">
          <Textarea id="rb-motivo" rows={3} maxLength={500} value={motivo} onChange={(e) => setMotivo(e.target.value)} />
        </Field>
      </FormDialog>
      <FormDialog
        open={!!pagar}
        onOpenChange={(o) => !o && setPagar(null)}
        titulo={`Pagar ${pagar?.length ?? 0} reembolso(s)`}
        descricao="Dá a baixa nas contas a pagar (a mesma baixa de Contas a pagar: débito no extrato). A conta agrupada é paga uma vez só."
        rotuloSalvar="Pagar"
        salvando={acao.isPending}
        onSubmit={(e) => {
          e.preventDefault();
          if (pagar) acao.mutate({ rota: "pagar", corpo: { ids: pagar, data: pagto.data, conta_bancaria_id: pagto.conta ? Number(pagto.conta) : null } });
        }}
      >
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Data do pagamento" htmlFor="rb-data">
            <Input id="rb-data" type="date" value={pagto.data} onChange={(e) => setPagto({ ...pagto, data: e.target.value })} />
          </Field>
          <Field label="Conta bancária" htmlFor="rb-conta" dica="Vazio = a indicada na conta a pagar.">
            <NativeSelect id="rb-conta" value={pagto.conta} onChange={(e) => setPagto({ ...pagto, conta: e.target.value })}>
              <option value="">A indicada na conta</option>
              {opc.data?.contas_bancarias.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.nome}
                </option>
              ))}
            </NativeSelect>
          </Field>
        </div>
      </FormDialog>
    </div>
  );
}

function Linha({
  x,
  marcado,
  onMarcar,
  onAprovar,
  onRecusar,
  onPagar,
}: {
  x: ReembolsoOut;
  marcado: boolean;
  onMarcar: (v: boolean) => void;
  onAprovar: () => void;
  onRecusar: () => void;
  onPagar?: () => void;
}) {
  return (
    <tr className={cn(marcado && "bg-brand/5")}>
      <td className="pl-4">
        <Checkbox checked={marcado} onCheckedChange={(v) => onMarcar(!!v)} aria-label={`Selecionar ${x.descricao}`} />
      </td>
      <td className="px-3 py-3 font-mono text-xs whitespace-nowrap">{data(x.data)}</td>
      <td className="px-3 py-3 whitespace-nowrap">{x.usuario_nome ?? "—"}</td>
      <td className="max-w-56 px-3 py-3">
        <Link href={`/faturamento/casos/${x.caso_id}?aba=despesas`} className="block truncate hover:underline">
          #{x.caso_numero} {x.caso_titulo}
        </Link>
        {x.cliente && <p className="truncate text-[11px] text-muted-foreground">{x.cliente}</p>}
      </td>
      <td className="max-w-sm px-3 py-3">
        <p>{x.descricao}</p>
        {x.categoria_nome && <p className="text-[11px] text-muted-foreground">{x.categoria_nome}</p>}
        {x.situacao === "recusado" && x.motivo && <p className="text-[11px] text-danger-ink">Motivo: {x.motivo}</p>}
        {x.faturado && <p className="text-[11px] text-muted-foreground">Na ND {x.fatura_codigo}</p>}
      </td>
      <td className="px-3 py-3 text-right font-mono font-semibold whitespace-nowrap tabular-nums">
        {moeda(x.valor)}
        {x.acima_limite && (
          <span title="Acima do limite por pedido (Configurações › Faturamento › Reembolsos)" className="ml-1 inline-flex text-warning-ink">
            <AlertTriangle className="size-3.5" />
          </span>
        )}
      </td>
      <td className="px-3 py-3">
        <div className="flex flex-col items-start gap-1">
          <Pill tom={TOM_REEMBOLSO[x.situacao]}>{ROTULO_REEMBOLSO[x.situacao]}</Pill>
          {x.conta_pagar && <SeloContaPagar conta={x.conta_pagar} />}
          {x.situacao === "aprovado" && !x.conta_pagar && <span className="text-[11px] text-warning-ink">sem conta a pagar</span>}
          {x.decidido_por && x.situacao !== "pendente" && <span className="text-[11px] text-muted-foreground">por {x.decidido_por}</span>}
        </div>
      </td>
      <td className="px-3 py-3">
        <div className="flex justify-end gap-0.5">
          {x.tem_comprovante && (
            <Button variant="ghost" size="icon-sm" aria-label="Ver comprovante" onClick={() => abrirArquivo(`/reembolsos/${x.id}/comprovante`)}>
              <Paperclip />
            </Button>
          )}
          {x.pode_aprovar && (
            <>
              <Button variant="ghost" size="icon-sm" aria-label="Aprovar" className="text-success-ink" onClick={onAprovar}>
                <Check />
              </Button>
              <Button variant="ghost" size="icon-sm" aria-label="Recusar" className="text-danger-ink" onClick={onRecusar}>
                <X />
              </Button>
            </>
          )}
          {onPagar && x.situacao === "aprovado" && x.conta_pagar && (
            <Button variant="ghost" size="icon-sm" aria-label="Pagar" onClick={onPagar}>
              <Banknote />
            </Button>
          )}
        </div>
      </td>
    </tr>
  );
}
