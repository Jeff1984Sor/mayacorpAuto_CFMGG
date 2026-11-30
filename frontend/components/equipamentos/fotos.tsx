"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, ArrowRight, Camera, Loader2, Pencil, Trash2 } from "lucide-react";
import { useRef, useState } from "react";
import { toast } from "sonner";

import { ConfirmDialog } from "@/components/mayacorp/confirm-dialog";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { useFoto } from "@/hooks/use-foto";
import { api } from "@/lib/api";
import type { EquipamentoOut, FotoOut } from "@/lib/equipamentos";

function Ampliada({ foto, onClose }: { foto: FotoOut | null; onClose: () => void }) {
  const src = useFoto(foto ? `/equipamentos/fotos/${foto.id}` : null);
  return (
    <Dialog open={!!foto} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="sm:max-w-3xl">
        <DialogTitle>{foto?.legenda || "Foto"}</DialogTitle>
        {src ? (
          // eslint-disable-next-line @next/next/no-img-element -- blob local (foto protegida por login)
          <img src={src} alt={foto?.legenda || "Foto do equipamento"} className="max-h-[70dvh] w-full rounded-lg object-contain" />
        ) : (
          <div className="grid h-64 place-items-center text-muted-foreground">
            <Loader2 className="animate-spin" />
          </div>
        )}
      </DialogContent>
    </Dialog>
  );
}

function Quadro({
  foto,
  primeira,
  ultima,
  podeEditar,
  podeExcluir,
  onAbrir,
  onMover,
  onLegenda,
  onExcluir,
}: {
  foto: FotoOut;
  primeira: boolean;
  ultima: boolean;
  podeEditar: boolean;
  podeExcluir: boolean;
  onAbrir: () => void;
  onMover: (d: -1 | 1) => void;
  onLegenda: (l: string) => void;
  onExcluir: () => void;
}) {
  const src = useFoto(`/equipamentos/fotos/${foto.id}`);
  const [ed, setEd] = useState<string | null>(null);
  return (
    <div className="group overflow-hidden rounded-xl border bg-card">
      <button type="button" onClick={onAbrir} className="block aspect-4/3 w-full bg-muted/50" aria-label={`Ampliar ${foto.legenda || "foto"}`}>
        {src && (
          // eslint-disable-next-line @next/next/no-img-element -- blob local (foto protegida por login)
          <img src={src} alt={foto.legenda || "Foto do equipamento"} className="size-full object-cover" />
        )}
      </button>
      <div className="flex items-center gap-1 p-1.5">
        {ed !== null ? (
          <Input
            autoFocus
            value={ed}
            maxLength={150}
            onChange={(e) => setEd(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter") {
                onLegenda(ed);
                setEd(null);
              }
              if (e.key === "Escape") setEd(null);
            }}
            onBlur={() => {
              onLegenda(ed);
              setEd(null);
            }}
            className="h-7 text-xs"
            aria-label="Legenda da foto"
          />
        ) : (
          <span className="min-w-0 flex-1 truncate px-1 text-xs text-muted-foreground">{foto.legenda || "Sem legenda"}</span>
        )}
        {podeEditar && ed === null && (
          <>
            <Button variant="ghost" size="icon-sm" onClick={() => setEd(foto.legenda ?? "")} aria-label="Editar legenda">
              <Pencil />
            </Button>
            <Button variant="ghost" size="icon-sm" disabled={primeira} onClick={() => onMover(-1)} aria-label="Mover para a esquerda">
              <ArrowLeft />
            </Button>
            <Button variant="ghost" size="icon-sm" disabled={ultima} onClick={() => onMover(1)} aria-label="Mover para a direita">
              <ArrowRight />
            </Button>
          </>
        )}
        {podeExcluir && ed === null && (
          <Button variant="ghost" size="icon-sm" onClick={onExcluir} aria-label="Excluir foto" className="text-danger">
            <Trash2 />
          </Button>
        )}
      </div>
    </div>
  );
}

