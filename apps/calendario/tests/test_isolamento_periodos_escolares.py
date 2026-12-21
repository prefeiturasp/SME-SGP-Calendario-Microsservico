"""Testes das regras de limite no motor e no cadastro de bimestres."""

from dataclasses import asdict
from datetime import date
from unittest.mock import patch

from django.test import SimpleTestCase, override_settings
from rest_framework.test import APIClient

from apps.calendario.models import PeriodoEscolar
from apps.calendario.tests.test_periodos_escolares import (
    PeriodosBase,
    bimestres,
    payload,
)
from apps.calendario.validacao_periodos_escolares import (
    ValidadorPeriodoEscolar,
)
from apps.core.api.excecoes import tratar_excecao
from apps.core.excecoes import ErroDominio
from apps.core.tests.usuarios import autenticar_usuario
from apps.motor_dias_letivos.constants import CodigoViolacao
from apps.motor_dias_letivos.dominio.dados_calendario import Bimestre
from apps.motor_dias_letivos.dominio.politicas_calendario import (
    bimestres_sobrepostos,
    obter_politica,
)
from apps.motor_dias_letivos.services import ServicoVisaoCalendario
from apps.motor_dias_letivos.tests.base import BancoSimulado, VisaoTestCase


def com_limite_compartilhado(quantidade: int = 4) -> list[Bimestre]:
    """Retorna bimestres com o mesmo dia de limite."""
    periodos = bimestres()[:quantidade]
    periodos[1] = Bimestre(2, periodos[0].fim, periodos[1].fim)
    return periodos


class IsolamentoValidacaoTest(SimpleTestCase):
    """Compara a validação do motor com a validação do cadastro."""

    def test_politica_original_aceita_limite_no_individual_e_no_conjunto(
        self,
    ) -> None:
        """Aceita o dia de limite compartilhado nas políticas do motor."""
        for periodo, quantidade in ((1, 4), (2, 2)):
            with self.subTest(periodo=periodo):
                politica = obter_politica(periodo)
                periodos = com_limite_compartilhado(quantidade)
                self.assertEqual(bimestres_sobrepostos(periodos), [])
                self.assertEqual(
                    politica.validar_bimestre(periodos[1], periodos[:1], 2026),
                    [],
                )
                self.assertEqual(
                    politica.validar_bimestres(periodos, 2026), []
                )

    def test_gravacao_rejeita_limite_sem_modificar_a_politica(self) -> None:
        """Rejeita o dia compartilhado no cadastro sem alterar a política."""
        for periodo, quantidade in ((1, 4), (2, 2)):
            with self.subTest(periodo=periodo):
                politica = obter_politica(periodo)
                periodos = com_limite_compartilhado(quantidade)
                violacoes = ValidadorPeriodoEscolar().validar(
                    politica, periodos, 2026
                )
                self.assertEqual(
                    [asdict(item) for item in violacoes],
                    [
                        {
                            "codigo": CodigoViolacao.SOBREPOSICAO,
                            "mensagem": "O início do 2º bimestre deve ser "
                            "posterior ao fim do 1º bimestre.",
                            "datas": (),
                            "bimestre": 2,
                            "campo": "periodo_inicio",
                            "bimestre_relacionado": 1,
                        }
                    ],
                )
                self.assertEqual(
                    politica.validar_bimestres(periodos, 2026), []
                )

    def test_motor_preserva_mensagem_e_contrato_de_erro_anteriores(
        self,
    ) -> None:
        """Mantém a mensagem e os campos de erro usados pelo motor."""
        periodos = bimestres()
        periodos[1] = Bimestre(2, date(2026, 4, 29), periodos[1].fim)
        violacoes = obter_politica(1).validar_bimestres(periodos, 2026)
        resposta = tratar_excecao(
            ErroDominio(
                "BIMESTRES_INVALIDOS", "Bimestres inválidos.", violacoes
            ),
            {},
        )
        assert resposta is not None
        self.assertEqual(
            resposta.data["erros"],
            [
                {
                    "codigo": CodigoViolacao.SOBREPOSICAO,
                    "mensagem": "O início do 2º bimestre não pode ser "
                    "anterior ao fim do 1º bimestre.",
                    "datas": [],
                }
            ],
        )

    def test_numeros_invalidos_sao_localizados_individualmente(self) -> None:
        """Identifica separadamente os bimestres com numeração inválida."""
        periodos = bimestres()
        periodos[0] = Bimestre(0, periodos[0].inicio, periodos[0].fim)
        periodos[-1] = Bimestre(5, periodos[-1].inicio, periodos[-1].fim)
        violacoes = ValidadorPeriodoEscolar().validar(
            obter_politica(1), periodos, 2026
        )
        self.assertEqual(
            [(item.codigo, item.bimestre, item.campo) for item in violacoes],
            [
                (CodigoViolacao.NUMERO_FORA_DA_FAIXA, 0, "bimestre"),
                (CodigoViolacao.NUMERO_FORA_DA_FAIXA, 5, "bimestre"),
            ],
        )

    def test_erros_simultaneos_mantem_ordem_e_localizacao(self) -> None:
        """Preserva a ordem e os campos dos erros de data."""
        periodos = [
            Bimestre(1, date(2027, 2, 4), date(2026, 4, 30)),
            Bimestre(2, date(2026, 5, 4), date(2025, 7, 4)),
            *bimestres()[2:],
        ]
        violacoes = ValidadorPeriodoEscolar().validar(
            obter_politica(1), list(reversed(periodos)), 2026
        )
        self.assertEqual(
            [(item.codigo, item.bimestre, item.campo) for item in violacoes],
            [
                (CodigoViolacao.INICIO_APOS_FIM, 1, "periodo_inicio"),
                (CodigoViolacao.INICIO_APOS_FIM, 2, "periodo_inicio"),
                (CodigoViolacao.FORA_DO_ANO_LETIVO, 1, "periodo_inicio"),
                (CodigoViolacao.FORA_DO_ANO_LETIVO, 2, "periodo_fim"),
            ],
        )

    def test_repeticao_e_quantidade_preservam_detalhes_do_formulario(
        self,
    ) -> None:
        """Informa erros de numeração repetida e quantidade incorreta."""
        periodos = [bimestres()[0], bimestres()[0]]
        violacoes = ValidadorPeriodoEscolar().validar(
            obter_politica(1), periodos, 2026
        )
        self.assertEqual(
            [(item.codigo, item.bimestre, item.campo) for item in violacoes],
            [
                (CodigoViolacao.NUMERO_REPETIDO, 1, "bimestre"),
                (CodigoViolacao.QUANTIDADE_DIFERENTE, None, None),
            ],
        )


