"""Testes dos services do app eventos."""

from dataclasses import replace
from datetime import date
from typing import Any
from unittest.mock import MagicMock, call, patch

from django.core.exceptions import ObjectDoesNotExist
from django.test import TestCase

from apps.core.auditoria import SISTEMA, UsuarioAuditoria
from apps.core.constants import (
    LocalOcorrencia,
    StatusEvento,
    TipoData,
    TipoEvento,
)
from apps.core.excecoes import ErroDominio
from apps.eventos.constants import (
    MENSAGEM_EVENTO_ALTERADO,
    MENSAGEM_EVENTO_CADASTRADO,
    TAMANHO_PAGINA_MAXIMO,
    TAMANHO_PAGINA_PADRAO,
)
from apps.eventos.erros import CodigoErroEvento
from apps.eventos.services import ServicoEvento
from apps.motor_dias_letivos.constants import CodigoViolacao
from apps.motor_dias_letivos.dominio.dados_calendario import (
    Bimestre,
    Calendario,
    Escopo,
)
from apps.motor_dias_letivos.dominio.dados_calendario import (
    Evento as EventoDominio,
)
from apps.motor_dias_letivos.dominio.dados_calendario import (
    TipoCalendario as TipoCalendarioDominio,
)
from apps.motor_dias_letivos.dominio.resultados import Violacao

MOTOR = "apps.eventos.services"
USUARIO = UsuarioAuditoria(nome="Fulano de Tal", rf="0000001")


def _tipo(**alteracoes: Any) -> dict[str, Any]:
    """Monta um tipo de evento comum, não letivo e de data única."""
    tipo = {
        "id": 20,
        "codigo": TipoEvento.ORGANIZACAO_ESCOLAR,
        "tipo_data": TipoData.UNICO,
        "local_ocorrencia": LocalOcorrencia.TODOS,
        "letivo": 2,
    }
    tipo.update(alteracoes)
    return tipo


def _dados(**alteracoes: Any) -> dict[str, Any]:
    """Monta os dados de um evento válido da SME."""
    dados = {
        "nome": "Evento de teste",
        "descricao": "",
        "data_inicio": date(2026, 3, 10),
        "data_fim": None,
        "tipo_calendario_id": 1,
        "tipo_evento_id": 20,
        "feriado_id": None,
        "dre_id": None,
        "ue_id": None,
        "letivo": None,
        "bimestre": [],
        "data_confirmada": False,
    }
    dados.update(alteracoes)
    return dados


def _calendario(*eventos: EventoDominio) -> Calendario:
    """Monta um calendário simples com um bimestre."""
    return Calendario(
        tipo=TipoCalendarioDominio(
            id=1, ano_letivo=2026, periodo=1, modalidade=1, semestre=None
        ),
        ue_codigo=None,
        bimestres=(Bimestre(1, date(2026, 2, 1), date(2026, 4, 30)),),
        eventos=tuple(eventos),
        feriados_fixos=(),
    )


class ServicoEventoTestCase(TestCase):
    """Prepara o serviço com repositórios e motor substituídos."""

    def setUp(self) -> None:
        """Cria os repositórios falsos e as substituições do motor."""
        self.repositorio = MagicMock()
        self.repositorio_tipo = MagicMock()
        self.repositorio_tipo.obter_por_id.return_value = _tipo()
        self.repositorio.inserir.return_value = {"id": 7}
        self.servico = ServicoEvento(self.repositorio, self.repositorio_tipo)
        self.calendario = _calendario()
        self.montar = self._substituir("montar_calendario")
        self.montar.return_value = self.calendario
        self.validar = self._substituir("validar_evento")
        self.validar.return_value = []
        self.aprovacao = self._substituir("exige_aprovacao")
        self.aprovacao.return_value = False
        self.registrar = self._substituir("registrar_mudanca_no_calendario")

    def _substituir(self, nome: str) -> MagicMock:
        """Substitui um nome importado no serviço até o fim do teste."""
        patcher = patch(f"{MOTOR}.{nome}")
        self.addCleanup(patcher.stop)
        return patcher.start()


