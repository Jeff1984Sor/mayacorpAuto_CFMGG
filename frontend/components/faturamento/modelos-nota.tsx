"use client";

/**
 * Configurações › Modelo de Notas: os modelos do PDF da NH (honorários) e da ND (despesas). Os 2 padrões do sistema
 * nascem sozinhos e saem como sempre; o escritório cria outros (layout dos itens, idioma, textos, instruções, o que
 * aparece) e escolhe o de cada cliente no cadastro do cliente. Backend: faturamento/routes_modelos_nota.py.
 */

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Copy, Eye, FileText, Loader2, MoreHorizontal, Pencil, Plus, Star, Trash2, X } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { ConfirmDialog } from "@/components/mayacorp/confirm-dialog";
import { EmptyState } from "@/components/mayacorp/empty-state";
import { Field, NativeSelect } from "@/components/mayacorp/form";
import { FormDialog } from "@/components/mayacorp/form-dialog";
import { Pill } from "@/components/mayacorp/status-badge";
import { Button } from "@/components/ui/button";
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuSeparator, DropdownMenuTrigger } from "@/components/ui/dropdown-menu";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { Switch } from "@/components/ui/switch";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Textarea } from "@/components/ui/textarea";
import { abrirArquivo, api, ApiError, baixarBlob } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import {
  AGRUPAMENTOS,
  CHAVE_MODELOS_NOTA,
  COLUNAS,
  LAYOUTS_PRONTOS,
  layoutProntoDe,
  type ModeloNotaIn,
  type ModeloNotaOut,
  NOME_TIPO,
  nomeDoLayout,
  SIGLA_TIPO,
  type TipoModeloNota,
  useModelosNota,
  VARIAVEIS_NOTA,
} from "@/lib/modelos-nota";
import { cn } from "@/lib/utils";

type Ligavel = { [K in keyof ModeloNotaIn]: ModeloNotaIn[K] extends boolean ? K : never }[keyof ModeloNotaIn];

const O_QUE_APARECE: { campo: Ligavel; rotulo: string; dica: string }[] = [
  { campo: "mostrar_logo", rotulo: "Logo do escritório", dica: "A da Identidade, no canto do cabeçalho." },
  { campo: "mostrar_emitente", rotulo: "Endereço e contato do escritório", dica: "Razão social, CNPJ e I.M. saem sempre." },
  { campo: "mostrar_endereco_cliente", rotulo: "Endereço do cliente", dica: "" },
  { campo: "mostrar_contrato", rotulo: "Contrato", dica: "Só quando o escritório trabalha com contratos." },
  { campo: "mostrar_casos", rotulo: "Casos e campos adicionais", dica: "A linha “Caso: #n • campo: valor”." },
  { campo: "mostrar_rps", rotulo: "Dados da NFS-e (RPS, lote, verificação)", dica: "O número da nota fiscal sai sempre no topo." },
  { campo: "mostrar_campos_cliente", rotulo: "Campos da fatura do cliente", dica: "Nº de autorização, valor líquido..." },
  { campo: "mostrar_total_horas", rotulo: "Total de horas", dica: "Nos totais, quando as horas aparecem." },
  { campo: "mostrar_tributos", rotulo: "Tributos retidos um por um", dica: "Desligado, sai uma linha só com o total retido." },
  { campo: "mostrar_pagamento", rotulo: "Dados para pagamento", dica: "O quadro com banco, favorecido e PIX." },
  { campo: "mostrar_pix", rotulo: "PIX (QR Code e copia e cola)", dica: "Só em fatura em aberto com chave PIX na emissora." },
];

function vazio(tipo: TipoModeloNota): ModeloNotaIn {
  return {
    nome: "", tipo, ativo: true, idioma: "pt", titulo: NOME_TIPO[tipo],
    subtitulo: tipo === "despesas" ? "Reembolso de despesas · documento não fiscal" : null,
    observacao: null, texto_final: null, instrucoes_pagamento: null, instrucoes: [], mostrar_instrucoes: true, rodape: null,
    cor_destaque: null, mostrar_logo: true, mostrar_emitente: true, mostrar_endereco_cliente: true, mostrar_contrato: true,
    mostrar_casos: true, mostrar_rps: true, mostrar_campos_cliente: true, mostrar_total_horas: true, mostrar_tributos: true,
    mostrar_pagamento: true, mostrar_pix: true, itens_modo: "detalhado", agrupamento: "nenhum", col_data: true,
    col_integrante: true, col_categoria: true, col_valor_hora: true, col_horas: true, col_valor: true, col_descricao: true,
  };
}

