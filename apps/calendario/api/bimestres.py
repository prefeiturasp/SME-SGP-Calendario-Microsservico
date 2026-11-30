"""Consulta, cadastro e alteração de bimestres pela API."""

from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from uuid import UUID

from django.urls import reverse
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework.permissions import BasePermission, IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.calendario.erros import (
    BIMESTRES_INVALIDOS,
    CODIGO_NAO_ENCONTRADO,
    PERIODOS_JA_CADASTRADOS,
    PERIODOS_NAO_CADASTRADOS,
)
from apps.calendario.serializers import (
    ErroPeriodoEscolarSerializer,
    PeriodosEscolaresEntradaSerializer,
    PeriodosEscolaresSaidaSerializer,
)
from apps.calendario.services import ServicoPeriodoEscolar
from apps.core.auditoria import UsuarioAuditoria
from apps.core.excecoes import ErroDominio, NegocioError
from apps.core.usuario_requisicao import obter_usuario

_STATUS = {
    CODIGO_NAO_ENCONTRADO: 404,
    PERIODOS_JA_CADASTRADOS: 409,
    PERIODOS_NAO_CADASTRADOS: 409,
    "PERIODOS_ESCOLARES_INCONSISTENTES": 409,
}
_RESPOSTAS_ERRO = {
    codigo: ErroPeriodoEscolarSerializer
    for codigo in (400, 401, 403, 404, 409)
}
_PARAMETROS = [
    OpenApiParameter(
        "tipo_calendario_uuid",
        OpenApiTypes.UUID,
        OpenApiParameter.PATH,
        description=(
            "UUID do tipo de calendário cujos bimestres serão "
            "consultados ou gravados."
        ),
        required=True,
    ),
    OpenApiParameter(
        "X-Usuario-Permissoes",
        str,
        OpenApiParameter.HEADER,
        description="Permissões validadas pelo BFF: PE_C, PE_I, PE_A.",
        required=True,
    ),
    OpenApiParameter(
        "X-Usuario-Nome",
        str,
        OpenApiParameter.HEADER,
        description="Nome validado pelo BFF; obrigatório no POST e PUT.",
    ),
    OpenApiParameter(
        "X-Usuario-RF",
        str,
        OpenApiParameter.HEADER,
        description="RF validado pelo BFF; obrigatório no POST e PUT.",
    ),
]


class PermissaoBimestres(BasePermission):
    """Verifica as permissões do usuário informadas pelo BFF.

    A API Key autentica o BFF, que deve validar o usuário e substituir
    os headers de contexto antes de encaminhar a requisição.
    """

    message = "Usuário sem permissão para esta operação de períodos escolares."
    code = "ACESSO_NEGADO"

    def has_permission(self, request: Request, view: APIView) -> bool:
        """Exige consulta e a permissão de cadastro ou alteração."""
        permissoes = {
            item.strip()
            for item in request.headers.get("X-Usuario-Permissoes", "").split(
                ","
            )
        }
        exigida = {"POST": "PE_I", "PUT": "PE_A"}.get(
            request.method or "GET", "PE_C"
        )
        return {"PE_C", exigida}.issubset(permissoes)


@contextmanager
def _traduzir_erro() -> Iterator[None]:
    """Adapta os erros do serviço para a resposta da API."""
    try:
        yield
    except ErroDominio as erro:
        detalhes = [
            dict(item) for item in erro.detalhes if isinstance(item, Mapping)
        ]
        mensagens = [str(item["mensagem"]) for item in detalhes]
        raise NegocioError(
            mensagens or erro.mensagem,
            erro.codigo,
            _STATUS.get(erro.codigo, 400),
            detalhes=detalhes,
        ) from erro


