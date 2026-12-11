"""Testes da abrangência obtida do usuário da requisição."""

from types import SimpleNamespace

from django.test import SimpleTestCase

from apps.abrangencia.constants import TipoNivelAcesso
from apps.abrangencia.dominio.abrangencia_vigente import (
    ABRANGENCIA_SME,
    AbrangenciaVigente,
)
from apps.core.tests.usuarios import USUARIO_TESTE
from apps.eventos.abrangencia import abrangencia_do_usuario


class AbrangenciaDoUsuarioTest(SimpleTestCase):
    """Confere de onde vem a abrangência do usuário."""

    def test_usuario_sem_abrangencia_alcanca_toda_a_rede(self) -> None:
        """Sem abrangência no usuário, vale o nível SME."""
        self.assertIs(abrangencia_do_usuario(USUARIO_TESTE), ABRANGENCIA_SME)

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
