"""Validações próprias do cadastro de eventos.

Funções puras, sem acesso a banco e sem HTTP. Verificam campos
obrigatórios, tamanho dos textos, descrição, feriado, bimestre, data final
e nível de cadastro. Datas, letivo, feriado e domingo são validados pelo
motor de dias letivos.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from apps.core.constants import (
    TIPOS_BIMESTRE_OBRIGATORIO,
    TIPOS_DESCRICAO_OBRIGATORIA,
    LocalOcorrencia,
    TipoData,
    TipoEvento,
)
from apps.eventos.constants import (
    TAMANHO_MAXIMO_DESCRICAO,
    TAMANHO_MAXIMO_NOME,
)
from apps.eventos.erros import MENSAGENS_ERRO_EVENTO, CodigoErroEvento


@dataclass(frozen=True)
class ViolacaoCampo:
    """Regra não atendida, com o campo do payload a que se refere."""

    codigo: str
    mensagem: str
    campo: str


class _Escopo(StrEnum):
    """Nível em que o evento está sendo cadastrado."""

    SME = "SME"
    DRE = "DRE"
    UE = "UE"


_ESCOPOS_POR_LOCAL = {
    LocalOcorrencia.UE: {_Escopo.UE},
    LocalOcorrencia.DRE: {_Escopo.DRE},
    LocalOcorrencia.SME: {_Escopo.SME},
    LocalOcorrencia.SME_UE: {_Escopo.SME, _Escopo.UE},
    LocalOcorrencia.TODOS: {_Escopo.SME, _Escopo.DRE, _Escopo.UE},
}


def _violacao(codigo: CodigoErroEvento, campo: str) -> ViolacaoCampo:
    """Monta a violação com a mensagem padrão do código.

    Args:
        codigo: Código do erro.
        campo: Campo do payload.

    Returns:
        Violação pronta para o erro de domínio.
    """
    return ViolacaoCampo(codigo.value, MENSAGENS_ERRO_EVENTO[codigo], campo)


def _vazio(valor: Any) -> bool:
    """Indica se o valor não foi informado.

    Args:
        valor: Valor do payload.

    Returns:
        Verdadeiro para valor nulo e para texto em branco.
    """
    return valor is None or (isinstance(valor, str) and not valor.strip())


def _campos_basicos(dados: Mapping[str, Any]) -> list[ViolacaoCampo]:
    """Confere obrigatoriedade e tamanho dos campos fixos.

    Args:
        dados: Payload do evento.

    Returns:
        Violações encontradas.
    """
    obrigatorios = (
        "nome",
        "tipo_calendario_id",
        "tipo_evento_id",
        "data_inicio",
    )
    violacoes = [
        _violacao(CodigoErroEvento.CAMPO_OBRIGATORIO, campo)
        for campo in obrigatorios
        if _vazio(dados.get(campo))
    ]
    limites = (
        ("nome", TAMANHO_MAXIMO_NOME),
        ("descricao", TAMANHO_MAXIMO_DESCRICAO),
    )
    violacoes.extend(
        _violacao(CodigoErroEvento.CAMPO_EXCEDE_TAMANHO, campo)
        for campo, limite in limites
        if len(dados.get(campo) or "") > limite
    )
    if _ue_sem_dre(dados):
        violacoes.append(_violacao(CodigoErroEvento.ESCOPO_INVALIDO, "dre_id"))
    return violacoes


def _ue_sem_dre(dados: Mapping[str, Any]) -> bool:
    """Indica se há UE sem DRE, combinação que o banco recusa.

    Args:
        dados: Payload do evento.

    Returns:
        Verdadeiro quando há UE e não há DRE.
    """
    return _vazio(dados.get("dre_id")) and not _vazio(dados.get("ue_id"))


def _escopo(dados: Mapping[str, Any]) -> _Escopo:
    """Descobre o nível do evento pelos códigos de DRE e UE.

    Args:
        dados: Payload do evento.

    Returns:
        UE quando há UE, DRE quando só há DRE, senão SME.
    """
    if not _vazio(dados.get("ue_id")):
        return _Escopo.UE
    if not _vazio(dados.get("dre_id")):
        return _Escopo.DRE
    return _Escopo.SME


def _nivel(
    dados: Mapping[str, Any], tipo: Mapping[str, Any]
) -> list[ViolacaoCampo]:
    """Confere o nível do evento contra o local de ocorrência do tipo.

    Args:
        dados: Payload do evento.
        tipo: Tipo de evento, com o local de ocorrência.

    Returns:
        Violações encontradas.
    """
    if _ue_sem_dre(dados):
        return []
    permitidos = _ESCOPOS_POR_LOCAL.get(tipo.get("local_ocorrencia"))
    if permitidos is None or _escopo(dados) in permitidos:
        return []
    return [
        _violacao(CodigoErroEvento.LOCAL_OCORRENCIA_INVALIDO, "tipo_evento_id")
    ]


def _regras_do_tipo(
    dados: Mapping[str, Any], tipo: Mapping[str, Any]
) -> list[ViolacaoCampo]:
    """Aplica as regras que dependem do tipo de evento.

    Args:
        dados: Payload do evento.
        tipo: Tipo de evento, com o código e a forma de informar a data.

    Returns:
        Violações encontradas.
    """
    codigo = tipo.get("codigo")
    violacoes = []
    if codigo in TIPOS_DESCRICAO_OBRIGATORIA and _vazio(
        dados.get("descricao")
    ):
        violacoes.append(
            _violacao(CodigoErroEvento.DESCRICAO_OBRIGATORIA, "descricao")
        )
    if codigo == TipoEvento.FERIADO and _vazio(dados.get("feriado_id")):
        violacoes.append(
            _violacao(CodigoErroEvento.FERIADO_OBRIGATORIO, "feriado_id")
        )
    if codigo in TIPOS_BIMESTRE_OBRIGATORIO and not dados.get("bimestre"):
        violacoes.append(
            _violacao(CodigoErroEvento.BIMESTRE_OBRIGATORIO, "bimestre")
        )
    if tipo.get("tipo_data") == TipoData.INICIO_FIM and _vazio(
        dados.get("data_fim")
    ):
        violacoes.append(
            _violacao(CodigoErroEvento.DATA_FIM_OBRIGATORIA, "data_fim")
        )
    return violacoes + _nivel(dados, tipo)


class ValidadorEvento:
    """Valida os dados de um evento pelas regras próprias do cadastro."""

    def validar(
        self, dados: Mapping[str, Any], tipo: Mapping[str, Any] | None = None
    ) -> list[ViolacaoCampo]:
        """Valida o evento pelas regras próprias do cadastro.

        Args:
            dados: Dados do evento recebidos na requisição.
            tipo: Tipo de evento. Sem ele, só são aplicadas as regras que
                não dependem do tipo.

        Returns:
            Violações encontradas; lista vazia quando o evento é válido.
        """
        violacoes = _campos_basicos(dados)
        if tipo is None:
            return violacoes
        return violacoes + _regras_do_tipo(dados, tipo)