@override_settings(API_KEY="chave-de-teste", API_KEY_HEADER="X-API-Key")
class IsolamentoApiTest(PeriodosBase):
    """Testa a regra de limite no cadastro e na alteração."""

    def setUp(self) -> None:
        """Autentica o cliente e informa o usuário para auditoria."""
        super().setUp()
        conferir = patch(
            "apps.abrangencia.services.ServicoAbrangencia."
            "conferir_tipo_calendario"
        )
        conferir.start()
        self.addCleanup(conferir.stop)
        self.url = f"/api/v1/bimestres/calendarios/{self.uuid}"
        self.cliente = APIClient()
        autenticar_usuario(self.cliente)

    def test_cadastro_rejeita_limite_anual_e_semestral_sem_gravar(
        self,
    ) -> None:
        """Rejeita bimestres com o mesmo dia de limite no POST."""
        for periodo, quantidade in ((1, 4), (2, 2)):
            with self.subTest(periodo=periodo):
                self.calendario.periodo = periodo
                self.calendario.save()
                resposta = self.cliente.post(
                    self.url,
                    payload(com_limite_compartilhado(quantidade)),
                    format="json",
                )
                self.assertEqual(resposta.status_code, 400)
                detalhe = resposta.data["detalhes"][0]
                self.assertEqual(detalhe["codigo"], "SOBREPOSICAO")
                self.assertEqual(detalhe["bimestre"], 2)
                self.assertEqual(detalhe["campo"], "periodo_inicio")
                self.assertEqual(detalhe["bimestre_relacionado"], 1)
                self.assertFalse(PeriodoEscolar.objects.exists())

    def test_alteracao_rejeita_limite_e_preserva_conjunto_e_auditoria(
        self,
    ) -> None:
        """Rejeita limites iguais no PUT e preserva os dados existentes."""
        for periodo, quantidade in ((1, 4), (2, 2)):
            with self.subTest(periodo=periodo):
                PeriodoEscolar.objects.all().delete()
                self.calendario.periodo = periodo
                self.calendario.save()
                criado = self.cliente.post(
                    self.url, payload(bimestres()[:quantidade]), format="json"
                )
                self.assertEqual(criado.status_code, 201)
                antes = self.cliente.get(self.url).data
                resposta = self.cliente.put(
                    self.url,
                    payload(com_limite_compartilhado(quantidade)),
                    format="json",
                )
                self.assertEqual(resposta.status_code, 400)
                self.assertEqual(
                    resposta.data["mensagens"],
                    [
                        "O início do 2º bimestre deve ser posterior ao fim "
                        "do 1º bimestre."
                    ],
                )
                self.assertEqual(self.cliente.get(self.url).data, antes)


class IsolamentoMotorTest(VisaoTestCase):
    """Testa o cálculo do calendário com a política original."""

    def test_motor_calcula_com_limite_compartilhado(self) -> None:
        """Calcula a visão quando os bimestres compartilham o dia de limite."""
        self.banco = BancoSimulado(
            bimestres=[
                (item.numero, item.inicio, item.fim)
                for item in com_limite_compartilhado()
            ]
        )
        resultado = ServicoVisaoCalendario().calcular(95)
        self.assertEqual(len(resultado.dias), 365)
        self.assertGreater(resultado.total, 0)
