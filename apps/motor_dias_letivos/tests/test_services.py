"""Testes do serviço da visão do calendário."""

from datetime import date
from typing import Any, cast
from unittest.mock import MagicMock, patch

from django.db import connection

from apps.abrangencia.constants import (
    CODIGO_FORA_DA_ABRANGENCIA,
    TipoNivelAcesso,
)
from apps.abrangencia.dominio.abrangencia_vigente import (
    ABRANGENCIA_SME,
    AbrangenciaVigente,
)
from apps.core.auditoria import SISTEMA, UsuarioAuditoria
from apps.core.constants import EventoLetivo, LocalOcorrencia, Periodo
from apps.core.excecoes import ErroDominio
from apps.motor_dias_letivos import repository
from apps.motor_dias_letivos.constants import CodigoErro, CodigoViolacao
from apps.motor_dias_letivos.dominio.dados_calendario import Escopo
from apps.motor_dias_letivos.dominio.resultados import Violacao
from apps.motor_dias_letivos.models import VisaoCalendario
from apps.motor_dias_letivos.services import (
    ServicoVisaoCalendario,
    registrar_mudanca_no_calendario,
)
from apps.motor_dias_letivos.tests.base import BancoSimulado, VisaoTestCase

UE = "094765"
DRE = "108100"
OUTRA_UE = "019262"
OUTRA_DRE = "108200"
ESCOPO_SME = Escopo(tipo_calendario_id=95, ue_codigo=None)
ESCOPO_UE = Escopo(tipo_calendario_id=95, ue_codigo=UE)
CABECALHO_SME = {
    "tipo_calendario_id": 95,
    "ue_codigo": None,
    "total_dias_letivos": 216,
    "minimo_dias_letivos": 200,
    "dias_faltantes": 0,
    "ultima_alteracao": "2026-01-02T13:00:00+00:00",
}


def nao_letivo(ue: str | None = None) -> tuple[Any, ...]:
    """Linha de evento não letivo em 10/03/2026, da SME ou da UE."""
    return (
        10,
        0,
        EventoLetivo.OPCIONAL,
        LocalOcorrencia.TODOS,
        EventoLetivo.NAO,
        date(2026, 3, 10),
        None,
        DRE if ue else None,
        ue,
    )


