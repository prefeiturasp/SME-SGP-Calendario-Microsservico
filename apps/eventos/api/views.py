"""Views HTTP do app eventos."""

from collections.abc import Generator
from contextlib import contextmanager
from typing import Any
from uuid import UUID

from drf_spectacular.openapi import AutoSchema
from drf_spectacular.utils import (
    OpenApiResponse,
    extend_schema,
)
from rest_framework import status
from rest_framework.parsers import JSONParser
from rest_framework.request import Request
from rest_framework.response import Response

from apps.abrangencia.conferencia import AbrangenciaEventos
from apps.abrangencia.services import abrangencia_do_usuario
from apps.core.api.schema import ERROS_DE_AUTENTICACAO_E_PERMISSAO
from apps.core.api.views import ViewAutenticadaComPermissao
from apps.core.excecoes import NegocioError
from apps.core.permissoes import exige_permissao
from apps.core.permissoes_novosgp import Permissao
from apps.core.serializers import ErroSerializer, RespostaErroSerializer
from apps.core.usuario_requisicao import exigir_usuario
from apps.eventos.api.exemplos import (
    EXEMPLOS_ALTERACAO,
    EXEMPLOS_CADASTRO,
    EXEMPLOS_EXCLUSAO,
)
from apps.eventos.api.responses_examples_docs import (
    _EXEMPLO_ALTERADO,
    _EXEMPLO_CADASTRO_INVALIDO,
    _EXEMPLO_DESCRICAO_OBRIGATORIA,
    _EXEMPLO_DETALHE,
    _EXEMPLO_JA_EXISTE,
    _EXEMPLO_LISTAGEM,
    _EXEMPLO_NAO_ENCONTRADO,
    _EXEMPLO_PAGINACAO_INVALIDA,
    _EXEMPLO_PARAMETROS_INVALIDOS,
    _EXEMPLO_POSSUI_EVENTOS,
    _PARAMETRO_CODIGO_UUID,
    _PARAMETRO_DIA,
    _PARAMETRO_MES,
)
from apps.eventos.constants import MENSAGEM_EVENTOS_EXCLUIDOS
from apps.eventos.erros import (
    CODIGO_TIPO_EVENTO_DESCRICAO_DUPLICADA,
    CODIGO_TIPO_EVENTO_EXCLUSAO_BLOQUEADA_POR_EVENTOS,
    CODIGO_TIPO_EVENTO_INVALIDO,
    CODIGO_TIPO_EVENTO_NAO_ENCONTRADO,
    CODIGO_TIPO_EVENTO_PARAMETROS_INVALIDOS,
)
from apps.eventos.exceptions import TipoEventoError
from apps.eventos.serializers import (
    EventoDetalheSerializer,
    EventoDoDiaSerializer,
    EventoEntradaSerializer,
    EventoPaginadoSerializer,
    ExclusaoEventosSerializer,
    FiltroEventosDoCalendarioSerializer,
    FiltroEventosDoDiaSerializer,
    FiltroEventosDoMesSerializer,
    FiltroEventoSerializer,
    ResultadoSerializer,
    TipoEventoCadastroSerializer,
    TipoEventoExcluirSerializer,
    TipoEventoFiltroSerializer,
    TipoEventoItemListaSerializer,
    TipoEventoListaSerializer,
    TiposDeEventoDoDiaSerializer,
)
from apps.eventos.services import ServicoEvento, ServicoTipoEvento

TAGS = ["Eventos"]
ERROS_DE_ESCRITA = {400: RespostaErroSerializer}


def _servico_com_abrangencia(request: Request) -> ServicoEvento:
    """Cria o serviço de eventos limitado à abrangência do usuário.

    Args:
        request: Requisição autenticada.

    Returns:
        Serviço que confere DRE e UE no perfil ativo.
    """
    return ServicoEvento(
        abrangencia=AbrangenciaEventos.do_usuario(request.user)
    )


