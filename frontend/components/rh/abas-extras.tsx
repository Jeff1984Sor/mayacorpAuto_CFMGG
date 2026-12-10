// Abas que outros módulos do RH acrescentam à ficha do colaborador (/rh/colaboradores/[id]).
// Cada aba só aparece para quem tem a permissão do módulo e se o módulo está no plano do escritório (lib/recursos.ts);
// o servidor recusaria os dados de qualquer jeito.

import type React from "react";

import { EquipamentosDaPessoa } from "@/components/equipamentos/da-pessoa";
import { BeneficiosDaPessoa, FeriasDaPessoa, OnboardingDaPessoa } from "@/components/rh_ausencias/da-pessoa";
import { DesempenhoDaPessoa, PontoDaPessoa } from "@/components/rh_ponto/da-pessoa";
import { TreinamentosDaPessoa } from "@/components/rh_treinamentos/da-pessoa";

export interface AbaExtra {
  id: string;
  label: string;
  permissao: string;
  /** recurso do plano do escritório (backend: app/controle/planos.py) */
  recurso: string;
  Componente: (p: { usuarioId: number }) => React.ReactNode;
}

export const ABAS_EXTRAS: AbaExtra[] = [
  { id: "ferias", label: "Férias e ausências", permissao: "rh_ausencias.ver", recurso: "rh_ferias", Componente: FeriasDaPessoa },
  { id: "ponto", label: "Ponto", permissao: "rh_ponto.ver", recurso: "rh_ponto", Componente: PontoDaPessoa },
  { id: "beneficios", label: "Benefícios", permissao: "rh_beneficios.ver", recurso: "rh_ferias", Componente: BeneficiosDaPessoa },
  { id: "onboarding", label: "Onboarding", permissao: "rh_onboarding.ver", recurso: "rh_ferias", Componente: OnboardingDaPessoa },
  { id: "desempenho", label: "Desempenho", permissao: "rh_desempenho.ver", recurso: "rh_talentos", Componente: DesempenhoDaPessoa },
  { id: "treinamentos", label: "Treinamentos", permissao: "rh_treinamentos.ver", recurso: "rh_talentos", Componente: TreinamentosDaPessoa },
  { id: "equipamentos", label: "Equipamentos", permissao: "equipamentos.ver", recurso: "equipamentos", Componente: EquipamentosDaPessoa },
];
