"""Testes das regras de escopo da abrangência vigente."""

from django.test import SimpleTestCase

from apps.abrangencia.constants import (
    MENSAGEM_FORA_DA_ABRANGENCIA,
    TipoNivelAcesso,
)
from apps.abrangencia.dominio.abrangencia_vigente import (
    ABRANGENCIA_SME,
    AbrangenciaVigente,
)
from apps.core.excecoes import ErroDominio

DRE = "DRE-A"
OUTRA_DRE = "DRE-B"
UE = "UE-1"
OUTRA_UE = "UE-2"

USUARIO_UE = AbrangenciaVigente(
    TipoNivelAcesso.UE, frozenset(), frozenset({(DRE, UE)})
)
USUARIO_DRE = AbrangenciaVigente(
    TipoNivelAcesso.DRE, frozenset({DRE}), frozenset()
)


class TipoNivelAcessoTest(SimpleTestCase):
    """Confere os valores do MS-Abrangência."""

    def test_valores_do_contrato(self) -> None:
        """Mantém SME = 1, DRE = 2 e UE = 3."""
        self.assertEqual(
            [(nivel.name, nivel.value) for nivel in TipoNivelAcesso],
            [("SME", 1), ("DRE", 2), ("UE", 3)],
        )


class AbrangenciaUETest(SimpleTestCase):
    """Confere o escopo de um usuário de UE."""

    def test_evento_de_toda_rede_e_visivel_mas_nao_escrevivel(self) -> None:
        """Vê o evento sem DRE e não escreve nele."""
        self.assertTrue(USUARIO_UE.pode_ver(None, None))
        self.assertFalse(USUARIO_UE.pode_escrever(None, None))

    def test_evento_da_dre_da_ue_nao_e_visivel(self) -> None:
        """Não vê nem escreve em evento só da DRE."""
        self.assertFalse(USUARIO_UE.pode_ver(DRE, None))
        self.assertFalse(USUARIO_UE.pode_escrever(DRE, None))

    def test_evento_da_propria_ue_e_visivel_e_escrevivel(self) -> None:
        """Vê e escreve em evento da própria UE."""
        self.assertTrue(USUARIO_UE.pode_ver(DRE, UE))
        self.assertTrue(USUARIO_UE.pode_escrever(DRE, UE))

    def test_evento_de_outra_ue_nao_e_visivel(self) -> None:
        """Não vê nem escreve em evento de outra UE."""
        self.assertFalse(USUARIO_UE.pode_ver(DRE, OUTRA_UE))
        self.assertFalse(USUARIO_UE.pode_escrever(DRE, OUTRA_UE))

    def test_par_compara_dre_e_ue_juntos(self) -> None:
        """Recusa a mesma UE informada com outra DRE."""
        self.assertFalse(USUARIO_UE.pode_ver(OUTRA_DRE, UE))
        self.assertFalse(USUARIO_UE.pode_escrever(OUTRA_DRE, UE))

    def test_sem_ues_so_ve_eventos_de_toda_rede(self) -> None:
        """Com a lista de UEs vazia, só o evento sem DRE é visível."""
        sem_ues = AbrangenciaVigente(
            TipoNivelAcesso.UE, frozenset(), frozenset()
        )
        self.assertTrue(sem_ues.pode_ver(None, None))
        self.assertFalse(sem_ues.pode_ver(DRE, UE))
        self.assertFalse(sem_ues.pode_escrever(DRE, UE))