class EventoListaView(ViewAutenticadaComPermissao):
    """Lista, cadastra e exclui eventos."""

    corpo_em_delete = True
    erros_detalhados = True

    @extend_schema(
        tags=TAGS,
        summary="Lista eventos",
        description=(
            "Lista os eventos de um calendário, com filtros e paginação. "
            "Sem DRE, traz só os eventos de toda a rede; com DRE, os da "
            "rede e da DRE; com UE, também os da UE. Perfis de UE que não "
            "são de gestão não veem eventos da DRE. DRE, UE ou calendário "
            "fora da abrangência respondem 403."
        ),
        operation_id="eventos_listar",
        parameters=[FiltroEventoSerializer],
        responses={
            **ERROS_DE_AUTENTICACAO_E_PERMISSAO,
            200: EventoPaginadoSerializer,
            400: RespostaErroSerializer,
            503: RespostaErroSerializer,
        },
    )
    @exige_permissao(Permissao.EVENTO_CONSULTA)
    def get(self, request: Request) -> Response:
        """Lista uma página de eventos.

        Args:
            request: Requisição HTTP com os filtros na query.

        Returns:
            Resposta 200 com a página de eventos.
        """
        filtro = FiltroEventoSerializer(data=request.query_params)
        filtro.is_valid(raise_exception=True)
        pagina = _servico_com_abrangencia(request).listar(
            filtro.validated_data
        )
        return Response(EventoPaginadoSerializer(pagina).data)

    @extend_schema(
        tags=TAGS,
        summary="Cadastra evento",
        description=(
            "Cadastra um evento depois de validá-lo. Quando a data precisa "
            "de confirmação, responde 602; repita o envio com a data "
            "confirmada. Com repetição, cria um evento para cada data e "
            "informa as datas recusadas; com calendários para copiar, "
            "informa o resultado de cada destino. O token Bearer identifica "
            "quem fez o cadastro. Só grava dentro da abrangência: nível DRE "
            "precisa informar a UE, e a UE precisa ser da DRE "
            "(UE_FORA_DA_DRE, 400). Feriado manual exige perfil de nível SME "
            "e móvel ativo do ano, com data no ano letivo, "
            "não letivo e sem DRE/UE. Duplicação é recusada com "
            "FERIADO_JA_CADASTRADO; dados inválidos retornam "
            "FERIADO_MANUAL_INVALIDO."
        ),
        operation_id="eventos_criar",
        request=EventoEntradaSerializer,
        examples=EXEMPLOS_CADASTRO,
        responses={
            **ERROS_DE_AUTENTICACAO_E_PERMISSAO,
            200: ResultadoSerializer(many=True),
            **ERROS_DE_ESCRITA,
            503: RespostaErroSerializer,
        },
    )
    @exige_permissao(Permissao.EVENTO_INCLUSAO)
    def post(self, request: Request) -> Response:
        """Cadastra um evento.

        Args:
            request: Requisição HTTP com os dados do evento.

        Returns:
            Resposta 200 com o resultado da operação.
        """
        entrada = EventoEntradaSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        resultado = _servico_com_abrangencia(request).criar(
            entrada.validated_data,
            usuario=exigir_usuario(request),
        )
        return Response(ResultadoSerializer(resultado, many=True).data)

    @extend_schema(
        tags=TAGS,
        summary="Exclui eventos",
        description=(
            "Exclui logicamente os eventos informados. Aceita um objeto "
            "com a lista de códigos UUID "
            '(``{"codigos_uuid": ["<uuid>", ...]}``) ou a própria lista. '
            "Não confere se outros eventos dependem dos "
            "excluídos. Feriados fixos e móveis não podem ser excluídos: "
            "um lote com feriado é integralmente recusado com o código "
            "FERIADO_NAO_PODE_SER_EXCLUIDO (400)."
        ),
        operation_id="eventos_excluir",
        request=ExclusaoEventosSerializer,
        examples=EXEMPLOS_EXCLUSAO,
        responses={
            **ERROS_DE_AUTENTICACAO_E_PERMISSAO,
            200: ResultadoSerializer(many=True),
            400: RespostaErroSerializer,
            404: RespostaErroSerializer,
            503: RespostaErroSerializer,
        },
    )
    @exige_permissao(Permissao.EVENTO_EXCLUSAO)
    def delete(self, request: Request) -> Response:
        """Exclui eventos em lote.

        Args:
            request: Requisição HTTP com os códigos UUID no corpo.

        Returns:
            Resposta 200 com o resultado da operação.
        """
        corpo: Any = request.data
        if isinstance(corpo, list):
            corpo = {"codigos_uuid": corpo}
        entrada = ExclusaoEventosSerializer(data=corpo)
        entrada.is_valid(raise_exception=True)
        _servico_com_abrangencia(request).excluir(
            entrada.validated_data["codigos_uuid"],
            usuario=exigir_usuario(request),
        )
        resultado = [{"mensagem": MENSAGEM_EVENTOS_EXCLUIDOS, "sucesso": True}]
        return Response(ResultadoSerializer(resultado, many=True).data)


