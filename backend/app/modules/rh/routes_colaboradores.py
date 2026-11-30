"""RH › Colaboradores: lista, ficha (dados pessoais, contrato, bancário, saúde e emergência), desligamento, foto,
documentos, organograma, opções, painel e configurações gerais do RH.

Permissões (mapa em core/permissoes.py): tudo aqui é `rh_colaboradores` (GET ver, POST/PUT/PATCH editar, DELETE
excluir), menos `/rh/painel` (rh_painel.ver). Salário e custo só saem com `rh_remuneracao.ver`; alterar o salário da
ficha pede `rh_remuneracao.editar`.
"""

import uuid
from datetime import date
from pathlib import Path

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import func, select

from app.core import audit, tenancy
from app.core.deps import Ctx
from app.core.models import Cargo, Perfil, Usuario
from app.core.routes import auth as rotas_auth
from app.core.routes import config as rotas_config
from app.core.schemas import Mensagem
from app.modules.rh import painel, rotina, service
from app.modules.rh.models import (
    ESTADOS_CIVIS,
    RECORRENCIAS,
    ROTULO_RECORRENCIA,
    SEXOS,
    TIPOS_CONTRATO,
    ContatoEmergencia,
    DocumentoRH,
    FichaRH,
    RhPasta,
)
from app.modules.rh.schemas import (
    FICHA_CAMPOS,
    USUARIO_CAMPOS,
    ColaboradorIn,
    ColaboradorOut,
    ColaboradorResumo,
    ConfigRHIn,
    ConfigRHOut,
    ContatoEmergenciaIn,
    ContatoEmergenciaOut,
    DesligarIn,
    DocumentoOut,
    DocumentoPatch,
    DocumentosOut,
    PastaIn,
    PastaOut,
)

router = APIRouter(prefix="/rh", tags=["RH · colaboradores"])

DOC_EXT = {".pdf", ".png", ".jpg", ".jpeg", ".webp", ".doc", ".docx", ".xls", ".xlsx", ".odt", ".txt", ".zip", ".rtf"}
DOC_MAX = 25 * 1024 * 1024


# ---------------------------------------------------------------- helpers
def colaborador(ctx, uid: int) -> Usuario:
    u = ctx.db.get(Usuario, uid)
    if not u or u.tenant_id != ctx.tenant_id or u.equipe_mayacorp:
        raise HTTPException(404, "Colaborador não encontrado.")
    return u


def resumo(u: Usuario, f: FichaRH | None, nomes: dict[int, str]) -> ColaboradorResumo:
    return ColaboradorResumo(
        id=u.id, nome=u.nome, email=u.email, foto_url=rotas_auth.foto_url(u), ativo=u.ativo, acesso_sistema=u.acesso_sistema,
        telefone=u.telefone, cargo_id=u.cargo_id, cargo_nome=u.cargo.nome if u.cargo else None,
        departamento=f.departamento if f else None, tipo_contrato=f.tipo_contrato if f else None,
        gestor_id=f.gestor_id if f else None, gestor_nome=nomes.get(f.gestor_id) if f and f.gestor_id else None,
        data_admissao=u.data_admissao, data_demissao=f.data_demissao if f else None,
        data_nascimento=f.data_nascimento if f else None)


def contatos(ctx, uid: int) -> list[ContatoEmergencia]:
    return list(ctx.db.scalars(select(ContatoEmergencia).where(ContatoEmergencia.usuario_id == uid)
                               .order_by(ContatoEmergencia.ordem, ContatoEmergencia.id)))


def salvar_contatos(ctx, u: Usuario, lista: list[ContatoEmergenciaIn]) -> None:
    for c in contatos(ctx, u.id):
        ctx.db.delete(c)
    ctx.db.flush()
    for i, c in enumerate(lista):
        ctx.db.add(ContatoEmergencia(tenant_id=u.tenant_id, usuario_id=u.id, nome=c.nome.strip(), parentesco=(c.parentesco or "").strip() or None,
                                     telefone=(c.telefone or "").strip() or None, ordem=i))


