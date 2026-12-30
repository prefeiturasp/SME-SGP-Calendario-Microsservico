"""Persistência dos períodos de fechamento e das reaberturas."""

from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from datetime import date, datetime, time
from typing import Any, cast
from uuid import UUID, uuid4

from django.db import models, transaction
from django.db.models import DateTimeField, Func, Q, QuerySet, Value
from django.db.models.functions import Coalesce
from django.utils import timezone

from apps.calendario.models import (
    PeriodoEscolar,
    PeriodoFechamento,
    PeriodoFechamentoBimestre,
    TipoCalendario,
)
from apps.core.auditoria import UsuarioAuditoria
from apps.core.constants import Aplicacao
from apps.core.models import AcaoOutbox
from apps.core.repository import RepositorioOutbox, RespostaPaginada
from apps.fechamento.constants import APLICACAO_SGP, StatusReabertura
from apps.fechamento.models import (
    FechamentoReabertura,
    FechamentoReaberturaBimestre,
)

CAMPOS_LISTA = ("id", "codigo_uuid", "descricao", "inicio", "fim")
CAMPOS_DETALHE = (
    *CAMPOS_LISTA,
    "tipo_calendario__codigo_uuid",
    "tipo_calendario__ano_letivo",
    "tipo_calendario__modalidade_id",
    "tipo_calendario__periodo",
    "dre_id",
    "ue_id",
    "criado_em",
    "criado_por",
    "criado_rf",
    "alterado_em",
    "alterado_por",
    "alterado_rf",
)


def momento_local(valor: datetime | None) -> datetime | None:
    """Expressa um horário gravado na tabela no fuso padrão.

    As colunas guardam o horário local sem fuso; o valor sem fuso é lido
    como horário local.

    Args:
        valor: Horário lido do banco.

    Returns:
        Horário com o fuso padrão, ou nulo.
    """
    if valor is None:
        return None
    fuso = timezone.get_default_timezone()
    if timezone.is_naive(valor):
        return timezone.make_aware(valor, fuso)
    return timezone.localtime(valor, fuso)


def data_local(valor: datetime | None) -> date | None:
    """Obtém a data local de um horário gravado na tabela.

    Args:
        valor: Horário lido do banco.

    Returns:
        Data no fuso padrão, ou nula.
    """
    momento = momento_local(valor)
    return momento.date() if momento else None


class HorarioLocal(Func):
    """Grava um horário como horário local, sem fuso."""

    function = "timezone"
    output_field = DateTimeField()

    def __init__(self, valor: datetime) -> None:
        """Monta a conversão do horário.

        Args:
            valor: Horário com fuso.
        """
        super().__init__(
            Value(timezone.get_default_timezone_name()),
            Value(valor, output_field=DateTimeField()),
        )

    def as_sqlite(
        self, compiler: Any, connection: Any, **extra_context: Any
    ) -> Any:
        """Usa o próprio horário no SQLite.

        Args:
            compiler: Compilador da consulta.
            connection: Conexão com o banco.
            **extra_context: Contexto adicional do Django.

        Returns:
            SQL e parâmetros do horário.
        """
        return compiler.compile(self.get_source_expressions()[1])


def inicio_do_dia(dia: date) -> HorarioLocal:
    """Monta o horário local do início do dia para gravar.

    Args:
        dia: Data a gravar.

    Returns:
        Expressão do horário 00:00 local.
    """
    return HorarioLocal(
        timezone.make_aware(
            datetime.combine(dia, time.min), timezone.get_default_timezone()
        )
    )


def agora() -> HorarioLocal:
    """Monta o horário atual para as colunas de auditoria.

    Returns:
        Expressão do horário local atual.
    """
    return HorarioLocal(timezone.now())


