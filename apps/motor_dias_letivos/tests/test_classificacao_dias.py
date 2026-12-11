"""Testes da classificação das datas do calendário."""

from dataclasses import replace
from datetime import date
from typing import cast

from django.test import SimpleTestCase

from apps.core.constants import CodigoTipoEvento, EventoLetivo, Periodo
from apps.motor_dias_letivos.constants import Aviso, Motivo
from apps.motor_dias_letivos.dominio.classificacao_dias import (
    Efeito,
    classificar_calendario,
    efeito_do_evento,
    somar_totais,
)
from apps.motor_dias_letivos.dominio.dados_calendario import (
    Bimestre,
    Calendario,
    Evento,
    TipoCalendario,
)
from apps.motor_dias_letivos.dominio.resultados import (
    ResultadoCalendario,
    ResultadoDia,
)
from apps.motor_dias_letivos.tests.cenarios import (
    FERIADO_TIRADENTES,
    OUTRA_UE,
    OUTROS,
    REPOSICAO_DO_DIA,
    SUSPENSAO_DE_ATIVIDADES,
    calendario,
    evento,
)

DIA = date(2026, 3, 10)
SABADO = date(2026, 3, 7)
DOMINGO = date(2026, 3, 8)
TIRADENTES = date(2026, 4, 21)
FORA_DE_BIMESTRE = date(2026, 7, 10)
NAO = EventoLetivo.NAO


class EfeitoDoEventoTest(SimpleTestCase):
    """Confere o efeito de cada evento na contagem."""

    def test_letivo_sim_torna_letivo(self) -> None:
        """Torna o dia letivo com letivo 1."""
        self.assertEqual(
            efeito_do_evento(evento(REPOSICAO_DO_DIA, DIA)),
            Efeito.TORNA_LETIVO,
        )

    def test_letivo_nao_tira_o_dia(self) -> None:
        """Tira o dia com letivo 2."""
        outros = evento(OUTROS, DIA, letivo=EventoLetivo.NAO)
        self.assertEqual(efeito_do_evento(outros), Efeito.TIRA_O_DIA)

    def test_opcional_e_informativos_nao_alteram(self) -> None:
        """Não altera com letivo 0, 3 ou 4."""
        for letivo in (0, EventoLetivo.OPCIONAL, 4):
            with self.subTest(letivo=letivo):
                outros = evento(OUTROS, DIA, letivo=letivo)
                self.assertEqual(efeito_do_evento(outros), Efeito.NAO_ALTERA)

    def test_reuniao_pedagogica_sempre_tira(self) -> None:
        """Tira o dia na Reunião Pedagógica, qualquer que seja o letivo."""
        reuniao = evento(
            CodigoTipoEvento.REUNIAO_PEDAGOGICA, DIA, letivo=EventoLetivo.SIM
        )
        self.assertEqual(efeito_do_evento(reuniao), Efeito.TIRA_O_DIA)

    def test_recreio_nas_ferias_nao_altera(self) -> None:
        """Não altera no Recreio nas Férias, mesmo não letivo."""
        recreio = evento(
            CodigoTipoEvento.RECREIO_NAS_FERIAS, DIA, escopo="SME"
        )
        self.assertEqual(efeito_do_evento(recreio), Efeito.NAO_ALTERA)

    def test_evento_da_dre_nao_altera(self) -> None:
        """Não altera com evento da DRE."""
        outros = evento(OUTROS, DIA, letivo=EventoLetivo.NAO, escopo="DRE")
        self.assertEqual(efeito_do_evento(outros), Efeito.NAO_ALTERA)

    def test_fechamento_tem_efeito_pelo_tipo(self) -> None:
        """Aplica a regra do tipo independentemente da letividade gravada."""
        for letivo in (EventoLetivo.SIM, EventoLetivo.NAO, 0, 4):
            with self.subTest(letivo=letivo):
                registro = evento(
                    CodigoTipoEvento.FECHAMENTO_BIMESTRE, DIA, letivo=letivo
                )
                self.assertEqual(efeito_do_evento(registro), Efeito.NAO_ALTERA)

    def test_reposicao_parcial_preserva_o_dia(self) -> None:
        """Mantém a classificação com qualquer letividade gravada."""
        for letivo in (EventoLetivo.SIM, EventoLetivo.NAO, 0, 3, 4):
            with self.subTest(letivo=letivo):
                reposicao = evento(
                    CodigoTipoEvento.REPOSICAO_DE_AULA, DIA, letivo=letivo
                )
                self.assertEqual(
                    efeito_do_evento(reposicao), Efeito.NAO_ALTERA
                )

    def test_conselho_segue_letivo_gravado(self) -> None:
        """Preserva o efeito da letividade gravada no Conselho de Classe."""
        for letivo, esperado in (
            (EventoLetivo.SIM, Efeito.TORNA_LETIVO),
            (EventoLetivo.NAO, Efeito.TIRA_O_DIA),
            (0, Efeito.NAO_ALTERA),
            (EventoLetivo.OPCIONAL, Efeito.NAO_ALTERA),
            (4, Efeito.NAO_ALTERA),
        ):
            with self.subTest(letivo=letivo):
                registro = evento(
                    CodigoTipoEvento.CONSELHO_DE_CLASSE, DIA, letivo=letivo
                )
                self.assertEqual(efeito_do_evento(registro), esperado)

    def test_sondagem_tem_efeito_pelo_tipo(self) -> None:
        """Aplica a regra do tipo independentemente da letividade gravada."""
        for letivo in (EventoLetivo.SIM, EventoLetivo.NAO, 0, 4):
            with self.subTest(letivo=letivo):
                registro = evento(
                    CodigoTipoEvento.SONDAGEM, DIA, letivo=letivo
                )
                self.assertEqual(efeito_do_evento(registro), Efeito.NAO_ALTERA)


