"""Testes do cálculo das datas de recorrência."""

from datetime import date

from django.test import SimpleTestCase

from apps.core.excecoes import ErroDominio
from apps.eventos.constants import PadraoRecorrencia, PadraoRecorrenciaMensal
from apps.eventos.erros import CodigoErroEvento
from apps.eventos.recorrencia import RegraRecorrencia, gerar_datas

DOMINGO = 0
SEGUNDA = 1
QUARTA = 3
SEXTA = 5


def _semanal(
    inicio: date, fim: date, dias: tuple[int, ...], cada: int = 1
) -> RegraRecorrencia:
    """Monta uma regra semanal."""
    return RegraRecorrencia(
        padrao=PadraoRecorrencia.SEMANAL,
        data_inicio=inicio,
        data_fim=fim,
        repete_a_cada=cada,
        dias_da_semana=dias,
    )


def _mensal(
    inicio: date,
    fim: date,
    padrao: PadraoRecorrenciaMensal,
    dia: int | None = None,
    dias: tuple[int, ...] = (),
    cada: int = 1,
) -> RegraRecorrencia:
    """Monta uma regra mensal."""
    return RegraRecorrencia(
        padrao=PadraoRecorrencia.MENSAL,
        data_inicio=inicio,
        data_fim=fim,
        repete_a_cada=cada,
        dias_da_semana=dias,
        padrao_mensal=padrao,
        dia_de_ocorrencia=dia,
    )


def _dias(mes: int, *dias: int) -> list[date]:
    """Monta datas de 2026 em um mesmo mês."""
    return [date(2026, mes, dia) for dia in dias]


class SemanalTest(SimpleTestCase):
    """Confere a recorrência semanal."""

    def test_dias_escolhidos_em_cada_semana(self) -> None:
        """Gera segundas e quartas, em ordem."""
        regra = _semanal(
            date(2026, 3, 2), date(2026, 3, 15), (QUARTA, SEGUNDA)
        )

        self.assertEqual(gerar_datas(regra), _dias(3, 2, 4, 9, 11))

    def test_primeira_semana_comeca_na_data_de_inicio(self) -> None:
        """Dias da primeira semana antes do início ficam de fora."""
        regra = _semanal(
            date(2026, 3, 4), date(2026, 3, 10), (SEGUNDA, QUARTA)
        )

        self.assertEqual(gerar_datas(regra), _dias(3, 4, 9))

    def test_inicio_no_domingo(self) -> None:
        """O domingo de início conta como dia da semana."""
        regra = _semanal(date(2026, 3, 1), date(2026, 3, 15), (DOMINGO,))

        self.assertEqual(gerar_datas(regra), _dias(3, 1, 8, 15))

    def test_a_cada_duas_semanas(self) -> None:
        """Salta semanas inteiras entre as ocorrências."""
        regra = _semanal(
            date(2026, 3, 2), date(2026, 3, 31), (SEGUNDA, QUARTA), cada=2
        )

        self.assertEqual(gerar_datas(regra), _dias(3, 2, 4, 16, 18, 30))

    def test_data_fim_e_inclusiva(self) -> None:
        """A ocorrência na data final entra; depois dela, não."""
        regra = _semanal(date(2026, 3, 2), date(2026, 3, 9), (SEGUNDA,))

        self.assertEqual(gerar_datas(regra), _dias(3, 2, 9))

    def test_atravessa_a_virada_do_ano(self) -> None:
        """A semana que cruza o ano não perde datas."""
        regra = _semanal(date(2026, 12, 28), date(2027, 1, 5), (QUARTA, SEXTA))

        self.assertEqual(
            gerar_datas(regra), [date(2026, 12, 30), date(2027, 1, 1)]
        )

    def test_periodo_invertido_nao_gera_datas(self) -> None:
        """Término antes do início resulta em lista vazia."""
        regra = _semanal(date(2026, 3, 10), date(2026, 3, 9), (SEGUNDA,))

        self.assertEqual(gerar_datas(regra), [])


