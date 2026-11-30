"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { toast } from "sonner";

import { Field, FormSection, NativeSelect } from "@/components/mayacorp/form";
import { FormDialog } from "@/components/mayacorp/form-dialog";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { api } from "@/lib/api";
import type { Catalogo, EquipamentoIn, EquipamentoOut, PagoPor } from "@/lib/equipamentos";

import { ouNull, useOpcoesEquip } from "./comum";

type Form = Record<keyof EquipamentoIn, string>;

const CAMPOS: (keyof EquipamentoIn)[] = [
  "numero_item", "nome", "tipo_id", "categoria_id", "marca_id", "status_id", "modelo", "numero_serie", "hostname",
  "data_compra", "loja_compra", "valor_pago", "pago_por", "usuario_id", "posse", "telefone", "anydesk", "observacao",
  "sistema_operacional", "processador", "memoria_ram", "espaco_disco", "tela", "garantia_ate", "ficha_tecnica",
  "softwares_instalados",
];

function inicial(e: EquipamentoOut | null, numero: string, usuarioId?: number | null): Form {
  const f = Object.fromEntries(CAMPOS.map((c) => [c, e?.[c] == null ? "" : String(e[c])])) as Form;
  if (!e) {
    f.numero_item = numero;
    if (usuarioId) f.usuario_id = String(usuarioId);
  }
  return f;
}

function corpo(f: Form): EquipamentoIn {
  const id = (v: string) => (v ? Number(v) : null);
  return {
    numero_item: ouNull(f.numero_item),
    nome: f.nome.trim(),
    tipo_id: id(f.tipo_id),
    categoria_id: id(f.categoria_id),
    marca_id: id(f.marca_id),
    status_id: id(f.status_id),
    modelo: ouNull(f.modelo),
    numero_serie: ouNull(f.numero_serie),
    hostname: ouNull(f.hostname),
    data_compra: ouNull(f.data_compra),
    loja_compra: ouNull(f.loja_compra),
    valor_pago: ouNull(f.valor_pago.replace(",", ".")),
    pago_por: (ouNull(f.pago_por) as PagoPor | null) ?? null,
    usuario_id: id(f.usuario_id),
    posse: f.usuario_id ? null : ouNull(f.posse),
    telefone: ouNull(f.telefone),
    anydesk: ouNull(f.anydesk),
    observacao: ouNull(f.observacao),
    sistema_operacional: ouNull(f.sistema_operacional),
    processador: ouNull(f.processador),
    memoria_ram: ouNull(f.memoria_ram),
    espaco_disco: ouNull(f.espaco_disco),
    tela: ouNull(f.tela),
    garantia_ate: ouNull(f.garantia_ate),
    ficha_tecnica: ouNull(f.ficha_tecnica),
    softwares_instalados: ouNull(f.softwares_instalados),
  };
}

/** Cadastro e edição de um equipamento (todos os campos; o que não estiver na tela não é apagado). */
export function EquipamentoDialog(props: {
  open: boolean;
  onOpenChange: (o: boolean) => void;
  equipamento: EquipamentoOut | null;
  /** já abre com a posse desta pessoa (novo item a partir da ficha da pessoa) */
  usuarioId?: number | null;
  onSalvo?: (e: EquipamentoOut) => void;
}) {
  const op = useOpcoesEquip();
  if (!props.open || !op.data) return null;
  return <Interno key={props.equipamento?.id ?? "novo"} {...props} inicial={inicial(props.equipamento, op.data.proximo_numero, props.usuarioId)} />;
}

