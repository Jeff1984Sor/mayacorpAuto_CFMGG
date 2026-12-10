"""Fatura (Nota de Honorários) gerada para cada NFS-e emitida.

Mesmo desenho da NH do sistema RCA: emitente à esquerda e logo do escritório à direita, título com
Emissão / Vencimento / Documento nº / Nota Fiscal, cliente, item, totais e dados para pagamento.
Aqui com um extra: QR Code PIX "copia e cola" já com o valor.

A fatura acompanha a nota: nota paga (extrato ou baixa manual) = fatura paga na mesma data;
nota cancelada = fatura cancelada.
"""

from datetime import date, timedelta
from decimal import Decimal
from io import BytesIO
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.documentos import formatar_documento
from app.core.models import Identidade
from app.modules.rpa_nfse import service
from app.modules.rpa_nfse.models import ConfigNfse, Fatura, Nfse, StatusFatura, StatusNfse, TipoFatura
from app.modules.rpa_nfse.pix import br_code
from app.modules.rpa_nfse.prefeitura_sp import link_da_nfse
from app.modules.rpa_nfse.qr import QrFlowable


def ultimo_numero(db: Session, tipo: TipoFatura, *, emissora_id: int | None = None, tenant_id: int | None = None) -> int:
    q = select(func.max(Fatura.numero)).where(Fatura.tipo == tipo)
    q = q.where(Fatura.emissora_id == emissora_id) if emissora_id else q.where(Fatura.tenant_id == tenant_id)
    return db.scalar(q) or 0


def numero_definido(cfg: ConfigNfse | None, tipo: TipoFatura) -> int:
    """Próximo número escolhido em Configurações (0 = segue a sequência)."""
    if not cfg:
        return 0
    return (cfg.fatura_proxima_nd if tipo == TipoFatura.despesas else cfg.fatura_proxima_nh) or 0


def proximo_numero(db: Session, emissora_id: int, tipo: TipoFatura = TipoFatura.honorarios) -> int:
    """Numeração própria por emissora e tipo (NH / ND), contínua entre os anos. Nunca volta para um número já usado."""
    from app.modules.rpa_nfse.models import Emissora

    cfg = db.scalar(select(ConfigNfse).join(Emissora, Emissora.tenant_id == ConfigNfse.tenant_id)
                    .where(Emissora.id == emissora_id))
    return max(ultimo_numero(db, tipo, emissora_id=emissora_id) + 1, numero_definido(cfg, tipo))


def criar(db: Session, nota: Nfse, cfg: ConfigNfse) -> Fatura | None:
    """Idempotente: a nota tem no máximo uma fatura."""
    existente = db.scalar(select(Fatura).where(Fatura.nfse_id == nota.id))
    if existente:
        return existente
    origem_id = (nota.rps.dados_json or {}).get("fatura_id")
    if origem_id and (origem := db.get(Fatura, origem_id)) and origem.nfse_id is None:
        origem.nfse_id = nota.id
        origem.nfse = nota
        salvar_pdf(db, origem, cfg)
        return origem
    emissao = nota.data_emissao.date() if hasattr(nota.data_emissao, "date") else date.today()
    fat = Fatura(
        tenant_id=nota.tenant_id, emissora_id=nota.emissora_id, nfse_id=nota.id, tomador_id=nota.tomador_id,
        ano=emissao.year, numero=proximo_numero(db, nota.emissora_id), data_emissao=emissao,
        data_vencimento=emissao if cfg.fatura_vencimento_modo == "emissao"
        else emissao + timedelta(days=cfg.fatura_dias_vencimento if cfg.fatura_dias_vencimento is not None else 10),
        descricao=nota.rps.discriminacao or "Honorários advocatícios", valor=nota.valor,
    )
    db.add(fat)
    db.flush()
    fat.nfse = nota
    fat.emissora = nota.emissora
    salvar_pdf(db, fat, cfg)
    return fat


def sincronizar(db: Session, nota: Nfse) -> None:
    """Espelha na fatura o que aconteceu com a nota (baixa, estorno ou cancelamento)."""
    fat = db.scalar(select(Fatura).where(Fatura.nfse_id == nota.id))
    if not fat:
        return
    if nota.status == StatusNfse.cancelada and fat.origem == "faturamento":
        # a cobrança continua valendo: a fatura volta a aguardar uma nova NFS-e
        fat.nfse_id, fat.nfse = None, None
        fat.status, fat.pago_em = StatusFatura.aberta, None
        fat.observacao = ((fat.observacao or "") + f"\nNFS-e {nota.numero} cancelada: emita uma nova nota.").strip()
    elif nota.status == StatusNfse.cancelada:
        fat.status = StatusFatura.cancelada
    elif nota.pago_em:
        fat.status, fat.pago_em = StatusFatura.paga, nota.pago_em
    else:
        fat.status, fat.pago_em = StatusFatura.aberta, None
    salvar_pdf(db, fat, service.config_nfse(db, nota.tenant_id))
    espelhar_no_financeiro(db, fat)


def espelhar_no_financeiro(db: Session, fat: Fatura, conta_id: int | None = None) -> None:
    """Recebimento da fatura vira crédito no extrato (Financeiro › Conta Bancária)."""
    from app.modules.financas.service import espelhar_recebimento

    espelhar_recebimento(db, fat, conta_id)


class BaixaInvalida(ValueError):
    pass


def dar_baixa(db: Session, fat: Fatura, data: date, *, valor: Decimal | None = None, conta_bancaria_id: int | None = None,
              origem: str = "manual") -> None:
    """Baixa da fatura (tela de Faturas e Financeiro › Conciliação): dá baixa também na NFS-e, que é o mesmo
    recebimento, e lança UM crédito na conta bancária (`espelhar_recebimento` reaproveita o que já existir)."""
    if fat.status != StatusFatura.aberta:
        raise BaixaInvalida("Esta fatura não está em aberto.")
    n = fat.nfse
    if not n:  # ND ou NH ainda sem nota
        fat.status, fat.pago_em = StatusFatura.paga, data
        salvar_pdf(db, fat, service.config_nfse(db, fat.tenant_id))
        espelhar_no_financeiro(db, fat, conta_bancaria_id)
        return
    n.pago_em, n.valor_pago, n.baixa_origem = data, valor or fat.total, origem
    sincronizar(db, n)
    if conta_bancaria_id:
        espelhar_no_financeiro(db, fat, conta_bancaria_id)


