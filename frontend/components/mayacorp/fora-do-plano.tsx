"use client";

import { Gem } from "lucide-react";
import Link from "next/link";

import { Button } from "@/components/ui/button";
import { ROTULO_RECURSO } from "@/lib/recursos";

import { EmptyState } from "./empty-state";

/** Tela mostrada no lugar da página quando o recurso não está no plano do escritório (ver lib/recursos.ts). */
export function ForaDoPlano({ recurso }: { recurso?: string | null }) {
  const nome = recurso ? ROTULO_RECURSO[recurso] : undefined;
  return (
    <EmptyState
      icone={Gem}
      titulo="Recurso não incluído no seu plano"
      descricao={
        <>
          {nome ? (
            <>
              <strong className="font-medium text-foreground">{nome}</strong> não faz parte do plano do escritório.
            </>
          ) : (
            "Esta parte do sistema não faz parte do plano do escritório."
          )}{" "}
          Veja os planos e o que cada um libera em Minha conta › Meu plano.
        </>
      }
      acao={
        <div className="flex flex-wrap justify-center gap-2">
          <Button render={<Link href="/minha-conta/plano" />}>Ver meu plano</Button>
          <Button variant="outline" render={<Link href="/" />}>
            Voltar ao início
          </Button>
        </div>
      }
      className="py-20"
    />
  );
}
