"""Testes dos códigos de domínio compartilhados."""

from django.test import SimpleTestCase

from apps.core.constants import (
    LETIVO_INFORMATIVOS,
    Aplicacao,
    CodigoTipoEvento,
    EventoLetivo,
    LocalOcorrencia,
    ModalidadePedagogica,
    ModalidadeTipoCalendario,
    Periodo,
    StatusEvento,
    TipoData,
    TipoFeriado,
)


class TestConstantesCalendario(SimpleTestCase):
    """Protege os códigos persistidos e integrados com o legado."""

    def test_periodos(self) -> None:
        """Mantém os códigos dos períodos anual e semestral."""
        self.assertEqual(
            {item.name: item.value for item in Periodo},
            {"ANUAL": 1, "SEMESTRAL": 2},
        )

    def test_modalidades_do_tipo_calendario(self) -> None:
        """Mantém os códigos de modalidade usados pelo legado e pelo front."""
        self.assertEqual(
            {item.name: item.value for item in ModalidadeTipoCalendario},
            {"FUNDAMENTAL_MEDIO": 1, "EJA": 2, "INFANTIL": 3, "CELP": 4},
        )

    def test_aplicacoes_do_periodo_de_fechamento(self) -> None:
        """Mantém os códigos de aplicação definidos pelo legado."""
        self.assertEqual(
            {item.name: item.value for item in Aplicacao},
            {
                "SGP": 1,
                "SONDAGEM_APLICACAO": 2,
                "SONDAGEM_DIGITACAO": 3,
            }
        )
        
    def test_modalidades_pedagogicas(self) -> None:
        """Mantém os códigos pedagógicos usados pelo legado."""
        self.assertEqual(
            {item.name: item.value for item in ModalidadePedagogica},
            {
                "EDUCACAO_INFANTIL": 1,
                "EDUCACAO_DE_JOVENS_E_ADULTOS": 3,
                "CIEJA": 4,
                "ENSINO_FUNDAMENTAL": 5,
                "ENSINO_MEDIO": 6,
                "CMCT": 7,
                "MOVA": 8,
                "ETEC": 9,
                "CELP": 10,
            },
        )

    def test_classificacoes_de_dia_letivo(self) -> None:
        """Mantém os códigos que classificam a contagem letiva."""
        self.assertEqual(
            {item.name: item.value for item in EventoLetivo},
            {"SIM": 1, "NAO": 2, "OPCIONAL": 3},
        )
        self.assertEqual(LETIVO_INFORMATIVOS, frozenset({0, 4}))

    def test_tipos_de_data(self) -> None:
        """Mantém os códigos de data única e de início e fim."""
        self.assertEqual(
            {item.name: item.value for item in TipoData},
            {"UNICO": 1, "INICIO_FIM": 2},
        )

    def test_status_de_evento(self) -> None:
        """Mantém os códigos do fluxo de aprovação."""
        self.assertEqual(
            {item.name: item.value for item in StatusEvento},
            {
                "APROVADO": 1,
                "AGUARDANDO_APROVACAO": 2,
                "RECUSADO": 3,
            },
        )

    def test_locais_de_ocorrencia(self) -> None:
        """Mantém os códigos dos níveis que cadastram eventos."""
        self.assertEqual(
            {item.name: item.value for item in LocalOcorrencia},
            {
                "UE": 1,
                "DRE": 2,
                "SME": 3,
                "SME_UE": 4,
                "TODOS": 5,
            },
        )

    def test_tipos_de_feriado(self) -> None:
        """Mantém os códigos de feriado fixo e móvel do catálogo."""
        self.assertEqual(
            {item.name: item.value for item in TipoFeriado},
            {"FIXO": 1, "MOVEL": 2},
        )

    def test_tipos_de_evento_usados_nas_regras(self) -> None:
        """Mantém os códigos legados dos tipos de evento."""
        self.assertEqual(
            {item.name: item.value for item in CodigoTipoEvento},
            {
                "SEM_ATRIBUICAO": 0,
                "CONSELHO_DE_CLASSE": 1,
                "EVENTO_DRE": 2,
                "FECHAMENTO_BIMESTRE": 3,
                "FERIADO": 4,
                "FERIAS_DOCENTES": 5,
                "LIBERACAO_EXCEPCIONAL": 6,
                "LIBERACAO_BOLETIM": 7,
                "ORGANIZACAO_ESCOLAR": 8,
                "OUTROS": 9,
                "PROJETO_POLITICO_PEDAGOGICO": 10,
                "RECESSO": 11,
                "RECREIO_NAS_FERIAS": 12,
                "REPOSICAO_DE_AULA": 13,
                "REPOSICAO_DO_DIA": 14,
                "REPOSICAO_NO_RECESSO": 15,
                "REUNIAO_PEDAGOGICA": 16,
                "REUNIAO_DE_APM": 17,
                "REUNIAO_DE_CONSELHO_DE_ESCOLA": 18,
                "REUNIAO_DE_RESPONSAVEIS": 19,
                "SONDAGEM": 20,
                "SUSPENSAO_ATIVIDADES": 21,
                "FORMACAO": 22,
                "CURSO": 23,
                "ENCONTRO_MENSAL": 24,
                "SEMINARIO": 25,
                "PALESTRA": 26,
                "REUNIAO": 27,
                "ITINERANCIA_PAAI": 28,
            },
        )