def desfazer_baixa(db: Session, fat: Fatura) -> None:
    """Fatura paga volta a ficar em aberto e o crédito sai da conta bancária."""
    if fat.status != StatusFatura.paga:
        raise BaixaInvalida("Esta fatura não está paga.")
    n = fat.nfse
    if not n:
        fat.status, fat.pago_em = StatusFatura.aberta, None
        salvar_pdf(db, fat, service.config_nfse(db, fat.tenant_id))
        espelhar_no_financeiro(db, fat)
        return
    if n.lancamento_id:
        raise BaixaInvalida("Esta baixa veio do extrato: desfaça pela tela de Recebimentos.")
    n.pago_em = n.valor_pago = n.baixa_origem = None
    sincronizar(db, n)


# ordem em que os tributos retidos aparecem na fatura
ROTULO_RETENCAO = {"ret_ir": "IR", "ret_csll": "CSLL", "ret_pis": "PIS", "ret_cofins": "COFINS", "ret_inss": "INSS"}


def retencoes(db: Session, fat: Fatura) -> Decimal:
    """Soma das retenções federais da nota desta fatura (ver retencoes_por_tributo)."""
    return sum(retencoes_por_tributo(db, fat).values(), Decimal(0))


def retencoes_por_tributo(db: Session, fat: Fatura) -> dict[str, Decimal]:
    """Retenções federais (IR, CSLL, PIS, COFINS, INSS) da nota desta fatura, só as maiores que zero.

    Com NFS-e emitida: as que foram na nota. Sem nota ainda: as que a nota vai ter, pela regra fiscal do cliente.
    Nota de Despesas (ND) não vira NFS-e: nenhuma.
    """
    from app.core.documentos import so_digitos
    from app.modules.rpa_nfse import validator

    if fat.tipo == TipoFatura.despesas:
        return {}
    if fat.regra_retencao == "sem" and not fat.nfse:  # regra "sem retenção" (faturamento/retencao.py)
        return {}
    if fat.nfse and fat.nfse.rps:
        rps = fat.nfse.rps
        dados = rps.dados_json or {}
        doc = so_digitos((dados.get("tomador") or {}).get("cpf_cnpj"))
        ret = validator.calcular_retencoes(fat.nfse.valor, dados.get("layout2") or {}, doc)
    else:
        tomador = fat.tomador
        doc = so_digitos(tomador.cpf_cnpj if tomador else None)
        if len(doc) != 14:  # pessoa física não retém
            return {}
        emissora = fat.emissora
        params = validator.resolver_parametros(service.parametros_da_emissora(db, fat.emissora_id),
                                               (emissora.cod_servico_padrao if emissora else "") or "", fat.tomador_id)
        ret = validator.calcular_retencoes(fat.total, params, doc)
    return {k: ret[k] for k in ROTULO_RETENCAO if ret.get(k)}


def valor_a_pagar(db: Session | None, fat: Fatura) -> Decimal:
    """O que o cliente paga de fato: total da fatura menos as retenções da nota."""
    return fat.total - (retencoes(db, fat) if db is not None else Decimal(0))


def do_cliente(tomador_id: int):
    """Filtro "cliente": faturas no nome dele (pagador) ou de contrato dele pagas por outro."""
    from sqlalchemy import or_

    from app.modules.faturamento.models import Contrato

    return or_(Fatura.tomador_id == tomador_id,
               Fatura.contrato_id.in_(select(Contrato.id).where(Contrato.tomador_id == tomador_id)))


def casos_das_faturas(db: Session, ids: list[int]) -> dict[int, str]:
    """Título do(s) caso(s) de cada fatura (os itens dizem de que caso é a cobrança), para mostrar e buscar."""
    from app.modules.faturamento.models import Caso, FaturaItem

    if not ids:
        return {}
    titulos: dict[int, list[str]] = {}
    for fid, titulo in db.execute(
        select(FaturaItem.fatura_id, Caso.titulo).join(Caso, FaturaItem.caso_id == Caso.id)
        .where(FaturaItem.fatura_id.in_(ids)).order_by(FaturaItem.id)
    ):
        lista = titulos.setdefault(fid, [])
        if titulo and titulo not in lista:
            lista.append(titulo)
    return {fid: " · ".join(lista) for fid, lista in titulos.items()}


def link_da_nota(fat: Fatura) -> str | None:
    """Link público da NFS-e desta fatura na Prefeitura (nota simulada não tem)."""

    n = fat.nfse
    if not n or n.simulada or not fat.emissora or service.nota_migrada(n):
        return None
    return link_da_nfse(n)


def situacao(fat: Fatura) -> str:
    if fat.status == StatusFatura.aberta and fat.data_vencimento < date.today():
        return "vencida"
    return fat.status.value


def pix_da_fatura(fat: Fatura) -> str | None:
    e = fat.emissora
    if not e.chave_pix or fat.status != StatusFatura.aberta:
        return None
    from sqlalchemy.orm import object_session

    valor = valor_a_pagar(object_session(fat), fat)  # com retenção, o PIX sai no líquido
    return br_code(e.chave_pix, e.razao_social, e.cidade or "SAO PAULO", valor, fat.codigo.replace(" ", "").replace("/", ""))


def salvar_pdf(db: Session, fat: Fatura, cfg: ConfigNfse) -> None:
    prefixo = "ND" if fat.tipo == TipoFatura.despesas else "NH"
    destino = service.pasta(fat.emissora_id, fat.data_emissao) / f"Fatura_{prefixo}{fat.numero:05d}.pdf"
    conteudo = gerar_pdf(fat, db.get(Identidade, fat.tenant_id), cfg)
    if fat.tipo == TipoFatura.despesas and fat.id:  # ND leva os comprovantes das despesas no fim (anexos_nd.py)
        from app.modules.rpa_nfse import anexos_nd

        db.flush()
        conteudo = anexos_nd.anexar_comprovantes(db, fat.id, conteudo)
    destino.write_bytes(conteudo)
    fat.pdf_path = str(destino)