class MensalNoDiaTest(SimpleTestCase):
    """Confere a recorrência mensal em um dia do mês."""

    def test_pula_o_mes_do_inicio_se_o_dia_ja_passou(self) -> None:
        """Dia anterior ao início não entra."""
        regra = _mensal(
            date(2026, 1, 20),
            date(2026, 4, 30),
            PadraoRecorrenciaMensal.NO_DIA,
            dia=15,
        )

        self.assertEqual(
            gerar_datas(regra),
            [date(2026, 2, 15), date(2026, 3, 15), date(2026, 4, 15)],
        )

    def test_mes_sem_o_dia_fica_sem_ocorrencia(self) -> None:
        """O dia 31 não existe em fevereiro nem em abril."""
        regra = _mensal(
            date(2026, 1, 1),
            date(2026, 5, 31),
            PadraoRecorrenciaMensal.NO_DIA,
            dia=31,
        )

        self.assertEqual(
            gerar_datas(regra),
            [date(2026, 1, 31), date(2026, 3, 31), date(2026, 5, 31)],
        )

    def test_29_de_fevereiro_so_em_ano_bissexto(self) -> None:
        """Fevereiro tem o dia 29 em 2028, mas não em 2026."""
        bissexto = _mensal(
            date(2028, 1, 1),
            date(2028, 3, 31),
            PadraoRecorrenciaMensal.NO_DIA,
            dia=29,
        )
        comum = _mensal(
            date(2026, 1, 1),
            date(2026, 3, 31),
            PadraoRecorrenciaMensal.NO_DIA,
            dia=29,
        )

        self.assertEqual(
            gerar_datas(bissexto),
            [date(2028, 1, 29), date(2028, 2, 29), date(2028, 3, 29)],
        )
        self.assertEqual(
            gerar_datas(comum), [date(2026, 1, 29), date(2026, 3, 29)]
        )

    def test_a_cada_dois_meses(self) -> None:
        """Salta meses entre as ocorrências."""
        regra = _mensal(
            date(2026, 1, 1),
            date(2026, 12, 31),
            PadraoRecorrenciaMensal.NO_DIA,
            dia=10,
            cada=2,
        )

        self.assertEqual(
            [d.month for d in gerar_datas(regra)], [1, 3, 5, 7, 9, 11]
        )

    def test_atravessa_a_virada_do_ano(self) -> None:
        """Depois de dezembro vem janeiro do ano seguinte."""
        regra = _mensal(
            date(2026, 11, 1),
            date(2027, 2, 28),
            PadraoRecorrenciaMensal.NO_DIA,
            dia=5,
        )

        self.assertEqual(
            gerar_datas(regra),
            [
                date(2026, 11, 5),
                date(2026, 12, 5),
                date(2027, 1, 5),
                date(2027, 2, 5),
            ],
        )

    def test_ocorrencia_depois_da_data_fim_fica_de_fora(self) -> None:
        """O dia do mês que cai depois do término não entra."""
        regra = _mensal(
            date(2026, 3, 1),
            date(2026, 3, 10),
            PadraoRecorrenciaMensal.NO_DIA,
            dia=15,
        )

        self.assertEqual(gerar_datas(regra), [])

    def test_para_no_ultimo_ano_possivel(self) -> None:
        """Um período até o fim do calendário não estoura o ano."""
        regra = _mensal(
            date(9999, 11, 1),
            date.max,
            PadraoRecorrenciaMensal.NO_DIA,
            dia=5,
        )

        self.assertEqual(
            gerar_datas(regra), [date(9999, 11, 5), date(9999, 12, 5)]
        )


