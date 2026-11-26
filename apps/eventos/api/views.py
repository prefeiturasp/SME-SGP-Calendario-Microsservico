"""Views HTTP do app eventos."""

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any
from uuid import UUID

from drf_spectacular.openapi import AutoSchema
from drf_spectacular.utils import (
    OpenApiExample,
    OpenApiParameter,
    OpenApiResponse,
    OpenApiTypes,
    extend_schema,
)
from rest_framework import status
from rest_framework.parsers import JSONParser
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.api.excecoes import montar_corpo_erro
from apps.core.excecoes import NegocioError
from apps.core.serializers import ErroSerializer
from apps.eventos.erros import (
    CODIGO_PAGINACAO_INVALIDA,
    CODIGO_TIPO_EVENTO_CAMPO_OBRIGATORIO,
    CODIGO_TIPO_EVENTO_DESCRICAO_DUPLICADA,
    CODIGO_TIPO_EVENTO_EXCLUSAO_BLOQUEADA_POR_EVENTOS,
    CODIGO_TIPO_EVENTO_INVALIDO,
    CODIGO_TIPO_EVENTO_NAO_ENCONTRADO,
    CODIGO_TIPO_EVENTO_PARAMETROS_INVALIDOS,
    MENSAGEM_CAMPO_OBRIGATORIO,
    MENSAGEM_TIPO_EVENTO_DESCRICAO_DUPLICADA,
    MENSAGEM_TIPO_EVENTO_EXCLUSAO_BLOQUEADA_POR_EVENTOS,
    MENSAGEM_TIPO_EVENTO_NAO_ENCONTRADO,
)
from apps.eventos.exceptions import TipoEventoError
from apps.eventos.serializers import (
    TipoEventoCadastroSerializer,
    TipoEventoExcluirSerializer,
    TipoEventoFiltroSerializer,
    TipoEventoItemListaSerializer,
    TipoEventoListaSerializer,
)
from apps.eventos.services import ServicoTipoEvento

_TAG_TIPOS_EVENTO = ["Tipos de Evento"]


_STATUS_POR_CODIGO = {
    CODIGO_TIPO_EVENTO_NAO_ENCONTRADO: status.HTTP_404_NOT_FOUND,
    CODIGO_TIPO_EVENTO_DESCRICAO_DUPLICADA: status.HTTP_409_CONFLICT,
    CODIGO_TIPO_EVENTO_EXCLUSAO_BLOQUEADA_POR_EVENTOS: (
        status.HTTP_409_CONFLICT
    ),
}

_PARAMETRO_CODIGO_UUID = OpenApiParameter(
    name="codigo_uuid",
    type=OpenApiTypes.UUID,
    location=OpenApiParameter.PATH,
    description="Código UUID do tipo de evento.",
)

_EXEMPLO_CADASTRO_INVALIDO = OpenApiExample(
    "Dados inválidos",
    value=montar_corpo_erro(
        CODIGO_TIPO_EVENTO_INVALIDO,
        [
            "O campo Descrição do evento é obrigatório",
        ],
    ),
    response_only=True,
)

_EXEMPLO_DESCRICAO_OBRIGATORIA = OpenApiExample(
    "Descrição obrigatória",
    value=montar_corpo_erro(
        CODIGO_TIPO_EVENTO_CAMPO_OBRIGATORIO,
        MENSAGEM_CAMPO_OBRIGATORIO.format(campo="Descrição"),
    ),
    response_only=True,
)

_EXEMPLO_JA_EXISTE = OpenApiExample(
    "Tipo de evento já existe",
    value=montar_corpo_erro(
        CODIGO_TIPO_EVENTO_DESCRICAO_DUPLICADA,
        MENSAGEM_TIPO_EVENTO_DESCRICAO_DUPLICADA,
    ),
    response_only=True,
)

_CODIGO_TIPO = "e7412d9c-e17d-481a-9726-c1a531f42a3f"

_EXEMPLO_ITEM = {
    "id": 1,
    "codigo_uuid": _CODIGO_TIPO,
    "descricao": "Provão São Paulo",
    "letivo": 1,
    "local_ocorrencia": 1,
    "tipo_data": 1,
    "concomitancia": True,
    "dependencia": False,
    "ativo": True,
}

_EXEMPLO_DETALHE = OpenApiExample(
    "Tipo de evento",
    value={
        **_EXEMPLO_ITEM,
        "possui_eventos": True,
        "criado_em": "2026-01-05T08:00:00-03:00",
        "criado_por": "Sistema",
        "criado_rf": "0",
        "alterado_em": None,
        "alterado_por": None,
        "alterado_rf": None,
    },
    response_only=True,
)