class GerarTest(VisaoTestCase):
    """Confere a geração e a gravação da visão."""

    def setUp(self) -> None:
        """Prepara o serviço com o calendário 95."""
        super().setUp()
        self.servico = ServicoVisaoCalendario()

    def test_gera_visao_da_sme(self) -> None:
        """Grava o cabeçalho e uma linha por data do ano (D07)."""
        self.assertEqual(self.servico.gerar(95), CABECALHO_SME)
        visao = VisaoCalendario.objects.get(tipo_calendario_id=95)
        self.assertEqual(visao.dias.count(), 365)
        self.assertEqual(visao.criado_por, "Sistema")
        self.assertEqual(visao.criado_rf, "0")

    def test_gera_visao_da_ue(self) -> None:
        """Usa os eventos da UE e grava a DRE dela."""
        self.banco = BancoSimulado(
            eventos=[nao_letivo(UE)], dre_da_ue=[(DRE,)]
        )
        cabecalho = self.servico.gerar(95, UE)
        self.assertEqual(cabecalho["ue_codigo"], UE)
        self.assertEqual(cabecalho["total_dias_letivos"], 215)
        visao = VisaoCalendario.objects.get(ue_codigo=UE)
        self.assertEqual(visao.dre_codigo, DRE)

    def test_visao_da_sme_ignora_evento_da_ue(self) -> None:
        """Não conta na visão da SME o evento de uma UE."""
        self.banco = BancoSimulado(eventos=[nao_letivo(UE)])
        self.assertEqual(self.servico.gerar(95)["total_dias_letivos"], 216)

    def test_usuario_na_auditoria(self) -> None:
        """Grava quem pediu a geração."""
        self.servico.gerar(95, usuario=UsuarioAuditoria("Maria", "1234567"))
        visao = VisaoCalendario.objects.get(tipo_calendario_id=95)
        self.assertEqual(visao.criado_por, "Maria")

    def test_regerar_reflete_o_evento_novo(self) -> None:
        """Muda os dias e o total ao regerar depois de um evento novo."""
        self.servico.gerar(95)
        self.banco = BancoSimulado(eventos=[nao_letivo()])
        cabecalho = self.servico.gerar(95)
        self.assertEqual(cabecalho["total_dias_letivos"], 215)
        visao = VisaoCalendario.objects.get(tipo_calendario_id=95)
        self.assertEqual(visao.dias.count(), 365)
        self.assertFalse(visao.dias.get(data=date(2026, 3, 10)).dia_letivo)
        self.assertEqual(visao.alterado_por, "Sistema")

    def test_calendario_nao_encontrado(self) -> None:
        """Recusa calendário inexistente sem criar a visão."""
        self.banco = BancoSimulado(tipo=[])
        with self.assertRaises(ErroDominio) as contexto:
            self.servico.gerar(999)
        self.assertEqual(
            contexto.exception.codigo, CodigoErro.CALENDARIO_NAO_ENCONTRADO
        )
        self.assertFalse(VisaoCalendario.objects.exists())

    def test_calendario_sem_bimestres(self) -> None:
        """Recusa calendário sem bimestres e desfaz a linha criada."""
        self.banco = BancoSimulado(
            tipo=[(97, 2026, Periodo.ANUAL, 3, None)], bimestres=[]
        )
        with self.assertRaises(ErroDominio) as contexto:
            self.servico.gerar(97)
        self.assertEqual(
            contexto.exception.codigo, CodigoErro.CALENDARIO_SEM_BIMESTRES
        )
        self.assertEqual(
            contexto.exception.mensagem,
            "O calendário não tem bimestres cadastrados.",
        )
        self.assertFalse(VisaoCalendario.objects.exists())

    def test_bimestres_invalidos(self) -> None:
        """Recusa bimestres inválidos e devolve as violações."""
        self.banco = BancoSimulado(
            tipo=[(14, 2020, Periodo.SEMESTRAL, 2, 1)],
            bimestres=[
                (1, date(2020, 2, 5), date(2020, 6, 26)),
                (2, date(2020, 5, 4), date(2020, 12, 23)),
            ],
        )
        with self.assertRaises(ErroDominio) as contexto:
            self.servico.gerar(14)
        self.assertEqual(
            contexto.exception.codigo, CodigoErro.BIMESTRES_INVALIDOS
        )
        violacoes = cast(list[Violacao], contexto.exception.detalhes)
        self.assertEqual(
            [violacao.codigo for violacao in violacoes],
            [CodigoViolacao.SOBREPOSICAO],
        )

    def test_trava_antes_de_ler_dentro_da_transacao(self) -> None:
        """Trava a linha da visão dentro da transação e só depois lê."""
        ordem: list[tuple[str, int]] = []
        fora = len(connection.atomic_blocks)
        travar = repository.travar_visao
        montar = repository.montar_calendario

        def travar_e_anotar(*args: Any) -> tuple[int, bool]:
            ordem.append(("travar", len(connection.atomic_blocks)))
            return travar(*args)

        def montar_e_anotar(*args: Any) -> Any:
            ordem.append(("montar", len(connection.atomic_blocks)))
            return montar(*args)

        with (
            patch.object(repository, "travar_visao", travar_e_anotar),
            patch.object(repository, "montar_calendario", montar_e_anotar),
        ):
            self.servico.gerar(95)
        self.assertEqual([nome for nome, _ in ordem], ["travar", "montar"])
        self.assertTrue(all(nivel > fora for _, nivel in ordem))


class CalcularTest(VisaoTestCase):
    """Confere o cálculo sem gravar."""

    def test_calcula_sem_gravar(self) -> None:
        """Devolve o resultado e não cria a visão."""
        resultado = ServicoVisaoCalendario().calcular(95)
        self.assertEqual(resultado.total, 216)
        self.assertFalse(VisaoCalendario.objects.exists())


