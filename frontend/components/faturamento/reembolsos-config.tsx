"use client";

/** Configurações › Faturamento › Reembolsos. Só administradores aprovam; aqui ficam o comprovante e o limite (alerta). */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { HandCoins, Loader2 } from "lucide-react";
import { useEffect, useState } from "react";
import { toast } from "sonner";

import { Field } from "@/components/mayacorp/form";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { Switch } from "@/components/ui/switch";
import { api } from "@/lib/api";
import { paraBr, paraDecimalApi } from "@/lib/financeiro";

interface ConfigReembolso {
  exige_comprovante: boolean;
  limite: string | null;
}

export function ReembolsosConfig() {
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["fat", "config-reembolsos"], queryFn: () => api.get<ConfigReembolso>("/faturamento/config/reembolsos") });
  const [exige, setExige] = useState(true);
  const [limite, setLimite] = useState("");
  /* eslint-disable react-hooks/set-state-in-effect -- carrega do servidor */
  useEffect(() => {
    if (!q.data) return;
    setExige(q.data.exige_comprovante);
    setLimite(q.data.limite ? paraBr(q.data.limite) : "");
  }, [q.data]);
  /* eslint-enable react-hooks/set-state-in-effect */
  const salvar = useMutation({
    mutationFn: () => api.put<ConfigReembolso>("/faturamento/config/reembolsos", { exige_comprovante: exige, limite: limite.trim() ? paraDecimalApi(limite) : null }),
    onSuccess: () => {
      toast.success("Regras de reembolso salvas");
      qc.invalidateQueries({ queryKey: ["fat", "config-reembolsos"] });
      qc.invalidateQueries({ queryKey: ["reembolsos"] });
    },
  });
  if (q.isPending) return <Skeleton className="h-48 rounded-2xl" />;
  return (
    <div className="card-surface space-y-5 p-5">
      <div className="flex items-start gap-3">
        <span className="grid size-9 shrink-0 place-items-center rounded-xl bg-brand/10 text-info-ink">
          <HandCoins className="size-[18px]" />
        </span>
        <div>
          <h3 className="font-semibold">Pedidos de reembolso</h3>
          <p className="text-sm text-muted-foreground">
            O profissional pede o reembolso de uma despesa do caso que pagou do próprio bolso. Só administradores aprovam ou recusam (inclusive os próprios pedidos);
            quem tem a permissão Reembolsos vê a tela Financeiro › Reembolsos e paga.
          </p>
        </div>
      </div>
      <label className="flex items-start gap-2 text-sm">
        <Switch checked={exige} onCheckedChange={setExige} aria-label="Exigir comprovante" />
        <span>
          Exigir comprovante
          <span className="block text-xs text-muted-foreground">O pedido sem recibo anexado não pode ser aprovado.</span>
        </span>
      </label>
      <Field label="Limite por pedido (alerta)" htmlFor="rb-limite" dica="Pedidos acima deste valor aparecem com um alerta na tela de reembolsos. Vazio = sem alerta.">
        <Input id="rb-limite" className="max-w-48 font-mono" inputMode="decimal" placeholder="0,00" value={limite} onChange={(e) => setLimite(e.target.value.replace(/[^\d,.]/g, ""))} />
      </Field>
      <Button onClick={() => salvar.mutate()} disabled={salvar.isPending}>
        {salvar.isPending && <Loader2 className="animate-spin" />} Salvar
      </Button>
    </div>
  );
}
