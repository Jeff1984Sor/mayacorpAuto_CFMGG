"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";
import { toast } from "sonner";

import { ConfirmDialog } from "@/components/mayacorp/confirm-dialog";
import { Switch } from "@/components/ui/switch";
import type { ClienteSaaS } from "@/lib/admin";
import { ApiError, api } from "@/lib/api";

/**
 * O preço de quem tem a mensalidade cobrada pelo Faturamento: o valor das regras recorrentes do cliente
 * ("R$ 1.500,00/mês · cobrado pelo Faturamento"). Sem regra, o aviso leva à aba Cobranças da ficha.
 */
export function PrecoFaturamento({ cli, link = true }: { cli: ClienteSaaS; link?: boolean }) {
  const p = cli.cobranca_faturamento;
  if (!p) return null;
  if (p.regras > 0) return <>{p.texto}</>;
  return (
    <span className="text-warning-ink">
      {p.texto}
      {link && (
        <>
          {" · "}
          <Link
            href={`/admin/clientes/${cli.id}?aba=cobrancas`}
            className="underline underline-offset-2"
            onClick={(e) => e.stopPropagation()}
          >
            criar a regra na aba Cobranças
          </Link>
        </>
      )}
    </span>
  );
}

type Resposta = ClienteSaaS & { mensalidades_em_aberto: number; cartao_cancelado: boolean };

/** Interruptor "Mensalidade cobrada pelo Faturamento", na caixa Dados comerciais da ficha (só quem usa o MayaJus). */
export function InterruptorMensalidade({ cli }: { cli: ClienteSaaS }) {
  const qc = useQueryClient();
  const [cartao, setCartao] = useState<string | null>(null);
  const mudar = useMutation({
    mutationFn: (v: { ligado: boolean; cancelar_cartao?: boolean }) =>
      api.put<Resposta>(`/admin/clientes/${cli.id}/mensalidade-faturamento`, v),
    onSuccess: (r) => {
      setCartao(null);
      qc.invalidateQueries({ queryKey: ["admin"] });
      if (!r.mensalidade_pelo_faturamento) {
        toast.success("A mensalidade volta a ser gerada pelo plano, a partir da próxima.");
        return;
      }
      const avisos = [
        r.cartao_cancelado && "A assinatura do cartão foi cancelada no Mercado Pago.",
        r.mensalidades_em_aberto > 0 &&
          `Há ${r.mensalidades_em_aberto} mensalidade(s) do plano em aberto: cancele na aba Cobranças se não valem mais.`,
      ].filter(Boolean);
      toast.success("Mensalidade passa a ser cobrada pelo Faturamento.", {
        description: avisos.join(" ") || undefined,
        duration: avisos.length ? 12000 : undefined,
      });
    },
    onError: (e, v) => {
      if (e instanceof ApiError && e.status === 409 && v.ligado && !v.cancelar_cartao) setCartao(e.message);
      else toast.error(e.message);
    },
  });

  return (
    <div className="rounded-lg border p-3">
      <label className="flex items-start justify-between gap-3">
        <span>
          <span className="block text-sm font-medium">Mensalidade cobrada pelo Faturamento</span>
          <span className="block text-xs text-muted-foreground">
            Não gerar a mensalidade do plano. Para preço negociado: o cliente paga pela regra recorrente da aba
            Cobranças (fatura e nota), e o preço de tabela do plano não aparece em lugar nenhum. O plano continua
            definindo os recursos e os limites; não há cartão recorrente, excedentes nem desconto por indicação
            automático. Cobranças avulsas continuam valendo.
          </span>
        </span>
        <Switch
          checked={cli.mensalidade_pelo_faturamento}
          disabled={mudar.isPending}
          onCheckedChange={(v) => mudar.mutate({ ligado: v })}
          aria-label="Mensalidade cobrada pelo Faturamento"
        />
      </label>
      <ConfirmDialog
        open={!!cartao}
        onOpenChange={(o) => !o && setCartao(null)}
        titulo="Cancelar o cartão recorrente?"
        descricao={`${cartao ?? ""} Confirmando, a assinatura é cancelada agora no Mercado Pago e a mensalidade passa a ser cobrada pelo Faturamento.`}
        confirmar="Cancelar o cartão e ligar"
        destrutivo
        carregando={mudar.isPending}
        onConfirm={() => mudar.mutate({ ligado: true, cancelar_cartao: true })}
      />
    </div>
  );
}
