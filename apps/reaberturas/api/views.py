"""Views HTTP do app reaberturas."""

from uuid import UUID

from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response

from apps.core.api.schema import ERROS_DE_AUTENTICACAO_E_PERMISSAO
from apps.core.api.views import ViewAutenticadaComPermissao
from apps.core.permissoes import exige_permissao
from apps.core.permissoes_novosgp import Permissao
from apps.core.serializers import RespostaErroSerializer
from apps.core.usuario_requisicao import exigir_usuario
from apps.reaberturas.serializers import (
    ExclusaoReaberturasSerializer,
    FiltroListagemSerializer,
    ReaberturaDetalheSerializer,
    ReaberturaEntradaSerializer,
    ReaberturaPaginadaSerializer,
    ResultadoExclusaoSerializer,
)
from apps.reaberturas.services import ServicoReabertura

TAGS = ["Reaberturas"]


class ReaberturasView(ViewAutenticadaComPermissao):
    """Lista, cadastra e exclui reaberturas de fechamento."""

    corpo_em_delete = True
    erros_detalhados = True

    @extend_schema(
        tags=TAGS,
        summary="Lista reaberturas",
        description=(
            "Lista as reaberturas de exatamente um escopo do calendário: "
            "sem DRE, as de toda a rede; com DRE, as da DRE; com DRE e "
            "UE, as da UE. Ordena por início, fim e cadastro."
        ),
        operation_id="reaberturas_listar",
        parameters=[FiltroListagemSerializer],
        responses={
            **ERROS_DE_AUTENTICACAO_E_PERMISSAO,
            200: ReaberturaPaginadaSerializer,
            400: RespostaErroSerializer,
            404: RespostaErroSerializer,
        },
    )
    @exige_permissao(Permissao.PERIODO_FECHAMENTO_REABERTURA_CONSULTA)
    def get(self, request: Request) -> Response:
        """Lista uma página de reaberturas.

        Args:
            request: Requisição HTTP com os filtros na query.

        Returns:
            Resposta 200 com a página de reaberturas.
        """
        filtro = FiltroListagemSerializer(data=request.query_params)
        filtro.is_valid(raise_exception=True)
        pagina = ServicoReabertura().listar(filtro.validated_data)
        return Response(ReaberturaPaginadaSerializer(pagina).data)

    @extend_schema(
        tags=TAGS,
        summary="Cadastra reabertura",
        description=(
            "Cadastra uma reabertura aprovada para toda a rede, para as "
            "escolas de uma DRE ou para uma UE. Recusa período que cruze "
            "com outra reabertura do mesmo calendário e escopo, e "
            "reabertura de UE em calendário de outro ano, que depende de "
            "aprovação. O token identifica quem fez o cadastro."
        ),
        operation_id="reaberturas_cadastrar",
        request=ReaberturaEntradaSerializer,
        responses={
            **ERROS_DE_AUTENTICACAO_E_PERMISSAO,
            201: ReaberturaDetalheSerializer,
            400: RespostaErroSerializer,
            404: RespostaErroSerializer,
        },
    )
    @exige_permissao(Permissao.PERIODO_FECHAMENTO_REABERTURA_INCLUSAO)
    def post(self, request: Request) -> Response:
        """Cadastra uma reabertura.

        Args:
            request: Requisição HTTP com os dados da reabertura.

        Returns:
            Resposta 201 com os dados da reabertura criada.
        """
        entrada = ReaberturaEntradaSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        reabertura = ServicoReabertura().cadastrar(
            entrada.validated_data, exigir_usuario(request)
        )
        return Response(
            ReaberturaDetalheSerializer(reabertura).data,
            status=status.HTTP_201_CREATED,
        )

    @extend_schema(
        tags=TAGS,
        summary="Exclui reaberturas",
        description=(
            "Exclui logicamente as reaberturas informadas e devolve o "
            "resultado de cada código. Falha só quando nenhum código é de "
            "uma reabertura ativa."
        ),
        operation_id="reaberturas_excluir",
        request=ExclusaoReaberturasSerializer,
        responses={
            **ERROS_DE_AUTENTICACAO_E_PERMISSAO,
            200: ResultadoExclusaoSerializer(many=True),
            400: RespostaErroSerializer,
        },
    )
    @exige_permissao(Permissao.PERIODO_FECHAMENTO_REABERTURA_EXCLUSAO)
    def delete(self, request: Request) -> Response:
        """Exclui reaberturas em lote.

        Args:
            request: Requisição HTTP com os códigos UUID no corpo.

        Returns:
            Resposta 200 com o resultado de cada código.
        """
        entrada = ExclusaoReaberturasSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        resultado = ServicoReabertura().excluir(
            entrada.validated_data["codigos_uuid"], exigir_usuario(request)
        )
        return Response(ResultadoExclusaoSerializer(resultado, many=True).data)


class ReaberturaDetalheView(ViewAutenticadaComPermissao):
    """Consulta e altera uma reabertura de fechamento."""

    erros_detalhados = True

    @extend_schema(
        tags=TAGS,
        summary="Consulta reabertura",
        operation_id="reaberturas_obter",
        responses={
            **ERROS_DE_AUTENTICACAO_E_PERMISSAO,
            200: ReaberturaDetalheSerializer,
            404: RespostaErroSerializer,
        },
    )
    @exige_permissao(Permissao.PERIODO_FECHAMENTO_REABERTURA_CONSULTA)
    def get(self, request: Request, codigo_uuid: UUID) -> Response:
        """Consulta uma reabertura.

        Args:
            request: Requisição HTTP.
            codigo_uuid: Código UUID da reabertura.

        Returns:
            Resposta 200 com os dados da reabertura.
        """
        reabertura = ServicoReabertura().obter(codigo_uuid)
        return Response(ReaberturaDetalheSerializer(reabertura).data)

    @extend_schema(
        tags=TAGS,
        summary="Altera reabertura",
        description=(
            "Altera descrição, período, escopo e bimestres. O calendário "
            "não muda: informe o calendário atual da reabertura. Aplica as "
            "mesmas regras do cadastro."
        ),
        operation_id="reaberturas_alterar",
        request=ReaberturaEntradaSerializer,
        responses={
            **ERROS_DE_AUTENTICACAO_E_PERMISSAO,
            200: ReaberturaDetalheSerializer,
            400: RespostaErroSerializer,
            404: RespostaErroSerializer,
        },
    )
    @exige_permissao(Permissao.PERIODO_FECHAMENTO_REABERTURA_ALTERACAO)
    def put(self, request: Request, codigo_uuid: UUID) -> Response:
        """Altera uma reabertura.

        Args:
            request: Requisição HTTP com os dados da reabertura.
            codigo_uuid: Código UUID da reabertura.

        Returns:
            Resposta 200 com os dados da reabertura alterada.
        """
        entrada = ReaberturaEntradaSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        reabertura = ServicoReabertura().alterar(
            codigo_uuid, entrada.validated_data, exigir_usuario(request)
        )
        return Response(ReaberturaDetalheSerializer(reabertura).data)