def letivo(dia: date, *, id: int, escopo: str = "UE") -> Evento:
    """Cria uma Reposição do Dia letiva."""
    return evento(REPOSICAO_DO_DIA, dia, escopo=escopo, id=id)


def nao_letivo(dia: date, *, id: int, escopo: str = "UE") -> Evento:
    """Cria um evento não letivo do tipo Outros."""
    return evento(OUTROS, dia, letivo=NAO, escopo=escopo, id=id)


def liberacao(dia: date, *, id: int, ue: str = "094765") -> Evento:
    """Cria uma Liberação Excepcional da UE."""
    return evento(CodigoTipoEvento.LIBERACAO_EXCEPCIONAL, dia, ue=ue, id=id)


def resultado(cal: Calendario) -> ResultadoCalendario:
    """Classifica o calendário."""
    return classificar_calendario(cal)


def dia_de(cal: Calendario, data: date) -> ResultadoDia:
    """Classifica o calendário e retorna a decisão da data."""
    return next(dia for dia in resultado(cal).dias if dia.data == data)


class JanelaTest(SimpleTestCase):
    """Confere as datas classificadas."""

    def test_ano_inteiro_em_ordem(self) -> None:
        """Classifica de 01/01 a 31/12, uma vez cada data."""
        dias = resultado(calendario()).dias
        self.assertEqual(len(dias), 365)
        self.assertEqual(dias[0].data, date(2026, 1, 1))
        self.assertEqual(dias[-1].data, date(2026, 12, 31))
        datas = [dia.data for dia in dias]
        self.assertEqual(datas, sorted(set(datas)))

    def test_janela_fica_no_ano_civil(self) -> None:
        """Vai de 01/01 a 31/12, mesmo com bimestre além do ano."""
        cal = calendario()
        alem_do_ano = (
            *cal.bimestres[:3],
            replace(cal.bimestres[3], fim=date(2027, 1, 15)),
        )
        cal = cast(Calendario, replace(cal, bimestres=alem_do_ano))
        dias = resultado(cal).dias
        self.assertEqual(dias[0].data, date(2026, 1, 1))
        self.assertEqual(dias[-1].data, date(2026, 12, 31))

    def test_evento_invertido_nao_altera(self) -> None:
        """Ignora evento com início depois do fim."""
        invertido = replace(nao_letivo(DIA, id=1), fim=date(2026, 3, 9))
        self.assertTrue(dia_de(calendario(invertido), DIA).dia_letivo)