class AbrangenciaDRETest(SimpleTestCase):
    """Confere o escopo de um usuário de DRE."""

    def test_evento_da_dre_e_visivel_e_escrevivel(self) -> None:
        """Vê e escreve em evento da própria DRE."""
        self.assertTrue(USUARIO_DRE.pode_ver(DRE, None))
        self.assertTrue(USUARIO_DRE.pode_escrever(DRE, None))

    def test_evento_de_ue_da_dre_e_visivel_e_escrevivel(self) -> None:
        """Vê e escreve em evento de qualquer UE da própria DRE."""
        self.assertTrue(USUARIO_DRE.pode_ver(DRE, OUTRA_UE))
        self.assertTrue(USUARIO_DRE.pode_escrever(DRE, OUTRA_UE))

    def test_evento_de_toda_rede_e_visivel_mas_nao_escrevivel(self) -> None:
        """Vê o evento sem DRE e não escreve nele."""
        self.assertTrue(USUARIO_DRE.pode_ver(None, None))
        self.assertFalse(USUARIO_DRE.pode_escrever(None, None))

    def test_evento_de_outra_dre_nao_e_visivel(self) -> None:
        """Não vê nem escreve em evento de outra DRE."""
        self.assertFalse(USUARIO_DRE.pode_ver(OUTRA_DRE, None))
        self.assertFalse(USUARIO_DRE.pode_ver(OUTRA_DRE, UE))
        self.assertFalse(USUARIO_DRE.pode_escrever(OUTRA_DRE, UE))

    def test_sem_dres_so_ve_eventos_de_toda_rede(self) -> None:
        """Com a lista de DREs vazia, só o evento sem DRE é visível."""
        sem_dres = AbrangenciaVigente(
            TipoNivelAcesso.DRE, frozenset(), frozenset()
        )
        self.assertTrue(sem_dres.pode_ver(None, None))
        self.assertFalse(sem_dres.pode_ver(DRE, None))
        self.assertFalse(sem_dres.pode_escrever(DRE, None))


class AbrangenciaDREComUesTest(SimpleTestCase):
    """Valida o nível DRE com DREs e com UEs da lista."""

    def test_so_com_ues_acessa_a_dre_e_as_ues_da_lista(self) -> None:
        """Acessa a DRE das UEs da lista e só essas UEs."""
        usuario = AbrangenciaVigente(
            TipoNivelAcesso.DRE, frozenset(), frozenset({(DRE, UE)})
        )
        exemplos = (
            ((None, None), True, False),
            ((DRE, None), True, True),
            ((DRE, UE), True, True),
            ((DRE, OUTRA_UE), False, False),
            ((OUTRA_DRE, None), False, False),
        )
        for (dre, ue), ve, escreve in exemplos:
            with self.subTest(dre=dre, ue=ue):
                self.assertEqual(usuario.pode_ver(dre, ue), ve)
                self.assertEqual(usuario.pode_escrever(dre, ue), escreve)

    def test_dre_inteira_acessa_a_dre_e_qualquer_ue(self) -> None:
        """Acessa a DRE inteira e qualquer UE dela."""
        for dre, ue in ((DRE, None), (DRE, UE), (DRE, OUTRA_UE)):
            with self.subTest(dre=dre, ue=ue):
                self.assertTrue(USUARIO_DRE.pode_ver(dre, ue))
                self.assertTrue(USUARIO_DRE.pode_escrever(dre, ue))


class AbrangenciaSMETest(SimpleTestCase):
    """Confere o nível SME."""

    def test_ve_e_escreve_qualquer_evento(self) -> None:
        """Vê e escreve em eventos da rede, de DRE e de UE."""
        for dre, ue in ((None, None), (DRE, None), (OUTRA_DRE, OUTRA_UE)):
            with self.subTest(dre=dre, ue=ue):
                self.assertTrue(ABRANGENCIA_SME.pode_ver(dre, ue))
                self.assertTrue(ABRANGENCIA_SME.pode_escrever(dre, ue))


class ConferirAbrangenciaTest(SimpleTestCase):
    """Confere o erro fora da abrangência."""

    def test_conferir_visao_recusa_evento_fora_do_escopo(self) -> None:
        """Retorna PERMISSION_DENIED para evento que o usuário não vê."""
        with self.assertRaises(ErroDominio) as erro:
            USUARIO_UE.conferir_visao(DRE, OUTRA_UE)
        self.assertEqual(erro.exception.codigo, "PERMISSION_DENIED")
        self.assertEqual(erro.exception.mensagem, MENSAGEM_FORA_DA_ABRANGENCIA)

    def test_conferir_escrita_recusa_evento_so_visivel(self) -> None:
        """Retorna PERMISSION_DENIED para evento visível e não escrevível."""
        with self.assertRaises(ErroDominio) as erro:
            USUARIO_DRE.conferir_escrita(None, None)
        self.assertEqual(erro.exception.codigo, "PERMISSION_DENIED")
        self.assertEqual(erro.exception.mensagem, MENSAGEM_FORA_DA_ABRANGENCIA)

    def test_conferir_dentro_do_escopo_nao_levanta_erro(self) -> None:
        """Aceita evento visível e escrevível sem levantar erro."""
        USUARIO_UE.conferir_visao(None, None)
        USUARIO_UE.conferir_escrita(DRE, UE)
