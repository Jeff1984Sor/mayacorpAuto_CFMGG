// Seções de outros módulos do RH no portal Meu RH (/meu-rh), cada uma com as próprias rotas /rh/eu/... (livres:
// cada pessoa vê só o que é dela). Cada seção só aparece se o módulo está no plano do escritório (lib/recursos.ts).

import type React from "react";

import { MeusEquipamentos } from "@/components/equipamentos/meu";
import { MeusReembolsosCompacto } from "@/components/reembolsos/comum";
import { MeuOnboarding, MeusBeneficios, MinhasFerias } from "@/components/rh_ausencias/meu";
import { MeuPonto, MinhasAvaliacoes } from "@/components/rh_ponto/meu";
import { MeusTreinamentos } from "@/components/rh_treinamentos/meu";

export interface SecaoMeuRH {
  id: string;
  titulo: string;
  /** recurso do plano do escritório (backend: app/controle/planos.py) */
  recurso: string;
  Componente: React.ComponentType;
}

export const MEU_RH_EXTRAS: SecaoMeuRH[] = [
  { id: "ponto", titulo: "Ponto", recurso: "rh_ponto", Componente: MeuPonto },
  { id: "ferias", titulo: "Férias e ausências", recurso: "rh_ferias", Componente: MinhasFerias },
  { id: "treinamentos", titulo: "Treinamentos", recurso: "rh_talentos", Componente: MeusTreinamentos },
  { id: "onboarding", titulo: "Onboarding", recurso: "rh_ferias", Componente: MeuOnboarding },
  { id: "avaliacoes", titulo: "Avaliações", recurso: "rh_talentos", Componente: MinhasAvaliacoes },
  { id: "beneficios", titulo: "Benefícios", recurso: "rh_ferias", Componente: MeusBeneficios },
  { id: "equipamentos", titulo: "Equipamentos", recurso: "equipamentos", Componente: MeusEquipamentos },
  // os reembolsos não dependem do RH: também ficam em /reembolsos (menu Geral › Meus reembolsos), para todo usuário
  { id: "reembolsos", titulo: "Reembolsos", recurso: "rh", Componente: MeusReembolsosCompacto },
];