function paraForm(m: ModeloNotaOut): ModeloNotaIn {
  // eslint-disable-next-line @typescript-eslint/no-unused-vars
  const { id, sistema, padrao, clientes, ...resto } = m;
  return { ...resto, instrucoes: m.instrucoes ?? [] };
}

function erroMsg(e: unknown) {
  return e instanceof Error ? e.message : "Não foi possível concluir.";
}

/** Linha de interruptor com rótulo e dica. */
function Liga({ checked, onChange, rotulo, dica, disabled }: { checked: boolean; onChange: (v: boolean) => void; rotulo: string; dica?: string; disabled?: boolean }) {
  return (
    <label className={cn("flex items-start justify-between gap-3 rounded-lg border px-3 py-2", disabled && "opacity-60")}>
      <span className="min-w-0">
        <span className="block text-sm">{rotulo}</span>
        {dica && <span className="block text-xs text-muted-foreground">{dica}</span>}
      </span>
      <Switch checked={checked} onCheckedChange={onChange} disabled={disabled} aria-label={rotulo} />
    </label>
  );
}

function Variaveis() {
  return (
    <p className="text-xs text-muted-foreground">
      Nos textos dá para usar:{" "}
      {VARIAVEIS_NOTA.map((v, i) => (
        <span key={v.nome}>
          <code className="rounded bg-muted px-1 font-mono text-[11px]">{v.nome}</code> {v.texto}
          {i < VARIAVEIS_NOTA.length - 1 ? " · " : "."}
        </span>
      ))}
    </p>
  );
}

