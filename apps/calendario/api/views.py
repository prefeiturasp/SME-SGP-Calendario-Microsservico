"""Views HTTP do app calendario."""

from collections.abc import Iterator, Mapping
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
from rest_framework.request import Request
from rest_framework.response import Response

from apps.abrangencia.services import abrangencia_do_usuario
from apps.calendario.constants import (
    PAGINACAO_INVALIDA,
    TIPO_CALENDARIO_INVALIDO,
    TIPO_FERIADO_FILTRO_INVALIDO,
    TIPO_FERIADO_INVALIDO,
)
from apps.calendario.erros import (
    CODIGO_EXCLUSAO_BLOQUEADA_POR_EVENTOS,
    CODIGO_FERIADO_BLOQUEADO_POR_EVENTOS,
    CODIGO_FERIADO_EXCLUSAO_NAO_PERMITIDA,
    CODIGO_FERIADO_NAO_ENCONTRADO,
    CODIGO_FERIADO_NOME_DUPLICADO,
    CODIGO_MODALIDADE_INVALIDA,
    CODIGO_NAO_ENCONTRADO,
    CODIGO_NOME_DUPLICADO,
    CODIGO_PARAMETROS_EXCLUSAO_INVALIDOS,
    CODIGO_PERIODO_INCOMPATIVEL_MODALIDADE,
    CODIGO_SEMESTRE_OBRIGATORIO,
    MENSAGEM_EXCLUSAO_BLOQUEADA_POR_EVENTOS,
    MENSAGEM_FERIADO_BLOQUEADO_POR_EVENTOS,
    MENSAGEM_FERIADO_EXCLUSAO_NAO_PERMITIDA,
    MENSAGEM_FERIADO_NAO_ENCONTRADO,
    MENSAGEM_FERIADO_NOME_DUPLICADO,
    MENSAGEM_FERIADO_NOME_OBRIGATORIO,
    MENSAGEM_FERIADO_SELECIONADO_NAO_ENCONTRADO,
    MENSAGEM_FERIADO_TIPO_INVALIDO,
    MENSAGEM_MODALIDADE_NAO_ENCONTRADA,
    MENSAGEM_NAO_ENCONTRADO,
    MENSAGEM_NOME_DUPLICADO,
    MENSAGEM_PARAMETROS_EXCLUSAO_INVALIDOS,
    MENSAGEM_PERIODO_INCOMPATIVEL_MODALIDADE,
    MENSAGEM_SEMESTRE_OBRIGATORIO,
)
from apps.calendario.exceptions import (
    FeriadoCalendarioError,
    TipoCalendarioError,
)
from apps.calendario.serializers import (
    DiasLetivosSerializer,
    ExclusaoLoteFeriadoCalendarioSerializer,
    FeriadoCalendarioCadastroSerializer,
    FeriadoCalendarioDetalheSerializer,
    FeriadoCalendarioItemSerializer,
    FiltroFeriadoCalendarioSerializer,
    ModalidadeItemSerializer,
    ParametrosListagemSerializer,
    TipoCalendarioCadastroSerializer,
    TipoCalendarioDetalheSerializer,
    TipoCalendarioExcluirSerializer,
    TipoCalendarioItemSerializer,
)
from apps.calendario.services import (
    ServicoFeriadoCalendario,
    ServicoModalidade,
    ServicoTipoCalendario,
)
from apps.core.api.excecoes import (
    montar_corpo_erro,
    montar_corpo_erro_detalhado,
)
from apps.core.api.schema import (
    ERROS_DE_AUTENTICACAO_E_PERMISSAO,
    AutoSchemaComCorpoDelete,
)
from apps.core.api.views import ViewAutenticada, ViewAutenticadaComPermissao
from apps.core.excecoes import NegocioError
from apps.core.permissoes import exige_permissao
from apps.core.permissoes_novosgp import Permissao
from apps.core.serializers import (
    ErroSerializer,
    FiltroDreUeSerializer,
    RespostaErroSerializer,
    RespostaPaginadaSerializer,
)
from apps.core.usuario_requisicao import exigir_usuario
from apps.motor_dias_letivos.constants import MENSAGENS_ERRO, CodigoErro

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