def ficha_out(ctx, u: Usuario, *, remuneracao: bool | None = None) -> ColaboradorOut:
    f = service.ficha(ctx.db, u)
    pessoas = service.colaboradores(ctx.db, ctx.tenant_id)
    nomes = {p.id: p.nome for p in pessoas}
    fichas = service.fichas(ctx.db, ctx.tenant_id)
    base = resumo(u, f, nomes).model_dump()
    dados = {**base, **{k: getattr(u, k) for k in ("cpf", "oab", "cep", "logradouro", "numero_endereco", "complemento", "bairro", "cidade", "uf")},
             **{k: getattr(f, k) for k in FICHA_CAMPOS if k not in ("salario", "gestor_id", "data_demissao", "departamento",
                                                                    "tipo_contrato", "data_nascimento")}}
    out = ColaboradorOut(**dados)
    out.contatos = [ContatoEmergenciaOut.model_validate(c) for c in contatos(ctx, u.id)]
    out.equipe = [resumo(p, fichas.get(p.id), nomes) for p in pessoas
                  if p.ativo and (fp := fichas.get(p.id)) and fp.gestor_id == u.id]
    ve = ctx.pode("rh_remuneracao.ver") if remuneracao is None else remuneracao
    if ve:
        lista = service.itens(ctx.db, u.id)
        out.salario, out.salario_atual, out.custo_mensal = f.salario, service.salario_atual(f, lista), service.custo_mensal(lista)
    out.ve_remuneracao = ve
    out.pode_alterar_email = not u.acesso_sistema or ctx.usuario.administrador
    return out


def aplicar(ctx, u: Usuario, dados: dict) -> None:
    """Grava os campos que vieram: os do cadastro no Usuario (com as validações de Configurações › Usuários) e o resto
    na ficha."""
    f = service.ficha(ctx.db, u)
    if "email" in dados and dados["email"] and dados["email"].lower() != (u.email or "").lower():
        if u.acesso_sistema and not ctx.usuario.administrador:
            raise HTTPException(403, "O e-mail de quem acessa o sistema é o login: só o administrador troca "
                                     "(Configurações › Usuários).")
        rotas_config._checar_unicos(ctx, dados["email"], None, exceto=u.id)
        dados["email"] = dados["email"].lower()
    elif "email" in dados:
        dados.pop("email")
    if "cargo_id" in dados:
        rotas_config._checar_cargo(ctx, dados["cargo_id"])
    if "nome" in dados and not dados["nome"]:
        dados.pop("nome")
    if "salario" in dados and dados["salario"] != f.salario and not ctx.pode("rh_remuneracao.editar"):
        raise HTTPException(403, "Seu perfil de acesso não permite alterar a remuneração.")
    if "gestor_id" in dados:
        try:
            service.gestor_valido(ctx.db, u, dados["gestor_id"])
        except service.RegraRH as e:
            raise HTTPException(400, str(e)) from None
    if "contatos" in dados:
        salvar_contatos(ctx, u, [ContatoEmergenciaIn(**c) for c in dados.pop("contatos") or []])
    for k, v in dados.items():
        if k in USUARIO_CAMPOS:
            setattr(u, k, v)
        elif k in FICHA_CAMPOS:
            setattr(f, k, v)
    ctx.db.flush()


# ---------------------------------------------------------------- opções, lista e organograma
@router.get("/opcoes")
def opcoes(ctx: Ctx):
    cfg = service.config(ctx.db, ctx.tenant_id)
    usados = ctx.db.scalars(select(FichaRH.departamento).where(FichaRH.tenant_id == ctx.tenant_id, FichaRH.departamento.is_not(None))
                            .distinct())
    deptos = sorted({*(cfg.departamentos or []), *usados}, key=str.lower)
    cargos = ctx.db.scalars(select(Cargo).where(Cargo.tenant_id == ctx.tenant_id, Cargo.ativo).order_by(Cargo.ordem, Cargo.nome))
    pessoas = service.colaboradores(ctx.db, ctx.tenant_id)
    return {
        "departamentos": deptos,
        "cargos": [{"id": c.id, "nome": c.nome} for c in cargos],
        "tipos_contrato": [{"id": k, "nome": v} for k, v in TIPOS_CONTRATO.items()],
        "estados_civis": [{"id": k, "nome": v} for k, v in ESTADOS_CIVIS.items()],
        "sexos": [{"id": k, "nome": v} for k, v in SEXOS.items()],
        "recorrencias": [{"id": k, "nome": ROTULO_RECORRENCIA[k], "meses": v} for k, v in RECORRENCIAS.items()],
        "pessoas": [{"id": p.id, "nome": p.nome, "ativo": p.ativo} for p in pessoas],
    }