class EventoDetalheView(ViewAutenticadaComPermissao):
    """Consulta e altera um evento."""

    erros_detalhados = True

    @extend_schema(
        tags=TAGS,
        summary="Consulta evento",
        description=(
            "Inclui pode_alterar e pode_excluir; "
            "feriados são somente consulta."
        ),
        operation_id="eventos_obter",
        responses={
            **ERROS_DE_AUTENTICACAO_E_PERMISSAO,
            200: EventoDetalheSerializer,
            404: RespostaErroSerializer,
            503: RespostaErroSerializer,
        },
    )
    @exige_permissao(Permissao.EVENTO_CONSULTA)
    def get(self, request: Request, codigo_uuid: UUID) -> Response:
        """Consulta um evento.

        Args:
            request: Requisição HTTP.
            codigo_uuid: Código UUID do evento.

        Returns:
            Resposta 200 com os dados do evento.
        """
        evento = _servico_com_abrangencia(request).obter(codigo_uuid)
        return Response(EventoDetalheSerializer(evento).data)

    @extend_schema(
        tags=TAGS,
        summary="Altera evento",
        description=(
            "Altera um evento depois de validá-lo, com as mesmas regras do "
            "cadastro; quando a data precisa de confirmação, responde 602 "
            "com o mesmo formato de erro. Recusa evento em aprovação ou de "
            "tipo somente leitura. Com a série completa, repassa a "
            "alteração aos eventos seguintes. Com calendários para copiar, "
            "cadastra uma cópia em cada um e informa o resultado de cada "
            "destino. O token Bearer identifica quem fez a alteração."
        ),
        operation_id="eventos_alterar",
        request=EventoEntradaSerializer,
        examples=EXEMPLOS_ALTERACAO,
        responses={
            **ERROS_DE_AUTENTICACAO_E_PERMISSAO,
            200: ResultadoSerializer(many=True),
            404: RespostaErroSerializer,
            503: RespostaErroSerializer,
            **ERROS_DE_ESCRITA,
        },
    )
    @exige_permissao(Permissao.EVENTO_ALTERACAO)
    def put(self, request: Request, codigo_uuid: UUID) -> Response:
        """Altera um evento.

        Args:
            request: Requisição HTTP com os novos dados.
            codigo_uuid: Código UUID do evento.

        Returns:
            Resposta 200 com o resultado da operação.
        """
        entrada = EventoEntradaSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        resultado = _servico_com_abrangencia(request).alterar(
            codigo_uuid,
            entrada.validated_data,
            usuario=exigir_usuario(request),
        )
        return Response(ResultadoSerializer(resultado, many=True).data)


_TAG_TIPOS_EVENTO = ["Tipos de Evento"]


_STATUS_POR_CODIGO = {
    CODIGO_TIPO_EVENTO_NAO_ENCONTRADO: status.HTTP_404_NOT_FOUND,
    CODIGO_TIPO_EVENTO_DESCRICAO_DUPLICADA: status.HTTP_409_CONFLICT,
    CODIGO_TIPO_EVENTO_EXCLUSAO_BLOQUEADA_POR_EVENTOS: (
        status.HTTP_409_CONFLICT
    ),
}


@contextmanager
def _traduzir_erro_do_servico() -> Generator[None]:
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


class TiposDoMesView(ViewAutenticadaComPermissao):
    """Lista os tipos de evento de cada dia do mês."""

    erros_detalhados = True

    @extend_schema(
        tags=TAGS,
        summary="Lista os tipos de evento por dia do mês",
        description=(
            "Lista os dias do mês que têm evento, com os tipos de evento de "
            "cada dia. Sem DRE, traz os eventos da SME; com DRE, inclui os "
            "da DRE; com UE, inclui também os da UE. Com `evento_sme` falso, "
            "os eventos da SME saem da lista. A UE exige a DRE, e as duas "
            "precisam estar na abrangência do usuário."
        ),
        operation_id="eventos_tipos_do_mes",
        parameters=[_PARAMETRO_MES, FiltroEventosDoCalendarioSerializer],
        responses={
            **ERROS_DE_AUTENTICACAO_E_PERMISSAO,
            200: TiposDeEventoDoDiaSerializer(many=True),
            400: RespostaErroSerializer,
            404: RespostaErroSerializer,
        },
    )
    @exige_permissao(Permissao.EVENTO_CONSULTA)
    def get(self, request: Request, mes: int) -> Response:
        """Lista os tipos de evento por dia do mês.

        Args:
            request: Requisição HTTP com o calendário, a DRE e a UE na query.
            mes: Mês consultado.

        Returns:
            Resposta 200 com os dias e seus tipos de evento.
        """
        filtro = FiltroEventosDoMesSerializer(
            data={**request.query_params.dict(), "mes": mes}
        )
        filtro.is_valid(raise_exception=True)
        dias = ServicoEvento().listar_tipos_do_mes(
            filtro.validated_data,
            exigir_usuario(request),
            abrangencia_do_usuario(request.user),
        )
        return Response(TiposDeEventoDoDiaSerializer(dias, many=True).data)


