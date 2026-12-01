"""Testes da leitura do calendário e da gravação da visão."""

from datetime import UTC, date, datetime
from typing import Any
from unittest.mock import patch

from django.db.models import QuerySet
from django.test import SimpleTestCase, TestCase

from apps.core.auditoria import SISTEMA, UsuarioAuditoria
from apps.core.constants import (
    CodigoTipoEvento,
    EventoLetivo,
    LocalOcorrencia,
    StatusEvento,
    TipoFeriado,
)
from apps.core.excecoes import ErroDominio
from apps.motor_dias_letivos import queries, repository
from apps.motor_dias_letivos.constants import Aviso, CodigoErro, Motivo
from apps.motor_dias_letivos.dominio.dados_calendario import (
    Bimestre,
    Evento,
    FeriadoFixo,
    TipoCalendario,
)
from apps.motor_dias_letivos.dominio.resultados import (
    ResultadoCalendario,
    ResultadoDia,
)
from apps.motor_dias_letivos.models import VisaoCalendario
from apps.motor_dias_letivos.tests.base import (
    CONSULTAR,
    CRIADO_EM,
    BancoSimulado,
    VisaoTestCase,
)

UE = "094765"
DRE = "108100"
USUARIO = UsuarioAuditoria(nome="Maria", rf="1234567")
REUNIAO = (
    10,
    CodigoTipoEvento.REUNIAO_PEDAGOGICA,
    EventoLetivo.NAO,
    LocalOcorrencia.SME,
    EventoLetivo.NAO,
    date(2026, 2, 2),
    date(2026, 2, 3),
    None,
    None,
)
DIAS = (
    ResultadoDia(date(2026, 3, 9), True, Motivo.DIA_UTIL, None, 1, None),
    ResultadoDia(
        date(2026, 3, 8),
        False,
        Motivo.FIM_DE_SEMANA,
        None,
        1,
        Aviso.DOMINGO_SEM_LIBERACAO,
    ),
)


def resultado(*dias: ResultadoDia, total: int = 1) -> ResultadoCalendario:
    """Cria um resultado com os dias informados."""
    return ResultadoCalendario(
        dias=dias,
        total=total,
        minimo=200,
        dias_faltantes=200 - total,
        por_mes={},
        por_bimestre={},
        por_semestre={},
    )


class ConsultarTest(TestCase):
    """Valida a execução do SQL parametrizado."""

    def test_devolve_as_linhas_com_os_parametros(self) -> None:
        """Executa a consulta com parâmetros e devolve as linhas."""
        self.assertEqual(
            repository._consultar("SELECT %s, %s", [95, UE]), [(95, UE)]
        )


