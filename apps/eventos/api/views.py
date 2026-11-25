"""Views HTTP do app eventos."""

from typing import Any

from drf_spectacular.utils import extend_schema
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.serializers import RespostaErroSerializer
from apps.core.usuario_requisicao import exigir_usuario
from apps.eventos.api.exemplos import (
    EXEMPLOS_ALTERACAO,
    EXEMPLOS_CADASTRO,
    EXEMPLOS_EXCLUSAO,
    HEADERS_USUARIO,
)
from apps.eventos.constants import MENSAGEM_EVENTOS_EXCLUIDOS
from apps.eventos.serializers import (
    EventoDetalheSerializer,
    EventoEntradaSerializer,
    EventoPaginadoSerializer,
    ExclusaoEventosSerializer,
    FiltroEventoSerializer,
    ResultadoSerializer,
)
from apps.eventos.services import ServicoEvento

TAGS = ["Eventos"]
ERROS_DE_ESCRITA = {400: RespostaErroSerializer}


class TiposDeEventoExcluirView(APIView):
    """Exclui um tipo de evento do calendário."""

    pass


class EventoListaView(APIView):
    """Lista, cadastra e exclui eventos."""

    corpo_em_delete = True
    erros_detalhados = True

    @extend_schema(
        tags=TAGS,
        summary="Lista eventos",
        description=(
            "Lista os eventos de um calendário, com filtros e paginação."
        ),
        operation_id="eventos_listar",
        parameters=[FiltroEventoSerializer],
        responses={200: EventoPaginadoSerializer, 400: RespostaErroSerializer},
    )
    def get(self, request: Request) -> Response:
        """Lista uma página de eventos.

        Args:
            request: Requisição HTTP com os filtros na query.

        Returns:
            Resposta 200 com a página de eventos.
        """
        filtro = FiltroEventoSerializer(data=request.query_params)
        filtro.is_valid(raise_exception=True)
        pagina = ServicoEvento().listar(filtro.validated_data)
        return Response(EventoPaginadoSerializer(pagina).data)

    @extend_schema(
        tags=TAGS,
        summary="Cadastra evento",
        description=(
            "Cadastra um evento depois de validá-lo. Quando a data precisa "
            "de confirmação, responde 602; repita o envio com a data "
            "confirmada. Com repetição, cria um evento para cada data e "
            "informa as datas recusadas; com calendários para copiar, "
            "informa o resultado de cada destino. O usuário vem nos "
            "headers da requisição."
        ),
        operation_id="eventos_criar",
        request=EventoEntradaSerializer,
        parameters=HEADERS_USUARIO,
        examples=EXEMPLOS_CADASTRO,
        responses={200: ResultadoSerializer(many=True), **ERROS_DE_ESCRITA},
    )
    def post(self, request: Request) -> Response:
        """Cadastra um evento.

        Args:
            request: Requisição HTTP com os dados do evento.

        Returns:
            Resposta 200 com o resultado da operação.
        """
        usuario = exigir_usuario(request)
        entrada = EventoEntradaSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        resultado = ServicoEvento().criar(entrada.validated_data, usuario)
        return Response(ResultadoSerializer(resultado, many=True).data)

    @extend_schema(
        tags=TAGS,
        summary="Exclui eventos",
        description=(
            "Exclui logicamente os eventos informados. Aceita um objeto "
            'com a lista de identificadores (``{"ids": [1, 2]}``) ou a '
            "própria lista. Não confere se outros eventos dependem dos "
            "excluídos."
        ),
        operation_id="eventos_excluir",
        request=ExclusaoEventosSerializer,
        parameters=HEADERS_USUARIO,
        examples=EXEMPLOS_EXCLUSAO,
        responses={
            200: ResultadoSerializer(many=True),
            400: RespostaErroSerializer,
            404: RespostaErroSerializer,
        },
    )
    def delete(self, request: Request) -> Response:
        """Exclui eventos em lote.

        Args:
            request: Requisição HTTP com os identificadores no corpo.

        Returns:
            Resposta 200 com o resultado da operação.
        """
        usuario = exigir_usuario(request)
        corpo: Any = request.data
        if isinstance(corpo, list):
            corpo = {"ids": corpo}
        entrada = ExclusaoEventosSerializer(data=corpo)
        entrada.is_valid(raise_exception=True)
        ServicoEvento().excluir(entrada.validated_data["ids"], usuario)
        resultado = [{"mensagem": MENSAGEM_EVENTOS_EXCLUIDOS, "sucesso": True}]
        return Response(ResultadoSerializer(resultado, many=True).data)


class EventoDetalheView(APIView):
    """Consulta e altera um evento."""

    erros_detalhados = True

    @extend_schema(
        tags=TAGS,
        summary="Consulta evento",
        operation_id="eventos_obter",
        responses={200: EventoDetalheSerializer, 404: RespostaErroSerializer},
    )
    def get(self, request: Request, evento_id: int) -> Response:
        """Consulta um evento.

        Args:
            request: Requisição HTTP.
            evento_id: Identificador do evento.

        Returns:
            Resposta 200 com os dados do evento.
        """
        evento = ServicoEvento().obter(evento_id)
        return Response(EventoDetalheSerializer(evento).data)

    @extend_schema(
        tags=TAGS,
        summary="Altera evento",
        description=(
            "Altera um evento depois de validá-lo, com as mesmas regras do "
            "cadastro; quando a data precisa de confirmação, responde 602 "
            "com o mesmo formato de erro. Recusa evento em aprovação ou de "
            "tipo somente leitura. Com a série completa, repassa a "
            "alteração aos eventos seguintes. O usuário vem nos headers da "
            "requisição."
        ),
        operation_id="eventos_alterar",
        request=EventoEntradaSerializer,
        parameters=HEADERS_USUARIO,
        examples=EXEMPLOS_ALTERACAO,
        responses={
            200: ResultadoSerializer(many=True),
            404: RespostaErroSerializer,
            **ERROS_DE_ESCRITA,
        },
    )
    def put(self, request: Request, evento_id: int) -> Response:
        """Altera um evento.

        Args:
            request: Requisição HTTP com os novos dados.
            evento_id: Identificador do evento.

        Returns:
            Resposta 200 com o resultado da operação.
        """
        usuario = exigir_usuario(request)
        entrada = EventoEntradaSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        resultado = ServicoEvento().alterar(
            evento_id, entrada.validated_data, usuario
        )
        return Response(ResultadoSerializer(resultado, many=True).data)