class SemEventoTest(SimpleTestCase):
    """Confere as datas sem evento que decida."""

    def test_reunioes_informativas_preservam_dia_util_e_sabado(self) -> None:
        """Preserva o dia útil e o sábado mesmo com letividades divergentes."""
        for tipo in (
            CodigoTipoEvento.REUNIAO_DE_APM,
            CodigoTipoEvento.REUNIAO_DE_CONSELHO_DE_ESCOLA,
            CodigoTipoEvento.REUNIAO_DE_RESPONSAVEIS,
        ):
            with self.subTest(tipo=tipo):
                reuniao = evento(OUTROS, DIA, letivo=EventoLetivo.NAO)
                reuniao_util = replace(reuniao, tipo_codigo=tipo)
                reuniao_sabado = replace(
                    reuniao_util,
                    inicio=SABADO,
                    fim=SABADO,
                    letivo=EventoLetivo.SIM,
                )
                cal = calendario(reuniao_util, reuniao_sabado)
                self.assertTrue(dia_de(cal, DIA).dia_letivo)
                self.assertFalse(dia_de(cal, SABADO).dia_letivo)

    def test_reposicao_parcial_preserva_dia_util_e_sabado(self) -> None:
        """Preserva a terça letiva e o sábado não letivo."""
        casos = (
            (DIA, EventoLetivo.NAO, True),
            (SABADO, EventoLetivo.SIM, False),
        )
        for data, letivo, esperado in casos:
            with self.subTest(data=data):
                reposicao = evento(
                    CodigoTipoEvento.REPOSICAO_DE_AULA, data, letivo=letivo
                )
                self.assertEqual(
                    dia_de(calendario(reposicao), data).dia_letivo, esperado
                )

    def test_dia_util(self) -> None:
        """Conta segunda a sexta dentro de bimestre."""
        self.assertEqual(
            dia_de(calendario(), DIA),
            ResultadoDia(DIA, True, Motivo.DIA_UTIL, None, 1, None),
        )

    def test_fim_de_semana(self) -> None:
        """Não conta sábado nem domingo."""
        for data in (SABADO, DOMINGO):
            with self.subTest(data=data):
                dia = dia_de(calendario(), data)
                self.assertFalse(dia.dia_letivo)
                self.assertEqual(dia.motivo, Motivo.FIM_DE_SEMANA)

    def test_carnaval_e_feriado_sem_evento_cadastrado(self) -> None:
        """Não conta segunda e terça; quarta mantém a regra de dia útil."""
        cal = calendario()
        for data in (date(2026, 2, 16), date(2026, 2, 17)):
            with self.subTest(data=data):
                dia = dia_de(cal, data)
                self.assertFalse(dia.dia_letivo)
                self.assertEqual(dia.motivo, Motivo.FERIADO)
        self.assertTrue(dia_de(cal, date(2026, 2, 18)).dia_letivo)

    def test_eventos_de_carnaval_nao_descontam_dias_em_dobro(self) -> None:
        """O total é igual com ou sem os eventos de feriado materializados."""
        eventos = [
            evento(CodigoTipoEvento.FERIADO, data, escopo="SME")
            for data in (date(2026, 2, 16), date(2026, 2, 17))
        ]
        sem_eventos = classificar_calendario(calendario())
        com_eventos = classificar_calendario(calendario(*eventos))
        self.assertEqual(com_eventos.total, sem_eventos.total)
        self.assertEqual(com_eventos.por_mes, sem_eventos.por_mes)
        self.assertEqual(sem_eventos.por_mes[(2026, 2)], 16)

    def test_autorizacao_da_sme_supera_bloqueio_na_ue(self) -> None:
        """Conta a reposição da UE autorizada pela SME na data bloqueada."""
        suspensao = evento(SUSPENSAO_DE_ATIVIDADES, DIA, escopo="SME")
        autorizacao = evento(
            CodigoTipoEvento.LIBERACAO_EXCEPCIONAL, DIA, escopo="SME"
        )
        dia = dia_de(
            calendario(suspensao, autorizacao, letivo(DIA, id=1)), DIA
        )
        self.assertTrue(dia.dia_letivo)
        self.assertEqual(dia.motivo, Motivo.LIBERACAO_EXCEPCIONAL)

    def test_feriado_do_catalogo(self) -> None:
        """Preserva a classificação de um feriado."""
        dia = dia_de(calendario(), TIRADENTES)
        self.assertFalse(dia.dia_letivo)
        self.assertEqual(dia.motivo, Motivo.FERIADO)

    def test_feriado_em_fim_de_semana(self) -> None:
        """Usa o motivo de feriado quando ele cai no fim de semana."""
        self.assertEqual(
            dia_de(calendario(), date(2026, 4, 5)).motivo, Motivo.FERIADO
        )

    def test_feriado_da_sme_grava_o_evento(self) -> None:
        """Grava o evento de Feriado da SME que decidiu a data."""
        tiradentes = replace(FERIADO_TIRADENTES, id=40)
        dia = dia_de(calendario(tiradentes), TIRADENTES)
        self.assertEqual(dia.motivo, Motivo.FERIADO)
        self.assertEqual(dia.evento_id, 40)

    def test_fora_de_bimestre(self) -> None:
        """Não conta dia útil fora de bimestre."""
        self.assertEqual(
            dia_de(calendario(), FORA_DE_BIMESTRE),
            ResultadoDia(
                FORA_DE_BIMESTRE,
                False,
                Motivo.FORA_DE_BIMESTRE,
                None,
                None,
                None,
            ),
        )


