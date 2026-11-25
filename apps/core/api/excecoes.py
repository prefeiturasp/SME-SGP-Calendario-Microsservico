"""Tradução das exceções do projeto em respostas HTTP padronizadas."""

from dataclasses import asdict, is_dataclass
from datetime import date
from typing import Any

from django.core.exceptions import ObjectDoesNotExist
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import exception_handler

from apps.core.excecoes import ErroDominio

STATUS_PADRAO = 400
STATUS_POR_CODIGO = {
    "CALENDARIO_NAO_ENCONTRADO": 404,
    "VISAO_NAO_GERADA": 404,
    "EVENTO_NAO_ENCONTRADO": 404,
    "CONFIRMACAO_NECESSARIA": 602,
}


def _corpo(
    codigo: str, mensagem: str, erros: list[dict[str, Any]]
) -> dict[str, Any]:
    """Monta o corpo padrão de erro.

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
            if isinstance(valor, (list, tuple))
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
        _corpo(exc.codigo, exc.mensagem, erros), status=STATUS_PADRAO
    )
    # O Django só aceita 100-599 no construtor; o 602 é atribuído depois.
    resposta.status_code = STATUS_POR_CODIGO.get(exc.codigo, STATUS_PADRAO)
    return resposta


def _erro_validacao(exc: ValidationError) -> Response:
    """Monta a resposta de um erro de validação do DRF.

    Args:
        exc: Erro de validação de serializer.

    Returns:
        Resposta 400 com um item de erro por mensagem.
    """
    detalhe = exc.detail
    por_campo = detalhe if isinstance(detalhe, dict) else {None: detalhe}
    erros = []
    for campo, mensagens in por_campo.items():
        lista = mensagens if isinstance(mensagens, list) else [mensagens]
        erros.extend(
            {"campo": campo, "codigo": item.code, "mensagem": str(item)}
            for item in lista
        )
    return Response(
        _corpo("VALIDACAO", "Existem campos inválidos.", erros), status=400
    )


def tratar_excecao(
    exc: Exception, contexto: dict[str, Any]
) -> Response | None:
    """Traduz exceções em respostas com código e mensagem.

    Args:
        exc: Exceção levantada pela view.
        contexto: Contexto da view, como recebido do DRF.

    Returns:
        Resposta tratada; nada para exceção desconhecida, que o Django
        responde como erro 500.
    """
    if isinstance(exc, ErroDominio):
        return _erro_dominio(exc)
    if isinstance(exc, ObjectDoesNotExist):
        return Response(
            _corpo("NAO_ENCONTRADO", "Registro não encontrado.", []),
            status=404,
        )
    if isinstance(exc, ValidationError):
        return _erro_validacao(exc)
    return exception_handler(exc, contexto)