@router.get("/colaboradores", response_model=list[ColaboradorResumo])
def listar(ctx: Ctx, q: str | None = None, situacao: str = "ativos", departamento: str | None = None, cargo_id: int | None = None,
           tipo_contrato: str | None = None):
    pessoas = service.colaboradores(ctx.db, ctx.tenant_id)
    fichas = service.fichas(ctx.db, ctx.tenant_id)
    nomes = {p.id: p.nome for p in pessoas}
    termo = (q or "").strip().lower()
    digitos = "".join(c for c in termo if c.isdigit())
    out = []
    for u in pessoas:
        f = fichas.get(u.id)
        desligado = not u.ativo
        if situacao == "ativos" and desligado or situacao == "desligados" and not desligado:
            continue
        if departamento and (f.departamento if f else None) != departamento:
            continue
        if cargo_id and u.cargo_id != cargo_id:
            continue
        if tipo_contrato and (f.tipo_contrato if f else None) != tipo_contrato:
            continue
        if termo and termo not in u.nome.lower() and termo not in (u.email or "").lower() and not (digitos and digitos in (u.cpf or "")):
            continue
        out.append(resumo(u, f, nomes))
    return out


@router.get("/organograma")
def organograma(ctx: Ctx):
    """Árvore pelo gestor (só ativos). Quem não tem gestor ativo vira raiz."""
    pessoas = [p for p in service.colaboradores(ctx.db, ctx.tenant_id) if p.ativo]
    fichas = service.fichas(ctx.db, ctx.tenant_id)
    ids = {p.id for p in pessoas}
    filhos: dict[int | None, list[Usuario]] = {}
    for p in pessoas:
        g = fichas[p.id].gestor_id if p.id in fichas else None
        filhos.setdefault(g if g in ids else None, []).append(p)

    def no(p: Usuario, vistos: frozenset) -> dict:
        f = fichas.get(p.id)
        return {"id": p.id, "nome": p.nome, "cargo": p.cargo.nome if p.cargo else None, "foto_url": rotas_auth.foto_url(p),
                "departamento": f.departamento if f else None,
                "filhos": [no(c, vistos | {p.id}) for c in filhos.get(p.id, []) if c.id not in vistos]}

    return {"raizes": [no(p, frozenset()) for p in filhos.get(None, [])], "total": len(pessoas)}


# ---------------------------------------------------------------- ficha
@router.post("/colaboradores", response_model=ColaboradorOut, status_code=201)
def criar(dados: ColaboradorIn, ctx: Ctx):
    """Novo colaborador = usuário SEM acesso ao sistema + a ficha de RH. Dar acesso é em Configurações › Usuários."""
    if not dados.nome or not dados.email:
        raise HTTPException(400, "Informe o nome e o e-mail.")
    rotas_config._checar_unicos(ctx, dados.email, None)
    rotas_config._checar_cargo(ctx, dados.cargo_id)
    if dados.salario is not None and not ctx.pode("rh_remuneracao.editar"):
        raise HTTPException(403, "Seu perfil de acesso não permite informar a remuneração.")
    u = Usuario(tenant_id=ctx.tenant_id, nome=dados.nome.strip(), email=str(dados.email).lower(), perfil=Perfil.visualizador,
                acesso_sistema=False, convite_pendente=False,
                **dados.model_dump(include=set(USUARIO_CAMPOS) - {"nome", "email"}))
    ctx.db.add(u)
    ctx.db.flush()
    rotas_config._definir_perfil(ctx, u, None, Perfil.visualizador)
    resto = dados.model_dump(exclude_unset=True, include={*FICHA_CAMPOS, "contatos"})
    aplicar(ctx, u, resto)
    ctx.auditar("rh.colaborador.criar", "usuario", u.id, descricao=u.nome, depois=audit.snapshot(u))
    ctx.db.commit()
    return ficha_out(ctx, u)


@router.get("/colaboradores/{uid}", response_model=ColaboradorOut)
def ler(uid: int, ctx: Ctx):
    out = ficha_out(ctx, colaborador(ctx, uid))
    ctx.db.commit()  # a ficha nasce na primeira leitura
    return out


