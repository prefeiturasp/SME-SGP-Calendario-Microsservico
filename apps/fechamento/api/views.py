"""Views HTTP do app fechamento."""

from collections.abc import Iterator
from contextlib import contextmanager
from uuid import UUID

from drf_spectacular.utils import (
    OpenApiExample,
    OpenApiResponse,
    extend_schema,
)
from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response

from apps.abrangencia.conferencia import ConferenciaAbrangencia
from apps.core.api.schema import ERROS_DE_AUTENTICACAO_E_PERMISSAO
from apps.core.api.views import ViewAutenticadaComPermissao
from apps.core.excecoes import NegocioError
from apps.core.permissoes import exige_permissao
from apps.core.permissoes_novosgp import Permissao
from apps.core.serializers import ErroSerializer, RespostaErroSerializer
from apps.core.usuario_requisicao import exigir_usuario
from apps.fechamento.erros import (
    MENSAGEM_REABERTURA_FORA_DA_ABRANGENCIA,
    PERIODO_FECHAMENTO_CALENDARIO_NAO_ENCONTRADO,
    PERIODO_FECHAMENTO_PERIODOS_NAO_ENCONTRADOS,
    PeriodoFechamentoError,
)
from apps.fechamento.serializers import (
    ExclusaoReaberturasSerializer,
    FiltroListagemSerializer,
    ParametrosPeriodoFechamentoSerializer,
    PeriodoFechamentoEntradaSerializer,
    PeriodoFechamentoSaidaSerializer,
    ReaberturaDetalheSerializer,
    ReaberturaEntradaSerializer,
    ReaberturaPaginadaSerializer,
)
from apps.fechamento.services import (
    ServicoPeriodoFechamento,
    ServicoReabertura,
)

TAGS = ["Reaberturas"]
DESCRICAO_ABRANGENCIA = (
    " O escopo precisa estar na abrangência do perfil ativo, com os "
    "vínculos atuais e os históricos: fora dela, responde 403; sem "
    "resposta do MS-Abrangência, 503."
)