def dados_cliente(fat: Fatura) -> dict:
    """Cliente da fatura: o que foi para a nota (se já existe NFS-e) ou o cadastro do cliente."""
    if fat.nfse:
        return (fat.nfse.rps.dados_json or {}).get("tomador", {})
    t = fat.tomador
    if not t:
        return {}
    return {"nome": t.nome, "cpf_cnpj": t.cpf_cnpj, "logradouro": t.logradouro, "numero": t.numero,
            "bairro": t.bairro, "cidade": t.cidade, "uf": t.uf, "cep": t.cep, "email": (t.emails or [None])[0]}


def _contrato(fat: Fatura):
    from sqlalchemy.orm import object_session

    from app.modules.faturamento.models import Contrato
    from app.modules.faturamento.service import usa_contrato

    sess = object_session(fat)
    if not sess or not usa_contrato(sess, fat.tenant_id):  # sem a figura do contrato: a nota não fala dele
        return None
    return sess.get(Contrato, fat.contrato_id)


def _brl(v) -> str:
    return "R$ " + f"{Decimal(v):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _hhmm(minutos: int | None) -> str:
    m = int(minutos or 0)
    return f"{m // 60:02d}:{m % 60:02d}"


def _detalhes_dos_itens(fat: Fatura, itens: list, rotulo_caso: str = "Caso") -> dict:
    """Para o PDF: por item, quem trabalhou, o cargo (categoria), os minutos exatos e a descrição do lançamento de
    horas; e a linha "Caso: #n • campo: valor" de cada caso (campos adicionais, como Segurado/Produto/Aviso)."""
    from sqlalchemy import select
    from sqlalchemy.orm import object_session

    from app.core.models import Cargo, Usuario
    from app.modules.faturamento.models import CampoAdicional, Timesheet

    db = object_session(fat)
    out: dict = {"itens": {}, "casos": []}
    if db is None:  # fatura em memória (prévia do modelo): minutos pela quantidade
        out["itens"] = {i.id: {"minutos": int(round(i.quantidade * 60))} for i in itens if i.tipo == "hora" and i.quantidade}
        return out
    ids = [i.id for i in itens if i.tipo == "hora"]
    if ids:
        q = (select(Timesheet.fatura_item_id, Timesheet.minutos, Timesheet.descricao, Usuario.nome, Cargo.nome)
             .join(Usuario, Usuario.id == Timesheet.profissional_id).outerjoin(Cargo, Cargo.id == Usuario.cargo_id)
             .where(Timesheet.fatura_item_id.in_(ids)))
        for fid, minutos, desc, nome, cargo in db.execute(q):
            out["itens"][fid] = {"minutos": minutos, "descricao": desc, "profissional": nome, "categoria": cargo}
    for i in itens:  # horas sem lançamento ligado: minutos pela quantidade
        if i.tipo == "hora" and i.id not in out["itens"] and i.quantidade:
            out["itens"][i.id] = {"minutos": int(round(i.quantidade * 60))}
    casos = {i.caso.id: i.caso for i in itens if i.caso}
    if casos:
        campos = list(db.scalars(select(CampoAdicional).where(CampoAdicional.tenant_id == fat.tenant_id)
                                 .order_by(CampoAdicional.ordem, CampoAdicional.id)))
        for c in sorted(casos.values(), key=lambda c: c.numero):
            valores = c.campos or {}
            partes = [f"<b>{rotulo_caso}:</b> #{c.numero}"]
            for campo in campos:
                v = valores.get(str(campo.id), valores.get(campo.id))
                if v not in (None, "", []):
                    partes.append(f"<b>{campo.nome}:</b> {', '.join(map(str, v)) if isinstance(v, list) else v}")
            if len(partes) == 1:
                partes.append(c.titulo)
            out["casos"].append(" &nbsp;•&nbsp; ".join(partes))
    return out


def _bloco_campos_do_cliente(fat: Fatura, estilo, largura, cor) -> list:
    """Campos da fatura configurados no cliente (nº de autorização, caso, valor líquido...): "Rótulo: valor" num
    quadro próprio (faturamento/campos_nota.py). Fatura da nota do arquivo (Lello) não tem."""
    from html import escape

    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, Spacer, Table, TableStyle
    from sqlalchemy.orm import object_session

    from app.modules.faturamento import campos_nota

    db = object_session(fat)
    if db is None or fat.origem != "faturamento":
        return []
    linhas = campos_nota.linhas(db, fat, "nh")
    if not linhas:
        return []
    corpo = [[Paragraph(f"<b>{escape(r)}:</b> {escape(v)}", estilo)] for r, v in linhas]
    t = Table(corpo, colWidths=[largura])
    t.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 0.5, cor), ("TOPPADDING", (0, 0), (-1, -1), 2),
                           ("BOTTOMPADDING", (0, 0), (-1, -1), 2), ("LEFTPADDING", (0, 0), (-1, -1), 6),
                           ("RIGHTPADDING", (0, 0), (-1, -1), 6)]))
    return [t, Spacer(1, 4 * mm)]


