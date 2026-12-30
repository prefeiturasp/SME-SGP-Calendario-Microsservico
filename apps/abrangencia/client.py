"""Cliente HTTP do MS-Abrangência."""

import logging
from http import HTTPStatus
from typing import Any, cast
from urllib.parse import quote
from uuid import UUID

from django.conf import settings

from apps.abrangencia.constants import (
    CODIGO_ABRANGENCIA_INDISPONIVEL,
    MENSAGEM_ABRANGENCIA_INDISPONIVEL,
)
from apps.core.cliente_http import ClienteServico, obter_cliente
from apps.core.excecoes import ErroDominio

logger = logging.getLogger(__name__)


class ClienteAbrangencia:
    """Consulta o MS-Abrangência."""

    def __init__(self, http: ClienteServico) -> None:
        """Guarda o cliente HTTP para o MS.

        Args:
            http: Cliente HTTP configurado para o MS-Abrangência.
        """
        self._http = http

    def buscar_nivel_acesso_vigente(self, login: str, perfil: UUID) -> object:
        """Retorna o nível de acesso vigente do perfil.

        Args:
            login: Login do usuário.
            perfil: Perfil ativo do usuário.

        Raises:
            httpx.HTTPStatusError: Quando o MS responde com erro HTTP.
        """
        login_codificado = quote(login, safe="")
        caminho = (
            f"usuarios/{login_codificado}/perfil/{perfil}/nivel-acesso-vigente"
        )
        return self._http.get(caminho).json()

    def buscar_anos_letivos(
        self,
        login: str,
        perfil: UUID,
        considera_historico: bool = False,
        ano_minimo: int | None = None,
    ) -> object | None:
        """Retorna os anos letivos disponíveis para o perfil.

        Args:
            login: Login do usuário, enviado sem alteração de conteúdo.
            perfil: Identificador do perfil ativo.
            considera_historico: Indica se vínculos históricos participam.
            ano_minimo: Menor ano letivo aceito, quando informado.

        Returns:
            Corpo JSON devolvido pelo MS, ou None para resposta 204.

        Raises:
            httpx.HTTPStatusError: Quando o MS responde com erro HTTP.
            ValueError: Quando a resposta não contém JSON válido.
        """
        return self._buscar_lista(
            self._caminho_filtro(
                login, perfil, considera_historico, "anos-letivos"
            ),
            self._parametros(anoMinimo=ano_minimo),
        )

    def buscar_modalidades(
        self,
        login: str,
        perfil: UUID,
        ano_letivo: int,
        considera_historico: bool = False,
        considera_novas_modalidades: bool = False,
    ) -> object | None:
        """Retorna as modalidades disponíveis para o perfil no ano.

        Args:
            login: Login do usuário, enviado sem alteração de conteúdo.
            perfil: Identificador do perfil ativo.
            ano_letivo: Ano usado para localizar as modalidades.
            considera_historico: Indica se vínculos históricos participam.
            considera_novas_modalidades: Inclui modalidades recém-criadas.

        Returns:
            Corpo JSON devolvido pelo MS, ou None para resposta 204.

        Raises:
            httpx.HTTPStatusError: Quando o MS responde com erro HTTP.
            ValueError: Quando a resposta não contém JSON válido.
        """
        return self._buscar_lista(
            self._caminho_filtro(
                login, perfil, considera_historico, "modalidades"
            ),
            self._parametros(
                anoLetivo=ano_letivo,
                consideraNovasModalidades=considera_novas_modalidades,
            ),
        )

    def buscar_dres(
        self,
        login: str,
        perfil: UUID,
        considera_historico: bool = False,
        modalidade: int | None = None,
        periodo: int | None = None,
        ano_letivo: int | None = None,
        filtro: str | None = None,
    ) -> object | None:
        """Retorna as DREs disponíveis para o perfil.

        Args:
            login: Login do usuário, enviado sem alteração de conteúdo.
            perfil: Identificador do perfil ativo.
            considera_historico: Indica se vínculos históricos participam.
            modalidade: Código opcional da modalidade de ensino.
            periodo: Código opcional do período escolar.
            ano_letivo: Ano letivo opcional da consulta.
            filtro: Trecho opcional do código ou nome da DRE.

        Returns:
            Corpo JSON devolvido pelo MS, ou None para resposta 204.

        Raises:
            httpx.HTTPStatusError: Quando o MS responde com erro HTTP.
            ValueError: Quando a resposta não contém JSON válido.
        """
        return self._buscar_lista(
            self._caminho_filtro(login, perfil, considera_historico, "dres"),
            self._parametros(
                modalidade=modalidade,
                periodo=periodo,
                anoLetivo=ano_letivo,
                filtro=filtro,
            ),
        )

    def buscar_ues(
        self,
        login: str,
        perfil: UUID,
        codigo_dre: str,
        considera_historico: bool = False,
        modalidade: int | None = None,
        periodo: int | None = None,
        ano_letivo: int | None = None,
        filtro: str | None = None,
        anos_turma: list[int] | None = None,
        considera_novas_ues: bool = False,
        filtrar_tipo_escola_por_ano_letivo: bool = False,
    ) -> object | None:
        """Retorna as UEs disponíveis para o perfil em uma DRE.

        Args:
            login: Login do usuário, enviado sem alteração de conteúdo.
            perfil: Identificador do perfil ativo.
            codigo_dre: Código EOL da DRE.
            considera_historico: Indica se vínculos históricos participam.
            modalidade: Código opcional da modalidade de ensino.
            periodo: Código opcional do período escolar.
            ano_letivo: Ano letivo opcional da consulta.
            filtro: Trecho opcional do código ou nome da UE.
            anos_turma: Anos de turma enviados como parâmetros repetidos.
            considera_novas_ues: Inclui unidades recém-criadas.
            filtrar_tipo_escola_por_ano_letivo: Restringe os tipos de escola
                aos configurados para o ano letivo.

        Returns:
            Corpo JSON devolvido pelo MS, ou None para resposta 204.

        Raises:
            httpx.HTTPStatusError: Quando o MS responde com erro HTTP.
            ValueError: Quando a resposta não contém JSON válido.
        """
        codigo_dre_codificado = quote(codigo_dre, safe="")
        return self._buscar_lista(
            self._caminho_filtro(
                login,
                perfil,
                considera_historico,
                f"dres/{codigo_dre_codificado}/ues",
            ),
            self._parametros(
                modalidade=modalidade,
                periodo=periodo,
                anoLetivo=ano_letivo,
                filtro=filtro,
                anosTurma=anos_turma,
                consideraNovasUEs=considera_novas_ues,
                filtrarTipoEscolaPorAnoLetivo=(
                    filtrar_tipo_escola_por_ano_letivo
                ),
            ),
        )

    def _buscar_lista(
        self, caminho: str, parametros: dict[str, Any]
    ) -> object | None:
        """Obtém uma coleção sem interpretar respostas sem conteúdo."""
        resposta = self._http.get(caminho, params=parametros)
        if resposta.status_code == HTTPStatus.NO_CONTENT:
            return None
        return cast(object, resposta.json())

    @staticmethod
    def _caminho_filtro(
        login: str,
        perfil: UUID,
        considera_historico: bool,
        sufixo: str,
    ) -> str:
        """Monta o caminho dos filtros com login e histórico codificados."""
        login_codificado = quote(login, safe="")
        historico = str(considera_historico).lower()
        return (
            f"usuarios/login/{login_codificado}/perfil/{perfil}/"
            f"{historico}/{sufixo}"
        )

    @staticmethod
    def _parametros(**parametros: Any) -> dict[str, Any]:
        """Remove valores ausentes e serializa booleanos para a API."""
        return {
            nome: str(valor).lower() if isinstance(valor, bool) else valor
            for nome, valor in parametros.items()
            if valor is not None
        }


def obter_cliente_abrangencia() -> ClienteAbrangencia:
    """Retorna o cliente do MS-Abrangência configurado para consulta.

    Raises:
        ErroDominio: Quando falta a URL ou a chave do MS na configuração.
    """
    config = settings.APIS_EXTERNAS["abrangencia"]
    if not config["URL"] or not config["API_KEY"]:
        logger.warning(
            "MS-Abrangência não configurado: ABRANGENCIA_API_URL ou "
            "ABRANGENCIA_API_KEY vazia."
        )
        raise ErroDominio(
            CODIGO_ABRANGENCIA_INDISPONIVEL, MENSAGEM_ABRANGENCIA_INDISPONIVEL
        )
    return ClienteAbrangencia(obter_cliente("abrangencia"))
