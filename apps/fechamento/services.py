"""Regras de negócio do app fechamento."""

from collections.abc import Mapping, Sequence
from datetime import date, datetime
from typing import Any, TypedDict, cast
from uuid import UUID, uuid4

from django.core.exceptions import ObjectDoesNotExist
from django.db import transaction
from django.utils import timezone

from apps.abrangencia.conferencia import ConferenciaAbrangencia
from apps.abrangencia.constants import TipoNivelAcesso
from apps.abrangencia.services import ServicoAbrangencia
from apps.core.auditoria import SISTEMA, UsuarioAuditoria
from apps.core.constants import (
    PAGINA_PADRAO_PAGINACAO,
    QUANTIDADE_REGISTROS_MAXIMO,
    QUANTIDADE_REGISTROS_PADRAO,
    Aplicacao,
    CodigoTipoEvento,
    StatusEvento,
)
from apps.core.repository import RespostaPaginada
from apps.eventos.repository import (
    RepositorioEvento,
    RepositorioEventoFechamento,
    RepositorioTipoEvento,
)
from apps.fechamento.erros import (
    MENSAGEM_APLICACAO_INVALIDA,
    MENSAGEM_BIMESTRES_AUSENTES,
    MENSAGEM_BIMESTRES_DUPLICADOS,
    MENSAGEM_CALENDARIO_NAO_ENCONTRADO,
    MENSAGEM_PERIODO_INVALIDO,
    MENSAGEM_PERIODOS_INCONSISTENTES,
    MENSAGEM_PERIODOS_NAO_ENCONTRADOS,
    MENSAGEM_TIPO_EVENTO_FECHAMENTO_NAO_ENCONTRADO,
    PERIODO_FECHAMENTO_APLICACAO_INVALIDA,
    PERIODO_FECHAMENTO_BIMESTRES_AUSENTES,
    PERIODO_FECHAMENTO_BIMESTRES_DUPLICADOS,
    PERIODO_FECHAMENTO_CALENDARIO_NAO_ENCONTRADO,
    PERIODO_FECHAMENTO_DATAS_INVALIDAS,
    PERIODO_FECHAMENTO_PERIODO_INVALIDO,
    PERIODO_FECHAMENTO_PERIODOS_CONCOMITANTES,
    PERIODO_FECHAMENTO_PERIODOS_INCONSISTENTES,
    PERIODO_FECHAMENTO_PERIODOS_NAO_ENCONTRADOS,
    PERIODO_FECHAMENTO_TIPO_EVENTO_NAO_ENCONTRADO,
    CodigoErroReabertura,
    PeriodoFechamentoError,
    erro_reabertura,
)
from apps.fechamento.repository import (
    RepositorioPeriodoFechamento,
    RepositorioReabertura,
)
from apps.fechamento.validators import (
    abrangencia,
    validar_bimestres,
    validar_periodo,
    validar_sobreposicao,
)
from apps.institucional.services import ServicoInstitucional
from apps.motor_dias_letivos.dominio.dados_calendario import Escopo
from apps.motor_dias_letivos.dominio.politicas_calendario import obter_politica
from apps.motor_dias_letivos.services import registrar_mudanca_no_calendario


def _escopo_informado(
    dados: Mapping[str, Any],
) -> tuple[str | None, str | None]:
    """Lê os códigos de DRE e UE recebidos; vazio vale como nulo."""
    return dados.get("dre_codigo") or None, dados.get("ue_codigo") or None