@router.patch("/colaboradores/{uid}", response_model=ColaboradorOut)
def alterar(uid: int, dados: ColaboradorIn, ctx: Ctx):
    u = colaborador(ctx, uid)
    f = service.ficha(ctx.db, u)
    antes = {**audit.snapshot(u), **{f"rh.{k}": v for k, v in audit.snapshot(f).items()}}
    aplicar(ctx, u, dados.model_dump(exclude_unset=True))
    depois = {**audit.snapshot(u), **{f"rh.{k}": v for k, v in audit.snapshot(f).items()}}
    a, d = audit.diff(antes, depois)
    if a or d:
        ctx.auditar("rh.colaborador.alterar", "usuario", u.id, descricao=u.nome, antes=a, depois=d)
    ctx.db.commit()
    return ficha_out(ctx, u)


@router.put("/colaboradores/{uid}/contatos", response_model=list[ContatoEmergenciaOut])
def trocar_contatos(uid: int, lista: list[ContatoEmergenciaIn], ctx: Ctx):
    u = colaborador(ctx, uid)
    salvar_contatos(ctx, u, lista)
    ctx.auditar("rh.contatos", "usuario", u.id, descricao=f"Contatos de emergência de {u.nome}")
    ctx.db.commit()
    return [ContatoEmergenciaOut.model_validate(c) for c in contatos(ctx, u.id)]


@router.post("/colaboradores/{uid}/desligar", response_model=ColaboradorOut)
def desligar(uid: int, dados: DesligarIn, ctx: Ctx):
    u = colaborador(ctx, uid)
    if u.id == ctx.usuario.id:
        raise HTTPException(400, "Você não pode desligar a si mesmo.")
    if u.perfil == Perfil.admin and u.ativo and not rotas_config._sobra_admin(ctx, u):
        raise HTTPException(400, "É preciso manter pelo menos um Administrador ativo.")
    if u.administrador and u.acesso_sistema and not ctx.usuario.administrador:
        raise HTTPException(403, "Só o administrador desliga outro administrador.")
    f = service.ficha(ctx.db, u)
    f.data_demissao = dados.data_demissao
    u.ativo = False
    removidas = 0
    if dados.encerrar_pagamentos:
        if not ctx.pode("rh_remuneracao.editar"):
            raise HTTPException(403, "Encerrar os pagamentos pede a permissão de remuneração.")
        removidas = service.encerrar_pagamentos(ctx.db, u.id, dados.data_demissao)
    ctx.auditar("rh.colaborador.desligar", "usuario", u.id,
                descricao=f"{u.nome} desligado(a) em {dados.data_demissao:%d/%m/%Y}" + (f"; {removidas} conta(s) em aberto removida(s)" if removidas else ""))
    ctx.db.commit()
    return ficha_out(ctx, u)


@router.post("/colaboradores/{uid}/reativar", response_model=ColaboradorOut)
def reativar(uid: int, ctx: Ctx):
    u = colaborador(ctx, uid)
    if u.acesso_sistema and not ctx.usuario.administrador:
        raise HTTPException(403, "Quem acessa o sistema só é reativado pelo administrador (Configurações › Usuários).")
    f = service.ficha(ctx.db, u)
    u.ativo, f.data_demissao = True, None
    ctx.auditar("rh.colaborador.reativar", "usuario", u.id, descricao=u.nome)
    ctx.db.commit()
    return ficha_out(ctx, u)


@router.post("/colaboradores/{uid}/foto", response_model=Mensagem)
async def enviar_foto(uid: int, ctx: Ctx, arquivo: UploadFile = File(...)):
    u = colaborador(ctx, uid)
    await rotas_auth._salvar_foto(u, arquivo)
    ctx.auditar("usuario.foto", "usuario", u.id, descricao=f"Foto de {u.nome} trocada pelo RH ({ctx.usuario.nome})")
    ctx.db.commit()
    return Mensagem(mensagem="Foto atualizada.")


@router.delete("/colaboradores/{uid}/foto", response_model=Mensagem)
def remover_foto(uid: int, ctx: Ctx):
    u = colaborador(ctx, uid)
    rotas_auth._apagar_foto(u)
    ctx.auditar("usuario.foto", "usuario", u.id, descricao=f"Foto de {u.nome} removida pelo RH ({ctx.usuario.nome})")
    ctx.db.commit()
    return Mensagem(mensagem="Foto removida.")