class ListarObterTest(ServicoEventoTestCase):
    """Confere a lista e o detalhe."""

    def test_listar_repassa_filtro_e_paginacao(self) -> None:
        """Separa a paginação do filtro e chama o repositório."""
        self.repositorio.listar_filtrado.return_value = {"itens": []}

        resposta = self.servico.listar(
            {"tipo_calendario_id": 1, "pagina_atual": 2, "tamanho_pagina": 30}
        )

        self.assertEqual(resposta, {"itens": []})
        self.repositorio.listar_filtrado.assert_called_once_with(
            {"tipo_calendario_id": 1}, 2, 30
        )

    def test_listar_usa_padroes_e_limita_o_tamanho(self) -> None:
        """Sem paginação vale o padrão; o tamanho nunca passa do máximo."""
        self.servico.listar({"tipo_calendario_id": 1})
        self.servico.listar(
            {"tipo_calendario_id": 1, "tamanho_pagina": 10_000}
        )

        self.assertEqual(
            self.repositorio.listar_filtrado.call_args_list,
            [
                call({"tipo_calendario_id": 1}, 0, TAMANHO_PAGINA_PADRAO),
                call({"tipo_calendario_id": 1}, 0, TAMANHO_PAGINA_MAXIMO),
            ],
        )

    def test_obter_devolve_o_detalhe_com_os_campos_de_apoio(self) -> None:
        """Soma ao que o repositório traz o letivo numérico e as permissões."""
        self.repositorio.obter_detalhe.return_value = {
            "id": 5,
            "letivo": "2",
            "status": StatusEvento.APROVADO,
            "tipo_evento_id": 20,
        }

        detalhe = self.servico.obter(5)

        self.assertEqual(detalhe["id"], 5)
        self.assertEqual(detalhe["letivo"], 2)
        self.assertIs(detalhe["pode_alterar"], True)
        self.assertIs(
            detalhe["pode_alterar_excluir_por_perfil_abrangencia"], True
        )
        self.assertIsNone(detalhe["recorrencia_eventos"])

    def test_obter_letivo_nao_numerico_vira_nulo(self) -> None:
        """Letivo ausente ou fora do padrão não vira número."""
        for letivo in (None, "", "x"):
            with self.subTest(letivo=letivo):
                self.repositorio.obter_detalhe.return_value = {
                    "id": 5,
                    "letivo": letivo,
                }

                self.assertIsNone(self.servico.obter(5)["letivo"])

    def test_obter_marca_que_nao_pode_alterar(self) -> None:
        """Em aprovação ou de tipo somente leitura, não pode alterar."""
        casos = (
            (StatusEvento.AGUARDANDO_APROVACAO, False),
            (StatusEvento.APROVADO, True),
        )
        for status, somente_leitura in casos:
            with self.subTest(status=status, somente_leitura=somente_leitura):
                self.repositorio.obter_detalhe.return_value = {
                    "id": 5,
                    "letivo": "1",
                    "status": status,
                    "tipo_evento_id": 20,
                }
                self.repositorio_tipo.obter_por_id.return_value = _tipo(
                    somente_leitura=somente_leitura
                )

                self.assertIs(self.servico.obter(5)["pode_alterar"], False)

    def test_obter_inexistente(self) -> None:
        """Evento que não existe vira erro de domínio."""
        self.repositorio.obter_detalhe.side_effect = ObjectDoesNotExist

        with self.assertRaises(ErroDominio) as ctx:
            self.servico.obter(5)

        self.assertEqual(
            ctx.exception.codigo, CodigoErroEvento.EVENTO_NAO_ENCONTRADO
        )


