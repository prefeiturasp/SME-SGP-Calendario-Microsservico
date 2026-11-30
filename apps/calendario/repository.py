"""Acesso ao banco do app calendario.

Única camada que executa queries ORM. Retorna dict ou tipos
primitivos, nunca instâncias de model.
"""

from collections.abc import Mapping, Sequence
from datetime import date, datetime, time
from typing import cast
from uuid import UUID, uuid4

from django.db import models
from django.db.models.functions import Lower, Trim
from django.utils import timezone

from apps.calendario.models import (
    FeriadoCalendario,
    Modalidade,
    TipoCalendario,
    PeriodoEscolar,
)

from apps.core.auditoria import SISTEMA, UsuarioAuditoria
from apps.core.constants import TipoFeriado
from apps.core.repository import RepositorioBase, RespostaPaginada
from apps.eventos.models import Evento
from apps.motor_dias_letivos.dominio.dados_calendario import Bimestre

MENSAGEM_PAGINACAO_NEGATIVA = (
    "Os parâmetros de paginação não podem ser negativos."
)

CAMPOS_PUBLICOS_TIPO_CALENDARIO = (
    "codigo_uuid",
    "nome",
    "ano_letivo",
    "periodo",
    "modalidade_codigo_uuid",
    "semestre",
    "migrado",
    "situacao",
    "possui_eventos",
    "criado_em",
    "criado_por",
    "criado_rf",
    "alterado_em",
    "alterado_por",
    "alterado_rf",
)