# Rótulos fixos do PDF por idioma do modelo (Configurações › Modelo de Notas). Datas dd/mm/aaaa e R$ nos dois.
ROTULOS_PDF: dict[str, dict[str, str]] = {
    "pt": {
        "emissao": "Emissão", "vencimento": "Vencimento", "documento": "Documento nº", "nota_fiscal": "Nota Fiscal",
        "paga_em": "PAGA EM", "cancelada": "CANCELADA",
        "simulacao": "SIMULAÇÃO — documento de demonstração, sem valor de cobrança",
        "cliente": "Cliente", "contrato": "Contrato", "caso": "Caso", "nfse": "NFS-e",
        "nfse_anterior": "emitida no sistema anterior", "rps": "RPS", "lote": "Lote", "verificacao": "Verificação NFS-e",
        "data": "Data", "integrante": "Integrante", "categoria": "Categoria", "hora_prof": "Hora Prof.", "horas": "Horas",
        "valor": "Valor (R$)", "descricao": "Descrição", "subtotal_de": "Subtotal", "sem_contrato": "Sem contrato",
        "sem_caso": "Sem caso", "sem_profissional": "Sem profissional", "total_horas": "Total de horas",
        "liquido": "Valores lançados (líquido)", "gross_up": "Tributos retidos (gross up)", "subtotal": "Subtotal",
        "desconto": "Desconto", "juros": "Juros/multa", "total_honorarios": "Total de honorários",
        "desc_tributos": "Descrição dos tributos", "tributos_retidos": "Tributos retidos", "valor_a_pagar": "VALOR A PAGAR",
        "total_a_pagar": "TOTAL A PAGAR", "dados_pagamento": "Dados para pagamento",
        "forma_pagamento": "Forma de pagamento", "banco": "Banco", "agencia": "Agência", "conta": "Conta",
        "favorecido": "Favorecido", "chave_pix": "Chave PIX", "pix_copia": "PIX copia e cola",
        "pagina": "Página {n} de {t}", "tel": "Tel",
    },
    "en": {
        "emissao": "Issue date", "vencimento": "Due date", "documento": "Document no.", "nota_fiscal": "Tax invoice",
        "paga_em": "PAID ON", "cancelada": "CANCELLED",
        "simulacao": "SIMULATION — demonstration document, not a valid bill",
        "cliente": "Client", "contrato": "Engagement", "caso": "Matter", "nfse": "NFS-e",
        "nfse_anterior": "issued in the previous system", "rps": "RPS", "lote": "Batch",
        "verificacao": "NFS-e verification", "data": "Date", "integrante": "Professional", "categoria": "Position",
        "hora_prof": "Hourly rate", "horas": "Hours", "valor": "Amount (R$)", "descricao": "Description",
        "subtotal_de": "Subtotal", "sem_contrato": "No engagement", "sem_caso": "No matter",
        "sem_profissional": "No professional", "total_horas": "Total hours", "liquido": "Amounts billed (net)",
        "gross_up": "Withheld taxes (gross up)", "subtotal": "Subtotal", "desconto": "Discount",
        "juros": "Interest/late fee", "total_honorarios": "Total fees", "desc_tributos": "Withheld taxes",
        "tributos_retidos": "Withheld taxes", "valor_a_pagar": "AMOUNT DUE", "total_a_pagar": "TOTAL DUE",
        "dados_pagamento": "Payment details", "forma_pagamento": "Payment method", "banco": "Bank",
        "agencia": "Branch", "conta": "Account", "favorecido": "Payee", "chave_pix": "PIX key",
        "pix_copia": "PIX copy and paste", "pagina": "Page {n} of {t}", "tel": "Phone",
    },
}
FORMAS_EN = {"boleto": "Bank slip (boleto)", "pix": "PIX", "transferencia": "Bank transfer / deposit", "cartao": "Card",
             "outro": "Other"}


def _texto_livre(texto: str | None, valores: dict[str, str]) -> str:
    """Texto digitado no modelo: variáveis trocadas, sem marcação (o & não quebra o PDF), quebras de linha mantidas."""
    from html import escape

    from app.modules.faturamento.modelos_nota import preencher

    return escape(preencher(texto, valores), quote=False).replace("\n", "<br/>")


