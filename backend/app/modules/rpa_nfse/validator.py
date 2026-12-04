"""Pré-validação linha a linha, antes de qualquer transmissão (seção 7.1 da especificação)."""

from dataclasses import dataclass, field
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from app.core.documentos import cep_valido, cnpj_valido, cpf_valido, so_digitos
from app.modules.rpa_nfse.models import Emissora, ParametroFiscal, Rps, StatusRps

CAMPOS_LAYOUT2 = {
    "nbs": "Código NBS",
    "class_trib": "Classificação tributária (cClassTrib)",
    "ind_operacao": "Indicador da operação (cIndOp)",
}

UFS = set(
    "AC AL AP AM BA CE DF ES GO MA MT MS MG PA PB PR PE PI RJ RN RS RO RR SC SP SE TO".split()
)


def calcular_iss(valor: Decimal, deducoes: Decimal, aliquota: Decimal) -> Decimal:
    base = max(valor - deducoes, Decimal(0))
    return (base * aliquota).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def resolver_parametros(
    parametros: list[ParametroFiscal], cod_servico: str, tomador_id: int | None
) -> dict[str, str | None]:
    """Mescla padrão → regra por serviço → regra por tomador (a mais específica vence)."""
    ordem = {"padrao": 0, "servico": 1, "tomador": 2}
    aplicaveis = [
        p
        for p in parametros
        if p.ativo
        and (
            p.escopo == "padrao"
            or (p.escopo == "servico" and p.cod_servico == cod_servico)
            or (p.escopo == "tomador" and tomador_id and p.tomador_id == tomador_id)
        )
    ]
    aplicaveis.sort(key=lambda p: (ordem[p.escopo], p.prioridade))
    resultado: dict[str, str | None] = {}
    for p in aplicaveis:
        for campo in (
            "nbs",
            "cst_ibscbs",
            "class_trib",
            "ind_operacao",
            "finalidade",
            "ind_final",
            "tipo_operacao",
            "ind_destinatario",
            "tributacao_rps",
            "retencao_pis_cofins",
        ):
            v = getattr(p, campo)
            if v not in (None, ""):
                resultado[campo] = v
        for campo in ("aliquota_iss", *CAMPOS_RETENCAO):
            if getattr(p, campo) is not None:
                resultado[campo] = str(getattr(p, campo))
    return resultado


# Retenções federais da nota (percentual em fração), na ordem do tpRPS
CAMPOS_RETENCAO = ("ret_pis", "ret_cofins", "ret_inss", "ret_ir", "ret_csll")