class CriarTest(ServicoEventoTestCase):
    """Confere o cadastro de eventos."""

    def test_sem_usuario_grava_o_sistema(self) -> None:
        """Sem usuário informado, a auditoria registra o sistema."""
        self.servico.criar(_dados())

        usuario = self.repositorio.inserir.call_args.args[1]
        self.assertEqual(usuario, SISTEMA)

    def test_cria_evento_valido(self) -> None:
        """Grava com os campos normalizados e avisa o calendário."""
        resultado = self.servico.criar(_dados(), USUARIO)

        self.assertEqual(
            resultado,
            [{"mensagem": MENSAGEM_EVENTO_CADASTRADO, "sucesso": True}],
        )
        gravado, usuario = self.repositorio.inserir.call_args.args
        self.assertEqual(usuario, USUARIO)
        self.assertEqual(gravado["status"], StatusEvento.APROVADO)
        self.assertFalse(gravado["migrado"])
        self.assertIsNotNone(gravado["codigo_uuid"])
        self.assertEqual(gravado["data_fim"], date(2026, 3, 10))
        self.assertEqual(gravado["letivo"], "2")
        self.assertIsNone(gravado["descricao"])
        self.assertIsNone(gravado["ue_id"])
        self.registrar.assert_called_once_with(None, Escopo(1, None))

    def test_monta_calendario_da_ue_do_evento(self) -> None:
        """O calendário é montado com a UE informada."""
        self.servico.criar(_dados(dre_id="100000", ue_id="900001"), USUARIO)

        self.montar.assert_called_once_with(1, "900001")
        self.registrar.assert_called_once_with(None, Escopo(1, "900001"))

    def test_envia_ao_motor_o_evento_com_os_dados_do_tipo(self) -> None:
        """O evento do motor leva tipo, letivo, datas e escopo."""
        self.servico.criar(_dados(dre_id="100000", ue_id="900001"), USUARIO)

        evento, calendario, confirmada = self.validar.call_args.args
        self.assertEqual(
            evento,
            EventoDominio(
                id=None,
                tipo_codigo=TipoEvento.ORGANIZACAO_ESCOLAR,
                tipo_letivo=2,
                tipo_local_ocorrencia=LocalOcorrencia.TODOS,
                letivo=2,
                inicio=date(2026, 3, 10),
                fim=date(2026, 3, 10),
                dre_codigo="100000",
                ue_codigo="900001",
            ),
        )
        self.assertIs(calendario, self.calendario)
        self.assertFalse(confirmada)

    def test_exige_aprovacao_grava_aguardando(self) -> None:
        """Quando o motor pede aprovação, o status é aguardando."""
        self.aprovacao.return_value = True

        self.servico.criar(_dados(), USUARIO)

        gravado = self.repositorio.inserir.call_args.args[0]
        self.assertEqual(gravado["status"], StatusEvento.AGUARDANDO_APROVACAO)

    def test_tipo_de_data_unica_ignora_data_final_informada(self) -> None:
        """No tipo de data única a data final é a inicial."""
        self.servico.criar(_dados(data_fim=date(2026, 3, 20)), USUARIO)

        gravado = self.repositorio.inserir.call_args.args[0]
        self.assertEqual(gravado["data_fim"], date(2026, 3, 10))

    def test_tipo_de_inicio_e_fim_mantem_a_data_final(self) -> None:
        """No tipo de início e fim a data final informada é gravada."""
        self.repositorio_tipo.obter_por_id.return_value = _tipo(
            tipo_data=TipoData.INICIO_FIM
        )

        self.servico.criar(_dados(data_fim=date(2026, 3, 20)), USUARIO)

        gravado = self.repositorio.inserir.call_args.args[0]
        self.assertEqual(gravado["data_fim"], date(2026, 3, 20))

    def test_letivo_informado_vale_para_tipo_nao_informativo(self) -> None:
        """O letivo do payload é gravado, como texto."""
        self.repositorio_tipo.obter_por_id.return_value = _tipo(letivo=3)

        self.servico.criar(_dados(letivo=1), USUARIO)

        self.assertEqual(
            self.repositorio.inserir.call_args.args[0]["letivo"], "1"
        )

    def test_letivo_do_tipo_quando_nao_informado(self) -> None:
        """Sem letivo no payload vale o do tipo."""
        self.repositorio_tipo.obter_por_id.return_value = _tipo(letivo=3)

        self.servico.criar(_dados(), USUARIO)

        self.assertEqual(
            self.repositorio.inserir.call_args.args[0]["letivo"], "3"
        )

    def test_tipo_informativo_grava_o_letivo_do_tipo(self) -> None:
        """O letivo informado é ignorado nos tipos informativos."""
        self.repositorio_tipo.obter_por_id.return_value = _tipo(letivo=4)

        self.servico.criar(_dados(letivo=1), USUARIO)

        self.assertEqual(
            self.repositorio.inserir.call_args.args[0]["letivo"], "4"
        )

    def test_regras_proprias_recusam_antes_do_motor(self) -> None:
        """Violação das regras próprias vira erro e nada é gravado."""
        with self.assertRaises(ErroDominio) as ctx:
            self.servico.criar(_dados(nome=""), USUARIO)

        self.assertEqual(ctx.exception.codigo, CodigoErroEvento.VALIDACAO)
        self.assertEqual(
            [d.codigo for d in ctx.exception.detalhes],
            [CodigoErroEvento.CAMPO_OBRIGATORIO],
        )
        self.montar.assert_not_called()
        self.repositorio.inserir.assert_not_called()

    def test_sem_tipo_informado_nao_busca_o_tipo(self) -> None:
        """Tipo ausente é erro de campo obrigatório, sem consultar o banco."""
        with self.assertRaises(ErroDominio) as ctx:
            self.servico.criar(_dados(tipo_evento_id=None), USUARIO)

        self.assertEqual(ctx.exception.codigo, CodigoErroEvento.VALIDACAO)
        self.repositorio_tipo.obter_por_id.assert_not_called()

    def test_tipo_inexistente(self) -> None:
        """Tipo que não existe levanta erro próprio."""
        self.repositorio_tipo.obter_por_id.side_effect = ObjectDoesNotExist

        with self.assertRaises(ErroDominio) as ctx:
            self.servico.criar(_dados(), USUARIO)

        self.assertEqual(
            ctx.exception.codigo, CodigoErroEvento.TIPO_EVENTO_NAO_ENCONTRADO
        )

    def test_violacao_do_motor_vira_validacao(self) -> None:
        """Violações do motor chegam como detalhes do erro."""
        violacao = Violacao(CodigoViolacao.FERIADO_SEM_LIBERACAO, "Feriado.")
        self.validar.return_value = [violacao]

        with self.assertRaises(ErroDominio) as ctx:
            self.servico.criar(_dados(), USUARIO)

        self.assertEqual(ctx.exception.codigo, CodigoErroEvento.VALIDACAO)
        self.assertEqual(ctx.exception.detalhes, [violacao])
        self.repositorio.inserir.assert_not_called()

    def test_liberacao_fora_do_periodo_pede_confirmacao(self) -> None:
        """Só a liberação fora do período pede confirmação da data."""
        self.validar.return_value = [
            Violacao(CodigoViolacao.LIBERACAO_FORA_DO_PERIODO, "Confirme.")
        ]

        with self.assertRaises(ErroDominio) as ctx:
            self.servico.criar(_dados(), USUARIO)

        self.assertEqual(
            ctx.exception.codigo, CodigoErroEvento.CONFIRMACAO_NECESSARIA
        )

    def test_liberacao_com_outra_violacao_e_validacao(self) -> None:
        """Com outra violação junto, o erro é de validação."""
        self.validar.return_value = [
            Violacao(CodigoViolacao.LIBERACAO_FORA_DO_PERIODO, "Confirme."),
            Violacao(CodigoViolacao.FORA_DO_BIMESTRE, "Fora."),
        ]

        with self.assertRaises(ErroDominio) as ctx:
            self.servico.criar(_dados(), USUARIO)

        self.assertEqual(ctx.exception.codigo, CodigoErroEvento.VALIDACAO)

    def test_data_confirmada_chega_ao_motor(self) -> None:
        """A confirmação do usuário é repassada ao motor."""
        self.servico.criar(_dados(data_confirmada=True), USUARIO)

        self.assertTrue(self.validar.call_args.args[2])

    def test_falha_ao_avisar_o_calendario_desfaz_a_gravacao(self) -> None:
        """O erro ao registrar a mudança propaga, dentro da transação."""
        self.registrar.side_effect = RuntimeError("falha")

        with self.assertRaises(RuntimeError):
            self.servico.criar(_dados(), USUARIO)