class MensalPorSemanaTest(SimpleTestCase):
    """Confere a recorrência mensal por posição do dia da semana."""

    def test_primeira_segunda(self) -> None:
        """Pega a primeira segunda de cada mês."""
        regra = _mensal(
            date(2026, 3, 1),
            date(2026, 4, 30),
            PadraoRecorrenciaMensal.PRIMEIRA,
            dias=(SEGUNDA,),
        )

        self.assertEqual(
            gerar_datas(regra), [date(2026, 3, 2), date(2026, 4, 6)]
        )

    def test_terceira_quarta(self) -> None:
        """Pega a terceira quarta do mês."""
        regra = _mensal(
            date(2026, 3, 1),
            date(2026, 3, 31),
            PadraoRecorrenciaMensal.TERCEIRA,
            dias=(QUARTA,),
        )

        self.assertEqual(gerar_datas(regra), _dias(3, 18))

    def test_ultima_sexta(self) -> None:
        """Pega a última sexta de cada mês."""
        regra = _mensal(
            date(2026, 3, 1),
            date(2026, 4, 30),
            PadraoRecorrenciaMensal.ULTIMA,
            dias=(SEXTA,),
        )

        self.assertEqual(
            gerar_datas(regra), [date(2026, 3, 27), date(2026, 4, 24)]
        )

    def test_posicao_antes_do_inicio_fica_de_fora(self) -> None:
        """A primeira segunda de março já passou quando o início é dia 10."""
        regra = _mensal(
            date(2026, 3, 10),
            date(2026, 4, 30),
            PadraoRecorrenciaMensal.PRIMEIRA,
            dias=(SEGUNDA,),
        )

        self.assertEqual(gerar_datas(regra), [date(2026, 4, 6)])

    def test_usa_so_o_primeiro_dia_da_semana(self) -> None:
        """Com vários dias marcados, vale o primeiro."""
        regra = _mensal(
            date(2026, 3, 1),
            date(2026, 3, 31),
            PadraoRecorrenciaMensal.PRIMEIRA,
            dias=(QUARTA, SEGUNDA),
        )

        self.assertEqual(gerar_datas(regra), _dias(3, 4))


class ValidacaoTest(SimpleTestCase):
    """Confere as recusas de regras incompletas e do limite."""

    def _codigo(self, regra: RegraRecorrencia, **extra: int) -> str:
        with self.assertRaises(ErroDominio) as ctx:
            gerar_datas(regra, **extra)
        return ctx.exception.codigo

    def test_regras_invalidas(self) -> None:
        """Cada regra incompleta é recusada como recorrência inválida."""
        inicio, fim = date(2026, 3, 1), date(2026, 3, 31)
        mensal = PadraoRecorrenciaMensal
        casos = {
            "intervalo zero": _semanal(inicio, fim, (SEGUNDA,), cada=0),
            "dia da semana fora da faixa": _semanal(inicio, fim, (7,)),
            "semanal sem dias": _semanal(inicio, fim, ()),
            "mensal sem tipo": RegraRecorrencia(
                PadraoRecorrencia.MENSAL, inicio, fim, 1
            ),
            "no dia sem dia": _mensal(inicio, fim, mensal.NO_DIA),
            "no dia zero": _mensal(inicio, fim, mensal.NO_DIA, dia=0),
            "no dia 32": _mensal(inicio, fim, mensal.NO_DIA, dia=32),
            "posicional sem dia da semana": _mensal(
                inicio, fim, mensal.PRIMEIRA
            ),
        }
        for nome, regra in casos.items():
            with self.subTest(nome):
                self.assertEqual(
                    self._codigo(regra),
                    CodigoErroEvento.RECORRENCIA_INVALIDA,
                )

    def test_limite_de_ocorrencias(self) -> None:
        """Gerar mais datas que o limite é recusado."""
        regra = _semanal(date(2026, 3, 1), date(2026, 12, 31), tuple(range(7)))

        self.assertEqual(
            self._codigo(regra, limite=10),
            CodigoErroEvento.RECORRENCIA_EXCEDE_LIMITE,
        )

    def test_exatamente_no_limite_e_aceito(self) -> None:
        """Gerar o número exato de datas do limite passa."""
        regra = _semanal(date(2026, 3, 2), date(2026, 3, 8), (SEGUNDA,))

        self.assertEqual(len(gerar_datas(regra, limite=1)), 1)