class RepositorioTipoCalendario(RepositorioBase[TipoCalendario]):
    """Persiste tipos de calendário com as operações compartilhadas."""

    def __init__(self) -> None:
        """Configura o model de tipo de calendário."""
        super().__init__(TipoCalendario)

    def listar(
        self,
        pagina_atual: int,
        tamanho_pagina: int,
    ) -> RespostaPaginada:
        """Lista tipos ativos sem expor suas chaves primárias.

        Args:
            pagina_atual: Número da página, iniciado em zero.
            tamanho_pagina: Quantidade máxima de itens da página.

        Returns:
            Itens enriquecidos e metadados da paginação.

        Raises:
            ValueError: Quando os parâmetros são negativos.
        """
        if pagina_atual < 0 or tamanho_pagina < 0:
            raise ValueError(MENSAGEM_PAGINACAO_NEGATIVA)
        registros = self._registros_enriquecidos().order_by("id")
        total_itens = registros.count()
        inicio = pagina_atual * tamanho_pagina
        fim = inicio + tamanho_pagina
        itens = [
            dict(registro)
            for registro in registros.values(*CAMPOS_PUBLICOS_TIPO_CALENDARIO)[
                inicio:fim
            ]
        ]
        return {
            "itens": itens,
            "tamanho_pagina": tamanho_pagina,
            "total_itens": total_itens,
            "pagina_atual": pagina_atual,
        }

    def inserir(
        self,
        dados: Mapping[str, object],
        usuario: UsuarioAuditoria = SISTEMA,
    ) -> dict[str, object]:
        """Insere e retorna um tipo identificado por UUID.

        Args:
            dados: Valores internos validados para persistência.
            usuario: Responsável pela criação.

        Returns:
            Dados enriquecidos do tipo criado.
        """
        instancia = TipoCalendario(**dados)
        instancia.marcar_criacao(usuario)
        instancia.save()
        return self.obter_por_uuid(instancia.codigo_uuid)

    def obter_por_uuid(self, codigo_uuid: UUID | str) -> dict[str, object]:
        """Obtém um tipo ativo pelo UUID público.

        Args:
            codigo_uuid: Identificador público do tipo de calendário.

        Returns:
            Dados enriquecidos sem a chave primária interna.

        Raises:
            ObjectDoesNotExist: Quando o registro não existe ou foi excluído.
        """
        registro = (
            self._registros_enriquecidos()
            .values(*CAMPOS_PUBLICOS_TIPO_CALENDARIO)
            .get(codigo_uuid=codigo_uuid)
        )
        return cast(dict[str, object], registro)

    def atualizar_por_uuid(
        self,
        codigo_uuid: UUID | str,
        dados: Mapping[str, object],
        usuario: UsuarioAuditoria = SISTEMA,
    ) -> dict[str, object]:
        """Atualiza um tipo localizado pelo UUID público.

        Args:
            codigo_uuid: Identificador público do tipo de calendário.
            dados: Valores internos validados para substituição.
            usuario: Responsável pela alteração.

        Returns:
            Dados enriquecidos do tipo atualizado.

        Raises:
            ObjectDoesNotExist: Quando o registro não existe ou foi excluído.
        """
        instancia = self.gerenciador.get(
            codigo_uuid=codigo_uuid,
            excluido=False,
        )
        for campo, valor in dados.items():
            setattr(instancia, campo, valor)
        instancia.marcar_alteracao(usuario)
        instancia.save()
        return self.obter_por_uuid(codigo_uuid)

    def excluir_por_uuid(
        self,
        codigo_uuid: UUID | str,
        usuario: UsuarioAuditoria = SISTEMA,
    ) -> int:
        """Exclui logicamente um tipo localizado pelo UUID público.

        Args:
            codigo_uuid: Identificador público do tipo de calendário.
            usuario: Responsável pela exclusão.

        Returns:
            Quantidade de registros excluídos.
        """
        return self.gerenciador.filter(
            codigo_uuid=codigo_uuid,
            excluido=False,
        ).update(
            excluido=True,
            alterado_em=timezone.now(),
            alterado_por=usuario.nome,
            alterado_rf=usuario.rf,
        )

    def excluir_por_uuids(
        self,
        codigos_uuid: list[UUID],
        usuario: UsuarioAuditoria = SISTEMA,
    ) -> int:
        """Exclui logicamente os tipos localizados pelos UUIDs públicos."""
        return self.gerenciador.filter(
            codigo_uuid__in=codigos_uuid,
            excluido=False,
        ).update(
            excluido=True,
            alterado_em=timezone.now(),
            alterado_por=usuario.nome,
            alterado_rf=usuario.rf,
        )

    def possui_eventos_por_uuids(self, codigos_uuid: list[UUID]) -> bool:
        """Informa se algum tipo identificado possui eventos vinculados."""
        return Evento.objects.filter(
            tipo_calendario__codigo_uuid__in=codigos_uuid
        ).exists()

    def _registros_enriquecidos(self) -> models.QuerySet[TipoCalendario]:
        """Monta a consulta comum dos retornos públicos do repository.

        Returns:
            Tipos ativos com UUID da modalidade e indicador de eventos.
        """
        eventos = Evento.objects.filter(
            tipo_calendario_id=models.OuterRef("pk")
        )
        return self.gerenciador.filter(excluido=False).annotate(
            modalidade_codigo_uuid=models.F("modalidade__codigo_uuid"),
            possui_eventos=models.Exists(eventos),
        )

    def existe_com_nome(
        self,
        nome: str,
        codigo_uuid_desconsiderado: UUID | str | None = None,
    ) -> bool:
        """Verifica se existe um tipo ativo com o nome normalizado.

        Args:
            nome: Nome sem espaços nas extremidades.
            codigo_uuid_desconsiderado: Registro ignorado na comparação.

        Returns:
            ``True`` quando outro registro ativo possui o mesmo nome.
        """
        registros = (
            self.gerenciador.filter(excluido=False)
            .annotate(nome_normalizado=Lower(Trim("nome")))
            .filter(nome_normalizado=nome.strip().lower())
        )
        if codigo_uuid_desconsiderado is not None:
            registros = registros.exclude(
                codigo_uuid=codigo_uuid_desconsiderado
            )
        return registros.exists()

    def possui_eventos(self, codigo_uuid: UUID | str) -> bool:
        """Informa se existe qualquer evento vinculado ao tipo.

        A consulta considera também eventos excluídos logicamente.

        Args:
            codigo_uuid: Identificador público do tipo de calendário.

        Returns:
            ``True`` quando existe ao menos um evento vinculado.
        """
        return self.gerenciador.filter(
            codigo_uuid=codigo_uuid,
            eventos__isnull=False,
        ).exists()