_EXEMPLO_NAO_ENCONTRADO = OpenApiExample(
    "Tipo de evento não encontrado",
    value=montar_corpo_erro(
        CODIGO_TIPO_EVENTO_NAO_ENCONTRADO, MENSAGEM_TIPO_EVENTO_NAO_ENCONTRADO
    ),
    response_only=True,
)

_EXEMPLO_LISTAGEM = OpenApiExample(
    "Página de tipos de evento",
    value={
        "itens": [_EXEMPLO_ITEM],
        "total_itens": 1,
        "pagina_atual": 1,
        "tamanho_pagina": 1,
    },
    response_only=True,
)

_EXEMPLO_PAGINACAO_INVALIDA = OpenApiExample(
    "Paginação inválida",
    value=montar_corpo_erro(
        CODIGO_PAGINACAO_INVALIDA,
        "pagina_atual: Certifque-se de que este valor seja maior ou "
        "igual a 1.",
    ),
    response_only=True,
)

_EXEMPLO_ALTERADO = OpenApiExample(
    "Tipo de evento alterado",
    value={
        **_EXEMPLO_ITEM,
        "descricao": "Provão São Paulo 2026",
        "ativo": True,
        "possui_eventos": False,
        "criado_em": "2026-01-05T08:00:00-03:00",
        "criado_por": "Sistema",
        "criado_rf": "0",
        "alterado_em": "2026-11-23T10:00:00-03:00",
        "alterado_por": "Sistema",
        "alterado_rf": "0",
    },
    response_only=True,
)

_EXEMPLO_POSSUI_EVENTOS = OpenApiExample(
    "Tipo de evento possui eventos",
    value=montar_corpo_erro(
        CODIGO_TIPO_EVENTO_EXCLUSAO_BLOQUEADA_POR_EVENTOS,
        MENSAGEM_TIPO_EVENTO_EXCLUSAO_BLOQUEADA_POR_EVENTOS,
    ),
    response_only=True,
)

_EXEMPLO_PARAMETROS_INVALIDOS = OpenApiExample(
    "Códigos UUID inválidos",
    value=montar_corpo_erro(
        CODIGO_TIPO_EVENTO_PARAMETROS_INVALIDOS,
        ["Os códigos UUID dos tipos de evento são inválidos."],
    ),
    response_only=True,
)


@contextmanager
def _traduzir_erro_do_servico() -> Iterator[None]:
    """Converte o erro do service no erro de negócio da API.

    Yields:
        Nada; o bloco ``with`` executa a chamada ao service.

    Raises:
        NegocioError: Quando o service lança ``TipoEventoError``,
            com o status HTTP correspondente ao código do erro.
    """
    try:
        yield
    except TipoEventoError as erro:
        raise NegocioError(
            erro.mensagem,
            erro.codigo,
            _STATUS_POR_CODIGO.get(erro.codigo, status.HTTP_400_BAD_REQUEST),
        ) from erro


def _todas_as_mensagens(erros: dict[str, list[str]]) -> list[str]:
    """Junta as mensagens de validação de todos os campos.

    Args:
        erros: Erros do serializer, agrupados por campo.

    Returns:
        Mensagens na ordem dos campos do serializer.
    """
    return [
        str(mensagem) for mensagens in erros.values() for mensagem in mensagens
    ]


def _primeira_mensagem(erros: dict[str, list[str]]) -> str:
    """Obtém a primeira mensagem de validação, com o nome do campo.

    Args:
        erros: Erros do serializer, agrupados por campo.

    Returns:
        Mensagem no formato ``campo: mensagem``.
    """
    campo, mensagens = next(iter(erros.items()))
    return f"{campo}: {mensagens[0]}"


