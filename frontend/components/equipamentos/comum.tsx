"use client";

import { useQuery } from "@tanstack/react-query";
import { ImageOff, Package } from "lucide-react";

import { Pill } from "@/components/mayacorp/status-badge";
import { useFoto } from "@/hooks/use-foto";
import { api } from "@/lib/api";
import { type OpcoesEquipamentos, type SituacaoTermo, TOM_SITUACAO } from "@/lib/equipamentos";
import { cn } from "@/lib/utils";

/** Catálogos, pessoas da equipe e o próximo número (`GET /equipamentos/opcoes`). */
export function useOpcoesEquip() {
  return useQuery({
    queryKey: ["equipamentos", "opcoes"],
    queryFn: () => api.get<OpcoesEquipamentos>("/equipamentos/opcoes"),
    staleTime: 60_000,
  });
}

/** Miniatura de uma foto protegida (Bearer). `base` = "/equipamentos" (gestão) ou "/rh/eu/equipamentos" (Meu RH). */
export function FotoMini({
  id,
  base = "/equipamentos",
  className,
  alt = "Foto do equipamento",
}: {
  id: number | null | undefined;
  base?: string;
  className?: string;
  alt?: string;
}) {
  const src = useFoto(id ? `${base}/fotos/${id}` : null);
  return (
    <div className={cn("grid size-10 shrink-0 place-items-center overflow-hidden rounded-lg border bg-muted/50 text-muted-foreground", className)}>
      {src ? (
        // eslint-disable-next-line @next/next/no-img-element -- blob local (foto protegida por login)
        <img src={src} alt={alt} className="size-full object-cover" />
      ) : id ? (
        <ImageOff className="size-4 opacity-40" />
      ) : (
        <Package className="size-4 opacity-50" />
      )}
    </div>
  );
}

export function SituacaoTermoPill({ situacao, texto }: { situacao: SituacaoTermo; texto: string }) {
  return <Pill tom={TOM_SITUACAO[situacao]}>{texto}</Pill>;
}

export function garantiaPill(g: "vencida" | "vencendo" | "ok" | null) {
  if (g === "vencida") return <Pill tom="danger">Garantia vencida</Pill>;
  if (g === "vencendo") return <Pill tom="warning">Garantia vencendo</Pill>;
  return null;
}

/** Converte "" em null (os formulários mandam null para campo vazio). */
export const ouNull = (v: string | null | undefined) => (v == null || v.trim() === "" ? null : v.trim());