_EXEMPLO_VISAO_NAO_GERADA = OpenApiExample(
    "Visão não gerada",
    value=montar_corpo_erro_detalhado(
        CodigoErro.VISAO_NAO_GERADA,
        MENSAGENS_ERRO[CodigoErro.VISAO_NAO_GERADA],
        [],
    ),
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

_EXEMPLO_PERIODO_INCOMPATIVEL = OpenApiExample(
    "Período incompatível com a modalidade",
    value=montar_corpo_erro(
        CODIGO_PERIODO_INCOMPATIVEL_MODALIDADE,
        MENSAGEM_PERIODO_INCOMPATIVEL_MODALIDADE,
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
        "itens": [
            {
                "descricao": "EJA",
                "codigo_uuid": _CODIGO_MODALIDADE,
                "exigir_semestre": True,
            }
        ],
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
    CODIGO_FERIADO_NAO_ENCONTRADO: status.HTTP_404_NOT_FOUND,
    CODIGO_FERIADO_NOME_DUPLICADO: status.HTTP_409_CONFLICT,
    CODIGO_FERIADO_BLOQUEADO_POR_EVENTOS: status.HTTP_409_CONFLICT,
    CODIGO_FERIADO_EXCLUSAO_NAO_PERMITIDA: status.HTTP_409_CONFLICT,
}


@contextmanager
def _traduzir_erro_do_servico() -> Iterator[None]:
    """Converte o erro do service no erro de negócio da API.

    Yields:
        Nada; o bloco ``with`` executa a chamada ao service.

    Raises:
        NegocioError: Quando o service lança ``TipoCalendarioError`` ou
            ``FeriadoCalendarioError``, com o status HTTP correspondente
            ao código do erro.
    """
    try:
        yield
    except (TipoCalendarioError, FeriadoCalendarioError) as erro:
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


class TiposCalendarioView(ViewAutenticadaComPermissao):
    """Lista e cadastra tipos de calendário."""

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
            **ERROS_DE_AUTENTICACAO_E_PERMISSAO,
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
    )
    @exige_permissao(
        Permissao.TIPO_CALENDARIO_ESCOLAR_CONSULTA,
        Permissao.EVENTO_CONSULTA,
        Permissao.PERIODO_ESCOLAR_CONSULTA,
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
            "Cadastra um tipo de calendário. Modalidades configuradas para "
            "exigir semestre usam período semestral; as demais usam período "
            "anual sem semestre. O "
            "nome não pode repetir o de outro tipo de calendário não "
            "excluído. Inclui os feriados fixos ativos e móveis do ano como "
            "eventos SME não letivos na mesma transação. Falha na replicação "
            "reverte o calendário; tipo Feriado mal configurado retorna "
            "TIPO_EVENTO_FERIADO_INVALIDO (400)."
        ),
        parameters=[_CABECALHO_LOCATION],
        request=TipoCalendarioCadastroSerializer,
        examples=[_EXEMPLO_CADASTRO],
        responses={
            **ERROS_DE_AUTENTICACAO_E_PERMISSAO,
            201: OpenApiResponse(
                response=TipoCalendarioDetalheSerializer,
                description="Tipo de calendário cadastrado.",
                examples=[_EXEMPLO_CADASTRADO],
            ),
            400: OpenApiResponse(
                response=ErroSerializer,
                description=(
                    "Dados inválidos, modalidade inexistente, período ou "
                    "semestre incompatível com a modalidade."
                ),
                examples=[
                    _EXEMPLO_CADASTRO_INVALIDO,
                    _EXEMPLO_MODALIDADE_NAO_ENCONTRADA,
                    _EXEMPLO_PERIODO_INCOMPATIVEL,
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
    )
    @exige_permissao(Permissao.TIPO_CALENDARIO_ESCOLAR_INCLUSAO)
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
                cadastro.validated_data, usuario=exigir_usuario(request)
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


class TipoCalendarioDetalheView(ViewAutenticadaComPermissao):
    """Consulta e altera um tipo de calendário pelo UUID."""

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
            **ERROS_DE_AUTENTICACAO_E_PERMISSAO,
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
    )
    @exige_permissao(
        Permissao.TIPO_CALENDARIO_ESCOLAR_CONSULTA,
        Permissao.EVENTO_CONSULTA,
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
            "ignorados. As regras de período, semestre e nome são as mesmas "
            "do cadastro, sem contar o próprio tipo de calendário."
        ),
        parameters=[_PARAMETRO_CODIGO_UUID],
        request=TipoCalendarioCadastroSerializer,
        examples=[_EXEMPLO_ALTERACAO],
        responses={
            **ERROS_DE_AUTENTICACAO_E_PERMISSAO,
            200: OpenApiResponse(
                response=TipoCalendarioDetalheSerializer,
                description="Tipo de calendário alterado.",
                examples=[_EXEMPLO_ALTERADO],
            ),
            400: OpenApiResponse(
                response=ErroSerializer,
                description=(
                    "Dados inválidos, modalidade inexistente, período ou "
                    "semestre incompatível com a modalidade."
                ),
                examples=[
                    _EXEMPLO_CADASTRO_INVALIDO,
                    _EXEMPLO_MODALIDADE_NAO_ENCONTRADA,
                    _EXEMPLO_PERIODO_INCOMPATIVEL,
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
    )
    @exige_permissao(Permissao.TIPO_CALENDARIO_ESCOLAR_ALTERACAO)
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
                codigo_uuid,
                alteracao.validated_data,
                usuario=exigir_usuario(request),
            )
        resposta = TipoCalendarioDetalheSerializer(tipo_calendario)
        return Response(resposta.data)


class TiposCalendarioExcluirView(ViewAutenticadaComPermissao):
    """Exclui tipos de calendário informados no corpo da requisição."""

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
            **ERROS_DE_AUTENTICACAO_E_PERMISSAO,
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
    )
    @exige_permissao(Permissao.TIPO_CALENDARIO_ESCOLAR_EXCLUSAO)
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
                codigos_uuid=serializer.validated_data["codigos_uuid"],
                usuario=exigir_usuario(request),
            )
        return Response(status=status.HTTP_204_NO_CONTENT)


class ModalidadesView(ViewAutenticada):
    """Lista as modalidades de ensino."""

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
            401: ErroSerializer,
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


_TAG_FERIADO = "Tipos de Feriado"
_CODIGO_FERIADO = "5b1f3c2a-8d4e-4f6a-9b7c-1d2e3f4a5b6c"

_EXEMPLO_ITEM_FERIADO = {
    "codigo_uuid": _CODIGO_FERIADO,
    "nome": "Natal",
    "abrangencia": 1,
    "tipo": 1,
}

_EXEMPLO_LISTAGEM_FERIADO = OpenApiExample(
    "Página de tipos de feriado",
    value={
        "itens": [_EXEMPLO_ITEM_FERIADO],
        "total_itens": 1,
        "pagina_atual": 1,
        "tamanho_pagina": 10,
    },
    response_only=True,
)

_EXEMPLO_DETALHE_FERIADO = OpenApiExample(
    "Tipo de feriado",
    value={
        **_EXEMPLO_ITEM_FERIADO,
        "data_feriado": "1900-12-25",
        "ativo": True,
        "possui_eventos": False,
        "criado_em": "2026-11-24T09:00:00-03:00",
        "criado_por": "Sistema",
        "criado_rf": "0",
        "alterado_em": None,
        "alterado_por": None,
        "alterado_rf": None,
    },
    response_only=True,
)

_EXEMPLO_CADASTRO_FIXO = OpenApiExample(
    "Feriado fixo",
    value={
        "nome": "Natal",
        "abrangencia": 1,
        "tipo": 1,
        "data_feriado": "2026-12-25",
        "ativo": True,
    },
    request_only=True,
)

_EXEMPLO_CADASTRO_MOVEL = OpenApiExample(
    "Feriado móvel",
    value={
        "nome": "Carnaval",
        "abrangencia": 1,
        "tipo": 2,
        "data_feriado": "2027-02-09",
        "ativo": True,
    },
    request_only=True,
)

_EXEMPLO_FERIADO_INVALIDO = OpenApiExample(
    "Dados inválidos",
    value=montar_corpo_erro(
        TIPO_FERIADO_INVALIDO,
        [MENSAGEM_FERIADO_NOME_OBRIGATORIO, MENSAGEM_FERIADO_TIPO_INVALIDO],
    ),
    response_only=True,
)

_EXEMPLO_FILTRO_INVALIDO = OpenApiExample(
    "Filtro inválido",
    value=montar_corpo_erro(
        TIPO_FERIADO_FILTRO_INVALIDO, MENSAGEM_FERIADO_TIPO_INVALIDO
    ),
    response_only=True,
)

_EXEMPLO_FERIADO_NAO_ENCONTRADO = OpenApiExample(
    "Tipo de feriado não encontrado",
    value=montar_corpo_erro(
        CODIGO_FERIADO_NAO_ENCONTRADO, MENSAGEM_FERIADO_NAO_ENCONTRADO
    ),
    response_only=True,
)

_EXEMPLO_FERIADO_NOME_DUPLICADO = OpenApiExample(
    "Nome repetido",
    value=montar_corpo_erro(
        CODIGO_FERIADO_NOME_DUPLICADO,
        MENSAGEM_FERIADO_NOME_DUPLICADO.format(nome="Natal"),
    ),
    response_only=True,
)

_EXEMPLO_FERIADO_COM_EVENTOS = OpenApiExample(
    "Com eventos vinculados",
    value=montar_corpo_erro(
        CODIGO_FERIADO_BLOQUEADO_POR_EVENTOS,
        MENSAGEM_FERIADO_BLOQUEADO_POR_EVENTOS.format(nome="Natal"),
    ),
    response_only=True,
)

_EXEMPLO_EXCLUSAO_LOTE = OpenApiExample(
    "Exclusão em lote",
    value={"codigos_uuid": [_CODIGO_FERIADO]},
    request_only=True,
)

_EXEMPLO_LOTE_RECUSADO = OpenApiExample(
    "Lote recusado",
    value=montar_corpo_erro(
        CODIGO_FERIADO_EXCLUSAO_NAO_PERMITIDA,
        [
            MENSAGEM_FERIADO_EXCLUSAO_NAO_PERMITIDA,
            MENSAGEM_FERIADO_BLOQUEADO_POR_EVENTOS.format(nome="Natal"),
            MENSAGEM_FERIADO_SELECIONADO_NAO_ENCONTRADO,
        ],
    ),
    response_only=True,
)

_RESPOSTA_FERIADO_NAO_ENCONTRADO = OpenApiResponse(
    response=ErroSerializer,
    description="Tipo de feriado inexistente ou excluído.",
    examples=[_EXEMPLO_FERIADO_NAO_ENCONTRADO],
)

_PARAMETRO_CODIGO_FERIADO = OpenApiParameter(
    name="codigo_uuid",
    type=OpenApiTypes.UUID,
    location=OpenApiParameter.PATH,
    description="Código do tipo de feriado.",
)

_CABECALHO_LOCATION_FERIADO = OpenApiParameter(
    name="Location",
    type=OpenApiTypes.STR,
    location=OpenApiParameter.HEADER,
    description="Rota do tipo de feriado cadastrado.",
    response=[201],
)


def _mensagens_de_validacao(erros: object) -> list[str]:
    """Junta as mensagens de validação, inclusive as dos itens de listas.

    Args:
        erros: Erros do serializer: texto, lista ou dicionário por campo
            ou por posição na lista.

    Returns:
        Mensagens na ordem em que aparecem.
    """
    if isinstance(erros, Mapping):
        erros = list(erros.values())
    if isinstance(erros, list):
        return [
            mensagem
            for item in erros
            for mensagem in _mensagens_de_validacao(item)
        ]
    return [str(erros)]


def _validar_cadastro_feriado(request: Request) -> dict[str, object]:
    """Valida o corpo do cadastro e da alteração de tipo de feriado.

    Args:
        request: Requisição HTTP com os cinco campos.

    Returns:
        Dados validados pelo serializer.

    Raises:
        NegocioError: Com todas as mensagens, quando o corpo é inválido.
    """
    cadastro = FeriadoCalendarioCadastroSerializer(data=request.data)
    if not cadastro.is_valid():
        raise NegocioError(
            _mensagens_de_validacao(cadastro.errors), TIPO_FERIADO_INVALIDO
        )
    return dict(cadastro.validated_data)


class FeriadoCalendarioListaView(ViewAutenticadaComPermissao):
    """Lista e cadastra tipos de feriado."""

    @extend_schema(
        tags=[_TAG_FERIADO],
        summary="Listar tipos de feriado",
        description=(
            "Lista os tipos de feriado ativos e não excluídos, ordenados "
            "pelo nome. Os filtros podem ser combinados. A página começa "
            "em 1."
        ),
        parameters=[
            ParametrosListagemSerializer,
            FiltroFeriadoCalendarioSerializer,
        ],
        request=None,
        responses={
            **ERROS_DE_AUTENTICACAO_E_PERMISSAO,
            200: OpenApiResponse(
                response=RespostaPaginadaSerializer,
                description="Página de tipos de feriado.",
                examples=[_EXEMPLO_LISTAGEM_FERIADO],
            ),
            400: OpenApiResponse(
                response=ErroSerializer,
                description="Paginação ou filtro inválido.",
                examples=[
                    _EXEMPLO_PAGINACAO_INVALIDA,
                    _EXEMPLO_FILTRO_INVALIDO,
                ],
            ),
        },
        operation_id="tipos_feriado_listar",
    )
    @exige_permissao(
        Permissao.TIPO_FERIADO_CONSULTA,
        Permissao.EVENTO_ALTERACAO,
        Permissao.EVENTO_CONSULTA,
    )
    def get(self, request: Request) -> Response:
        """Valida a paginação e os filtros e devolve a página pedida.

        Args:
            request: Requisição HTTP com paginação e filtros na query.

        Returns:
            Itens da página e os totais da listagem.

        Raises:
            NegocioError: Quando um filtro é inválido.
        """
        numero_pagina, numero_registros = _validar_paginacao(request)
        filtro = FiltroFeriadoCalendarioSerializer(data=request.query_params)
        if not filtro.is_valid():
            raise NegocioError(
                _mensagens_de_validacao(filtro.errors),
                TIPO_FERIADO_FILTRO_INVALIDO,
            )
        pagina = ServicoFeriadoCalendario().listar(
            numero_pagina - 1,
            numero_registros,
            nome=filtro.validated_data.get("nome"),
            abrangencia=filtro.validated_data.get("abrangencia"),
            tipo=filtro.validated_data.get("tipo"),
        )
        itens = FeriadoCalendarioItemSerializer(
            pagina["itens"], many=True
        ).data
        resposta = RespostaPaginadaSerializer(
            {**pagina, "itens": itens, "pagina_atual": numero_pagina}
        )
        return Response(resposta.data)

    @extend_schema(
        tags=[_TAG_FERIADO],
        summary="Cadastrar tipo de feriado",
        description=(
            "Cadastra um tipo de feriado. Não cria evento nem vínculo com "
            "calendário. O nome é único: no Fixo, entre os fixos; no Móvel, "
            "no mesmo ano."
        ),
        parameters=[_CABECALHO_LOCATION_FERIADO],
        request=FeriadoCalendarioCadastroSerializer,
        examples=[_EXEMPLO_CADASTRO_FIXO, _EXEMPLO_CADASTRO_MOVEL],
        responses={
            **ERROS_DE_AUTENTICACAO_E_PERMISSAO,
            201: OpenApiResponse(
                response=FeriadoCalendarioDetalheSerializer,
                description="Tipo de feriado cadastrado.",
                examples=[_EXEMPLO_DETALHE_FERIADO],
            ),
            400: OpenApiResponse(
                response=ErroSerializer,
                description="Dados inválidos.",
                examples=[_EXEMPLO_FERIADO_INVALIDO],
            ),
            409: OpenApiResponse(
                response=ErroSerializer,
                description="Outro tipo de feriado já usa o nome.",
                examples=[_EXEMPLO_FERIADO_NOME_DUPLICADO],
            ),
        },
        operation_id="tipos_feriado_cadastrar",
    )
    @exige_permissao(
        Permissao.TIPO_FERIADO_INCLUSAO,
        Permissao.TIPO_FERIADO_ALTERACAO,
    )
    def post(self, request: Request) -> Response:
        """Valida os dados e cadastra o tipo de feriado pelo service.

        Args:
            request: Requisição HTTP com os cinco campos obrigatórios.

        Returns:
            Tipo de feriado cadastrado, com a auditoria.
        """
        dados = _validar_cadastro_feriado(request)
        with _traduzir_erro_do_servico():
            feriado = ServicoFeriadoCalendario().inserir(
                dados, usuario=exigir_usuario(request)
            )
        localizacao = reverse(
            "tipo-feriado-detalhe",
            kwargs={"codigo_uuid": feriado["codigo_uuid"]},
        )
        return Response(
            FeriadoCalendarioDetalheSerializer(feriado).data,
            status=status.HTTP_201_CREATED,
            headers={"Location": localizacao},
        )


class FeriadoCalendarioDetalheView(ViewAutenticadaComPermissao):
    """Consulta, altera e exclui um tipo de feriado pelo código."""

    @extend_schema(
        tags=[_TAG_FERIADO],
        summary="Obter tipo de feriado",
        description=(
            "Obtém o tipo de feriado, ativo ou inativo, com o vínculo com "
            "eventos e a auditoria."
        ),
        parameters=[_PARAMETRO_CODIGO_FERIADO],
        request=None,
        responses={
            **ERROS_DE_AUTENTICACAO_E_PERMISSAO,
            200: OpenApiResponse(
                response=FeriadoCalendarioDetalheSerializer,
                description="Tipo de feriado encontrado.",
                examples=[_EXEMPLO_DETALHE_FERIADO],
            ),
            404: _RESPOSTA_FERIADO_NAO_ENCONTRADO,
        },
        operation_id="tipos_feriado_obter",
    )
    @exige_permissao(Permissao.TIPO_FERIADO_CONSULTA)
    def get(self, request: Request, codigo_uuid: UUID) -> Response:
        """Devolve o tipo de feriado do código informado.

        Args:
            request: Requisição HTTP recebida.
            codigo_uuid: Código do tipo de feriado, vindo da rota.

        Returns:
            Tipo de feriado com a auditoria.
        """
        with _traduzir_erro_do_servico():
            feriado = ServicoFeriadoCalendario().obter_por_uuid(codigo_uuid)
        return Response(FeriadoCalendarioDetalheSerializer(feriado).data)

    @extend_schema(
        tags=[_TAG_FERIADO],
        summary="Alterar tipo de feriado",
        description=(
            "Altera os cinco campos. Tipo de feriado com evento vinculado "
            "não pode ser alterado, nem a situação."
        ),
        parameters=[_PARAMETRO_CODIGO_FERIADO],
        request=FeriadoCalendarioCadastroSerializer,
        examples=[_EXEMPLO_CADASTRO_FIXO],
        responses={
            **ERROS_DE_AUTENTICACAO_E_PERMISSAO,
            200: OpenApiResponse(
                response=FeriadoCalendarioDetalheSerializer,
                description="Tipo de feriado alterado.",
                examples=[_EXEMPLO_DETALHE_FERIADO],
            ),
            400: OpenApiResponse(
                response=ErroSerializer,
                description="Dados inválidos.",
                examples=[_EXEMPLO_FERIADO_INVALIDO],
            ),
            404: _RESPOSTA_FERIADO_NAO_ENCONTRADO,
            409: OpenApiResponse(
                response=ErroSerializer,
                description="Com eventos vinculados ou nome repetido.",
                examples=[
                    _EXEMPLO_FERIADO_COM_EVENTOS,
                    _EXEMPLO_FERIADO_NOME_DUPLICADO,
                ],
            ),
        },
        operation_id="tipos_feriado_alterar",
    )
    @exige_permissao(
        Permissao.TIPO_FERIADO_INCLUSAO,
        Permissao.TIPO_FERIADO_ALTERACAO,
    )
    def put(self, request: Request, codigo_uuid: UUID) -> Response:
        """Valida os dados e altera o tipo de feriado pelo service.

        Args:
            request: Requisição HTTP com os cinco campos obrigatórios.
            codigo_uuid: Código do tipo de feriado, vindo da rota.

        Returns:
            Tipo de feriado alterado, com a auditoria.
        """
        dados = _validar_cadastro_feriado(request)
        with _traduzir_erro_do_servico():
            feriado = ServicoFeriadoCalendario().atualizar(
                codigo_uuid, dados, usuario=exigir_usuario(request)
            )
        return Response(FeriadoCalendarioDetalheSerializer(feriado).data)

    @extend_schema(
        tags=[_TAG_FERIADO],
        summary="Excluir tipo de feriado",
        description=(
            "Exclusão lógica: o registro continua na base. Tipo de feriado "
            "com evento vinculado não pode ser excluído."
        ),
        parameters=[_PARAMETRO_CODIGO_FERIADO],
        request=None,
        responses={
            **ERROS_DE_AUTENTICACAO_E_PERMISSAO,
            204: OpenApiResponse(description="Tipo de feriado excluído."),
            404: _RESPOSTA_FERIADO_NAO_ENCONTRADO,
            409: OpenApiResponse(
                response=ErroSerializer,
                description="O tipo de feriado possui eventos.",
                examples=[_EXEMPLO_FERIADO_COM_EVENTOS],
            ),
        },
        operation_id="tipos_feriado_excluir",
    )
    @exige_permissao(Permissao.TIPO_FERIADO_EXCLUSAO)
    def delete(self, request: Request, codigo_uuid: UUID) -> Response:
        """Exclui logicamente o tipo de feriado do código informado.

        Args:
            request: Requisição HTTP recebida.
            codigo_uuid: Código do tipo de feriado, vindo da rota.

        Returns:
            Resposta sem corpo.
        """
        with _traduzir_erro_do_servico():
            ServicoFeriadoCalendario().excluir(
                [codigo_uuid], usuario=exigir_usuario(request)
            )
        return Response(status=status.HTTP_204_NO_CONTENT)


class FeriadoCalendarioExcluirView(ViewAutenticadaComPermissao):
    """Exclui vários tipos de feriado de uma vez."""

    corpo_em_delete = True

    @extend_schema(
        tags=[_TAG_FERIADO],
        summary="Excluir tipos de feriado em lote",
        description=(
            "Exclusão lógica, tudo ou nada: se algum código não existir ou "
            "tiver evento vinculado, nenhum é excluído e as mensagens trazem "
            "o motivo de cada recusa."
        ),
        request=ExclusaoLoteFeriadoCalendarioSerializer,
        examples=[_EXEMPLO_EXCLUSAO_LOTE],
        responses={
            **ERROS_DE_AUTENTICACAO_E_PERMISSAO,
            204: OpenApiResponse(description="Tipos de feriado excluídos."),
            400: OpenApiResponse(
                response=ErroSerializer,
                description="Seleção vazia ou código inválido.",
            ),
            409: OpenApiResponse(
                response=ErroSerializer,
                description="Algum tipo de feriado foi recusado.",
                examples=[_EXEMPLO_LOTE_RECUSADO],
            ),
        },
        operation_id="tipos_feriado_excluir_lote",
    )
    @exige_permissao(Permissao.TIPO_FERIADO_EXCLUSAO)
    def delete(self, request: Request) -> Response:
        """Exclui logicamente os tipos de feriado enviados.

        Args:
            request: Requisição HTTP com a lista ``codigos_uuid``.

        Returns:
            Resposta sem corpo.

        Raises:
            NegocioError: Quando a seleção é inválida.
        """
        exclusao = ExclusaoLoteFeriadoCalendarioSerializer(data=request.data)
        if not exclusao.is_valid():
            raise NegocioError(
                _mensagens_de_validacao(exclusao.errors),
                TIPO_FERIADO_INVALIDO,
            )
        with _traduzir_erro_do_servico():
            ServicoFeriadoCalendario().excluir(
                exclusao.validated_data["codigos_uuid"],
                usuario=exigir_usuario(request),
            )
        return Response(status=status.HTTP_204_NO_CONTENT)


class DiasLetivosView(ViewAutenticadaComPermissao):
    """Retorna o total de dias letivos de um calendário."""

    erros_detalhados = True

    @extend_schema(
        tags=[_TAG],
        summary="Consulta o total de dias letivos",
        description=(
            "Obtém o total de dias letivos do tipo de calendário. Com UE, "
            "usa o total da UE; sem UE ou sem total próprio da UE, usa o "
            "da SME. A UE exige a DRE, e as duas precisam estar na "
            "abrangência do usuário."
        ),
        operation_id="calendarios_dias_letivos",
        parameters=[_PARAMETRO_CODIGO_UUID, FiltroDreUeSerializer],
        responses={
            **ERROS_DE_AUTENTICACAO_E_PERMISSAO,
            200: DiasLetivosSerializer,
            400: RespostaErroSerializer,
            404: OpenApiResponse(
                response=RespostaErroSerializer,
                description=(
                    "Visão do calendário ainda não gerada, ou tipo de "
                    "calendário inexistente ou excluído."
                ),
                examples=[_EXEMPLO_VISAO_NAO_GERADA, _EXEMPLO_NAO_ENCONTRADO],
            ),
        },
    )
    @exige_permissao(
        Permissao.CALENDARIO_ESCOLAR_CONSULTA,
        Permissao.CALENDARIO_PROFESSOR_CONSULTA,
    )
    def get(self, request: Request, codigo_uuid: UUID) -> Response:
        """Consulta o total de dias letivos do calendário.

        Args:
            request: Requisição HTTP com DRE e UE na query.
            codigo_uuid: Código UUID do tipo de calendário.

        Returns:
            Resposta com o total e se está abaixo do mínimo.
        """
        filtro = FiltroDreUeSerializer(data=request.query_params)
        filtro.is_valid(raise_exception=True)
        with _traduzir_erro_do_servico():
            dias_letivos = ServicoTipoCalendario().consultar_dias_letivos(
                codigo_uuid,
                abrangencia_do_usuario(request.user),
                filtro.validated_data["dre_codigo"],
                filtro.validated_data["ue_codigo"],
            )
        return Response(DiasLetivosSerializer(dias_letivos).data)