class EventoForaDeBimestreTest(SimpleTestCase):
    """Confere o evento letivo fora de bimestre."""

    def test_avisa_evento_letivo(self) -> None:
        """Não conta e avisa quando o evento letivo cai fora."""
        dia = dia_de(
            calendario(letivo(FORA_DE_BIMESTRE, id=1)), FORA_DE_BIMESTRE
        )
        self.assertFalse(dia.dia_letivo)
        self.assertEqual(dia.motivo, Motivo.FORA_DE_BIMESTRE)
        self.assertEqual(dia.aviso, Aviso.EVENTO_FORA_DO_BIMESTRE)

    def test_sem_aviso_para_nao_letivo(self) -> None:
        """Não avisa evento não letivo fora de bimestre."""
        dia = dia_de(
            calendario(nao_letivo(FORA_DE_BIMESTRE, id=1)), FORA_DE_BIMESTRE
        )
        self.assertIsNone(dia.aviso)


class TravaDaSmeTest(SimpleTestCase):
    """Confere a data tirada pela SME."""

    def test_evento_da_sme_trava(self) -> None:
        """Não conta e grava o evento da SME."""
        dia = dia_de(calendario(nao_letivo(DIA, id=10, escopo="SME")), DIA)
        self.assertFalse(dia.dia_letivo)
        self.assertEqual(dia.motivo, Motivo.EVENTO_SME)
        self.assertEqual(dia.evento_id, 10)
        self.assertIsNone(dia.aviso)

    def test_letivo_da_ue_bloqueado(self) -> None:
        """Avisa quando a UE marcou letivo na data travada."""
        cal = calendario(
            nao_letivo(DIA, id=10, escopo="SME"), letivo(DIA, id=11)
        )
        dia = dia_de(cal, DIA)
        self.assertFalse(dia.dia_letivo)
        self.assertEqual(dia.aviso, Aviso.BLOQUEADO_PELA_SME)

    def test_trava_vale_no_sabado(self) -> None:
        """Não conta sábado letivo da UE em data travada."""
        cal = calendario(
            nao_letivo(SABADO, id=10, escopo="SME"), letivo(SABADO, id=11)
        )
        self.assertEqual(dia_de(cal, SABADO).motivo, Motivo.EVENTO_SME)

    def test_mais_antigo_decide(self) -> None:
        """Grava o evento de menor id entre os da SME."""
        cal = calendario(
            nao_letivo(DIA, id=12, escopo="SME"),
            nao_letivo(DIA, id=10, escopo="SME"),
        )
        self.assertEqual(dia_de(cal, DIA).evento_id, 10)

    def test_feriado_com_liberacao_letivo(self) -> None:
        """Conta feriado da SME com Liberação da UE."""
        cal = calendario(
            replace(FERIADO_TIRADENTES, id=40),
            letivo(TIRADENTES, id=41),
            liberacao(TIRADENTES, id=42),
        )
        dia = dia_de(cal, TIRADENTES)
        self.assertTrue(dia.dia_letivo)
        self.assertEqual(dia.motivo, Motivo.LIBERACAO_EXCEPCIONAL)
        self.assertEqual(dia.evento_id, 42)


