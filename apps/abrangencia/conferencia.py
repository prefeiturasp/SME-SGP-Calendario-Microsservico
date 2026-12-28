"""Conferência de calendário, DRE e UE pela abrangência do perfil ativo."""

from collections.abc import Mapping
from functools import cached_property
from typing import Any, Self, cast
from uuid import UUID

from apps.abrangencia.constants import (
    CODIGO_FORA_DA_ABRANGENCIA,
    MENSAGEM_FORA_DA_ABRANGENCIA,
    MENSAGEM_NIVEL_DRE_EXIGE_UE,
    MENSAGEM_TIPO_CALENDARIO_FORA_DA_ABRANGENCIA,
    PERFIS_UE_QUE_VEEM_EVENTOS_DA_DRE,
    TipoNivelAcesso,
)
from apps.abrangencia.services import ServicoAbrangencia
from apps.core.authentication import UsuarioSGP
from apps.core.excecoes import ErroDominio


class ConferenciaAbrangencia:
    """Confere se o perfil ativo alcança o calendário, a DRE e a UE.

    Usa as listas que a tela oferece, com os vínculos atuais e os
    históricos, para que todo calendário, DRE e UE mostrados possam ser
    gravados. No nível UE, o calendário precisa ser de uma modalidade do
    perfil no ano letivo; os níveis SME e DRE usam qualquer calendário, como
    na lista de calendários por abrangência. Só o nível SME grava para toda
    a rede, e só os níveis SME e DRE gravam para todas as UEs de uma DRE.
    As consultas ao MS-Abrangência são guardadas durante a requisição.
    """

    def __init__(
        self,
        login: str,
        perfil: UUID,
        mensagem: str,
        servico: ServicoAbrangencia | None = None,
    ) -> None:
        """Guarda o usuário, a mensagem da recusa e o serviço consultado.

        Args:
            login: Login do usuário no NOVO-SGP.
            perfil: Perfil ativo do usuário.
            mensagem: Texto da recusa quando a DRE ou a UE está fora da
                abrangência.
            servico: Serviço de abrangência, informado nos testes.
        """
        self._login = login
        self._perfil = perfil
        self._mensagem = mensagem
        self._servico = servico or ServicoAbrangencia()
        self._ues_por_dre: dict[tuple[str, int], frozenset[str]] = {}
        self._modalidades_por_ano: dict[int, frozenset[object]] = {}

    @classmethod
    def do_usuario(
        cls,
        usuario: object,
        mensagem: str,
        servico: ServicoAbrangencia | None = None,
    ) -> Self:
        """Cria a conferência do usuário autenticado na requisição.

        Args:
            usuario: Usuário autenticado.
            mensagem: Texto da recusa quando a DRE ou a UE está fora da
                abrangência.
            servico: Serviço de abrangência, informado nos testes.

        Returns:
            Conferência com o login e o perfil ativo do usuário.

        Raises:
            ErroDominio: ``PERMISSION_DENIED`` quando o usuário não é do
                NOVO-SGP e não tem login e perfil.
        """
        if not isinstance(usuario, UsuarioSGP):
            raise ErroDominio(CODIGO_FORA_DA_ABRANGENCIA, mensagem)
        return cls(usuario.login, usuario.perfil, mensagem, servico)

    def conferir_visao(
        self,
        calendario: Mapping[str, Any],
        dre_codigo: str | None,
        ue_codigo: str | None,
    ) -> None:
        """Garante que o usuário consulta registros do escopo.

        Os registros da rede valem para todos, e os de uma DRE inteira,
        para quem tem a DRE na abrangência; com UE, vale a regra da
        gravação. O calendário segue sempre a regra da gravação.

        Args:
            calendario: Calendário do registro, com ``ano_letivo`` e
                ``modalidade_id``.
            dre_codigo: Código da DRE, ou nulo para toda a rede.
            ue_codigo: Código da UE, ou nulo para todas as UEs.

        Raises:
            ErroDominio: ``PERMISSION_DENIED`` fora da abrangência e
                ``ABRANGENCIA_INDISPONIVEL`` quando o MS falha.
        """
        self._conferir_calendario(calendario)
        if dre_codigo is None:
            return
        if ue_codigo is not None:
            self._conferir_escopo(calendario, dre_codigo, ue_codigo)
        elif (
            self.nivel != TipoNivelAcesso.SME and dre_codigo not in self._dres
        ):
            raise ErroDominio(CODIGO_FORA_DA_ABRANGENCIA, self._mensagem)

    def conferir_escrita(
        self,
        calendario: Mapping[str, Any],
        dre_codigo: str | None,
        ue_codigo: str | None,
    ) -> None:
        """Garante que o usuário grava ou exclui registros do escopo.

        Args:
            calendario: Calendário do registro, com ``ano_letivo`` e
                ``modalidade_id``.
            dre_codigo: Código da DRE, ou nulo para toda a rede.
            ue_codigo: Código da UE, ou nulo para todas as UEs.

        Raises:
            ErroDominio: ``PERMISSION_DENIED`` fora da abrangência e
                ``ABRANGENCIA_INDISPONIVEL`` quando o MS falha.
        """
        self._conferir_calendario(calendario)
        self._conferir_escopo(calendario, dre_codigo, ue_codigo)

    def pode_escrever(
        self,
        calendario: Mapping[str, Any],
        dre_codigo: str | None,
        ue_codigo: str | None,
    ) -> bool:
        """Indica se o usuário grava ou exclui registros do escopo.

        Args:
            calendario: Calendário do registro, com ``ano_letivo`` e
                ``modalidade_id``.
            dre_codigo: Código da DRE, ou nulo para toda a rede.
            ue_codigo: Código da UE, ou nulo para todas as UEs.

        Returns:
            True se a abrangência permitir gravar e excluir no calendário
            e no escopo informados, False caso contrário.

        Raises:
            ErroDominio: ``ABRANGENCIA_INDISPONIVEL`` quando o MS falha.
        """
        return self._alcanca_calendario(calendario) and self._alcanca(
            calendario["ano_letivo"], dre_codigo, ue_codigo
        )

    @cached_property
    def nivel(self) -> TipoNivelAcesso:
        """Nível de acesso vigente do perfil."""
        return self._servico.obter_vigente(self._login, self._perfil).nivel

    def _alcanca_calendario(self, calendario: Mapping[str, Any]) -> bool:
        if self.nivel != TipoNivelAcesso.UE:
            return True
        modalidades = self._modalidades(calendario["ano_letivo"])
        return calendario["modalidade_id"] in modalidades

    def _conferir_calendario(self, calendario: Mapping[str, Any]) -> None:
        if not self._alcanca_calendario(calendario):
            raise ErroDominio(
                CODIGO_FORA_DA_ABRANGENCIA,
                MENSAGEM_TIPO_CALENDARIO_FORA_DA_ABRANGENCIA,
            )

    def _conferir_escopo(
        self,
        calendario: Mapping[str, Any],
        dre_codigo: str | None,
        ue_codigo: str | None,
    ) -> None:
        if not self._alcanca(calendario["ano_letivo"], dre_codigo, ue_codigo):
            raise ErroDominio(CODIGO_FORA_DA_ABRANGENCIA, self._mensagem)

    def _alcanca(
        self, ano_letivo: int, dre_codigo: str | None, ue_codigo: str | None
    ) -> bool:
        if self.nivel == TipoNivelAcesso.SME:
            return True
        if dre_codigo is None:
            return False
        if ue_codigo is not None:
            return ue_codigo in self._ues(dre_codigo, ano_letivo)
        return self.nivel == TipoNivelAcesso.DRE and dre_codigo in self._dres

    @cached_property
    def _dres(self) -> frozenset[str]:
        return frozenset(
            dre["codigo"]
            for considera_historico in (False, True)
            for dre in self._servico.listar_dres(
                self._login, self._perfil, considera_historico
            )
            if dre["codigo"]
        )

    def _modalidades(self, ano_letivo: int) -> frozenset[object]:
        if ano_letivo not in self._modalidades_por_ano:
            modalidades = self._servico.listar_modalidades_de_calendario(
                self._login, self._perfil, ano_letivo
            )
            self._modalidades_por_ano[ano_letivo] = frozenset(
                modalidade["id"] for modalidade in modalidades
            )
        return self._modalidades_por_ano[ano_letivo]

    def _ues(self, dre_codigo: str, ano_letivo: int) -> frozenset[str]:
        chave = (dre_codigo, ano_letivo)
        if chave not in self._ues_por_dre:
            self._ues_por_dre[chave] = frozenset(
                ue["codigo"]
                for considera_historico in (False, True)
                for ue in self._servico.listar_ues(
                    self._login,
                    self._perfil,
                    dre_codigo,
                    considera_historico,
                    ano_letivo=ano_letivo,
                )
                if ue["codigo"]
            )
        return self._ues_por_dre[chave]


