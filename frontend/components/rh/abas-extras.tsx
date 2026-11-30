// Abas que outros módulos do RH acrescentam à ficha do colaborador (/rh/colaboradores/[id]).
// Cada aba só aparece para quem tem a permissão do módulo (o servidor recusaria os dados de qualquer jeito).

import type React from "react";

import { EquipamentosDaPessoa } from "@/components/equipamentos/da-pessoa";
import { BeneficiosDaPessoa, FeriasDaPessoa, OnboardingDaPessoa } from "@/components/rh_ausencias/da-pessoa";
import { DesempenhoDaPessoa, PontoDaPessoa } from "@/components/rh_ponto/da-pessoa";
import { TreinamentosDaPessoa } from "@/components/rh_treinamentos/da-pessoa";

export interface AbaExtra {
  id: string;
  label: string;
  permissao: string;
  Componente: (p: { usuarioId: number }) => React.ReactNode;
}

export const ABAS_EXTRAS: AbaExtra[] = [
  { id: "ferias", label: "Férias e ausências", permissao: "rh_ausencias.ver", Componente: FeriasDaPessoa },
  { id: "ponto", label: "Ponto", permissao: "rh_ponto.ver", Componente: PontoDaPessoa },
  { id: "beneficios", label: "Benefícios", permissao: "rh_beneficios.ver", Componente: BeneficiosDaPessoa },
  { id: "onboarding", label: "Onboarding", permissao: "rh_onboarding.ver", Componente: OnboardingDaPessoa },
  { id: "desempenho", label: "Desempenho", permissao: "rh_desempenho.ver", Componente: DesempenhoDaPessoa },
  { id: "treinamentos", label: "Treinamentos", permissao: "rh_treinamentos.ver", Componente: TreinamentosDaPessoa },
  { id: "equipamentos", label: "Equipamentos", permissao: "equipamentos.ver", Componente: EquipamentosDaPessoa },
];
