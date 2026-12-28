"""Abrangência do usuário que faz a requisição de eventos."""

from collections.abc import Mapping
from typing import Any, Self, cast
from uuid import UUID

from apps.abrangencia.conferencia import ConferenciaAbrangencia
from apps.abrangencia.constants import (
    CODIGO_FORA_DA_ABRANGENCIA,
    MENSAGEM_FORA_DA_ABRANGENCIA,
    TipoNivelAcesso,
)
from apps.abrangencia.dominio.abrangencia_vigente import (
    ABRANGENCIA_SME,
    AbrangenciaVigente,
)
from apps.abrangencia.services import ServicoAbrangencia
from apps.core.authentication import UsuarioSGP
from apps.core.excecoes import ErroDominio
from apps.eventos.constants import (
    MENSAGEM_NIVEL_DRE_EXIGE_UE,
    PERFIS_UE_QUE_VEEM_EVENTOS_DA_DRE,
)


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


def abrangencia_do_usuario(usuario: object) -> AbrangenciaVigente:
    """Obtém as DREs e UEs do perfil selecionado do usuário.

    Args:
        usuario: Usuário autenticado na requisição.

    Returns:
        Abrangência do perfil selecionado, ou a de nível SME.

    Raises:
        ErroDominio: Quando o usuário não tem o perfil ou o MS-Abrangência
            não responde.
    """
    abrangencia = getattr(usuario, "abrangencia", None)
    if isinstance(abrangencia, AbrangenciaVigente):
        return abrangencia
    if isinstance(usuario, UsuarioSGP):
        return ServicoAbrangencia().obter_vigente(
            usuario.login, usuario.perfil
        )
    return ABRANGENCIA_SME
