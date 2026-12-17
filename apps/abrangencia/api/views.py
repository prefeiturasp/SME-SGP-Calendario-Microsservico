"""Views HTTP da abrangência do usuário."""

from typing import cast

from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import serializers
from rest_framework.request import Request
from rest_framework.response import Response

from apps.abrangencia.serializers import (
    DreAbrangenciaSerializer,
    FiltroAnosLetivosSerializer,
    FiltroDresSerializer,
)
from apps.abrangencia.services import ServicoAbrangencia
from apps.core.api.schema import ERROS_DE_AUTENTICACAO_E_PERMISSAO
from apps.core.api.views import ViewAutenticada
from apps.core.authentication import UsuarioSGP
from apps.core.serializers import ErroSerializer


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