/** Fotos de um equipamento: várias, com legenda, ordem (a primeira vai no termo) e exclusão. */
export function FotosEquipamento({ eq, podeEditar, podeExcluir }: { eq: EquipamentoOut; podeEditar: boolean; podeExcluir: boolean }) {
  const qc = useQueryClient();
  const input = useRef<HTMLInputElement>(null);
  const [aberta, setAberta] = useState<FotoOut | null>(null);
  const [excluir, setExcluir] = useState<FotoOut | null>(null);
  const atualizar = () => qc.invalidateQueries({ queryKey: ["equipamentos"] });
  const enviar = useMutation({
    mutationFn: (arquivos: File[]) => {
      const fd = new FormData();
      arquivos.forEach((a) => fd.append("fotos", a));
      return api.post<EquipamentoOut>(`/equipamentos/${eq.id}/fotos`, fd);
    },
    onSuccess: () => (toast.success("Fotos adicionadas"), atualizar()),
    onError: (e: Error) => toast.error(e.message),
  });
  const ordenar = useMutation({
    mutationFn: (ids: number[]) => api.post(`/equipamentos/${eq.id}/fotos/ordem`, { ids }),
    onSuccess: atualizar,
  });
  const legenda = useMutation({
    mutationFn: ({ id, l }: { id: number; l: string }) => api.put(`/equipamentos/fotos/${id}`, { legenda: l }),
    onSuccess: atualizar,
  });
  const remover = useMutation({
    mutationFn: (id: number) => api.del(`/equipamentos/fotos/${id}`),
    onSuccess: () => {
      toast.success("Foto excluída");
      setExcluir(null);
      atualizar();
    },
  });

  const mover = (i: number, d: -1 | 1) => {
    const ids = eq.fotos.map((f) => f.id);
    [ids[i], ids[i + d]] = [ids[i + d], ids[i]];
    ordenar.mutate(ids);
  };

  return (
    <div>
      <div className="mb-3 flex items-center justify-between gap-2">
        <p className="text-sm text-muted-foreground">
          {eq.fotos.length ? `${eq.fotos.length} foto(s). A primeira aparece no termo.` : "Nenhuma foto ainda."}
        </p>
        {podeEditar && (
          <>
            <input
              ref={input}
              type="file"
              accept="image/*"
              multiple
              hidden
              onChange={(e) => {
                const arquivos = Array.from(e.target.files ?? []);
                if (arquivos.length) enviar.mutate(arquivos);
                e.target.value = "";
              }}
            />
            <Button variant="outline" size="sm" disabled={enviar.isPending} onClick={() => input.current?.click()}>
              {enviar.isPending ? <Loader2 className="animate-spin" /> : <Camera />} Adicionar fotos
            </Button>
          </>
        )}
      </div>
      {eq.fotos.length > 0 && (
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-4">
          {eq.fotos.map((f, i) => (
            <Quadro
              key={f.id}
              foto={f}
              primeira={i === 0}
              ultima={i === eq.fotos.length - 1}
              podeEditar={podeEditar}
              podeExcluir={podeExcluir}
              onAbrir={() => setAberta(f)}
              onMover={(d) => mover(i, d)}
              onLegenda={(l) => l !== (f.legenda ?? "") && legenda.mutate({ id: f.id, l })}
              onExcluir={() => setExcluir(f)}
            />
          ))}
        </div>
      )}
      <Ampliada foto={aberta} onClose={() => setAberta(null)} />
      <ConfirmDialog
        open={!!excluir}
        onOpenChange={(o) => !o && setExcluir(null)}
        titulo="Excluir esta foto?"
        descricao="A foto é apagada do servidor."
        confirmar="Excluir"
        destrutivo
        carregando={remover.isPending}
        onConfirm={() => excluir && remover.mutate(excluir.id)}
      />
    </div>
  );
}
