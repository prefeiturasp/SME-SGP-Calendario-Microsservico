"""Views HTTP da abrangência do usuário."""

from typing import cast

from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import serializers
from rest_framework.request import Request
from rest_framework.response import Response

from apps.abrangencia.serializers import (
    DreAbrangenciaSerializer,
    FiltroAnosLetivosSerializer,
    FiltroCalendariosSerializer,
    FiltroDresSerializer,
    FiltroUesSerializer,
    UeConsultaAbrangenciaSerializer,
)
from apps.abrangencia.services import ServicoAbrangencia
from apps.calendario.serializers import TipoCalendarioItemSerializer
from apps.core.api.schema import ERROS_DE_AUTENTICACAO_E_PERMISSAO
from apps.core.api.views import ViewAutenticada
from apps.core.authentication import UsuarioSGP
from apps.core.constants import ModalidadePedagogica
from apps.core.serializers import ErroSerializer, RespostaPaginadaSerializer
from apps.core.usuario_requisicao import exigir_usuario


class AnosLetivosAbrangenciaView(ViewAutenticada):
    """Lista os anos letivos disponíveis na abrangência do perfil."""

    @extend_schema(
        tags=["Abrangência"],
        summary="Listar anos letivos por abrangência",
        description=(
            "Lista os anos letivos disponíveis para o perfil ativo do "
            "usuário no MS-Abrangência."
        ),
        parameters=[FiltroAnosLetivosSerializer],
        request=None,
        responses={
            **ERROS_DE_AUTENTICACAO_E_PERMISSAO,
            200: OpenApiResponse(
                response={
                    "type": "array",
                    "items": {"type": "integer"},
                },
                description="Anos letivos disponíveis para o perfil.",
            ),
            400: OpenApiResponse(
                response=ErroSerializer,
                description="Filtros da consulta inválidos.",
            ),
        },
        operation_id="abrangencia_anos_letivos_listar",
    )
    def get(self, request: Request) -> Response:
        """Valida os filtros e devolve os anos do perfil autenticado.

        Args:
            request: Requisição com filtros opcionais na query.

        Returns:
            Lista de anos letivos disponíveis para o perfil ativo.
        """
        filtro = FiltroAnosLetivosSerializer(data=request.query_params)
        filtro.is_valid(raise_exception=True)
        usuario = cast(UsuarioSGP, request.user)
        anos = ServicoAbrangencia().listar_anos_letivos(
            usuario.login,
            usuario.perfil,
            filtro.validated_data["considera_historico"],
            filtro.validated_data.get("ano_minimo"),
        )
        resposta = serializers.ListSerializer(
            child=serializers.IntegerField()
        ).to_representation(anos)
        return Response(resposta)


class DresAbrangenciaView(ViewAutenticada):
    """Lista as DREs disponíveis na abrangência do perfil."""

    @extend_schema(
        tags=["Abrangência"],
        summary="Listar DREs por abrangência",
        description=(
            "Lista as DREs disponíveis para o perfil ativo do usuário no "
            "MS-Abrangência."
        ),
        parameters=[FiltroDresSerializer],
        request=None,
        responses={
            **ERROS_DE_AUTENTICACAO_E_PERMISSAO,
            200: OpenApiResponse(
                response=DreAbrangenciaSerializer(many=True),
                description="DREs disponíveis para o perfil.",
            ),
            400: OpenApiResponse(
                response=ErroSerializer,
                description="Filtros da consulta inválidos.",
            ),
        },
        operation_id="abrangencia_dres_listar",
    )
    def get(self, request: Request) -> Response:
        """Valida os filtros e devolve as DREs do perfil autenticado.

        Args:
            request: Requisição com filtros opcionais na query.

        Returns:
            DREs disponíveis para o perfil ativo.
        """
        filtro = FiltroDresSerializer(data=request.query_params)
        filtro.is_valid(raise_exception=True)
        usuario = cast(UsuarioSGP, request.user)
        dados = filtro.validated_data
        dres = ServicoAbrangencia().listar_dres(
            usuario.login,
            usuario.perfil,
            dados["considera_historico"],
            dados.get("modalidade"),
            dados.get("periodo"),
            dados.get("ano_letivo"),
            dados.get("filtro"),
        )
        resposta = DreAbrangenciaSerializer(dres, many=True)
        return Response(resposta.data)


