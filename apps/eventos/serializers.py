"""Serializers do app eventos: validam entrada e formatam saída."""

from typing import Any

from rest_framework import serializers

from apps.eventos.constants import (
    DIA_MAXIMO_DO_MES,
    TAMANHO_MAXIMO_DESCRICAO,
    TAMANHO_MAXIMO_NOME,
    TAMANHO_PAGINA_MAXIMO,
    TAMANHO_PAGINA_PADRAO,
    PadraoRecorrencia,
    PadraoRecorrenciaMensal,
)

TAMANHO_MAXIMO_CODIGO = 20


class FiltroEventoSerializer(serializers.Serializer):
    """Critérios de busca da lista de eventos."""

    tipo_calendario_id = serializers.IntegerField(
        help_text="Calendário dos eventos."
    )
    dre_id = serializers.CharField(
        required=False,
        allow_blank=True,
        help_text="Código da DRE; vazio não recorta por DRE.",
    )
    ue_id = serializers.CharField(
        required=False,
        allow_blank=True,
        help_text="Código da UE; usado junto com a DRE.",
    )
    tipo_evento_id = serializers.IntegerField(
        required=False, help_text="Tipo do evento."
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
    pagina_atual = serializers.IntegerField(
        required=False,
        min_value=0,
        default=0,
        help_text="Número da página, iniciado em zero.",
    )
    tamanho_pagina = serializers.IntegerField(
        required=False,
        min_value=1,
        max_value=TAMANHO_PAGINA_MAXIMO,
        default=TAMANHO_PAGINA_PADRAO,
        help_text="Quantidade de itens por página.",
    )

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        """Confere se o período informado é coerente.

        Args:
            attrs: Valores já validados campo a campo.

        Returns:
            Os mesmos valores.

        Raises:
            ValidationError: Quando a data final é anterior à inicial.
        """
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
    tipo_calendario_id = serializers.IntegerField(help_text="Calendário.")
    nome = serializers.CharField(help_text="Nome do evento.")
    tipo_evento = EventoTipoResumoSerializer(help_text="Tipo do evento.")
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
        help_text="Número da página, iniciado em zero."
    )


class EventoDetalheSerializer(serializers.Serializer):
    """Evento com todos os dados e os bimestres vinculados."""

    id = serializers.IntegerField(help_text="Identificador do evento.")
    nome = serializers.CharField(help_text="Nome do evento.")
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
    tipo_calendario_id = serializers.IntegerField(help_text="Calendário.")
    tipo_evento_id = serializers.IntegerField(help_text="Tipo do evento.")
    dre_id = serializers.CharField(
        allow_null=True, help_text="Código da DRE; nulo para toda a rede."
    )
    ue_id = serializers.CharField(
        allow_null=True, help_text="Código da UE; nulo quando não é de UE."
    )
    pode_alterar = serializers.BooleanField(
        help_text=(
            "Falso quando o evento está em aprovação ou o tipo dele é "
            "somente leitura."
        )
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
        help_text="Calendário de destino."
    )
    nome_calendario = serializers.CharField(
        required=False,
        allow_blank=True,
        default="",
        help_text="Nome do calendário, usado nas mensagens.",
    )


class EventoEntradaSerializer(serializers.Serializer):
    """Dados para cadastrar ou alterar um evento."""

    tipo_calendario_id = serializers.IntegerField(help_text="Calendário.")
    tipo_evento_id = serializers.IntegerField(help_text="Tipo do evento.")
    nome = serializers.CharField(
        max_length=TAMANHO_MAXIMO_NOME, help_text="Nome do evento."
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
        help_text="Outros calendários que recebem uma cópia; só no cadastro.",
    )


class ResultadoSerializer(serializers.Serializer):
    """Resultado de uma operação de escrita."""

    mensagem = serializers.CharField(help_text="Texto para o usuário.")
    sucesso = serializers.BooleanField(help_text="Se a operação deu certo.")


class ExclusaoEventosSerializer(serializers.Serializer):
    """Eventos a excluir."""

    ids = serializers.ListField(
        child=serializers.IntegerField(),
        allow_empty=False,
        help_text="Identificadores dos eventos.",
    )
