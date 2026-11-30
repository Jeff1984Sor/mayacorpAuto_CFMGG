// Seções de outros módulos do RH no portal Meu RH (/meu-rh), cada uma com as próprias rotas /rh/eu/... (livres:
// cada pessoa vê só o que é dela).

import type React from "react";

import { MeusEquipamentos } from "@/components/equipamentos/meu";
import { MeuOnboarding, MeusBeneficios, MinhasFerias } from "@/components/rh_ausencias/meu";
import { MeuPonto, MinhasAvaliacoes } from "@/components/rh_ponto/meu";
import { MeusTreinamentos } from "@/components/rh_treinamentos/meu";

export interface SecaoMeuRH {
  id: string;
  titulo: string;
  Componente: React.ComponentType;
}

export const MEU_RH_EXTRAS: SecaoMeuRH[] = [
  { id: "ponto", titulo: "Ponto", Componente: MeuPonto },
  { id: "ferias", titulo: "Férias e ausências", Componente: MinhasFerias },
  { id: "treinamentos", titulo: "Treinamentos", Componente: MeusTreinamentos },
  { id: "onboarding", titulo: "Onboarding", Componente: MeuOnboarding },
  { id: "avaliacoes", titulo: "Avaliações", Componente: MinhasAvaliacoes },
  { id: "beneficios", titulo: "Benefícios", Componente: MeusBeneficios },
  { id: "equipamentos", titulo: "Equipamentos", Componente: MeusEquipamentos },
];