function Interno({
  open,
  onOpenChange,
  equipamento,
  onSalvo,
  inicial: ini,
}: {
  open: boolean;
  onOpenChange: (o: boolean) => void;
  equipamento: EquipamentoOut | null;
  onSalvo?: (e: EquipamentoOut) => void;
  inicial: Form;
}) {
  const qc = useQueryClient();
  const op = useOpcoesEquip();
  const [f, setF] = useState<Form>(ini);
  const set = (k: keyof EquipamentoIn) => (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement>) =>
    setF((o) => ({ ...o, [k]: e.target.value }));
  const salvar = useMutation({
    mutationFn: () =>
      equipamento
        ? api.put<EquipamentoOut>(`/equipamentos/${equipamento.id}`, corpo(f))
        : api.post<EquipamentoOut>("/equipamentos", corpo(f)),
    onSuccess: (r) => {
      toast.success(equipamento ? "Equipamento salvo" : `${r.nome} cadastrado`);
      qc.invalidateQueries({ queryKey: ["equipamentos"] });
      onSalvo?.(r);
      onOpenChange(false);
    },
    onError: (e: Error) => toast.error(e.message),
  });

  const cats = op.data?.catalogos;
  const sel = (cat: Catalogo, campo: keyof EquipamentoIn) => (
    <NativeSelect value={f[campo]} onChange={set(campo)}>
      <option value="">—</option>
      {(cats?.[cat] ?? [])
        .filter((c) => c.ativo || String(c.id) === f[campo])
        .map((c) => (
          <option key={c.id} value={c.id}>
            {c.nome}
            {!c.ativo ? " (inativo)" : ""}
          </option>
        ))}
    </NativeSelect>
  );

  return (
    <FormDialog
      open={open}
      onOpenChange={onOpenChange}
      titulo={equipamento ? `Editar ${equipamento.nome}` : "Novo equipamento"}
      descricao="Só o nome é obrigatório. Complete o resto quando tiver os dados."
      largura="xl"
      salvando={salvar.isPending}
      onSubmit={(e) => {
        e.preventDefault();
        if (!f.nome.trim()) return toast.error("Informe o nome do item.");
        salvar.mutate();
      }}
    >
      <div className="divide-y">
        <FormSection titulo="Identificação" descricao="O número continua a numeração que já existe.">
          <Field label="Nº do item">
            <Input value={f.numero_item} onChange={set("numero_item")} className="font-mono" />
          </Field>
          <Field label="Nome do item" obrigatorio>
            <Input value={f.nome} onChange={set("nome")} placeholder="Ex.: Notebook Dell Latitude" autoFocus />
          </Field>
          <Field label="Tipo">{sel("tipo", "tipo_id")}</Field>
          <Field label="Categoria">{sel("categoria", "categoria_id")}</Field>
          <Field label="Marca">{sel("marca", "marca_id")}</Field>
          <Field label="Modelo">
            <Input value={f.modelo} onChange={set("modelo")} />
          </Field>
          <Field label="Etiqueta de serviço / nº de série">
            <Input value={f.numero_serie} onChange={set("numero_serie")} className="font-mono" />
          </Field>
          <Field label="Hostname (nome na rede)">
            <Input value={f.hostname} onChange={set("hostname")} className="font-mono" />
          </Field>
          <Field label="Status">{sel("status", "status_id")}</Field>
        </FormSection>
  
        <FormSection titulo="Com quem está" descricao="Escolha alguém da equipe. Sem ninguém, escreva o nome no campo livre.">
          <Field label="Pessoa da equipe">
            <NativeSelect value={f.usuario_id} onChange={set("usuario_id")}>
              <option value="">Ninguém (estoque ou pessoa de fora)</option>
              {(op.data?.pessoas ?? [])
                .filter((p) => p.ativo || String(p.id) === f.usuario_id)
                .map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.nome}
                    {!p.ativo ? " (inativo)" : ""}
                  </option>
                ))}
            </NativeSelect>
          </Field>
          <Field label="Posse (texto livre)" dica={f.usuario_id ? "Com alguém da equipe escolhido, este campo é ignorado." : undefined}>
            <Input value={f.posse} onChange={set("posse")} disabled={!!f.usuario_id} placeholder="Ex.: Estoque, sala 3" />
          </Field>
          <Field label="Telefone">
            <Input value={f.telefone} onChange={set("telefone")} />
          </Field>
          <Field label="AnyDesk">
            <Input value={f.anydesk} onChange={set("anydesk")} className="font-mono" />
          </Field>
        </FormSection>
  
        <FormSection titulo="Compra">
          <Field label="Data da compra">
            <Input type="date" value={f.data_compra} onChange={set("data_compra")} />
          </Field>
          <Field label="Loja">
            <Input value={f.loja_compra} onChange={set("loja_compra")} />
          </Field>
          <Field label="Valor pago (R$)">
            <Input inputMode="decimal" value={f.valor_pago} onChange={set("valor_pago")} className="font-mono" placeholder="0,00" />
          </Field>
          <Field label="Pago por">
            <NativeSelect value={f.pago_por} onChange={set("pago_por")}>
              <option value="">—</option>
              {(op.data?.pago_por ?? []).map((p) => (
                <option key={p.value} value={p.value}>
                  {p.label}
                </option>
              ))}
            </NativeSelect>
          </Field>
          <Field label="Garantia até">
            <Input type="date" value={f.garantia_ate} onChange={set("garantia_ate")} />
          </Field>
        </FormSection>
  
        <FormSection titulo="Configuração" descricao="Para computadores. “Completar dados” lê o que já está escrito no nome e no modelo.">
          <Field label="Sistema operacional">
            <Input value={f.sistema_operacional} onChange={set("sistema_operacional")} />
          </Field>
          <Field label="Processador">
            <Input value={f.processador} onChange={set("processador")} />
          </Field>
          <Field label="Memória RAM">
            <Input value={f.memoria_ram} onChange={set("memoria_ram")} />
          </Field>
          <Field label="Disco">
            <Input value={f.espaco_disco} onChange={set("espaco_disco")} />
          </Field>
          <Field label="Tela">
            <Input value={f.tela} onChange={set("tela")} />
          </Field>
        </FormSection>
  
        <FormSection titulo="Observações">
          <Field label="Estado e observações" className="sm:col-span-2">
            <Textarea value={f.observacao} onChange={set("observacao")} rows={3} placeholder="Estado de conservação, cor, acessórios." />
          </Field>
          <Field label="Ficha técnica" className="sm:col-span-2">
            <Textarea value={f.ficha_tecnica} onChange={set("ficha_tecnica")} rows={3} />
          </Field>
          <Field label="Softwares instalados" className="sm:col-span-2">
            <Textarea value={f.softwares_instalados} onChange={set("softwares_instalados")} rows={3} className="font-mono text-xs" />
          </Field>
        </FormSection>
      </div>
    </FormDialog>
  );
}