def _serie(**alteracoes: Any) -> dict[str, Any]:
    """Monta o pedido de repetição às terças-feiras."""
    pedido = {
        "data_inicio": date(2026, 3, 10),
        "data_fim": date(2026, 3, 24),
        "padrao": 1,
        "padrao_recorrencia_mensal": None,
        "dia_de_ocorrencia": None,
        "dias_da_semana": [2],
        "repete_a_cada": 1,
    }
    pedido.update(alteracoes)
    return pedido


class SerieTest(ServicoEventoTestCase):
    """Confere a repetição do evento no cadastro."""

    def _datas_gravadas(self) -> list[date]:
        """Datas de início dos eventos gravados, na ordem."""
        return [
            chamada.args[0]["data_inicio"]
            for chamada in self.repositorio.inserir.call_args_list
        ]

    def test_cria_as_ocorrencias_ligadas_ao_primeiro_evento(self) -> None:
        """Cada data da série vira um evento filho do original."""
        resultado = self.servico.criar(
            _dados(recorrencia_eventos=_serie()), USUARIO
        )

        self.assertEqual(
            resultado,
            [
                {"mensagem": MENSAGEM_EVENTO_CADASTRADO, "sucesso": True},
                {
                    "mensagem": "2 evento(s) recorrente(s) cadastrado(s).",
                    "sucesso": True,
                },
            ],
        )
        self.assertEqual(
            self._datas_gravadas(),
            [date(2026, 3, 10), date(2026, 3, 17), date(2026, 3, 24)],
        )
        pais = [
            chamada.args[0]["evento_pai_id"]
            for chamada in self.repositorio.inserir.call_args_list
        ]
        self.assertEqual(pais, [None, 7, 7])
        self.registrar.assert_called_once_with(None, Escopo(1, None))

    def test_data_recusada_e_pulada_e_informada(self) -> None:
        """Uma data inválida não impede as outras."""
        violacao = Violacao(CodigoViolacao.FERIADO_SEM_LIBERACAO, "Feriado.")
        self.validar.side_effect = [[], [violacao], []]

        resultado = self.servico.criar(
            _dados(recorrencia_eventos=_serie()), USUARIO
        )

        self.assertEqual(
            resultado[1:],
            [
                {
                    "mensagem": "1 evento(s) recorrente(s) cadastrado(s).",
                    "sucesso": True,
                },
                {"mensagem": "17/03/2026 - Feriado.", "sucesso": False},
            ],
        )
        self.assertEqual(
            self._datas_gravadas(), [date(2026, 3, 10), date(2026, 3, 24)]
        )

    def test_data_recusada_pelas_regras_do_evento(self) -> None:
        """A recusa sem violações do motor usa a mensagem do erro."""
        self.validar.side_effect = [
            [],
            [Violacao(CodigoViolacao.FERIADO_SEM_LIBERACAO, "Feriado.")] * 2,
            [],
        ]

        resultado = self.servico.criar(
            _dados(recorrencia_eventos=_serie()), USUARIO
        )

        self.assertEqual(resultado[2]["mensagem"], "17/03/2026 - Feriado.")

    def test_ocorrencia_nao_herda_a_confirmacao_da_data(self) -> None:
        """Cada data da série é validada sem a confirmação do original."""
        self.servico.criar(
            _dados(data_confirmada=True, recorrencia_eventos=_serie()),
            USUARIO,
        )

        confirmacoes = [
            chamada.args[2] for chamada in self.validar.call_args_list
        ]
        self.assertEqual(confirmacoes, [True, False, False])

    def test_sem_data_final_vai_ate_o_fim_do_ultimo_bimestre(self) -> None:
        """Sem término informado, usa o último dia do último bimestre."""
        self.servico.criar(
            _dados(recorrencia_eventos=_serie(data_fim=None)), USUARIO
        )

        datas = self._datas_gravadas()
        self.assertEqual(datas[-1], date(2026, 4, 28))
        self.assertEqual(len(datas), 8)

    def test_sem_bimestres_e_sem_data_final_e_recusado(self) -> None:
        """Sem período escolar não há como limitar a série."""
        self.montar.return_value = replace(self.calendario, bimestres=())

        with self.assertRaises(ErroDominio) as ctx:
            self.servico.criar(
                _dados(recorrencia_eventos=_serie(data_fim=None)), USUARIO
            )

        self.assertEqual(
            ctx.exception.codigo, CodigoErroEvento.RECORRENCIA_INVALIDA
        )
        self.repositorio.inserir.assert_not_called()

    def test_evento_com_periodo_nao_se_repete(self) -> None:
        """Só evento de data única pode se repetir."""
        self.repositorio_tipo.obter_por_id.return_value = _tipo(
            tipo_data=TipoData.INICIO_FIM
        )

        with self.assertRaises(ErroDominio) as ctx:
            self.servico.criar(
                _dados(
                    data_fim=date(2026, 3, 12),
                    recorrencia_eventos=_serie(),
                ),
                USUARIO,
            )

        self.assertEqual(
            ctx.exception.codigo, CodigoErroEvento.RECORRENCIA_INVALIDA
        )
        self.repositorio.inserir.assert_not_called()

    def test_regra_invalida_desfaz_o_cadastro(self) -> None:
        """Uma repetição mal formada recusa o pedido todo."""
        with self.assertRaises(ErroDominio) as ctx:
            self.servico.criar(
                _dados(recorrencia_eventos=_serie(dias_da_semana=[])),
                USUARIO,
            )

        self.assertEqual(
            ctx.exception.codigo, CodigoErroEvento.RECORRENCIA_INVALIDA
        )
        self.repositorio.inserir.assert_not_called()

    def test_repeticao_mensal_no_dia(self) -> None:
        """O padrão mensal chega à regra com o dia pedido."""
        pedido = _serie(
            data_fim=date(2026, 4, 30),
            padrao=2,
            padrao_recorrencia_mensal=0,
            dia_de_ocorrencia=15,
            dias_da_semana=[],
        )

        self.servico.criar(_dados(recorrencia_eventos=pedido), USUARIO)

        self.assertEqual(
            self._datas_gravadas(),
            [date(2026, 3, 10), date(2026, 3, 15), date(2026, 4, 15)],
        )

    def test_so_o_original_quando_nenhuma_data_sobra(self) -> None:
        """Série só com a data do original não cria novos eventos."""
        pedido = _serie(data_fim=date(2026, 3, 10))

        resultado = self.servico.criar(
            _dados(recorrencia_eventos=pedido), USUARIO
        )

        self.assertEqual(
            resultado[1]["mensagem"],
            "0 evento(s) recorrente(s) cadastrado(s).",
        )
        self.assertEqual(self.repositorio.inserir.call_count, 1)