class RepositorioModalidade:
    """Consulta modalidades de ensino."""

    def __init__(self) -> None:
        """Configura o gerenciador de modalidades."""
        self.gerenciador = cast(
            models.Manager[Modalidade],
            Modalidade._default_manager,
        )

    def listar(
        self,
        pagina_atual: int,
        tamanho_pagina: int,
    ) -> RespostaPaginada:
        """Lista uma página de modalidades ordenadas pelo identificador.

        Args:
            pagina_atual: Número da página, iniciado em zero.
            tamanho_pagina: Quantidade máxima de itens da página.

        Returns:
            Itens da página e metadados da paginação.

        Raises:
            ValueError: Quando os parâmetros são negativos.
        """
        if pagina_atual < 0 or tamanho_pagina < 0:
            raise ValueError(MENSAGEM_PAGINACAO_NEGATIVA)

        registros = self.gerenciador.order_by(Modalidade._meta.pk.name)
        total_itens = registros.count()
        inicio = pagina_atual * tamanho_pagina
        fim = inicio + tamanho_pagina
        itens = [
            dict(registro)
            for registro in registros.values("descricao", "codigo_uuid")[
                inicio:fim
            ]
        ]
        return {
            "itens": itens,
            "tamanho_pagina": tamanho_pagina,
            "total_itens": total_itens,
            "pagina_atual": pagina_atual,
        }

    def obter_por_uuid(self, codigo_uuid: UUID | str) -> dict[str, object]:
        """Obtém uma modalidade pelo UUID público.

        Args:
            codigo_uuid: Identificador público da modalidade.

        Returns:
            Modalidade persistida no formato de dicionário.

        Raises:
            ObjectDoesNotExist: Quando a modalidade não existe.
        """
        registro = self.gerenciador.values().get(codigo_uuid=codigo_uuid)
        return cast(dict[str, object], registro)

      
