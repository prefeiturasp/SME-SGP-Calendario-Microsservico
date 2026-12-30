"""Serializers do app eventos: validam entrada e formatam saída."""

from typing import Any, Final

from rest_framework import serializers

from apps.core.constants import Mes
from apps.core.serializers import (
    MENSAGEM_UE_SEM_DRE,
    FiltroDreUeSerializer,
    FiltroPaginacaoSerializer,
    RespostaPaginadaSerializer,
)
from apps.eventos.constants import (
    DIA_MAXIMO_DO_MES,
    TAMANHO_MAXIMO_DESCRICAO,
    TAMANHO_MAXIMO_EXCLUSAO_EM_LOTE,
    TAMANHO_MAXIMO_NOME,
    TAMANHO_MAXIMO_TIPO_EVENTO_DESCRICAO,
    TIPO_EVENTO_LETIVO,
    TIPO_EVENTO_LOCAL_OCORRENCIA_CHOICES,
    TIPO_EVENTO_TIPO_DATA,
    PadraoRecorrencia,
    PadraoRecorrenciaMensal,
)
from apps.eventos.models import EventoTipo

TAMANHO_MAXIMO_CODIGO = 20
AJUDA_TIPO_EVENTO: Final = "Tipo do evento."
AJUDA_CALENDARIO: Final = "Calendário."
AJUDA_NOME_EVENTO: Final = "Nome do evento."
AJUDA_CODIGO_UUID_EVENTO: Final = "Código UUID do evento."
AJUDA_CALENDARIO_UUID: Final = "Código UUID do calendário."
FORMATO_DATA_HORA: Final = "%Y-%m-%dT%H:%M:%S"
MENSAGEM_CALENDARIO_OBRIGATORIO: Final = "Informe o calendário."


def _exigir_calendario(attrs: dict[str, Any]) -> None:
    """Confere se o calendário veio pela chave ou pelo código UUID.

    Args:
        attrs: Valores já validados campo a campo.

    Raises:
        ValidationError: Quando nenhum dos dois foi informado.
    """
    if (
        attrs.get("tipo_calendario_id") is None
        and attrs.get("tipo_calendario_uuid") is None
    ):
        raise serializers.ValidationError(
            {"tipo_calendario_uuid": MENSAGEM_CALENDARIO_OBRIGATORIO}
        )


class FiltroEventoSerializer(FiltroPaginacaoSerializer):
    """Critérios de busca da lista de eventos, com a paginação."""

    tipo_calendario_id = serializers.IntegerField(
        required=False,
        help_text="Calendário dos eventos; ou informe o código UUID.",
    )
    tipo_calendario_uuid = serializers.UUIDField(
        required=False,
        help_text="Código UUID do calendário dos eventos.",
    )
    dre_id = serializers.CharField(
        required=False,
        allow_blank=True,
        help_text="Código da DRE; vazio traz só os eventos de toda a rede.",
    )
    ue_id = serializers.CharField(
        required=False,
        allow_blank=True,
        help_text="Código da UE; exige a DRE.",
    )
    tipo_evento_id = serializers.IntegerField(
        required=False, help_text=AJUDA_TIPO_EVENTO
    )
    nome_evento = serializers.CharField(
        required=False,
        allow_blank=True,
        help_text="Trecho do nome, sem diferenciar maiúsculas.",
    )
    data_inicio = serializers.DateField(
        required=False, help_text="Início do período, no formato AAAA-MM-DD."
    )
    data_fim = serializers.DateField(
        required=False, help_text="Fim do período, no formato AAAA-MM-DD."
    )
    eh_eventos_toda_rede = serializers.BooleanField(
        required=False,
        help_text="Traz só eventos sem DRE e sem UE.",
    )

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        """Confere se o período informado é coerente.

        Args:
            attrs: Valores já validados campo a campo.

        Returns:
            Os mesmos valores.

        Raises:
            ValidationError: Quando falta o calendário, a UE vem sem a DRE
                ou a data final é anterior à inicial.
        """
        _exigir_calendario(attrs)
        if attrs.get("ue_id") and not attrs.get("dre_id"):
            raise serializers.ValidationError({"dre_id": MENSAGEM_UE_SEM_DRE})
        inicio = attrs.get("data_inicio")
        fim = attrs.get("data_fim")
        if inicio and fim and fim < inicio:
            raise serializers.ValidationError(
                {"data_fim": "A data final não pode ser anterior à inicial."}
            )
        return attrs