class CopiaTest(ServicoEventoTestCase):
    """Confere a cópia do evento para outros calendários."""

    def _destinos(self) -> list[dict[str, Any]]:
        """Dois calendários de destino."""
        return [
            {"tipo_calendario_id": 2, "nome_calendario": "Calendario Dois"},
            {"tipo_calendario_id": 3, "nome_calendario": "Calendario Tres"},
        ]

    def test_copia_para_cada_destino(self) -> None:
        """Grava uma cópia em cada calendário e avisa cada escopo."""
        resultado = self.servico.criar(
            _dados(tipos_calendario_para_copiar=self._destinos()), USUARIO
        )

        self.assertEqual(
            resultado[1:],
            [
                {
                    "mensagem": "Evento copiado para o calendário "
                    "'Calendario Dois'.",
                    "sucesso": True,
                },
                {
                    "mensagem": "Evento copiado para o calendário "
                    "'Calendario Tres'.",
                    "sucesso": True,
                },
            ],
        )
        calendarios = [
            chamada.args[0]["tipo_calendario_id"]
            for chamada in self.repositorio.inserir.call_args_list
        ]
        self.assertEqual(calendarios, [1, 2, 3])
        self.assertEqual(
            self.registrar.call_args_list,
            [
                call(None, Escopo(1, None)),
                call(None, Escopo(2, None)),
                call(None, Escopo(3, None)),
            ],
        )

    def test_destino_recusado_nao_impede_os_outros(self) -> None:
        """A recusa de um calendário é informada e os demais seguem."""
        violacao = Violacao(
            CodigoViolacao.FORA_DO_BIMESTRE, "Fora do bimestre."
        )
        self.validar.side_effect = [[], [violacao], []]

        resultado = self.servico.criar(
            _dados(tipos_calendario_para_copiar=self._destinos()), USUARIO
        )

        self.assertEqual(
            resultado[1],
            {
                "mensagem": "Erro ao copiar para o calendário "
                "'Calendario Dois'. Fora do bimestre.",
                "sucesso": False,
            },
        )
        self.assertTrue(resultado[2]["sucesso"])
        self.assertEqual(self.repositorio.inserir.call_count, 2)

    def test_copia_nao_herda_a_confirmacao_da_data(self) -> None:
        """Cada destino é validado sem a confirmação do original."""
        self.servico.criar(
            _dados(
                data_confirmada=True,
                tipos_calendario_para_copiar=self._destinos()[:1],
            ),
            USUARIO,
        )

        confirmacoes = [
            chamada.args[2] for chamada in self.validar.call_args_list
        ]
        self.assertEqual(confirmacoes, [True, False])

    def test_falha_no_original_nao_copia(self) -> None:
        """Se o original é recusado, nenhuma cópia é feita."""
        with self.assertRaises(ErroDominio):
            self.servico.criar(
                _dados(nome="", tipos_calendario_para_copiar=self._destinos()),
                USUARIO,
            )

        self.repositorio.inserir.assert_not_called()