def gerar_pdf(fat: Fatura, ident: Identidade | None, cfg: ConfigNfse, modelo=None) -> bytes:
    """PDF da fatura desenhado pelo modelo de nota (o do cliente para o tipo, senão o padrão: modelos_nota.py).
    O padrão (tudo ligado, sem agrupamento, português) é o desenho de sempre."""
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_RIGHT
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import HRFlowable, Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    from sqlalchemy.orm import object_session

    from app.modules.faturamento import modelos_nota

    sessao = object_session(fat)
    m = modelo if modelo is not None else modelos_nota.modelo_da_fatura(sessao, fat)
    R = ROTULOS_PDF.get(m.idioma or "pt", ROTULOS_PDF["pt"])

    DARK, TX, CINZA = colors.HexColor("#333333"), colors.HexColor("#222222"), colors.HexColor("#666666")
    DESTAQUE = colors.HexColor(ident.cor_destaque) if ident and ident.cor_destaque else colors.HexColor("#1E2D6B")
    try:  # cor do modelo: título e valor a pagar (vazio = o cinza escuro de sempre)
        COR = colors.HexColor(m.cor_destaque) if m.cor_destaque else DARK
    except ValueError:
        COR = DARK
    LARG = 174 * mm
    ss = getSampleStyleSheet()
    p = ParagraphStyle("p", parent=ss["Normal"], fontName="Helvetica", fontSize=8, leading=11, textColor=TX)
    p_sm = ParagraphStyle("sm", parent=p, fontSize=7, leading=9.5, textColor=CINZA)
    p_sm_r = ParagraphStyle("smr", parent=p_sm, alignment=TA_RIGHT)
    p_r = ParagraphStyle("r", parent=p, alignment=TA_RIGHT)
    p_th = ParagraphStyle("th", parent=p, fontName="Helvetica-Bold", fontSize=7, textColor=DARK)
    p_th_r = ParagraphStyle("thr", parent=p_th, alignment=TA_RIGHT)
    p_nome = ParagraphStyle("nome", parent=p, fontName="Helvetica-Bold", fontSize=10, textColor=DARK)
    p_tit = ParagraphStyle("tit", parent=p, fontName="Helvetica-Bold", fontSize=12, textColor=COR)
    p_total = ParagraphStyle("tot", parent=p, fontName="Helvetica-Bold", fontSize=11, alignment=TA_RIGHT, textColor=DESTAQUE)

    def linha(esp=0.7, antes=3, depois=3, cor=DARK):
        return HRFlowable(width="100%", thickness=esp, color=cor, spaceBefore=antes, spaceAfter=depois, lineCap="butt")

    def d(x):
        return x.strftime("%d/%m/%Y") if x else "----"

    e, nota = fat.emissora, fat.nfse
    tom = dados_cliente(fat)
    vars_ = modelos_nota.variaveis_da_fatura(fat, tom)
    titulo_txt = modelos_nota.preencher(m.titulo, vars_) or fat.codigo
    story = []

    # ---- cabeçalho: emitente + logo do escritório
    emp = [Paragraph(e.razao_social, p_nome)]
    det = [f"CNPJ: {formatar_documento(e.cnpj)}", f"I.M.: {e.ccm}"]
    emp.append(Paragraph(" &nbsp;•&nbsp; ".join(det), p_sm))
    if m.mostrar_emitente:
        l1 = ", ".join(x for x in [e.logradouro, e.numero, e.complemento] if x)
        l2 = " - ".join(x for x in [e.bairro, e.cidade, e.uf] if x) + (f" - CEP {e.cep[:5]}-{e.cep[5:]}" if e.cep else "")
        for t in (l1, l2):
            if t:
                emp.append(Paragraph(t, p_sm))
        contato = " &nbsp;•&nbsp; ".join(x for x in [f"{R['tel']}: {e.telefone}" if e.telefone else "", e.email or ""] if x)
        if contato:
            emp.append(Paragraph(contato, p_sm))
    logo = ""
    if (m.mostrar_logo and ident and ident.logo_path and Path(ident.logo_path).exists()
            and not ident.logo_path.lower().endswith(".svg")):
        try:
            logo = Image(ident.logo_path)
            ratio = logo.imageWidth / float(logo.imageHeight or 1)
            logo.drawHeight = 20 * mm
            logo.drawWidth = min(55 * mm, 20 * mm * ratio)
            logo.hAlign = "RIGHT"
        except Exception:  # noqa: BLE001 — logo ilegível não pode quebrar a fatura
            logo = ""
    head = Table([[emp, logo]], colWidths=[LARG - 58 * mm, 58 * mm])
    head.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("ALIGN", (1, 0), (1, 0), "RIGHT"),
                              ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0)]))
    story += [head, linha(1.0, 6, 8)]

    # ---- título + meta
    meta = [[Paragraph(R["emissao"], p_sm), Paragraph(f"<b>{d(fat.data_emissao)}</b>", p_sm_r)],
            [Paragraph(R["vencimento"], p_sm), Paragraph(f"<b>{d(fat.data_vencimento)}</b>", p_sm_r)],
            [Paragraph(R["documento"], p_sm), Paragraph(f"<b>{fat.codigo}</b>", p_sm_r)]]
    if nota:
        meta.append([Paragraph(R["nota_fiscal"], p_sm), Paragraph(f"<b>{nota.numero}</b>", p_sm_r)])
    mt = Table(meta, colWidths=[28 * mm, 30 * mm])
    mt.setStyle(TableStyle([("TOPPADDING", (0, 0), (-1, -1), 1), ("BOTTOMPADDING", (0, 0), (-1, -1), 1),
                            ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0)]))
    titulo = [Paragraph(_texto_livre(m.titulo, vars_) or fat.codigo, p_tit)]
    if m.subtitulo:
        titulo.append(Paragraph(_texto_livre(m.subtitulo, vars_), p_sm))
    tit = Table([[titulo, mt]], colWidths=[LARG - 58 * mm, 58 * mm])
    tit.setStyle(TableStyle([("VALIGN", (0, 0), (0, 0), "MIDDLE"), ("VALIGN", (1, 0), (1, 0), "TOP"),
                             ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0)]))
    story += [tit, linha(1.2, 8, 10)]

    selo = {"paga": (f"{R['paga_em']} {d(fat.pago_em)}", "#1A8F5E"), "cancelada": (R["cancelada"], "#C94343")}.get(fat.status.value)
    if selo:
        story += [Paragraph(f"<b>{selo[0]}</b>", ParagraphStyle("selo", parent=p, textColor=colors.HexColor(selo[1]))),
                  Spacer(1, 3 * mm)]
    if nota and nota.simulada:
        story += [Paragraph(f"<b>{R['simulacao']}</b>",
                            ParagraphStyle("sim", parent=p_sm, textColor=colors.HexColor("#C94343"))), Spacer(1, 2 * mm)]

    # ---- cliente
    doc = formatar_documento(tom.get("cpf_cnpj"))
    story.append(Paragraph(f"<b>{R['cliente']}:</b> {tom.get('nome', '')}" + (f" &nbsp;•&nbsp; {'CPF' if len(tom.get('cpf_cnpj') or '') == 11 else 'CNPJ'}: {doc}" if doc else ""), p_sm))
    end = " - ".join(x for x in [", ".join(x for x in [tom.get("logradouro"), tom.get("numero")] if x),
                                 tom.get("bairro"), tom.get("cidade"), tom.get("uf")] if x)
    if end and m.mostrar_endereco_cliente:
        story.append(Paragraph(end, p_sm))
    if m.mostrar_contrato and fat.contrato_id and (contrato := _contrato(fat)):
        story.append(Paragraph(f"<b>{R['contrato']}:</b> #{contrato.numero} — {contrato.nome}", p_sm))
    if m.mostrar_rps and nota and service.nota_migrada(nota):
        story.append(Paragraph(f"<b>{R['nfse']}:</b> {nota.numero} &nbsp;•&nbsp; {R['nfse_anterior']}", p_sm))
    elif m.mostrar_rps and nota:
        story.append(Paragraph(f"<b>{R['rps']}:</b> {nota.rps.serie}-{nota.rps.numero} &nbsp;•&nbsp; <b>{R['lote']}:</b> #{nota.rps.lote.numero:04d} "
                               f"&nbsp;•&nbsp; <b>{R['verificacao']}:</b> {nota.cod_verificacao}", p_sm))
    story.append(Spacer(1, 5 * mm))
    if m.observacao:  # capa: texto fixo do modelo, antes dos itens
        story += [Paragraph(_texto_livre(m.observacao, vars_), p_sm), Spacer(1, 4 * mm)]

    # ---- item(s)
    # horas "não demonstradas" pelos limites da regra (faturamento/limites.py) ficam faturadas, mas fora da NH
    linhas_itens = [i for i in getattr(fat, "itens", []) or [] if not (getattr(i, "limite", None) or {}).get("oculto")]
    extra = _detalhes_dos_itens(fat, linhas_itens, R["caso"]) if linhas_itens else {"itens": {}, "casos": []}
    if linhas_itens and m.mostrar_casos:
        pos = len(story) - (3 if m.observacao else 1)  # as linhas dos casos ficam no bloco do cliente
        for linha_caso in extra["casos"]:
            story.insert(pos, Paragraph(linha_caso, p_sm))
            pos += 1
    total_min = sum(v.get("minutos") or 0 for v in extra["itens"].values())
    if linhas_itens and m.itens_modo != "total":  # uma linha por lançamento, com a descrição completa embaixo
        story += [_tabela_de_itens(fat, m, R, linhas_itens, extra, LARG, d, (p_sm, p_sm_r, p_th, p_th_r), DARK), Spacer(1, 4 * mm)]
    else:
        desc = (fat.descricao or "").replace("\n", "<br/>")
        itens = [[Paragraph(R["descricao"], p_th), Paragraph(R["valor"], p_th_r)],
                 [Paragraph(desc, p), Paragraph(_brl(fat.valor).replace("R$ ", ""), p_r)]]
        t = Table(itens, colWidths=[LARG - 35 * mm, 35 * mm])
        t.setStyle(TableStyle([("LINEABOVE", (0, 0), (-1, 0), 1.0, DARK), ("LINEBELOW", (0, 0), (-1, 0), 1.0, DARK),
                               ("LINEBELOW", (0, 1), (-1, -1), 0.5, DARK), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                               ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                               ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0)]))
        story += [t, Spacer(1, 3 * mm)]
        if not linhas_itens:
            total_min = 0

    if m.mostrar_campos_cliente:
        story += _bloco_campos_do_cliente(fat, p_sm, LARG, DARK)

    # ---- totais (à direita: total de horas e TOTAL A PAGAR em destaque)
    tot = []
    if total_min and m.mostrar_total_horas and (m.col_horas or m.itens_modo == "total"):
        tot.append([Paragraph(R["total_horas"], p_sm_r), Paragraph(f"<b>{_hhmm(total_min)}</b>", p_sm_r)])
    if fat.gross_up:  # gross up (faturamento/retencao.py): os itens são o líquido; o acréscimo leva ao bruto da nota
        tot.append([Paragraph(R["liquido"], p_sm_r), Paragraph(_brl(fat.valor - fat.gross_up), p_sm_r)])
        tot.append([Paragraph(R["gross_up"], p_sm_r), Paragraph(_brl(fat.gross_up), p_sm_r)])
    if fat.desconto or fat.juros:
        tot.append([Paragraph(R["subtotal"], p_sm_r), Paragraph(_brl(fat.valor), p_sm_r)])
    if fat.desconto:
        tot.append([Paragraph(R["desconto"], p_sm_r), Paragraph("- " + _brl(fat.desconto), p_sm_r)])
    if fat.juros:
        tot.append([Paragraph(R["juros"], p_sm_r), Paragraph(_brl(fat.juros), p_sm_r)])

    retido = retencoes_por_tributo(sessao, fat) if sessao is not None else {}
    estilo_tot = [("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                  ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                  ("RIGHTPADDING", (0, 0), (-1, -1), 0)]
    p_esq = ParagraphStyle("tesq", parent=p_sm_r, alignment=0)
    if retido:  # total de honorários, tributos retidos pelo cliente e o valor a pagar (líquido)
        tot.append([Paragraph(f"<b>{R['total_honorarios']}</b>", ParagraphStyle("thn", parent=p_esq, fontSize=10, textColor=DARK)),
                    Paragraph(_brl(fat.total), ParagraphStyle("thv", parent=p_sm_r, fontSize=10, textColor=DARK))])
        linha_trib = len(tot)
        if m.mostrar_tributos:
            tot.append([Paragraph(f"<b>{R['desc_tributos']}</b>", ParagraphStyle("tdt", parent=p_esq, textColor=DARK)), ""])
            for k, v in retido.items():
                tot.append([Paragraph(f"<b>{ROTULO_RETENCAO[k]}</b>", p_esq), Paragraph(_brl(v), p_sm_r)])
        else:
            tot.append([Paragraph(f"<b>{R['tributos_retidos']}</b>", p_esq), Paragraph(_brl(sum(retido.values(), Decimal(0))), p_sm_r)])
        estilo_tot += [("LINEABOVE", (0, linha_trib), (-1, linha_trib), 1.0, DARK), ("TOPPADDING", (0, linha_trib), (-1, linha_trib), 6)]
        tot.append([Paragraph(f"<b>{R['valor_a_pagar']}</b>", ParagraphStyle("tap", parent=p_esq, fontSize=10, textColor=DARK)),
                    Paragraph(_brl(fat.total - sum(retido.values(), Decimal(0))),
                              ParagraphStyle("tav", parent=p_total, fontSize=13, leading=16, textColor=COR))])
    else:
        tot.append([Paragraph(f"<b>{R['total_a_pagar']}</b>", ParagraphStyle("tap", parent=p_sm_r, textColor=DARK)),
                    Paragraph(_brl(fat.total), ParagraphStyle("tav", parent=p_total, fontSize=13, leading=16, textColor=COR))])
    tt = Table(tot, colWidths=[50 * mm, 34 * mm], hAlign="RIGHT")
    tt.setStyle(TableStyle([("LINEABOVE", (0, -1), (-1, -1), 1.0, DARK), *estilo_tot]))
    story += [tt, Spacer(1, 8 * mm)]
    if m.texto_final:
        story += [Paragraph(_texto_livre(m.texto_final, vars_), p_sm), Spacer(1, 6 * mm)]

    # ---- dados para pagamento + PIX
    if m.mostrar_pagamento:
        pag = [Paragraph(f"<b>{R['dados_pagamento']}</b>", p)]
        if fat.forma_pagamento:  # a do contrato (ou a mudada só nesta fatura): faturamento/contrato_cobranca.py
            from app.modules.faturamento.contrato_cobranca import FORMAS

            formas = FORMAS_EN if m.idioma == "en" else FORMAS
            pag.append(Paragraph(f"{R['forma_pagamento']}: <b>{formas.get(fat.forma_pagamento, fat.forma_pagamento)}</b>", p_sm))
        if m.instrucoes_pagamento:  # texto livre do modelo no lugar dos dados bancários automáticos
            pag.append(Paragraph(_texto_livre(m.instrucoes_pagamento, vars_), p_sm))
        else:
            if e.banco or e.conta:
                pag.append(Paragraph(" &nbsp;•&nbsp; ".join(x for x in [
                    f"{R['banco']}: {e.banco}" if e.banco else "", f"{R['agencia']}: {e.agencia}" if e.agencia else "",
                    f"{R['conta']}: {e.conta}" if e.conta else ""] if x), p_sm))
            pag.append(Paragraph(f"{R['favorecido']}: {e.razao_social} &nbsp;•&nbsp; CNPJ {formatar_documento(e.cnpj)}", p_sm))
            if e.chave_pix:
                pag.append(Paragraph(f"{R['chave_pix']}: <b>{e.chave_pix}</b>", p_sm))
            if cfg.fatura_instrucoes:
                pag += [Spacer(1, 2 * mm), Paragraph(cfg.fatura_instrucoes.replace("\n", "<br/>"), p_sm)]
        codigo_pix = pix_da_fatura(fat) if m.mostrar_pix else None
        qr_cell = ""
        if codigo_pix:
            qr_cell = [QrFlowable(codigo_pix, 30 * mm), Paragraph(R["pix_copia"], ParagraphStyle("qrc", parent=p_sm, alignment=1))]
            pag += [Spacer(1, 2 * mm), Paragraph(f"<font size=6>{codigo_pix}</font>", p_sm)]
        caixa = Table([[pag, qr_cell]], colWidths=[LARG - 38 * mm, 38 * mm])
        caixa.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 0.7, DARK), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                                   ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                                   ("LEFTPADDING", (0, 0), (-1, -1), 8), ("RIGHTPADDING", (0, 0), (-1, -1), 8)]))
        story.append(caixa)

    # ---- instruções do modelo (um bloco cada)
    if m.mostrar_instrucoes:
        for ins in m.instrucoes or []:
            if (ins.get("titulo") or "").strip() or (ins.get("texto") or "").strip():
                story.append(Spacer(1, 4 * mm))
                if (ins.get("titulo") or "").strip():
                    story.append(Paragraph(f"<b>{_texto_livre(ins['titulo'], vars_)}</b>", p))
                if (ins.get("texto") or "").strip():
                    story.append(Paragraph(_texto_livre(ins["texto"], vars_), p_sm))

    marca = ident.nome_exibicao if ident and ident.nome_exibicao else e.razao_social
    rodape = [x for x in modelos_nota.preencher(m.rodape, {**vars_, "marca": marca}).splitlines()][:6] if m.rodape else []
    rodape = rodape or [f"{marca} • MayaJus"]
    extra_rod = (len(rodape) - 1) * 3 * mm  # rodapé de várias linhas sobe a linha e a margem de baixo

    from reportlab.pdfgen import canvas as rl_canvas

    class ComTotalDePaginas(rl_canvas.Canvas):
        """Rodapé "Página X de Y": guarda as páginas e desenha o rodapé no fim, quando o total é conhecido."""

        def __init__(self, *a, **k):
            super().__init__(*a, **k)
            self._paginas = []

        def showPage(self):  # noqa: N802 — nome da API do reportlab
            self._paginas.append(dict(self.__dict__))
            self._startPage()

        def save(self):
            total = len(self._paginas)
            for estado in self._paginas:
                self.__dict__.update(estado)
                self.setStrokeColor(CINZA)
                self.setLineWidth(0.5)
                self.line(18 * mm, 14 * mm + extra_rod, A4[0] - 18 * mm, 14 * mm + extra_rod)
                self.setFont("Helvetica", 7)
                self.setFillColor(CINZA)
                for k, texto in enumerate(rodape):
                    self.drawString(18 * mm, 10 * mm + extra_rod - k * 3 * mm, texto)
                self.drawRightString(A4[0] - 18 * mm, 10 * mm, R["pagina"].format(n=self._pageNumber, t=total))
                super().showPage()
            super().save()

    buf = BytesIO()
    SimpleDocTemplate(buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm,
                      bottomMargin=20 * mm + extra_rod, title=f"{titulo_txt} {fat.codigo}").build(
        story, canvasmaker=ComTotalDePaginas)
    return buf.getvalue()


