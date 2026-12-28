"""Testes dos services do app eventos."""

from collections.abc import Callable, Iterable, Mapping
from dataclasses import replace
from datetime import date, datetime
from functools import partial
from typing import Any, cast
from unittest.mock import MagicMock, call, create_autospec, patch
from uuid import UUID, uuid4

from django.core.exceptions import ObjectDoesNotExist
from django.test import SimpleTestCase, TestCase

from apps.abrangencia.conferencia import ConferenciaAbrangencia
from apps.abrangencia.constants import (
    MENSAGEM_FORA_DA_ABRANGENCIA,
    TipoNivelAcesso,
)
from apps.abrangencia.dominio.abrangencia_vigente import (
    ABRANGENCIA_SME,
    AbrangenciaVigente,
)
from apps.abrangencia.services import ServicoAbrangencia
from apps.core.auditoria import SISTEMA, UsuarioAuditoria
from apps.core.constants import (
    PAGINA_PADRAO_PAGINACAO,
    PERFIL_ADMIN_UE,
    PERFIL_COORDENADOR_POLO_FORMACAO,
    PERFIL_DIRETOR,
    PERFIL_PAAI,
    QUANTIDADE_REGISTROS_MAXIMO,
    QUANTIDADE_REGISTROS_PADRAO,
    CodigoTipoEvento,
    LocalOcorrencia,
    StatusEvento,
    TipoData,
)
from apps.core.excecoes import ErroDominio
from apps.core.tests.usuarios import PERFIL_TESTE
from apps.eventos.abrangencia import AbrangenciaEventos
from apps.eventos.constants import (
    MENSAGEM_EVENTO_ALTERADO,
    MENSAGEM_EVENTO_CADASTRADO,
    MENSAGEM_NIVEL_DRE_EXIGE_UE,
)
from apps.eventos.erros import (
    CODIGO_TIPO_EVENTO_CAMPO_OBRIGATORIO,
    CODIGO_TIPO_EVENTO_CODIGO_UUID_INVALIDO,
    CODIGO_TIPO_EVENTO_DESCRICAO_DUPLICADA,
    CODIGO_TIPO_EVENTO_EXCLUSAO_BLOQUEADA_POR_EVENTOS,
    CODIGO_TIPO_EVENTO_LETIVO_INVALIDO,
    CODIGO_TIPO_EVENTO_LOCAL_OCORRENCIA_INVALIDO,
    CODIGO_TIPO_EVENTO_NAO_ENCONTRADO,
    CODIGO_TIPO_EVENTO_PAGINA_INVALIDA,
    CODIGO_TIPO_EVENTO_TAMANHO_PAGINA_INVALIDA,
    CODIGO_TIPO_EVENTO_TIPO_DATA_INVALIDO,
    CodigoErroEvento,
)
from apps.eventos.exceptions import TipoEventoError
from apps.eventos.repository import (
    FiltroEventosDoPeriodo,
    RepositorioEvento,
    RepositorioTipoEvento,
)
from apps.eventos.services import ServicoEvento, ServicoTipoEvento
from apps.eventos.validators import ValidadorTipoEvento, ViolacaoCampo
from apps.institucional.services import ServicoInstitucional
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
CODIGO_EVENTO = UUID("00000000-0000-0000-0000-000000000005")
USUARIO = UsuarioAuditoria(nome="Fulano de Tal", rf="0000001")


def servico_abrangencia_falso(
    nivel: TipoNivelAcesso = TipoNivelAcesso.SME,
    dres: Iterable[str] = (),
    ues: Iterable[tuple[str, str]] = (),
    modalidades: Iterable[object] = (None,),
) -> MagicMock:
    """Cria um serviço de abrangência com os vínculos informados.

    Args:
        nivel: Nível de acesso do perfil.
        dres: DREs do usuário, além das DREs das UEs.
        ues: Pares (DRE, UE) do usuário.
        modalidades: Modalidades de calendário do perfil; o padrão é a dos
            calendários de teste, sem modalidade.

    Returns:
        Substituto do ``ServicoAbrangencia``.
    """
    pares = list(ues)
    servico = MagicMock(spec=ServicoAbrangencia)
    servico.obter_vigente.return_value = AbrangenciaVigente(
        nivel, frozenset(dres), frozenset(pares)
    )
    servico.listar_dres.return_value = [
        {"codigo": codigo} for codigo in {*dres, *(dre for dre, _ in pares)}
    ]
    servico.listar_ues.side_effect = lambda login, perfil, dre, *a, **kw: [
        {"codigo": ue} for dre_da_ue, ue in pares if dre_da_ue == dre
    ]
    servico.listar_modalidades_de_calendario.return_value = [
        {"id": modalidade} for modalidade in modalidades
    ]
    return servico


def _abrangencia_de_eventos(
    nivel: TipoNivelAcesso = TipoNivelAcesso.SME,
    dres: Iterable[str] = (),
    ues: Iterable[tuple[str, str]] = (),
    perfil: UUID = PERFIL_TESTE,
) -> AbrangenciaEventos:
    """Cria as regras de eventos sobre um serviço de abrangência falso."""
    conferencia = ConferenciaAbrangencia(
        "usuario",
        perfil,
        MENSAGEM_FORA_DA_ABRANGENCIA,
        servico_abrangencia_falso(nivel, dres, ues),
    )
    return AbrangenciaEventos(conferencia, perfil)


def _tipo(**alteracoes: Any) -> dict[str, Any]:
    """Monta um tipo de evento comum, não letivo e de data única."""
    tipo = {
        "id": 20,
        "codigo": CodigoTipoEvento.ORGANIZACAO_ESCOLAR,
        "tipo_data": TipoData.UNICO,
        "local_ocorrencia": LocalOcorrencia.TODOS,
        "letivo": 2,
    }
    tipo.update(alteracoes)
    return tipo


def _dados_evento(**alteracoes: Any) -> dict[str, Any]:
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
        self.servico_institucional = MagicMock(spec=ServicoInstitucional)
        self.servico_institucional.consultar_dres.return_value = {}
        self.servico_institucional.consultar_ues.return_value = {}
        self.repositorio_tipo.obter_por_id.return_value = _tipo()
        self.repositorio.inserir.return_value = {"id": 7}
        self.repositorio.originado_por_fechamento.return_value = False
        self.repositorio.obter_calendario.return_value = {
            "id": 1,
            "ano_letivo": 2026,
            "modalidade_id": None,
        }
        self.servico = ServicoEvento(
            self.repositorio,
            self.repositorio_tipo,
            self.servico_institucional,
            _abrangencia_de_eventos(),
        )
        self.calendario = _calendario()
        self.montar = self._substituir("montar_calendario")
        self.montar.return_value = self.calendario
        self.validar = self._substituir("validar_evento")
        self.validar.return_value = []
        self.aprovacao = self._substituir("exige_aprovacao")
        self.aprovacao.return_value = False
        self.registrar = self._substituir("registrar_mudanca_no_calendario")
        self.repositorio.feriado_eh_fixo.return_value = False
        self.repositorio.obter_por_id.return_value = {
            "tipo_calendario_id": 1,
            "tipo_evento_id": 20,
            "feriado_id": None,
            "status": StatusEvento.APROVADO,
        }

    def _substituir(self, nome: str) -> MagicMock:
        """Substitui um nome importado no serviço até o fim do teste."""
        patcher = patch(f"{MOTOR}.{nome}")
        self.addCleanup(patcher.stop)
        return patcher.start()


class ListarObterTest(ServicoEventoTestCase):
    """Confere a lista e o detalhe."""

    def test_listar_repassa_filtro_e_paginacao(self) -> None:
        """Separa a paginação do filtro e conta a página a partir de 1."""
        self.repositorio.listar_filtrado.return_value = {
            "itens": [],
            "pagina_atual": 1,
        }

        resposta = self.servico.listar(
            {"tipo_calendario_id": 1, "pagina_atual": 2, "tamanho_pagina": 30}
        )

        self.assertEqual(resposta, {"itens": [], "pagina_atual": 2})
        self.repositorio.listar_filtrado.assert_called_once_with(
            {"tipo_calendario_id": 1, "inclui_eventos_da_dre": True}, 1, 30
        )
        self.servico_institucional.consultar_dres.assert_not_called()
        self.servico_institucional.consultar_ues.assert_not_called()

    def test_listar_adiciona_nomes_institucionais_em_lote(self) -> None:
        """Consulta códigos únicos e prioriza o nome da UE sobre a DRE."""
        self.repositorio.listar_filtrado.return_value = {
            "itens": [
                {"nome": "UE", "dre_id": "108100", "ue_id": "019251"},
                {"nome": "DRE", "dre_id": "108100", "ue_id": None},
                {"nome": "Rede", "dre_id": None, "ue_id": None},
            ],
            "pagina_atual": 0,
        }
        self.servico_institucional.consultar_dres.return_value = {
            "108100": {
                "codigo": "108100",
                "nome": "DRE TESTE",
                "sigla": "DRE - BT",
            }
        }
        self.servico_institucional.consultar_ues.return_value = {
            "019251": {
                "codigo": "019251",
                "nome": "EMEF EXEMPLO",
                "dre_codigo": "108100",
                "dre_nome": "DRE TESTE",
                "dre_sigla": "DRE - BT",
            }
        }

        resposta = self.servico.listar({"tipo_calendario_id": 1})

        self.assertEqual(
            [item["descricao_dre_ue"] for item in resposta["itens"]],
            ["EMEF EXEMPLO", "DRE TESTE", None],
        )
        self.servico_institucional.consultar_dres.assert_called_once_with(
            ["108100"]
        )
        self.servico_institucional.consultar_ues.assert_called_once_with(
            ["019251"]
        )

    def test_listar_usa_dre_quando_ue_nao_e_encontrada(self) -> None:
        """Mantém o nome da DRE como alternativa para UE desconhecida."""
        self.repositorio.listar_filtrado.return_value = {
            "itens": [{"nome": "UE", "dre_id": "108100", "ue_id": "999999"}],
            "pagina_atual": 0,
        }
        self.servico_institucional.consultar_dres.return_value = {
            "108100": {
                "codigo": "108100",
                "nome": "DRE TESTE",
                "sigla": "DRE - BT",
            }
        }

        resposta = self.servico.listar({"tipo_calendario_id": 1})

        self.assertEqual(resposta["itens"][0]["descricao_dre_ue"], "DRE TESTE")

    def test_listar_usa_padroes_e_limita_o_tamanho(self) -> None:
        """Sem paginação vale o padrão; o tamanho nunca passa do máximo."""
        self.servico.listar({"tipo_calendario_id": 1})
        self.servico.listar(
            {"tipo_calendario_id": 1, "tamanho_pagina": 10_000}
        )

        self.assertEqual(
            self.repositorio.listar_filtrado.call_args_list,
            [
                call(
                    {"tipo_calendario_id": 1, "inclui_eventos_da_dre": True},
                    0,
                    QUANTIDADE_REGISTROS_PADRAO,
                ),
                call(
                    {"tipo_calendario_id": 1, "inclui_eventos_da_dre": True},
                    0,
                    QUANTIDADE_REGISTROS_MAXIMO,
                ),
            ],
        )

    def test_obter_devolve_o_detalhe_com_os_campos_de_apoio(self) -> None:
        """Soma ao que o repositório traz o letivo numérico e as permissões."""
        self.repositorio.obter_detalhe.return_value = {
            "id": 5,
            "tipo_calendario_id": 1,
            "letivo": "2",
            "status": StatusEvento.APROVADO,
            "tipo_evento_id": 20,
        }

        detalhe = self.servico.obter(CODIGO_EVENTO)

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
                    "tipo_calendario_id": 1,
                    "letivo": letivo,
                }

                self.assertIsNone(self.servico.obter(CODIGO_EVENTO)["letivo"])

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
                    "tipo_calendario_id": 1,
                    "letivo": "1",
                    "status": status,
                    "tipo_evento_id": 20,
                }
                self.repositorio_tipo.obter_por_id.return_value = _tipo(
                    somente_leitura=somente_leitura
                )

                self.assertIs(
                    self.servico.obter(CODIGO_EVENTO)["pode_alterar"], False
                )

    def test_obter_inexistente(self) -> None:
        """Evento que não existe vira erro de domínio."""
        self.repositorio.obter_detalhe.side_effect = ObjectDoesNotExist

        with self.assertRaises(ErroDominio) as ctx:
            self.servico.obter(CODIGO_EVENTO)

        self.assertEqual(
            ctx.exception.codigo, CodigoErroEvento.EVENTO_NAO_ENCONTRADO
        )