class EventoTipoResumoSerializer(serializers.Serializer):
    """Tipo do evento mostrado na lista."""

    id = serializers.IntegerField(help_text="Identificador do tipo.")
    descricao = serializers.CharField(help_text="Nome do tipo.")


class EventoListaSerializer(serializers.Serializer):
    """Evento como aparece na lista."""

    id = serializers.IntegerField(help_text="Identificador do evento.")
    codigo_uuid = serializers.UUIDField(help_text=AJUDA_CODIGO_UUID_EVENTO)
    tipo_calendario_id = serializers.IntegerField(help_text=AJUDA_CALENDARIO)
    tipo_calendario_uuid = serializers.UUIDField(
        help_text=AJUDA_CALENDARIO_UUID
    )
    nome = serializers.CharField(help_text=AJUDA_NOME_EVENTO)
    pode_excluir = serializers.BooleanField(
        help_text="Falso para feriados, inclusive móveis e manuais."
    )
    pode_alterar_excluir_por_perfil_abrangencia = serializers.BooleanField(
        help_text="Se a abrangência do perfil permite alterar e excluir."
    )
    tipo_evento = EventoTipoResumoSerializer(help_text=AJUDA_TIPO_EVENTO)
    dre_id = serializers.CharField(
        allow_null=True, help_text="Código da DRE; nulo para toda a rede."
    )
    ue_id = serializers.CharField(
        allow_null=True, help_text="Código da UE; nulo quando não é de UE."
    )
    descricao_dre_ue = serializers.CharField(
        allow_null=True, help_text="Nome da UE ou, sem UE, da DRE."
    )
    status = serializers.IntegerField(
        help_text="Situação: 1 aprovado, 2 aguardando aprovação, 3 recusado."
    )
    criado_por = serializers.CharField(
        allow_null=True, help_text="Nome de quem cadastrou."
    )
    criado_rf = serializers.CharField(
        allow_null=True, help_text="RF de quem cadastrou."
    )
    criado_em = serializers.DateTimeField(help_text="Data do cadastro.")
    data_inicio = serializers.DateField(help_text="Primeiro dia do evento.")
    data_fim = serializers.DateField(
        allow_null=True, help_text="Último dia do evento."
    )


class EventoPaginadoSerializer(serializers.Serializer):
    """Página de eventos."""

    itens = EventoListaSerializer(
        many=True, help_text="Eventos da página atual."
    )
    tamanho_pagina = serializers.IntegerField(
        help_text="Quantidade máxima de itens da página."
    )
    total_itens = serializers.IntegerField(
        help_text="Quantidade total de eventos encontrados."
    )
    pagina_atual = serializers.IntegerField(
        help_text="Número da página, iniciado em 1."
    )


class FiltroEventosDoCalendarioSerializer(FiltroDreUeSerializer):
    """Calendário, DRE e UE de uma consulta de eventos por data."""

    tipo_calendario_uuid = serializers.UUIDField(
        help_text=AJUDA_CALENDARIO_UUID
    )
    evento_sme = serializers.BooleanField(
        required=False,
        default=True,
        help_text="Inclui os eventos da SME.",
    )


class FiltroEventosDoMesSerializer(FiltroEventosDoCalendarioSerializer):
    """Mês e filtros da consulta de tipos de evento por dia."""

    mes = serializers.ChoiceField(
        choices=[(mes.value, mes.name) for mes in Mes], help_text="Mês."
    )


class FiltroEventosDoDiaSerializer(FiltroEventosDoMesSerializer):
    """Dia e filtros da consulta de eventos do dia."""

    dia = serializers.IntegerField(
        min_value=1, max_value=DIA_MAXIMO_DO_MES, help_text="Dia do mês."
    )