class MontarCalendarioTest(SimpleTestCase):
    """Valida as linhas lidas para o calendário do motor."""

    def _montar(
        self, banco: BancoSimulado, ue_codigo: str | None = None
    ) -> Any:
        with patch(CONSULTAR, side_effect=banco):
            return repository.montar_calendario(95, ue_codigo)

    def test_tipo_de_calendario(self) -> None:
        """Converte a linha do tipo de calendário."""
        calendario = self._montar(BancoSimulado())
        self.assertEqual(calendario.tipo, TipoCalendario(95, 2026, 1, 1, None))

    def test_tipo_inexistente(self) -> None:
        """Recusa tipo de calendário que a consulta não encontrou."""
        with self.assertRaises(ErroDominio) as erro:
            self._montar(BancoSimulado(tipo=[]))
        self.assertEqual(
            erro.exception.codigo, CodigoErro.CALENDARIO_NAO_ENCONTRADO
        )

    def test_bimestres_sem_hora(self) -> None:
        """Converte datas com hora para data."""
        banco = BancoSimulado(
            bimestres=[
                (1, datetime(2026, 2, 5, 0, 0), datetime(2026, 4, 30, 0, 0)),
                (2, date(2026, 5, 4), date(2026, 7, 10)),
            ]
        )
        self.assertEqual(
            self._montar(banco).bimestres,
            (
                Bimestre(1, date(2026, 2, 5), date(2026, 4, 30)),
                Bimestre(2, date(2026, 5, 4), date(2026, 7, 10)),
            ),
        )

    def test_evento_convertido(self) -> None:
        """Converte a linha do evento com tipo, letivo e escopo."""
        self.assertEqual(
            self._montar(BancoSimulado(eventos=[REUNIAO])).eventos,
            (
                Evento(
                    id=10,
                    tipo_codigo=CodigoTipoEvento.REUNIAO_PEDAGOGICA,
                    tipo_letivo=EventoLetivo.NAO,
                    tipo_local_ocorrencia=LocalOcorrencia.SME,
                    letivo=EventoLetivo.NAO,
                    inicio=date(2026, 2, 2),
                    fim=date(2026, 2, 3),
                    dre_codigo=None,
                    ue_codigo=None,
                ),
            ),
        )

    def test_evento_sem_fim_tem_um_dia(self) -> None:
        """Usa o início como fim quando o evento não tem data de fim."""
        linha = (*REUNIAO[:5], datetime(2026, 3, 9, 8, 0), None, None, None)
        evento = self._montar(BancoSimulado(eventos=[linha])).eventos[0]
        self.assertEqual((evento.inicio, evento.fim), (date(2026, 3, 9),) * 2)

    def test_evento_sem_letivo_e_informativo(self) -> None:
        """Trata evento sem letivo como informativo."""
        linha = (*REUNIAO[:4], None, *REUNIAO[5:])
        evento = self._montar(BancoSimulado(eventos=[linha])).eventos[0]
        self.assertEqual(evento.letivo, 0)

    def test_feriados_fixos(self) -> None:
        """Guarda dia, mês e nome; feriado sem nome fica com texto vazio."""
        banco = BancoSimulado(
            feriados=[
                (date(1900, 4, 21), "Tiradentes"),
                (datetime(1900, 11, 20, 0, 0), None),
            ]
        )
        self.assertEqual(
            self._montar(banco).feriados_fixos,
            (FeriadoFixo(21, 4, "Tiradentes"), FeriadoFixo(20, 11, "")),
        )

    def test_parametros_do_calendario_da_sme(self) -> None:
        """Consulta só eventos aprovados, sem UE, e feriados fixos."""
        banco = BancoSimulado()
        calendario = self._montar(banco)
        self.assertIsNone(calendario.ue_codigo)
        self.assertEqual(banco.parametros[queries.SQL_TIPO_CALENDARIO], [95])
        self.assertEqual(banco.parametros[queries.SQL_BIMESTRES], [95])
        self.assertEqual(
            banco.parametros[queries.SQL_EVENTOS],
            [95, StatusEvento.APROVADO, None],
        )
        self.assertEqual(
            banco.parametros[queries.SQL_FERIADOS_FIXOS],
            [str(TipoFeriado.FIXO.value)],
        )

    def test_parametros_do_calendario_da_ue(self) -> None:
        """Passa o código da UE para trazer também os eventos dela."""
        banco = BancoSimulado()
        calendario = self._montar(banco, UE)
        self.assertEqual(calendario.ue_codigo, UE)
        self.assertEqual(
            banco.parametros[queries.SQL_EVENTOS],
            [95, StatusEvento.APROVADO, UE],
        )


class UltimaAlteracaoTest(SimpleTestCase):
    """Confere a data da última alteração lida (D08)."""

    def test_maior_data_entre_criacao_e_alteracao(self) -> None:
        """Usa a data mais recente e ignora as nulas."""
        banco = BancoSimulado(
            alteracoes=[
                (CRIADO_EM, None),
                (datetime(2026, 3, 1, 11, 0, tzinfo=UTC), None),
                (CRIADO_EM, datetime(2026, 3, 1, 8, 30)),
            ]
        )
        with patch(CONSULTAR, side_effect=banco):
            ultima = repository.ultima_alteracao(95, UE)
        self.assertEqual(ultima, datetime(2026, 3, 1, 11, 30, tzinfo=UTC))
        self.assertEqual(
            banco.parametros[queries.SQL_ALTERACOES], [95, 95, 95, UE]
        )


