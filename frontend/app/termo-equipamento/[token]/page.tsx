"use client";

import { AlertTriangle, Check, CheckCircle2, FileSignature, FileText, Loader2, Package } from "lucide-react";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";

import { MayaCorpAssinatura } from "@/components/mayacorp/brand";
import { Field } from "@/components/mayacorp/form";
import { Pill } from "@/components/mayacorp/status-badge";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { API_URL, api } from "@/lib/api";
import type { TermoPublico } from "@/lib/equipamentos";
import { dataHora } from "@/lib/format";

/** Aceite do termo de equipamentos pelo link do e-mail, sem login. O token leva o termo e o escritório. */
export default function TermoEquipamentoPublicoPage() {
  const { token } = useParams<{ token: string }>();
  const [t, setT] = useState<TermoPublico | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const [nome, setNome] = useState("");
  const [concordo, setConcordo] = useState(false);
  const [contestar, setContestar] = useState(false);
  const [obs, setObs] = useState("");
  const [enviando, setEnviando] = useState(false);

  const carregar = useCallback(
    () =>
      api<TermoPublico>("/public/termo-equipamento", { auth: false, query: { token } })
        .then((r) => {
          setT(r);
          setNome((n) => n || r.pessoa_nome);
        })
        .catch((e: Error) => setErro(e.message)),
    [token],
  );
  useEffect(() => {
    void carregar();
  }, [carregar]);

  const responder = async (acao: "aceitar" | "recusar") => {
    setEnviando(true);
    try {
      await api.post(`/public/termo-equipamento/${acao}`, acao === "aceitar" ? { nome, concordo } : { nome, observacao: obs }, {
        auth: false,
        query: { token },
      });
      toast.success(acao === "aceitar" ? "Aceite registrado. Obrigado!" : "Recebido. O escritório foi avisado e vai corrigir a lista.");
      await carregar();
    } catch (e) {
      toast.error(e instanceof Error ? e.message : "Erro");
    } finally {
      setEnviando(false);
    }
  };

  const pdf = `${API_URL}/public/termo-equipamento/pdf?token=${encodeURIComponent(token)}`;
  const foto = (id: number) => `${API_URL}/public/termo-equipamento/foto/${id}?token=${encodeURIComponent(token)}`;

  return (
    <main className="min-h-dvh bg-background px-4 py-8">
      <div className="mx-auto max-w-3xl space-y-5">
        {erro ? (
          <div className="card-surface space-y-3 p-8 text-center">
            <div className="mx-auto grid size-14 place-items-center rounded-2xl bg-warning/10">
              <AlertTriangle className="size-7 text-warning-ink" />
            </div>
            <h1 className="text-xl font-semibold">Não foi possível abrir o termo</h1>
            <p className="text-sm text-muted-foreground">{erro}</p>
          </div>
        ) : !t ? (
          <div className="grid place-items-center py-20">
            <Loader2 className="animate-spin text-muted-foreground" />
          </div>
        ) : (
          <>
            <header className="card-surface flex flex-col gap-3 p-5 sm:flex-row sm:items-center sm:justify-between">
              <div className="flex items-center gap-3">
                <div className="grid size-11 place-items-center rounded-xl bg-brand/12 text-navy dark:text-brand">
                  <FileSignature className="size-5" />
                </div>
                <div>
                  <h1 className="text-lg font-semibold">Termo de uso dos equipamentos</h1>
                  <p className="text-sm text-muted-foreground">
                    {t.escritorio} · {t.pessoa_nome} · termo nº {t.id}
                  </p>
                </div>
              </div>
              <div className="flex items-center gap-2">
                {t.status === "aceito" ? (
                  <Pill tom="success">Aceito</Pill>
                ) : t.status === "recusado" ? (
                  <Pill tom="danger">Você avisou que não confere</Pill>
                ) : (
                  <Pill tom="info">Aguardando o seu aceite</Pill>
                )}
                <Button variant="outline" size="sm" nativeButton={false} render={<a href={pdf} target="_blank" rel="noopener noreferrer" />}>
                  <FileText /> PDF
                </Button>
              </div>
            </header>

            <section className="card-surface p-5">
              <h2 className="mb-3 font-semibold">1. Confira os equipamentos que estão com você</h2>
              <ul className="grid gap-3 sm:grid-cols-2">
                {t.itens.map((i) => (
                  <li key={i.id} className="flex gap-3 rounded-xl border p-3">
                    <div className="grid size-16 shrink-0 place-items-center overflow-hidden rounded-lg bg-muted/50 text-muted-foreground">
                      {i.fotos?.length ? (
                        // eslint-disable-next-line @next/next/no-img-element -- imagem servida pela API com o token do link
                        <img src={foto(i.fotos[0])} alt={`Foto de ${i.nome}`} className="size-full object-cover" />
                      ) : (
                        <Package className="size-6 opacity-50" />
                      )}
                    </div>
                    <div className="min-w-0 text-sm">
                      <p className="font-medium">{i.nome}</p>
                      <p className="text-xs text-muted-foreground">
                        {[i.numero || "sem número", i.marca, i.modelo].filter(Boolean).join(" · ")}
                      </p>
                      {i.serie && <p className="font-mono text-xs text-muted-foreground">série {i.serie}</p>}
                    </div>
                  </li>
                ))}
              </ul>
            </section>

            <section className="card-surface p-5">
              <h2 className="mb-3 font-semibold">2. Leia o termo</h2>
              <p className="text-sm whitespace-pre-line text-muted-foreground">{t.texto}</p>
            </section>

            {t.status === "enviado" ? (
              <section className="card-surface space-y-4 p-5">
                <h2 className="font-semibold">3. Dê o seu aceite</h2>
                {!contestar ? (
                  <>
                    <Field label="Seu nome completo" obrigatorio htmlFor="te-nome">
                      <Input id="te-nome" value={nome} onChange={(e) => setNome(e.target.value)} maxLength={150} />
                    </Field>
                    <label className="flex items-start gap-2 text-sm">
                      <Checkbox checked={concordo} onCheckedChange={(v) => setConcordo(!!v)} className="mt-0.5" />
                      <span>
                        Li o termo, conferi a lista e <b>confirmo que estes equipamentos estão comigo</b>, sob a minha guarda.
                      </span>
                    </label>
                    <p className="text-xs text-muted-foreground">O aceite fica registrado com data, hora e o endereço IP deste acesso.</p>
                    <div className="flex flex-wrap gap-2">
                      <Button disabled={!concordo || nome.trim().length < 3 || enviando} onClick={() => responder("aceitar")}>
                        {enviando ? <Loader2 className="animate-spin" /> : <Check />} Dar o aceite
                      </Button>
                      <Button variant="outline" onClick={() => setContestar(true)}>
                        <AlertTriangle /> A lista não confere
                      </Button>
                    </div>
                  </>
                ) : (
                  <>
                    <Field label="Diga o que está errado" obrigatorio htmlFor="te-obs">
                      <Textarea
                        id="te-obs"
                        value={obs}
                        onChange={(e) => setObs(e.target.value)}
                        rows={3}
                        placeholder="Ex.: não estou com o monitor de 27 polegadas; falta o teclado."
                      />
                    </Field>
                    <div className="flex flex-wrap gap-2">
                      <Button className="bg-danger text-white hover:bg-danger/90" disabled={!obs.trim() || enviando} onClick={() => responder("recusar")}>
                        {enviando && <Loader2 className="animate-spin" />} Avisar o escritório
                      </Button>
                      <Button variant="ghost" onClick={() => setContestar(false)}>
                        Voltar
                      </Button>
                    </div>
                  </>
                )}
              </section>
            ) : (
              <section className="card-surface flex items-start gap-3 p-5 text-sm">
                {t.status === "aceito" ? (
                  <>
                    <CheckCircle2 className="mt-0.5 size-5 shrink-0 text-success" />
                    <p>
                      Aceite registrado em {dataHora(t.respondido_em)}
                      {t.aceito_nome ? ` por ${t.aceito_nome}` : ""}. O termo com o registro fica guardado no escritório; o PDF está no botão
                      acima.
                    </p>
                  </>
                ) : (
                  <>
                    <AlertTriangle className="mt-0.5 size-5 shrink-0 text-danger" />
                    <p>
                      Em {dataHora(t.respondido_em)} você avisou: <i>“{t.observacao}”</i>. O escritório vai corrigir a lista e mandar um termo
                      novo.
                    </p>
                  </>
                )}
              </section>
            )}
            <div className="flex justify-center pt-2">
              <MayaCorpAssinatura />
            </div>
          </>
        )}
      </div>
    </main>
  );
}