class EventoDoDiaSerializer(serializers.Serializer):
    """Evento de um dia, com os nomes da DRE e da UE."""

    codigo_uuid = serializers.UUIDField(help_text="Código do evento.")
    nome = serializers.CharField(help_text=AJUDA_NOME_EVENTO)
    tipo_evento = serializers.CharField(help_text=AJUDA_TIPO_EVENTO)
    dre_nome = serializers.CharField(
        allow_null=True,
        help_text='Sigla da DRE, ou "Todas" para evento da SME.',
    )
    ue_tipo = serializers.IntegerField(
        allow_null=True,
        help_text="Código do tipo da escola; 0 para evento da SME ou da DRE.",
    )
    ue_nome = serializers.CharField(
        allow_null=True,
        help_text=(
            'Sigla do tipo e nome da escola, ou "Todas" para evento da SME '
            "ou da DRE."
        ),
    )
    descricao = serializers.CharField(
        allow_null=True, help_text="Descrição do evento."
    )
    data_inicio = serializers.DateTimeField(
        format=FORMATO_DATA_HORA, help_text="Data de início."
    )
    data_fim = serializers.DateTimeField(
        format=FORMATO_DATA_HORA, help_text="Data de fim."
    )


class TiposDeEventoDoDiaSerializer(serializers.Serializer):
    """Tipos de evento de um dia do mês."""

    dia = serializers.IntegerField(help_text="Dia do mês.")
    tipos_evento = serializers.ListField(
        child=serializers.CharField(),
        help_text="Tipos de evento do dia.",
    )


class EventoDetalheSerializer(serializers.Serializer):
    """Evento com todos os dados e os bimestres vinculados."""

    id = serializers.IntegerField(help_text="Identificador do evento.")
    codigo_uuid = serializers.UUIDField(help_text=AJUDA_CODIGO_UUID_EVENTO)
    nome = serializers.CharField(help_text=AJUDA_NOME_EVENTO)
    descricao = serializers.CharField(
        allow_null=True, help_text="Descrição do evento."
    )
    data_inicio = serializers.DateField(help_text="Primeiro dia do evento.")
    data_fim = serializers.DateField(
        allow_null=True, help_text="Último dia do evento."
    )
    letivo = serializers.IntegerField(
        allow_null=True,
        help_text="Se o evento é letivo: 1 sim, 2 não, 3 opcional.",
    )
    feriado_id = serializers.IntegerField(
        allow_null=True, help_text="Feriado do evento, quando há."
    )
    feriado_uuid = serializers.UUIDField(
        allow_null=True, help_text="Código UUID do feriado, quando há."
    )
    tipo_calendario_id = serializers.IntegerField(help_text=AJUDA_CALENDARIO)
    tipo_calendario_uuid = serializers.UUIDField(
        help_text=AJUDA_CALENDARIO_UUID
    )
    tipo_evento_id = serializers.IntegerField(help_text=AJUDA_TIPO_EVENTO)
    dre_id = serializers.CharField(
        allow_null=True, help_text="Código da DRE; nulo para toda a rede."
    )
    ue_id = serializers.CharField(
        allow_null=True, help_text="Código da UE; nulo quando não é de UE."
    )
    pode_alterar = serializers.BooleanField(
        help_text=(
            "Falso quando o evento está em aprovação, o tipo dele é "
            "somente leitura ou ele foi gerado pelo sistema."
        )
    )
    pode_excluir = serializers.BooleanField(
        help_text="Falso para feriados, inclusive móveis e manuais."
    )
    pode_alterar_excluir_por_perfil_abrangencia = serializers.BooleanField(
        help_text="Se o perfil e a abrangência do usuário permitem alterar."
    )
    recorrencia_eventos = serializers.JSONField(
        allow_null=True,
        help_text="Regra de repetição; a regra não é gravada, vem nula.",
    )
    evento_pai_id = serializers.IntegerField(
        allow_null=True, help_text="Evento que originou este, em recorrência."
    )
    status = serializers.IntegerField(
        help_text="Situação: 1 aprovado, 2 aguardando aprovação, 3 recusado."
    )
    bimestre = serializers.ListField(
        child=serializers.IntegerField(),
        help_text="Bimestres vinculados ao evento.",
    )
    criado_em = serializers.DateTimeField(help_text="Data do cadastro.")
    criado_por = serializers.CharField(
        allow_null=True, help_text="Nome de quem cadastrou."
    )
    criado_rf = serializers.CharField(
        allow_null=True, help_text="RF de quem cadastrou."
    )
    alterado_em = serializers.DateTimeField(
        allow_null=True, help_text="Data da última alteração."
    )
    alterado_por = serializers.CharField(
        allow_null=True, help_text="Nome de quem alterou por último."
    )
    alterado_rf = serializers.CharField(
        allow_null=True, help_text="RF de quem alterou por último."
    )


