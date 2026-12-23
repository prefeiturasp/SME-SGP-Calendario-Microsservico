"""Testes da conferência de calendário, DRE e UE pela abrangência."""

from typing import Any
from unittest.mock import MagicMock, call
from uuid import UUID

from django.test import SimpleTestCase

from apps.abrangencia.conferencia import ConferenciaAbrangencia
from apps.abrangencia.constants import (
    CODIGO_ABRANGENCIA_INDISPONIVEL,
    CODIGO_FORA_DA_ABRANGENCIA,
    MENSAGEM_TIPO_CALENDARIO_FORA_DA_ABRANGENCIA,
    TipoNivelAcesso,
)
from apps.abrangencia.dominio.abrangencia_vigente import AbrangenciaVigente
from apps.abrangencia.services import ServicoAbrangencia
from apps.core.auditoria import UsuarioAuditoria
from apps.core.excecoes import ErroDominio
from apps.core.tests.usuarios import USUARIO_TESTE

LOGIN = "7777777"
MENSAGEM = "O seu perfil não permite esta operação neste registro."
PERFIL = UUID("40e1e074-37d6-e911-abd6-f81654fe895d")
CALENDARIO = {"id": 7, "ano_letivo": 2025, "modalidade_id": 1}
DRE_ATUAL = "108100"
DRE_HISTORICA = "108200"
DRE_FORA = "108300"
UE_ATUAL = "019400"
UE_HISTORICA = "019500"
UE_FORA = "019600"


def _dres(*codigos: str | None) -> list[dict[str, Any]]:
    """Monta DREs no formato devolvido pelo serviço de abrangência."""
    return [
        {"abreviacao": None, "codigo": codigo, "nome": "DRE", "id": indice}
        for indice, codigo in enumerate(codigos)
    ]


def _ues(*codigos: str | None) -> list[dict[str, Any]]:
    """Monta UEs no formato devolvido pelo serviço de abrangência."""
    return [
        {"codigo": codigo, "id": indice, "nome": "UE"}
        for indice, codigo in enumerate(codigos)
    ]


class ConferenciaAbrangenciaBase(SimpleTestCase):
    """Prepara o serviço de abrangência substituído."""

    def setUp(self) -> None:
        """Simula um perfil com vínculos atuais e históricos."""
        self.servico = MagicMock(spec=ServicoAbrangencia)
        self.servico.listar_dres.side_effect = (
            lambda login, perfil, considera_historico: (
                _dres(DRE_HISTORICA)
                if considera_historico
                else _dres(DRE_ATUAL, None)
            )
        )
        self.servico.listar_ues.side_effect = self._ues_da_dre
        self.servico.listar_modalidades_de_calendario.return_value = [
            {"id": CALENDARIO["modalidade_id"], "codigo_uuid": UUID(int=1)}
        ]

    @staticmethod
    def _ues_da_dre(
        login: str,
        perfil: UUID,
        codigo_dre: str,
        considera_historico: bool,
        *,
        ano_letivo: int,
    ) -> list[dict[str, Any]]:
        """Devolve as UEs atuais ou históricas da DRE atual no ano 2025."""
        if codigo_dre != DRE_ATUAL or ano_letivo != CALENDARIO["ano_letivo"]:
            return []
        return (
            _ues(UE_HISTORICA) if considera_historico else _ues(UE_ATUAL, None)
        )

    def abrangencia(self, nivel: TipoNivelAcesso) -> ConferenciaAbrangencia:
        """Cria a abrangência de um perfil do nível informado."""
        self.servico.obter_vigente.return_value = AbrangenciaVigente(
            nivel, frozenset(), frozenset()
        )
        return ConferenciaAbrangencia(LOGIN, PERFIL, MENSAGEM, self.servico)

    def assert_fora(self, conferir: Any, *args: Any) -> None:
        """Confere a recusa por abrangência, respondida com 403."""
        with self.assertRaises(ErroDominio) as erro:
            conferir(*args)
        self.assertEqual(erro.exception.codigo, CODIGO_FORA_DA_ABRANGENCIA)
        self.assertEqual(erro.exception.mensagem, MENSAGEM)


