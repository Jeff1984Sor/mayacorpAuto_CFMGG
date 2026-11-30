"use client";

import { useMutation } from "@tanstack/react-query";
import { CheckCircle2, ChevronLeft, ChevronRight, Download, ExternalLink, FileSignature, Loader2, RotateCcw, XCircle } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";
import { toast } from "sonner";

import { Pill } from "@/components/mayacorp/status-badge";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { api, baixar, baixarBlob } from "@/lib/api";
import { type AulaPlayer, type BlocoPlayer, type QuizPlayer, ROTULO_BLOCO, type RespostaQuiz, videoEmbed } from "@/lib/rh_treinamentos";
import { cn } from "@/lib/utils";

/**
 * Tela da aula, a mesma para quem faz o curso (`base` = /rh/eu/treinamentos) e para a prévia do RH
 * (`base` = /rh/treinamentos, nada é gravado). `linkAula` monta o endereço de outra aula.
 */
export function PlayerAula({
  aula,
  base,
  linkAula,
  linkCurso,
  onMudou,
  onConcluida,
}: {
  aula: AulaPlayer;
  base: string;
  linkAula: (id: number) => string;
  linkCurso: string;
  onMudou?: (a: AulaPlayer) => void;
  onConcluida?: (r: { aprovado: boolean; proxima_id: number | null }) => void;
}) {
  const concluir = useMutation({
    mutationFn: () => api.post<{ aprovado: boolean; progresso_pct: number; proxima_id: number | null }>(`${base}/aulas/${aula.id}/concluir`),
    onSuccess: (r) => {
      toast.success(r.aprovado ? "Curso concluído! Seu certificado está pronto." : "Aula concluída.");
      onConcluida?.(r);
    },
    onError: (e: Error) => toast.error(e.message),
  });

  return (
    <div className="mx-auto max-w-3xl">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-2 text-sm text-muted-foreground">
        <Link href={linkCurso} className="inline-flex items-center gap-1 hover:text-foreground">
          <ChevronLeft className="size-4" /> {aula.curso_titulo}
        </Link>
        <span>
          Aula {aula.numero} de {aula.total} · {aula.modulo}
        </span>
      </div>
      {aula.previa && (
        <div className="mb-4 rounded-xl border border-warning/40 bg-warning/10 px-4 py-2.5 text-sm text-warning-ink">
          Prévia do RH: você vê a aula como a equipe verá. Nada do que fizer aqui é gravado.
        </div>
      )}
      <h1 className="text-2xl font-semibold tracking-tight">{aula.titulo}</h1>
      {aula.resumo && <p className="mt-1 text-muted-foreground">{aula.resumo}</p>}
      <p className="mt-1 text-xs text-muted-foreground">Cerca de {aula.duracao_min} min</p>

      <div className="mt-6 space-y-5">
        {aula.blocos.map((b) => (
          <section key={b.id} className="card-surface p-5">
            {b.titulo && <h2 className="mb-3 text-base font-semibold">{b.titulo}</h2>}
            <Bloco bloco={b} base={base} previa={aula.previa} onMudou={onMudou} />
          </section>
        ))}
        {aula.blocos.length === 0 && aula.quiz.length === 0 && (
          <p className="card-surface p-5 text-sm text-muted-foreground">Esta aula ainda não tem conteúdo.</p>
        )}
      </div>

      {aula.quiz.length > 0 && (
        <section className="mt-6 card-surface p-5">
          <h2 className="text-base font-semibold">Quiz de fixação</h2>
          <p className="mb-4 text-xs text-muted-foreground">Não vale nota, mas precisa ser respondido para concluir a aula. Pode tentar de novo.</p>
          <div className="space-y-5">
            {aula.quiz.map((q, i) => (
              <Questao key={q.id} q={q} numero={i + 1} url={aula.previa ? `${base}/perguntas/${q.id}/conferir` : `${base}/perguntas/${q.id}/responder`} />
            ))}
          </div>
        </section>
      )}

      <div className="mt-6 flex flex-wrap items-center justify-between gap-3">
        {aula.anterior_id ? (
          <Button variant="outline" render={<Link href={linkAula(aula.anterior_id)} />}>
            <ChevronLeft /> Aula anterior
          </Button>
        ) : (
          <span />
        )}
        {aula.previa ? (
          aula.proxima_id ? (
            <Button render={<Link href={linkAula(aula.proxima_id)} />}>
              Próxima aula <ChevronRight />
            </Button>
          ) : null
        ) : aula.concluida ? (
          aula.proxima_id ? (
            <Button render={<Link href={linkAula(aula.proxima_id)} />}>
              Próxima aula <ChevronRight />
            </Button>
          ) : (
            <Button render={<Link href={linkCurso} />}>Voltar ao curso</Button>
          )
        ) : (
          <Button onClick={() => concluir.mutate()} disabled={concluir.isPending}>
            {concluir.isPending ? <Loader2 className="animate-spin" /> : <CheckCircle2 />}
            Concluir aula
          </Button>
        )}
      </div>
      {!aula.previa && !aula.concluida && aula.pendencias.length > 0 && (
        <p className="mt-2 text-right text-xs text-muted-foreground">Falta: {aula.pendencias.join(" ")}</p>
      )}
    </div>
  );
}