class TiposDeEventoView(APIView):
    """Lista e cadastra tipos de evento.

    Aberta, sem autenticação, até a integração do Bearer token.
    """

    authentication_classes = []
    permission_classes = [AllowAny]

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
        summary="Listar tipos de evento",
        description=(
            "Lista tipos de evento, com paginação e filtros de descrição, "
            "letivo e local de ocorrência. A paǵina começa em 1."
        ),
        parameters=[TipoEventoFiltroSerializer],
        responses={
            200: OpenApiResponse(
                response=TipoEventoListaSerializer,
                description="Página de tipos de evento.",
                examples=[_EXEMPLO_LISTAGEM],
            ),
            400: OpenApiResponse(
                response=ErroSerializer,
                description="Parâmetros de paginação inválidos.",
                examples=[_EXEMPLO_PAGINACAO_INVALIDA],
            ),
        },
        operation_id="tipo_evento_listar",
        auth=[],
    )
    def get(self, request: Request) -> Response:
        """Valida dados de paginação e filtros e devolve a página pedida.

        Args:
            request: Requisição com os filtros de `descricao`, `letivo`,
                `local_ocorrencia`, além de `tamanho_pagina` e `pagina_atual`
                para paginação.

        Returns:
            Tipos de eventos com filtros aplicados, paginados.
        """
        serializer = TipoEventoFiltroSerializer(data=request.query_params)
        if not serializer.is_valid():
            raise NegocioError(
                _primeira_mensagem(serializer.errors),
                CODIGO_TIPO_EVENTO_PARAMETROS_INVALIDOS,
            )

        filtros_listagem = self._formata_filtros(serializer.validated_data)
        numero_pagina = serializer.validated_data.get("pagina_atual")
        numero_registros = serializer.validated_data.get("tamanho_pagina")

        dados = ServicoTipoEvento().listar(
            pagina_atual=numero_pagina - 1,
            tamanho_pagina=numero_registros,
            filtros=filtros_listagem,
        )

        itens = TipoEventoItemListaSerializer(dados["itens"], many=True).data
        resposta = TipoEventoListaSerializer(
            {**dados, "itens": itens, "pagina_atual": numero_pagina}
        )

        return Response(resposta.data)

    @extend_schema(
        tags=_TAG_TIPOS_EVENTO,
        summary="Cadastrar tipo de evento",
        description=(
            "Cadastra um novo tipo de evento, com descrição, letivo e "
            "local de ocorrência. O campo descrição é obrigatório, e não pode "
            "haver outro tipo de evento não excluído com a mesma descrição."
        ),
        request=TipoEventoCadastroSerializer,
        responses={
            201: TipoEventoItemListaSerializer(),
            400: OpenApiResponse(
                response=ErroSerializer,
                description=("Dados inválidos, descrição é obrigatória"),
                examples=[
                    _EXEMPLO_CADASTRO_INVALIDO,
                    _EXEMPLO_DESCRICAO_OBRIGATORIA,
                ],
            ),
            409: OpenApiResponse(
                response=ErroSerializer,
                description="Já existe um tipo de evento com a descrição.",
                examples=[_EXEMPLO_JA_EXISTE],
            ),
        },
        operation_id="tipo_evento_cadastrar",
        auth=[],
    )
    def post(
        self,
        request: Request,
    ) -> Response:
        """Valida os dados e cadastra tipo de evento pelo service.

        Args:
            request: Requisição com os dados cadastrais no corpo.

        Returns:
            Tipo de evento cadastrado, com a auditoria.

        Raises:
            NegocioError: Quando os dados enviados são inválidos.
        """
        serializer = TipoEventoCadastroSerializer(data=request.data)
        if not serializer.is_valid():
            raise NegocioError(
                _todas_as_mensagens(serializer.errors),
                CODIGO_TIPO_EVENTO_INVALIDO,
            )

        with _traduzir_erro_do_servico():
            dados = ServicoTipoEvento().inserir(
                dados=serializer.validated_data
            )

        resposta = TipoEventoItemListaSerializer(dados)

        return Response(
            resposta.data,
            status=status.HTTP_201_CREATED,
        )


