"use client";

import { useState } from "react";

import { cn } from "@/lib/utils";

/**
 * Ordenação das tabelas paginadas no servidor (a tabela leva `data-ordem-servidor`, então a ordenação geral de
 * `lib/ordenar-tabelas.ts` não mexe nela). `ordem` é o campo ("nome") ou o campo com "-" na frente para decrescente,
 * e vai para a API no parâmetro `ordem`. Mudar a ordem volta para a página 1 (`aoMudar`).
 */
export function useOrdem(padrao = "", aoMudar?: () => void) {
  const [ordem, setOrdem] = useState(padrao);
  const alternar = (campo: string) => {
    setOrdem((o) => (o === campo ? `-${campo}` : campo));
    aoMudar?.();
  };
  return { ordem, alternar };
}

export function ThOrdem({
  campo,
  ordem,
  onOrdem,
  className,
  children,
}: {
  campo: string;
  ordem: string;
  onOrdem: (campo: string) => void;
  className?: string;
  children: React.ReactNode;
}) {
  const sort = ordem === campo ? "ascending" : ordem === `-${campo}` ? "descending" : undefined;
  return (
    <th
      data-ordenavel=""
      aria-sort={sort}
      title="Clique para ordenar"
      onClick={() => onOrdem(campo)}
      className={cn(className)}
    >
      {children}
    </th>
  );
}
