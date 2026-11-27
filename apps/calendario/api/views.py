"""Views HTTP do app calendario."""

from collections.abc import Iterator
from contextlib import contextmanager
from uuid import UUID

from django.urls import reverse
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import (
    OpenApiExample,
    OpenApiParameter,
    OpenApiResponse,
    extend_schema,
)
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.calendario.constants import (
    PAGINACAO_INVALIDA,
    TIPO_CALENDARIO_INVALIDO,
)
from apps.calendario.erros import (
    CODIGO_EXCLUSAO_BLOQUEADA_POR_EVENTOS,
    CODIGO_MODALIDADE_INVALIDA,
    CODIGO_NAO_ENCONTRADO,
    CODIGO_NOME_DUPLICADO,
    CODIGO_PARAMETROS_EXCLUSAO_INVALIDOS,
    CODIGO_SEMESTRE_OBRIGATORIO,
    MENSAGEM_EXCLUSAO_BLOQUEADA_POR_EVENTOS,
    MENSAGEM_MODALIDADE_NAO_ENCONTRADA,
    MENSAGEM_NAO_ENCONTRADO,
    MENSAGEM_NOME_DUPLICADO,
    MENSAGEM_PARAMETROS_EXCLUSAO_INVALIDOS,
    MENSAGEM_SEMESTRE_OBRIGATORIO,
)
from apps.calendario.exceptions import TipoCalendarioError
from apps.calendario.serializers import (
    ModalidadeItemSerializer,
    ParametrosListagemSerializer,
    TipoCalendarioCadastroSerializer,
    TipoCalendarioDetalheSerializer,
    TipoCalendarioExcluirSerializer,
    TipoCalendarioItemSerializer,
)
from apps.calendario.services import ServicoModalidade, ServicoTipoCalendario
from apps.core.api.excecoes import montar_corpo_erro
from apps.core.api.schema import AutoSchemaComCorpoDelete
from apps.core.excecoes import NegocioError
from apps.core.serializers import ErroSerializer, RespostaPaginadaSerializer

_TAG = "Tipos de calendário"
_TAG_MODALIDADES = "Modalidades"

_CODIGO_TIPO = "e7412d9c-e17d-481a-9726-c1a531f42a3f"
_CODIGO_MODALIDADE = "3f1b2c4d-5e6f-4a7b-8c9d-0e1f2a3b4c5d"

_EXEMPLO_ITEM = {
    "codigo_uuid": _CODIGO_TIPO,
    "nome": "Calendário anual",
    "ano_letivo": 2026,
    "periodo": 1,
    "descricao_periodo": "Anual",
    "modalidade": _CODIGO_MODALIDADE,
    "semestre": None,
    "migrado": False,
    "situacao": True,
}

_EXEMPLO_LISTAGEM = OpenApiExample(
    "Página de tipos de calendário",
    value={
        "itens": [_EXEMPLO_ITEM],
        "total_itens": 1,
        "pagina_atual": 1,
        "tamanho_pagina": 1,
    },
    response_only=True,
)

