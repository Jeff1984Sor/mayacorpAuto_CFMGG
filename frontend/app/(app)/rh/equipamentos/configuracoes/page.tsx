"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, Loader2, Plus, RotateCcw, Settings, Trash2, X } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { ConfirmDialog } from "@/components/mayacorp/confirm-dialog";
import { EmailChips } from "@/components/mayacorp/email-chips";
import { Field } from "@/components/mayacorp/form";
import { PageHeader } from "@/components/mayacorp/page-header";
import { Pill } from "@/components/mayacorp/status-badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { Switch } from "@/components/ui/switch";
import { Textarea } from "@/components/ui/textarea";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { type Catalogo, type CatalogoOut, type ConfigEquipamentos, ROTULO_CATALOGO_PLURAL } from "@/lib/equipamentos";

const ORDEM: Catalogo[] = ["tipo", "categoria", "marca", "status"];

function Linha({ c, podeEditar, podeExcluir, onExcluir }: { c: CatalogoOut; podeEditar: boolean; podeExcluir: boolean; onExcluir: () => void }) {
  const qc = useQueryClient();
  const [nome, setNome] = useState<string | null>(null);
  const salvar = useMutation({
    mutationFn: (d: { nome: string; ativo: boolean }) => api.put(`/equipamentos/catalogos/${c.id}`, d),
    onSuccess: () => {
      setNome(null);
      qc.invalidateQueries({ queryKey: ["equipamentos"] });
    },
    onError: (e: Error) => toast.error(e.message),
  });
  return (
    <li className="flex items-center gap-2 py-1.5">
      {nome !== null ? (
        <>
          <Input
            autoFocus
            value={nome}
            onChange={(e) => setNome(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && nome.trim()) salvar.mutate({ nome: nome.trim(), ativo: c.ativo });
              if (e.key === "Escape") setNome(null);
            }}
            className="h-8"
            aria-label={`Novo nome de ${c.nome}`}
          />
          <Button size="icon-sm" variant="ghost" aria-label="Salvar" onClick={() => nome.trim() && salvar.mutate({ nome: nome.trim(), ativo: c.ativo })}>
            <Check />
          </Button>
          <Button size="icon-sm" variant="ghost" aria-label="Cancelar" onClick={() => setNome(null)}>
            <X />
          </Button>
        </>
      ) : (
        <>
          <button
            type="button"
            disabled={!podeEditar}
            onClick={() => setNome(c.nome)}
            className={`min-w-0 flex-1 truncate text-left text-sm ${c.ativo ? "" : "text-muted-foreground line-through"}`}
            title={podeEditar ? "Clique para renomear" : undefined}
          >
            {c.nome}
          </button>
          {c.em_uso > 0 && <Pill tom="neutral">{c.em_uso}</Pill>}
          {podeEditar && (
            <Switch
              checked={c.ativo}
              onCheckedChange={(v) => salvar.mutate({ nome: c.nome, ativo: !!v })}
              aria-label={c.ativo ? `Desativar ${c.nome}` : `Ativar ${c.nome}`}
            />
          )}
          {podeExcluir && (
            <Button size="icon-sm" variant="ghost" className="text-danger" aria-label={`Excluir ${c.nome}`} onClick={onExcluir}>
              <Trash2 />
            </Button>
          )}
        </>
      )}
    </li>
  );
}

function ListaCatalogo({ cat, itens, podeEditar, podeExcluir }: { cat: Catalogo; itens: CatalogoOut[]; podeEditar: boolean; podeExcluir: boolean }) {
  const qc = useQueryClient();
  const [novo, setNovo] = useState("");
  const [excluir, setExcluir] = useState<CatalogoOut | null>(null);
  const criar = useMutation({
    mutationFn: () => api.post("/equipamentos/catalogos", { catalogo: cat, nome: novo.trim() }),
    onSuccess: () => {
      setNovo("");
      qc.invalidateQueries({ queryKey: ["equipamentos"] });
    },
    onError: (e: Error) => toast.error(e.message),
  });
  const remover = useMutation({
    mutationFn: (id: number) => api.del<{ mensagem: string }>(`/equipamentos/catalogos/${id}`),
    onSuccess: (r) => {
      toast.success(r.mensagem);
      setExcluir(null);
      qc.invalidateQueries({ queryKey: ["equipamentos"] });
    },
  });
  return (
    <section className="card-surface p-4">
      <h3 className="mb-2 text-sm font-semibold">{ROTULO_CATALOGO_PLURAL[cat]}</h3>
      <ul className="divide-y">
        {itens.map((c) => (
          <Linha key={c.id} c={c} podeEditar={podeEditar} podeExcluir={podeExcluir} onExcluir={() => setExcluir(c)} />
        ))}
        {itens.length === 0 && <li className="py-2 text-sm text-muted-foreground">Nenhum item.</li>}
      </ul>
      {podeEditar && (
        <form
          className="mt-3 flex gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            if (novo.trim()) criar.mutate();
          }}
        >
          <Input value={novo} onChange={(e) => setNovo(e.target.value)} placeholder="Novo item" className="h-8" maxLength={100} aria-label={`Novo item em ${ROTULO_CATALOGO_PLURAL[cat]}`} />
          <Button type="submit" size="sm" variant="outline" disabled={!novo.trim() || criar.isPending}>
            <Plus /> Incluir
          </Button>
        </form>
      )}
      <ConfirmDialog
        open={!!excluir}
        onOpenChange={(o) => !o && setExcluir(null)}
        titulo={`Excluir “${excluir?.nome ?? ""}”?`}
        descricao={excluir?.em_uso ? `Está em ${excluir.em_uso} equipamento(s): será só desativado (some das listas de escolha).` : "O item sai da lista."}
        confirmar={excluir?.em_uso ? "Desativar" : "Excluir"}
        destrutivo
        carregando={remover.isPending}
        onConfirm={() => excluir && remover.mutate(excluir.id)}
      />
    </section>
  );
}