function Bloco({ bloco: b, base, previa, onMudou }: { bloco: BlocoPlayer; base: string; previa: boolean; onMudou?: (a: AulaPlayer) => void }) {
  const cfg = b.config as Record<string, unknown>;
  if (b.tipo === "texto") return <div className="text-[15px] leading-relaxed whitespace-pre-wrap">{String(cfg.texto ?? "")}</div>;
  if (b.tipo === "video") return <Video bloco={b} base={base} />;
  if (b.tipo === "arquivo")
    return (
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="min-w-0">
          {cfg.descricao ? <p className="mb-1 text-sm">{String(cfg.descricao)}</p> : null}
          <p className="truncate text-sm text-muted-foreground">{b.arquivo_nome ?? "Arquivo ainda não enviado"}</p>
        </div>
        {b.tem_arquivo && <BaixarArquivo caminho={`${base}/blocos/${b.id}/arquivo`} nome={b.arquivo_nome ?? "arquivo"} />}
      </div>
    );
  if (b.tipo === "link")
    return (
      <Button variant="outline" render={<a href={String(cfg.url)} target="_blank" rel="noreferrer" />}>
        <ExternalLink /> {String(cfg.rotulo || cfg.url)}
      </Button>
    );
  if (b.tipo === "flashcards") return <Flashcards cartoes={(cfg.cartoes as { frente: string; verso: string }[]) ?? []} />;
  if (b.tipo === "checklist")
    return (
      <ul className="space-y-2">
        {((cfg.itens as string[]) ?? []).map((item, i) => (
          <li key={i}>
            <label className="flex items-start gap-2 text-sm">
              <Checkbox className="mt-0.5" /> {item}
            </label>
          </li>
        ))}
      </ul>
    );
  if (b.tipo === "aceite") return <Aceite bloco={b} base={base} previa={previa} onMudou={onMudou} />;
  return <p className="text-sm text-muted-foreground">{ROTULO_BLOCO[b.tipo] ?? b.tipo}</p>;
}

function BaixarArquivo({ caminho, nome }: { caminho: string; nome: string }) {
  const [baixando, setBaixando] = useState(false);
  return (
    <Button
      variant="outline"
      disabled={baixando}
      onClick={async () => {
        setBaixando(true);
        try {
          await baixar(caminho, {}, nome);
        } catch (e) {
          toast.error((e as Error).message);
        } finally {
          setBaixando(false);
        }
      }}
    >
      {baixando ? <Loader2 className="animate-spin" /> : <Download />} Baixar
    </Button>
  );
}

function Video({ bloco: b, base }: { bloco: BlocoPlayer; base: string }) {
  const url = String(b.config.url ?? "");
  const [src, setSrc] = useState<string | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  useEffect(() => {
    if (!b.tem_arquivo) return;
    let objeto: string | null = null;
    let vivo = true;
    baixarBlob(`${base}/blocos/${b.id}/arquivo`)
      .then(({ blob }) => {
        objeto = URL.createObjectURL(blob);
        if (vivo) setSrc(objeto);
      })
      .catch((e: Error) => vivo && setErro(e.message));
    return () => {
      vivo = false;
      if (objeto) URL.revokeObjectURL(objeto);
    };
  }, [b.id, b.tem_arquivo, base]);

  if (b.tem_arquivo) {
    if (erro) return <p className="text-sm text-danger">{erro}</p>;
    if (!src)
      return (
        <div className="grid aspect-video place-items-center rounded-xl bg-muted text-sm text-muted-foreground">
          <Loader2 className="animate-spin" />
        </div>
      );
    return <video src={src} controls className="aspect-video w-full rounded-xl bg-black" />;
  }
  const embed = videoEmbed(url);
  if (embed)
    return (
      <iframe
        src={embed}
        title={b.titulo ?? "Vídeo"}
        className="aspect-video w-full rounded-xl border-0"
        allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture"
        allowFullScreen
      />
    );
  if (url)
    return (
      <Button variant="outline" render={<a href={url} target="_blank" rel="noreferrer" />}>
        <ExternalLink /> Assistir ao vídeo
      </Button>
    );
  return <p className="text-sm text-muted-foreground">Vídeo ainda não enviado.</p>;
}