class AlterarTest(ServicoEventoTestCase):
    """Confere a alteração de eventos."""

    def setUp(self) -> None:
        """Faz o repositório devolver um evento da UE."""
        super().setUp()
        self.repositorio.obter_por_id.return_value = {
            "id": 7,
            "tipo_calendario_id": 1,
            "ue_id": "900001",
        }

    def test_sem_usuario_grava_o_sistema(self) -> None:
        """Sem usuário informado, a auditoria registra o sistema."""
        self.servico.alterar(7, _dados())

        usuario = self.repositorio.atualizar.call_args.args[2]
        self.assertEqual(usuario, SISTEMA)

    def test_altera_e_avisa_os_dois_escopos(self) -> None:
        """Grava as mudanças e informa o calendário de antes e o de depois."""
        resultado = self.servico.alterar(
            7, _dados(dre_id="100000", ue_id="900002"), USUARIO
        )

        self.assertEqual(
            resultado,
            [{"mensagem": MENSAGEM_EVENTO_ALTERADO, "sucesso": True}],
        )
        identificador, gravado, usuario = (
            self.repositorio.atualizar.call_args.args
        )
        self.assertEqual(identificador, 7)
        self.assertEqual(gravado["ue_id"], "900002")
        self.assertEqual(gravado["status"], StatusEvento.APROVADO)
        self.assertEqual(usuario, USUARIO)
        self.registrar.assert_called_once_with(
            Escopo(1, "900001"), Escopo(1, "900002")
        )

    def test_evento_em_aprovacao_nao_pode_ser_alterado(self) -> None:
        """Evento aguardando aprovação é recusado e nada é gravado."""
        self.repositorio.obter_por_id.return_value = {
            "id": 7,
            "tipo_calendario_id": 1,
            "ue_id": None,
            "status": StatusEvento.AGUARDANDO_APROVACAO,
        }

        with self.assertRaises(ErroDominio) as ctx:
            self.servico.alterar(7, _dados(), USUARIO)

        self.assertEqual(
            ctx.exception.codigo, CodigoErroEvento.EVENTO_NAO_PODE_SER_ALTERADO
        )
        self.repositorio.atualizar.assert_not_called()

    def test_evento_de_tipo_somente_leitura_nao_pode_ser_alterado(
        self,
    ) -> None:
        """Tipo somente leitura impede a alteração do evento."""
        self.repositorio.obter_por_id.return_value = {
            "id": 7,
            "tipo_evento_id": 20,
            "tipo_calendario_id": 1,
            "ue_id": None,
            "status": StatusEvento.APROVADO,
        }
        self.repositorio_tipo.obter_por_id.return_value = _tipo(
            somente_leitura=True
        )

        with self.assertRaises(ErroDominio) as ctx:
            self.servico.alterar(7, _dados(), USUARIO)

        self.assertEqual(
            ctx.exception.codigo, CodigoErroEvento.EVENTO_NAO_PODE_SER_ALTERADO
        )
        self.repositorio.atualizar.assert_not_called()

    def test_altera_evento_aprovado_de_tipo_comum(self) -> None:
        """Evento aprovado, de tipo editável, é alterado."""
        self.repositorio.obter_por_id.return_value = {
            "id": 7,
            "tipo_evento_id": 20,
            "tipo_calendario_id": 1,
            "ue_id": None,
            "status": StatusEvento.APROVADO,
        }
        self.repositorio_tipo.obter_por_id.return_value = _tipo(
            somente_leitura=False
        )

        self.servico.alterar(7, _dados(), USUARIO)

        self.repositorio.atualizar.assert_called_once()

    def test_evento_inexistente(self) -> None:
        """Evento que não existe levanta erro e nada é gravado."""
        self.repositorio.obter_por_id.side_effect = ObjectDoesNotExist

        with self.assertRaises(ErroDominio) as ctx:
            self.servico.alterar(7, _dados(), USUARIO)

        self.assertEqual(
            ctx.exception.codigo, CodigoErroEvento.EVENTO_NAO_ENCONTRADO
        )
        self.repositorio.atualizar.assert_not_called()

    def test_o_proprio_evento_sai_do_calendario_validado(self) -> None:
        """O evento alterado não é validado contra ele mesmo."""
        proprio = _evento_do_motor(7)
        outro = _evento_do_motor(8)
        self.montar.return_value = _calendario(proprio, outro)

        self.servico.alterar(7, _dados(), USUARIO)

        evento, calendario, _ = self.validar.call_args.args
        self.assertEqual(evento.id, 7)
        self.assertEqual(calendario.eventos, (outro,))

    def test_violacao_do_motor_nao_grava(self) -> None:
        """Se o motor recusa, o evento não é alterado."""
        self.validar.return_value = [
            Violacao(CodigoViolacao.DATA_TRAVADA_PELA_SME, "Travada.")
        ]

        with self.assertRaises(ErroDominio):
            self.servico.alterar(7, _dados(), USUARIO)

        self.repositorio.atualizar.assert_not_called()
        self.registrar.assert_not_called()