class RepositorioPeriodoEscolar:
    """Consulta e grava os períodos escolares."""

    _CAMPOS_DATA = (
        "periodo_inicio",
        "periodo_fim",
        "criado_em",
        "alterado_em",
    )

    def obter_calendario(
        self, codigo_uuid: UUID, *, bloquear: bool = False
    ) -> dict[str, object]:
        """Busca o calendário e permite bloquear o registro para gravação."""
        registros = TipoCalendario.objects.filter(excluido=False)
        if bloquear:
            registros = registros.select_for_update()
        return cast(
            dict[str, object],
            registros.values("id", "codigo_uuid", "ano_letivo", "periodo").get(
                codigo_uuid=codigo_uuid
            ),
        )

    def listar(self, tipo_calendario_id: int) -> list[dict[str, object]]:
        """Lista os bimestres do calendário em ordem numérica."""
        campos = (
            "codigo_uuid",
            "bimestre",
            "periodo_inicio",
            "periodo_fim",
            "criado_em",
            "criado_por",
            "criado_rf",
            "alterado_em",
            "alterado_por",
            "alterado_rf",
        )
        registros = list(
            PeriodoEscolar.objects.filter(
                tipo_calendario_id=tipo_calendario_id
            )
            .order_by("bimestre")
            .values(*campos)
        )
        fuso = timezone.get_default_timezone()
        for registro in registros:
            for campo in self._CAMPOS_DATA:
                valor = registro[campo]
                if isinstance(valor, datetime):
                    registro[campo] = (
                        timezone.make_aware(valor, fuso)
                        if timezone.is_naive(valor)
                        else timezone.localtime(valor, fuso)
                    )
        return registros

    @staticmethod
    def _preparar_timestamps(
        registro: PeriodoEscolar, campos: list[str]
    ) -> None:
        """Ajusta as datas para as colunas sem fuso do PostgreSQL.

        O banco armazena o horário local, sem offset. A conversão evita
        gravar o equivalente em UTC nessas colunas.
        """
        for campo in campos:
            setattr(
                registro,
                campo,
                models.Func(
                    models.Value(timezone.get_default_timezone_name()),
                    models.Value(getattr(registro, campo)),
                    function="timezone",
                    output_field=models.DateTimeField(),
                ),
            )

    def salvar(
        self,
        tipo_calendario_id: int,
        bimestres: list[Bimestre],
        usuario: UsuarioAuditoria,
        *,
        alterar: bool,
    ) -> None:
        """Salva os bimestres na transação aberta pelo serviço.

        Na alteração, mantém os identificadores e os dados de criação.
        """
        for bimestre in bimestres:
            if alterar:
                registro = PeriodoEscolar.objects.get(
                    tipo_calendario_id=tipo_calendario_id,
                    bimestre=bimestre.numero,
                )
                registro.alterado_em = timezone.now()
                registro.alterado_por = usuario.nome
                registro.alterado_rf = usuario.rf
            else:
                registro = PeriodoEscolar(
                    tipo_calendario_id=tipo_calendario_id,
                    bimestre=bimestre.numero,
                    codigo_uuid=uuid4(),
                    criado_em=timezone.now(),
                    criado_por=usuario.nome,
                    criado_rf=usuario.rf,
                )
            registro.periodo_inicio = timezone.make_aware(
                datetime.combine(bimestre.inicio, time.min),
                timezone.get_default_timezone(),
            )
            registro.periodo_fim = timezone.make_aware(
                datetime.combine(bimestre.fim, time.min),
                timezone.get_default_timezone(),
            )
            self._preparar_timestamps(
                registro,
                [
                    "periodo_inicio",
                    "periodo_fim",
                    "alterado_em" if alterar else "criado_em",
                ],
            )
            if alterar:
                registro.save(
                    update_fields=[
                        "periodo_inicio",
                        "periodo_fim",
                        "alterado_em",
                        "alterado_por",
                        "alterado_rf",
                    ]
                )
            else:
                registro.save()

CAMPOS_ITEM_FERIADO = ("codigo_uuid", "nome", "abrangencia", "tipo")
CAMPOS_PUBLICOS_FERIADO = (
    *CAMPOS_ITEM_FERIADO,
    "data_feriado",
    "ativo",
    "possui_eventos",
    "criado_em",
    "criado_por",
    "criado_rf",
    "alterado_em",
    "alterado_por",
    "alterado_rf",
)
CAMPOS_ATIVOS_FERIADO = ("id", *CAMPOS_ITEM_FERIADO, "data_feriado")
CAMPOS_ALTERACAO_FERIADO = ("codigo_uuid", "nome", "possui_eventos")


