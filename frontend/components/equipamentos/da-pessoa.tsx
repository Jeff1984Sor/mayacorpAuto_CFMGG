"use client";

import { useAuth } from "@/lib/auth";

import { PainelEquipamentosPessoa } from "./painel-pessoa";

/** Aba "Equipamentos" da ficha do colaborador no RH. Sem a permissão de equipamentos, não mostra nada. */
export function EquipamentosDaPessoa({ usuarioId }: { usuarioId: number }) {
  const { pode } = useAuth();
  if (!pode("equipamentos.ver")) return <p className="text-sm text-muted-foreground">Seu perfil de acesso não inclui os equipamentos.</p>;
  return <PainelEquipamentosPessoa usuarioId={usuarioId} />;
}