class ServicoReabertura:
    """Define os casos de uso da reabertura de fechamento."""

    def __init__(
        self,
        repositorio: RepositorioReabertura | None = None,
        servico_institucional: ServicoInstitucional | None = None,
        *,
        abrangencia: ConferenciaAbrangencia,
    ) -> None:
        """Configura o repositório e a abrangência do usuário.

        Args:
            repositorio: Consultas e gravações de reabertura.
            servico_institucional: Consulta das DREs e UEs no EOL.
            abrangencia: Escopos que o perfil ativo consulta e grava.
        """
        self._repositorio = repositorio or RepositorioReabertura()
        self._servico_institucional = (
            servico_institucional or ServicoInstitucional()
        )
        self._abrangencia = abrangencia

    def listar(self, filtro: Mapping[str, Any]) -> RespostaPaginada:
        """Lista uma página das reaberturas de um escopo do calendário.

        Args:
            filtro: Código UUID do calendário (obrigatório), códigos da
                DRE e da UE (vazios valem "Todas") e paginação, com a
                página a partir de 1.

        Returns:
            Itens da página com a quantidade de bimestres do calendário,
            e metadados da paginação com a página a partir de 1.

        Raises:
            ErroDominio: ``UE_SEM_DRE`` quando a UE vem sem DRE,
                ``CALENDARIO_NAO_ENCONTRADO`` quando o calendário não
                existe ou foi excluído e ``PERMISSION_DENIED`` quando o
                escopo está fora da abrangência do usuário.
        """
        dre_codigo = filtro.get("dre_codigo") or None
        ue_codigo = filtro.get("ue_codigo") or None
        if ue_codigo and not dre_codigo:
            raise erro_reabertura(CodigoErroReabertura.UE_SEM_DRE)
        calendario = self._calendario(filtro["tipo_calendario_uuid"])
        self._abrangencia.conferir_visao(calendario, dre_codigo, ue_codigo)
        pagina = filtro.get("pagina_atual") or PAGINA_PADRAO_PAGINACAO
        tamanho = min(
            filtro.get("tamanho_pagina") or QUANTIDADE_REGISTROS_PADRAO,
            QUANTIDADE_REGISTROS_MAXIMO,
        )
        resposta = self._repositorio.listar_por_escopo(
            calendario["id"], dre_codigo, ue_codigo, pagina - 1, tamanho
        )
        quantidade = obter_politica(calendario["periodo"]).quantidade_bimestres
        itens = [
            {**item, "quantidade_bimestres_calendario": quantidade}
            for item in resposta["itens"]
        ]
        return {**resposta, "itens": itens, "pagina_atual": pagina}

    def obter(self, codigo_uuid: UUID) -> dict[str, Any]:
        """Obtém uma reabertura com a abrangência e a auditoria.

        Args:
            codigo_uuid: Código UUID da reabertura.

        Returns:
            Dados da reabertura.

        Raises:
            ErroDominio: ``REABERTURA_NAO_ENCONTRADA`` quando ela não
                existe, foi excluída ou recusada e ``PERMISSION_DENIED``
                quando está fora da abrangência do usuário.
        """
        try:
            reabertura = self._repositorio.obter_por_uuid(codigo_uuid)
        except ObjectDoesNotExist:
            raise erro_reabertura(
                CodigoErroReabertura.REABERTURA_NAO_ENCONTRADA
            ) from None
        self._abrangencia.conferir_visao(
            reabertura, reabertura["dre_codigo"], reabertura["ue_codigo"]
        )
        return {
            **reabertura,
            "quantidade_bimestres_calendario": obter_politica(
                reabertura["periodo"]
            ).quantidade_bimestres,
            "abrangencia": abrangencia(
                reabertura["dre_codigo"], reabertura["ue_codigo"]
            ),
        }

    def cadastrar(
        self, dados: Mapping[str, Any], usuario: UsuarioAuditoria
    ) -> dict[str, Any]:
        """Cadastra uma reabertura aprovada no escopo do usuário.

        Não cria evento e não depende do período de fechamento.

        Args:
            dados: Calendário, DRE, UE, descrição, datas e bimestres.
            usuario: Quem fez o cadastro.

        Returns:
            Dados da reabertura criada.

        Raises:
            ErroDominio: Quando alguma regra da reabertura é violada.
        """
        self._abrangencia.conferir_escrita(
            self._calendario(dados["tipo_calendario_uuid"]),
            *_escopo_informado(dados),
        )
        escopo = self._escopo(*_escopo_informado(dados))
        with transaction.atomic():
            calendario = self._calendario(
                dados["tipo_calendario_uuid"], bloquear=True
            )
            campos = self._validar(dados, calendario, escopo, ignorar_id=None)
            codigo_uuid = self._repositorio.inserir(
                campos, dados["bimestres"], usuario
            )
        return self.obter(codigo_uuid)

    def alterar(
        self,
        codigo_uuid: UUID,
        dados: Mapping[str, Any],
        usuario: UsuarioAuditoria,
    ) -> dict[str, Any]:
        """Altera uma reabertura; o calendário dela não muda.

        Args:
            codigo_uuid: Código UUID da reabertura.
            dados: Calendário, DRE, UE, descrição, datas e bimestres.
            usuario: Quem fez a alteração.

        Returns:
            Dados da reabertura alterada.

        Raises:
            ErroDominio: ``REABERTURA_NAO_ENCONTRADA``,
                ``CALENDARIO_NAO_PODE_SER_ALTERADO``, ``PERMISSION_DENIED``
                quando o escopo atual ou o novo está fora da abrangência
                do usuário, ou outra regra da reabertura violada.
        """
        atual = self._para_alteracao(codigo_uuid, dados)
        calendario = self._calendario(atual["tipo_calendario__codigo_uuid"])
        self._abrangencia.conferir_escrita(
            calendario, atual["dre_id"], atual["ue_id"]
        )
        self._abrangencia.conferir_escrita(
            calendario, *_escopo_informado(dados)
        )
        escopo = self._escopo(*_escopo_informado(dados))
        with transaction.atomic():
            atual = self._para_alteracao(codigo_uuid, dados, bloquear=True)
            calendario = self._calendario(
                atual["tipo_calendario__codigo_uuid"], bloquear=True
            )
            self._abrangencia.conferir_escrita(
                calendario, atual["dre_id"], atual["ue_id"]
            )
            campos = self._validar(
                dados, calendario, escopo, ignorar_id=atual["id"]
            )
            self._repositorio.atualizar(
                atual["id"], campos, dados["bimestres"], usuario
            )
        return self.obter(codigo_uuid)

    def excluir(
        self, codigos_uuid: Sequence[UUID], usuario: UsuarioAuditoria
    ) -> None:
        """Exclui logicamente as reaberturas, todas ou nenhuma.

        Args:
            codigos_uuid: Códigos UUID das reaberturas.
            usuario: Quem fez a exclusão.

        Raises:
            ErroDominio: ``EXCLUSAO_SEM_REGISTROS`` quando algum código
                não é de uma reabertura ativa e ``PERMISSION_DENIED``
                quando alguma está fora da abrangência do usuário; nesses
                casos nada é excluído.
        """
        codigos = set(codigos_uuid)
        with transaction.atomic():
            reaberturas = self._repositorio.listar_ativas(list(codigos))
            if len(reaberturas) != len(codigos):
                raise erro_reabertura(
                    CodigoErroReabertura.EXCLUSAO_SEM_REGISTROS
                )
            for reabertura in reaberturas:
                self._abrangencia.conferir_escrita(
                    reabertura,
                    reabertura["dre_codigo"],
                    reabertura["ue_codigo"],
                )
            self._repositorio.excluir(
                [reabertura["id"] for reabertura in reaberturas], usuario
            )

    def _validar(
        self,
        dados: Mapping[str, Any],
        calendario: Mapping[str, Any],
        escopo: tuple[str | None, str | None],
        ignorar_id: int | None,
    ) -> dict[str, Any]:
        """Aplica as regras de gravação e monta os campos.

        Args:
            dados: Dados recebidos.
            calendario: Id, ano letivo, modalidade e período do calendário.
            escopo: Códigos EOL da DRE e da UE, já validados.
            ignorar_id: Reabertura em alteração, que não conflita
                consigo mesma.

        Returns:
            Campos para gravar, com os códigos EOL de DRE e UE.

        Raises:
            ErroDominio: Quando alguma regra da reabertura é violada ou o
                escopo está fora da abrangência do usuário.
        """
        dre_id, ue_id = escopo
        self._abrangencia.conferir_escrita(calendario, dre_id, ue_id)
        validar_periodo(dados["data_inicio"], dados["data_fim"])
        validar_bimestres(
            dados["bimestres"],
            obter_politica(calendario["periodo"]).quantidade_bimestres,
        )
        validar_sobreposicao(
            dados["data_inicio"],
            dados["data_fim"],
            self._repositorio.listar_periodos_do_escopo(
                calendario["id"], dre_id, ue_id, ignorar_id
            ),
        )
        return {
            "descricao": dados["descricao"],
            "data_inicio": dados["data_inicio"],
            "data_fim": dados["data_fim"],
            "tipo_calendario_id": calendario["id"],
            "dre_id": dre_id,
            "ue_id": ue_id,
        }

    def _escopo(
        self, dre_codigo: str | None, ue_codigo: str | None
    ) -> tuple[str | None, str | None]:
        """Valida e devolve os códigos EOL do escopo.

        Args:
            dre_codigo: Código da DRE, ou nulo para toda a rede.
            ue_codigo: Código da UE, ou nulo para todas as UEs.

        Returns:
            Códigos EOL da DRE e da UE, nulos quando não informadas.

        Raises:
            ErroDominio: ``UE_SEM_DRE``, ``DRE_NAO_ENCONTRADA``,
                ``UE_NAO_ENCONTRADA`` ou ``UE_FORA_DA_DRE``.
        """
        if ue_codigo and not dre_codigo:
            raise erro_reabertura(CodigoErroReabertura.UE_SEM_DRE)
        if not dre_codigo:
            return None, None
        dre = self._servico_institucional.obter_dre(dre_codigo)
        if dre is None:
            raise erro_reabertura(CodigoErroReabertura.DRE_NAO_ENCONTRADA)
        if not ue_codigo:
            return dre_codigo, None
        ue = self._servico_institucional.obter_ue(ue_codigo)
        if ue is None:
            raise erro_reabertura(CodigoErroReabertura.UE_NAO_ENCONTRADA)
        if ue["dre_codigo"] != dre_codigo:
            raise erro_reabertura(CodigoErroReabertura.UE_FORA_DA_DRE)
        return dre_codigo, ue_codigo

    def _para_alteracao(
        self,
        codigo_uuid: UUID,
        dados: Mapping[str, Any],
        *,
        bloquear: bool = False,
    ) -> dict[str, Any]:
        """Obtém a reabertura que será alterada no mesmo calendário.

        Args:
            codigo_uuid: Código UUID da reabertura.
            dados: Dados recebidos, com o calendário informado.
            bloquear: Bloqueia a reabertura até o fim da transação.

        Returns:
            Id, código UUID do calendário e escopo gravado da reabertura.

        Raises:
            ErroDominio: ``REABERTURA_NAO_ENCONTRADA`` ou
                ``CALENDARIO_NAO_PODE_SER_ALTERADO``.
        """
        try:
            atual = self._repositorio.obter_para_alteracao(
                codigo_uuid, bloquear=bloquear
            )
        except ObjectDoesNotExist:
            raise erro_reabertura(
                CodigoErroReabertura.REABERTURA_NAO_ENCONTRADA
            ) from None
        if (
            dados["tipo_calendario_uuid"]
            != atual["tipo_calendario__codigo_uuid"]
        ):
            raise erro_reabertura(
                CodigoErroReabertura.CALENDARIO_NAO_PODE_SER_ALTERADO
            )
        return atual

    def _calendario(
        self, codigo_uuid: UUID, *, bloquear: bool = False
    ) -> dict[str, Any]:
        """Obtém o calendário ativo ou falha.

        Args:
            codigo_uuid: Código UUID do tipo de calendário.
            bloquear: Bloqueia o calendário até o fim da transação.

        Returns:
            Id, ano letivo, modalidade e período do calendário.

        Raises:
            ErroDominio: ``CALENDARIO_NAO_ENCONTRADO`` quando o calendário
                não existe ou foi excluído.
        """
        try:
            return self._repositorio.obter_calendario(
                codigo_uuid, bloquear=bloquear
            )
        except ObjectDoesNotExist:
            raise erro_reabertura(
                CodigoErroReabertura.CALENDARIO_NAO_ENCONTRADO
            ) from None