class RepositorioFeriadoCalendario(RepositorioBase[FeriadoCalendario]):
    """Persiste os tipos de feriado do catálogo."""

    def __init__(self) -> None:
        """Configura o model de tipo de feriado."""
        super().__init__(FeriadoCalendario)

    def listar(
        self,
        pagina_atual: int,
        tamanho_pagina: int,
        nome: str | None = None,
        abrangencia: int | None = None,
        tipo: int | None = None,
    ) -> RespostaPaginada:
        """Lista uma página dos tipos de feriado ativos.

        Args:
            pagina_atual: Número da página, iniciado em zero.
            tamanho_pagina: Quantidade máxima de itens da página.
            nome: Parte do nome, sem diferenciar maiúsculas.
            abrangencia: Código da abrangência.
            tipo: Código do tipo.

        Returns:
            Itens com código, nome, abrangência e tipo, ordenados pelo
            nome, e os metadados da paginação.

        Raises:
            ValueError: Quando os parâmetros de paginação são negativos.
        """
        if pagina_atual < 0 or tamanho_pagina < 0:
            raise ValueError(MENSAGEM_PAGINACAO_NEGATIVA)
        registros = self.gerenciador.filter(excluido=False, ativo=True)
        if nome and nome.strip():
            registros = registros.filter(nome__icontains=nome.strip())
        if abrangencia is not None:
            registros = registros.filter(abrangencia=abrangencia)
        if tipo is not None:
            registros = registros.filter(tipo=tipo)
        registros = registros.order_by("nome", "id")
        total_itens = registros.count()
        inicio = pagina_atual * tamanho_pagina
        fim = inicio + tamanho_pagina
        itens = [
            dict(registro)
            for registro in registros.values(*CAMPOS_ITEM_FERIADO)[inicio:fim]
        ]
        return {
            "itens": itens,
            "tamanho_pagina": tamanho_pagina,
            "total_itens": total_itens,
            "pagina_atual": pagina_atual,
        }

    def inserir(
        self,
        dados: Mapping[str, object],
        usuario: UsuarioAuditoria = SISTEMA,
    ) -> dict[str, object]:
        """Insere e retorna um tipo de feriado identificado por UUID.

        Args:
            dados: Valores validados para persistência.
            usuario: Responsável pela criação.

        Returns:
            Dados públicos do tipo criado.
        """
        instancia = FeriadoCalendario(**dados)
        instancia.marcar_criacao(usuario)
        instancia.save()
        return self.obter_por_uuid(instancia.codigo_uuid)

    def obter_por_uuid(self, codigo_uuid: UUID | str) -> dict[str, object]:
        """Obtém um tipo de feriado não excluído, ativo ou inativo.

        Args:
            codigo_uuid: Identificador público do tipo de feriado.

        Returns:
            Dados públicos, com a auditoria e ``possui_eventos``.

        Raises:
            ObjectDoesNotExist: Quando o registro não existe ou foi
                excluído.
        """
        registro = (
            self._registros_enriquecidos()
            .values(*CAMPOS_PUBLICOS_FERIADO)
            .get(codigo_uuid=codigo_uuid)
        )
        return cast(dict[str, object], registro)

    def atualizar_por_uuid(
        self,
        codigo_uuid: UUID | str,
        dados: Mapping[str, object],
        usuario: UsuarioAuditoria = SISTEMA,
    ) -> dict[str, object]:
        """Atualiza um tipo de feriado localizado pelo UUID público.

        Grava só os campos alterados e a autoria: regravar ``criado_em``,
        lido sem fuso de uma coluna ``timestamp``, deslocaria a data de
        criação pelo fuso.

        Args:
            codigo_uuid: Identificador público do tipo de feriado.
            dados: Valores validados para substituição.
            usuario: Responsável pela alteração.

        Returns:
            Dados públicos do tipo atualizado.

        Raises:
            ObjectDoesNotExist: Quando o registro não existe ou foi
                excluído.
        """
        instancia = self.gerenciador.get(
            codigo_uuid=codigo_uuid,
            excluido=False,
        )
        for campo, valor in dados.items():
            setattr(instancia, campo, valor)
        instancia.marcar_alteracao(usuario)
        instancia.save(
            update_fields=[
                *dados,
                "alterado_em",
                "alterado_por",
                "alterado_rf",
            ]
        )
        return self.obter_por_uuid(codigo_uuid)

    def excluir_por_uuids(
        self,
        codigos_uuid: Sequence[UUID],
        usuario: UsuarioAuditoria = SISTEMA,
    ) -> int:
        """Exclui logicamente os tipos de feriado dos UUIDs informados.

        Args:
            codigos_uuid: Identificadores públicos dos tipos de feriado.
            usuario: Responsável pela exclusão.

        Returns:
            Quantidade de registros excluídos.
        """
        return self.gerenciador.filter(
            codigo_uuid__in=codigos_uuid,
            excluido=False,
        ).update(
            excluido=True,
            alterado_em=timezone.now(),
            alterado_por=usuario.nome,
            alterado_rf=usuario.rf,
        )

    def existe_com_nome(
        self,
        nome: str,
        tipo: int,
        ano: int,
        codigo_uuid_desconsiderado: UUID | str | None = None,
    ) -> bool:
        """Verifica se outro tipo de feriado não excluído usa o nome.

        O nome é comparado sem espaços nas extremidades e sem diferenciar
        maiúsculas. No Fixo, é único entre os fixos; no Móvel, é único no
        ano da data.

        Args:
            nome: Nome a conferir.
            tipo: Código do tipo.
            ano: Ano da data do feriado; usado só no Móvel.
            codigo_uuid_desconsiderado: Registro ignorado na comparação.

        Returns:
            ``True`` quando o nome já está em uso.
        """
        registros = (
            self.gerenciador.filter(excluido=False, tipo=tipo)
            .annotate(nome_sem_espacos=Trim("nome"))
            .filter(nome_sem_espacos__iexact=nome.strip())
        )
        if tipo == TipoFeriado.MOVEL:
            registros = registros.filter(
                data_feriado__gte=date(ano, 1, 1),
                data_feriado__lt=date(ano + 1, 1, 1),
            )
        if codigo_uuid_desconsiderado is not None:
            registros = registros.exclude(
                codigo_uuid=codigo_uuid_desconsiderado
            )
        return registros.exists()

    def obter_para_alteracao(
        self,
        codigos_uuid: Sequence[UUID],
    ) -> list[dict[str, object]]:
        """Obtém e trava os tipos de feriado não excluídos.

        Deve ser chamado dentro de ``transaction.atomic``: no PostgreSQL,
        ``select_for_update`` mantém as linhas travadas até o fim da
        transação, e um evento novo ligado a elas espera a trava.

        Args:
            codigos_uuid: Identificadores públicos dos tipos de feriado.

        Returns:
            Código, nome e ``possui_eventos`` dos registros encontrados.
        """
        travados = list(
            self.gerenciador.select_for_update()
            .filter(codigo_uuid__in=codigos_uuid, excluido=False)
            .order_by("pk")
            .values_list("pk", flat=True)
        )
        registros = (
            self._registros_enriquecidos()
            .filter(pk__in=travados)
            .order_by("pk")
            .values(*CAMPOS_ALTERACAO_FERIADO)
        )
        return [dict(registro) for registro in registros]

    def listar_ativos(self) -> list[dict[str, object]]:
        """Lista todos os tipos de feriado ativos e não excluídos.

        Uso interno do domínio (inserir feriados nos calendários e o
        motor de dias letivos): traz o ``id`` que ``evento.feriado_id``
        referencia.

        Returns:
            Registros ordenados pela data e pelo nome.
        """
        registros = (
            self.gerenciador.filter(excluido=False, ativo=True)
            .order_by("data_feriado", "nome")
            .values(*CAMPOS_ATIVOS_FERIADO)
        )
        return [dict(registro) for registro in registros]

    def _registros_enriquecidos(self) -> models.QuerySet[FeriadoCalendario]:
        """Monta a consulta comum dos retornos públicos do repository.

        Qualquer evento conta, inclusive os excluídos, como no legado
        (``ExisteEventoPorFeriadoId``).

        Returns:
            Tipos de feriado não excluídos com o indicador de eventos.
        """
        eventos = Evento.objects.filter(feriado_id=models.OuterRef("pk"))
        return self.gerenciador.filter(excluido=False).annotate(
            possui_eventos=models.Exists(eventos)
        )