class AlterarSerieTest(ServicoEventoTestCase):
    """Confere a alteração da série de um evento."""

    def setUp(self) -> None:
        """Faz o repositório devolver uma filha de série com duas seguintes."""
        super().setUp()
        self.repositorio.obter_por_id.return_value = {
            "id": 7,
            "evento_pai_id": 5,
            "tipo_calendario_id": 1,
            "ue_id": None,
        }
        self.repositorio.listar_ids_da_serie.return_value = [8, 9]

    def test_repassa_a_alteracao_as_seguintes(self) -> None:
        """Os eventos seguintes recebem os campos comuns, sem as datas."""
        resultado = self.servico.alterar(
            7,
            _dados(nome="Novo nome", alterar_a_recorrencia_completa=True),
            USUARIO,
        )

        self.assertEqual(
            resultado,
            [
                {"mensagem": MENSAGEM_EVENTO_ALTERADO, "sucesso": True},
                {
                    "mensagem": "2 evento(s) da série alterado(s).",
                    "sucesso": True,
                },
            ],
        )
        self.repositorio.listar_ids_da_serie.assert_called_once_with(
            5, 7, date(2026, 3, 10)
        )
        chamadas = self.repositorio.atualizar.call_args_list
        self.assertEqual([c.args[0] for c in chamadas], [7, 8, 9])
        repassado = chamadas[1].args[1]
        self.assertEqual(repassado["nome"], "Novo nome")
        self.assertNotIn("data_inicio", repassado)
        self.assertNotIn("status", repassado)
        self.assertEqual(chamadas[2].args[2], USUARIO)

    def test_sem_o_pedido_so_o_evento_e_alterado(self) -> None:
        """Sem confirmar a série, as seguintes ficam como estão."""
        self.servico.alterar(7, _dados(), USUARIO)

        self.repositorio.listar_ids_da_serie.assert_not_called()
        self.assertEqual(self.repositorio.atualizar.call_count, 1)

    def test_evento_fora_de_serie_nao_repassa(self) -> None:
        """Evento sem pai não tem série a alterar."""
        self.repositorio.obter_por_id.return_value = {
            "id": 7,
            "evento_pai_id": None,
            "tipo_calendario_id": 1,
            "ue_id": None,
        }

        resultado = self.servico.alterar(
            7, _dados(alterar_a_recorrencia_completa=True), USUARIO
        )

        self.assertEqual(len(resultado), 1)
        self.repositorio.listar_ids_da_serie.assert_not_called()