class UesAbrangenciaView(ViewAutenticada):
    """Lista as UEs de uma DRE disponíveis na abrangência do perfil."""

    @extend_schema(
        tags=["Abrangência"],
        summary="Listar UEs por DRE e abrangência",
        description=(
            "Lista as UEs da DRE informada disponíveis para o perfil ativo "
            "do usuário no MS-Abrangência."
        ),
        parameters=[FiltroUesSerializer],
        request=None,
        responses={
            **ERROS_DE_AUTENTICACAO_E_PERMISSAO,
            200: OpenApiResponse(
                response=UeConsultaAbrangenciaSerializer(many=True),
                description="UEs da DRE disponíveis para o perfil.",
            ),
            400: OpenApiResponse(
                response=ErroSerializer,
                description="Filtros da consulta inválidos.",
            ),
        },
        operation_id="abrangencia_ues_listar",
    )
    def get(self, request: Request, codigo_dre: str) -> Response:
        """Valida os filtros e devolve as UEs da DRE.

        Args:
            request: Requisição com filtros opcionais na query.
            codigo_dre: Código EOL da DRE consultada.

        Returns:
            UEs da DRE disponíveis para o perfil ativo.
        """
        filtro = FiltroUesSerializer(data=request.query_params)
        filtro.is_valid(raise_exception=True)
        usuario = cast(UsuarioSGP, request.user)
        dados = filtro.validated_data
        ues = ServicoAbrangencia().listar_ues(
            usuario.login,
            usuario.perfil,
            codigo_dre,
            dados["considera_historico"],
            dados.get("modalidade"),
            dados.get("periodo"),
            dados.get("ano_letivo"),
            dados.get("filtro"),
            dados.get("anos_turma"),
            dados["considera_novas_ues"],
            dados["filtrar_tipo_escola_por_ano_letivo"],
        )
        resposta = UeConsultaAbrangenciaSerializer(ues, many=True)
        return Response(resposta.data)


class CalendariosAbrangenciaView(ViewAutenticada):
    """Lista os calendários disponíveis na abrangência do perfil."""

    @extend_schema(
        tags=["Abrangência"],
        summary="Listar calendários por abrangência",
        description=(
            "Lista os calendários cujas modalidades estão disponíveis "
            "para o perfil ativo do usuário, considerando a abrangência "
            "atual e histórica."
        ),
        parameters=[FiltroCalendariosSerializer],
        request=None,
        responses={
            **ERROS_DE_AUTENTICACAO_E_PERMISSAO,
            200: OpenApiResponse(
                response=RespostaPaginadaSerializer,
                description="Calendários disponíveis para o perfil.",
            ),
            400: OpenApiResponse(
                response=ErroSerializer,
                description="Filtros da consulta inválidos.",
            ),
        },
        operation_id="abrangencia_calendarios_listar",
    )
    def get(self, request: Request) -> Response:
        """Valida os filtros e devolve os calendários do perfil.

        Args:
            request: Requisição com filtros e paginação na query.

        Returns:
            Página de calendários disponíveis para o perfil ativo.
        """
        filtro = FiltroCalendariosSerializer(data=request.query_params)
        filtro.is_valid(raise_exception=True)
        dados = filtro.validated_data
        modalidade = dados.get("modalidade")
        if modalidade is not None:
            modalidade = ModalidadePedagogica(modalidade)
        pagina_atual = dados["pagina_atual"]
        pagina = ServicoAbrangencia().listar_tipos_calendario(
            exigir_usuario(request),
            dados.get("ano_letivo"),
            pagina_atual - 1,
            dados["tamanho_pagina"],
            modalidade,
            dados.get("periodo"),
            dados.get("nome") or None,
        )
        itens = TipoCalendarioItemSerializer(pagina["itens"], many=True).data
        resposta = RespostaPaginadaSerializer(
            {**pagina, "itens": itens, "pagina_atual": pagina_atual}
        )
        return Response(resposta.data)
