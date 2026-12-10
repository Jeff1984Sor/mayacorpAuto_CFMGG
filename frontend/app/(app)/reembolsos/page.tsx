"use client";

import { HandCoins } from "lucide-react";

import { MeusReembolsos } from "@/components/reembolsos/comum";
import { PageHeader } from "@/components/mayacorp/page-header";

/** Meus reembolsos: qualquer usuário pede e acompanha os seus (não depende do RH nem de permissão). */
export default function MeusReembolsosPage() {
  return (
    <div className="mx-auto max-w-6xl">
      <PageHeader
        titulo="Meus reembolsos"
        descricao="Despesas de casos que você pagou do próprio bolso: peça o reembolso com o recibo e acompanhe a aprovação e o pagamento."
        icone={HandCoins}
      />
      <MeusReembolsos />
    </div>
  );
}