class CriarTest(ServicoEventoTestCase):
    """Confere o cadastro de eventos."""

    def test_sem_usuario_grava_o_sistema(self) -> None:
        """Sem usuário informado, a auditoria registra o sistema."""
        self.servico.criar(_dados_evento())

        usuario = self.repositorio.inserir.call_args.args[1]
        self.assertEqual(usuario, SISTEMA)

    def test_cria_evento_valido(self) -> None:
        """Grava com os campos normalizados e avisa o calendário."""
        resultado = self.servico.criar(_dados_evento(), USUARIO)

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

    def test_calendario_inexistente_recusa_o_evento(self) -> None:
        """Sem o tipo de calendário, o evento não é gravado."""
        self.montar.side_effect = ErroDominio(
            "CALENDARIO_NAO_ENCONTRADO", "Calendário não encontrado."
        )

        with self.assertRaises(ErroDominio) as ctx:
            self.servico.criar(_dados_evento(), USUARIO)

        self.assertEqual(ctx.exception.codigo, "CALENDARIO_NAO_ENCONTRADO")
        self.repositorio.inserir.assert_not_called()

    def test_monta_calendario_da_ue_do_evento(self) -> None:
        """O calendário é montado com a UE informada."""
        self.servico.criar(
            _dados_evento(dre_id="100000", ue_id="900001"), USUARIO
        )

        self.montar.assert_called_once_with(1, "900001")

    def test_envia_ao_motor_o_evento_com_os_dados_do_tipo(self) -> None:
        """O evento do motor leva tipo, letivo, datas e escopo."""
        self.servico.criar(
            _dados_evento(dre_id="100000", ue_id="900001"), USUARIO
        )

        evento, calendario, confirmada = self.validar.call_args.args
        self.assertEqual(
            evento,
            EventoDominio(
                id=None,
                tipo_codigo=CodigoTipoEvento.ORGANIZACAO_ESCOLAR,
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

        self.servico.criar(_dados_evento(), USUARIO)

        gravado = self.repositorio.inserir.call_args.args[0]
        self.assertEqual(gravado["status"], StatusEvento.AGUARDANDO_APROVACAO)

    def test_tipo_de_data_unica_ignora_data_final_informada(self) -> None:
        """No tipo de data única a data final é a inicial."""
        self.servico.criar(_dados_evento(data_fim=date(2026, 3, 20)), USUARIO)

        gravado = self.repositorio.inserir.call_args.args[0]
        self.assertEqual(gravado["data_fim"], date(2026, 3, 10))

    def test_tipo_de_inicio_e_fim_mantem_a_data_final(self) -> None:
        """No tipo de início e fim a data final informada é gravada."""
        self.repositorio_tipo.obter_por_id.return_value = _tipo(
            tipo_data=TipoData.INICIO_FIM
        )

        self.servico.criar(_dados_evento(data_fim=date(2026, 3, 20)), USUARIO)

        gravado = self.repositorio.inserir.call_args.args[0]
        self.assertEqual(gravado["data_fim"], date(2026, 3, 20))

    def test_letivo_informado_vale_para_tipo_nao_informativo(self) -> None:
        """O letivo do payload é gravado, como texto."""
        self.repositorio_tipo.obter_por_id.return_value = _tipo(letivo=3)

        self.servico.criar(_dados_evento(letivo=1), USUARIO)

        self.assertEqual(
            self.repositorio.inserir.call_args.args[0]["letivo"], "1"
        )

    def test_letivo_do_tipo_quando_nao_informado(self) -> None:
        """Sem letivo no payload vale o do tipo."""
        self.repositorio_tipo.obter_por_id.return_value = _tipo(letivo=3)

        self.servico.criar(_dados_evento(), USUARIO)

        self.assertEqual(
            self.repositorio.inserir.call_args.args[0]["letivo"], "3"
        )

    def test_tipo_informativo_grava_o_letivo_do_tipo(self) -> None:
        """O letivo informado é ignorado nos tipos informativos."""
        self.repositorio_tipo.obter_por_id.return_value = _tipo(letivo=4)

        self.servico.criar(_dados_evento(letivo=1), USUARIO)

        self.assertEqual(
            self.repositorio.inserir.call_args.args[0]["letivo"], "4"
        )

    def test_regras_proprias_recusam_antes_do_motor(self) -> None:
        """Violação das regras próprias vira erro e nada é gravado."""
        with self.assertRaises(ErroDominio) as ctx:
            self.servico.criar(_dados_evento(nome=""), USUARIO)

        self.assertEqual(ctx.exception.codigo, CodigoErroEvento.VALIDACAO)
        self.assertEqual(
            [
                detalhe.codigo
                for detalhe in cast(
                    list[ViolacaoCampo], ctx.exception.detalhes
                )
            ],
            [CodigoErroEvento.CAMPO_OBRIGATORIO],
        )
        self.montar.assert_not_called()
        self.repositorio.inserir.assert_not_called()

    def test_sem_tipo_informado_nao_busca_o_tipo(self) -> None:
        """Tipo ausente é erro de campo obrigatório, sem consultar o banco."""
        with self.assertRaises(ErroDominio) as ctx:
            self.servico.criar(_dados_evento(tipo_evento_id=None), USUARIO)

        self.assertEqual(ctx.exception.codigo, CodigoErroEvento.VALIDACAO)
        self.repositorio_tipo.obter_por_id.assert_not_called()

    def test_tipo_inexistente(self) -> None:
        """Tipo que não existe levanta erro próprio."""
        self.repositorio_tipo.obter_por_id.side_effect = ObjectDoesNotExist

        with self.assertRaises(ErroDominio) as ctx:
            self.servico.criar(_dados_evento(), USUARIO)

        self.assertEqual(
            ctx.exception.codigo, CodigoErroEvento.TIPO_EVENTO_NAO_ENCONTRADO
        )
        self.assertEqual(
            ctx.exception.mensagem, "O tipo de evento informado não existe."
        )

    def test_violacao_do_motor_vira_validacao(self) -> None:
        """Violações do motor chegam como detalhes do erro."""
        violacao = Violacao(CodigoViolacao.FERIADO_SEM_LIBERACAO, "Feriado.")
        self.validar.return_value = [violacao]

        with self.assertRaises(ErroDominio) as ctx:
            self.servico.criar(_dados_evento(), USUARIO)

        self.assertEqual(ctx.exception.codigo, CodigoErroEvento.VALIDACAO)
        self.assertEqual(ctx.exception.detalhes, [violacao])
        self.repositorio.inserir.assert_not_called()

    def test_liberacao_fora_do_periodo_pede_confirmacao(self) -> None:
        """Só a liberação fora do período pede confirmação da data."""
        self.validar.return_value = [
            Violacao(CodigoViolacao.LIBERACAO_FORA_DO_PERIODO, "Confirme.")
        ]

        with self.assertRaises(ErroDominio) as ctx:
            self.servico.criar(_dados_evento(), USUARIO)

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
            self.servico.criar(_dados_evento(), USUARIO)

        self.assertEqual(ctx.exception.codigo, CodigoErroEvento.VALIDACAO)

    def test_data_confirmada_chega_ao_motor(self) -> None:
        """A confirmação do usuário é repassada ao motor."""
        self.servico.criar(_dados_evento(data_confirmada=True), USUARIO)

        self.assertTrue(self.validar.call_args.args[2])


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
            _dados_evento(recorrencia_eventos=_serie()), USUARIO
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

    def test_data_recusada_e_pulada_e_informada(self) -> None:
        """Uma data inválida não impede as outras."""
        violacao = Violacao(CodigoViolacao.FERIADO_SEM_LIBERACAO, "Feriado.")
        self.validar.side_effect = [[], [violacao], []]

        resultado = self.servico.criar(
            _dados_evento(recorrencia_eventos=_serie()), USUARIO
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
            _dados_evento(recorrencia_eventos=_serie()), USUARIO
        )

        self.assertEqual(resultado[2]["mensagem"], "17/03/2026 - Feriado.")

    def test_ocorrencia_nao_herda_a_confirmacao_da_data(self) -> None:
        """Cada data da série é validada sem a confirmação do original."""
        self.servico.criar(
            _dados_evento(data_confirmada=True, recorrencia_eventos=_serie()),
            USUARIO,
        )

        confirmacoes = [
            chamada.args[2] for chamada in self.validar.call_args_list
        ]
        self.assertEqual(confirmacoes, [True, False, False])

    def test_sem_data_final_vai_ate_o_fim_do_ultimo_bimestre(self) -> None:
        """Sem término informado, usa o último dia do último bimestre."""
        self.servico.criar(
            _dados_evento(recorrencia_eventos=_serie(data_fim=None)), USUARIO
        )

        datas = self._datas_gravadas()
        self.assertEqual(datas[-1], date(2026, 4, 28))
        self.assertEqual(len(datas), 8)

    def test_sem_bimestres_e_sem_data_final_e_recusado(self) -> None:
        """Sem período escolar não há como limitar a série."""
        self.montar.return_value = replace(self.calendario, bimestres=())

        with self.assertRaises(ErroDominio) as ctx:
            self.servico.criar(
                _dados_evento(recorrencia_eventos=_serie(data_fim=None)),
                USUARIO,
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
                _dados_evento(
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
                _dados_evento(recorrencia_eventos=_serie(dias_da_semana=[])),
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

        self.servico.criar(_dados_evento(recorrencia_eventos=pedido), USUARIO)

        self.assertEqual(
            self._datas_gravadas(),
            [date(2026, 3, 10), date(2026, 3, 15), date(2026, 4, 15)],
        )

    def test_so_o_original_quando_nenhuma_data_sobra(self) -> None:
        """Série só com a data do original não cria novos eventos."""
        pedido = _serie(data_fim=date(2026, 3, 10))

        resultado = self.servico.criar(
            _dados_evento(recorrencia_eventos=pedido), USUARIO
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
            _dados_evento(tipos_calendario_para_copiar=self._destinos()),
            USUARIO,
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

    def test_destino_recusado_nao_impede_os_outros(self) -> None:
        """A recusa de um calendário é informada e os demais seguem."""
        violacao = Violacao(
            CodigoViolacao.FORA_DO_BIMESTRE, "Fora do bimestre."
        )
        self.validar.side_effect = [[], [violacao], []]

        resultado = self.servico.criar(
            _dados_evento(tipos_calendario_para_copiar=self._destinos()),
            USUARIO,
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
            _dados_evento(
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
                _dados_evento(
                    nome="", tipos_calendario_para_copiar=self._destinos()
                ),
                USUARIO,
            )

        self.repositorio.inserir.assert_not_called()


class AlterarTest(ServicoEventoTestCase):
    """Confere a alteração de eventos."""

    def setUp(self) -> None:
        """Faz o repositório devolver um evento da UE."""
        super().setUp()
        self.repositorio.obter_por_uuid.return_value = {
            "id": 7,
            "tipo_calendario_id": 1,
            "ue_id": "900001",
        }

    def test_sem_usuario_grava_o_sistema(self) -> None:
        """Sem usuário informado, a auditoria registra o sistema."""
        self.servico.alterar(CODIGO_EVENTO, _dados_evento())

        usuario = self.repositorio.atualizar.call_args.args[2]
        self.assertEqual(usuario, SISTEMA)

    def test_altera_e_avisa_os_dois_escopos(self) -> None:
        """Grava as mudanças e informa o calendário de antes e o de depois."""
        resultado = self.servico.alterar(
            CODIGO_EVENTO,
            _dados_evento(dre_id="100000", ue_id="900002"),
            USUARIO,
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

    def test_alteracao_copia_para_outros_calendarios(self) -> None:
        """Depois de alterar, grava uma cópia em cada calendário pedido."""
        resultado = self.servico.alterar(
            CODIGO_EVENTO,
            _dados_evento(
                tipos_calendario_para_copiar=[
                    {
                        "tipo_calendario_id": 2,
                        "nome_calendario": "Calendario Dois",
                    }
                ]
            ),
            USUARIO,
        )

        self.assertEqual(
            resultado,
            [
                {"mensagem": MENSAGEM_EVENTO_ALTERADO, "sucesso": True},
                {
                    "mensagem": "Evento copiado para o calendário "
                    "'Calendario Dois'.",
                    "sucesso": True,
                },
            ],
        )
        self.repositorio.atualizar.assert_called_once()
        gravado = self.repositorio.inserir.call_args.args[0]
        self.assertEqual(gravado["tipo_calendario_id"], 2)

    def test_evento_em_aprovacao_nao_pode_ser_alterado(self) -> None:
        """Evento aguardando aprovação é recusado e nada é gravado."""
        self.repositorio.obter_por_uuid.return_value = {
            "id": 7,
            "tipo_calendario_id": 1,
            "ue_id": None,
            "status": StatusEvento.AGUARDANDO_APROVACAO,
        }

        with self.assertRaises(ErroDominio) as ctx:
            self.servico.alterar(CODIGO_EVENTO, _dados_evento(), USUARIO)

        self.assertEqual(
            ctx.exception.codigo, CodigoErroEvento.EVENTO_NAO_PODE_SER_ALTERADO
        )
        self.repositorio.atualizar.assert_not_called()

    def test_evento_de_tipo_somente_leitura_nao_pode_ser_alterado(
        self,
    ) -> None:
        """Tipo somente leitura impede a alteração do evento."""
        self.repositorio.obter_por_uuid.return_value = {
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
            self.servico.alterar(CODIGO_EVENTO, _dados_evento(), USUARIO)

        self.assertEqual(
            ctx.exception.codigo, CodigoErroEvento.EVENTO_NAO_PODE_SER_ALTERADO
        )
        self.repositorio.atualizar.assert_not_called()

    def test_evento_originado_no_fechamento_nao_pode_ser_alterado(
        self,
    ) -> None:
        """O vínculo do fechamento bloqueia até um tipo editável."""
        self.repositorio.originado_por_fechamento.return_value = True
        self.repositorio_tipo.obter_por_id.return_value = _tipo(
            somente_leitura=False
        )

        with self.assertRaises(ErroDominio) as ctx:
            self.servico.alterar(CODIGO_EVENTO, _dados_evento(), USUARIO)

        self.assertEqual(
            ctx.exception.codigo, CodigoErroEvento.EVENTO_NAO_PODE_SER_ALTERADO
        )
        self.repositorio.atualizar.assert_not_called()

    def test_altera_evento_aprovado_de_tipo_comum(self) -> None:
        """Evento aprovado, de tipo editável, é alterado."""
        self.repositorio.obter_por_uuid.return_value = {
            "id": 7,
            "tipo_evento_id": 20,
            "tipo_calendario_id": 1,
            "ue_id": None,
            "status": StatusEvento.APROVADO,
        }
        self.repositorio_tipo.obter_por_id.return_value = _tipo(
            somente_leitura=False
        )

        self.servico.alterar(CODIGO_EVENTO, _dados_evento(), USUARIO)

        self.repositorio.atualizar.assert_called_once()

    def test_evento_inexistente(self) -> None:
        """Evento que não existe levanta erro e nada é gravado."""
        self.repositorio.obter_por_uuid.side_effect = ObjectDoesNotExist

        with self.assertRaises(ErroDominio) as ctx:
            self.servico.alterar(CODIGO_EVENTO, _dados_evento(), USUARIO)

        self.assertEqual(
            ctx.exception.codigo, CodigoErroEvento.EVENTO_NAO_ENCONTRADO
        )
        self.repositorio.atualizar.assert_not_called()

    def test_o_proprio_evento_sai_do_calendario_validado(self) -> None:
        """O evento alterado não é validado contra ele mesmo."""
        proprio = _evento_do_motor(7)
        outro = _evento_do_motor(8)
        self.montar.return_value = _calendario(proprio, outro)

        self.servico.alterar(CODIGO_EVENTO, _dados_evento(), USUARIO)

        evento, calendario, _ = self.validar.call_args.args
        self.assertEqual(evento.id, 7)
        self.assertEqual(calendario.eventos, (outro,))

    def test_violacao_do_motor_nao_grava(self) -> None:
        """Se o motor recusa, o evento não é alterado."""
        self.validar.return_value = [
            Violacao(CodigoViolacao.DATA_TRAVADA_PELA_SME, "Travada.")
        ]

        with self.assertRaises(ErroDominio):
            self.servico.alterar(CODIGO_EVENTO, _dados_evento(), USUARIO)

        self.repositorio.atualizar.assert_not_called()


def _ocorrencia(
    identificador: int,
    data: date,
    feriado_id: int | None = None,
    status: int = StatusEvento.APROVADO,
) -> dict[str, object]:
    """Monta um evento seguinte da série, de data única."""
    return {
        "id": identificador,
        "tipo_calendario_id": 1,
        "status": status,
        "tipo_evento_id": 20,
        "feriado_id": feriado_id,
        "data_inicio": data,
        "data_fim": data,
    }


class AlterarSerieTest(ServicoEventoTestCase):
    """Confere a alteração da série de um evento."""

    def setUp(self) -> None:
        """Faz o repositório devolver uma filha de série com duas seguintes."""
        super().setUp()
        self.repositorio.obter_por_uuid.return_value = {
            "id": 7,
            "evento_pai_id": 5,
            "tipo_calendario_id": 1,
            "ue_id": None,
        }
        self.repositorio.listar_ids_da_serie.return_value = [8, 9]
        ocorrencias = {
            8: _ocorrencia(8, date(2026, 3, 17)),
            9: _ocorrencia(9, date(2026, 3, 24)),
            10: _ocorrencia(10, date(2026, 3, 31)),
        }
        self.repositorio.obter_por_id.side_effect = ocorrencias.get

    def _alterar_serie(self, **alteracoes: Any) -> list[dict[str, object]]:
        """Altera o evento pedindo a recorrência completa."""
        return self.servico.alterar(
            CODIGO_EVENTO,
            _dados_evento(alterar_a_recorrencia_completa=True, **alteracoes),
            USUARIO,
        )

    def _alterados(self) -> list[int]:
        """Eventos gravados na alteração, na ordem."""
        return [
            chamada.args[0]
            for chamada in self.repositorio.atualizar.call_args_list
        ]

    def test_repassa_a_alteracao_as_seguintes(self) -> None:
        """Cada seguinte recebe a alteração e mantém a própria data."""
        resultado = self._alterar_serie(nome="Novo nome")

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
        self.assertEqual(self._alterados(), [7, 8, 9])
        repassado = chamadas[1].args[1]
        self.assertEqual(repassado["nome"], "Novo nome")
        self.assertEqual(repassado["data_inicio"], date(2026, 3, 17))
        self.assertEqual(repassado["data_fim"], date(2026, 3, 17))
        self.assertEqual(repassado["status"], StatusEvento.APROVADO)
        self.assertEqual(chamadas[2].args[2], USUARIO)

    def test_seguintes_passam_pelo_motor_com_a_propria_data(self) -> None:
        """O motor valida cada seguinte sem a confirmação do original."""
        self._alterar_serie(data_confirmada=True)

        validados = [
            (chamada.args[0].id, chamada.args[0].inicio, chamada.args[2])
            for chamada in self.validar.call_args_list
        ]
        self.assertEqual(
            validados,
            [
                (7, date(2026, 3, 10), True),
                (8, date(2026, 3, 17), False),
                (9, date(2026, 3, 24), False),
            ],
        )

    def test_cada_seguinte_e_validada_sem_a_versao_antiga(self) -> None:
        """A ocorrência não é conferida contra a própria versão gravada."""
        self.montar.return_value = _calendario(
            *(_evento_do_motor(identificador) for identificador in (7, 8, 9))
        )

        self._alterar_serie()

        eventos_conferidos = [
            sorted(evento.id for evento in chamada.args[1].eventos)
            for chamada in self.validar.call_args_list
        ]
        self.assertEqual(eventos_conferidos, [[8, 9], [9], [8]])

    def test_seguinte_recusada_pelo_motor_e_listada(self) -> None:
        """Uma data recusada não impede as demais (CA05)."""
        self.repositorio.listar_ids_da_serie.return_value = [8, 9, 10]
        violacao = Violacao(CodigoViolacao.FERIADO_SEM_LIBERACAO, "Feriado.")
        self.validar.side_effect = [[], [], [violacao], []]

        resultado = self._alterar_serie(letivo=1)

        self.assertEqual(
            resultado[1:],
            [
                {
                    "mensagem": "2 evento(s) da série alterado(s).",
                    "sucesso": True,
                },
                {"mensagem": "24/03/2026 - Feriado.", "sucesso": False},
            ],
        )
        self.assertEqual(self._alterados(), [7, 8, 10])

    def test_seguinte_em_aprovacao_e_listada_e_nao_alterada(self) -> None:
        """A série não tira uma ocorrência do fluxo de aprovação."""
        self.repositorio.obter_por_id.side_effect = {
            8: _ocorrencia(
                8,
                date(2026, 3, 17),
                status=StatusEvento.AGUARDANDO_APROVACAO,
            ),
            9: _ocorrencia(9, date(2026, 3, 24)),
        }.get

        resultado = self._alterar_serie()

        self.assertEqual(
            resultado[1:],
            [
                {
                    "mensagem": "1 evento(s) da série alterado(s).",
                    "sucesso": True,
                },
                {
                    "mensagem": "17/03/2026 - Não é possível alterar um "
                    "evento em aprovação, somente leitura ou gerado pelo "
                    "sistema.",
                    "sucesso": False,
                },
            ],
        )
        self.assertEqual(self._alterados(), [7, 9])

    def test_seguinte_que_aguarda_aprovacao_e_gravada_assim(self) -> None:
        """O status de cada seguinte vem da própria validação."""
        self.aprovacao.side_effect = [False, True, False]

        self._alterar_serie()

        status = [
            chamada.args[1]["status"]
            for chamada in self.repositorio.atualizar.call_args_list
        ]
        self.assertEqual(
            status,
            [
                StatusEvento.APROVADO,
                StatusEvento.AGUARDANDO_APROVACAO,
                StatusEvento.APROVADO,
            ],
        )

    def test_sem_o_pedido_so_o_evento_e_alterado(self) -> None:
        """Sem confirmar a série, as seguintes ficam como estão."""
        self.servico.alterar(CODIGO_EVENTO, _dados_evento(), USUARIO)

        self.repositorio.listar_ids_da_serie.assert_not_called()
        self.assertEqual(self.repositorio.atualizar.call_count, 1)

    def test_evento_fora_de_serie_nao_repassa(self) -> None:
        """Evento sem pai não tem série a alterar."""
        self.repositorio.obter_por_uuid.return_value = {
            "id": 7,
            "evento_pai_id": None,
            "tipo_calendario_id": 1,
            "ue_id": None,
        }

        resultado = self.servico.alterar(
            CODIGO_EVENTO,
            _dados_evento(alterar_a_recorrencia_completa=True),
            USUARIO,
        )

        self.assertEqual(len(resultado), 1)
        self.repositorio.listar_ids_da_serie.assert_not_called()


class ExcluirTest(ServicoEventoTestCase):
    """Confere a exclusão de eventos."""

    def test_sem_usuario_exclui_como_sistema(self) -> None:
        """Sem usuário informado, a auditoria registra o sistema."""
        self.repositorio.listar_por_uuids.return_value = [
            {"id": 1, "tipo_calendario_id": 1, "ue_id": None}
        ]
        self.repositorio.excluir.return_value = 1

        self.servico.excluir([UUID("00000000-0000-0000-0000-000000000001")])

        self.repositorio.excluir.assert_called_once_with([1], SISTEMA)

    def test_exclui_os_eventos_encontrados(self) -> None:
        """Exclui todos os eventos ativos encontrados pelos códigos UUID."""
        self.repositorio.listar_por_uuids.return_value = [
            {"id": 1, "tipo_calendario_id": 1, "ue_id": None},
            {"id": 2, "tipo_calendario_id": 1, "ue_id": "900001"},
            {"id": 3, "tipo_calendario_id": 1, "ue_id": "900001"},
        ]
        self.repositorio.excluir.return_value = 3

        quantidade = self.servico.excluir(
            [UUID("00000000-0000-0000-0000-000000000001")], USUARIO
        )

        self.assertEqual(quantidade, 3)
        self.repositorio.excluir.assert_called_once_with([1, 2, 3], USUARIO)

    def test_nenhum_evento_encontrado(self) -> None:
        """Sem nenhum evento ativo, levanta erro e nada é excluído."""
        self.repositorio.listar_por_uuids.return_value = []

        with self.assertRaises(ErroDominio) as ctx:
            self.servico.excluir(
                [UUID("00000000-0000-0000-0000-000000000001")], USUARIO
            )

        self.assertEqual(
            ctx.exception.codigo, CodigoErroEvento.EVENTO_NAO_ENCONTRADO
        )
        self.repositorio.excluir.assert_not_called()


class AvisoAoMotorTest(ServicoEventoTestCase):
    """Confere o aviso de mudança no calendário a cada escrita."""

    def test_cadastro_avisa_o_calendario_do_evento(self) -> None:
        """O cadastro avisa o calendário da UE do evento."""
        self.servico.criar(
            _dados_evento(dre_id="100000", ue_id="900001"), USUARIO
        )

        self.registrar.assert_called_once_with(None, Escopo(1, "900001"))

    def test_serie_avisa_o_calendario_uma_vez(self) -> None:
        """A série inteira está no mesmo calendário: um aviso basta."""
        self.servico.criar(
            _dados_evento(
                recorrencia_eventos={
                    "data_inicio": date(2026, 3, 10),
                    "data_fim": date(2026, 3, 24),
                    "padrao": 1,
                    "dias_da_semana": [2],
                    "repete_a_cada": 1,
                }
            ),
            USUARIO,
        )

        self.registrar.assert_called_once_with(None, Escopo(1, None))

    def test_copia_avisa_cada_destino_gravado(self) -> None:
        """Cada calendário de destino gravado recebe um aviso."""
        violacao = Violacao(
            CodigoViolacao.FORA_DO_BIMESTRE, "Fora do bimestre."
        )
        self.validar.side_effect = [[], [violacao], []]

        self.servico.criar(
            _dados_evento(
                tipos_calendario_para_copiar=[
                    {"tipo_calendario_id": 2, "nome_calendario": "Dois"},
                    {"tipo_calendario_id": 3, "nome_calendario": "Tres"},
                ]
            ),
            USUARIO,
        )

        self.assertEqual(
            self.registrar.call_args_list,
            [call(None, Escopo(1, None)), call(None, Escopo(3, None))],
        )

    def test_alteracao_avisa_o_calendario_de_antes_e_o_de_depois(
        self,
    ) -> None:
        """A alteração avisa os dois calendários afetados."""
        self.repositorio.obter_por_uuid.return_value = {
            "id": 7,
            "tipo_calendario_id": 1,
            "dre_id": "100000",
            "ue_id": "900001",
        }

        self.servico.alterar(
            CODIGO_EVENTO,
            _dados_evento(dre_id="100000", ue_id="900002"),
            USUARIO,
        )

        self.registrar.assert_called_once_with(
            Escopo(1, "900001"), Escopo(1, "900002")
        )

    def test_exclusao_avisa_cada_calendario_uma_vez(self) -> None:
        """Eventos do mesmo calendário geram um aviso só."""
        self.repositorio.listar_por_uuids.return_value = [
            {"id": 1, "tipo_calendario_id": 1, "ue_id": None},
            {"id": 2, "tipo_calendario_id": 1, "ue_id": "900001"},
            {"id": 3, "tipo_calendario_id": 1, "ue_id": "900001"},
        ]

        self.servico.excluir([CODIGO_EVENTO], USUARIO)

        self.assertEqual(
            self.registrar.call_args_list,
            [call(Escopo(1, None), None), call(Escopo(1, "900001"), None)],
        )

    def test_recusa_nao_avisa(self) -> None:
        """Se o evento é recusado, o calendário não é avisado."""
        with self.assertRaises(ErroDominio):
            self.servico.criar(_dados_evento(nome=""), USUARIO)

        self.registrar.assert_not_called()


DRE_A = "100000"
DRE_B = "100001"
UE_A = "900000"


class AbrangenciaTest(ServicoEventoTestCase):
    """Confere o recorte pela abrangência do usuário."""

    def _como(
        self, nivel: TipoNivelAcesso, perfil: UUID = PERFIL_TESTE
    ) -> ServicoEvento:
        """Serviço de um perfil com a DRE_A e a UE_A."""
        return ServicoEvento(
            self.repositorio,
            self.repositorio_tipo,
            self.servico_institucional,
            _abrangencia_de_eventos(
                nivel, (DRE_A,), ((DRE_A, UE_A),), perfil=perfil
            ),
        )

    def _evento(self, dre: str | None, ue: str | None = None) -> dict:
        """Evento gravado no escopo informado."""
        return {
            "id": 7,
            "tipo_calendario_id": 1,
            "tipo_evento_id": 20,
            "dre_id": dre,
            "ue_id": ue,
            "letivo": "2",
            "status": StatusEvento.APROVADO,
        }

    def _assert_recusado(self, operacao: Callable[[], object]) -> ErroDominio:
        with self.assertRaises(ErroDominio) as ctx:
            operacao()
        self.assertEqual(ctx.exception.codigo, "PERMISSION_DENIED")
        return ctx.exception

    def test_cada_nivel_cadastra_so_no_proprio_escopo(self) -> None:
        """SME grava em tudo; DRE e UE, só nas próprias UEs."""
        casos = (
            (TipoNivelAcesso.SME, None, None, True),
            (TipoNivelAcesso.SME, DRE_A, None, True),
            (TipoNivelAcesso.DRE, DRE_A, UE_A, True),
            (TipoNivelAcesso.DRE, DRE_A, None, False),
            (TipoNivelAcesso.DRE, None, None, False),
            (TipoNivelAcesso.DRE, DRE_B, UE_A, False),
            (TipoNivelAcesso.UE, DRE_A, UE_A, True),
            (TipoNivelAcesso.UE, DRE_A, "900001", False),
            (TipoNivelAcesso.UE, DRE_A, None, False),
        )
        for nivel, dre, ue, permitido in casos:
            with self.subTest(nivel=nivel, dre=dre, ue=ue):
                self.repositorio.inserir.reset_mock()
                escopo = {"dre_id": dre, "ue_id": ue}
                dados = _dados_evento(**{k: v for k, v in escopo.items() if v})
                servico = self._como(nivel)
                if permitido:
                    servico.criar(dados, USUARIO)
                    self.repositorio.inserir.assert_called_once()
                else:
                    self._assert_recusado(
                        partial(servico.criar, dados, USUARIO)
                    )
                    self.repositorio.inserir.assert_not_called()

    def test_nivel_dre_sem_ue_recebe_a_orientacao(self) -> None:
        """A recusa do evento da DRE pede a UE."""
        erro = self._assert_recusado(
            lambda: self._como(TipoNivelAcesso.DRE).criar(
                _dados_evento(dre_id=DRE_A), USUARIO
            )
        )

        self.assertEqual(erro.mensagem, MENSAGEM_NIVEL_DRE_EXIGE_UE)

    def test_ue_de_outra_dre_nao_e_gravada(self) -> None:
        """A UE precisa pertencer à DRE, mesmo para a SME."""
        self.servico_institucional.validar_ue_da_dre.return_value = False

        with self.assertRaises(ErroDominio) as ctx:
            self.servico.criar(
                _dados_evento(dre_id=DRE_B, ue_id=UE_A), USUARIO
            )

        self.assertEqual(ctx.exception.codigo, CodigoErroEvento.UE_FORA_DA_DRE)
        self.servico_institucional.validar_ue_da_dre.assert_called_once_with(
            UE_A, DRE_B
        )
        self.repositorio.inserir.assert_not_called()

    def test_alteracao_de_evento_fora_do_escopo_e_recusada(self) -> None:
        """O evento gravado fora da abrangência não é alterado."""
        self.repositorio.obter_por_uuid.return_value = self._evento(DRE_B)

        self._assert_recusado(
            lambda: self._como(TipoNivelAcesso.DRE).alterar(
                CODIGO_EVENTO,
                _dados_evento(dre_id=DRE_A, ue_id=UE_A),
                USUARIO,
            )
        )

        self.repositorio.atualizar.assert_not_called()

    def test_alteracao_nao_leva_o_evento_para_fora(self) -> None:
        """O evento não pode ser movido para outra DRE."""
        self.repositorio.obter_por_uuid.return_value = self._evento(
            DRE_A, UE_A
        )

        self._assert_recusado(
            lambda: self._como(TipoNivelAcesso.DRE).alterar(
                CODIGO_EVENTO,
                _dados_evento(dre_id=DRE_B, ue_id=UE_A),
                USUARIO,
            )
        )

        self.repositorio.atualizar.assert_not_called()

    def test_exclusao_com_evento_fora_nao_exclui_nenhum(self) -> None:
        """Um evento fora da abrangência impede a exclusão do lote."""
        self.repositorio.listar_por_uuids.return_value = [
            self._evento(DRE_A, UE_A),
            {**self._evento(DRE_A), "id": 8},
        ]

        self._assert_recusado(
            lambda: self._como(TipoNivelAcesso.DRE).excluir(
                [CODIGO_EVENTO], USUARIO
            )
        )

        self.repositorio.excluir.assert_not_called()

    def test_detalhe_informa_se_pode_alterar_pela_abrangencia(self) -> None:
        """Eventos da rede e da DRE são vistos, mas a DRE não os altera."""
        casos = (
            (None, None, False),
            (DRE_A, None, False),
            (DRE_A, UE_A, True),
        )
        for dre, ue, pode in casos:
            with self.subTest(dre=dre, ue=ue):
                self.repositorio.obter_detalhe.return_value = self._evento(
                    dre, ue
                )

                detalhe = self._como(TipoNivelAcesso.DRE).obter(CODIGO_EVENTO)

                self.assertIs(
                    detalhe["pode_alterar_excluir_por_perfil_abrangencia"],
                    pode,
                )

    def test_detalhe_do_evento_da_dre_so_para_a_gestao_da_ue(self) -> None:
        """Na UE, só perfis de gestão veem o evento da DRE."""
        self.repositorio.obter_detalhe.return_value = self._evento(DRE_A)

        self._como(TipoNivelAcesso.UE, PERFIL_DIRETOR).obter(CODIGO_EVENTO)
        self._assert_recusado(
            lambda: self._como(TipoNivelAcesso.UE).obter(CODIGO_EVENTO)
        )

    def test_detalhe_de_outra_dre_e_recusado(self) -> None:
        """O usuário não consulta evento de DRE fora da abrangência."""
        self.repositorio.obter_detalhe.return_value = self._evento(DRE_B)

        self._assert_recusado(
            lambda: self._como(TipoNivelAcesso.DRE).obter(CODIGO_EVENTO)
        )

    def test_lista_informa_o_recorte_e_a_permissao_por_item(self) -> None:
        """Perfil de UE fora da gestão não traz eventos da DRE."""
        self.repositorio.listar_filtrado.return_value = {
            "itens": [
                {"dre_id": None, "ue_id": None},
                {"dre_id": DRE_A, "ue_id": UE_A},
            ]
        }

        resposta = self._como(TipoNivelAcesso.UE).listar(
            {"tipo_calendario_id": 1, "dre_id": DRE_A, "ue_id": UE_A}
        )

        filtro = self.repositorio.listar_filtrado.call_args.args[0]
        self.assertIs(filtro["inclui_eventos_da_dre"], False)
        self.assertEqual(
            [
                item["pode_alterar_excluir_por_perfil_abrangencia"]
                for item in resposta["itens"]
            ],
            [False, True],
        )

    def test_copia_para_calendario_fora_da_abrangencia_vira_erro(
        self,
    ) -> None:
        """A UE não copia para calendário de outra modalidade."""
        self.repositorio.obter_calendario.side_effect = lambda pk: {
            "id": pk,
            "ano_letivo": 2026,
            "modalidade_id": None if pk == 1 else 5,
        }
        self.repositorio.id_do_calendario.return_value = 12

        resultado = self._como(TipoNivelAcesso.UE).criar(
            _dados_evento(
                dre_id=DRE_A,
                ue_id=UE_A,
                tipos_calendario_para_copiar=[
                    {
                        "tipo_calendario_uuid": uuid4(),
                        "nome_calendario": "Outro",
                    }
                ],
            ),
            USUARIO,
        )

        self.assertIs(resultado[-1]["sucesso"], False)
        self.repositorio.inserir.assert_called_once()

    def test_lista_fora_da_abrangencia_e_recusada(self) -> None:
        """O filtro por DRE alheia não chega ao repositório."""
        self._assert_recusado(
            lambda: self._como(TipoNivelAcesso.DRE).listar(
                {"tipo_calendario_id": 1, "dre_id": DRE_B}
            )
        )

        self.repositorio.listar_filtrado.assert_not_called()

    def test_calendario_inexistente_e_recusado(self) -> None:
        """Sem o calendário, não há como conferir a abrangência."""
        self.repositorio.obter_calendario.side_effect = ObjectDoesNotExist

        with self.assertRaises(ErroDominio) as ctx:
            self.servico.listar({"tipo_calendario_id": 99})

        self.assertEqual(
            ctx.exception.codigo, CodigoErroEvento.CALENDARIO_NAO_ENCONTRADO
        )

    def test_sem_abrangencia_o_servico_recusa(self) -> None:
        """Criado sem abrangência, o serviço não libera nada."""
        servico = ServicoEvento(self.repositorio, self.repositorio_tipo)

        self._assert_recusado(
            lambda: servico.listar({"tipo_calendario_id": 1})
        )
        self._assert_recusado(lambda: servico.excluir([CODIGO_EVENTO]))

        self.repositorio.listar_filtrado.assert_not_called()
        self.repositorio.listar_por_uuids.assert_not_called()


class EventoGeradoPeloSistemaTest(ServicoEventoTestCase):
    """Confere que evento gerado pelo sistema não é alterado."""

    def _evento(self, criado_rf: str) -> None:
        """Faz o repositório devolver um evento de feriado.

        Args:
            criado_rf: RF de quem criou o evento.
        """
        evento = {
            "id": 7,
            "tipo_calendario_id": 1,
            "tipo_evento_id": 20,
            "feriado_id": 3,
            "ue_id": None,
            "letivo": "2",
            "status": StatusEvento.APROVADO,
            "criado_rf": criado_rf,
        }
        self.repositorio.obter_por_uuid.return_value = evento
        self.repositorio.obter_detalhe.return_value = evento

    def test_evento_do_sistema_nao_pode_ser_alterado(self) -> None:
        """Alterar evento criado pelo usuário de sistema é recusado."""
        self._evento(SISTEMA.rf)

        with self.assertRaises(ErroDominio) as ctx:
            self.servico.alterar(CODIGO_EVENTO, _dados_evento(), USUARIO)

        self.assertEqual(
            ctx.exception.codigo, CodigoErroEvento.EVENTO_NAO_PODE_SER_ALTERADO
        )
        self.assertIs(self.servico.obter(CODIGO_EVENTO)["pode_alterar"], False)
        self.repositorio.atualizar.assert_not_called()

    def test_evento_de_usuario_pode_ser_alterado(self) -> None:
        """Evento de feriado cadastrado por um usuário segue editável."""
        self._evento(USUARIO.rf)

        self.servico.alterar(CODIGO_EVENTO, _dados_evento(), USUARIO)

        self.repositorio.atualizar.assert_called_once()
        self.assertIs(self.servico.obter(CODIGO_EVENTO)["pode_alterar"], True)

    def test_feriado_sem_vinculo_e_reconhecido_pelo_codigo_do_tipo(
        self,
    ) -> None:
        """Pelo código do tipo, o feriado segue editável e não excluível."""
        self._evento(USUARIO.rf)
        self.repositorio.obter_detalhe.return_value["feriado_id"] = None
        self.repositorio_tipo.obter_por_id.return_value = _tipo(
            codigo=CodigoTipoEvento.FERIADO, somente_leitura=False
        )
        self.assertIs(self.servico.obter(CODIGO_EVENTO)["pode_alterar"], True)
        self.assertIs(self.servico.obter(CODIGO_EVENTO)["pode_excluir"], False)

    def test_exclusao_mista_nao_exclui_nenhum_evento(self) -> None:
        """Todo o lote é recusado antes da primeira escrita."""
        self.repositorio.listar_por_uuids.return_value = [
            {
                "id": 1,
                "tipo_calendario_id": 1,
                "tipo_evento_id": 20,
                "feriado_id": None,
            },
            self.repositorio.obter_por_uuid.return_value,
        ]
        with self.assertRaises(ErroDominio) as ctx:
            self.servico.excluir([CODIGO_EVENTO], USUARIO)
        self.assertEqual(
            ctx.exception.codigo,
            CodigoErroEvento.FERIADO_NAO_PODE_SER_EXCLUIDO,
        )
        self.repositorio.excluir.assert_not_called()
        self.registrar.assert_not_called()

    def test_feriado_da_serie_e_listado_e_os_demais_alterados(self) -> None:
        """Um evento comum não altera feriado através da série (CA06)."""
        self.repositorio.obter_por_uuid.return_value = {
            "id": 7,
            "tipo_calendario_id": 1,
            "tipo_evento_id": 20,
            "feriado_id": None,
            "evento_pai_id": 7,
        }
        self.repositorio.listar_ids_da_serie.return_value = [8, 9]
        self.repositorio.obter_por_id.side_effect = [
            _ocorrencia(8, date(2026, 4, 3), feriado_id=3),
            _ocorrencia(9, date(2026, 4, 10)),
        ]

        resultado = self.servico.alterar(
            CODIGO_EVENTO,
            _dados_evento(alterar_a_recorrencia_completa=True),
            USUARIO,
        )

        self.assertEqual(
            resultado[1:],
            [
                {
                    "mensagem": "1 evento(s) da série alterado(s).",
                    "sucesso": True,
                },
                {
                    "mensagem": "03/04/2026 - Não é possível alterar um "
                    "evento em aprovação, somente leitura ou gerado pelo "
                    "sistema.",
                    "sucesso": False,
                },
            ],
        )
        self.assertEqual(
            [
                chamada.args[0]
                for chamada in self.repositorio.atualizar.call_args_list
            ],
            [7, 9],
        )


CODIGO_CALENDARIO = UUID("00000000-0000-4000-8000-000000000011")
CODIGO_FERIADO = UUID("00000000-0000-4000-8000-000000000021")


class CodigosUuidTest(ServicoEventoTestCase):
    """Confere a troca dos códigos UUID pelas chaves internas."""

    def setUp(self) -> None:
        """Faz o repositório conhecer um calendário e um feriado."""
        super().setUp()
        self.repositorio.id_do_calendario.return_value = 11
        self.repositorio.id_do_feriado.return_value = 21

    def _sem_chaves(self, **alteracoes: Any) -> dict[str, Any]:
        """Dados do evento com o calendário só pelo código UUID."""
        dados = _dados_evento(**alteracoes)
        del dados["tipo_calendario_id"]
        dados["tipo_calendario_uuid"] = CODIGO_CALENDARIO
        return dados

    def test_lista_pelo_codigo_do_calendario(self) -> None:
        """A lista filtra pela chave do calendário informado."""
        self.repositorio.listar_filtrado.return_value = {"itens": []}

        self.servico.listar({"tipo_calendario_uuid": CODIGO_CALENDARIO})

        filtro = self.repositorio.listar_filtrado.call_args.args[0]
        self.assertEqual(filtro["tipo_calendario_id"], 11)
        self.assertNotIn("tipo_calendario_uuid", filtro)
        self.repositorio.id_do_calendario.assert_called_once_with(
            CODIGO_CALENDARIO
        )

    def test_cadastra_com_os_codigos_do_calendario_e_do_feriado(
        self,
    ) -> None:
        """O evento é gravado com as chaves internas."""
        self.repositorio_tipo.obter_por_id.return_value = _tipo(
            codigo=CodigoTipoEvento.FERIADO,
            local_ocorrencia=LocalOcorrencia.SME,
        )
        self.repositorio.obter_feriado_ativo.return_value = {
            "data_feriado": date(2026, 3, 10),
            "tipo": 2,
        }
        self.repositorio.existe_para_calendario_e_feriado.return_value = False
        self.servico.criar(
            self._sem_chaves(feriado_uuid=CODIGO_FERIADO), USUARIO
        )

        gravado = self.repositorio.inserir.call_args.args[0]
        self.assertEqual(gravado["tipo_calendario_id"], 11)
        self.assertEqual(gravado["feriado_id"], 21)
        self.montar.assert_called_once_with(11, None)

    def test_feriado_manual_letivo_e_recusado(self) -> None:
        """O letivo do feriado segue a regra do motor para o tipo (CA03)."""
        self.repositorio_tipo.obter_por_id.return_value = _tipo(
            codigo=CodigoTipoEvento.FERIADO,
            local_ocorrencia=LocalOcorrencia.SME,
        )
        self.repositorio.obter_feriado_ativo.return_value = {
            "data_feriado": date(2026, 3, 10),
            "tipo": 2,
        }

        with self.assertRaises(ErroDominio) as ctx:
            self.servico.criar(
                self._sem_chaves(feriado_uuid=CODIGO_FERIADO, letivo=1),
                USUARIO,
            )

        self.assertEqual(
            ctx.exception.codigo, CodigoErroEvento.FERIADO_MANUAL_INVALIDO
        )
        self.repositorio.inserir.assert_not_called()

    def test_calendario_inexistente(self) -> None:
        """Código de calendário desconhecido é recusado."""
        self.repositorio.id_do_calendario.side_effect = ObjectDoesNotExist

        with self.assertRaises(ErroDominio) as ctx:
            self.servico.criar(self._sem_chaves(), USUARIO)

        self.assertEqual(
            ctx.exception.codigo, CodigoErroEvento.CALENDARIO_NAO_ENCONTRADO
        )
        self.repositorio.inserir.assert_not_called()

    def test_feriado_inexistente(self) -> None:
        """Código de feriado desconhecido é recusado."""
        self.repositorio.id_do_feriado.side_effect = ObjectDoesNotExist

        with self.assertRaises(ErroDominio) as ctx:
            self.servico.criar(
                _dados_evento(feriado_uuid=CODIGO_FERIADO), USUARIO
            )

        self.assertEqual(
            ctx.exception.codigo, CodigoErroEvento.FERIADO_NAO_ENCONTRADO
        )

    def test_destino_de_copia_inexistente_nao_impede_os_outros(self) -> None:
        """Calendário de cópia desconhecido vira uma linha de erro."""
        self.repositorio.id_do_calendario.side_effect = [
            ObjectDoesNotExist,
            12,
        ]
        destino = UUID("00000000-0000-4000-8000-000000000012")

        resultado = self.servico.criar(
            _dados_evento(
                tipos_calendario_para_copiar=[
                    {"tipo_calendario_uuid": uuid4(), "nome_calendario": "X"},
                    {"tipo_calendario_uuid": destino, "nome_calendario": "Y"},
                ]
            ),
            USUARIO,
        )

        self.assertFalse(resultado[1]["sucesso"])
        self.assertIn("'X'", cast(str, resultado[1]["mensagem"]))
        self.assertTrue(resultado[2]["sucesso"])
        calendarios = [
            chamada.args[0]["tipo_calendario_id"]
            for chamada in self.repositorio.inserir.call_args_list
        ]
        self.assertEqual(calendarios, [1, 12])


def _evento_do_motor(identificador: int) -> EventoDominio:
    """Monta um evento do motor, não letivo e da SME."""
    return EventoDominio(
        id=identificador,
        tipo_codigo=CodigoTipoEvento.ORGANIZACAO_ESCOLAR,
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
        self.servico = ServicoEvento(
            self.repositorio,
            self.repositorio_tipo,
            abrangencia=_abrangencia_de_eventos(),
        )

    def _executar(self, dados: dict[str, Any]) -> list[dict[str, object]]:
        """Cadastra o evento com o calendário simples."""
        with patch(f"{MOTOR}.montar_calendario", return_value=_calendario()):
            return self.servico.criar(dados, USUARIO)

    def test_evento_dentro_do_bimestre_e_aceito(self) -> None:
        """Evento não letivo no bimestre passa e fica aprovado."""
        self._executar(_dados_evento())

        gravado = self.repositorio.inserir.call_args.args[0]
        self.assertEqual(gravado["status"], StatusEvento.APROVADO)

    def test_evento_letivo_fora_do_bimestre_e_recusado(self) -> None:
        """Evento letivo fora do bimestre é recusado pelo motor."""
        self.repositorio_tipo.obter_por_id.return_value = _tipo(letivo=1)

        with self.assertRaises(ErroDominio) as ctx:
            self._executar(_dados_evento(data_inicio=date(2026, 8, 3)))

        self.assertEqual(ctx.exception.codigo, CodigoErroEvento.VALIDACAO)
        self.assertIn(
            CodigoViolacao.FORA_DO_BIMESTRE,
            [
                detalhe.codigo
                for detalhe in cast(list[Violacao], ctx.exception.detalhes)
            ],
        )


UUID_TIPO = UUID("e7412d9c-e17d-481a-9726-c1a531f42a3f")
UUID_OUTRO = UUID("a7412d9c-e17d-481a-9726-c1a531f42a3f")


def _dados(**alteracoes: object) -> dict[str, object]:
    """Monta o payload de cadastro de um tipo de evento."""
    dados: dict[str, object] = {
        "descricao": "Reunião",
        "local_ocorrencia": 1,
        "letivo": 1,
        "concomitancia": True,
        "tipo_data": 1,
        "dependencia": False,
        "ativo": True,
    }
    dados.update(alteracoes)
    return dados


def _registro(**alteracoes: object) -> dict[str, object]:
    """Monta um tipo de evento no formato devolvido pelo repositório."""
    dados: dict[str, object] = {
        **_dados(),
        "codigo_uuid": UUID_TIPO,
        "possui_eventos": False,
    }
    dados.update(alteracoes)
    return dados


class ServicoTestCase(SimpleTestCase):
    """Base com o repositório isolado."""

    def setUp(self) -> None:
        """Cria o service com o repositório simulado."""
        self.repositorio = create_autospec(
            RepositorioTipoEvento, instance=True
        )
        self.servico = ServicoTipoEvento(self.repositorio)
        self.usuario = UsuarioAuditoria(nome="Maria", rf="1234567")

    def afirmar_erro(
        self,
        codigo: str,
        chamada: Callable[..., object],
        *args: object,
        **kwargs: object,
    ) -> None:
        """Confirma que a chamada lança TipoEventoError com o código."""
        with self.assertRaises(TipoEventoError) as contexto:
            chamada(*args, **kwargs)
        self.assertEqual(contexto.exception.codigo, codigo)


class TestConstrutor(SimpleTestCase):
    """Valida as dependências padrão do service."""

    def test_cria_dependencias_padrao(self) -> None:
        """Instancia repositório e validador quando não informados."""
        servico = ServicoTipoEvento()

        self.assertIsInstance(servico.repositorio, RepositorioTipoEvento)
        self.assertIsNotNone(servico.validador)


class TestListar(ServicoTestCase):
    """Valida a listagem de tipos de evento."""

    def test_repassa_paginacao_padrao_sem_filtros(self) -> None:
        """Consulta o repositório com filtros vazios."""
        self.servico.listar()

        self.repositorio.listar_com_filtros.assert_called_once_with(
            pagina_atual=PAGINA_PADRAO_PAGINACAO,
            tamanho_pagina=QUANTIDADE_REGISTROS_PADRAO,
            filtros={},
        )

    def test_devolve_resposta_do_repositorio(self) -> None:
        """Retorna a página sem transformá-la."""
        pagina = {
            "itens": [],
            "tamanho_pagina": 10,
            "total_itens": 0,
            "pagina_atual": 0,
        }
        self.repositorio.listar_com_filtros.return_value = pagina

        self.assertEqual(self.servico.listar(0, 10), pagina)

    def test_normaliza_descricao_e_monta_filtros(self) -> None:
        """Remove espaços extras e inclui os filtros informados."""
        self.servico.listar(
            2,
            5,
            {
                "descricao__icontains": "  reunião   pedagógica ",
                "local_ocorrencia": 3,
                "letivo": 2,
            },
        )

        self.repositorio.listar_com_filtros.assert_called_once_with(
            pagina_atual=2,
            tamanho_pagina=5,
            filtros={
                "descricao__icontains": "reunião pedagógica",
                "local_ocorrencia": 3,
                "letivo": 2,
            },
        )

    def test_descricao_so_com_espacos_nao_filtra(self) -> None:
        """Ignora descrição vazia após a normalização."""
        self.servico.listar(filtros={"descricao__icontains": "   "})

        self.assertEqual(
            self.repositorio.listar_com_filtros.call_args.kwargs["filtros"],
            {},
        )

    def test_pagina_invalida(self) -> None:
        """Recusa página negativa sem consultar o repositório."""
        self.afirmar_erro(
            CODIGO_TIPO_EVENTO_PAGINA_INVALIDA,
            self.servico.listar,
            pagina_atual=-1,
        )
        self.repositorio.listar_com_filtros.assert_not_called()

    def test_tamanho_pagina_invalido(self) -> None:
        """Recusa tamanho de página zero."""
        self.afirmar_erro(
            CODIGO_TIPO_EVENTO_TAMANHO_PAGINA_INVALIDA,
            self.servico.listar,
            tamanho_pagina=0,
        )

    def test_filtros_invalidos(self) -> None:
        """Valida local de ocorrência e letivo informados."""
        self.afirmar_erro(
            CODIGO_TIPO_EVENTO_LOCAL_OCORRENCIA_INVALIDO,
            self.servico.listar,
            filtros={"local_ocorrencia": 99},
        )
        self.afirmar_erro(
            CODIGO_TIPO_EVENTO_LETIVO_INVALIDO,
            self.servico.listar,
            filtros={"letivo": 99},
        )


class TestInserir(ServicoTestCase):
    """Valida o cadastro de tipos de evento."""

    def setUp(self) -> None:
        """Configura retornos padrão do repositório."""
        super().setUp()
        self.repositorio.existe_com_descricao.return_value = False
        self.repositorio.inserir.return_value = _registro()

    def test_insere_normalizando_descricao(self) -> None:
        """Persiste os dados validados com a descrição normalizada."""
        resultado = self.servico.inserir(
            _dados(descricao="  Reunião   Pedagógica "), self.usuario
        )

        self.assertEqual(resultado, _registro())
        self.repositorio.existe_com_descricao.assert_called_once_with(
            "Reunião Pedagógica"
        )
        dados = self.repositorio.inserir.call_args.kwargs["dados"]
        self.assertEqual(
            dados,
            {
                "descricao": "Reunião Pedagógica",
                "local_ocorrencia": 1,
                "letivo": 1,
                "concomitancia": True,
                "tipo_data": 1,
                "dependencia": False,
                "ativo": True,
                "codigo": 0,
            },
        )
        self.assertEqual(
            self.repositorio.inserir.call_args.kwargs["usuario"],
            self.usuario,
        )

    def test_usa_sistema_como_usuario_padrao(self) -> None:
        """Atribui a autoria ao sistema por padrão."""
        self.servico.inserir(_dados())

        self.assertIs(
            self.repositorio.inserir.call_args.kwargs["usuario"],
            SISTEMA,
        )

    def test_descricao_duplicada(self) -> None:
        """Recusa descrição já existente sem persistir."""
        self.repositorio.existe_com_descricao.return_value = True

        self.afirmar_erro(
            CODIGO_TIPO_EVENTO_DESCRICAO_DUPLICADA,
            self.servico.inserir,
            _dados(),
        )
        self.repositorio.inserir.assert_not_called()

    def test_campos_invalidos(self) -> None:
        """Recusa valores fora dos domínios permitidos."""
        casos = {
            CODIGO_TIPO_EVENTO_LOCAL_OCORRENCIA_INVALIDO: {
                "local_ocorrencia": 99
            },
            CODIGO_TIPO_EVENTO_LETIVO_INVALIDO: {"letivo": 99},
            CODIGO_TIPO_EVENTO_TIPO_DATA_INVALIDO: {"tipo_data": 99},
        }
        for codigo, alteracao in casos.items():
            with self.subTest(codigo=codigo):
                self.afirmar_erro(
                    codigo, self.servico.inserir, _dados(**alteracao)
                )
        self.repositorio.inserir.assert_not_called()

    def test_campos_obrigatorios_ausentes(self) -> None:
        """Exige local de ocorrência, letivo e tipo de data."""
        for campo in ("local_ocorrencia", "letivo", "tipo_data"):
            with self.subTest(campo=campo):
                dados = _dados()
                del dados[campo]
                self.afirmar_erro(
                    CODIGO_TIPO_EVENTO_CAMPO_OBRIGATORIO,
                    self.servico.inserir,
                    dados,
                )

    def test_descricao_vazia_ou_em_branco(self) -> None:
        """Recusa descrição sem conteúdo após a normalização."""
        for descricao in ("", "    "):
            with (
                self.subTest(descricao=descricao),
                self.assertRaises(TipoEventoError),
            ):
                self.servico.inserir(_dados(descricao=descricao))


class TestObterPorCodigoUuid(ServicoTestCase):
    """Valida a consulta por UUID."""

    def test_obtem_registro(self) -> None:
        """Devolve o registro do repositório."""
        self.repositorio.obter_por_uuid.return_value = _registro()

        resultado = self.servico.obter_por_codigo_uuid(str(UUID_TIPO))

        self.assertEqual(resultado, _registro())
        self.repositorio.obter_por_uuid.assert_called_once_with(
            codigo_uuid=UUID_TIPO
        )

    def test_uuid_invalido(self) -> None:
        """Recusa UUID malformado sem consultar o repositório."""
        self.afirmar_erro(
            CODIGO_TIPO_EVENTO_CODIGO_UUID_INVALIDO,
            self.servico.obter_por_codigo_uuid,
            "nao-e-uuid",
        )
        self.repositorio.obter_por_uuid.assert_not_called()

    def test_nao_encontrado(self) -> None:
        """Traduz a ausência do registro em erro de domínio."""
        self.repositorio.obter_por_uuid.side_effect = ObjectDoesNotExist

        self.afirmar_erro(
            CODIGO_TIPO_EVENTO_NAO_ENCONTRADO,
            self.servico.obter_por_codigo_uuid,
            UUID_TIPO,
        )

    def test_repropaga_erro_original_quando_validador_nao_lanca(self) -> None:
        """Re-lança ObjectDoesNotExist se o validador não interromper."""
        validador = create_autospec(ValidadorTipoEvento, instance=True)
        validador.validar_codigos_uuid.return_value = [UUID_TIPO]
        servico = ServicoTipoEvento(self.repositorio, validador)
        self.repositorio.obter_por_uuid.side_effect = ObjectDoesNotExist

        with self.assertRaises(ObjectDoesNotExist):
            servico.obter_por_codigo_uuid(UUID_TIPO)

        validador.mensagem_evento_nao_encontrado.assert_called_once_with(
            existente=False
        )


class TestAtualizar(ServicoTestCase):
    """Valida a atualização de tipos de evento."""

    def setUp(self) -> None:
        """Configura o registro atual e a ausência de duplicidade."""
        super().setUp()
        self.repositorio.obter_por_uuid.return_value = _registro(
            descricao="Antiga"
        )
        self.repositorio.existe_com_descricao.return_value = False

    def test_atualiza_e_ignora_proprio_registro_na_duplicidade(self) -> None:
        """Persiste a alteração desconsiderando o próprio UUID."""
        dados = _dados(descricao="  Nova   descrição ")

        self.servico.atualizar(UUID_TIPO, dados, self.usuario)

        self.repositorio.existe_com_descricao.assert_called_once_with(
            "Nova descrição", UUID_TIPO
        )
        self.repositorio.atualizar_por_uuid.assert_called_once_with(
            codigo_uuid=UUID_TIPO, dados=dados, usuario=self.usuario
        )

    def test_devolve_registro_atualizado(self) -> None:
        """Retorna o registro atualizado devolvido pelo repositório."""
        atualizado = _registro(descricao="Nova")
        self.repositorio.atualizar_por_uuid.return_value = atualizado

        resultado = self.servico.atualizar(UUID_TIPO, _dados())

        self.assertEqual(resultado, atualizado)

    def test_nao_encontrado(self) -> None:
        """Não altera quando o tipo não existe."""
        self.repositorio.obter_por_uuid.side_effect = ObjectDoesNotExist

        self.afirmar_erro(
            CODIGO_TIPO_EVENTO_NAO_ENCONTRADO,
            self.servico.atualizar,
            UUID_TIPO,
            _dados(),
        )
        self.repositorio.atualizar_por_uuid.assert_not_called()

    def test_descricao_duplicada(self) -> None:
        """Recusa descrição usada por outro tipo."""
        self.repositorio.existe_com_descricao.return_value = True

        self.afirmar_erro(
            CODIGO_TIPO_EVENTO_DESCRICAO_DUPLICADA,
            self.servico.atualizar,
            UUID_TIPO,
            _dados(),
        )
        self.repositorio.atualizar_por_uuid.assert_not_called()

    def test_uuid_invalido(self) -> None:
        """Recusa UUID malformado."""
        self.afirmar_erro(
            CODIGO_TIPO_EVENTO_CODIGO_UUID_INVALIDO,
            self.servico.atualizar,
            "invalido",
            _dados(),
        )

    def test_dados_invalidos(self) -> None:
        """Valida os campos antes de persistir."""
        self.afirmar_erro(
            CODIGO_TIPO_EVENTO_LETIVO_INVALIDO,
            self.servico.atualizar,
            UUID_TIPO,
            _dados(letivo=99),
        )
        self.repositorio.atualizar_por_uuid.assert_not_called()

    def test_com_eventos_preserva_campos_protegidos_e_aplica_ativo(
        self,
    ) -> None:
        """Mantém os valores atuais, exceto ``ativo``, quando há eventos."""
        self.repositorio.obter_por_uuid.return_value = _registro(
            descricao="Antiga", possui_eventos=True, ativo=True
        )

        self.servico.atualizar(
            UUID_TIPO, _dados(descricao="Outra", letivo=2, ativo=False)
        )

        # Validação usa a descrição atual preservada.
        self.repositorio.existe_com_descricao.assert_called_once_with(
            "Antiga", UUID_TIPO
        )

    def test_preparar_dados_atualizacao_sem_eventos(self) -> None:
        """Usa integralmente os dados recebidos quando não há eventos."""
        dados = _dados(descricao="Nova")

        resultado = ServicoTipoEvento._preparar_dados_atualizacao(
            dados, _registro(), possui_eventos=False
        )

        self.assertEqual(resultado, dados)

    def test_preparar_dados_atualizacao_com_eventos(self) -> None:
        """Preserva o registro atual e só altera ``ativo``."""
        atual = _registro(descricao="Atual", letivo=1, ativo=True)

        resultado = ServicoTipoEvento._preparar_dados_atualizacao(
            _dados(descricao="Outra", letivo=2, ativo=False),
            atual,
            possui_eventos=True,
        )

        self.assertEqual(resultado["descricao"], "Atual")
        self.assertEqual(resultado["letivo"], 1)
        self.assertIs(resultado["ativo"], False)


class TestExcluir(ServicoTestCase):
    """Valida a exclusão de tipos de evento."""

    def test_excluir_delega_ao_repositorio(self) -> None:
        """Repassa identificadores e usuário ao repositório."""
        self.repositorio.excluir.return_value = 2

        resultado = self.servico.excluir([1, 2], self.usuario)

        self.assertEqual(resultado, 2)
        self.repositorio.excluir.assert_called_once_with(
            identificadores=[1, 2], usuario=self.usuario
        )

    def test_excluir_por_codigos_uuid(self) -> None:
        """Exclui após validar UUIDs e ausência de eventos."""
        self.repositorio.possui_eventos.return_value = False
        self.repositorio.excluir_por_uuids.return_value = 2

        resultado = self.servico.excluir_por_codigos_uuid(
            [str(UUID_TIPO), UUID_OUTRO], self.usuario
        )

        self.assertEqual(resultado, 2)
        self.repositorio.possui_eventos.assert_called_once_with(
            codigos_uuid=[UUID_TIPO, UUID_OUTRO]
        )
        self.repositorio.excluir_por_uuids.assert_called_once_with(
            codigos_uuid=[UUID_TIPO, UUID_OUTRO], usuario=self.usuario
        )

    def test_bloqueia_exclusao_com_eventos(self) -> None:
        """Recusa a exclusão quando há eventos vinculados."""
        self.repositorio.possui_eventos.return_value = True

        self.afirmar_erro(
            CODIGO_TIPO_EVENTO_EXCLUSAO_BLOQUEADA_POR_EVENTOS,
            self.servico.excluir_por_codigos_uuid,
            [UUID_TIPO],
        )
        self.repositorio.excluir_por_uuids.assert_not_called()

    def test_uuid_invalido(self) -> None:
        """Recusa UUID malformado."""
        self.afirmar_erro(
            CODIGO_TIPO_EVENTO_CODIGO_UUID_INVALIDO,
            self.servico.excluir_por_codigos_uuid,
            ["invalido"],
        )
        self.repositorio.possui_eventos.assert_not_called()


def _linha(tipo: str, inicio: str, fim: str | None = None) -> dict[str, Any]:
    """Monta um evento como sai da consulta por período."""
    return {
        "tipo_evento": tipo,
        "data_inicio": date.fromisoformat(inicio),
        "data_fim": date.fromisoformat(fim) if fim else None,
    }


ABRANGENCIA_DRE_A = AbrangenciaVigente(
    TipoNivelAcesso.DRE, frozenset({DRE_A}), frozenset()
)
ABRANGENCIA_UE = AbrangenciaVigente(
    TipoNivelAcesso.UE, frozenset(), frozenset()
)
PERFIL_PROFESSOR = UUID("40e1e074-37d6-e911-abd6-f81654fe895d")


class ListarTiposDoMesTest(SimpleTestCase):
    """Confere os tipos de evento de cada dia do mês."""

    def setUp(self) -> None:
        """Prepara o serviço com o repositório de eventos falso."""
        self.repositorio = create_autospec(RepositorioEvento, instance=True)
        self.repositorio.id_e_ano_do_calendario.return_value = (11, 2026)
        self.repositorio.listar_do_periodo.return_value = []
        self.servico = ServicoEvento(self.repositorio, MagicMock())

    def _listar(
        self,
        usuario: UsuarioAuditoria = USUARIO,
        abrangencia: AbrangenciaVigente = ABRANGENCIA_SME,
        **filtro: Any,
    ) -> list[dict[str, object]]:
        """Consulta fevereiro com o filtro informado."""
        valores: dict[str, Any] = {
            "mes": 2,
            "tipo_calendario_uuid": CODIGO_CALENDARIO,
            "evento_sme": False,
            "dre_codigo": None,
            "ue_codigo": None,
        }
        valores.update(filtro)
        return self.servico.listar_tipos_do_mes(valores, usuario, abrangencia)

    def _filtro_consultado(self) -> FiltroEventosDoPeriodo:
        """Devolve o filtro que o serviço passou ao repositório."""
        return cast(
            FiltroEventosDoPeriodo,
            self.repositorio.listar_do_periodo.call_args.args[0],
        )

    def test_agrupa_os_tipos_por_dia_do_mes(self) -> None:
        """Cada dia do evento no mês aparece uma vez, sem tipo repetido."""
        self.repositorio.listar_do_periodo.return_value = [
            _linha("Feriado", "2026-02-02"),
            _linha("Reunião", "2026-02-02"),
            _linha("Feriado", "2026-02-02"),
            _linha("Sondagem", "2026-01-28", "2026-02-03"),
            _linha("Conselho", "2026-02-27", "2026-03-05"),
        ]

        dias = self._listar()

        self.assertEqual([dia["dia"] for dia in dias], [1, 2, 3, 27, 28])
        self.assertEqual(
            {
                cast(int, dia["dia"]): sorted(
                    cast(list[str], dia["tipos_evento"])
                )
                for dia in dias
            },
            {
                1: ["Sondagem"],
                2: ["Feriado", "Reunião", "Sondagem"],
                3: ["Sondagem"],
                27: ["Conselho"],
                28: ["Conselho"],
            },
        )

    def test_consulta_o_mes_no_ano_letivo_do_calendario(self) -> None:
        """O período é o mês inteiro no ano do calendário; sem eventos, []."""
        dias = self._listar(
            mes=2, dre_codigo="100000", ue_codigo="900001", evento_sme=True
        )

        self.assertEqual(dias, [])
        self.repositorio.id_e_ano_do_calendario.assert_called_once_with(
            CODIGO_CALENDARIO
        )
        filtro = self._filtro_consultado()
        self.assertEqual(
            (filtro.tipo_calendario_id, filtro.inicio, filtro.fim),
            (11, date(2026, 2, 1), date(2026, 2, 28)),
        )
        self.assertEqual(
            (filtro.dre_codigo, filtro.ue_codigo, filtro.evento_sme),
            ("100000", "900001", True),
        )
        self.assertEqual(filtro.criador_rf, USUARIO.rf)

    def test_o_que_cada_perfil_ve(self) -> None:
        """Pendentes, local DRE e Itinerância PAAI dependem do perfil."""
        casos = (
            (ABRANGENCIA_SME, None, (True, False, False, True)),
            (ABRANGENCIA_DRE_A, PERFIL_PAAI, (True, False, True, False)),
            (ABRANGENCIA_UE, PERFIL_PROFESSOR, (False, True, False, True)),
            (ABRANGENCIA_UE, PERFIL_DIRETOR, (True, False, False, False)),
            (ABRANGENCIA_UE, PERFIL_ADMIN_UE, (False, False, False, True)),
            (
                ABRANGENCIA_UE,
                PERFIL_COORDENADOR_POLO_FORMACAO,
                (True, True, False, True),
            ),
        )
        for abrangencia, perfil, esperado in casos:
            with self.subTest(nivel=abrangencia.nivel, perfil=perfil):
                self._listar(replace(USUARIO, perfil=perfil), abrangencia)

                filtro = self._filtro_consultado()
                self.assertEqual(
                    (
                        filtro.inclui_pendentes,
                        filtro.esconde_local_dre,
                        filtro.so_itinerancia_paai,
                        filtro.esconde_itinerancia_paai,
                    ),
                    esperado,
                )

    def test_calendario_inexistente(self) -> None:
        """Calendário que não existe responde CALENDARIO_NAO_ENCONTRADO."""
        self.repositorio.id_e_ano_do_calendario.side_effect = (
            ObjectDoesNotExist
        )

        with self.assertRaises(ErroDominio) as ctx:
            self._listar()

        self.assertEqual(
            ctx.exception.codigo, CodigoErroEvento.CALENDARIO_NAO_ENCONTRADO
        )

    def test_dre_fora_da_abrangencia(self) -> None:
        """DRE que o perfil não alcança é recusada antes da consulta."""
        with self.assertRaises(ErroDominio) as ctx:
            self._listar(abrangencia=ABRANGENCIA_DRE_A, dre_codigo="100001")

        self.assertEqual(ctx.exception.codigo, "PERMISSION_DENIED")
        self.repositorio.listar_do_periodo.assert_not_called()


def _evento_do_dia(
    dre: str | None = None, ue: str | None = None
) -> dict[str, Any]:
    """Monta um evento de um só dia igual da consulta por período."""
    return {
        "codigo_uuid": CODIGO_EVENTO,
        "nome": "Reunião de pais",
        "descricao": None,
        "data_inicio": date(2026, 2, 10),
        "data_fim": None,
        "dre_id": dre,
        "ue_id": ue,
        "tipo_evento": "Reunião de Responsáveis",
    }


def _nomes(evento: Mapping[str, object]) -> tuple[object, ...]:
    """Separa os nomes de DRE e UE de um evento do dia."""
    return (evento["dre_nome"], evento["ue_nome"], evento["ue_tipo"])


class ListarEventosDoDiaTest(SimpleTestCase):
    """Confere os eventos de um dia do calendário."""

    def setUp(self) -> None:
        """Prepara o serviço com repositório e Institucional falsos."""
        self.repositorio = create_autospec(RepositorioEvento, instance=True)
        self.repositorio.id_e_ano_do_calendario.return_value = (11, 2026)
        self.repositorio.listar_do_periodo.return_value = []
        self.institucional = MagicMock(spec=ServicoInstitucional)
        self.institucional.consultar_dres.return_value = {}
        self.institucional.consultar_ues.return_value = {}
        self.servico = ServicoEvento(
            self.repositorio, MagicMock(), self.institucional
        )

    def _listar(
        self,
        usuario: UsuarioAuditoria = USUARIO,
        abrangencia: AbrangenciaVigente = ABRANGENCIA_SME,
        **filtro: Any,
    ) -> list[dict[str, object]]:
        """Consulta 10 de fevereiro com o filtro informado."""
        valores: dict[str, Any] = {
            "mes": 2,
            "dia": 10,
            "tipo_calendario_uuid": CODIGO_CALENDARIO,
            "evento_sme": True,
            "dre_codigo": None,
            "ue_codigo": None,
        }
        valores.update(filtro)
        return self.servico.listar_eventos_do_dia(
            valores, usuario, abrangencia
        )

    def test_nomes_de_dre_e_ue_pelo_nivel_do_evento(self) -> None:
        """SME é "Todas"; DRE usa a sigla; UE usa tipo e nome com sigla."""
        self.repositorio.listar_do_periodo.return_value = [
            _evento_do_dia(),
            _evento_do_dia("100000"),
            _evento_do_dia("100000", "000001"),
            _evento_do_dia("100000", "000002"),
        ]
        self.institucional.consultar_dres.return_value = {
            "100000": {"codigo": "100000", "nome": "DRE A", "sigla": "DA"}
        }
        self.institucional.consultar_ues.return_value = {
            "000001": {
                "nome": "ESCOLA A",
                "dre_sigla": "DA",
                "sigla_tipo_escola": "EMEF",
                "codigo_tipo_escola": 1,
            },
            "000002": {
                "nome": "ESCOLA B",
                "dre_sigla": "DA",
                "sigla_tipo_escola": "NA",
                "codigo_tipo_escola": 0,
            },
        }

        eventos = self._listar()

        self.assertEqual(
            [_nomes(evento) for evento in eventos],
            [
                ("Todas", "Todas", 0),
                ("DA", "Todas", 0),
                ("DA", "EMEF ESCOLA A", 1),
                ("DA", "ESCOLA B", 0),
            ],
        )
        self.assertEqual(
            {chave: eventos[0][chave] for chave in ("nome", "tipo_evento")},
            {
                "nome": "Reunião de pais",
                "tipo_evento": "Reunião de Responsáveis",
            },
        )
        self.institucional.consultar_ues.assert_called_once_with(
            ["000001", "000002"]
        )
        self.institucional.consultar_dres.assert_called_once_with(["100000"])

    def test_datas_com_hora_e_fim_igual_ao_inicio(self) -> None:
        """Evento sem fim gravado termina no mesmo dia em que começa."""
        self.repositorio.listar_do_periodo.return_value = [_evento_do_dia()]

        evento = self._listar()[0]

        self.assertEqual(
            (evento["data_inicio"], evento["data_fim"]),
            (datetime(2026, 2, 10), datetime(2026, 2, 10)),
        )

    def test_codigo_sem_cadastro_no_institucional_fica_sem_nome(self) -> None:
        """DRE ou UE que o Institucional não devolve fica com nome nulo."""
        self.repositorio.listar_do_periodo.return_value = [
            _evento_do_dia("100000"),
            _evento_do_dia("100000", "000001"),
        ]

        eventos = self._listar()

        self.assertEqual(
            [_nomes(evento) for evento in eventos],
            [(None, "Todas", 0), (None, None, None)],
        )

    def test_consulta_so_o_dia_sem_os_pendentes_do_perfil(self) -> None:
        """O dia não traz pendentes do perfil, só os do criador."""
        self._listar(
            replace(USUARIO, perfil=PERFIL_DIRETOR),
            ABRANGENCIA_UE,
        )

        filtro = cast(
            FiltroEventosDoPeriodo,
            self.repositorio.listar_do_periodo.call_args.args[0],
        )
        self.assertEqual(
            (filtro.inicio, filtro.fim, filtro.inclui_pendentes),
            (date(2026, 2, 10), date(2026, 2, 10), False),
        )
        self.assertEqual(filtro.criador_rf, USUARIO.rf)

    def test_data_inexistente_no_ano_do_calendario(self) -> None:
        """Dia que o mês não tem responde DATA_INVALIDA."""
        with self.assertRaises(ErroDominio) as ctx:
            self._listar(mes=2, dia=30)

        self.assertEqual(ctx.exception.codigo, CodigoErroEvento.DATA_INVALIDA)
        self.assertEqual(
            ctx.exception.mensagem, "Data inválida para o calendário."
        )
        self.repositorio.listar_do_periodo.assert_not_called()

    def test_dre_fora_da_abrangencia(self) -> None:
        """DRE que o perfil não alcança é recusada antes da consulta."""
        with self.assertRaises(ErroDominio) as ctx:
            self._listar(abrangencia=ABRANGENCIA_DRE_A, dre_codigo="100001")

        self.assertEqual(ctx.exception.codigo, "PERMISSION_DENIED")
        self.repositorio.listar_do_periodo.assert_not_called()