def _tabela_de_itens(fat: Fatura, m, R: dict, linhas_itens: list, extra: dict, LARG, d, estilos, DARK):  # noqa: N803
    """Tabela dos itens pelas colunas do modelo; com agrupamento, cabeçalho e subtotal (horas e/ou valor) por
    contrato, caso e profissional, e os itens de cada grupo por data. Sem agrupamento, a lista corrida de sempre."""
    from reportlab.lib import colors
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, Table, TableStyle
    from sqlalchemy.orm import object_session

    p_sm, p_sm_r, p_th, p_th_r = estilos
    colunas = [("data", R["data"], 22 * mm, False, m.col_data), ("integrante", R["integrante"], 34 * mm, False, m.col_integrante),
               ("categoria", R["categoria"], 42 * mm, False, m.col_categoria),
               ("hora", R["hora_prof"], 24 * mm, True, m.col_valor_hora), ("horas", R["horas"], 18 * mm, False, m.col_horas),
               ("valor", R["valor"], LARG - 140 * mm, True, m.col_valor)]
    vis = [c for c in colunas if c[4]]
    larguras = [c[2] for c in vis]
    sobra = sum(c[2] for c in colunas if not c[4])
    if vis and sobra:  # o espaço das colunas escondidas vai para a 1ª coluna de texto
        alvo = next((i for i, c in enumerate(vis) if c[0] in ("integrante", "categoria")), 0)
        larguras[alvo] += sobra
    if not vis:  # só a descrição
        larguras = [LARG]
    n_col = len(larguras)
    itens = [[Paragraph(c[1], p_th_r if c[3] else p_th) for c in vis] or [Paragraph(R["descricao"], p_th)]]
    estilo = [("LINEABOVE", (0, 0), (-1, 0), 1.0, DARK), ("LINEBELOW", (0, 0), (-1, 0), 1.0, DARK),
              ("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, -1), 3),
              ("BOTTOMPADDING", (0, 0), (-1, -1), 3), ("LEFTPADDING", (0, 0), (-1, -1), 0),
              ("RIGHTPADDING", (0, 0), (-1, -1), 0)]
    i_horas = next((i for i, c in enumerate(vis) if c[0] == "horas"), None)
    if i_horas is not None:
        estilo.append(("LEFTPADDING", (i_horas, 0), (i_horas, -1), 12))
    vazio = [""] * (n_col - 1)

    def linha_item(it):
        x = extra["itens"].get(it.id, {})
        valores = {
            "data": d(it.data or it.competencia) if (it.data or it.competencia) else "",
            "integrante": x.get("profissional") or it.profissional or "", "categoria": x.get("categoria") or "",
            "hora": _brl(it.valor_unitario) if it.valor_unitario and it.tipo == "hora" else "",
            "horas": _hhmm(x.get("minutos")) if x.get("minutos") else "", "valor": _brl(it.valor)}
        if vis:
            itens.append([Paragraph(valores[c[0]], p_sm_r if c[3] else p_sm) for c in vis])
        texto = (x.get("descricao") or it.descricao or "").replace("\n", "<br/>")
        if m.col_descricao or not vis:
            if vis:
                itens.append([Paragraph(texto, p_sm), *vazio])
            else:
                itens.append([Paragraph(texto, p_sm)])
        n = len(itens) - 1
        estilo.extend([("SPAN", (0, n), (-1, n)), ("LINEBELOW", (0, n), (-1, n), 0.5, colors.HexColor("#BBBBBB")),
                       ("BOTTOMPADDING", (0, n), (-1, n), 6)] if (m.col_descricao or not vis) else
                      [("LINEBELOW", (0, n), (-1, n), 0.5, colors.HexColor("#BBBBBB"))])

    # níveis de agrupamento (chave de ordem, rótulo) por item
    db = object_session(fat)
    niveis = []
    if m.agrupamento in ("contrato_caso", "contrato_caso_profissional"):
        from app.modules.faturamento.models import Contrato
        from app.modules.faturamento.service import usa_contrato

        if db is None or usa_contrato(db, fat.tenant_id):
            cache: dict = {}

            def contrato_de(it):
                cid = it.caso.contrato_id if it.caso else fat.contrato_id
                if cid not in cache:
                    c = db.get(Contrato, cid) if (db is not None and cid) else None
                    cache[cid] = ((c.numero, c.id), f"{R['contrato']} #{c.numero} — {c.nome}") if c else ((0, 0), R["sem_contrato"])
                return cache[cid]

            niveis.append(contrato_de)
        niveis.append(lambda it: ((it.caso.numero, it.caso.id), f"{R['caso']} #{it.caso.numero} — {it.caso.titulo}")
                      if it.caso else ((0, 0), R["sem_caso"]))
        if m.agrupamento == "contrato_caso_profissional" and fat.tipo != TipoFatura.despesas:
            def prof(it):
                nome = extra["itens"].get(it.id, {}).get("profissional") or it.profissional
                return ((0, nome.lower()), nome) if nome else ((1, ""), R["sem_profissional"])

            niveis.append(prof)

    def subtotal(lista, rot):
        partes = []
        minutos = sum(extra["itens"].get(i.id, {}).get("minutos") or 0 for i in lista)
        if m.col_horas and minutos:
            partes.append(_hhmm(minutos))
        if m.col_valor:
            partes.append(_brl(sum((i.valor for i in lista), Decimal(0))))
        if not partes:
            return
        itens.append([Paragraph(f"<b>{R['subtotal_de']} {rot}: {' &nbsp;•&nbsp; '.join(partes)}</b>", p_sm_r), *vazio])
        n = len(itens) - 1
        estilo.extend([("SPAN", (0, n), (-1, n)), ("BOTTOMPADDING", (0, n), (-1, n), 6)])

    def emitir(lista, nivel):
        if nivel == len(niveis):
            ordem = sorted(lista, key=lambda i: (i.data or i.competencia or date.min, i.id or 0)) if niveis else lista
            for it in ordem:
                linha_item(it)
            return
        grupos: dict = {}
        for it in lista:
            chave, rot = niveis[nivel](it)
            grupos.setdefault((chave, rot), []).append(it)
        for (_, rot), grupo in sorted(grupos.items(), key=lambda g: g[0][0]):
            recuo = nivel * 4 * mm
            itens.append([Paragraph(f"<b>{rot}</b>", _estilo_recuo(p_th, recuo)), *vazio])
            n = len(itens) - 1
            estilo.extend([("SPAN", (0, n), (-1, n)), ("TOPPADDING", (0, n), (-1, n), 6)])
            emitir(grupo, nivel + 1)
            subtotal(grupo, rot)

    emitir(linhas_itens, 0)
    t = Table(itens, colWidths=larguras, repeatRows=1)
    t.setStyle(TableStyle(estilo))
    return t


def _estilo_recuo(base, recuo):
    from reportlab.lib.styles import ParagraphStyle

    return ParagraphStyle(f"grp{int(recuo)}", parent=base, leftIndent=recuo)