def _detalhar_entrada(
    erros: object, dados: object, caminho: tuple[str | int, ...] = ()
) -> list[dict[str, object]]:
    """Identifica o bimestre e o campo de cada erro de entrada."""
    if isinstance(erros, Mapping):
        return [
            detalhe
            for campo, valor in erros.items()
            for detalhe in _detalhar_entrada(
                valor,
                dados,
                (*caminho, campo if isinstance(campo, int) else str(campo)),
            )
        ]
    if isinstance(erros, list):
        return [
            detalhe
            for indice, valor in enumerate(erros)
            for detalhe in _detalhar_entrada(
                valor,
                dados,
                (*caminho, indice) if isinstance(valor, Mapping) else caminho,
            )
        ]
    bimestre = None
    if (
        len(caminho) > 1
        and isinstance(caminho[1], int)
        and isinstance(dados, Mapping)
    ):
        periodos = dados.get("periodos")
        if isinstance(periodos, list) and caminho[1] < len(periodos):
            item = periodos[caminho[1]]
            if isinstance(item, Mapping) and type(item.get("bimestre")) is int:
                bimestre = item["bimestre"]
    return [
        {
            "codigo": "CAMPO_INVALIDO",
            "mensagem": str(erros),
            "bimestre": bimestre,
            "campo": str(caminho[-1]),
            "bimestre_relacionado": None,
        }
    ]


def _usuario(request: Request) -> UsuarioAuditoria:
    """Lê o nome e o RF do contexto validado pelo BFF."""
    usuario = obter_usuario(request)
    if (
        usuario is None
        or not usuario.nome
        or len(usuario.nome) > 200
        or len(usuario.rf) > 200
    ):
        raise NegocioError(
            "Informe nome e RF válidos no contexto do usuário.",
            "USUARIO_AUDITORIA_INVALIDO",
        )
    return usuario


@extend_schema(
    tags=["Bimestres"],
    parameters=_PARAMETROS,
)
class BimestresView(APIView):
    """Endpoints de consulta, cadastro e alteração de bimestres."""

    permission_classes = [IsAuthenticated, PermissaoBimestres]

    @extend_schema(
        summary="Consultar bimestres do calendário",
        operation_id="bimestres_consultar",
        responses={**_RESPOSTAS_ERRO, 200: PeriodosEscolaresSaidaSerializer},
    )
    def get(self, request: Request, tipo_calendario_uuid: UUID) -> Response:
        """Retorna os bimestres, com datas nulas quando não há cadastro."""
        with _traduzir_erro():
            dados = ServicoPeriodoEscolar().consultar(tipo_calendario_uuid)
        return Response(PeriodosEscolaresSaidaSerializer(dados).data)

    @extend_schema(
        summary="Cadastrar bimestres do calendário",
        operation_id="bimestres_cadastrar",
        request=PeriodosEscolaresEntradaSerializer,
        responses={**_RESPOSTAS_ERRO, 201: PeriodosEscolaresSaidaSerializer},
    )
    def post(self, request: Request, tipo_calendario_uuid: UUID) -> Response:
        """Cadastra os bimestres do calendário."""
        return self._salvar(request, tipo_calendario_uuid, alterar=False)

    @extend_schema(
        summary="Alterar bimestres do calendário",
        operation_id="bimestres_alterar",
        request=PeriodosEscolaresEntradaSerializer,
        responses={**_RESPOSTAS_ERRO, 200: PeriodosEscolaresSaidaSerializer},
    )
    def put(self, request: Request, tipo_calendario_uuid: UUID) -> Response:
        """Atualiza as datas dos bimestres em uma única operação."""
        return self._salvar(request, tipo_calendario_uuid, alterar=True)

    def _salvar(
        self, request: Request, tipo_calendario_uuid: UUID, *, alterar: bool
    ) -> Response:
        """Valida a requisição e chama o cadastro ou a alteração."""
        entrada = PeriodosEscolaresEntradaSerializer(data=request.data)
        if not entrada.is_valid():
            detalhes = _detalhar_entrada(entrada.errors, request.data)
            raise NegocioError(
                [str(item["mensagem"]) for item in detalhes],
                BIMESTRES_INVALIDOS,
                detalhes=detalhes,
            )
        usuario = _usuario(request)
        servico = ServicoPeriodoEscolar()
        with _traduzir_erro():
            operacao = servico.alterar if alterar else servico.cadastrar
            dados = operacao(
                tipo_calendario_uuid, entrada.obter_bimestres(), usuario
            )
        cabecalhos = (
            {}
            if alterar
            else {
                "Location": reverse(
                    "bimestres-calendario",
                    kwargs={"tipo_calendario_uuid": tipo_calendario_uuid},
                )
            }
        )
        return Response(
            PeriodosEscolaresSaidaSerializer(dados).data,
            status=200 if alterar else 201,
            headers=cabecalhos,
        )