class TravarVisaoTest(VisaoTestCase):
    """Confere a criação e a trava da linha da visão."""

    def test_cria_visao_vazia(self) -> None:
        """Cria a linha da SME com totais zerados e o usuário."""
        visao_id, criada = repository.travar_visao(95, None, USUARIO)
        visao = VisaoCalendario.objects.get(id=visao_id)
        self.assertTrue(criada)
        self.assertIsNone(visao.ue_codigo)
        self.assertIsNone(visao.dre_codigo)
        self.assertEqual(visao.total_dias_letivos, 0)
        self.assertEqual(
            visao.ultima_alteracao, datetime(2026, 1, 2, 13, tzinfo=UTC)
        )
        self.assertEqual(visao.criado_por, "Maria")
        self.assertEqual(visao.criado_rf, "1234567")
        self.assertIsNone(visao.alterado_em)
        self.assertFalse(visao.desatualizada)

    def test_visao_da_ue_com_a_dre(self) -> None:
        """Grava a DRE da UE, lida dos eventos dela."""
        self.banco = BancoSimulado(dre_da_ue=[(DRE,)])
        visao_id, _criada = repository.travar_visao(95, UE, SISTEMA)
        visao = VisaoCalendario.objects.get(id=visao_id)
        self.assertEqual(visao.ue_codigo, UE)
        self.assertEqual(visao.dre_codigo, DRE)
        self.assertEqual(visao.criado_por, "Sistema")
        self.assertEqual(self.banco.parametros[queries.SQL_DRE_DA_UE], [UE])

    def test_ue_sem_dre_conhecida(self) -> None:
        """Deixa a DRE nula quando a UE não tem evento com DRE."""
        visao_id, _criada = repository.travar_visao(95, UE, SISTEMA)
        self.assertIsNone(VisaoCalendario.objects.get(id=visao_id).dre_codigo)

    def test_reusa_visao_existente(self) -> None:
        """Devolve a mesma linha na segunda chamada."""
        primeira, _criada = repository.travar_visao(95, None, SISTEMA)
        segunda, criada = repository.travar_visao(95, None, SISTEMA)
        self.assertEqual(primeira, segunda)
        self.assertFalse(criada)
        self.assertEqual(VisaoCalendario.objects.count(), 1)

    def test_sme_e_ue_sao_linhas_diferentes(self) -> None:
        """Cria uma linha para a SME e outra para a UE."""
        sme, _criada = repository.travar_visao(95, None, SISTEMA)
        ue, _criada = repository.travar_visao(95, UE, SISTEMA)
        self.assertNotEqual(sme, ue)

    def test_criacao_ao_mesmo_tempo(self) -> None:
        """Usa a linha criada por outra geração no mesmo instante."""
        existente, _criada = repository.travar_visao(95, UE, SISTEMA)
        with patch.object(repository, "_existe_visao", return_value=False):
            visao_id, criada = repository.travar_visao(95, UE, SISTEMA)
        self.assertEqual(visao_id, existente)
        self.assertFalse(criada)

    def test_trava_a_linha(self) -> None:
        """Lê a linha com select_for_update."""
        original = QuerySet.select_for_update
        with patch.object(
            QuerySet,
            "select_for_update",
            autospec=True,
            side_effect=original,
        ) as trava:
            repository.travar_visao(95, None, SISTEMA)
        trava.assert_called_once()


