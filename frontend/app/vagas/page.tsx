"use client";

import { Briefcase, CheckCircle2, ChevronLeft, Loader2, MapPin } from "lucide-react";
import { useEffect, useState } from "react";

import { MayaCorpAssinatura } from "@/components/mayacorp/brand";
import { Field } from "@/components/mayacorp/form";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { api, ApiError } from "@/lib/api";
import { moeda } from "@/lib/format";
import type { VagaPublica } from "@/lib/rh_ponto";

/**
 * Portal público de vagas do escritório (sem login). O link é /vagas?token=... (gerado em RH › Recrutamento):
 * o token diz qual é o escritório. ?vaga=<id> abre direto uma vaga.
 */
export default function PortalVagasPage() {
  const [token, setToken] = useState<string | null>(null);
  const [dados, setDados] = useState<{ escritorio: string; vagas: VagaPublica[] } | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const [sel, setSel] = useState<VagaPublica | null>(null);
  const [enviado, setEnviado] = useState(false);
  const [enviando, setEnviando] = useState(false);
  const [f, setF] = useState({ nome: "", email: "", telefone: "", cidade: "", linkedin: "", oab: "", consentimento: false, website: "" });
  const [cv, setCv] = useState<File | null>(null);
  const [msg, setMsg] = useState<string | null>(null);

  /* eslint-disable react-hooks/set-state-in-effect -- lê o token do link uma vez */
  useEffect(() => {
    const qs = new URLSearchParams(window.location.search);
    const t = qs.get("token");
    setToken(t);
    if (!t) {
      setErro("Link de vagas incompleto.");
      return;
    }
    api
      .get<{ escritorio: string; vagas: VagaPublica[] }>("/public/vagas", { token: t })
      .then((d) => {
        setDados(d);
        const v = Number(qs.get("vaga"));
        if (v) setSel(d.vagas.find((x) => x.id === v) ?? null);
      })
      .catch((e: unknown) => setErro(e instanceof ApiError ? e.message : "Não foi possível carregar as vagas."));
  }, []);
  /* eslint-enable react-hooks/set-state-in-effect */

  async function enviar(e: React.FormEvent) {
    e.preventDefault();
    if (!sel || !token) return;
    setMsg(null);
    if (!cv) return setMsg("Anexe o currículo em PDF.");
    if (!f.consentimento) return setMsg("É preciso aceitar o uso dos dados para o processo seletivo.");
    const fd = new FormData();
    Object.entries(f).forEach(([k, v]) => fd.append(k, String(v)));
    fd.append("curriculo", cv);
    setEnviando(true);
    try {
      await api.post(`/public/vagas/${sel.id}/candidatar`, fd, { auth: false, query: { token } });
      setEnviado(true);
    } catch (err) {
      setMsg(err instanceof ApiError ? err.message : "Não foi possível enviar agora. Tente de novo.");
    } finally {
      setEnviando(false);
    }
  }

  return (
    <div className="min-h-dvh bg-background">
      <header className="border-b bg-card">
        <div className="mx-auto flex max-w-3xl items-center gap-3 px-4 py-5">
          <div className="grid size-10 place-items-center rounded-xl bg-brand/12 text-navy ring-1 ring-brand/25 dark:text-brand">
            <Briefcase className="size-5" />
          </div>
          <div>
            <h1 className="text-xl font-semibold">{dados?.escritorio ?? "Trabalhe conosco"}</h1>
            <p className="text-sm text-muted-foreground">Vagas abertas</p>
          </div>
        </div>
      </header>
      <main className="mx-auto max-w-3xl px-4 py-6">
        {erro ? (
          <p className="card-surface p-6 text-center text-sm text-muted-foreground">{erro}</p>
        ) : !dados ? (
          <div className="grid place-items-center py-20">
            <Loader2 className="size-6 animate-spin text-muted-foreground" />
          </div>
        ) : enviado ? (
          <div className="card-surface flex flex-col items-center gap-3 p-8 text-center">
            <CheckCircle2 className="size-10 text-success" />
            <h2 className="text-lg font-semibold">Candidatura recebida!</h2>
            <p className="max-w-md text-sm text-muted-foreground">
              Obrigado pelo interesse na vaga {sel?.titulo}. Você vai receber a confirmação por e-mail e entraremos em contato se o seu perfil seguir no processo.
            </p>
            <Button
              variant="outline"
              onClick={() => {
                setEnviado(false);
                setSel(null);
              }}
            >
              Ver outras vagas
            </Button>
          </div>
        ) : sel ? (
          <div className="flex flex-col gap-4">
            <Button variant="ghost" className="self-start" onClick={() => setSel(null)}>
              <ChevronLeft /> Todas as vagas
            </Button>
            <div className="card-surface p-5">
              <h2 className="text-lg font-semibold">{sel.titulo}</h2>
              <p className="mt-1 text-sm text-muted-foreground">
                {[sel.cargo, sel.modalidade, sel.tipo_contrato, sel.cidade].filter(Boolean).join(" · ")}
                {sel.salario_min != null && ` · ${moeda(sel.salario_min)}${sel.salario_max != null ? ` a ${moeda(sel.salario_max)}` : ""}`}
              </p>
              {sel.descricao && <p className="mt-4 text-sm whitespace-pre-wrap">{sel.descricao}</p>}
              {sel.requisitos && (
                <>
                  <p className="mt-4 text-xs font-medium text-muted-foreground">Requisitos</p>
                  <p className="text-sm whitespace-pre-wrap">{sel.requisitos}</p>
                </>
              )}
            </div>
            <form onSubmit={enviar} className="card-surface grid gap-4 p-5 sm:grid-cols-2">
              <h3 className="font-semibold sm:col-span-2">Candidatar-se</h3>
              <Field label="Nome completo" obrigatorio>
                <Input value={f.nome} maxLength={160} onChange={(e) => setF({ ...f, nome: e.target.value })} required />
              </Field>
              <Field label="E-mail" obrigatorio>
                <Input type="email" value={f.email} maxLength={200} onChange={(e) => setF({ ...f, email: e.target.value })} required />
              </Field>
              <Field label="Telefone">
                <Input value={f.telefone} maxLength={40} onChange={(e) => setF({ ...f, telefone: e.target.value })} />
              </Field>
              <Field label="Cidade">
                <Input value={f.cidade} maxLength={100} onChange={(e) => setF({ ...f, cidade: e.target.value })} />
              </Field>
              <Field label="OAB (se tiver)">
                <Input value={f.oab} maxLength={30} onChange={(e) => setF({ ...f, oab: e.target.value })} />
              </Field>
              <Field label="LinkedIn">
                <Input value={f.linkedin} maxLength={300} onChange={(e) => setF({ ...f, linkedin: e.target.value })} />
              </Field>
              <Field label="Currículo em PDF (até 5 MB)" obrigatorio className="sm:col-span-2">
                <Input type="file" accept="application/pdf,.pdf" onChange={(e) => setCv(e.target.files?.[0] ?? null)} required />
              </Field>
              {/* campo escondido: só robô preenche */}
              <input type="text" name="website" tabIndex={-1} autoComplete="off" className="hidden" value={f.website} onChange={(e) => setF({ ...f, website: e.target.value })} aria-hidden />
              <label className="flex items-start gap-2 text-sm sm:col-span-2">
                <Checkbox checked={f.consentimento} onCheckedChange={(v) => setF({ ...f, consentimento: !!v })} className="mt-0.5" />
                <span>Autorizo o uso dos meus dados e do meu currículo por {dados.escritorio} neste e em futuros processos seletivos (LGPD). Posso pedir a exclusão a qualquer momento.</span>
              </label>
              {msg && <p className="text-sm text-danger sm:col-span-2">{msg}</p>}
              <div className="sm:col-span-2">
                <Button type="submit" disabled={enviando}>
                  {enviando && <Loader2 className="animate-spin" />} Enviar candidatura
                </Button>
              </div>
            </form>
          </div>
        ) : dados.vagas.length === 0 ? (
          <p className="card-surface p-6 text-center text-sm text-muted-foreground">Nenhuma vaga aberta no momento. Volte em breve!</p>
        ) : (
          <div className="flex flex-col gap-3">
            {dados.vagas.map((v) => (
              <button key={v.id} type="button" onClick={() => setSel(v)} className="card-surface p-4 text-left transition hover:ring-2 hover:ring-brand/30">
                <p className="font-semibold">{v.titulo}</p>
                <p className="mt-1 flex flex-wrap items-center gap-1 text-sm text-muted-foreground">
                  {v.cidade && (
                    <>
                      <MapPin className="size-3.5" /> {v.cidade} ·
                    </>
                  )}{" "}
                  {[v.modalidade, v.tipo_contrato].join(" · ")}
                  {v.salario_min != null && ` · ${moeda(v.salario_min)}${v.salario_max != null ? ` a ${moeda(v.salario_max)}` : ""}`}
                </p>
              </button>
            ))}
          </div>
        )}
        <div className="mt-10 flex justify-center">
          <MayaCorpAssinatura />
        </div>
      </main>
    </div>
  );
}