function ModeloDialog({ aberto, onClose, editando, base, podeEditar }: {
  aberto: boolean;
  onClose: () => void;
  /** modelo em edição (null = novo) */
  editando: ModeloNotaOut | null;
  /** ponto de partida do novo modelo */
  base: ModeloNotaIn;
  podeEditar: boolean;
}) {
  const qc = useQueryClient();
  const [v, setV] = useState<ModeloNotaIn>(base);
  const [aba, setAba] = useState("caracterizacao");
  const [vendo, setVendo] = useState(false);
  const set = <K extends keyof ModeloNotaIn>(k: K, valor: ModeloNotaIn[K]) => setV((o) => ({ ...o, [k]: valor }));
  const texto = (k: "subtitulo" | "observacao" | "texto_final" | "instrucoes_pagamento" | "rodape") => ({
    value: v[k] ?? "",
    onChange: (e: React.ChangeEvent<HTMLTextAreaElement | HTMLInputElement>) => set(k, e.target.value || null),
  });
  const pronto = layoutProntoDe(v);

  const salvar = useMutation({
    mutationFn: () =>
      editando ? api.put<ModeloNotaOut>(`/faturamento/modelos-nota/${editando.id}`, v) : api.post<ModeloNotaOut>("/faturamento/modelos-nota", v),
    onSuccess: (m) => {
      toast.success(editando ? "Modelo salvo" : `Modelo “${m.nome}” criado`);
      qc.invalidateQueries({ queryKey: CHAVE_MODELOS_NOTA });
      onClose();
    },
    onError: (e) => toast.error(erroMsg(e)),
  });

  const previa = async () => {
    setVendo(true);
    try {
      // a prévia do que está no formulário (nada é gravado); o PDF abre numa aba nova
      const janela = window.open("", "_blank");
      const { blob } = await baixarBlob("/faturamento/modelos-nota/previa", { method: "POST", body: { ...v, nome: v.nome || "Prévia" } });
      const url = URL.createObjectURL(blob);
      if (janela) janela.location.href = url;
      else window.open(url, "_blank");
    } catch (e) {
      toast.error(e instanceof ApiError ? e.message : "Não foi possível gerar a prévia.");
    } finally {
      setVendo(false);
    }
  };

  return (
    <FormDialog
      open={aberto}
      onOpenChange={(o) => !o && onClose()}
      titulo={editando ? `Modelo “${editando.nome}”` : `Novo modelo de ${SIGLA_TIPO[v.tipo]}`}
      descricao={editando?.sistema ? "Modelo padrão do sistema: dá para editar, não para excluir." : "O desenho do PDF da fatura para os clientes que usarem este modelo."}
      largura="xl"
      salvando={salvar.isPending}
      onSubmit={(e) => {
        e.preventDefault();
        if (!podeEditar) return;
        if (!v.nome.trim()) {
          setAba("caracterizacao");
          toast.error("Dê um nome ao modelo.");
          return;
        }
        salvar.mutate();
      }}
      rodapeExtra={
        <Button type="button" variant="outline" onClick={previa} disabled={vendo}>
          {vendo ? <Loader2 className="animate-spin" /> : <Eye />} Pré-visualizar PDF
        </Button>
      }
    >
      <fieldset disabled={!podeEditar} className="min-w-0">
        <Tabs value={aba} onValueChange={(x) => setAba(String(x))}>
          <div className="-mx-1 mb-4 overflow-x-auto px-1 [contain:inline-size]">
            <TabsList>
              <TabsTrigger value="caracterizacao">Caracterização</TabsTrigger>
              <TabsTrigger value="itens">Itens</TabsTrigger>
              <TabsTrigger value="titulo">Título e rodapé</TabsTrigger>
              <TabsTrigger value="instrucoes">Instruções</TabsTrigger>
              <TabsTrigger value="capa">Informações da capa</TabsTrigger>
              <TabsTrigger value="aparece">O que aparece</TabsTrigger>
            </TabsList>
          </div>

          <TabsContent value="caracterizacao" className="grid gap-4 sm:grid-cols-6">
            <Field label="Nome do modelo" obrigatorio className="sm:col-span-4">
              <Input value={v.nome} maxLength={100} onChange={(e) => set("nome", e.target.value)} placeholder="Ex.: NH agrupada por caso" autoFocus />
            </Field>
            <Field label="Tipo" className="sm:col-span-2" dica={editando ? "Não muda depois de criado." : undefined}>
              <NativeSelect value={v.tipo} disabled={!!editando} onChange={(e) => {
                const t = e.target.value as TipoModeloNota;
                setV((o) => ({ ...o, tipo: t, titulo: o.titulo === NOME_TIPO[o.tipo] ? NOME_TIPO[t] : o.titulo }));
              }}>
                <option value="honorarios">NH · Nota de Honorários</option>
                <option value="despesas">ND · Nota de Despesas</option>
              </NativeSelect>
            </Field>
            <Field label="Layout pronto" className="sm:col-span-4" dica="Escolher um preenche o agrupamento e as colunas (aba Itens); depois dá para ajustar.">
              <NativeSelect
                value={v.itens_modo === "total" ? "total" : pronto}
                onChange={(e) => {
                  const id = e.target.value;
                  if (id === "total") return setV((o) => ({ ...o, itens_modo: "total" }));
                  const p = LAYOUTS_PRONTOS.find((x) => x.id === id);
                  if (p) setV((o) => ({ ...o, itens_modo: "detalhado", ...p.layout }));
                }}
              >
                {!pronto && v.itens_modo !== "total" && <option value="">Personalizado</option>}
                {LAYOUTS_PRONTOS.map((p) => (
                  <option key={p.id} value={p.id}>
                    {SIGLA_TIPO[v.tipo]} {nomeDoLayout(p.layout)}
                  </option>
                ))}
                <option value="total">{SIGLA_TIPO[v.tipo]} Só a descrição da fatura e o valor</option>
              </NativeSelect>
            </Field>
            <Field label="Idioma" className="sm:col-span-2" dica="Rótulos fixos do PDF. Datas e R$ não mudam.">
              <NativeSelect value={v.idioma} onChange={(e) => set("idioma", e.target.value as "pt" | "en")}>
                <option value="pt">Português</option>
                <option value="en">Inglês</option>
              </NativeSelect>
            </Field>
            <p className="rounded-lg bg-muted/40 px-3 py-2 text-sm sm:col-span-6">
              <span className="text-muted-foreground">Layout montado: </span>
              <span className="font-medium">{nomeDoLayout(v)}</span>
            </p>
            <div className="grid gap-2 sm:col-span-6 sm:grid-cols-2">
              <Liga checked={v.mostrar_instrucoes} onChange={(x) => set("mostrar_instrucoes", x)} rotulo="Exibe instrução de cobrança" dica="Os blocos da aba Instruções." />
              <Liga checked={v.ativo} onChange={(x) => set("ativo", x)} rotulo="Ativo" disabled={editando?.padrao}
                dica={editando?.padrao ? "O padrão não se desativa: defina outro como padrão antes." : "Desativado, some da escolha e os clientes que o usam saem com o padrão."} />
            </div>
          </TabsContent>

          <TabsContent value="itens" className="space-y-4">
            <Field label="Como os itens aparecem">
              <NativeSelect value={v.itens_modo} onChange={(e) => set("itens_modo", e.target.value as "detalhado" | "total")}>
                <option value="detalhado">Tabela com os lançamentos</option>
                <option value="total">Só a descrição da fatura e o valor</option>
              </NativeSelect>
            </Field>
            {v.itens_modo === "detalhado" && (
              <>
                <Field label="Agrupamento" dica="Cada grupo ganha um cabeçalho (contrato, caso, profissional) e um subtotal de horas e/ou valor. Dentro do grupo, por data. Na ND não há grupo por profissional.">
                  <NativeSelect value={v.agrupamento} onChange={(e) => set("agrupamento", e.target.value as ModeloNotaIn["agrupamento"])}>
                    {AGRUPAMENTOS.map((a) => (
                      <option key={a.valor} value={a.valor}>{a.rotulo}</option>
                    ))}
                  </NativeSelect>
                </Field>
                <div>
                  <div className="mb-2 flex flex-wrap items-center gap-2">
                    <p className="text-sm font-medium">O que exibe</p>
                    <span className="text-xs text-muted-foreground">atalhos:</span>
                    {(
                      [
                        ["Somente horas", { col_horas: true, col_valor: false, col_valor_hora: false }],
                        ["Somente valor", { col_horas: false, col_valor: true, col_valor_hora: false }],
                        ["Horas e valor", { col_horas: true, col_valor: true }],
                      ] as const
                    ).map(([r, p]) => (
                      <Button key={r} type="button" size="xs" variant="outline" onClick={() => setV((o) => ({ ...o, ...p }))}>
                        {r}
                      </Button>
                    ))}
                  </div>
                  <div className="grid gap-2 sm:grid-cols-2">
                    {COLUNAS.map((c) => (
                      <Liga key={c.campo} checked={v[c.campo]} onChange={(x) => set(c.campo, x)} rotulo={c.rotulo}
                        dica={c.campo === "col_descricao" ? "O texto do lançamento, numa linha embaixo." : c.campo === "col_valor" ? "Desligado, os itens saem sem valor; o total a pagar continua." : undefined} />
                    ))}
                  </div>
                </div>
              </>
            )}
          </TabsContent>

          <TabsContent value="titulo" className="space-y-4">
            <div className="grid gap-4 sm:grid-cols-6">
              <Field label="Título da nota" obrigatorio className="sm:col-span-4">
                <Input value={v.titulo} maxLength={150} onChange={(e) => set("titulo", e.target.value)} />
              </Field>
              <Field label="Cor do título e do total" className="sm:col-span-2" dica="Vazio = cinza escuro, como sempre.">
                <div className="flex items-center gap-2">
                  <input type="color" aria-label="Cor do título e do total" value={v.cor_destaque ?? "#333333"} onChange={(e) => set("cor_destaque", e.target.value)} className="h-9 w-12 cursor-pointer rounded-md border bg-transparent" />
                  {v.cor_destaque && (
                    <Button type="button" size="xs" variant="ghost" onClick={() => set("cor_destaque", null)}>
                      <X /> Padrão
                    </Button>
                  )}
                </div>
              </Field>
              <Field label="Subtítulo" className="sm:col-span-6">
                <Input maxLength={200} {...texto("subtitulo")} placeholder="Ex.: Reembolso de despesas · documento não fiscal" />
              </Field>
              <Field label="Texto do rodapé" className="sm:col-span-6" dica="Várias linhas (até 6), ex.: o endereço do escritório. Vazio = nome do escritório • MayaJus. O nº da página sai sempre.">
                <Textarea rows={3} maxLength={600} {...texto("rodape")} />
              </Field>
            </div>
            <Variaveis />
          </TabsContent>

          <TabsContent value="instrucoes" className="space-y-3">
            <p className="text-sm text-muted-foreground">Cada instrução vira um bloco no fim da nota (título em negrito e o texto). Saem quando “Exibe instrução de cobrança” está ligado.</p>
            {v.instrucoes.map((ins, i) => (
              <div key={i} className="space-y-2 rounded-xl border p-3">
                <div className="flex items-center gap-2">
                  <Input aria-label={`Título da instrução ${i + 1}`} value={ins.titulo} maxLength={150} placeholder={`Instrução ${i + 1}`}
                    onChange={(e) => set("instrucoes", v.instrucoes.map((x, k) => (k === i ? { ...x, titulo: e.target.value } : x)))} />
                  <Button type="button" variant="ghost" size="icon-sm" aria-label={`Remover instrução ${i + 1}`} onClick={() => set("instrucoes", v.instrucoes.filter((_, k) => k !== i))}>
                    <Trash2 />
                  </Button>
                </div>
                <Textarea aria-label={`Texto da instrução ${i + 1}`} rows={3} maxLength={2000} value={ins.texto}
                  onChange={(e) => set("instrucoes", v.instrucoes.map((x, k) => (k === i ? { ...x, texto: e.target.value } : x)))} />
              </div>
            ))}
            <Button type="button" variant="outline" size="sm" disabled={v.instrucoes.length >= 20}
              onClick={() => set("instrucoes", [...v.instrucoes, { titulo: `Instrução ${v.instrucoes.length + 1}`, texto: "" }])}>
              <Plus /> Adicionar instrução
            </Button>
            <Variaveis />
          </TabsContent>

          <TabsContent value="capa" className="space-y-4">
            <Field label="Observação" dica="Texto fixo do modelo, logo depois dos dados do cliente (antes dos itens).">
              <Textarea rows={3} maxLength={3000} {...texto("observacao")} />
            </Field>
            <Field label="Instrução de pagamento" dica="Texto livre (favorecido, banco, agência, C/C, CNPJ...). Preenchida, substitui os dados bancários automáticos da emissora e as instruções de Configurações; vazia, sai o automático.">
              <Textarea rows={4} maxLength={2000} {...texto("instrucoes_pagamento")} />
            </Field>
            <Field label="Texto depois dos totais">
              <Textarea rows={2} maxLength={3000} {...texto("texto_final")} />
            </Field>
            <Variaveis />
          </TabsContent>

          <TabsContent value="aparece" className="grid gap-2 sm:grid-cols-2">
            {O_QUE_APARECE.map((c) => (
              <Liga key={c.campo} checked={v[c.campo]} onChange={(x) => set(c.campo, x)} rotulo={c.rotulo} dica={c.dica}
                disabled={c.campo === "mostrar_pix" && !v.mostrar_pagamento} />
            ))}
          </TabsContent>
        </Tabs>
      </fieldset>
    </FormDialog>
  );
}