class EscritaTest(ConferenciaAbrangenciaBase):
    """Confere quem grava reabertura em cada escopo."""

    def test_sme_grava_em_qualquer_escopo_sem_consultar_listas(self) -> None:
        """O nível SME alcança toda a rede."""
        abrangencia = self.abrangencia(TipoNivelAcesso.SME)

        abrangencia.conferir_escrita(CALENDARIO, None, None)
        abrangencia.conferir_escrita(CALENDARIO, DRE_FORA, None)
        abrangencia.conferir_escrita(CALENDARIO, DRE_FORA, UE_FORA)

        self.servico.obter_vigente.assert_called_once_with(LOGIN, PERFIL)
        self.servico.listar_dres.assert_not_called()
        self.servico.listar_ues.assert_not_called()

    def test_so_o_nivel_sme_grava_para_toda_a_rede(self) -> None:
        """Sem DRE, a reabertura vale para a rede inteira."""
        for nivel in (TipoNivelAcesso.DRE, TipoNivelAcesso.UE):
            with self.subTest(nivel=nivel):
                self.assert_fora(
                    self.abrangencia(nivel).conferir_escrita,
                    CALENDARIO,
                    None,
                    None,
                )

    def test_dre_grava_para_as_dres_atuais_e_historicas(self) -> None:
        """As DREs da lista da tela, com o histórico, são aceitas."""
        abrangencia = self.abrangencia(TipoNivelAcesso.DRE)

        abrangencia.conferir_escrita(CALENDARIO, DRE_ATUAL, None)
        abrangencia.conferir_escrita(CALENDARIO, DRE_HISTORICA, None)
        self.assert_fora(
            abrangencia.conferir_escrita, CALENDARIO, DRE_FORA, None
        )

        self.assertEqual(
            self.servico.listar_dres.call_args_list,
            [call(LOGIN, PERFIL, False), call(LOGIN, PERFIL, True)],
        )

    def test_ue_nao_grava_para_todas_as_ues_da_dre(self) -> None:
        """Quem é de UE escolhe a própria UE, mesmo vendo a DRE."""
        abrangencia = self.abrangencia(TipoNivelAcesso.UE)

        self.assert_fora(
            abrangencia.conferir_escrita, CALENDARIO, DRE_ATUAL, None
        )

    def test_grava_para_as_ues_atuais_e_historicas_do_ano(self) -> None:
        """As UEs da DRE no ano do calendário, com o histórico, valem."""
        for nivel in (TipoNivelAcesso.DRE, TipoNivelAcesso.UE):
            with self.subTest(nivel=nivel):
                self.servico.listar_ues.reset_mock()
                abrangencia = self.abrangencia(nivel)

                abrangencia.conferir_escrita(CALENDARIO, DRE_ATUAL, UE_ATUAL)
                abrangencia.conferir_escrita(
                    CALENDARIO, DRE_ATUAL, UE_HISTORICA
                )
                self.assert_fora(
                    abrangencia.conferir_escrita,
                    CALENDARIO,
                    DRE_ATUAL,
                    UE_FORA,
                )
                self.assert_fora(
                    abrangencia.conferir_escrita,
                    CALENDARIO,
                    DRE_FORA,
                    UE_ATUAL,
                )

                self.assertIn(
                    call(LOGIN, PERFIL, DRE_ATUAL, False, ano_letivo=2025),
                    self.servico.listar_ues.call_args_list,
                )
                self.assertIn(
                    call(LOGIN, PERFIL, DRE_ATUAL, True, ano_letivo=2025),
                    self.servico.listar_ues.call_args_list,
                )

    def test_consulta_as_ues_de_cada_ano(self) -> None:
        """Na mesma DRE, calendários de anos diferentes têm listas próprias."""
        abrangencia = self.abrangencia(TipoNivelAcesso.DRE)
        do_ano_seguinte = {**CALENDARIO, "ano_letivo": 2026}

        abrangencia.conferir_escrita(CALENDARIO, DRE_ATUAL, UE_ATUAL)

        self.assert_fora(
            abrangencia.conferir_escrita,
            do_ano_seguinte,
            DRE_ATUAL,
            UE_ATUAL,
        )

    def test_consulta_cada_lista_uma_vez(self) -> None:
        """Na exclusão em lote, as listas não se repetem por registro."""
        abrangencia = self.abrangencia(TipoNivelAcesso.DRE)

        for _ in range(3):
            abrangencia.conferir_escrita(CALENDARIO, DRE_ATUAL, None)
            abrangencia.conferir_escrita(CALENDARIO, DRE_ATUAL, UE_ATUAL)

        self.servico.obter_vigente.assert_called_once()
        self.assertEqual(self.servico.listar_dres.call_count, 2)
        self.assertEqual(self.servico.listar_ues.call_count, 2)

    def test_falha_da_abrangencia_chega_ao_chamador(self) -> None:
        """Sem confirmar a abrangência, nada é gravado."""
        indisponivel = ErroDominio(
            CODIGO_ABRANGENCIA_INDISPONIVEL, "fora do ar"
        )
        self.servico.obter_vigente.side_effect = indisponivel
        abrangencia = ConferenciaAbrangencia(
            LOGIN, PERFIL, MENSAGEM, self.servico
        )

        with self.assertRaises(ErroDominio) as erro:
            abrangencia.conferir_escrita(CALENDARIO, DRE_ATUAL, UE_ATUAL)

        self.assertIs(erro.exception, indisponivel)