class ConsultarTest(VisaoTestCase):
    """Confere a consulta da visão gravada."""

    def setUp(self) -> None:
        """Gera a visão da SME do calendário 95."""
        super().setUp()
        self.servico = ServicoVisaoCalendario()
        self.servico.gerar(95)

    def test_devolve_cabecalho_totais_e_dias(self) -> None:
        """Devolve os totais por mês, bimestre e semestre e os dias."""
        visao = self.servico.consultar(95)
        self.assertEqual(
            {chave: visao[chave] for chave in CABECALHO_SME}, CABECALHO_SME
        )
        self.assertEqual(len(visao["por_mes"]), 12)
        self.assertEqual(
            visao["por_mes"][0], {"ano": 2026, "mes": 1, "total": 0}
        )
        self.assertEqual(
            visao["por_bimestre"],
            [
                {"bimestre": 1, "total": 60},
                {"bimestre": 2, "total": 44},
                {"bimestre": 3, "total": 53},
                {"bimestre": 4, "total": 59},
            ],
        )
        self.assertEqual(
            visao["por_semestre"],
            [{"semestre": 1, "total": 104}, {"semestre": 2, "total": 112}],
        )
        self.assertEqual(len(visao["dias"]), 365)
        self.assertEqual(
            visao["dias"][45],
            {
                "data": "2026-02-15",
                "dia_letivo": False,
                "motivo": "FIM_DE_SEMANA",
                "evento_id": None,
                "bimestre": 1,
                "aviso": None,
            },
        )

    def test_nao_chama_o_motor(self) -> None:
        """Lê só o que foi gravado, sem montar nem classificar."""
        with (
            patch.object(repository, "montar_calendario") as montar,
            patch(
                "apps.motor_dias_letivos.services.classificar_calendario"
            ) as classificar,
        ):
            self.servico.consultar(95)
        montar.assert_not_called()
        classificar.assert_not_called()

    def test_ue_sem_visao_recebe_a_da_sme(self) -> None:
        """Devolve a visão da SME quando a UE não tem a sua."""
        visao = self.servico.consultar(95, UE)
        self.assertIsNone(visao["ue_codigo"])
        self.assertEqual(visao["total_dias_letivos"], 216)

    def test_ue_com_visao_propria(self) -> None:
        """Devolve a visão da UE quando ela existe."""
        self.banco = BancoSimulado(
            eventos=[nao_letivo(UE)], dre_da_ue=[(DRE,)]
        )
        self.servico.gerar(95, UE)
        visao = self.servico.consultar(95, UE)
        self.assertEqual(visao["ue_codigo"], UE)
        self.assertEqual(visao["total_dias_letivos"], 215)

    def test_visao_nao_gerada(self) -> None:
        """Recusa calendário sem visão da SME nem da UE."""
        with self.assertRaises(ErroDominio) as contexto:
            self.servico.consultar(96, UE)
        self.assertEqual(
            contexto.exception.codigo, CodigoErro.VISAO_NAO_GERADA
        )
        self.assertEqual(
            contexto.exception.mensagem,
            "A visão deste calendário ainda não foi gerada.",
        )


class ConsultarDiasLetivosTest(VisaoTestCase):
    """Valida o total de dias letivos lido da visão gravada."""

    def setUp(self) -> None:
        """Gera a visão da SME do calendário."""
        super().setUp()
        self.servico = ServicoVisaoCalendario()
        self.servico.gerar(95)

    def test_sme_ue_sem_visao_e_so_dre_recebem_a_visao_da_sme(self) -> None:
        """Sem visão própria da UE, e só com DRE, vale a visão da SME."""
        casos = ((None, None), (DRE, None), (DRE, UE))
        for dre, ue in casos:
            with self.subTest(dre=dre, ue=ue):
                self.assertEqual(
                    self.servico.consultar_dias_letivos(
                        95, ABRANGENCIA_SME, dre, ue
                    ),
                    {"dias": 216, "esta_abaixo_permitido": False},
                )

    def test_ue_com_visao_propria(self) -> None:
        """Usa a visão da UE quando ela existe."""
        self.banco = BancoSimulado(
            eventos=[nao_letivo(UE)], dre_da_ue=[(DRE,)]
        )
        self.servico.gerar(95, UE)

        self.assertEqual(
            self.servico.consultar_dias_letivos(95, ABRANGENCIA_SME, DRE, UE),
            {"dias": 215, "esta_abaixo_permitido": False},
        )

    def test_ue_de_outra_dre_recebe_a_visao_da_sme(self) -> None:
        """Com a DRE que não é a da UE, a visão da UE não é usada."""
        self.banco = BancoSimulado(
            eventos=[nao_letivo(UE)], dre_da_ue=[(DRE,)]
        )
        self.servico.gerar(95, UE)

        self.assertEqual(
            self.servico.consultar_dias_letivos(
                95, ABRANGENCIA_SME, OUTRA_DRE, UE
            ),
            {"dias": 216, "esta_abaixo_permitido": False},
        )

    def test_abaixo_do_minimo(self) -> None:
        """Indica quando faltam dias para o mínimo do calendário."""
        self.banco = BancoSimulado(
            bimestres=[
                (1, date(2026, 2, 4), date(2026, 4, 30)),
                (2, date(2026, 5, 4), date(2026, 7, 4)),
                (3, date(2026, 7, 18), date(2026, 9, 30)),
                (4, date(2026, 10, 1), date(2026, 10, 30)),
            ]
        )
        self.servico.gerar(95)

        resposta = self.servico.consultar_dias_letivos(95, ABRANGENCIA_SME)

        self.assertTrue(resposta["esta_abaixo_permitido"])
        self.assertLess(resposta["dias"], 200)

    def test_visao_nao_gerada(self) -> None:
        """Recusa calendário sem visão da SME nem da UE."""
        with self.assertRaises(ErroDominio) as contexto:
            self.servico.consultar_dias_letivos(96, ABRANGENCIA_SME, DRE, UE)

        self.assertEqual(
            contexto.exception.codigo, CodigoErro.VISAO_NAO_GERADA
        )

    def test_recusa_ue_fora_da_abrangencia(self) -> None:
        """A DRE e a UE pedidas precisam estar na abrangência do perfil."""
        abrangencia = AbrangenciaVigente(
            TipoNivelAcesso.UE, frozenset(), frozenset({(DRE, OUTRA_UE)})
        )

        with self.assertRaises(ErroDominio) as contexto:
            self.servico.consultar_dias_letivos(95, abrangencia, DRE, UE)

        self.assertEqual(contexto.exception.codigo, CODIGO_FORA_DA_ABRANGENCIA)