class TipoEventoDetalheView(APIView):
    """Consulta, altera um tipo de evento pelo código uuid.

    Aberta, sem autenticação, até a integração do Bearer token.
    """

    authentication_classes = []
    permission_classes = [AllowAny]

    @extend_schema(
        tags=_TAG_TIPOS_EVENTO,
        summary="Obter tipo de evento por código UUID",
        description=(
            "Busca um tipo de evento não excluíod, com auditoria e pelo "
            "código UUID."
        ),
        parameters=[_PARAMETRO_CODIGO_UUID],
        responses={
            200: OpenApiResponse(
                response=TipoEventoItemListaSerializer,
                description="Tipo de evento encontrado.",
                examples=[_EXEMPLO_DETALHE],
            ),
            404: OpenApiResponse(
                response=ErroSerializer,
                description="Tipo de evento inexistente ou excluído.",
                examples=[_EXEMPLO_NAO_ENCONTRADO],
            ),
        },
        operation_id="tipo_evento_obter",
        auth=[],
    )
    def get(self, _request: Request, codigo_uuid: str) -> Response:
        """Busca um tipo de evento por código UUID.

        Args:
            codigo_uuid: Código UUID do tipo de evento a ser buscado.

        Returns:
            Tipo de evento encontrado pelo código UUID com auditoria.
        """
        with _traduzir_erro_do_servico():
            dados = ServicoTipoEvento().obter_por_codigo_uuid(
                codigo_uuid=codigo_uuid
            )

        resposta = TipoEventoItemListaSerializer(dados)
        return Response(resposta.data)

    @extend_schema(
        tags=_TAG_TIPOS_EVENTO,
        summary="Alterar tipo de evento",
        description=(
            "Altera um tipo de evento não excluído, Quando ele está "
            "associado a evento, apenas o campo 'ativo' não é ignorado."
        ),
        parameters=[_PARAMETRO_CODIGO_UUID],
        request=TipoEventoCadastroSerializer,
        responses={
            200: OpenApiResponse(
                response=TipoEventoItemListaSerializer,
                description="Tipo de evento alterado.",
                examples=[_EXEMPLO_ALTERADO],
            ),
            400: OpenApiResponse(
                response=ErroSerializer,
                description=("Dados inválidos"),
                examples=[
                    _EXEMPLO_CADASTRO_INVALIDO,
                    _EXEMPLO_DESCRICAO_OBRIGATORIA,
                ],
            ),
            404: OpenApiResponse(
                response=ErroSerializer,
                description="Tipo de evento inexistente ou excluído.",
                examples=[_EXEMPLO_NAO_ENCONTRADO],
            ),
            409: OpenApiResponse(
                response=ErroSerializer,
                description="Outro tipo de evento já usa a descrição.",
                examples=[_EXEMPLO_JA_EXISTE],
            ),
        },
        operation_id="tipo_evento_alterar",
        auth=[],
    )
    def put(
        self,
        request: Request,
        codigo_uuid: UUID,
    ) -> Response:
        """Valida os dados e altera o tipo de evento existente pelo service.

        Args:
            request: Requisição com os dados para alteração no corpo.
            codigo_uuid: Código UUID do tipo de evento a ser atualizado.
        """
        serializer = TipoEventoCadastroSerializer(data=request.data)
        if not serializer.is_valid():
            raise NegocioError(
                _todas_as_mensagens(serializer.errors),
                CODIGO_TIPO_EVENTO_INVALIDO,
            )

        with _traduzir_erro_do_servico():
            dados = ServicoTipoEvento().atualizar(
                dados=serializer.validated_data, codigo_uuid=codigo_uuid
            )

        resposta = TipoEventoItemListaSerializer(dados)

        return Response(resposta.data)


class _EsquemaDeleteComCorpo(AutoSchema):
    """Esquema OpenAPI que documenta o corpo da requisição em DELETE.

    O drf-spectacular só gera ``requestBody`` para POST, PUT e PATCH.
    """

    def _get_request_body(
        self, direction: str = "request"
    ) -> dict[str, Any] | None:
        """Gera o corpo da requisição também para o método DELETE.

        Args:
            direction: Direção do esquema, ``request`` por padrão.

        Returns:
            Definição do ``requestBody`` ou ``None`` se não houver corpo.
        """
        metodo_original = self.method
        if metodo_original == "DELETE":
            self.method = "POST"
        try:
            corpo: dict[str, Any] | None = super()._get_request_body(direction)
        finally:
            self.method = metodo_original
        return corpo


class TiposDeEventoExcluirView(APIView):
    """Exclusão lógica de tipos de evento."""

    schema = _EsquemaDeleteComCorpo()
    parser_classes = [JSONParser]
    authentication_classes = []
    permission_classes = [AllowAny]

    @extend_schema(
        tags=_TAG_TIPOS_EVENTO,
        summary="Excluir tipos de evento",
        description=(
            "Exclui logicamente um ou mais tipos de evento a partir da lista "
            "de códigos UUID enviada no corpo da requisição."
        ),
        request=TipoEventoExcluirSerializer,
        responses={
            204: OpenApiResponse(description="Tipos de evento excluídos."),
            400: OpenApiResponse(
                response=ErroSerializer,
                description="Lista de códigos UUID ausente ou inválida.",
                examples=[_EXEMPLO_PARAMETROS_INVALIDOS],
            ),
            409: OpenApiResponse(
                response=ErroSerializer,
                description="Algum tipo de evento está associado a eventos.",
                examples=[_EXEMPLO_POSSUI_EVENTOS],
            ),
        },
        operation_id="tipo_evento_excluir",
        auth=[],
    )
    def delete(self, request: Request) -> Response:
        """Exclui tipo(s) de evento por código(s) UUID.

        Args:
            request: Requisição com os códigos dos tipos de evento a serem
                excluídos enviados no corpo.

        Returns:
            Resposta 204 sem corpo.
        """
        serializer = TipoEventoExcluirSerializer(data=request.data)
        if not serializer.is_valid():
            raise NegocioError(
                "Deve ser informada uma lista de códigos UUID válidos.",
                CODIGO_TIPO_EVENTO_PARAMETROS_INVALIDOS,
            )

        with _traduzir_erro_do_servico():
            ServicoTipoEvento().excluir_por_codigos_uuid(
                codigos_uuid=serializer.validated_data["codigos_uuid"]
            )

        return Response(status=status.HTTP_204_NO_CONTENT)
