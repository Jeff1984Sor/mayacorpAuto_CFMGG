"use client";

import { FileDown, Loader2 } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { StatusBadge } from "@/components/mayacorp/status-badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { abrirArquivo } from "@/lib/api";
import { ROTULO_STATUS, type StatusMatricula, TOM_STATUS } from "@/lib/rh_treinamentos";
import { cn } from "@/lib/utils";

export function StatusMatriculaBadge({ status, atrasada }: { status: StatusMatricula | null; atrasada?: boolean }) {
  if (!status) return <StatusBadge label="Não inscrito" tom="neutral" />;
  if (atrasada) return <StatusBadge label="Atrasado" tom="danger" />;
  return <StatusBadge label={ROTULO_STATUS[status]} tom={TOM_STATUS[status]} />;
}

export function BarraProgresso({ pct, className }: { pct: number; className?: string }) {
  return (
    <div className={cn("flex items-center gap-2", className)}>
      <div className="h-1.5 min-w-16 flex-1 overflow-hidden rounded-full bg-muted">
        <div className={cn("h-full rounded-full", pct >= 100 ? "bg-success" : "bg-brand")} style={{ width: `${Math.min(100, pct)}%` }} />
      </div>
      <span className="w-9 text-right text-xs text-muted-foreground tabular-nums">{pct}%</span>
    </div>
  );
}

/** Abre o PDF do certificado (o caminho muda entre a gestão e o Meu RH). */
export function BotaoCertificado({ caminho, rotulo = "Certificado", size = "sm" }: { caminho: string; rotulo?: string; size?: "sm" | "xs" }) {
  const [abrindo, setAbrindo] = useState(false);
  return (
    <Button
      size={size}
      variant="outline"
      disabled={abrindo}
      onClick={async () => {
        setAbrindo(true);
        try {
          await abrirArquivo(caminho);
        } catch (e) {
          toast.error((e as Error).message);
        } finally {
          setAbrindo(false);
        }
      }}
    >
      {abrindo ? <Loader2 className="animate-spin" /> : <FileDown />}
      {rotulo}
    </Button>
  );
}

export function NumeroCampo({ value, onChange, min = 0, max }: { value: number; onChange: (n: number) => void; min?: number; max?: number }) {
  return (
    <Input
      type="number"
      min={min}
      max={max}
      value={Number.isFinite(value) ? value : ""}
      onChange={(e) => onChange(e.target.value === "" ? 0 : Number(e.target.value))}
      className="h-9 tabular-nums"
    />
  );
}