class SabadoTest(SimpleTestCase):
    """Confere o sábado com evento letivo."""

    def test_evento_de_um_dia(self) -> None:
        """Conta sábado com evento letivo de um dia."""
        dia = dia_de(calendario(letivo(SABADO, id=1)), SABADO)
        self.assertTrue(dia.dia_letivo)
        self.assertEqual(dia.motivo, Motivo.EVENTO_UE)
        self.assertEqual(dia.evento_id, 1)

    def test_evento_de_varios_dias(self) -> None:
        """Conta o sábado dentro de evento letivo de vários dias."""
        semana = evento(REPOSICAO_DO_DIA, date(2026, 3, 6), SABADO, id=1)
        self.assertTrue(dia_de(calendario(semana), SABADO).dia_letivo)

    def test_letivo_3_nao_altera(self) -> None:
        """Não conta sábado com evento de letivo 3."""
        opcional = evento(OUTROS, SABADO, id=1)
        dia = dia_de(calendario(opcional), SABADO)
        self.assertFalse(dia.dia_letivo)
        self.assertEqual(dia.motivo, Motivo.FIM_DE_SEMANA)


class DomingoEFeriadoTest(SimpleTestCase):
    """Confere domingo e feriado com evento letivo."""

    def test_domingo_sem_liberacao(self) -> None:
        """Não conta domingo letivo sem Liberação e avisa."""
        dia = dia_de(calendario(letivo(DOMINGO, id=1)), DOMINGO)
        self.assertFalse(dia.dia_letivo)
        self.assertEqual(dia.motivo, Motivo.FIM_DE_SEMANA)
        self.assertEqual(dia.aviso, Aviso.DOMINGO_SEM_LIBERACAO)

    def test_domingo_com_liberacao(self) -> None:
        """Conta domingo letivo com Liberação e grava a Liberação."""
        cal = calendario(letivo(DOMINGO, id=1), liberacao(DOMINGO, id=2))
        self.assertEqual(
            dia_de(cal, DOMINGO),
            ResultadoDia(
                DOMINGO, True, Motivo.LIBERACAO_EXCEPCIONAL, 2, 1, None
            ),
        )

    def test_liberacao_sem_evento_letivo(self) -> None:
        """Não conta domingo só com a Liberação."""
        dia = dia_de(calendario(liberacao(DOMINGO, id=2)), DOMINGO)
        self.assertFalse(dia.dia_letivo)
        self.assertIsNone(dia.aviso)

    def test_liberacao_de_outra_ue(self) -> None:
        """Não vale Liberação de outra UE."""
        cal = calendario(
            letivo(DOMINGO, id=1), liberacao(DOMINGO, id=2, ue=OUTRA_UE)
        )
        self.assertFalse(dia_de(cal, DOMINGO).dia_letivo)

    def test_domingo_letivo_da_sme(self) -> None:
        """Não conta domingo letivo da SME no calendário da SME."""
        cal = calendario(letivo(DOMINGO, id=1, escopo="SME"), ue=None)
        self.assertEqual(
            dia_de(cal, DOMINGO).aviso, Aviso.DOMINGO_SEM_LIBERACAO
        )

    def test_feriado_sem_liberacao(self) -> None:
        """Não conta feriado letivo sem Liberação e avisa."""
        dia = dia_de(calendario(letivo(TIRADENTES, id=1)), TIRADENTES)
        self.assertFalse(dia.dia_letivo)
        self.assertEqual(dia.motivo, Motivo.FERIADO)
        self.assertEqual(dia.aviso, Aviso.FERIADO_SEM_LIBERACAO)

    def test_feriado_do_catalogo_com_liberacao(self) -> None:
        """Conta feriado do catálogo com Liberação."""
        cal = calendario(letivo(TIRADENTES, id=1), liberacao(TIRADENTES, id=2))
        self.assertEqual(
            dia_de(cal, TIRADENTES).motivo, Motivo.LIBERACAO_EXCEPCIONAL
        )