/** A tela: lista dos modelos com Novo, Editar, Duplicar, Definir padrão, Pré-visualizar e Excluir. */
export function ModelosNota() {
  const qc = useQueryClient();
  const { pode } = useAuth();
  const podeEditar = pode("cfg_faturamento.editar");
  const modelos = useModelosNota();
  const [tipo, setTipo] = useState<"" | TipoModeloNota>("");
  const [busca, setBusca] = useState("");
  const [dialogo, setDialogo] = useState<{ editando: ModeloNotaOut | null; base: ModeloNotaIn; chave: number } | null>(null);
  const [excluir, setExcluir] = useState<ModeloNotaOut | null>(null);
  const invalidar = () => qc.invalidateQueries({ queryKey: CHAVE_MODELOS_NOTA });

  const acao = useMutation({
    mutationFn: ({ m, o }: { m: ModeloNotaOut; o: "duplicar" | "padrao" }) => api.post<ModeloNotaOut>(`/faturamento/modelos-nota/${m.id}/${o}`),
    onSuccess: (r, { o }) => {
      toast.success(o === "duplicar" ? `“${r.nome}” criado` : `“${r.nome}” agora é o padrão da ${SIGLA_TIPO[r.tipo]}`);
      invalidar();
    },
    onError: (e) => toast.error(erroMsg(e)),
  });
  const remover = useMutation({
    mutationFn: (m: ModeloNotaOut) => api.del<{ mensagem: string }>(`/faturamento/modelos-nota/${m.id}`),
    onSuccess: (r) => {
      toast.success(r.mensagem);
      setExcluir(null);
      invalidar();
    },
    onError: (e) => toast.error(erroMsg(e)),
  });
  const previa = (m: ModeloNotaOut) =>
    abrirArquivo(`/faturamento/modelos-nota/${m.id}/previa.pdf`).catch((e) => toast.error(erroMsg(e)));

  const termo = busca.trim().toLowerCase();
  const lista = (modelos.data ?? []).filter((m) => (!tipo || m.tipo === tipo) && (!termo || m.nome.toLowerCase().includes(termo)));
  const abrirNovo = (t: TipoModeloNota) => setDialogo({ editando: null, base: vazio(t), chave: Date.now() });

  return (
    <section className="card-surface overflow-hidden" aria-labelledby="modelos-t">
      <header className="flex flex-wrap items-start gap-3 border-b p-4">
        <span className="grid size-10 shrink-0 place-items-center rounded-xl bg-brand/10 text-info-ink">
          <FileText className="size-5" />
        </span>
        <div className="min-w-0 flex-1">
          <h2 id="modelos-t" className="font-semibold">Modelo de Notas</h2>
          <p className="text-sm text-muted-foreground">
            O desenho do PDF da NH (honorários) e da ND (despesas). O padrão de cada tipo vale para todo cliente; no cadastro do cliente dá para escolher outro.
          </p>
        </div>
      </header>
      <div className="flex flex-wrap items-center gap-2 border-b bg-muted/30 p-3">
        <Input aria-label="Buscar modelo" placeholder="Buscar pelo nome" value={busca} onChange={(e) => setBusca(e.target.value)} className="h-9 w-full sm:w-64" />
        <NativeSelect aria-label="Tipo" value={tipo} onChange={(e) => setTipo(e.target.value as "" | TipoModeloNota)} className="w-40">
          <option value="">NH e ND</option>
          <option value="honorarios">Só NH</option>
          <option value="despesas">Só ND</option>
        </NativeSelect>
        {podeEditar && (
          <div className="ml-auto flex gap-2">
            <Button type="button" variant="outline" onClick={() => abrirNovo("despesas")}>
              <Plus /> Novo modelo de ND
            </Button>
            <Button type="button" onClick={() => abrirNovo("honorarios")}>
              <Plus /> Novo modelo de NH
            </Button>
          </div>
        )}
      </div>
      {modelos.isPending ? (
        <div className="space-y-2 p-3">
          {[0, 1, 2].map((i) => (
            <Skeleton key={i} className="h-12 rounded-lg" />
          ))}
        </div>
      ) : lista.length === 0 ? (
        <EmptyState icone={FileText} titulo="Nenhum modelo encontrado" descricao="Mude a busca ou o filtro de tipo." />
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="border-b text-left text-xs text-muted-foreground">
              <tr>
                <th className="px-4 py-2 font-medium">Nome</th>
                <th className="px-2 py-2 font-medium">Tipo</th>
                <th className="px-2 py-2 font-medium">Layout</th>
                <th className="px-2 py-2 text-right font-medium">Clientes</th>
                <th className="px-2 py-2 font-medium">Situação</th>
                <th className="w-10" />
              </tr>
            </thead>
            <tbody className="divide-y">
              {lista.map((m) => (
                <tr key={m.id} className={cn("hover:bg-muted/30", !m.ativo && "text-muted-foreground")}>
                  <td className="px-4 py-2.5">
                    <button type="button" className="text-left font-medium hover:underline" onClick={() => setDialogo({ editando: m, base: paraForm(m), chave: Date.now() })}>
                      {m.nome}
                    </button>
                    <span className="ml-2 inline-flex gap-1 align-middle">
                      {m.padrao && <Pill tom="brand">Padrão</Pill>}
                      {m.sistema && <Pill tom="neutral">Sistema</Pill>}
                      {m.idioma === "en" && <Pill tom="info">Inglês</Pill>}
                    </span>
                  </td>
                  <td className="px-2 py-2.5 font-mono text-xs">{SIGLA_TIPO[m.tipo]}</td>
                  <td className="max-w-[360px] truncate px-2 py-2.5 text-xs text-muted-foreground" title={nomeDoLayout(m)}>{nomeDoLayout(m)}</td>
                  <td className="px-2 py-2.5 text-right tabular-nums">{m.padrao ? <span className="text-xs text-muted-foreground">os demais</span> : m.clientes}</td>
                  <td className="px-2 py-2.5">{m.ativo ? <Pill tom="success">Ativo</Pill> : <Pill tom="neutral">Desativado</Pill>}</td>
                  <td className="px-2 py-2.5">
                    <DropdownMenu>
                      <DropdownMenuTrigger render={<Button variant="ghost" size="icon-xs" aria-label={`Ações do modelo ${m.nome}`} />}>
                        <MoreHorizontal />
                      </DropdownMenuTrigger>
                      <DropdownMenuContent align="end">
                        <DropdownMenuItem onClick={() => setDialogo({ editando: m, base: paraForm(m), chave: Date.now() })}>
                          <Pencil /> {podeEditar ? "Editar" : "Ver"}
                        </DropdownMenuItem>
                        <DropdownMenuItem onClick={() => void previa(m)}>
                          <Eye /> Pré-visualizar PDF
                        </DropdownMenuItem>
                        {podeEditar && (
                          <>
                            <DropdownMenuItem onClick={() => acao.mutate({ m, o: "duplicar" })}>
                              <Copy /> Duplicar
                            </DropdownMenuItem>
                            {!m.padrao && (
                              <DropdownMenuItem onClick={() => acao.mutate({ m, o: "padrao" })}>
                                <Star /> Definir como padrão da {SIGLA_TIPO[m.tipo]}
                              </DropdownMenuItem>
                            )}
                            {!m.sistema && !m.padrao && (
                              <>
                                <DropdownMenuSeparator />
                                <DropdownMenuItem variant="destructive" onClick={() => setExcluir(m)}>
                                  <Trash2 /> Excluir
                                </DropdownMenuItem>
                              </>
                            )}
                          </>
                        )}
                      </DropdownMenuContent>
                    </DropdownMenu>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {dialogo && (
        <ModeloDialog key={dialogo.chave} aberto onClose={() => setDialogo(null)} editando={dialogo.editando} base={dialogo.base} podeEditar={podeEditar} />
      )}
      <ConfirmDialog
        open={!!excluir}
        onOpenChange={(o) => !o && setExcluir(null)}
        titulo={`Excluir o modelo “${excluir?.nome ?? ""}”?`}
        descricao={
          excluir?.clientes
            ? `Ele é usado por ${excluir.clientes} cliente(s): troque o modelo desses clientes no cadastro deles, ou desative o modelo em vez de excluir.`
            : "O modelo é apagado. As notas já geradas não mudam."
        }
        confirmar="Excluir"
        destrutivo
        desabilitado={!!excluir?.clientes}
        carregando={remover.isPending}
        onConfirm={() => excluir && remover.mutate(excluir)}
      />
    </section>
  );
}