class RecorrenciaEntradaSerializer(serializers.Serializer):
    """Como o evento se repete."""

    data_inicio = serializers.DateField(
        help_text="Primeira data da repetição, no formato AAAA-MM-DD."
    )
    data_fim = serializers.DateField(
        required=False,
        allow_null=True,
        help_text="Última data; sem valor vale o fim do último bimestre.",
    )
    padrao = serializers.ChoiceField(
        choices=[(padrao.value, padrao.name) for padrao in PadraoRecorrencia],
        help_text="1 semanal, 2 mensal.",
    )
    padrao_recorrencia_mensal = serializers.ChoiceField(
        choices=[
            (padrao.value, padrao.name) for padrao in PadraoRecorrenciaMensal
        ],
        required=False,
        allow_null=True,
        help_text=(
            "Só no mensal: 0 no dia, 1 a 4 primeira a quarta, 5 última."
        ),
    )
    dia_de_ocorrencia = serializers.IntegerField(
        required=False,
        allow_null=True,
        min_value=1,
        max_value=DIA_MAXIMO_DO_MES,
        help_text="Dia do mês, no mensal no dia.",
    )
    dias_da_semana = serializers.ListField(
        child=serializers.IntegerField(min_value=0, max_value=6),
        required=False,
        default=list,
        help_text="Dias da semana, de 0 (domingo) a 6 (sábado).",
    )
    repete_a_cada = serializers.IntegerField(
        min_value=1,
        default=1,
        help_text="De quantas em quantas semanas ou meses.",
    )

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        """Confere se o período termina depois de começar.

        Args:
            attrs: Dados já validados campo a campo.

        Returns:
            Os mesmos dados.

        Raises:
            ValidationError: Quando a data final é anterior à inicial.
        """
        fim = attrs.get("data_fim")
        if fim is not None and fim < attrs["data_inicio"]:
            raise serializers.ValidationError(
                {"data_fim": "A data final não pode ser anterior à inicial."}
            )
        return attrs


class CopiaCalendarioSerializer(serializers.Serializer):
    """Calendário que recebe uma cópia do evento."""

    tipo_calendario_id = serializers.IntegerField(
        required=False,
        help_text="Calendário de destino; ou informe o código UUID.",
    )
    tipo_calendario_uuid = serializers.UUIDField(
        required=False,
        help_text="Código UUID do calendário de destino.",
    )
    nome_calendario = serializers.CharField(
        required=False,
        allow_blank=True,
        default="",
        help_text="Nome do calendário, usado nas mensagens.",
    )

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        """Confere se o calendário de destino foi informado.

        Args:
            attrs: Valores já validados campo a campo.

        Returns:
            Os mesmos valores.

        Raises:
            ValidationError: Quando falta o calendário de destino.
        """
        _exigir_calendario(attrs)
        return attrs