class ExcluirTest(ServicoEventoTestCase):
    """Confere a exclusão de eventos."""

    def test_sem_usuario_exclui_como_sistema(self) -> None:
        """Sem usuário informado, a auditoria registra o sistema."""
        self.repositorio.listar_por_ids.return_value = [
            {"id": 1, "tipo_calendario_id": 1, "ue_id": None}
        ]
        self.repositorio.excluir.return_value = 1

        self.servico.excluir([1])

        self.repositorio.excluir.assert_called_once_with([1], SISTEMA)

    def test_exclui_e_avisa_cada_calendario_uma_vez(self) -> None:
        """Avisa um calendário afetado por vez, mesmo com vários eventos."""
        self.repositorio.listar_por_ids.return_value = [
            {"id": 1, "tipo_calendario_id": 1, "ue_id": None},
            {"id": 2, "tipo_calendario_id": 1, "ue_id": "900001"},
            {"id": 3, "tipo_calendario_id": 1, "ue_id": "900001"},
        ]
        self.repositorio.excluir.return_value = 3

        quantidade = self.servico.excluir([1, 2, 3, 99], USUARIO)

        self.assertEqual(quantidade, 3)
        self.repositorio.excluir.assert_called_once_with([1, 2, 3], USUARIO)
        self.assertEqual(
            self.registrar.call_args_list,
            [
                call(Escopo(1, None), None),
                call(Escopo(1, "900001"), None),
            ],
        )

    def test_nenhum_evento_encontrado(self) -> None:
        """Sem nenhum evento ativo, levanta erro e nada é excluído."""
        self.repositorio.listar_por_ids.return_value = []

        with self.assertRaises(ErroDominio) as ctx:
            self.servico.excluir([99], USUARIO)

        self.assertEqual(
            ctx.exception.codigo, CodigoErroEvento.EVENTO_NAO_ENCONTRADO
        )
        self.repositorio.excluir.assert_not_called()


def _evento_do_motor(identificador: int) -> EventoDominio:
    """Monta um evento do motor, não letivo e da SME."""
    return EventoDominio(
        id=identificador,
        tipo_codigo=TipoEvento.ORGANIZACAO_ESCOLAR,
        tipo_letivo=2,
        tipo_local_ocorrencia=LocalOcorrencia.TODOS,
        letivo=2,
        inicio=date(2026, 3, 1),
        fim=date(2026, 3, 1),
        dre_codigo=None,
        ue_codigo=None,
    )


class ComMotorRealTest(TestCase):
    """Confere o fluxo com as validações reais do motor."""

    def setUp(self) -> None:
        """Prepara o serviço com repositórios falsos e calendário simples."""
        self.repositorio = MagicMock()
        self.repositorio_tipo = MagicMock()
        self.repositorio_tipo.obter_por_id.return_value = _tipo()
        self.servico = ServicoEvento(self.repositorio, self.repositorio_tipo)

    def _executar(self, dados: dict[str, Any]) -> list[dict[str, object]]:
        """Cadastra o evento com o calendário simples, sem aviso real."""
        with (
            patch(f"{MOTOR}.montar_calendario", return_value=_calendario()),
            patch(f"{MOTOR}.registrar_mudanca_no_calendario"),
        ):
            return self.servico.criar(dados, USUARIO)

    def test_evento_dentro_do_bimestre_e_aceito(self) -> None:
        """Evento não letivo no bimestre passa e fica aprovado."""
        self._executar(_dados())

        gravado = self.repositorio.inserir.call_args.args[0]
        self.assertEqual(gravado["status"], StatusEvento.APROVADO)

    def test_evento_letivo_fora_do_bimestre_e_recusado(self) -> None:
        """Evento letivo fora do bimestre é recusado pelo motor."""
        self.repositorio_tipo.obter_por_id.return_value = _tipo(letivo=1)

        with self.assertRaises(ErroDominio) as ctx:
            self._executar(_dados(data_inicio=date(2026, 8, 3)))

        self.assertEqual(ctx.exception.codigo, CodigoErroEvento.VALIDACAO)
        self.assertIn(
            CodigoViolacao.FORA_DO_BIMESTRE,
            [d.codigo for d in ctx.exception.detalhes],
        )
