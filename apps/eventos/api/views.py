"""Views HTTP do app eventos."""

from drf_spectacular.utils import (
    OpenApiParameter,
    extend_schema,
)
from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.responses_erros import erro
from apps.eventos.serializers import (
    TipoCalendarioCriarSerializer,
    TipoCalendarioExcluirSerializer,
    TipoCalendarioFiltroSerializer,
    TipoCalendarioItemListaSerializer,
    TipoCalendarioListaSerializer,
)
from apps.eventos.services import ServicoTipoEvento

_TAG_TIPOS_EVENTO = ["Tipos de Evento"]


class TiposDeEventoView(APIView):
    """View para CRUD de tipos de evento."""

    def __init__(self) -> None:
        """Configura o serviço de tipos de evento."""
        super().__init__()
        self.servico = ServicoTipoEvento()

    @extend_schema(
        tags=_TAG_TIPOS_EVENTO,
        summary="Busca um tipo de evento por código UUID",
        parameters=[
            OpenApiParameter("codigo_uuid", int, OpenApiParameter.PATH),
        ],
        responses={200: TipoCalendarioItemListaSerializer()},
    )
    def get(self, _request: Request, codigo_uuid: str) -> Response:
        """Busca um tipo de evento por código UUID.

        Args:
            codigo_uuid: Código UUID do tipo de evento a ser buscado.

        Returns:
            Tipo de evento encontrado pelo código UUID.
        """
        dados = self.servico.obter_por_codigo_uuid(codigo_uuid=codigo_uuid)

        if dados is None:
            return erro(
                mensagem=(
                    "Não foi encontrado nenhum tipo de evento com o "
                    "código UUID informado."
                ),
                http_status=status.HTTP_404_NOT_FOUND,
            )

        return Response(TipoCalendarioListaSerializer(dados).data)

    @extend_schema(
        tags=_TAG_TIPOS_EVENTO,
        summary="Criar tipo de evento",
        description="Cria um novo tipo de evento.",
        request=TipoCalendarioCriarSerializer,
        responses={201: TipoCalendarioItemListaSerializer()},
    )
    def post(
        self,
        request: Request,
    ) -> Response:
        """Cria um novo tipo de evento.

        Args:
            request: Requisição com os dados cadastrais no corpo.
        """
        serializer = TipoCalendarioCriarSerializer(data=request.data)
        if not serializer.is_valid():
            return erro(
                "Os dados para criação de um tipo de evento são inválidos."
            )

        dados = self.servico.inserir(dados=serializer.validated_data)

        return Response(
            TipoCalendarioItemListaSerializer(dados).data,
            status=201,
        )

    @extend_schema(
        tags=_TAG_TIPOS_EVENTO,
        summary="Atualizar tipo de evento",
        request=TipoCalendarioCriarSerializer,
        responses={200: TipoCalendarioItemListaSerializer()},
    )
    def put(
        self,
        request: Request,
        codigo_uuid: str,
    ) -> Response:
        """Atualiza um tipo de evento existente.

        Args:
            request: Requisição com os dados cadastrais no corpo.
            codigo_uuid: Código UUID do tipo de evento a ser atualizado.
        """
        serializer = TipoCalendarioCriarSerializer(data=request.data)
        if not serializer.is_valid():
            return erro(
                "Os dados para atualização de um tipo de evento são inválidos."
            )

        dados = self.servico.atualizar(
            dados=serializer.validated_data, codigo_uuid=codigo_uuid
        )

        return Response(
            TipoCalendarioItemListaSerializer(dados).data,
            status=200,
        )


class TiposDeEventoListaView(APIView):
    """Listagem de tipos de evento."""

    def _formata_filtros(
        self, dados_serializados: dict[str, object]
    ) -> dict[str, object]:
        """Formata os filtros de listagem de tipos de evento.

        Args:
            dados_serializados: Dados serializados com os filtros.

        Returns:
            Tupla com o dicionário de filtros formatados.
        """
        filtros: dict[str, object] = {}
        if dados_serializados.get("descricao") is not None:
            filtros["descricao__icontains"] = dados_serializados.get(
                "descricao"
            )

        if dados_serializados.get("letivo") is not None:
            filtros["letivo"] = dados_serializados.get("letivo")

        if dados_serializados.get("local_ocorrencia") is not None:
            filtros["local_ocorrencia"] = dados_serializados.get(
                "local_ocorrencia"
            )

        return filtros

    @extend_schema(
        tags=_TAG_TIPOS_EVENTO,
        summary="Listagem de tipos de evento",
        parameters=[
            OpenApiParameter("tamanho_pagina", int, OpenApiParameter.QUERY),
            OpenApiParameter("pagina_atual", int, OpenApiParameter.QUERY),
            OpenApiParameter("descricao", str, OpenApiParameter.QUERY),
            OpenApiParameter("letivo", int, OpenApiParameter.QUERY),
            OpenApiParameter("local_ocorrencia", int, OpenApiParameter.QUERY),
        ],
        responses={200: TipoCalendarioListaSerializer()},
    )
    def get(self, request: Request) -> Response:
        """Lista tipos de evento, com paginação e filtros.

        Args:
            request: Requisição com os filtros de `descricao`, `letivo`,
                `local_ocorrencia`, além de `tamanho_pagina` e `pagina_atual`
                para paginação.

        Returns:
            Tipos de eventos com filtros aplicados, paginados.
        """
        serializer = TipoCalendarioFiltroSerializer(data=request.query_params)
        if not serializer.is_valid():
            return erro(
                "Os filtros de listagem de tipos de evento são inválidos."
            )

        filtros_listagem = self._formata_filtros(serializer.validated_data)

        dados = ServicoTipoEvento().listar(
            pagina_atual=serializer.validated_data.get("pagina_atual"),
            tamanho_pagina=serializer.validated_data.get("tamanho_pagina"),
            filtros=filtros_listagem,
        )

        return Response(TipoCalendarioListaSerializer(dados).data)


class TiposDeEventoExcluirView(APIView):
    """Excluição lógica de tipos de evento."""

    @extend_schema(
        tags=_TAG_TIPOS_EVENTO,
        summary="Exclue tipo(s) de evento por código(s) UUID",
        request=TipoCalendarioExcluirSerializer,
        responses={200: TipoCalendarioListaSerializer()},
    )
    def delete(self, request: Request) -> Response:
        """Exclui tipo(s) de evento por código(s) UUID.

        Args:
            request: Requisição com os códigos dos tipos de evento a serem
                excluídos enviados no corpo.
        """
        serializer = TipoCalendarioExcluirSerializer(data=request.data)
        if not serializer.is_valid():
            return erro(
                "Os filtros de listagem de tipos de evento são inválidos."
            )

        dados = ServicoTipoEvento().excluir_por_codigos_uuid(
            codigos_uuid=serializer.validated_data.get("codigos_uuid")
        )

        return Response(TipoCalendarioListaSerializer(dados).data)