def calcular_retencoes(valor: Decimal, params: dict, doc_tomador: str) -> dict[str, Decimal]:
    """Valores retidos (PIS, COFINS, INSS, IR, CSLL). Pessoa física não retém: só tomador com CNPJ."""
    if len(doc_tomador or "") != 14:
        return {c: Decimal(0) for c in CAMPOS_RETENCAO}
    return {
        c: (valor * Decimal(params.get(c) or 0)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        for c in CAMPOS_RETENCAO
    }


def retencao_do_rps(rps: Rps) -> Decimal:
    """Total de tributos federais que este RPS vai reter (o mesmo cálculo do XML)."""
    dados = rps.dados_json or {}
    doc = so_digitos((dados.get("tomador") or {}).get("cpf_cnpj"))
    return sum(calcular_retencoes(rps.valor, dados.get("layout2") or {}, doc).values(), Decimal(0))


@dataclass
class ContextoValidacao:
    emissora: Emissora
    parametros: list[ParametroFiscal]
    servicos_permitidos: set[str]
    # chave "serie:numero" -> (nfse_id, número da NFS-e) já emitida ou na fila (0, 0)
    ja_emitidos: dict[str, tuple[int, int]] = field(default_factory=dict)
    hoje: date = field(default_factory=date.today)


def _p(campo: str, nivel: str, mensagem: str) -> dict:
    return {"campo": campo, "nivel": nivel, "mensagem": mensagem}


def problemas_tomador(tom: dict) -> list[dict]:
    """A conferência do cliente (tomador) da nota. É a mesma para o RPS que vai ser emitido e para quem quer saber,
    antes, se o cadastro está pronto para a nota (service.pendencias_para_nota)."""
    problemas: list[dict] = []
    doc = so_digitos(tom.get("cpf_cnpj"))
    if not tom.get("nome"):
        problemas.append(_p("tomador.nome", "erro", "Nome do cliente em branco."))
    if tom.get("tipo") == "PF":
        if not cpf_valido(doc):
            problemas.append(_p("tomador.cpf_cnpj", "erro", "O CPF do cliente está incorreto."))
    elif tom.get("tipo") == "PJ":
        if not cnpj_valido(doc):
            problemas.append(_p("tomador.cpf_cnpj", "erro", "O CNPJ do cliente está incorreto."))
    else:
        problemas.append(_p("tomador.cpf_cnpj", "aviso", "Cliente sem CPF/CNPJ informado."))

    if tom.get("cep") and not cep_valido(tom.get("cep")):
        problemas.append(_p("tomador.cep", "erro", "CEP do cliente inválido."))
    elif not tom.get("cep"):
        problemas.append(_p("tomador.cep", "aviso", "Cliente sem CEP."))
    if tom.get("uf") and tom["uf"].upper() not in UFS:
        problemas.append(_p("tomador.uf", "erro", f"UF '{tom['uf']}' inválida."))
    if not tom.get("email"):
        problemas.append(_p("tomador.email", "aviso", "Cliente sem e-mail: a nota não poderá ser enviada a ele."))
    return problemas


def validar(rps: Rps, ctx: ContextoValidacao, duplicados_no_arquivo: set[str] | None = None) -> None:
    """Preenche rps.erros_json, rps.status, rps.iss e os campos do layout 2 em rps.dados_json."""
    if rps.status in (StatusRps.descartado, StatusRps.emitido):
        return
    problemas: list[dict[str, str]] = [
        _p("arquivo", "erro", m) for m in (rps.dados_json or {}).get("problemas_leitura", [])
    ]
    tom = dict((rps.dados_json or {}).get("tomador", {}))
    chave = f"{rps.serie}:{rps.numero}"

    # ---- Duplicidade / idempotência
    if chave in ctx.ja_emitidos:
        nfse_id, nfse_numero = ctx.ja_emitidos[chave]
        p = _p("numero", "erro", f"Este recibo já virou nota (NFS-e nº {nfse_numero}).")
        p.update({"acao": "Abrir a nota existente →", "nfse_id": nfse_id})
        problemas.append(p)
    if duplicados_no_arquivo and chave in duplicados_no_arquivo:
        problemas.append(_p("numero", "erro", "O mesmo RPS (série + número) aparece mais de uma vez no arquivo."))
    if not rps.serie:
        problemas.append(_p("serie", "erro", "Série do RPS em branco."))

    # ---- Datas
    if rps.data_emissao > ctx.hoje:
        problemas.append(_p("data_emissao", "erro", "A data de emissão está no futuro."))
    elif (ctx.hoje - rps.data_emissao).days > 180:
        problemas.append(_p("data_emissao", "aviso", "Competência com mais de 6 meses. Confira a data."))

    # ---- Valores
    if rps.valor <= 0:
        problemas.append(_p("valor", "erro", "O valor do serviço precisa ser maior que zero."))
    if rps.deducoes < 0:
        problemas.append(_p("deducoes", "erro", "Deduções não podem ser negativas."))
    if rps.deducoes > rps.valor:
        problemas.append(_p("deducoes", "erro", "As deduções são maiores que o valor do serviço."))

    nacional = getattr(ctx.emissora, "nacional", False)

    # ---- Serviço e alíquota
    cod = so_digitos(rps.cod_servico)
    if nacional:
        pass  # no Emissor Nacional o serviço é o código de tributação nacional da empresa emissora
    elif len(cod) != 5:
        problemas.append(_p("cod_servico", "erro", "Código de serviço deve ter 5 dígitos."))
    elif ctx.servicos_permitidos and cod not in ctx.servicos_permitidos:
        problemas.append(
            _p("cod_servico", "aviso", f"O código {cod} não está entre os serviços configurados para a emissora.")
        )

    params = resolver_parametros(ctx.parametros, cod, rps.tomador_id)
    # A alíquota da regra fiscal vence a padrão da emissora (o arquivo só manda quando traz uma própria).
    # Alíquota 0 na regra = sociedade de profissionais (ex.: 03380 advocacia): ISS fixo, sem destaque na nota.
    aliq_regra = Decimal(params["aliquota_iss"]) if params.get("aliquota_iss") is not None else None
    if aliq_regra is not None and rps.aliquota in (Decimal(0), ctx.emissora.aliquota_iss):
        rps.aliquota = aliq_regra
    if rps.aliquota == 0 and aliq_regra is None and ctx.emissora.aliquota_iss:
        rps.aliquota = ctx.emissora.aliquota_iss
    iss_fixo = rps.aliquota == 0 and aliq_regra == 0
    regime = getattr(getattr(ctx.emissora, "regime", None), "value", "")
    if nacional and regime in ("mei", "simples"):
        iss_fixo = True  # MEI e Simples recolhem o ISS na guia do Simples: a nota não informa alíquota
        rps.aliquota = Decimal(0)
    if not iss_fixo and not (Decimal("0.02") <= rps.aliquota <= Decimal("0.05")):
        problemas.append(_p("aliquota", "erro", "Alíquota de ISS fora da faixa legal (2% a 5%)."))
    elif not iss_fixo and ctx.emissora.aliquota_iss and rps.aliquota != ctx.emissora.aliquota_iss:
        problemas.append(
            _p(
                "aliquota",
                "aviso",
                f"Alíquota {rps.aliquota * 100:.2f}% diferente da padrão da emissora "
                f"({ctx.emissora.aliquota_iss * 100:.2f}%).",
            )
        )
    rps.iss = calcular_iss(rps.valor, rps.deducoes, rps.aliquota)

    # ---- Tomador
    problemas.extend(problemas_tomador(tom))
    if rps.tomador_novo:
        problemas.append(_p("tomador", "aviso", "Tomador novo: será cadastrado automaticamente."))
    if (rps.dados_json or {}).get("aviso_discriminacao"):  # texto cortado para caber os campos do cliente
        problemas.append(_p("discriminacao", "aviso", rps.dados_json["aviso_discriminacao"]))

    # ---- Layout 2 (IBS/CBS) da Prefeitura de SP; no Emissor Nacional o que falta é o código do serviço
    if nacional and len(so_digitos(getattr(ctx.emissora, "cod_trib_nacional", None))) != 6:
        problemas.append(_p("cod_servico", "erro",
                            "Falta o código de tributação nacional na empresa emissora (Cadastros › Empresas emissoras)."))
    for campo, rotulo in ({} if nacional else CAMPOS_LAYOUT2).items():
        if not params.get(campo):
            problemas.append(
                _p(campo, "erro", f"{rotulo} não definido. Configure em Configurações › Parâmetros Fiscais.")
            )

    dados = dict(rps.dados_json or {})
    if dados.get("sem_retencao"):  # fatura com a regra "sem retenção" (faturamento/retencao.py): nada retido
        params = {**params, **{c: "0" for c in CAMPOS_RETENCAO}}
        if params.get("retencao_pis_cofins"):
            params["retencao_pis_cofins"] = "0"  # PIS/COFINS/CSLL não retidos
    dados["layout2"] = params
    rps.dados_json = dados
    rps.erros_json = problemas
    if any(p["nivel"] == "erro" for p in problemas):
        rps.status = StatusRps.erro
    elif problemas:
        rps.status = StatusRps.aviso
    else:
        rps.status = StatusRps.ok