_EXEMPLO_DETALHE = OpenApiExample(
    "Tipo de calendário",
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

_EXEMPLO_PAGINACAO_INVALIDA = OpenApiExample(
    "Paginação inválida",
    value=montar_corpo_erro(
        PAGINACAO_INVALIDA,
        "pagina_atual: Certifque-se de que este valor seja maior ou "
        "igual a 1.",
    ),
    response_only=True,
)

_EXEMPLO_NAO_ENCONTRADO = OpenApiExample(
    "Tipo de calendário não encontrado",
    value=montar_corpo_erro(CODIGO_NAO_ENCONTRADO, MENSAGEM_NAO_ENCONTRADO),
    response_only=True,
)

_EXEMPLO_CADASTRO = OpenApiExample(
    "Cadastro de tipo de calendário EJA",
    value={
        "ano_letivo": 2026,
        "nome": "Calendário EJA 2026",
        "modalidade": _CODIGO_MODALIDADE,
        "periodo": 2,
        "situacao": True,
        "semestre": 1,
    },
    request_only=True,
)

_EXEMPLO_CADASTRADO = OpenApiExample(
    "Tipo de calendário cadastrado",
    value={
        "codigo_uuid": _CODIGO_TIPO,
        "nome": "Calendário EJA 2026",
        "ano_letivo": 2026,
        "periodo": 2,
        "descricao_periodo": "Semestral",
        "modalidade": _CODIGO_MODALIDADE,
        "semestre": 1,
        "migrado": False,
        "situacao": True,
        "possui_eventos": False,
        "criado_em": "2026-11-23T10:00:00-03:00",
        "criado_por": "Sistema",
        "criado_rf": "0",
        "alterado_em": None,
        "alterado_por": None,
        "alterado_rf": None,
    },
    response_only=True,
)

_EXEMPLO_CADASTRO_INVALIDO = OpenApiExample(
    "Dados inválidos",
    value=montar_corpo_erro(
        TIPO_CALENDARIO_INVALIDO,
        [
            "O campo Nome do Calendário é obrigatório",
            "A Modalidade é obrigatória.",
        ],
    ),
    response_only=True,
)

_EXEMPLO_SEMESTRE_OBRIGATORIO = OpenApiExample(
    "Semestre obrigatório",
    value=montar_corpo_erro(
        CODIGO_SEMESTRE_OBRIGATORIO, MENSAGEM_SEMESTRE_OBRIGATORIO
    ),
    response_only=True,
)

_EXEMPLO_MODALIDADE_NAO_ENCONTRADA = OpenApiExample(
    "Modalidade não encontrada",
    value=montar_corpo_erro(
        CODIGO_MODALIDADE_INVALIDA, MENSAGEM_MODALIDADE_NAO_ENCONTRADA
    ),
    response_only=True,
)

_EXEMPLO_JA_EXISTE = OpenApiExample(
    "Tipo de calendário já existe",
    value=montar_corpo_erro(CODIGO_NOME_DUPLICADO, MENSAGEM_NOME_DUPLICADO),
    response_only=True,
)

_EXEMPLO_POSSUI_EVENTOS = OpenApiExample(
    "Tipo de calendário possui eventos",
    value=montar_corpo_erro(
        CODIGO_EXCLUSAO_BLOQUEADA_POR_EVENTOS,
        MENSAGEM_EXCLUSAO_BLOQUEADA_POR_EVENTOS,
    ),
    response_only=True,
)

_CABECALHO_LOCATION = OpenApiParameter(
    name="Location",
    type=OpenApiTypes.STR,
    location=OpenApiParameter.HEADER,
    description="Rota do tipo de calendário cadastrado.",
    response=[201],
)

_EXEMPLO_ALTERACAO = OpenApiExample(
    "Alteração de tipo de calendário",
    value={
        "codigo_uuid": _CODIGO_TIPO,
        "ano_letivo": 2026,
        "nome": "Calendário anual 2026",
        "modalidade": _CODIGO_MODALIDADE,
        "periodo": 1,
        "situacao": False,
        "semestre": None,
    },
    request_only=True,
)

_EXEMPLO_ALTERADO = OpenApiExample(
    "Tipo de calendário alterado",
    value={
        **_EXEMPLO_ITEM,
        "nome": "Calendário anual 2026",
        "situacao": False,
        "possui_eventos": True,
        "criado_em": "2026-01-05T08:00:00-03:00",
        "criado_por": "Sistema",
        "criado_rf": "0",
        "alterado_em": "2026-11-23T10:00:00-03:00",
        "alterado_por": "Sistema",
        "alterado_rf": "0",
    },
    response_only=True,
)

_EXEMPLO_MODALIDADES = OpenApiExample(
    "Página de modalidades",
    value={
        "itens": [{"descricao": "EJA", "codigo_uuid": _CODIGO_MODALIDADE}],
        "total_itens": 1,
        "pagina_atual": 1,
        "tamanho_pagina": 1,
    },
    response_only=True,
)

_PARAMETRO_CODIGO_UUID = OpenApiParameter(
    name="codigo_uuid",
    type=OpenApiTypes.UUID,
    location=OpenApiParameter.PATH,
    description="Código do tipo de calendário.",
)


_STATUS_POR_CODIGO = {
    CODIGO_NAO_ENCONTRADO: status.HTTP_404_NOT_FOUND,
    CODIGO_NOME_DUPLICADO: status.HTTP_409_CONFLICT,
    CODIGO_EXCLUSAO_BLOQUEADA_POR_EVENTOS: status.HTTP_409_CONFLICT,
}


@contextmanager
def _traduzir_erro_do_servico() -> Iterator[None]:
    """Converte o erro do service no erro de negócio da API.

    Yields:
        Nada; o bloco ``with`` executa a chamada ao service.

    Raises:
        NegocioError: Quando o service lança ``TipoCalendarioError``,
            com o status HTTP correspondente ao código do erro.
    """
    try:
        yield
    except TipoCalendarioError as erro:
        raise NegocioError(
            erro.mensagem,
            erro.codigo,
            _STATUS_POR_CODIGO.get(erro.codigo, status.HTTP_400_BAD_REQUEST),
        ) from erro


def _primeira_mensagem(erros: dict[str, list[str]]) -> str:
    """Obtém a primeira mensagem de validação, com o nome do campo.

    Args:
        erros: Erros do serializer, agrupados por campo.

    Returns:
        Mensagem no formato ``campo: mensagem``.
    """
    campo, mensagens = next(iter(erros.items()))
    return f"{campo}: {mensagens[0]}"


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


def _validar_paginacao(request: Request) -> tuple[int, int]:
    """Valida os parâmetros de paginação da query.

    Args:
        request: Requisição HTTP com ``pagina_atual`` e
            ``tamanho_pagina`` na query.

    Returns:
        Número da página, iniciado em 1, e quantidade de registros.

    Raises:
        NegocioError: Quando os parâmetros de paginação são inválidos.
    """
    parametros = ParametrosListagemSerializer(data=request.query_params)
    if not parametros.is_valid():
        raise NegocioError(
            _primeira_mensagem(parametros.errors), PAGINACAO_INVALIDA
        )
    return (
        parametros.validated_data["pagina_atual"],
        parametros.validated_data["tamanho_pagina"],
    )


class TiposCalendarioView(APIView):
    """Lista e cadastra tipos de calendário.

    Aberta, sem autenticação, até a integração do Bearer token.
    """

    authentication_classes = []
    permission_classes = [AllowAny]

    @extend_schema(
        tags=[_TAG],
        summary="Listar tipos de calendário",
        description=(
            "Lista os tipos de calendário não excluídos, ordenados pelo id. "
            "A página começa em 1."
        ),
        parameters=[ParametrosListagemSerializer],
        request=None,
        responses={
            200: OpenApiResponse(
                response=RespostaPaginadaSerializer,
                description="Página de tipos de calendário.",
                examples=[_EXEMPLO_LISTAGEM],
            ),
            400: OpenApiResponse(
                response=ErroSerializer,
                description="Parâmetros de paginação inválidos.",
                examples=[_EXEMPLO_PAGINACAO_INVALIDA],
            ),
        },
        operation_id="tipo_calendario_listar",
        auth=[],
    )
    def get(self, request: Request) -> Response:
        """Valida a paginação e devolve a página pedida.

        Args:
            request: Requisição HTTP com ``pagina_atual`` e
                ``tamanho_pagina`` na query.

        Returns:
            Itens da página e os totais da listagem.
        """
        numero_pagina, numero_registros = _validar_paginacao(request)
        pagina = ServicoTipoCalendario().listar(
            numero_pagina - 1, numero_registros
        )
        itens = TipoCalendarioItemSerializer(pagina["itens"], many=True).data
        resposta = RespostaPaginadaSerializer(
            {**pagina, "itens": itens, "pagina_atual": numero_pagina}
        )
        return Response(resposta.data)

    @extend_schema(
        tags=[_TAG],
        summary="Cadastrar tipo de calendário",
        description=(
            "Cadastra um tipo de calendário. O semestre é obrigatório para "
            "EJA e CELP e não pode ser informado nas demais modalidades. O "
            "nome não pode repetir o de outro tipo de calendário não "
            "excluído."
        ),
        parameters=[_CABECALHO_LOCATION],
        request=TipoCalendarioCadastroSerializer,
        examples=[_EXEMPLO_CADASTRO],
        responses={
            201: OpenApiResponse(
                response=TipoCalendarioDetalheSerializer,
                description="Tipo de calendário cadastrado.",
                examples=[_EXEMPLO_CADASTRADO],
            ),
            400: OpenApiResponse(
                response=ErroSerializer,
                description=(
                    "Dados inválidos, modalidade inexistente ou semestre "
                    "incompatível com a modalidade."
                ),
                examples=[
                    _EXEMPLO_CADASTRO_INVALIDO,
                    _EXEMPLO_MODALIDADE_NAO_ENCONTRADA,
                    _EXEMPLO_SEMESTRE_OBRIGATORIO,
                ],
            ),
            409: OpenApiResponse(
                response=ErroSerializer,
                description="Já existe um tipo de calendário com o nome.",
                examples=[_EXEMPLO_JA_EXISTE],
            ),
        },
        operation_id="tipo_calendario_cadastrar",
        auth=[],
    )
    def post(self, request: Request) -> Response:
        """Valida os dados e cadastra o tipo de calendário pelo service.

        Args:
            request: Requisição HTTP com os dados do tipo de calendário.

        Returns:
            Tipo de calendário cadastrado, com a auditoria.

        Raises:
            NegocioError: Quando os dados enviados são inválidos.
        """
        cadastro = TipoCalendarioCadastroSerializer(data=request.data)
        if not cadastro.is_valid():
            raise NegocioError(
                _todas_as_mensagens(cadastro.errors), TIPO_CALENDARIO_INVALIDO
            )

        with _traduzir_erro_do_servico():
            tipo_calendario = ServicoTipoCalendario().inserir(
                cadastro.validated_data
            )

        resposta = TipoCalendarioDetalheSerializer(tipo_calendario)
        localizacao = reverse(
            "tipo-calendario-detalhe",
            kwargs={"codigo_uuid": tipo_calendario["codigo_uuid"]},
        )
        return Response(
            resposta.data,
            status=status.HTTP_201_CREATED,
            headers={"Location": localizacao},
        )


class TipoCalendarioDetalheView(APIView):
    """Consulta, altera e exclui um tipo de calendário pelo código.

    Aberta, sem autenticação, até a integração do Bearer token.
    """

    authentication_classes = []
    permission_classes = [AllowAny]

    @extend_schema(
        tags=[_TAG],
        summary="Obter tipo de calendário",
        description=(
            "Obtém um tipo de calendário não excluído, com a auditoria e a "
            "indicação de eventos cadastrados."
        ),
        parameters=[_PARAMETRO_CODIGO_UUID],
        request=None,
        responses={
            200: OpenApiResponse(
                response=TipoCalendarioDetalheSerializer,
                description="Tipo de calendário encontrado.",
                examples=[_EXEMPLO_DETALHE],
            ),
            404: OpenApiResponse(
                response=ErroSerializer,
                description="Tipo de calendário inexistente ou excluído.",
                examples=[_EXEMPLO_NAO_ENCONTRADO],
            ),
        },
        operation_id="tipo_calendario_obter",
        auth=[],
    )
    def get(self, request: Request, codigo_uuid: UUID) -> Response:
        """Devolve o tipo de calendário do código informado.

        Args:
            request: Requisição HTTP recebida.
            codigo_uuid: Código do tipo de calendário, vindo da rota.

        Returns:
            Tipo de calendário com a auditoria.
        """
        with _traduzir_erro_do_servico():
            tipo_calendario = ServicoTipoCalendario().obter_por_uuid(
                codigo_uuid
            )
        resposta = TipoCalendarioDetalheSerializer(tipo_calendario)
        return Response(resposta.data)

    @extend_schema(
        tags=[_TAG],
        summary="Alterar tipo de calendário",
        description=(
            "Altera um tipo de calendário não excluído. Quando ele possui "
            "eventos, o ano letivo, o período e a modalidade enviados são "
            "ignorados. As regras de semestre e de nome são as mesmas do "
            "cadastro, sem contar o próprio tipo de calendário."
        ),
        parameters=[_PARAMETRO_CODIGO_UUID],
        request=TipoCalendarioCadastroSerializer,
        examples=[_EXEMPLO_ALTERACAO],
        responses={
            200: OpenApiResponse(
                response=TipoCalendarioDetalheSerializer,
                description="Tipo de calendário alterado.",
                examples=[_EXEMPLO_ALTERADO],
            ),
            400: OpenApiResponse(
                response=ErroSerializer,
                description=(
                    "Dados inválidos, modalidade inexistente ou semestre "
                    "incompatível com a modalidade."
                ),
                examples=[
                    _EXEMPLO_CADASTRO_INVALIDO,
                    _EXEMPLO_MODALIDADE_NAO_ENCONTRADA,
                    _EXEMPLO_SEMESTRE_OBRIGATORIO,
                ],
            ),
            404: OpenApiResponse(
                response=ErroSerializer,
                description="Tipo de calendário inexistente ou excluído.",
                examples=[_EXEMPLO_NAO_ENCONTRADO],
            ),
            409: OpenApiResponse(
                response=ErroSerializer,
                description="Outro tipo de calendário já usa o nome.",
                examples=[_EXEMPLO_JA_EXISTE],
            ),
        },
        operation_id="tipo_calendario_alterar",
        auth=[],
    )
    def put(self, request: Request, codigo_uuid: UUID) -> Response:
        """Valida os dados e altera o tipo de calendário pelo service.

        Args:
            request: Requisição HTTP com os dados do tipo de calendário.
            codigo_uuid: Código do tipo de calendário, vindo da rota.

        Returns:
            Tipo de calendário alterado, com a auditoria.

        Raises:
            NegocioError: Quando os dados enviados são inválidos.
        """
        alteracao = TipoCalendarioCadastroSerializer(data=request.data)
        if not alteracao.is_valid():
            raise NegocioError(
                _todas_as_mensagens(alteracao.errors),
                TIPO_CALENDARIO_INVALIDO,
            )

        with _traduzir_erro_do_servico():
            tipo_calendario = ServicoTipoCalendario().atualizar(
                codigo_uuid, alteracao.validated_data
            )
        resposta = TipoCalendarioDetalheSerializer(tipo_calendario)
        return Response(resposta.data)


class TiposCalendarioExcluirView(APIView):
    """Exclui tipos de calendário informados no corpo da requisição."""

    authentication_classes = []
    permission_classes = [AllowAny]
    schema = AutoSchemaComCorpoDelete()

    @extend_schema(
        tags=[_TAG],
        summary="Excluir tipos de calendário",
        description=(
            "Exclui logicamente um ou mais tipos de calendário a partir "
            "da lista de códigos UUID enviada no corpo da requisição. "
            "O lote não é excluído se algum tipo possuir eventos."
        ),
        request={"application/json": TipoCalendarioExcluirSerializer},
        responses={
            204: OpenApiResponse(description="Tipos de calendário excluídos."),
            400: OpenApiResponse(
                response=ErroSerializer,
                description="Lista de códigos UUID ausente ou inválida.",
            ),
            409: OpenApiResponse(
                response=ErroSerializer,
                description="Algum tipo de calendário possui eventos.",
                examples=[_EXEMPLO_POSSUI_EVENTOS],
            ),
        },
        operation_id="tipo_calendario_excluir_em_lote",
        auth=[],
    )
    def delete(self, request: Request) -> Response:
        """Exclui tipos de calendário pelos UUIDs recebidos no corpo."""
        serializer = TipoCalendarioExcluirSerializer(data=request.data)
        if not serializer.is_valid():
            raise NegocioError(
                MENSAGEM_PARAMETROS_EXCLUSAO_INVALIDOS,
                CODIGO_PARAMETROS_EXCLUSAO_INVALIDOS,
            )

        with _traduzir_erro_do_servico():
            ServicoTipoCalendario().excluir_por_codigos_uuid(
                codigos_uuid=serializer.validated_data["codigos_uuid"]
            )
        return Response(status=status.HTTP_204_NO_CONTENT)


class ModalidadesView(APIView):
    """Lista as modalidades de ensino.

    Aberta, sem autenticação, até a integração do Bearer token.
    """

    authentication_classes = []
    permission_classes = [AllowAny]

    @extend_schema(
        tags=[_TAG_MODALIDADES],
        summary="Listar modalidades",
        description=(
            "Lista as modalidades de ensino, ordenadas pelo id. A página "
            "começa em 1."
        ),
        parameters=[ParametrosListagemSerializer],
        request=None,
        responses={
            200: OpenApiResponse(
                response=RespostaPaginadaSerializer,
                description="Página de modalidades.",
                examples=[_EXEMPLO_MODALIDADES],
            ),
            400: OpenApiResponse(
                response=ErroSerializer,
                description="Parâmetros de paginação inválidos.",
                examples=[_EXEMPLO_PAGINACAO_INVALIDA],
            ),
        },
        operation_id="modalidade_listar",
        auth=[],
    )
    def get(self, request: Request) -> Response:
        """Valida a paginação e devolve a página pedida.

        Args:
            request: Requisição HTTP com ``pagina_atual`` e
                ``tamanho_pagina`` na query.

        Returns:
            Modalidades da página e os totais da listagem.
        """
        numero_pagina, numero_registros = _validar_paginacao(request)
        pagina = ServicoModalidade().listar(
            numero_pagina - 1, numero_registros
        )
        itens = ModalidadeItemSerializer(pagina["itens"], many=True).data
        resposta = RespostaPaginadaSerializer(
            {**pagina, "itens": itens, "pagina_atual": numero_pagina}
        )
        return Response(resposta.data)