class RepositorioReabertura:
    """Consulta e grava as reaberturas pelo código UUID.

    Cada linha gravada, alterada ou excluída gera uma mensagem na outbox,
    na mesma transação da escrita.
    """

    def __init__(self) -> None:
        """Configura o repositório da outbox transacional."""
        self.repositorio_outbox = RepositorioOutbox()

    @staticmethod
    def _ativas() -> QuerySet[FechamentoReabertura]:
        """FechamentoReaberturas não excluídas e não recusadas.

        Registros com ``status`` nulo continuam ativos.

        Returns:
            Consulta das reaberturas ativas.
        """
        return FechamentoReabertura.objects.filter(excluido=False).exclude(
            status=StatusReabertura.RECUSADA
        )

    def obter_calendario(
        self, codigo_uuid: UUID, *, bloquear: bool = False
    ) -> dict[str, Any]:
        """Obtém o tipo de calendário não excluído.

        Args:
            codigo_uuid: Código UUID do tipo de calendário.
            bloquear: Bloqueia o calendário até o fim da transação, para
                que duas gravações no mesmo calendário não se cruzem.

        Returns:
            Id, ano letivo, modalidade e período do calendário.

        Raises:
            ObjectDoesNotExist: Quando o calendário não existe ou foi
                excluído.
        """
        registros = TipoCalendario.objects.filter(excluido=False)
        if bloquear:
            registros = registros.select_for_update()
        return cast(
            dict[str, Any],
            registros.values(
                "id", "ano_letivo", "modalidade_id", "periodo"
            ).get(codigo_uuid=codigo_uuid),
        )

    def obter_para_alteracao(
        self, codigo_uuid: UUID, *, bloquear: bool = False
    ) -> dict[str, Any]:
        """Obtém a reabertura ativa com o escopo gravado.

        Args:
            codigo_uuid: Código UUID da reabertura.
            bloquear: Bloqueia a reabertura até o fim da transação.

        Returns:
            Id da reabertura, código UUID do seu calendário e códigos da
            DRE e da UE gravadas.

        Raises:
            ObjectDoesNotExist: Quando a reabertura não existe, foi
                excluída ou recusada.
        """
        registros = self._ativas()
        if bloquear:
            registros = registros.select_for_update()
        return cast(
            dict[str, Any],
            registros.values(
                "id",
                "tipo_calendario__codigo_uuid",
                "dre_id",
                "ue_id",
            ).get(codigo_uuid=codigo_uuid),
        )

    def listar_periodos_do_escopo(
        self,
        tipo_calendario_id: int,
        dre_id: str | None,
        ue_id: str | None,
        ignorar_id: int | None = None,
    ) -> list[tuple[date, date]]:
        """Lista os períodos das reaberturas ativas do mesmo escopo.

        Args:
            tipo_calendario_id: Id do tipo de calendário.
            dre_id: Código EOL da DRE, ou nulo para toda a rede.
            ue_id: Código EOL da UE, ou nulo para todas as UEs.
            ignorar_id: Reabertura que fica de fora, na alteração.

        Returns:
            Datas locais de início e fim, em ordem de início. Registros
            sem início ou sem fim ficam de fora.
        """
        registros = (
            self._ativas()
            .filter(
                Q(dre_id=dre_id) & Q(ue_id=ue_id),
                tipo_calendario_id=tipo_calendario_id,
                inicio__isnull=False,
                fim__isnull=False,
            )
            .order_by("inicio", "fim", "id")
        )
        if ignorar_id is not None:
            registros = registros.exclude(id=ignorar_id)
        return [
            (cast(date, data_local(inicio)), cast(date, data_local(fim)))
            for inicio, fim in registros.values_list("inicio", "fim")
        ]

    def inserir(
        self,
        campos: dict[str, Any],
        bimestres: Sequence[int],
        usuario: UsuarioAuditoria,
    ) -> UUID:
        """Grava uma reabertura aprovada com os bimestres.

        Args:
            campos: Descrição, datas, calendário e códigos de DRE e UE.
            bimestres: Bimestres a reabrir.
            usuario: Quem fez o cadastro.

        Returns:
            Código UUID da reabertura criada.
        """
        codigo_uuid = uuid4()
        reabertura = FechamentoReabertura(
            descricao=campos["descricao"],
            inicio=inicio_do_dia(campos["data_inicio"]),
            fim=inicio_do_dia(campos["data_fim"]),
            tipo_calendario_id=campos["tipo_calendario_id"],
            dre_id=campos["dre_id"],
            ue_id=campos["ue_id"],
            status=StatusReabertura.APROVADA,
            migrado=False,
            aplicacao=APLICACAO_SGP,
            excluido=False,
            criado_em=agora(),
            criado_por=usuario.nome,
            criado_rf=usuario.rf,
            codigo_uuid=codigo_uuid,
        )
        reabertura.save()
        self.repositorio_outbox.inserir_registro(
            reabertura, AcaoOutbox.INSERIR
        )
        self._inserir_bimestres(reabertura.id, bimestres, usuario)
        return codigo_uuid

    def atualizar(
        self,
        reabertura_id: int,
        campos: dict[str, Any],
        bimestres: Sequence[int],
        usuario: UsuarioAuditoria,
    ) -> None:
        """Altera a reabertura e sincroniza os bimestres.

        Os bimestres retirados são excluídos logicamente e os novos são
        incluídos; os que continuam ficam como estão.

        Args:
            reabertura_id: Id da reabertura.
            campos: Descrição, datas e códigos de DRE e UE.
            bimestres: Bimestres que a reabertura passa a ter.
            usuario: Quem fez a alteração.
        """
        FechamentoReabertura.objects.filter(id=reabertura_id).update(
            descricao=campos["descricao"],
            inicio=inicio_do_dia(campos["data_inicio"]),
            fim=inicio_do_dia(campos["data_fim"]),
            dre_id=campos["dre_id"],
            ue_id=campos["ue_id"],
            status=StatusReabertura.APROVADA,
            alterado_em=agora(),
            alterado_por=usuario.nome,
            alterado_rf=usuario.rf,
        )
        self.repositorio_outbox.inserir_registro(
            FechamentoReabertura.objects.get(id=reabertura_id),
            AcaoOutbox.ALTERAR,
        )
        atuais = FechamentoReaberturaBimestre.objects.filter(
            reabertura_id=reabertura_id, excluido=False
        )
        self._excluir_bimestres(
            atuais.exclude(bimestre__in=bimestres), usuario
        )
        mantidos = set(atuais.values_list("bimestre", flat=True))
        self._inserir_bimestres(
            reabertura_id,
            [numero for numero in bimestres if numero not in mantidos],
            usuario,
        )

    def listar_ativas(
        self, codigos_uuid: Sequence[UUID]
    ) -> list[dict[str, Any]]:
        """Obtém o escopo das reaberturas ativas entre os códigos.

        Args:
            codigos_uuid: Códigos UUID das reaberturas.

        Returns:
            Id, ano letivo e modalidade do calendário e códigos da DRE e
            da UE de cada reabertura, na ordem do cadastro; as
            inexistentes, excluídas ou recusadas ficam de fora.
        """
        linhas = (
            self._ativas()
            .filter(codigo_uuid__in=list(codigos_uuid))
            .order_by("id")
            .values(
                "id",
                "tipo_calendario__ano_letivo",
                "tipo_calendario__modalidade_id",
                "dre_id",
                "ue_id",
            )
        )
        return [
            {
                "id": linha["id"],
                "ano_letivo": linha["tipo_calendario__ano_letivo"],
                "modalidade_id": linha["tipo_calendario__modalidade_id"],
                "dre_codigo": linha["dre_id"],
                "ue_codigo": linha["ue_id"],
            }
            for linha in linhas
        ]

    def excluir(self, ids: Sequence[int], usuario: UsuarioAuditoria) -> int:
        """Exclui logicamente as reaberturas e os seus bimestres.

        Args:
            ids: Ids das reaberturas.
            usuario: Quem fez a exclusão.

        Returns:
            Quantidade de reaberturas excluídas.
        """
        registros = FechamentoReabertura.objects.filter(id__in=list(ids))
        quantidade = registros.update(
            excluido=True,
            alterado_em=agora(),
            alterado_por=usuario.nome,
            alterado_rf=usuario.rf,
        )
        for reabertura in registros.order_by("id"):
            self.repositorio_outbox.inserir_registro(
                reabertura, AcaoOutbox.EXCLUIR
            )
        self._excluir_bimestres(
            FechamentoReaberturaBimestre.objects.filter(
                reabertura_id__in=list(ids), excluido=False
            ),
            usuario,
        )
        return quantidade

    def _excluir_bimestres(
        self,
        registros: QuerySet[FechamentoReaberturaBimestre],
        usuario: UsuarioAuditoria,
    ) -> None:
        """Exclui logicamente os bimestres, com quem e quando.

        Args:
            registros: Bimestres ativos a excluir.
            usuario: Quem fez a exclusão.
        """
        bimestres = list(registros.order_by("id"))
        FechamentoReaberturaBimestre.objects.filter(
            id__in=[bimestre.id for bimestre in bimestres]
        ).update(
            excluido=True,
            alterado_em=agora(),
            alterado_por=usuario.nome,
            alterado_rf=usuario.rf,
        )
        for bimestre in bimestres:
            self.repositorio_outbox.inserir_registro(
                bimestre, AcaoOutbox.EXCLUIR
            )

    def _inserir_bimestres(
        self,
        reabertura_id: int,
        bimestres: Iterable[int],
        usuario: UsuarioAuditoria,
    ) -> None:
        """Grava os bimestres de uma reabertura.

        Args:
            reabertura_id: Id da reabertura.
            bimestres: Bimestres a gravar.
            usuario: Quem fez a gravação.
        """
        for numero in bimestres:
            bimestre = FechamentoReaberturaBimestre(
                reabertura_id=reabertura_id,
                bimestre=numero,
                criado_em=agora(),
                criado_por=usuario.nome,
                criado_rf=usuario.rf,
                codigo_uuid=uuid4(),
            )
            bimestre.save()
            self.repositorio_outbox.inserir_registro(
                bimestre, AcaoOutbox.INSERIR
            )

    def listar_por_escopo(
        self,
        tipo_calendario_id: int,
        dre_codigo: str | None,
        ue_codigo: str | None,
        pagina_atual: int,
        tamanho_pagina: int,
    ) -> RespostaPaginada:
        """Lista as reaberturas de exatamente um escopo do calendário.

        Sem DRE, só as de toda a rede; com DRE e sem UE, só as da DRE;
        com DRE e UE, só as da UE.

        Args:
            tipo_calendario_id: Id do tipo de calendário.
            dre_codigo: Código da DRE, ou nulo para toda a rede.
            ue_codigo: Código da UE, ou nulo para todas as UEs.
            pagina_atual: Número da página, iniciado em zero.
            tamanho_pagina: Quantidade máxima de itens da página.

        Returns:
            Itens da página, com as datas locais e os bimestres, e
            metadados da paginação.
        """
        registros = self._ativas().filter(
            tipo_calendario_id=tipo_calendario_id
        )
        if dre_codigo:
            registros = registros.filter(dre_id=dre_codigo)
        else:
            registros = registros.filter(dre_id__isnull=True)
        if ue_codigo:
            registros = registros.filter(ue_id=ue_codigo)
        else:
            registros = registros.filter(ue_id__isnull=True)
        registros = registros.order_by("inicio", "fim", "id")

        inicio = pagina_atual * tamanho_pagina
        linhas = list(
            registros.values(*CAMPOS_LISTA)[inicio : inicio + tamanho_pagina]
        )
        bimestres = self._bimestres(linha["id"] for linha in linhas)
        return {
            "itens": [
                self._montar(linha, bimestres[linha["id"]]) for linha in linhas
            ],
            "tamanho_pagina": tamanho_pagina,
            "total_itens": registros.count(),
            "pagina_atual": pagina_atual,
        }

    def obter_por_uuid(self, codigo_uuid: UUID) -> dict[str, Any]:
        """Obtém uma reabertura ativa com o calendário, a DRE e a UE.

        Args:
            codigo_uuid: Código UUID da reabertura.

        Returns:
            Dados da reabertura, com as datas locais e os bimestres.

        Raises:
            ObjectDoesNotExist: Quando a reabertura não existe, foi
                excluída ou recusada.
        """
        linha = (
            self._ativas().values(*CAMPOS_DETALHE).get(codigo_uuid=codigo_uuid)
        )
        bimestres = self._bimestres([linha["id"]])[linha["id"]]
        return {
            **self._montar(linha, bimestres),
            "tipo_calendario_uuid": linha["tipo_calendario__codigo_uuid"],
            "ano_letivo": linha["tipo_calendario__ano_letivo"],
            "modalidade_id": linha["tipo_calendario__modalidade_id"],
            "periodo": linha["tipo_calendario__periodo"],
            "dre_codigo": linha["dre_id"],
            "ue_codigo": linha["ue_id"],
            "criado_em": momento_local(linha["criado_em"]),
            "criado_por": linha["criado_por"],
            "criado_rf": linha["criado_rf"],
            "alterado_em": momento_local(linha["alterado_em"]),
            "alterado_por": linha["alterado_por"],
            "alterado_rf": linha["alterado_rf"],
        }

    @staticmethod
    def _bimestres(ids: Iterable[int]) -> defaultdict[int, list[int]]:
        """Busca os bimestres de cada reabertura, sem repetição.

        Args:
            ids: Ids das reaberturas.

        Returns:
            Bimestres em ordem crescente, por id da reabertura.
        """
        por_reabertura: defaultdict[int, set[int]] = defaultdict(set)
        linhas = FechamentoReaberturaBimestre.objects.filter(
            reabertura_id__in=list(ids),
            bimestre__isnull=False,
            excluido=False,
        ).values_list("reabertura_id", "bimestre")
        for reabertura_id, bimestre in linhas:
            por_reabertura[cast(int, reabertura_id)].add(cast(int, bimestre))
        return defaultdict(
            list,
            {
                reabertura_id: sorted(numeros)
                for reabertura_id, numeros in por_reabertura.items()
            },
        )

    @staticmethod
    def _montar(linha: dict[str, Any], bimestres: list[int]) -> dict[str, Any]:
        """Monta os campos comuns à lista e ao detalhe.

        Args:
            linha: Valores lidos da reabertura.
            bimestres: Bimestres da reabertura.

        Returns:
            Código, descrição, datas locais e bimestres.
        """
        return {
            "codigo_uuid": linha["codigo_uuid"],
            "descricao": linha["descricao"],
            "data_inicio": data_local(linha["inicio"]),
            "data_fim": data_local(linha["fim"]),
            "bimestres": bimestres,
        }