@patch.object(ServicoVisaoCalendario, "gerar", autospec=True)
class RegistrarMudancaNoCalendarioTest(VisaoTestCase):
    """Confere as visões regeradas depois de uma mudança."""

    def setUp(self) -> None:
        """Cria as visões de duas UEs no calendário 95."""
        super().setUp()
        repository.travar_visao(95, UE, SISTEMA)
        repository.travar_visao(95, OUTRA_UE, SISTEMA)

    def registrar(self, antes: Escopo | None, depois: Escopo | None) -> None:
        """Registra a mudança e executa o que ficou para o commit."""
        with self.captureOnCommitCallbacks(execute=True):
            registrar_mudanca_no_calendario(antes, depois)

    def gerados(self, gerar: MagicMock) -> list[tuple[int, str | None]]:
        """Retorna os escopos passados ao gerar, na ordem."""
        return [
            (chamada.args[1], chamada.args[2])
            for chamada in gerar.call_args_list
        ]

    def test_so_roda_no_commit(self, gerar: MagicMock) -> None:
        """Não gera nada antes do commit da transação."""
        with self.captureOnCommitCallbacks() as pendentes:
            registrar_mudanca_no_calendario(None, ESCOPO_UE)
            self.assertEqual(self.gerados(gerar), [])
        self.assertEqual(len(pendentes), 1)

    def test_criacao_na_ue(self, gerar: MagicMock) -> None:
        """Regera só a visão da UE."""
        self.registrar(None, ESCOPO_UE)
        self.assertEqual(self.gerados(gerar), [(95, UE)])

    def test_exclusao_na_sme_regera_as_ues(self, gerar: MagicMock) -> None:
        """Regera a SME e as UEs que já têm visão."""
        self.registrar(ESCOPO_SME, None)
        self.assertEqual(
            self.gerados(gerar), [(95, None), (95, OUTRA_UE), (95, UE)]
        )

    def test_escopos_iguais_rodam_uma_vez(self, gerar: MagicMock) -> None:
        """Regera uma vez quando antes e depois são iguais."""
        self.registrar(ESCOPO_UE, ESCOPO_UE)
        self.assertEqual(self.gerados(gerar), [(95, UE)])

    def test_troca_de_escopo(self, gerar: MagicMock) -> None:
        """Regera os dois escopos, sem repetir a UE."""
        self.registrar(ESCOPO_UE, ESCOPO_SME)
        self.assertEqual(
            self.gerados(gerar), [(95, UE), (95, None), (95, OUTRA_UE)]
        )

    def test_erro_depois_do_commit_vai_para_o_log(
        self, gerar: MagicMock
    ) -> None:
        """Registra o erro no log e segue para os demais escopos."""
        gerar.side_effect = [
            ErroDominio("BIMESTRES_INVALIDOS", "x"),
            None,
            None,
        ]
        with self.assertLogs(
            "apps.motor_dias_letivos.services", level="WARNING"
        ) as logs:
            self.registrar(ESCOPO_SME, None)
        self.assertIn("BIMESTRES_INVALIDOS", logs.output[0])
        self.assertEqual(len(self.gerados(gerar)), 3)

    def test_recusa_os_dois_nulos(self, gerar: MagicMock) -> None:
        """Recusa a chamada sem nenhum escopo."""
        with self.assertRaises(ValueError):
            registrar_mudanca_no_calendario(None, None)
        gerar.assert_not_called()