function TextoTermo({ cfg, podeEditar }: { cfg: ConfigEquipamentos; podeEditar: boolean }) {
  const qc = useQueryClient();
  const [texto, setTexto] = useState(cfg.texto_termo);
  const [emails, setEmails] = useState(cfg.emails_financeiro);
  const salvar = useMutation({
    mutationFn: (t: string) => api.put<ConfigEquipamentos>("/equipamentos/config", { texto_termo: t, emails_financeiro: emails }),
    onSuccess: (r) => {
      setTexto(r.texto_termo);
      toast.success("Configuração salva. O texto vale para os próximos termos gerados.");
      qc.invalidateQueries({ queryKey: ["equipamentos", "config"] });
    },
    onError: (e: Error) => toast.error(e.message),
  });
  return (
    <section className="card-surface space-y-4 p-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-sm font-semibold">Texto do termo de responsabilidade</h2>
        {cfg.personalizado ? <Pill tom="brand">Personalizado</Pill> : <Pill tom="neutral">Texto padrão</Pill>}
      </div>
      <p className="text-sm text-muted-foreground">
        Vai no PDF e na tela de aceite, depois da lista de itens. O que está entre chaves é trocado na hora:
      </p>
      <ul className="flex flex-wrap gap-2 text-xs">
        {cfg.marcadores.map((m) => (
          <li key={m.chave}>
            <button
              type="button"
              disabled={!podeEditar}
              className="rounded-md border bg-muted/40 px-2 py-1 font-mono hover:bg-muted"
              title={m.descricao}
              onClick={() => setTexto((t) => t + m.chave)}
            >
              {m.chave}
            </button>{" "}
            <span className="text-muted-foreground">{m.descricao}</span>
          </li>
        ))}
      </ul>
      <Textarea value={texto} onChange={(e) => setTexto(e.target.value)} rows={18} disabled={!podeEditar} className="text-sm" aria-label="Texto do termo" />
      <Field label="E-mails do financeiro" dica="Já vêm preenchidos no “Avisar o financeiro”.">
        <EmailChips value={emails} onChange={setEmails} placeholder="financeiro@escritorio.com.br" />
      </Field>
      {podeEditar && (
        <div className="flex flex-wrap justify-end gap-2">
          <Button variant="outline" onClick={() => setTexto(cfg.texto_padrao)}>
            <RotateCcw /> Voltar ao texto padrão
          </Button>
          <Button disabled={salvar.isPending || !texto.trim()} onClick={() => salvar.mutate(texto)}>
            {salvar.isPending && <Loader2 className="animate-spin" />} Salvar
          </Button>
        </div>
      )}
    </section>
  );
}

export default function ConfiguracoesEquipamentosPage() {
  const { pode } = useAuth();
  const podeEditar = pode("equipamentos.editar");
  const podeExcluir = pode("equipamentos.excluir");
  const cats = useQuery({ queryKey: ["equipamentos", "catalogos"], queryFn: () => api.get<CatalogoOut[]>("/equipamentos/catalogos") });
  const cfg = useQuery({ queryKey: ["equipamentos", "config"], queryFn: () => api.get<ConfigEquipamentos>("/equipamentos/config") });
  return (
    <div>
      <PageHeader
        titulo="Configurações dos equipamentos"
        descricao="As listas de escolha do cadastro e o texto do termo de responsabilidade."
        icone={Settings}
        migalhas={[{ label: "RH", href: "/rh" }, { label: "Equipamentos", href: "/rh/equipamentos" }, { label: "Configurações" }]}
      />
      <div className="space-y-5">
        {cats.isPending ? (
          <Skeleton className="h-60 w-full" />
        ) : (
          <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
            {ORDEM.map((c) => (
              <ListaCatalogo key={c} cat={c} itens={(cats.data ?? []).filter((i) => i.catalogo === c)} podeEditar={podeEditar} podeExcluir={podeExcluir} />
            ))}
          </div>
        )}
        {cfg.data ? <TextoTermo key={cfg.dataUpdatedAt} cfg={cfg.data} podeEditar={podeEditar} /> : <Skeleton className="h-96 w-full" />}
      </div>
    </div>
  );
}