class VisaoTest(ConferenciaAbrangenciaBase):
    """Confere quem consulta reabertura em cada escopo."""

    def test_todos_veem_as_reaberturas_da_rede(self) -> None:
        """A reabertura da rede vale para todos os perfis."""
        for nivel in TipoNivelAcesso:
            with self.subTest(nivel=nivel):
                self.abrangencia(nivel).conferir_visao(CALENDARIO, None, None)

        self.servico.listar_dres.assert_not_called()
        self.servico.listar_ues.assert_not_called()

    def test_filtros_de_dre_e_ue_precisam_estar_na_abrangencia(self) -> None:
        """A DRE inteira vale para quem tem a DRE; a UE, para quem a tem."""
        for nivel in (TipoNivelAcesso.DRE, TipoNivelAcesso.UE):
            with self.subTest(nivel=nivel):
                abrangencia = self.abrangencia(nivel)

                abrangencia.conferir_visao(CALENDARIO, DRE_HISTORICA, None)
                abrangencia.conferir_visao(CALENDARIO, DRE_ATUAL, None)
                abrangencia.conferir_visao(CALENDARIO, DRE_ATUAL, UE_ATUAL)
                self.assert_fora(
                    abrangencia.conferir_visao, CALENDARIO, DRE_FORA, None
                )
                self.assert_fora(
                    abrangencia.conferir_visao,
                    CALENDARIO,
                    DRE_ATUAL,
                    UE_FORA,
                )