class RepositorioPeriodoFechamento:
    """Lê e grava o fechamento mais recente de um calendário."""

    def __init__(self) -> None:
        """Configura o repositório da outbox transacional."""
        self.repositorio_outbox = RepositorioOutbox()

    def obter_calendario(
        self,
        tipo_calendario_uuid: UUID,
        com_modalidade_uuid: bool = False,
    ) -> dict[str, object]:
        """Obtém o calendário e o UUID de sua modalidade."""
        campo_modalidade_uuid = (
            ["modalidade__codigo_uuid"] if com_modalidade_uuid else []
        )

        campos = [
            "id",
            "codigo_uuid",
            "ano_letivo",
            "nome",
            "periodo",
            "semestre",
            "situacao",
            "migrado",
            "criado_em",
            "criado_por",
            "criado_rf",
            "alterado_em",
            "alterado_por",
            "alterado_rf",
        ] + campo_modalidade_uuid

        registro = TipoCalendario.objects.values(*campos).get(
            codigo_uuid=tipo_calendario_uuid, excluido=False
        )
        return cast(dict[str, object], registro)

    def listar_periodos(
        self, tipo_calendario_id: int
    ) -> list[dict[str, object]]:
        """Lista períodos escolares sem consultar o campo ``migrado``."""
        registros = list(
            PeriodoEscolar.objects.filter(
                tipo_calendario_id=tipo_calendario_id
            )
            .order_by("bimestre")
            .values(
                "id",
                "bimestre",
                "periodo_inicio",
                "periodo_fim",
                "criado_em",
                "criado_por",
                "criado_rf",
                "alterado_em",
                "alterado_por",
                "alterado_rf",
                "codigo_uuid",
            )
        )
        return cast(list[dict[str, object]], registros)

    def obter_mais_recente(
        self,
        tipo_calendario_id: int,
        aplicacao: Aplicacao,
    ) -> dict[str, object] | None:
        """Obtém o fechamento mais recente e seus bimestres."""
        vinculos = PeriodoFechamentoBimestre.objects.filter(
            periodo_escolar__tipo_calendario_id=tipo_calendario_id
        ).values("periodo_fechamento_id")
        registros = PeriodoFechamento.objects.filter(
            id__in=models.Subquery(vinculos)
        )
        if aplicacao is Aplicacao.SGP:
            registros = registros.filter(
                models.Q(aplicacao=aplicacao.value)
                | models.Q(aplicacao__isnull=True)
            )
        else:
            registros = registros.filter(aplicacao=aplicacao.value)
        fechamento = (
            registros.annotate(
                ordem_atualizacao=Coalesce("alterado_em", "criado_em")
            )
            .order_by("-ordem_atualizacao", "-id")
            .values(
                "id",
                "codigo_uuid",
                "ue_id",
                "dre_id",
                "migrado",
                "criado_em",
                "criado_por",
                "criado_rf",
                "alterado_em",
                "alterado_por",
                "alterado_rf",
                "aplicacao",
            )
            .first()
        )
        if fechamento is None:
            return None
        bimestres = list(
            PeriodoFechamentoBimestre.objects.filter(
                periodo_fechamento_id=fechamento["id"],
                periodo_escolar__tipo_calendario_id=tipo_calendario_id,
            )
            .order_by("periodo_escolar__bimestre")
            .values(
                "id",
                "codigo_uuid",
                "periodo_escolar_id",
                "inicio_fechamento",
                "final_fechamento",
                "criado_em",
                "criado_por",
                "criado_rf",
                "alterado_em",
                "alterado_por",
                "alterado_rf",
            )
        )
        return {**fechamento, "bimestres": bimestres}

    @transaction.atomic
    def salvar(
        self,
        tipo_calendario_id: int,
        aplicacao: Aplicacao,
        dados: Mapping[str, object],
        bimestres: Sequence[Mapping[str, object]],
        usuario: UsuarioAuditoria,
    ) -> dict[str, object]:
        """Insere ou altera o fechamento do calendário e seus bimestres."""
        fechamento = self._obter_instancia_mais_recente(
            tipo_calendario_id,
            aplicacao,
        )
        agora = timezone.now()
        campos = {
            "dre_id": dados.get("dreId") or None,
            "ue_id": dados.get("ueId") or None,
            "migrado": bool(dados.get("migrado", False)),
            "aplicacao": aplicacao.value,
        }
        if fechamento is None:
            fechamento = PeriodoFechamento.objects.create(
                **campos,
                criado_em=agora,
                criado_por=usuario.nome,
                criado_rf=usuario.rf,
            )
            acao_fechamento = AcaoOutbox.INSERIR
        else:
            for campo, valor in campos.items():
                setattr(fechamento, campo, valor)
            fechamento.alterado_em = agora
            fechamento.alterado_por = usuario.nome
            fechamento.alterado_rf = usuario.rf
            fechamento.save(
                update_fields=[
                    *campos,
                    "alterado_em",
                    "alterado_por",
                    "alterado_rf",
                ]
            )
            acao_fechamento = AcaoOutbox.ALTERAR
        self.repositorio_outbox.inserir_registro(
            fechamento,
            acao_fechamento,
        )

        existentes: dict[int, PeriodoFechamentoBimestre] = {}
        for item in PeriodoFechamentoBimestre.objects.filter(
            periodo_fechamento=fechamento
        ).order_by("-id"):
            existentes.setdefault(item.periodo_escolar_id, item)
        for dados_bimestre in bimestres:
            periodo_id = cast(int, dados_bimestre["periodoEscolarId"])
            inicio = cast(datetime, dados_bimestre["inicioDoFechamento"])
            final = cast(datetime, dados_bimestre["finalDoFechamento"])
            vinculo = existentes.get(periodo_id)
            if vinculo is None:
                vinculo = PeriodoFechamentoBimestre.objects.create(
                    periodo_fechamento=fechamento,
                    periodo_escolar_id=periodo_id,
                    inicio_fechamento=inicio,
                    final_fechamento=final,
                    criado_em=agora,
                    criado_por=usuario.nome,
                    criado_rf=usuario.rf,
                )
                self.repositorio_outbox.inserir_registro(
                    vinculo,
                    AcaoOutbox.INSERIR,
                )
                continue
            vinculo.inicio_fechamento = inicio
            vinculo.final_fechamento = final
            vinculo.alterado_em = agora
            vinculo.alterado_por = usuario.nome
            vinculo.alterado_rf = usuario.rf
            vinculo.save(
                update_fields=[
                    "inicio_fechamento",
                    "final_fechamento",
                    "alterado_em",
                    "alterado_por",
                    "alterado_rf",
                ]
            )
            self.repositorio_outbox.inserir_registro(
                vinculo,
                AcaoOutbox.ALTERAR,
            )
        salvos = list(
            PeriodoFechamentoBimestre.objects.filter(
                periodo_fechamento=fechamento,
                periodo_escolar__tipo_calendario_id=tipo_calendario_id,
            )
            .order_by("periodo_escolar__bimestre")
            .values(
                "id",
                "codigo_uuid",
                "periodo_escolar_id",
                "periodo_escolar__bimestre",
                "inicio_fechamento",
                "final_fechamento",
                "criado_em",
                "criado_por",
                "criado_rf",
                "alterado_em",
                "alterado_por",
                "alterado_rf",
            )
        )
        return {"id": fechamento.id, "bimestres": salvos}

    def _obter_instancia_mais_recente(
        self,
        tipo_calendario_id: int,
        aplicacao: Aplicacao,
    ) -> PeriodoFechamento | None:
        """Localiza o mesmo registro que seria devolvido pela consulta."""
        vinculos = PeriodoFechamentoBimestre.objects.filter(
            periodo_escolar__tipo_calendario_id=tipo_calendario_id
        ).values("periodo_fechamento_id")
        registros = PeriodoFechamento.objects.filter(
            id__in=models.Subquery(vinculos)
        )
        if aplicacao is Aplicacao.SGP:
            registros = registros.filter(
                models.Q(aplicacao=aplicacao.value)
                | models.Q(aplicacao__isnull=True)
            )
        else:
            registros = registros.filter(aplicacao=aplicacao.value)
        return (
            registros.annotate(
                ordem_atualizacao=Coalesce("alterado_em", "criado_em")
            )
            .order_by("-ordem_atualizacao", "-id")
            .first()
        )
