"use client";

import { useState } from "react";
import { toast } from "sonner";

import { Field } from "@/components/mayacorp/form";
import { FormDialog } from "@/components/mayacorp/form-dialog";

import { DespesaDialog } from "./despesas-ia";
import { CasoCombo } from "./tarefas";

/** Atalho "Lançar despesa" (início): escolhe o caso e abre a mesma janela de despesa da ficha do caso. */
export function LancarDespesa({ open, onOpenChange }: { open: boolean; onOpenChange: (o: boolean) => void }) {
  const [casoId, setCasoId] = useState<number | null>(null);
  const [lancando, setLancando] = useState<number | null>(null);
  return (
    <>
      <FormDialog
        open={open}
        onOpenChange={(o) => {
          if (!o) setCasoId(null);
          onOpenChange(o);
        }}
        titulo="Lançar despesa"
        descricao="Escolha o caso da despesa."
        rotuloSalvar="Continuar"
        onSubmit={(e) => {
          e.preventDefault();
          if (!casoId) return toast.error("Escolha o caso.");
          setLancando(casoId);
          setCasoId(null);
          onOpenChange(false);
        }}
      >
        <Field label="Caso" obrigatorio htmlFor="ld-caso">
          <CasoCombo id="ld-caso" value={casoId} onChange={setCasoId} rotuloVazio="Escolha o caso…" />
        </Field>
      </FormDialog>
      <DespesaDialog open={lancando !== null} onOpenChange={(o) => !o && setLancando(null)} casoId={lancando ?? 0} despesa={null} />
    </>
  );
}
