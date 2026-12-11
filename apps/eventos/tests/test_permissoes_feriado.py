"""Testes da autorização SME para inclusão manual de feriados."""

from types import SimpleNamespace
from unittest.mock import patch

from django.test import SimpleTestCase

from apps.abrangencia.constants import TipoNivelAcesso
from apps.abrangencia.dominio.abrangencia_vigente import (
    ABRANGENCIA_SME,
    AbrangenciaVigente,
)
from apps.core.excecoes import ErroDominio
from apps.core.tests.usuarios import USUARIO_TESTE
from apps.eventos.permissoes_feriado import abrangencia_para_inclusao_feriado


class PermissoesFeriadoTest(SimpleTestCase):
    """Confere o nível SME somente no fluxo manual de feriados."""

    def test_contexto_sme_confirmado_dispensa_consulta_externa(self) -> None:
        """O contexto já resolvido do usuário é reaproveitado."""
        with patch("apps.eventos.permissoes_feriado.ServicoAbrangencia") as ms:
            resultado = abrangencia_para_inclusao_feriado(
                SimpleNamespace(abrangencia=ABRANGENCIA_SME)
            )
        self.assertIs(resultado, ABRANGENCIA_SME)
        ms.assert_not_called()

    def test_contexto_dre_ou_ue_nao_autoriza_feriado_sme(self) -> None:
        """Permissão genérica de evento não altera o nível do perfil."""
        for nivel in (TipoNivelAcesso.DRE, TipoNivelAcesso.UE):
            with self.subTest(nivel=nivel):
                with self.assertRaises(ErroDominio) as ctx:
                    abrangencia_para_inclusao_feriado(
                        SimpleNamespace(
                            abrangencia=AbrangenciaVigente(
                                nivel, frozenset(), frozenset()
                            )
                        )
                    )
                self.assertEqual(ctx.exception.codigo, "PERMISSION_DENIED")

    def test_usuario_sgp_sem_contexto_confirma_perfil_no_ms(self) -> None:
        """A confirmação usa login e perfil do token autenticado."""
        with patch("apps.eventos.permissoes_feriado.ServicoAbrangencia") as ms:
            ms.return_value.obter_vigente.return_value = ABRANGENCIA_SME
            self.assertIs(
                abrangencia_para_inclusao_feriado(USUARIO_TESTE),
                ABRANGENCIA_SME,
            )
        ms.return_value.obter_vigente.assert_called_once_with(
            USUARIO_TESTE.login, USUARIO_TESTE.perfil
        )

    def test_contexto_invalido_nao_autoriza_feriado(self) -> None:
        """Um objeto desconhecido não comprova nível SME."""
        with self.assertRaises(ErroDominio) as ctx:
            abrangencia_para_inclusao_feriado(
                SimpleNamespace(abrangencia="SME")
            )
        self.assertEqual(ctx.exception.codigo, "PERMISSION_DENIED")

    def test_falha_na_confirmacao_e_propagada(self) -> None:
        """O fluxo de feriado não concede SME se a confirmação falhar."""
        with patch("apps.eventos.permissoes_feriado.ServicoAbrangencia") as ms:
            ms.return_value.obter_vigente.side_effect = ErroDominio(
                "ABRANGENCIA_INDISPONIVEL", "Indisponível."
            )
            with self.assertRaises(ErroDominio) as ctx:
                abrangencia_para_inclusao_feriado(USUARIO_TESTE)
        self.assertEqual(ctx.exception.codigo, "ABRANGENCIA_INDISPONIVEL")
