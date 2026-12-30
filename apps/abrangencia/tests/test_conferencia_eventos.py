"""Testes das regras de abrangência específicas dos eventos."""

from uuid import UUID

from apps.abrangencia.conferencia import AbrangenciaEventos
from apps.abrangencia.constants import (
    CODIGO_ABRANGENCIA_INDISPONIVEL,
    CODIGO_FORA_DA_ABRANGENCIA,
    MENSAGEM_NIVEL_DRE_EXIGE_UE,
    TipoNivelAcesso,
)
from apps.abrangencia.tests.test_conferencia import (
    CALENDARIO,
    DRE_ATUAL,
    PERFIL,
    UE_ATUAL,
    ConferenciaAbrangenciaBase,
)
from apps.core.constants import (
    PERFIL_AD,
    PERFIL_ADMIN_UE,
    PERFIL_CP,
    PERFIL_DIRETOR,
)
from apps.core.excecoes import ErroDominio


class AbrangenciaEventosTest(ConferenciaAbrangenciaBase):
    """Confere as diferenças entre eventos e a abrangência geral."""

    def regras(
        self, nivel: TipoNivelAcesso, perfil: UUID = PERFIL
    ) -> AbrangenciaEventos:
        """Cria as regras de eventos do perfil informado.

        Args:
            nivel: Nível de acesso devolvido pelo MS-Abrangência.
            perfil: Perfil ativo do usuário.

        Returns:
            Regras de eventos com a conferência de calendário, DRE e UE.
        """
        return AbrangenciaEventos(self.abrangencia(nivel), perfil)

    def test_sme_grava_em_todos_os_niveis(self) -> None:
        """A SME pode gravar para a rede, a DRE ou uma UE."""
        regras = self.regras(TipoNivelAcesso.SME)
        for dre, ue in (
            (None, None),
            (DRE_ATUAL, None),
            (DRE_ATUAL, UE_ATUAL),
        ):
            with self.subTest(dre=dre, ue=ue):
                regras.conferir_escrita(CALENDARIO, dre, ue)
                self.assertTrue(regras.pode_escrever(CALENDARIO, dre, ue))

    def test_dre_so_grava_em_suas_ues(self) -> None:
        """O nível DRE precisa de uma UE da sua abrangência."""
        regras = self.regras(TipoNivelAcesso.DRE)
        regras.conferir_escrita(CALENDARIO, DRE_ATUAL, UE_ATUAL)
        self.assertTrue(regras.pode_escrever(CALENDARIO, DRE_ATUAL, UE_ATUAL))
        with self.assertRaises(ErroDominio) as erro:
            regras.conferir_escrita(CALENDARIO, DRE_ATUAL, None)
        self.assertEqual(erro.exception.codigo, CODIGO_FORA_DA_ABRANGENCIA)
        self.assertEqual(erro.exception.mensagem, MENSAGEM_NIVEL_DRE_EXIGE_UE)
        self.assertFalse(regras.pode_escrever(CALENDARIO, DRE_ATUAL, None))
        self.assertFalse(regras.pode_escrever(CALENDARIO, None, None))

    def test_gestao_da_ue_ve_os_eventos_da_dre(self) -> None:
        """Diretor, AD, CP e Admin UE consultam os eventos da DRE."""
        for perfil in (PERFIL_DIRETOR, PERFIL_AD, PERFIL_CP, PERFIL_ADMIN_UE):
            with self.subTest(perfil=perfil):
                regras = self.regras(TipoNivelAcesso.UE, perfil)
                self.assertTrue(regras.ve_eventos_da_dre)
                regras.conferir_visao(CALENDARIO, DRE_ATUAL, None)

    def test_ue_sem_gestao_nao_ve_os_eventos_da_dre(self) -> None:
        """O perfil de UE sem gestão continua consultando a rede e sua UE."""
        regras = self.regras(TipoNivelAcesso.UE)
        self.assertFalse(regras.ve_eventos_da_dre)
        regras.conferir_visao(CALENDARIO, None, None)
        regras.conferir_visao(CALENDARIO, DRE_ATUAL, UE_ATUAL)
        with self.assertRaises(ErroDominio) as erro:
            regras.conferir_visao(CALENDARIO, DRE_ATUAL, None)
        self.assertEqual(erro.exception.codigo, CODIGO_FORA_DA_ABRANGENCIA)

    def test_indicador_nao_oculta_falha_do_ms(self) -> None:
        """A falha de consulta é propagada em vez de liberar a gravação."""
        self.servico.obter_vigente.side_effect = ErroDominio(
            CODIGO_ABRANGENCIA_INDISPONIVEL, "MS-Abrangência indisponível."
        )
        regras = self.regras(TipoNivelAcesso.UE)
        with self.assertRaises(ErroDominio) as erro:
            regras.pode_escrever(CALENDARIO, DRE_ATUAL, UE_ATUAL)
        self.assertEqual(
            erro.exception.codigo, CODIGO_ABRANGENCIA_INDISPONIVEL
        )