class PeriodoFechamentoBimestreConsulta(TypedDict):
    """Período de um bimestre exposto às regras internas."""

    id: int
    codigo_uuid: UUID | None
    periodo_escolar_id: int
    periodo_escolar_uuid: UUID | None
    bimestre: int
    inicio_fechamento: datetime
    final_fechamento: datetime


class PeriodoFechamentoConsulta(TypedDict):
    """Fechamento SME exposto às regras internas do microserviço."""

    id: int
    codigo_uuid: UUID | None
    tipo_calendario_id: int
    tipo_calendario_uuid: UUID
    aplicacao: Aplicacao
    dre_id: int | None
    ue_id: int | None
    eh_registro_existente: bool
    bimestres: list[PeriodoFechamentoBimestreConsulta]


class ServicoPeriodoFechamento:
    """Monta o contrato legado da abertura dos períodos de fechamento."""

    def __init__(
        self,
        repositorio: RepositorioPeriodoFechamento | None = None,
        repositorio_evento: RepositorioEvento | None = None,
        repositorio_tipo_evento: RepositorioTipoEvento | None = None,
        repositorio_evento_fechamento: (
            RepositorioEventoFechamento | None
        ) = None,
    ) -> None:
        """Configura o repositório da consulta."""
        self.repositorio = repositorio or RepositorioPeriodoFechamento()
        self.repositorio_evento = repositorio_evento or RepositorioEvento()
        self.repositorio_tipo_evento = (
            repositorio_tipo_evento or RepositorioTipoEvento()
        )
        self.repositorio_evento_fechamento = (
            repositorio_evento_fechamento or RepositorioEventoFechamento()
        )
        self.servico_abrangencia = ServicoAbrangencia()

    @staticmethod
    def normalizar_aplicacao(valor: object) -> Aplicacao:
        """Converte ausente, nulo ou zero em SGP e valida os demais."""
        if (
            valor is None
            or valor == ""
            or str(valor).strip().lower() == "null"
        ):
            return Aplicacao.SGP
        if isinstance(valor, bool):
            codigo = -1
        else:
            try:
                codigo = int(str(valor))
            except (TypeError, ValueError):
                codigo = -1
        if codigo == 0:
            return Aplicacao.SGP
        try:
            return Aplicacao(codigo)
        except ValueError as erro:
            raise PeriodoFechamentoError(
                PERIODO_FECHAMENTO_APLICACAO_INVALIDA,
                MENSAGEM_APLICACAO_INVALIDA,
            ) from erro

    def consultar(
        self,
        tipo_calendario_uuid: UUID,
        usuario: UsuarioAuditoria,
        aplicacao: object = None,
    ) -> dict[str, object]:
        """Consulta o fechamento ou usa os períodos como valores iniciais."""
        calendario, periodos, fechamento, aplicacao_normalizada = (
            self._carregar_consulta(tipo_calendario_uuid, aplicacao)
        )
        self._conferir_abrangencia(calendario, usuario)
        return self._formatar(
            calendario,
            periodos,
            fechamento,
            aplicacao_normalizada,
        )

    def obter_por_tipo_calendario_sme(
        self,
        tipo_calendario_uuid: UUID,
        aplicacao: object = Aplicacao.SGP,
    ) -> PeriodoFechamentoConsulta:
        """Disponibiliza os períodos de fechamento para regras internas.

        Quando ainda não existe fechamento persistido, reproduz o legado e
        usa as datas dos períodos escolares como valores iniciais.
        """
        calendario, periodos, fechamento, aplicacao_normalizada = (
            self._carregar_consulta(tipo_calendario_uuid, aplicacao)
        )
        bimestres_fechamento = cast(
            list[dict[str, object]],
            (fechamento or {}).get("bimestres", []),
        )
        por_periodo = {
            item["periodo_escolar_id"]: item for item in bimestres_fechamento
        }
        bimestres = [
            self._formatar_bimestre_interno(
                periodo,
                por_periodo.get(periodo["id"]),
            )
            for periodo in sorted(
                periodos,
                key=lambda item: cast(int, item["bimestre"]),
            )
        ]
        return {
            "id": cast(int, (fechamento or {}).get("id", 0)),
            "codigo_uuid": cast(
                UUID | None, (fechamento or {}).get("codigo_uuid")
            ),
            "tipo_calendario_id": cast(int, calendario["id"]),
            "tipo_calendario_uuid": cast(UUID, calendario["codigo_uuid"]),
            "aplicacao": aplicacao_normalizada,
            "dre_id": cast(int | None, (fechamento or {}).get("dre_id")),
            "ue_id": cast(int | None, (fechamento or {}).get("ue_id")),
            "eh_registro_existente": fechamento is not None,
            "bimestres": bimestres,
        }

    def _carregar_consulta(
        self,
        tipo_calendario_uuid: UUID,
        aplicacao: object,
    ) -> tuple[
        dict[str, object],
        list[dict[str, object]],
        dict[str, object] | None,
        Aplicacao,
    ]:
        """Carrega os dados usados pelos contratos interno e HTTP."""
        aplicacao_normalizada = self.normalizar_aplicacao(aplicacao)
        try:
            calendario = self.repositorio.obter_calendario(
                tipo_calendario_uuid=tipo_calendario_uuid,
                com_modalidade_uuid=True,
            )
        except ObjectDoesNotExist as erro:
            raise PeriodoFechamentoError(
                PERIODO_FECHAMENTO_CALENDARIO_NAO_ENCONTRADO,
                MENSAGEM_CALENDARIO_NAO_ENCONTRADO,
            ) from erro
        tipo_calendario_id = cast(int, calendario["id"])
        periodos = self.repositorio.listar_periodos(tipo_calendario_id)
        if not periodos:
            raise PeriodoFechamentoError(
                PERIODO_FECHAMENTO_PERIODOS_NAO_ENCONTRADOS,
                MENSAGEM_PERIODOS_NAO_ENCONTRADOS,
            )
        self._validar_periodos_do_calendario(calendario, periodos)
        fechamento = self.repositorio.obter_mais_recente(
            tipo_calendario_id, aplicacao_normalizada
        )
        return (
            calendario,
            periodos,
            fechamento,
            aplicacao_normalizada,
        )

    @staticmethod
    def _formatar_bimestre_interno(
        periodo: Mapping[str, object],
        fechamento: Mapping[str, object] | None,
    ) -> PeriodoFechamentoBimestreConsulta:
        """Monta o bimestre persistido ou inicializado pelo escolar."""
        return {
            "id": cast(int, (fechamento or {}).get("id", 0)),
            "codigo_uuid": cast(
                UUID | None, (fechamento or {}).get("codigo_uuid")
            ),
            "periodo_escolar_id": cast(int, periodo["id"]),
            "periodo_escolar_uuid": cast(UUID | None, periodo["codigo_uuid"]),
            "bimestre": cast(int, periodo["bimestre"]),
            "inicio_fechamento": cast(
                datetime,
                (fechamento or {}).get(
                    "inicio_fechamento", periodo["periodo_inicio"]
                ),
            ),
            "final_fechamento": cast(
                datetime,
                (fechamento or {}).get(
                    "final_fechamento", periodo["periodo_fim"]
                ),
            ),
        }

    def _conferir_abrangencia(
        self,
        calendario: Mapping[str, object],
        usuario: UsuarioAuditoria | None,
    ) -> None:
        """Valida o acesso quando a operação veio de usuário autenticado.

        Args:
            calendario: Tipo de calendário da operação.
            usuario: Usuário e perfil usados na validação, quando informados.

        Returns:
            None: A função apenas valida o acesso ao calendário.

        Raises:
            ErroDominio: Quando o calendário está fora da abrangência ou
                não é possível confirmar o acesso do usuário.
        """
        if usuario is None or usuario.perfil is None:
            return

        self.servico_abrangencia.conferir_tipo_calendario(
            usuario,
            cast(int, calendario["ano_letivo"]),
            cast(UUID | None, calendario["modalidade__codigo_uuid"]),
        )

    @transaction.atomic
    def salvar(
        self,
        dados: Mapping[str, object],
        usuario: UsuarioAuditoria = SISTEMA,
    ) -> int:
        """Insere ou altera o fechamento conforme o contrato do legado."""
        aplicacao = self.normalizar_aplicacao(dados.get("aplicacao"))
        tipo_calendario_uuid = cast(UUID, dados["tipoCalendarioId"])
        try:
            calendario = self.repositorio.obter_calendario(
                tipo_calendario_uuid=tipo_calendario_uuid,
                com_modalidade_uuid=True,
            )
        except ObjectDoesNotExist as erro:
            raise PeriodoFechamentoError(
                PERIODO_FECHAMENTO_CALENDARIO_NAO_ENCONTRADO,
                MENSAGEM_CALENDARIO_NAO_ENCONTRADO,
            ) from erro

        self._conferir_abrangencia(calendario, usuario)

        tipo_calendario_id = cast(int, calendario["id"])
        periodos = self.repositorio.listar_periodos(tipo_calendario_id)
        if not periodos:
            raise PeriodoFechamentoError(
                PERIODO_FECHAMENTO_PERIODOS_NAO_ENCONTRADOS,
                MENSAGEM_PERIODOS_NAO_ENCONTRADOS,
            )
        self._validar_periodos_do_calendario(calendario, periodos)
        bimestres = cast(
            Sequence[Mapping[str, object]], dados["fechamentosBimestres"]
        )
        self._validar_bimestres(bimestres, periodos)
        fechamento = self.repositorio.salvar(
            tipo_calendario_id,
            aplicacao,
            dados,
            bimestres,
            usuario,
        )
        self._sincronizar_eventos(
            tipo_calendario_id,
            cast(list[dict[str, object]], fechamento["bimestres"]),
            usuario,
        )
        registrar_mudanca_no_calendario(
            None,
            Escopo(tipo_calendario_id, None),
        )
        return cast(int, fechamento["id"])

    def _sincronizar_eventos(
        self,
        tipo_calendario_id: int,
        bimestres: Sequence[Mapping[str, object]],
        usuario: UsuarioAuditoria,
    ) -> None:
        """Cria ou atualiza o evento SME originado por cada fechamento."""
        try:
            tipo_evento = self.repositorio_tipo_evento.obter_ativo_por_codigo(
                CodigoTipoEvento.FECHAMENTO_BIMESTRE
            )
        except ObjectDoesNotExist as erro:
            raise PeriodoFechamentoError(
                PERIODO_FECHAMENTO_TIPO_EVENTO_NAO_ENCONTRADO,
                MENSAGEM_TIPO_EVENTO_FECHAMENTO_NAO_ENCONTRADO,
            ) from erro

        for bimestre in bimestres:
            fechamento_id = cast(int, bimestre["id"])
            vinculo = self.repositorio_evento_fechamento.obter_por_fechamento(
                fechamento_id,
                bloquear=True,
            )
            campos = self._campos_evento(
                tipo_calendario_id,
                tipo_evento,
                bimestre,
            )
            evento_id = cast(int | None, (vinculo or {}).get("evento_id"))
            if evento_id is None:
                evento = self.repositorio_evento.inserir(
                    {**campos, "codigo_uuid": uuid4()},
                    usuario,
                )
                evento_id = cast(int, evento["id"])
            else:
                self.repositorio_evento.atualizar_incluindo_excluido(
                    evento_id,
                    campos,
                    usuario,
                )
            self.repositorio_evento_fechamento.garantir_vinculo(
                evento_id,
                fechamento_id,
                usuario,
            )

    @staticmethod
    def _campos_evento(
        tipo_calendario_id: int,
        tipo_evento: Mapping[str, object],
        bimestre: Mapping[str, object],
    ) -> dict[str, object]:
        """Monta o evento de fechamento com abrangência de toda a rede."""
        numero = bimestre["periodo_escolar__bimestre"]
        return {
            "nome": f"Fechamento do {numero}º bimestre",
            "descricao": None,
            "data_inicio": ServicoPeriodoFechamento._data(
                bimestre["inicio_fechamento"]
            ),
            "data_fim": ServicoPeriodoFechamento._data(
                bimestre["final_fechamento"]
            ),
            "letivo": str(tipo_evento["letivo"]),
            "feriado_id": None,
            "tipo_calendario_id": tipo_calendario_id,
            "tipo_evento_id": tipo_evento["id"],
            "dre_id": None,
            "ue_id": None,
            "evento_pai_id": None,
            "migrado": False,
            "status": StatusEvento.APROVADO,
            "tipo_perfil_cadastro": TipoNivelAcesso.SME,
            "excluido": False,
        }

    @staticmethod
    def _data(valor: object) -> date:
        """Converte o horário persistido para a data usada pelo evento."""
        if isinstance(valor, datetime):
            return valor.date()
        return cast(date, valor)

    @staticmethod
    def _validar_periodos_do_calendario(
        calendario: Mapping[str, object],
        periodos: Sequence[Mapping[str, object]],
    ) -> None:
        """Confere a quantidade e a sequência exigidas pelo calendário."""
        quantidade = obter_politica(
            cast(int, calendario["periodo"])
        ).quantidade_bimestres
        numeros = [cast(int, item["bimestre"]) for item in periodos]
        if len(numeros) != quantidade or set(numeros) != set(
            range(1, quantidade + 1)
        ):
            raise PeriodoFechamentoError(
                PERIODO_FECHAMENTO_PERIODOS_INCONSISTENTES,
                MENSAGEM_PERIODOS_INCONSISTENTES,
            )

    @staticmethod
    def _validar_bimestres(
        bimestres: Sequence[Mapping[str, object]],
        periodos: Sequence[Mapping[str, object]],
    ) -> None:
        """Valida quantidade, IDs, datas e concomitância."""
        periodos_por_id = {
            cast(int, periodo["id"]): periodo for periodo in periodos
        }
        ids_recebidos = [
            cast(int, item["periodoEscolarId"]) for item in bimestres
        ]
        if len(ids_recebidos) != len(set(ids_recebidos)):
            raise PeriodoFechamentoError(
                PERIODO_FECHAMENTO_BIMESTRES_DUPLICADOS,
                MENSAGEM_BIMESTRES_DUPLICADOS,
            )
        ids_esperados = set(periodos_por_id)
        ids_informados = set(ids_recebidos)
        if ids_informados - ids_esperados:
            raise PeriodoFechamentoError(
                PERIODO_FECHAMENTO_PERIODO_INVALIDO,
                MENSAGEM_PERIODO_INVALIDO,
            )
        if ids_esperados - ids_informados:
            raise PeriodoFechamentoError(
                PERIODO_FECHAMENTO_BIMESTRES_AUSENTES,
                MENSAGEM_BIMESTRES_AUSENTES,
            )

        ordenados: list[tuple[int, datetime, datetime]] = []
        for item in bimestres:
            periodo_id = cast(int, item["periodoEscolarId"])
            periodo = periodos_por_id[periodo_id]
            numero = cast(int, periodo["bimestre"])
            numero_informado = item.get("bimestre")
            if numero_informado is not None and numero_informado != numero:
                raise PeriodoFechamentoError(
                    PERIODO_FECHAMENTO_PERIODO_INVALIDO,
                    MENSAGEM_PERIODO_INVALIDO,
                )
            inicio = cast(datetime, item["inicioDoFechamento"])
            final = cast(datetime, item["finalDoFechamento"])
            if inicio > final:
                raise PeriodoFechamentoError(
                    PERIODO_FECHAMENTO_DATAS_INVALIDAS,
                    "A data de início do fechamento do "
                    f"{numero}º Bimestre deve ser menor que a data final.",
                )
            ordenados.append((numero, inicio, final))

        ordenados.sort(key=lambda item: item[0])
        for anterior, atual in zip(ordenados, ordenados[1:], strict=False):
            if anterior[2] > atual[1]:
                raise PeriodoFechamentoError(
                    PERIODO_FECHAMENTO_PERIODOS_CONCOMITANTES,
                    "A data de início do fechamento do "
                    f"{atual[0]}º Bimestre deve ser maior que a data final "
                    f"do {anterior[0]}º Bimestre.",
                )

    def _formatar(
        self,
        calendario: dict[str, object],
        periodos: list[dict[str, object]],
        fechamento: dict[str, object] | None,
        aplicacao: Aplicacao,
    ) -> dict[str, object]:
        """Converte os dados para o contrato esperado pelo front legado."""
        bimestres_fechamento = cast(
            list[dict[str, object]],
            (fechamento or {}).get("bimestres", []),
        )
        por_periodo = {
            item["periodo_escolar_id"]: item for item in bimestres_fechamento
        }
        bimestres = [
            self._formatar_bimestre(
                periodo,
                por_periodo.get(periodo["id"]),
                calendario,
            )
            for periodo in periodos
        ]
        return {
            "id": (fechamento or {}).get("id", 0),
            "dreId": (fechamento or {}).get("dre_id"),
            "tipoCalendarioId": calendario["codigo_uuid"],
            "ueId": (fechamento or {}).get("ue_id"),
            "fechamentosBimestres": bimestres,
            "confirmouAlteracaoHierarquica": False,
            "ehRegistroExistente": fechamento is not None,
            "migrado": bool((fechamento or {}).get("migrado", False)),
            "aplicacao": aplicacao.value,
            **self._auditoria(fechamento or {}),
        }

    def _formatar_bimestre(
        self,
        periodo: dict[str, object],
        fechamento: dict[str, object] | None,
        calendario: dict[str, object],
    ) -> dict[str, object]:
        """Monta um bimestre com datas persistidas ou datas escolares."""
        inicio_periodo = cast(datetime, periodo["periodo_inicio"])
        fim_periodo = cast(datetime, periodo["periodo_fim"])
        return {
            "id": (fechamento or {}).get("id", 0),
            "bimestre": periodo["bimestre"],
            "periodoEscolarId": periodo["id"],
            "inicioDoFechamento": (fechamento or {}).get(
                "inicio_fechamento", inicio_periodo
            ),
            "finalDoFechamento": (fechamento or {}).get(
                "final_fechamento", fim_periodo
            ),
            "inicioMinimo": self._inicio_do_ano(inicio_periodo.year),
            "finalMaximo": self._fim_do_ano(inicio_periodo.year),
            "periodoEscolar": self._formatar_periodo(periodo, calendario),
            **self._auditoria(fechamento or {}),
        }

    def _formatar_periodo(
        self,
        periodo: dict[str, object],
        calendario: dict[str, object],
    ) -> dict[str, object]:
        """Monta o período sem depender do campo legado ``migrado``."""
        return {
            "id": periodo["id"],
            "codigoUuid": periodo["codigo_uuid"],
            "bimestre": periodo["bimestre"],
            "periodoInicio": periodo["periodo_inicio"],
            "periodoFim": periodo["periodo_fim"],
            "tipoCalendarioId": calendario["codigo_uuid"],
            "tipoCalendario": self._formatar_calendario(calendario),
            **self._auditoria(periodo),
        }

    def _formatar_calendario(
        self, calendario: dict[str, object]
    ) -> dict[str, object]:
        """Expõe a modalidade pelo UUID da tabela de modalidades."""
        return {
            "id": calendario["id"],
            "codigoUuid": calendario["codigo_uuid"],
            "anoLetivo": calendario["ano_letivo"],
            "nome": calendario["nome"],
            "periodo": calendario["periodo"],
            "modalidade": calendario["modalidade__codigo_uuid"],
            "semestre": calendario["semestre"],
            "situacao": calendario["situacao"],
            "migrado": calendario["migrado"],
            **self._auditoria(calendario),
        }

    @staticmethod
    def _auditoria(dados: dict[str, object]) -> dict[str, object]:
        """Mapeia a auditoria usando os nomes do contrato legado."""
        return {
            "criadoEm": dados.get("criado_em"),
            "criadoPor": dados.get("criado_por"),
            "criadoRF": dados.get("criado_rf"),
            "alteradoEm": dados.get("alterado_em"),
            "alteradoPor": dados.get("alterado_por"),
            "alteradoRF": dados.get("alterado_rf"),
        }

    @staticmethod
    def _inicio_do_ano(ano: int) -> datetime:
        """Retorna o primeiro instante do ano no fuso configurado."""
        return timezone.make_aware(datetime(ano, 1, 1))

    @staticmethod
    def _fim_do_ano(ano: int) -> datetime:
        """Retorna o último dia do ano no fuso configurado."""
        return timezone.make_aware(datetime(ano, 12, 31))