class EventoEntradaSerializer(serializers.Serializer):
    """Dados para cadastrar ou alterar um evento."""

    tipo_calendario_id = serializers.IntegerField(
        required=False,
        help_text="Calendário; ou informe o código UUID.",
    )
    tipo_calendario_uuid = serializers.UUIDField(
        required=False, help_text=AJUDA_CALENDARIO_UUID
    )
    tipo_evento_id = serializers.IntegerField(help_text=AJUDA_TIPO_EVENTO)
    nome = serializers.CharField(
        max_length=TAMANHO_MAXIMO_NOME, help_text=AJUDA_NOME_EVENTO
    )
    descricao = serializers.CharField(
        required=False,
        allow_blank=True,
        allow_null=True,
        max_length=TAMANHO_MAXIMO_DESCRICAO,
        help_text="Descrição; obrigatória em alguns tipos de evento.",
    )
    data_inicio = serializers.DateField(
        help_text="Primeiro dia, no formato AAAA-MM-DD."
    )
    data_fim = serializers.DateField(
        required=False,
        allow_null=True,
        help_text="Último dia; obrigatório nos tipos com início e fim.",
    )
    letivo = serializers.IntegerField(
        required=False,
        allow_null=True,
        min_value=0,
        max_value=4,
        help_text="Se o evento é letivo; sem valor vale o do tipo.",
    )
    feriado_id = serializers.IntegerField(
        required=False,
        allow_null=True,
        help_text="Feriado; obrigatório no tipo Feriado.",
    )
    feriado_uuid = serializers.UUIDField(
        required=False,
        allow_null=True,
        help_text="Código UUID do feriado; substitui o feriado_id.",
    )
    dre_id = serializers.CharField(
        required=False,
        allow_blank=True,
        allow_null=True,
        max_length=TAMANHO_MAXIMO_CODIGO,
        help_text="Código da DRE; vazio para toda a rede.",
    )
    ue_id = serializers.CharField(
        required=False,
        allow_blank=True,
        allow_null=True,
        max_length=TAMANHO_MAXIMO_CODIGO,
        help_text="Código da UE; exige a DRE.",
    )
    bimestre = serializers.ListField(
        child=serializers.IntegerField(),
        required=False,
        default=list,
        help_text="Bimestres vinculados, em tipos que exigem.",
    )
    data_confirmada = serializers.BooleanField(
        required=False,
        default=False,
        help_text="Confirma a data quando o sistema pede confirmação.",
    )
    alterar_a_recorrencia_completa = serializers.BooleanField(
        required=False,
        default=False,
        help_text=(
            "Só na alteração: repassa nome, descrição, tipo, letivo, "
            "feriado, calendário, DRE e UE aos eventos seguintes da série."
        ),
    )
    recorrencia_eventos = RecorrenciaEntradaSerializer(
        required=False,
        allow_null=True,
        help_text="Repetição do evento; só vale no cadastro.",
    )
    tipos_calendario_para_copiar = CopiaCalendarioSerializer(
        many=True,
        required=False,
        default=list,
        help_text=(
            "Outros calendários que recebem uma cópia, no cadastro e na "
            "alteração."
        ),
    )

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        """Confere se o calendário do evento foi informado.

        Args:
            attrs: Valores já validados campo a campo.

        Returns:
            Os mesmos valores.

        Raises:
            ValidationError: Quando falta o calendário.
        """
        _exigir_calendario(attrs)
        return attrs


class ResultadoSerializer(serializers.Serializer):
    """Resultado de uma operação de escrita."""

    mensagem = serializers.CharField(help_text="Texto para o usuário.")
    sucesso = serializers.BooleanField(help_text="Se a operação deu certo.")


class ExclusaoEventosSerializer(serializers.Serializer):
    """Eventos a excluir."""

    codigos_uuid = serializers.ListField(
        child=serializers.UUIDField(),
        allow_empty=False,
        max_length=TAMANHO_MAXIMO_EXCLUSAO_EM_LOTE,
        help_text=(
            "Lista de códigos UUID dos eventos a excluir "
            f"(máximo de {TAMANHO_MAXIMO_EXCLUSAO_EM_LOTE})."
        ),
        required=True,
    )


def _mensagens_erro(obrigatorio: str, **outras: str) -> dict[str, Any]:
    """Monta as mensagens de erro de um campo do cadastro.

    Args:
        obrigatorio: Mensagem para o campo ausente, nulo ou vazio.
        **outras: Mensagens dos demais erros, pela chave usada no DRF.

    Returns:
        Mensagens no formato do ``error_messages`` do DRF.
    """
    return {
        "required": obrigatorio,
        "null": obrigatorio,
        "blank": obrigatorio,
        **outras,
    }


class TipoEventoItemListaSerializer(serializers.ModelSerializer):
    """Campos de um tipo de evento na listagem."""

    possui_eventos = serializers.BooleanField(
        help_text="Indica se o tipo de evento está associado a evento(s).",
    )

    class Meta:
        """Metadados do serializer."""

        model = EventoTipo
        fields = [
            "id",
            "alterado_em",
            "alterado_por",
            "alterado_rf",
            "ativo",
            "concomitancia",
            "criado_em",
            "criado_por",
            "criado_rf",
            "dependencia",
            "possui_eventos",
            "descricao",
            "letivo",
            "local_ocorrencia",
            "tipo_data",
            "somente_leitura",
            "codigo_uuid",
        ]