class GravarVisaoTest(VisaoTestCase):
    """Confere a gravação do cabeçalho e dos dias."""

    def setUp(self) -> None:
        """Cria a linha da visão da SME do calendário 95."""
        super().setUp()
        self.visao_id, self.criada = repository.travar_visao(95, None, SISTEMA)

    def test_grava_cabecalho_e_dias(self) -> None:
        """Grava os totais e uma linha por data."""
        cabecalho = repository.gravar_visao(
            self.visao_id, self.criada, resultado(*DIAS), SISTEMA
        )
        self.assertEqual(cabecalho["total_dias_letivos"], 1)
        self.assertEqual(cabecalho["minimo_dias_letivos"], 200)
        self.assertEqual(cabecalho["dias_faltantes"], 199)
        self.assertIsNone(cabecalho["ue_codigo"])
        visao = VisaoCalendario.objects.get(id=self.visao_id)
        self.assertEqual(visao.dias.count(), 2)
        domingo = visao.dias.get(data=date(2026, 3, 8))
        self.assertEqual(domingo.motivo, Motivo.FIM_DE_SEMANA)
        self.assertEqual(domingo.aviso, Aviso.DOMINGO_SEM_LIBERACAO)
        self.assertIsNone(visao.alterado_em)

    def test_regerar_substitui_os_dias(self) -> None:
        """Apaga os dias antigos e marca a alteração."""
        repository.gravar_visao(self.visao_id, True, resultado(*DIAS), SISTEMA)
        repository.gravar_visao(
            self.visao_id, False, resultado(DIAS[0]), USUARIO
        )
        visao = VisaoCalendario.objects.get(id=self.visao_id)
        self.assertEqual(visao.dias.count(), 1)
        self.assertEqual(visao.alterado_por, "Maria")
        self.assertEqual(visao.alterado_rf, "1234567")
        self.assertIsNotNone(visao.alterado_em)

    def test_regerar_atualiza_a_ultima_alteracao(self) -> None:
        """Grava a última alteração lida no momento da geração."""
        self.banco = BancoSimulado(
            alteracoes=[(CRIADO_EM, datetime(2026, 3, 1, 8, 30))]
        )
        cabecalho = repository.gravar_visao(
            self.visao_id, False, resultado(*DIAS), SISTEMA
        )
        self.assertEqual(
            cabecalho["ultima_alteracao"],
            datetime(2026, 3, 1, 11, 30, tzinfo=UTC),
        )

    def test_regerar_reativa_visao_excluida(self) -> None:
        """Volta a gravar excluido como falso ao regerar."""
        VisaoCalendario.objects.filter(id=self.visao_id).update(excluido=True)
        repository.gravar_visao(
            self.visao_id, False, resultado(*DIAS), SISTEMA
        )
        self.assertFalse(
            VisaoCalendario.objects.get(id=self.visao_id).excluido
        )


class LerVisaoTest(VisaoTestCase):
    """Confere a leitura da visão gravada."""

    def setUp(self) -> None:
        """Grava a visão da SME do calendário 95."""
        super().setUp()
        visao_id, criada = repository.travar_visao(95, None, SISTEMA)
        repository.gravar_visao(visao_id, criada, resultado(*DIAS), SISTEMA)

    def test_le_cabecalho_e_dias_em_ordem(self) -> None:
        """Devolve o cabeçalho e os dias em ordem de data."""
        lida = repository.ler_visao(95, None)
        assert lida is not None
        cabecalho, dias = lida
        self.assertEqual(cabecalho["total_dias_letivos"], 1)
        self.assertEqual(dias, (DIAS[1], DIAS[0]))

    def test_sem_visao(self) -> None:
        """Devolve nulo quando a visão não foi gravada."""
        self.assertIsNone(repository.ler_visao(95, UE))

    def test_ues_com_visao(self) -> None:
        """Lista as UEs que já têm visão no calendário."""
        repository.travar_visao(95, UE, SISTEMA)
        self.assertEqual(repository.ues_com_visao(95), [UE])

    def test_ignora_visao_excluida(self) -> None:
        """Não lê a visão marcada como excluída."""
        VisaoCalendario.objects.filter(tipo_calendario_id=95).update(
            excluido=True
        )
        self.assertIsNone(repository.ler_visao(95, None))

    def test_ues_com_visao_ignora_excluida(self) -> None:
        """Não lista a UE cuja visão está marcada como excluída."""
        visao_id, _criada = repository.travar_visao(95, UE, SISTEMA)
        VisaoCalendario.objects.filter(id=visao_id).update(excluido=True)
        self.assertEqual(repository.ues_com_visao(95), [])