class EventosDoDiaView(ViewAutenticadaComPermissao):
    """Lista os eventos de um dia do calendário."""

    erros_detalhados = True

    @extend_schema(
        tags=TAGS,
        summary="Lista os eventos do dia",
        description=(
            "Lista os eventos do dia, com a DRE e a UE de cada um. Sem DRE, "
            "traz os eventos da SME; com DRE, inclui os da DRE; com UE, "
            "inclui também os da UE. Com `evento_sme` falso, os eventos da "
            "SME saem da lista. A data precisa existir no ano letivo do "
            "calendário. A UE exige a DRE, e as duas precisam estar na "
            "abrangência do usuário."
        ),
        operation_id="eventos_do_dia",
        parameters=[
            _PARAMETRO_MES,
            _PARAMETRO_DIA,
            FiltroEventosDoCalendarioSerializer,
        ],
        responses={
            **ERROS_DE_AUTENTICACAO_E_PERMISSAO,
            200: EventoDoDiaSerializer(many=True),
            400: RespostaErroSerializer,
            404: RespostaErroSerializer,
            503: RespostaErroSerializer,
        },
    )
    @exige_permissao(Permissao.EVENTO_CONSULTA)
    def get(self, request: Request, mes: int, dia: int) -> Response:
        """Lista os eventos do dia.

        Args:
            request: Requisição HTTP com o calendário, a DRE e a UE na query.
            mes: Mês consultado.
            dia: Dia consultado.

        Returns:
            Resposta 200 com os eventos do dia.
        """
        filtro = FiltroEventosDoDiaSerializer(
            data={**request.query_params.dict(), "mes": mes, "dia": dia}
        )
        filtro.is_valid(raise_exception=True)
        eventos = ServicoEvento().listar_eventos_do_dia(
            filtro.validated_data,
            exigir_usuario(request),
            abrangencia_do_usuario(request.user),
        )
        return Response(EventoDoDiaSerializer(eventos, many=True).data)


class TiposDeEventoView(ViewAutenticadaComPermissao):
    """Lista e cadastra tipos de evento."""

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
            **ERROS_DE_AUTENTICACAO_E_PERMISSAO,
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
    )
    @exige_permissao(
        Permissao.TIPO_EVENTO_CONSULTA,
        Permissao.EVENTO_CONSULTA,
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

        with _traduzir_erro_do_servico():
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
            **ERROS_DE_AUTENTICACAO_E_PERMISSAO,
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
    )
    @exige_permissao(Permissao.TIPO_EVENTO_INCLUSAO)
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
                dados=serializer.validated_data,
                usuario=exigir_usuario(request),
            )

        resposta = TipoEventoItemListaSerializer(dados)

        return Response(
            resposta.data,
            status=status.HTTP_201_CREATED,
        )


class TipoEventoDetalheView(ViewAutenticadaComPermissao):
    """Consulta e altera um tipo de evento pelo UUID."""

    @extend_schema(
        tags=_TAG_TIPOS_EVENTO,
        summary="Obter tipo de evento por código UUID",
        description=(
            "Busca um tipo de evento não excluíod, com auditoria e pelo "
            "código UUID."
        ),
        parameters=[_PARAMETRO_CODIGO_UUID],
        responses={
            **ERROS_DE_AUTENTICACAO_E_PERMISSAO,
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
    )
    @exige_permissao(
        Permissao.TIPO_EVENTO_CONSULTA,
        Permissao.EVENTO_CONSULTA,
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
            **ERROS_DE_AUTENTICACAO_E_PERMISSAO,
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
    )
    @exige_permissao(Permissao.TIPO_EVENTO_ALTERACAO)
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
                dados=serializer.validated_data,
                codigo_uuid=codigo_uuid,
                usuario=exigir_usuario(request),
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


class TiposDeEventoExcluirView(ViewAutenticadaComPermissao):
    """Exclusão lógica de tipos de evento."""

    schema = _EsquemaDeleteComCorpo()
    parser_classes = [JSONParser]

    @extend_schema(
        tags=_TAG_TIPOS_EVENTO,
        summary="Excluir tipos de evento",
        description=(
            "Exclui logicamente um ou mais tipos de evento a partir da lista "
            "de códigos UUID enviada no corpo da requisição."
        ),
        request=TipoEventoExcluirSerializer,
        responses={
            **ERROS_DE_AUTENTICACAO_E_PERMISSAO,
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
    )
    @exige_permissao(Permissao.TIPO_EVENTO_EXCLUSAO)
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
                codigos_uuid=serializer.validated_data["codigos_uuid"],
                usuario=exigir_usuario(request),
            )

        return Response(status=status.HTTP_204_NO_CONTENT)