class CalendarioTest(ConferenciaAbrangenciaBase):
    """Confere o calendário pelas modalidades do perfil de UE."""

    def assert_calendario_fora(self, conferir: Any, *args: Any) -> None:
        """Confere a recusa do calendário, respondida com 403."""
        with self.assertRaises(ErroDominio) as erro:
            conferir(*args)
        self.assertEqual(erro.exception.codigo, CODIGO_FORA_DA_ABRANGENCIA)
        self.assertEqual(
            erro.exception.mensagem,
            MENSAGEM_TIPO_CALENDARIO_FORA_DA_ABRANGENCIA,
        )

    def test_ue_usa_calendarios_das_modalidades_do_ano(self) -> None:
        """A modalidade do calendário precisa estar entre as do perfil."""
        abrangencia = self.abrangencia(TipoNivelAcesso.UE)
        outra_modalidade = {**CALENDARIO, "modalidade_id": 3}
        sem_modalidade = {**CALENDARIO, "modalidade_id": None}

        abrangencia.conferir_escrita(CALENDARIO, DRE_ATUAL, UE_ATUAL)
        abrangencia.conferir_visao(CALENDARIO, None, None)
        for calendario in (outra_modalidade, sem_modalidade):
            with self.subTest(calendario=calendario):
                self.assert_calendario_fora(
                    abrangencia.conferir_escrita,
                    calendario,
                    DRE_ATUAL,
                    UE_ATUAL,
                )
                self.assert_calendario_fora(
                    abrangencia.conferir_visao, calendario, None, None
                )

        self.servico.listar_modalidades_de_calendario.assert_called_once_with(
            LOGIN, PERFIL, 2025
        )

    def test_consulta_as_modalidades_de_cada_ano(self) -> None:
        """Calendários de anos diferentes usam as modalidades do seu ano."""
        self.servico.listar_modalidades_de_calendario.side_effect = (
            lambda login, perfil, ano_letivo: (
                [{"id": CALENDARIO["modalidade_id"]}]
                if ano_letivo == CALENDARIO["ano_letivo"]
                else []
            )
        )
        abrangencia = self.abrangencia(TipoNivelAcesso.UE)

        abrangencia.conferir_visao(CALENDARIO, None, None)
        self.assert_calendario_fora(
            abrangencia.conferir_visao,
            {**CALENDARIO, "ano_letivo": 2026},
            None,
            None,
        )

        self.assertEqual(
            self.servico.listar_modalidades_de_calendario.call_args_list,
            [call(LOGIN, PERFIL, 2025), call(LOGIN, PERFIL, 2026)],
        )

    def test_sme_e_dre_usam_qualquer_calendario(self) -> None:
        """Como na lista de calendários, SME e DRE não têm a restrição."""
        sem_modalidade = {**CALENDARIO, "modalidade_id": None}
        self.abrangencia(TipoNivelAcesso.SME).conferir_escrita(
            sem_modalidade, None, None
        )
        self.abrangencia(TipoNivelAcesso.DRE).conferir_escrita(
            sem_modalidade, DRE_ATUAL, None
        )

        self.servico.listar_modalidades_de_calendario.assert_not_called()


class DoUsuarioTest(SimpleTestCase):
    """Confere a abrangência obtida do usuário da requisição."""

    def test_usa_o_login_e_o_perfil_do_token(self) -> None:
        """O usuário do NOVO-SGP identifica a consulta à abrangência."""
        servico = MagicMock(spec=ServicoAbrangencia)
        servico.obter_vigente.return_value = AbrangenciaVigente(
            TipoNivelAcesso.SME, frozenset(), frozenset()
        )

        abrangencia = ConferenciaAbrangencia.do_usuario(
            USUARIO_TESTE, MENSAGEM, servico
        )
        abrangencia.conferir_escrita(CALENDARIO, None, None)

        servico.obter_vigente.assert_called_once_with(
            USUARIO_TESTE.login, USUARIO_TESTE.perfil
        )

    def test_recusa_quem_nao_e_usuario_do_novo_sgp(self) -> None:
        """Sem login e perfil, a abrangência não pode ser confirmada."""
        for usuario in (None, UsuarioAuditoria(nome="Sistema", rf="0")):
            with self.subTest(usuario=usuario):
                with self.assertRaises(ErroDominio) as erro:
                    ConferenciaAbrangencia.do_usuario(usuario, MENSAGEM)
                self.assertEqual(
                    erro.exception.codigo, CODIGO_FORA_DA_ABRANGENCIA
                )
                self.assertEqual(erro.exception.mensagem, MENSAGEM)