class NaoLetivoDaUeTest(SimpleTestCase):
    """Confere o evento da UE que tira o dia."""

    def test_tira_o_dia(self) -> None:
        """Não conta e grava o evento da UE."""
        dia = dia_de(calendario(nao_letivo(DIA, id=5)), DIA)
        self.assertFalse(dia.dia_letivo)
        self.assertEqual(dia.motivo, Motivo.EVENTO_UE)
        self.assertEqual(dia.evento_id, 5)
        self.assertIsNone(dia.aviso)

    def test_nao_letivo_vence_letivo(self) -> None:
        """Não conta quando há letivo e não letivo e avisa (R8)."""
        cal = calendario(letivo(SABADO, id=1), nao_letivo(SABADO, id=2))
        dia = dia_de(cal, SABADO)
        self.assertFalse(dia.dia_letivo)
        self.assertEqual(dia.motivo, Motivo.EVENTO_UE)
        self.assertEqual(dia.evento_id, 2)
        self.assertEqual(dia.aviso, Aviso.NAO_LETIVO_PREVALECEU)

    def test_reuniao_pedagogica(self) -> None:
        """Não conta o dia da Reunião Pedagógica."""
        reuniao = evento(
            CodigoTipoEvento.REUNIAO_PEDAGOGICA, DIA, letivo=NAO, id=3
        )
        self.assertEqual(dia_de(calendario(reuniao), DIA).evento_id, 3)

    def test_evento_da_dre_nao_altera(self) -> None:
        """Ignora evento da DRE."""
        cal = calendario(nao_letivo(DIA, id=5, escopo="DRE"))
        self.assertEqual(dia_de(cal, DIA).motivo, Motivo.DIA_UTIL)


class LetivoTest(SimpleTestCase):
    """Confere o evento letivo que vale na data."""

    def test_letivo_da_sme_vence_o_da_ue(self) -> None:
        """Grava o evento da SME, de maior nível."""
        cal = calendario(
            letivo(SABADO, id=1), letivo(SABADO, id=9, escopo="SME")
        )
        dia = dia_de(cal, SABADO)
        self.assertEqual(dia.motivo, Motivo.EVENTO_SME)
        self.assertEqual(dia.evento_id, 9)

    def test_menor_id_no_empate(self) -> None:
        """Grava o evento de menor id entre os da UE."""
        cal = calendario(letivo(SABADO, id=8), letivo(SABADO, id=3))
        self.assertEqual(dia_de(cal, SABADO).evento_id, 3)

    def test_varios_eventos_contam_um_dia(self) -> None:
        """Conta a data uma vez com vários eventos letivos."""
        cal = calendario(letivo(SABADO, id=8), letivo(SABADO, id=3))
        self.assertEqual(resultado(cal).total, 213)

    def test_dia_util_com_evento_letivo(self) -> None:
        """Grava o evento letivo em dia útil."""
        dia = dia_de(calendario(letivo(DIA, id=4)), DIA)
        self.assertEqual(dia.motivo, Motivo.EVENTO_UE)
        self.assertEqual(dia.evento_id, 4)


class EscopoTest(SimpleTestCase):
    """Confere os eventos usados."""

    def test_sme_ignora_eventos_da_ue(self) -> None:
        """Usa só os eventos da SME no calendário da SME."""
        cal = calendario(nao_letivo(DIA, id=5), ue=None)
        self.assertEqual(dia_de(cal, DIA).motivo, Motivo.DIA_UTIL)

    def test_ue_ignora_eventos_de_outra_ue(self) -> None:
        """Usa só os eventos da própria UE."""
        outra = replace(nao_letivo(DIA, id=5), ue_codigo=OUTRA_UE)
        self.assertEqual(
            dia_de(calendario(outra), DIA).motivo, Motivo.DIA_UTIL
        )