function Flashcards({ cartoes }: { cartoes: { frente: string; verso: string }[] }) {
  const [virados, setVirados] = useState<Set<number>>(new Set());
  return (
    <div className="grid gap-3 sm:grid-cols-2">
      {cartoes.map((c, i) => {
        const virado = virados.has(i);
        return (
          <button
            key={i}
            type="button"
            onClick={() => setVirados((s) => new Set(s.has(i) ? [...s].filter((x) => x !== i) : [...s, i]))}
            className={cn(
              "min-h-28 rounded-xl border p-4 text-left text-sm transition-colors",
              virado ? "border-brand/40 bg-brand/8" : "bg-background hover:bg-accent/50",
            )}
          >
            <span className="mb-1 block text-[11px] font-medium text-muted-foreground uppercase">{virado ? "Resposta" : "Pergunta"}</span>
            {virado ? c.verso : c.frente}
          </button>
        );
      })}
      <p className="text-xs text-muted-foreground sm:col-span-2">Toque no cartão para virar.</p>
    </div>
  );
}

function Aceite({ bloco: b, base, previa, onMudou }: { bloco: BlocoPlayer; base: string; previa: boolean; onMudou?: (a: AulaPlayer) => void }) {
  const [nome, setNome] = useState("");
  const [ok, setOk] = useState(false);
  const assinar = useMutation({
    mutationFn: () => api.post<AulaPlayer>(`${base}/blocos/${b.id}/aceite`, { nome, aceito: ok }),
    onSuccess: (a) => {
      toast.success("Termo assinado.");
      onMudou?.(a);
    },
    onError: (e: Error) => toast.error(e.message),
  });
  return (
    <div>
      <div className="max-h-72 overflow-y-auto rounded-xl border bg-muted/30 p-4 text-sm leading-relaxed whitespace-pre-wrap">{String(b.config.texto ?? "")}</div>
      <p className="mt-1 text-xs text-muted-foreground">Versão {String(b.config.versao ?? "1")}</p>
      {b.aceite ? (
        <p className="mt-3 inline-flex items-center gap-2 text-sm text-success-ink">
          <FileSignature className="size-4" /> Assinado por {b.aceite.nome} em {new Date(b.aceite.aceito_em).toLocaleString("pt-BR")}
        </p>
      ) : previa ? (
        <p className="mt-3 text-sm text-muted-foreground">Aqui a pessoa marca que leu, digita o nome e assina.</p>
      ) : (
        <div className="mt-3 space-y-3">
          <label className="flex items-start gap-2 text-sm">
            <Checkbox checked={ok} onCheckedChange={(v) => setOk(!!v)} className="mt-0.5" />
            Li e concordo com o termo acima.
          </label>
          <div className="flex flex-col gap-2 sm:flex-row">
            <Input value={nome} onChange={(e) => setNome(e.target.value)} placeholder="Digite seu nome completo para assinar" className="h-9" />
            <Button onClick={() => assinar.mutate()} disabled={!ok || !nome.trim() || assinar.isPending}>
              {assinar.isPending ? <Loader2 className="animate-spin" /> : <FileSignature />} Assinar
            </Button>
          </div>
        </div>
      )}
    </div>
  );
}

function Questao({ q, numero, url }: { q: QuizPlayer; numero: number; url: string }) {
  const [resp, setResp] = useState<(RespostaQuiz & { marcada: number }) | null>(
    q.respondida && q.alternativa_id ? { correta: !!q.correta, correta_id: q.correta_id, explicacao: q.explicacao, marcada: q.alternativa_id } : null,
  );
  const responder = useMutation({
    mutationFn: (alt: number) => api.post<RespostaQuiz>(url, { alternativa_id: alt }).then((r) => ({ ...r, marcada: alt })),
    onSuccess: setResp,
    onError: (e: Error) => toast.error(e.message),
  });
  return (
    <div>
      <p className="mb-2 text-sm font-medium">
        {numero}. {q.enunciado}
      </p>
      <div className="grid gap-1.5">
        {q.alternativas.map((a) => {
          const marcada = resp?.marcada === a.id;
          const certa = resp && resp.correta_id === a.id;
          return (
            <button
              key={a.id}
              type="button"
              disabled={responder.isPending || (!!resp && resp.correta)}
              onClick={() => responder.mutate(a.id)}
              className={cn(
                "flex items-center gap-2 rounded-lg border px-3 py-2 text-left text-sm transition-colors enabled:hover:bg-accent/50",
                certa && "border-success/50 bg-success/10",
                marcada && !certa && "border-danger/50 bg-danger/10",
              )}
            >
              {certa ? <CheckCircle2 className="size-4 shrink-0 text-success" /> : marcada ? <XCircle className="size-4 shrink-0 text-danger" /> : <span className="size-4 shrink-0 rounded-full border" />}
              {a.texto}
            </button>
          );
        })}
      </div>
      {resp && (
        <div className="mt-2 flex flex-wrap items-start gap-2 text-sm">
          <Pill tom={resp.correta ? "success" : "danger"}>{resp.correta ? "Certo" : "Não foi dessa vez"}</Pill>
          {resp.explicacao && <span className="text-muted-foreground">{resp.explicacao}</span>}
          {!resp.correta && (
            <span className="inline-flex items-center gap-1 text-xs text-muted-foreground">
              <RotateCcw className="size-3" /> pode responder de novo
            </span>
          )}
        </div>
      )}
    </div>
  );
}
