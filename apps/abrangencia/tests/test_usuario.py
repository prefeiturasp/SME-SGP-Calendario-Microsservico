"""Testes da abrangência obtida do usuário da requisição."""

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from django.test import SimpleTestCase

from apps.abrangencia.constants import TipoNivelAcesso
from apps.abrangencia.dominio.abrangencia_vigente import (
    ABRANGENCIA_SME,
    AbrangenciaVigente,
)
from apps.abrangencia.services import abrangencia_do_usuario
from apps.core.authentication import UsuarioServico
from apps.core.tests.usuarios import USUARIO_TESTE


class AbrangenciaDoUsuarioTest(SimpleTestCase):
    """Valida de onde vem a abrangência do usuário."""

    @patch("apps.abrangencia.services.ServicoAbrangencia")
    def test_consulta_o_ms_para_o_usuario_do_token(
        self, servico: MagicMock
    ) -> None:
        """Usuário do token recebe a abrangência do perfil selecionado."""
        vigente = AbrangenciaVigente(
            TipoNivelAcesso.UE, frozenset(), frozenset({("108100", "019715")})
        )
        servico.return_value.obter_vigente.return_value = vigente

        self.assertIs(abrangencia_do_usuario(USUARIO_TESTE), vigente)
        servico.return_value.obter_vigente.assert_called_once_with(
            USUARIO_TESTE.login, USUARIO_TESTE.perfil
        )

    def test_chamada_do_servico_alcanca_toda_a_rede(self) -> None:
        """Chamada só com API Key segue com o nível SME."""
        self.assertIs(
            abrangencia_do_usuario(UsuarioServico()), ABRANGENCIA_SME
        )

    def test_usa_a_abrangencia_informada_pelo_usuario(self) -> None:
        """Quando o usuário traz a abrangência, ela é usada."""
        propria = AbrangenciaVigente(
            TipoNivelAcesso.DRE, frozenset({"100001"}), frozenset()
        )
        usuario = SimpleNamespace(abrangencia=propria)

        self.assertIs(abrangencia_do_usuario(usuario), propria)

    def test_ignora_valor_que_nao_e_abrangencia(self) -> None:
        """Um atributo de outro tipo não restringe o usuário."""
        usuario = SimpleNamespace(abrangencia="DRE")

        self.assertIs(abrangencia_do_usuario(usuario), ABRANGENCIA_SME)