class AvisoTest(SimpleTestCase):
    """Confere a escolha do aviso."""

    def test_nao_letivo_prevalece_antes_do_domingo(self) -> None:
        """Escolhe o aviso que vem antes na ordem."""
        cal = calendario(letivo(DOMINGO, id=1), nao_letivo(DOMINGO, id=2))
        self.assertEqual(
            dia_de(cal, DOMINGO).aviso, Aviso.NAO_LETIVO_PREVALECEU
        )

    def test_bloqueado_antes_de_feriado(self) -> None:
        """Escolhe bloqueado pela SME antes de feriado sem Liberação."""
        cal = calendario(
            nao_letivo(TIRADENTES, id=1, escopo="SME"),
            letivo(TIRADENTES, id=2),
        )
        self.assertEqual(
            dia_de(cal, TIRADENTES).aviso, Aviso.BLOQUEADO_PELA_SME
        )

    def test_sem_aviso_em_dia_letivo(self) -> None:
        """Não avisa quando o dia ficou letivo."""
        self.assertIsNone(dia_de(calendario(letivo(DIA, id=1)), DIA).aviso)


class TotaisTest(SimpleTestCase):
    """Confere os totais e os dias que faltam."""

    def setUp(self) -> None:
        """Classifica o calendário sem eventos."""
        self.resultado = resultado(calendario())

    def test_total_e_dias_faltantes(self) -> None:
        """Soma 212 dias e não falta nenhum para o mínimo de 200."""
        self.assertEqual(self.resultado.total, 212)
        self.assertEqual(self.resultado.minimo, 200)
        self.assertEqual(self.resultado.dias_faltantes, 0)

    def test_por_bimestre(self) -> None:
        """Soma os dias de cada bimestre."""
        self.assertEqual(
            self.resultado.por_bimestre, {1: 58, 2: 44, 3: 52, 4: 58}
        )

    def test_por_semestre_no_anual(self) -> None:
        """Põe os bimestres 1 e 2 no 1º semestre e 3 e 4 no 2º."""
        self.assertEqual(self.resultado.por_semestre, {1: 102, 2: 110})

    def test_por_mes_com_meses_sem_dia_letivo(self) -> None:
        """Traz todos os meses da janela, com zero em janeiro."""
        por_mes = self.resultado.por_mes
        self.assertEqual(len(por_mes), 12)
        self.assertEqual(por_mes[(2026, 1)], 0)
        self.assertEqual(por_mes[(2026, 2)], 16)
        self.assertEqual(por_mes[(2026, 7)], 13)
        self.assertEqual(sum(por_mes.values()), 212)

    def test_dias_faltantes_abaixo_do_minimo(self) -> None:
        """Calcula os dias que faltam quando o total fica abaixo."""
        cal = calendario()
        sem_o_4o = cast(Calendario, replace(cal, bimestres=cal.bimestres[:3]))
        resultado_sem_o_4o = resultado(sem_o_4o)
        self.assertEqual(resultado_sem_o_4o.total, 154)
        self.assertEqual(resultado_sem_o_4o.dias_faltantes, 46)

    def test_semestral(self) -> None:
        """Usa o mínimo de 100 e o semestre do tipo."""
        tipo = TipoCalendario(
            id=200,
            ano_letivo=2026,
            periodo=Periodo.SEMESTRAL,
            modalidade=2,
            semestre=2,
        )
        cal = Calendario(
            tipo=tipo,
            ue_codigo=None,
            bimestres=(
                Bimestre(1, date(2026, 7, 18), date(2026, 9, 30)),
                Bimestre(2, date(2026, 10, 1), date(2026, 12, 22)),
            ),
            eventos=(),
            feriados_fixos=calendario().feriados_fixos,
        )
        semestral = resultado(cal)
        self.assertEqual(semestral.minimo, 100)
        self.assertEqual(semestral.por_semestre, {2: 110})
        self.assertEqual(semestral.dias_faltantes, 0)

    def test_semestral_sem_semestre(self) -> None:
        """Não soma semestre quando o tipo semestral não tem."""
        tipo = replace(
            calendario().tipo, periodo=Periodo.SEMESTRAL, semestre=None
        )
        cal = cast(Calendario, replace(calendario(), tipo=tipo))
        self.assertEqual(resultado(cal).por_semestre, {})


class SomarTotaisTest(SimpleTestCase):
    """Confere a soma dos totais a partir dos dias já classificados."""

    def test_mesmos_totais_da_classificacao(self) -> None:
        """Soma igual à classificação, usando só os dias e o tipo."""
        classificado = resultado(calendario(letivo(SABADO, id=1)))
        self.assertEqual(
            somar_totais(classificado.dias, calendario().tipo), classificado
        )
