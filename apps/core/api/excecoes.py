"""Tratamento padronizado das exceções da API."""

from collections.abc import Mapping
from dataclasses import asdict, is_dataclass
from datetime import date
from http import HTTPStatus
from typing import Any, cast

from django.core.exceptions import ObjectDoesNotExist
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import exception_handler

from apps.core.excecoes import ErroDominio, NegocioError

STATUS_PADRAO = 400
STATUS_POR_CODIGO = {
    "CALENDARIO_NAO_ENCONTRADO": 404,
    "VISAO_NAO_GERADA": 404,
    "EVENTO_NAO_ENCONTRADO": 404,
    "TIPO_EVENTO_NAO_ENCONTRADO": 404,
    "FERIADO_NAO_ENCONTRADO": 404,
    "PERMISSION_DENIED": 403,
    "ABRANGENCIA_INDISPONIVEL": 503,
    "INSTITUCIONAL_INDISPONIVEL": 503,
    "REABERTURA_NAO_ENCONTRADA": 404,
    "DRE_NAO_ENCONTRADA": 404,
    "UE_NAO_ENCONTRADA": 404,
    "CONFIRMACAO_NECESSARIA": 602,
}


def montar_corpo_erro(
    codigo: str,
    mensagens: str | list[str],
) -> dict[str, object]:
    """Monta o corpo das respostas de erro da API.

    Args:
        codigo: Código do erro, em maiúsculas.
        mensagens: Uma mensagem ou a lista de mensagens do erro.

    Returns:
        Dicionário com ``codigo`` e a lista ``mensagens``.
    """
    if isinstance(mensagens, str):
        mensagens = [mensagens]
    return {"codigo": codigo, "mensagens": list(mensagens)}


def _achatar_mensagens(detalhe: object) -> list[str]:
    """Converte o ``detail`` do DRF numa lista de mensagens.

    Args:
        detalhe: Texto, lista ou dicionário de erros do DRF.

    Returns:
        Mensagens na ordem em que aparecem.
    """
    if isinstance(detalhe, Mapping):
        detalhe = list(detalhe.values())
    if isinstance(detalhe, list):
        return [
            mensagem
            for item in detalhe
            for mensagem in _achatar_mensagens(item)
        ]
    return [str(detalhe)]


def montar_corpo_erro_detalhado(
    codigo: str, mensagem: str, erros: list[dict[str, Any]]
) -> dict[str, Any]:
    """Monta o corpo de erro com detalhamento por campo.

    Args:
        codigo: Código do erro.
        mensagem: Texto do erro.
        erros: Erros detalhados.

    Returns:
        Corpo com código, mensagem e lista de erros.
    """
    return {"codigo": codigo, "mensagem": mensagem, "erros": erros}


def _detalhe(detalhe: object) -> dict[str, Any]:
    """Converte um detalhe do erro de domínio em dicionário serializável.

    Args:
        detalhe: Violação (dataclass) ou qualquer outro objeto.

    Returns:
        Dados do detalhe, com datas em formato ISO.
    """
    if not is_dataclass(detalhe) or isinstance(detalhe, type):
        return {"codigo": "DETALHE", "mensagem": str(detalhe)}
    dados = asdict(detalhe)
    return {
        chave: (
            [dia.isoformat() for dia in valor if isinstance(dia, date)]
            if isinstance(valor, list | tuple)
            else valor
        )
        for chave, valor in dados.items()
    }


def _erro_dominio(exc: ErroDominio) -> Response:
    """Monta a resposta de um erro de domínio.

    Args:
        exc: Erro de domínio levantado pelo serviço.

    Returns:
        Resposta com o status do código do erro.
    """
    erros = [_detalhe(detalhe) for detalhe in exc.detalhes]
    resposta = Response(
        montar_corpo_erro_detalhado(exc.codigo, exc.mensagem, erros),
        status=STATUS_PADRAO,
    )
    # O Django só aceita 100-599 no construtor; o 602 é atribuído depois.
    resposta.status_code = STATUS_POR_CODIGO.get(exc.codigo, STATUS_PADRAO)
    return resposta


def _erro_validacao(exc: ValidationError) -> Response:
    """Monta a resposta detalhada de um erro de validação do DRF.

    Args:
        exc: Erro de validação de serializer.

    Returns:
        Resposta 400 com um item de erro por mensagem.
    """
    detalhe = exc.detail
    por_campo: Mapping[object, object]
    if isinstance(detalhe, Mapping):
        por_campo = cast(Mapping[object, object], detalhe)
    else:
        por_campo = {None: detalhe}
    erros: list[dict[str, object]] = []
    for campo_bruto, mensagens in por_campo.items():
        campo = str(campo_bruto) if campo_bruto is not None else None
        lista = mensagens if isinstance(mensagens, list) else [mensagens]
        for item in lista:
            erros.append(
                {
                    "campo": campo,
                    "codigo": str(getattr(item, "code", "invalid")),
                    "mensagem": str(item),
                }
            )
    return Response(
        montar_corpo_erro_detalhado(
            "VALIDACAO", "Existem campos inválidos.", erros
        ),
        status=400,
    )


def _erros_detalhados(context: dict[str, Any]) -> bool:
    """Indica se a view pede o corpo de erro detalhado por campo.

    Args:
        context: Contexto da view, repassado pelo DRF.

    Returns:
        Verdadeiro quando a view define ``erros_detalhados``.
    """
    return bool(getattr(context.get("view"), "erros_detalhados", False))


def tratar_excecao(
    exc: Exception,
    context: dict[str, Any],
) -> Response | None:
    """Converte as exceções da API no corpo de erro padronizado.

    Por padrão o corpo é ``{codigo, mensagens}``. Erros de domínio
    (``ErroDominio``) saem como ``{codigo, mensagem, erros}``, e as views
    com ``erros_detalhados = True`` também recebem esse formato nos erros
    de validação e de registro inexistente.

    Args:
        exc: Exceção lançada durante a requisição.
        context: Contexto da view, repassado pelo DRF.

    Returns:
        Resposta com o corpo padronizado, ou None para erros não
        tratados.
    """
    if isinstance(exc, NegocioError):
        corpo = montar_corpo_erro(exc.codigo, exc.mensagem)
        if exc.detalhes:
            corpo["detalhes"] = exc.detalhes
        return Response(
            corpo,
            status=exc.status_code,
        )
    if isinstance(exc, ErroDominio):
        return _erro_dominio(exc)
    if _erros_detalhados(context):
        if isinstance(exc, ObjectDoesNotExist):
            return Response(
                montar_corpo_erro_detalhado(
                    "NAO_ENCONTRADO", "Registro não encontrado.", []
                ),
                status=404,
            )
        if isinstance(exc, ValidationError):
            return _erro_validacao(exc)

    resposta = exception_handler(exc, context)
    if resposta is None:
        return None

    codigo_padrao = HTTPStatus(resposta.status_code).name
    codigo = str(getattr(exc, "default_code", codigo_padrao)).upper()
    resposta.data = montar_corpo_erro(
        codigo, _achatar_mensagens(resposta.data)
    )
    return resposta