# ---------------------------------------------------------------- documentos
def doc_out(ctx, d: DocumentoRH) -> DocumentoOut:
    autor = ctx.db.get(Usuario, d.enviado_por_id) if d.enviado_por_id else None
    out = DocumentoOut.model_validate(d)
    out.enviado_por = autor.nome if autor else None
    return out


def documentos_de(ctx, uid: int) -> DocumentosOut:
    pastas = list(ctx.db.scalars(select(RhPasta).where(RhPasta.usuario_id == uid).order_by(RhPasta.nome)))
    docs = list(ctx.db.scalars(select(DocumentoRH).where(DocumentoRH.usuario_id == uid).order_by(DocumentoRH.criado_em.desc())))
    qtd = {p.id: sum(1 for d in docs if d.pasta_id == p.id) for p in pastas}
    return DocumentosOut(pastas=[PastaOut(id=p.id, nome=p.nome, qtd=qtd[p.id]) for p in pastas],
                         documentos=[doc_out(ctx, d) for d in docs])


def _documento(ctx, did: int) -> DocumentoRH:
    d = ctx.db.get(DocumentoRH, did)
    if not d or d.tenant_id != ctx.tenant_id:
        raise HTTPException(404, "Documento não encontrado.")
    return d


def _pasta(ctx, uid: int, pid: int | None) -> int | None:
    if not pid:
        return None
    p = ctx.db.get(RhPasta, pid)
    if not p or p.usuario_id != uid:
        raise HTTPException(404, "Pasta não encontrada.")
    return p.id


@router.get("/colaboradores/{uid}/documentos", response_model=DocumentosOut)
def documentos(uid: int, ctx: Ctx):
    return documentos_de(ctx, colaborador(ctx, uid).id)


@router.post("/colaboradores/{uid}/pastas", response_model=PastaOut, status_code=201)
def criar_pasta(uid: int, dados: PastaIn, ctx: Ctx):
    u = colaborador(ctx, uid)
    nome = dados.nome.strip()
    if ctx.db.scalar(select(RhPasta.id).where(RhPasta.usuario_id == u.id, func.lower(RhPasta.nome) == nome.lower())):
        raise HTTPException(409, "Já existe uma pasta com esse nome.")
    p = RhPasta(tenant_id=ctx.tenant_id, usuario_id=u.id, nome=nome)
    ctx.db.add(p)
    ctx.db.commit()
    return PastaOut(id=p.id, nome=p.nome, qtd=0)


@router.delete("/pastas/{pid}", response_model=Mensagem)
def excluir_pasta(pid: int, ctx: Ctx):
    p = ctx.db.get(RhPasta, pid)
    if not p or p.tenant_id != ctx.tenant_id:
        raise HTTPException(404, "Pasta não encontrada.")
    # os documentos da pasta não somem: voltam para "Sem pasta" (ON DELETE SET NULL)
    for d in ctx.db.scalars(select(DocumentoRH).where(DocumentoRH.pasta_id == p.id)):
        d.pasta_id = None
    ctx.db.delete(p)
    ctx.auditar("rh.pasta.excluir", "rh_pasta", pid, descricao=p.nome)
    ctx.db.commit()
    return Mensagem(mensagem="Pasta excluída. Os documentos dela ficaram em \"Sem pasta\".")


@router.post("/colaboradores/{uid}/documentos", response_model=list[DocumentoOut], status_code=201)
async def enviar_documentos(uid: int, ctx: Ctx, arquivos: list[UploadFile] = File(...), pasta_id: int | None = Form(None),
                            tipo: str | None = Form(None), descricao: str | None = Form(None), data: date | None = Form(None)):
    u = colaborador(ctx, uid)
    pid = _pasta(ctx, u.id, pasta_id)
    destino_dir = tenancy.pasta_base() / "rh" / "documentos" / str(u.id)
    destino_dir.mkdir(parents=True, exist_ok=True)
    novos = []
    for arq in arquivos:
        nome = Path(arq.filename or "arquivo").name
        ext = Path(nome).suffix.lower()
        if ext not in DOC_EXT:
            raise HTTPException(400, f"Tipo de arquivo não aceito: {nome}")
        conteudo = await arq.read()
        if len(conteudo) > DOC_MAX:
            raise HTTPException(400, f"{nome} passa de 25 MB.")
        destino = destino_dir / f"{uuid.uuid4().hex}{ext}"
        destino.write_bytes(conteudo)
        d = DocumentoRH(tenant_id=ctx.tenant_id, usuario_id=u.id, pasta_id=pid, tipo=(tipo or "").strip()[:120] or None,
                        descricao=(descricao or "").strip()[:200] or None, data=data, nome=nome[:255], caminho=str(destino),
                        tamanho=len(conteudo), mime=arq.content_type, enviado_por_id=ctx.usuario.id)
        ctx.db.add(d)
        novos.append(d)
    ctx.db.flush()
    ctx.auditar("rh.documento.enviar", "usuario", u.id, descricao=f"{u.nome}: {', '.join(d.nome for d in novos)}")
    ctx.db.commit()
    return [doc_out(ctx, d) for d in novos]