class TipoEventoFiltroSerializer(FiltroPaginacaoSerializer):
    """Formato do filtro de listagem de tipos de evento."""

    descricao = serializers.CharField(
        required=False,
        help_text="Descrição parcial do tipo de evento.",
    )
    letivo = serializers.IntegerField(
        required=False,
        help_text="Letivo do tipo de evento.",
    )
    local_ocorrencia = serializers.IntegerField(
        required=False,
        help_text="Local de ocorrência do tipo de evento.",
    )


class TipoEventoListaSerializer(RespostaPaginadaSerializer):
    """Formato da resposta de listagem de tipos de evento."""

    itens = TipoEventoItemListaSerializer(many=True)  # type: ignore[assignment]


class TipoEventoCadastroSerializer(serializers.Serializer):
    """Formato de criação de um tipo de evento."""

    descricao = serializers.CharField(
        max_length=TAMANHO_MAXIMO_TIPO_EVENTO_DESCRICAO,
        error_messages=_mensagens_erro(
            "O campo Descrição do Tipo de Evento é obrigatório",
            max_length=(
                "O Descrição do Tipo de Evento deve conter no "
                f"máximo {TAMANHO_MAXIMO_TIPO_EVENTO_DESCRICAO} caracteres."
            ),
        ),
        help_text=(
            "Descrição do tipo de evento, com até "
            f"{TAMANHO_MAXIMO_TIPO_EVENTO_DESCRICAO} caracteres."
        ),
    )
    local_ocorrencia = serializers.ChoiceField(
        choices=TIPO_EVENTO_LOCAL_OCORRENCIA_CHOICES,
        error_messages=_mensagens_erro(
            "O Local de Ocorrência é obrigatório.",
            invalid_choice="O Local de Ocorrência informado é inválido.",
        ),
        help_text="Código do local de ocorrência do tipo de evento.",
    )
    letivo = serializers.ChoiceField(
        choices=TIPO_EVENTO_LETIVO,
        error_messages=_mensagens_erro(
            "O Letivo é obrigatório.",
            invalid_choice="O Letivo informado é inválido.",
        ),
        help_text="Código do letivo do tipo de evento.",
    )
    concomitancia = serializers.BooleanField(
        error_messages=_mensagens_erro(
            "O campo Concomitância é obrigatório",
            invalid="O campo Concomitância deve ser verdadeiro ou falso.",
        ),
        help_text="Indica se o tipo de evento pode ocorrer ao mesmo "
        "tempo que outros eventos no calendário.",
    )
    tipo_data = serializers.ChoiceField(
        choices=TIPO_EVENTO_TIPO_DATA,
        error_messages=_mensagens_erro(
            "O Tipo de Data é obrigatório.",
            invalid_choice="O Tipo de Data informado é inválido.",
        ),
        help_text="Código do tipo de data do tipo de evento.",
    )
    dependencia = serializers.BooleanField(
        error_messages=_mensagens_erro(
            "O campo Concomitância é obrigatório",
            invalid="O campo Concomitância deve ser verdadeiro ou falso.",
        ),
        help_text="Campo de dependência do tipo de evento.",
    )
    ativo = serializers.BooleanField(
        error_messages=_mensagens_erro(
            "O campo Ativo é obrigatório",
            invalid="O campo Ativo deve ser verdadeiro ou falso.",
        ),
        help_text="Indica se o tipo de evento está ativo.",
    )


class TipoEventoExcluirSerializer(serializers.Serializer):
    """Formato de exclusão de tipos de evento."""

    codigos_uuid = serializers.ListField(
        child=serializers.UUIDField(),
        allow_empty=False,
        max_length=TAMANHO_MAXIMO_EXCLUSAO_EM_LOTE,
        help_text=(
            "Lista de códigos UUID dos tipos de evento a serem excluídos "
            f"(máximo de {TAMANHO_MAXIMO_EXCLUSAO_EM_LOTE})."
        ),
        required=True,
    )