def _servico_reabertura(request: Request) -> ServicoReabertura:
    """Cria o serviço com a abrangência do usuário da requisição.

    Args:
        request: Requisição autenticada pelo token do NOVO-SGP.

    Returns:
        Serviço que confere a abrangência do usuário.
    """
    return ServicoReabertura(
        abrangencia=ConferenciaAbrangencia.do_usuario(
            request.user, MENSAGEM_REABERTURA_FORA_DA_ABRANGENCIA
        )
    )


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
            + DESCRICAO_ABRANGENCIA
        ),
        operation_id="reaberturas_listar",
        parameters=[FiltroListagemSerializer],
        responses={
            **ERROS_DE_AUTENTICACAO_E_PERMISSAO,
            200: ReaberturaPaginadaSerializer,
            400: RespostaErroSerializer,
            404: RespostaErroSerializer,
            503: RespostaErroSerializer,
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
        pagina = _servico_reabertura(request).listar(filtro.validated_data)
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
            + DESCRICAO_ABRANGENCIA
        ),
        operation_id="reaberturas_cadastrar",
        request=ReaberturaEntradaSerializer,
        responses={
            **ERROS_DE_AUTENTICACAO_E_PERMISSAO,
            201: ReaberturaDetalheSerializer,
            400: RespostaErroSerializer,
            404: RespostaErroSerializer,
            503: RespostaErroSerializer,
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
        reabertura = _servico_reabertura(request).cadastrar(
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
            "Exclui logicamente as reaberturas informadas. O lote não é "
            "excluído se algum código não for de uma reabertura ativa "
            "ou estiver fora da abrangência." + DESCRICAO_ABRANGENCIA
        ),
        operation_id="reaberturas_excluir",
        request=ExclusaoReaberturasSerializer,
        responses={
            **ERROS_DE_AUTENTICACAO_E_PERMISSAO,
            204: OpenApiResponse(description="Reaberturas excluídas."),
            400: RespostaErroSerializer,
            503: RespostaErroSerializer,
        },
    )
    @exige_permissao(Permissao.PERIODO_FECHAMENTO_REABERTURA_EXCLUSAO)
    def delete(self, request: Request) -> Response:
        """Exclui reaberturas em lote.

        Args:
            request: Requisição HTTP com os códigos UUID no corpo.

        Returns:
            Resposta 204, sem corpo.
        """
        entrada = ExclusaoReaberturasSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        _servico_reabertura(request).excluir(
            entrada.validated_data["codigos_uuid"], exigir_usuario(request)
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


class ReaberturaDetalheView(ViewAutenticadaComPermissao):
    """Consulta e altera uma reabertura de fechamento."""

    erros_detalhados = True

    @extend_schema(
        tags=TAGS,
        summary="Consulta reabertura",
        description=DESCRICAO_ABRANGENCIA.strip(),
        operation_id="reaberturas_obter",
        responses={
            **ERROS_DE_AUTENTICACAO_E_PERMISSAO,
            200: ReaberturaDetalheSerializer,
            404: RespostaErroSerializer,
            503: RespostaErroSerializer,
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
        reabertura = _servico_reabertura(request).obter(codigo_uuid)
        return Response(ReaberturaDetalheSerializer(reabertura).data)

    @extend_schema(
        tags=TAGS,
        summary="Altera reabertura",
        description=(
            "Altera descrição, período, escopo e bimestres. O calendário "
            "não muda: informe o calendário atual da reabertura. Aplica as "
            "mesmas regras do cadastro, no escopo atual e no novo."
            + DESCRICAO_ABRANGENCIA
        ),
        operation_id="reaberturas_alterar",
        request=ReaberturaEntradaSerializer,
        responses={
            **ERROS_DE_AUTENTICACAO_E_PERMISSAO,
            200: ReaberturaDetalheSerializer,
            400: RespostaErroSerializer,
            404: RespostaErroSerializer,
            503: RespostaErroSerializer,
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
        reabertura = _servico_reabertura(request).alterar(
            codigo_uuid, entrada.validated_data, exigir_usuario(request)
        )
        return Response(ReaberturaDetalheSerializer(reabertura).data)


_STATUS = {
    PERIODO_FECHAMENTO_CALENDARIO_NAO_ENCONTRADO: 404,
    PERIODO_FECHAMENTO_PERIODOS_NAO_ENCONTRADOS: 404,
}

ERROS_VALIDACAO_FECHAMENTO = [
    OpenApiExample(
        "Aplicação inválida",
        value={
            "codigo": "PERIODO_FECHAMENTO_APLICACAO_INVALIDA",
            "mensagens": ["Aplicação inválida para o período de fechamento."],
        },
        response_only=True,
    ),
    OpenApiExample(
        "Bimestre ausente",
        value={
            "codigo": "PERIODO_FECHAMENTO_BIMESTRES_AUSENTES",
            "mensagens": [
                "Devem ser informados todos os períodos escolares do "
                "calendário."
            ],
        },
        response_only=True,
    ),
    OpenApiExample(
        "Bimestre duplicado",
        value={
            "codigo": "PERIODO_FECHAMENTO_BIMESTRES_DUPLICADOS",
            "mensagens": [
                "O período escolar não pode ser informado mais de uma vez."
            ],
        },
        response_only=True,
    ),
    OpenApiExample(
        "Períodos escolares inconsistentes",
        value={
            "codigo": "PERIODO_FECHAMENTO_PERIODOS_INCONSISTENTES",
            "mensagens": [
                "Os períodos escolares do calendário estão incompletos ou "
                "duplicados."
            ],
        },
        response_only=True,
    ),
    OpenApiExample(
        "Período escolar inválido",
        value={
            "codigo": "PERIODO_FECHAMENTO_PERIODO_INVALIDO",
            "mensagens": [
                "O período escolar informado não pertence ao tipo de "
                "calendário."
            ],
        },
        response_only=True,
    ),
    OpenApiExample(
        "Datas inválidas",
        value={
            "codigo": "PERIODO_FECHAMENTO_DATAS_INVALIDAS",
            "mensagens": [
                "A data de início do fechamento deve ser menor que a data "
                "final."
            ],
        },
        response_only=True,
    ),
    OpenApiExample(
        "Datas sobrepostas",
        value={
            "codigo": "PERIODO_FECHAMENTO_PERIODOS_CONCOMITANTES",
            "mensagens": [
                "Os períodos de fechamento do calendário não podem se "
                "sobrepor."
            ],
        },
        response_only=True,
    ),
    OpenApiExample(
        "Tipo de evento ausente",
        value={
            "codigo": "PERIODO_FECHAMENTO_TIPO_EVENTO_NAO_ENCONTRADO",
            "mensagens": [
                "Tipo de evento de fechamento de bimestre não encontrado."
            ],
        },
        response_only=True,
    ),
]

ERROS_NAO_ENCONTRADO_FECHAMENTO = [
    OpenApiExample(
        "Calendário não encontrado",
        value={
            "codigo": "PERIODO_FECHAMENTO_CALENDARIO_NAO_ENCONTRADO",
            "mensagens": ["Tipo de calendário não encontrado."],
        },
        response_only=True,
    ),
    OpenApiExample(
        "Períodos não encontrados",
        value={
            "codigo": "PERIODO_FECHAMENTO_PERIODOS_NAO_ENCONTRADOS",
            "mensagens": ["Período escolar não encontrado."],
        },
        response_only=True,
    ),
]


@contextmanager
def _traduzir_erro() -> Iterator[None]:
    """Converte erros do domínio para o contrato HTTP da API."""
    try:
        yield
    except PeriodoFechamentoError as erro:
        raise NegocioError(
            erro.mensagem,
            erro.codigo,
            _STATUS.get(erro.codigo, 400),
        ) from erro


class PeriodosFechamentosAberturasView(ViewAutenticadaComPermissao):
    """Consulta e salva a configuração de fechamento de um calendário."""

    @extend_schema(
        tags=["Períodos de fechamento"],
        summary="Consultar períodos de fechamento e abertura",
        description=(
            "Retorna 4 bimestres para calendário anual e 2 para semestral. "
            "Sem fechamento cadastrado, usa as datas dos períodos escolares."
        ),
        operation_id="periodos_fechamentos_aberturas_consultar",
        parameters=[ParametrosPeriodoFechamentoSerializer],
        responses={
            **ERROS_DE_AUTENTICACAO_E_PERMISSAO,
            200: PeriodoFechamentoSaidaSerializer,
            400: OpenApiResponse(
                response=ErroSerializer,
                description="Parâmetros ou períodos inválidos.",
                examples=ERROS_VALIDACAO_FECHAMENTO,
            ),
            404: OpenApiResponse(
                response=ErroSerializer,
                description="Calendário ou períodos escolares ausentes.",
                examples=ERROS_NAO_ENCONTRADO_FECHAMENTO,
            ),
        },
    )
    @exige_permissao(Permissao.PERIODO_FECHAMENTO_ABERTURA_CONSULTA)
    def get(self, request: Request) -> Response:
        """Retorna o fechamento ou datas iniciais dos períodos escolares."""
        parametros = ParametrosPeriodoFechamentoSerializer(
            data=request.query_params
        )
        parametros.is_valid(raise_exception=True)
        usuario = exigir_usuario(request)
        with _traduzir_erro():
            dados = ServicoPeriodoFechamento().consultar(
                tipo_calendario_uuid=parametros.validated_data[
                    "tipoCalendarioId"
                ],
                aplicacao=parametros.validated_data.get("aplicacao"),
                usuario=usuario,
            )
        return Response(PeriodoFechamentoSaidaSerializer(dados).data)

    @extend_schema(
        tags=["Períodos de fechamento"],
        summary="Cadastrar ou alterar períodos de fechamento e abertura",
        description=(
            "Salva todos os bimestres em uma única transação e sincroniza "
            "os eventos de fechamento da rede."
        ),
        operation_id="periodos_fechamentos_aberturas_salvar",
        request=PeriodoFechamentoEntradaSerializer,
        responses={
            **ERROS_DE_AUTENTICACAO_E_PERMISSAO,
            200: OpenApiResponse(description="Fechamento salvo."),
            400: OpenApiResponse(
                response=ErroSerializer,
                description="Bimestres ou datas inválidos.",
                examples=ERROS_VALIDACAO_FECHAMENTO,
            ),
            404: OpenApiResponse(
                response=ErroSerializer,
                description="Calendário ou períodos escolares ausentes.",
                examples=ERROS_NAO_ENCONTRADO_FECHAMENTO,
            ),
        },
    )
    @exige_permissao(
        Permissao.PERIODO_FECHAMENTO_ABERTURA_INCLUSAO,
        Permissao.PERIODO_FECHAMENTO_ABERTURA_ALTERACAO,
    )
    def post(self, request: Request) -> Response:
        """Insere ou altera o fechamento do calendário e da aplicação."""
        entrada = PeriodoFechamentoEntradaSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        usuario = exigir_usuario(request)

        with _traduzir_erro():
            ServicoPeriodoFechamento().salvar(
                entrada.validated_data,
                usuario,
            )
        return Response(status=status.HTTP_200_OK)