@router.get("/documentos/{did}")
def baixar_documento(did: int, ctx: Ctx, download: bool = False):
    d = _documento(ctx, did)
    if not Path(d.caminho).exists():
        raise HTTPException(404, "O arquivo não está mais no servidor.")
    return FileResponse(d.caminho, filename=d.nome, media_type=d.mime or None,
                        content_disposition_type="attachment" if download else "inline")


@router.patch("/documentos/{did}", response_model=DocumentoOut)
def alterar_documento(did: int, dados: DocumentoPatch, ctx: Ctx):
    d = _documento(ctx, did)
    mud = dados.model_dump(exclude_unset=True)
    if "pasta_id" in mud:
        d.pasta_id = _pasta(ctx, d.usuario_id, mud.pop("pasta_id"))
    for k, v in mud.items():
        setattr(d, k, (v.strip() or None) if isinstance(v, str) else v)
    ctx.db.commit()
    return doc_out(ctx, d)


@router.delete("/documentos/{did}", response_model=Mensagem)
def excluir_documento(did: int, ctx: Ctx):
    d = _documento(ctx, did)
    caminho, nome = Path(d.caminho), d.nome
    ctx.db.delete(d)
    ctx.auditar("rh.documento.excluir", "usuario", d.usuario_id, descricao=nome)
    ctx.db.commit()
    if caminho.exists():
        caminho.unlink()
    return Mensagem(mensagem="Documento excluído.")


# ---------------------------------------------------------------- painel e configurações
@router.get("/painel")
def ver_painel(ctx: Ctx):
    dados = painel.indicadores(ctx.db, ctx.tenant_id)
    hoje = date.today()
    dados["proximas_comemoracoes"] = [
        {"usuario_id": i["usuario"].id, "nome": i["usuario"].nome, "tipo": i["tipo"], "dia": i["dia"].isoformat(), "anos": i["anos"],
         "foto_url": rotas_auth.foto_url(i["usuario"])} for i in rotina.proximas(ctx.db, ctx.tenant_id, hoje, 30)]
    ctx.db.commit()
    return dados


@router.get("/configuracoes", response_model=ConfigRHOut)
def ler_config(ctx: Ctx):
    cfg = service.config(ctx.db, ctx.tenant_id)
    ctx.db.commit()
    return ConfigRHOut(aviso_aniversario=cfg.aviso_aniversario, aviso_tempo_casa=cfg.aviso_tempo_casa, aviso_mensagem=cfg.aviso_mensagem,
                       departamentos=cfg.departamentos or [], cidade_documentos=cfg.cidade_documentos)


@router.put("/configuracoes", response_model=ConfigRHOut)
def salvar_config(dados: ConfigRHIn, ctx: Ctx):
    cfg = service.config(ctx.db, ctx.tenant_id)
    antes = audit.snapshot(cfg)
    cfg.aviso_aniversario, cfg.aviso_tempo_casa = dados.aviso_aniversario, dados.aviso_tempo_casa
    cfg.aviso_mensagem = (dados.aviso_mensagem or "").strip() or None
    cfg.departamentos = sorted({d.strip()[:120] for d in dados.departamentos if d and d.strip()}, key=str.lower)
    cfg.cidade_documentos = (dados.cidade_documentos or "").strip() or None
    ctx.db.flush()
    a, d = audit.diff(antes, audit.snapshot(cfg))
    ctx.auditar("rh.configuracoes", "rh_config", ctx.tenant_id, descricao="Configurações do RH", antes=a, depois=d)
    ctx.db.commit()
    return ler_config(ctx)