class AbrangenciaEventos:
    """Regras de abrangência da lista e do cadastro de eventos.

    Aplica a conferência de calendário, DRE e UE, com os vínculos atuais
    e os históricos, e as regras próprias dos eventos: o nível DRE só
    grava em UEs, e o perfil de UE fora da gestão não vê os eventos de
    DRE.
    """

    def __init__(
        self, conferencia: ConferenciaAbrangencia, perfil: UUID
    ) -> None:
        """Guarda a conferência e o perfil ativo do usuário.

        Args:
            conferencia: Conferência de calendário, DRE e UE.
            perfil: Perfil ativo do usuário.
        """
        self._conferencia = conferencia
        self._perfil = perfil

    @classmethod
    def do_usuario(cls, usuario: object) -> Self:
        """Cria as regras para o usuário autenticado na requisição.

        Args:
            usuario: Usuário autenticado.

        Returns:
            Regras de abrangência de eventos do usuário autenticado.

        Raises:
            ErroDominio: ``PERMISSION_DENIED`` quando o usuário não é do
                NOVO-SGP.
        """
        conferencia = ConferenciaAbrangencia.do_usuario(
            usuario, MENSAGEM_FORA_DA_ABRANGENCIA
        )
        return cls(conferencia, cast(UsuarioSGP, usuario).perfil)

    @property
    def ve_eventos_da_dre(self) -> bool:
        """Indica se o perfil vê os eventos cadastrados para uma DRE."""
        return (
            self._conferencia.nivel != TipoNivelAcesso.UE
            or self._perfil in PERFIS_UE_QUE_VEEM_EVENTOS_DA_DRE
        )

    def conferir_filtro(
        self,
        calendario: Mapping[str, Any],
        dre: str | None,
        ue: str | None,
    ) -> None:
        """Garante que o usuário pode consultar a lista do escopo.

        Args:
            calendario: Calendário, com ``ano_letivo`` e
                ``modalidade_id``.
            dre: DRE filtrada, ou nula para toda a rede.
            ue: UE filtrada, ou nula.

        Raises:
            ErroDominio: ``PERMISSION_DENIED`` fora da abrangência e
                ``ABRANGENCIA_INDISPONIVEL`` quando o MS falha.
        """
        self._conferencia.conferir_visao(calendario, dre, ue)

    def conferir_visao(
        self,
        calendario: Mapping[str, Any],
        dre: str | None,
        ue: str | None,
    ) -> None:
        """Garante que o usuário vê o evento.

        Args:
            calendario: Calendário do evento.
            dre: DRE do evento, ou nula para toda a rede.
            ue: UE do evento, ou nula.

        Raises:
            ErroDominio: ``PERMISSION_DENIED`` fora da abrangência e
                ``ABRANGENCIA_INDISPONIVEL`` quando o MS falha.
        """
        self.conferir_filtro(calendario, dre, ue)
        if dre and not ue and not self.ve_eventos_da_dre:
            raise ErroDominio(
                CODIGO_FORA_DA_ABRANGENCIA, MENSAGEM_FORA_DA_ABRANGENCIA
            )

    def conferir_escrita(
        self,
        calendario: Mapping[str, Any],
        dre: str | None,
        ue: str | None,
    ) -> None:
        """Garante que o usuário grava ou exclui o evento.

        Args:
            calendario: Calendário do evento.
            dre: DRE do evento, ou nula para toda a rede.
            ue: UE do evento, ou nula.

        Raises:
            ErroDominio: ``PERMISSION_DENIED`` fora da abrangência e
                ``ABRANGENCIA_INDISPONIVEL`` quando o MS falha.
        """
        if dre is not None and self._falta_ue(ue):
            raise ErroDominio(
                CODIGO_FORA_DA_ABRANGENCIA, MENSAGEM_NIVEL_DRE_EXIGE_UE
            )
        self._conferencia.conferir_escrita(calendario, dre, ue)

    def pode_escrever(
        self,
        calendario: Mapping[str, Any],
        dre: str | None,
        ue: str | None,
    ) -> bool:
        """Indica se o usuário altera e exclui o evento.

        Args:
            calendario: Calendário do evento.
            dre: DRE do evento, ou nula para toda a rede.
            ue: UE do evento, ou nula.

        Returns:
            True se a abrangência permitir alterar e excluir o evento;
            False caso contrário.

        Raises:
            ErroDominio: ``ABRANGENCIA_INDISPONIVEL`` quando o MS falha.
        """
        return not self._falta_ue(ue) and self._conferencia.pode_escrever(
            calendario, dre, ue
        )

    def _falta_ue(self, ue: str | None) -> bool:
        return ue is None and self._conferencia.nivel == TipoNivelAcesso.DRE
