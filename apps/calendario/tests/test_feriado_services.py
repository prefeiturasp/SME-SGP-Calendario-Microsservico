"""Testes das regras de negócio de tipo de feriado."""

from datetime import date, datetime
from uuid import UUID, uuid4

from django.test import TestCase

from apps.calendario.constants import AbrangenciaFeriado
from apps.calendario.erros import (
    CODIGO_FERIADO_ABRANGENCIA_INVALIDA,
    CODIGO_FERIADO_BLOQUEADO_POR_EVENTOS,
    CODIGO_FERIADO_DATA_INVALIDA,
    CODIGO_FERIADO_EXCLUSAO_NAO_PERMITIDA,
    CODIGO_FERIADO_NAO_ENCONTRADO,
    CODIGO_FERIADO_NOME_DUPLICADO,
    CODIGO_FERIADO_NOME_INVALIDO,
    CODIGO_FERIADO_SELECAO_VAZIA,
    CODIGO_FERIADO_SITUACAO_INVALIDA,
    CODIGO_FERIADO_TIPO_INVALIDO,
    CODIGO_FERIADO_UUID_INVALIDO,
    MENSAGEM_FERIADO_DATA_29_FEVEREIRO,
    MENSAGEM_FERIADO_EXCLUSAO_NAO_PERMITIDA,
    MENSAGEM_FERIADO_SELECIONADO_NAO_ENCONTRADO,
)
from apps.calendario.exceptions import FeriadoCalendarioError
from apps.calendario.models import FeriadoCalendario
from apps.calendario.services import ServicoFeriadoCalendario
from apps.calendario.tests.cenarios_feriado import (
    criar_feriado,
    vincular_evento,
)
from apps.core.auditoria import UsuarioAuditoria
from apps.core.constants import TipoFeriado
from apps.core.models import Outbox
from apps.eventos.models import Evento

MARIA = UsuarioAuditoria(nome="Maria", rf="1234567")
JOAO = UsuarioAuditoria(nome="Joao", rf="7654321")
OUTRO_USUARIO = UsuarioAuditoria(nome="Outro", rf="1111111")


def dados_validos(**alteracoes: object) -> dict[str, object]:
    """Monta os cinco campos obrigatórios de um feriado fixo.

    Args:
        **alteracoes: Campos a sobrescrever.

    Returns:
        Dados de entrada do service.
    """
    dados: dict[str, object] = {
        "nome": "Natal",
        "abrangencia": AbrangenciaFeriado.NACIONAL,
        "tipo": TipoFeriado.FIXO,
        "data_feriado": date(2026, 12, 25),
        "ativo": True,
    }
    dados.update(alteracoes)
    return dados


def codigo_de(registro: dict[str, object]) -> UUID:
    """Lê o código público de um registro devolvido pelo service.

    Args:
        registro: Registro devolvido pelo service.

    Returns:
        O UUID do registro.
    """
    codigo = registro["codigo_uuid"]
    assert isinstance(codigo, UUID)
    return codigo


class ServicoFeriadoCalendarioTest(TestCase):
    """Base com o service."""

    def setUp(self) -> None:
        """Cria o service."""
        self.servico = ServicoFeriadoCalendario()

    def assert_recusa(
        self, dados: dict[str, object], codigo: str
    ) -> FeriadoCalendarioError:
        """Confere que o cadastro recusa os dados com o código esperado.

        Args:
            dados: Dados enviados ao cadastro.
            codigo: Código de erro esperado.

        Returns:
            O erro lançado.
        """
        with self.assertRaises(FeriadoCalendarioError) as contexto:
            self.servico.inserir(dados, MARIA)
        self.assertEqual(contexto.exception.codigo, codigo)
        return contexto.exception


class InserirTest(ServicoFeriadoCalendarioTest):
    """Regras do cadastro."""

    def test_cadastra_fixo_com_ano_1900_e_autoria(self) -> None:
        """Fixo guarda dia e mês no ano 1900; autoria vem do usuário."""
        criado = self.servico.inserir(dados_validos(nome="  Natal  "), MARIA)

        self.assertEqual(criado["nome"], "Natal")
        self.assertEqual(criado["data_feriado"], date(1900, 12, 25))
        self.assertEqual(criado["criado_por"], "Maria")
        self.assertEqual(criado["criado_rf"], "1234567")
        self.assertFalse(criado["possui_eventos"])
        self.assertNotIn("id", criado)
        self.assertTrue(
            FeriadoCalendario.objects.filter(codigo_uuid=codigo_de(criado))
        )

    def test_cadastra_movel_mantendo_o_ano(self) -> None:
        """Móvel guarda a data completa."""
        criado = self.servico.inserir(
            dados_validos(
                nome="Carnaval",
                tipo=TipoFeriado.MOVEL,
                data_feriado=date(2026, 2, 17),
            ),
            MARIA,
        )

        self.assertEqual(criado["data_feriado"], date(2026, 2, 17))

    def test_aceita_datetime_como_data(self) -> None:
        """Descarta a hora de um datetime recebido."""
        criado = self.servico.inserir(
            dados_validos(data_feriado=datetime(2026, 12, 25, 10, 30)),
            MARIA,
        )

        self.assertEqual(criado["data_feriado"], date(1900, 12, 25))

    def test_aceita_cadastro_inativo(self) -> None:
        """Situação falsa é valor informado, não campo ausente."""
        criado = self.servico.inserir(dados_validos(ativo=False), MARIA)

        self.assertFalse(criado["ativo"])

    def test_ignora_autoria_enviada_nos_dados(self) -> None:
        """Quem cadastrou vem do usuário do caso de uso, nunca dos dados."""
        criado = self.servico.inserir(
            dados_validos(criado_por="Forjado", criado_rf="0000000"), MARIA
        )

        self.assertEqual(criado["criado_por"], "Maria")
        self.assertEqual(criado["criado_rf"], "1234567")

    def test_cadastro_nao_cria_evento(self) -> None:
        """Cadastrar um tipo não cria evento nem vínculo."""
        self.servico.inserir(dados_validos(), MARIA)

        self.assertFalse(Evento.objects.exists())

    def test_exige_os_cinco_campos(self) -> None:
        """Nome, abrangência, tipo, data e situação são obrigatórios."""
        casos = {
            "nome": CODIGO_FERIADO_NOME_INVALIDO,
            "abrangencia": CODIGO_FERIADO_ABRANGENCIA_INVALIDA,
            "tipo": CODIGO_FERIADO_TIPO_INVALIDO,
            "data_feriado": CODIGO_FERIADO_DATA_INVALIDA,
            "ativo": CODIGO_FERIADO_SITUACAO_INVALIDA,
        }
        for campo, codigo in casos.items():
            with self.subTest(campo=campo):
                dados = dados_validos()
                del dados[campo]
                self.assert_recusa(dados, codigo)

    def test_recusa_valores_invalidos(self) -> None:
        """Valores fora do domínio são recusados com o código do campo."""
        casos: list[tuple[str, object, str]] = [
            ("nome", "   ", CODIGO_FERIADO_NOME_INVALIDO),
            ("nome", "x" * 51, CODIGO_FERIADO_NOME_INVALIDO),
            ("nome", 10, CODIGO_FERIADO_NOME_INVALIDO),
            ("abrangencia", 4, CODIGO_FERIADO_ABRANGENCIA_INVALIDA),
            ("abrangencia", True, CODIGO_FERIADO_ABRANGENCIA_INVALIDA),
            ("tipo", 3, CODIGO_FERIADO_TIPO_INVALIDO),
            ("data_feriado", "2026-12-25", CODIGO_FERIADO_DATA_INVALIDA),
            ("ativo", "sim", CODIGO_FERIADO_SITUACAO_INVALIDA),
        ]
        for campo, valor, codigo in casos:
            with self.subTest(campo=campo, valor=valor):
                self.assert_recusa(dados_validos(**{campo: valor}), codigo)
        self.assertFalse(Outbox.objects.exists())

    def test_fixo_nao_pode_ser_29_de_fevereiro(self) -> None:
        """Fixo repete todo ano, e 29/02 não existe em todos."""
        erro = self.assert_recusa(
            dados_validos(data_feriado=date(2028, 2, 29)),
            CODIGO_FERIADO_DATA_INVALIDA,
        )

        self.assertEqual(erro.mensagem, MENSAGEM_FERIADO_DATA_29_FEVEREIRO)

    def test_movel_pode_ser_29_de_fevereiro(self) -> None:
        """Móvel tem ano, então 29/02 de ano bissexto é válido."""
        criado = self.servico.inserir(
            dados_validos(
                nome="Movel bissexto",
                tipo=TipoFeriado.MOVEL,
                data_feriado=date(2028, 2, 29),
            ),
            MARIA,
        )

        self.assertEqual(criado["data_feriado"], date(2028, 2, 29))

    def test_recusa_nome_repetido(self) -> None:
        """Nome em uso por outro tipo não excluído é conflito."""
        criar_feriado("Natal")

        erro = self.assert_recusa(
            dados_validos(nome="NATAL"), CODIGO_FERIADO_NOME_DUPLICADO
        )

        self.assertIn("NATAL", str(erro.mensagem))

    def test_movel_repete_nome_em_outro_ano(self) -> None:
        """O mesmo móvel pode ser cadastrado em anos diferentes."""
        criar_feriado(
            "Carnaval", tipo=TipoFeriado.MOVEL, data_feriado=date(2026, 2, 17)
        )

        criado = self.servico.inserir(
            dados_validos(
                nome="Carnaval",
                tipo=TipoFeriado.MOVEL,
                data_feriado=date(2027, 2, 9),
            ),
            MARIA,
        )

        self.assertEqual(criado["nome"], "Carnaval")


class ConsultarTest(ServicoFeriadoCalendarioTest):
    """Regras da consulta pelo código e das listagens."""

    def test_obter_informa_vinculo_e_traz_inativo(self) -> None:
        """A consulta traz inativos e informa se há evento."""
        feriado = criar_feriado("Natal", ativo=False)
        vincular_evento(feriado)

        encontrado = self.servico.obter_por_uuid(str(feriado.codigo_uuid))

        self.assertFalse(encontrado["ativo"])
        self.assertTrue(encontrado["possui_eventos"])

    def test_obter_recusa_inexistente_e_excluido(self) -> None:
        """Código inexistente ou excluído não é encontrado."""
        excluido = criar_feriado("Finados", excluido=True)

        for codigo in (uuid4(), excluido.codigo_uuid):
            with (
                self.subTest(codigo=codigo),
                self.assertRaises(FeriadoCalendarioError) as contexto,
            ):
                self.servico.obter_por_uuid(codigo)

            self.assertEqual(
                contexto.exception.codigo, CODIGO_FERIADO_NAO_ENCONTRADO
            )

    def test_obter_recusa_codigo_que_nao_e_uuid(self) -> None:
        """O service valida o código sem depender da rota."""
        with self.assertRaises(FeriadoCalendarioError) as contexto:
            self.servico.obter_por_uuid("12")

        self.assertEqual(
            contexto.exception.codigo, CODIGO_FERIADO_UUID_INVALIDO
        )

    def test_listar_repassa_filtros(self) -> None:
        """A listagem aplica os filtros e a paginação."""
        criar_feriado("Natal")
        criar_feriado(
            "Aniversario de Sao Paulo",
            abrangencia=AbrangenciaFeriado.MUNICIPAL,
        )

        pagina = self.servico.listar(
            0, 10, nome="sao", abrangencia=AbrangenciaFeriado.MUNICIPAL
        )

        self.assertEqual(
            [item["nome"] for item in pagina["itens"]],
            ["Aniversario de Sao Paulo"],
        )

    def test_listar_ativos_para_outros_services(self) -> None:
        """O serviço interno só devolve ativos e não excluídos."""
        criar_feriado("Natal")
        criar_feriado("Inativo", ativo=False)
        criar_feriado("Excluido", excluido=True)

        ativos = self.servico.listar_ativos()

        self.assertEqual([item["nome"] for item in ativos], ["Natal"])


class AtualizarTest(ServicoFeriadoCalendarioTest):
    """Regras da alteração."""

    def test_altera_e_preserva_a_criacao(self) -> None:
        """Grava a autoria da alteração sem mudar a da criação."""
        criado = self.servico.inserir(dados_validos(), MARIA)

        alterado = self.servico.atualizar(
            codigo_de(criado),
            dados_validos(nome="Natal de Jesus", ativo=False),
            JOAO,
        )

        self.assertEqual(alterado["nome"], "Natal de Jesus")
        self.assertFalse(alterado["ativo"])
        self.assertEqual(alterado["criado_por"], "Maria")
        self.assertEqual(alterado["criado_em"], criado["criado_em"])
        self.assertEqual(alterado["alterado_por"], "Joao")
        self.assertEqual(alterado["alterado_rf"], "7654321")
        self.assertFalse(alterado["possui_eventos"])

    def test_mantem_o_proprio_nome(self) -> None:
        """Alterar sem mudar o nome não é nome repetido."""
        criado = self.servico.inserir(dados_validos(), MARIA)

        alterado = self.servico.atualizar(
            codigo_de(criado), dados_validos(ativo=False), JOAO
        )

        self.assertEqual(alterado["nome"], "Natal")

    def test_recusa_vinculado_mesmo_so_mudando_a_situacao(self) -> None:
        """Tipo com evento não pode ser alterado, nem a situação."""
        feriado = criar_feriado("Natal")
        vincular_evento(feriado)

        with self.assertRaises(FeriadoCalendarioError) as contexto:
            self.servico.atualizar(
                feriado.codigo_uuid, dados_validos(ativo=False), JOAO
            )

        self.assertEqual(
            contexto.exception.codigo, CODIGO_FERIADO_BLOQUEADO_POR_EVENTOS
        )
        self.assertIn("Natal", str(contexto.exception.mensagem))
        feriado.refresh_from_db()
        self.assertTrue(feriado.ativo)

    def test_recusa_inexistente(self) -> None:
        """Código inexistente não é encontrado."""
        with self.assertRaises(FeriadoCalendarioError) as contexto:
            self.servico.atualizar(uuid4(), dados_validos(), JOAO)

        self.assertEqual(
            contexto.exception.codigo, CODIGO_FERIADO_NAO_ENCONTRADO
        )

    def test_recusa_nome_de_outro_tipo(self) -> None:
        """Não pode assumir o nome de outro tipo de feriado."""
        criar_feriado("Natal")
        tiradentes = criar_feriado("Tiradentes")

        with self.assertRaises(FeriadoCalendarioError) as contexto:
            self.servico.atualizar(
                tiradentes.codigo_uuid, dados_validos(nome="Natal"), JOAO
            )

        self.assertEqual(
            contexto.exception.codigo, CODIGO_FERIADO_NOME_DUPLICADO
        )

    def test_recusa_dados_invalidos(self) -> None:
        """A alteração aplica as mesmas validações do cadastro."""
        feriado = criar_feriado("Natal")

        with self.assertRaises(FeriadoCalendarioError) as contexto:
            self.servico.atualizar(
                feriado.codigo_uuid, dados_validos(abrangencia=9), JOAO
            )

        self.assertEqual(
            contexto.exception.codigo, CODIGO_FERIADO_ABRANGENCIA_INVALIDA
        )


class ExcluirTest(ServicoFeriadoCalendarioTest):
    """Regras da exclusão lógica, individual e em lote."""

    def test_exclui_logicamente_preservando_a_linha(self) -> None:
        """A linha continua na base, marcada como excluída."""
        natal = criar_feriado("Natal")
        tiradentes = criar_feriado("Tiradentes")

        quantidade = self.servico.excluir(
            [natal.codigo_uuid, str(tiradentes.codigo_uuid)], JOAO
        )

        self.assertEqual(quantidade, 2)
        natal.refresh_from_db()
        self.assertTrue(natal.excluido)
        self.assertEqual(natal.alterado_por, "Joao")

    def test_codigos_repetidos_contam_uma_vez(self) -> None:
        """O mesmo código enviado duas vezes é excluído uma vez."""
        natal = criar_feriado("Natal")

        quantidade = self.servico.excluir(
            [natal.codigo_uuid, str(natal.codigo_uuid)], JOAO
        )

        self.assertEqual(quantidade, 1)

    def test_lote_com_recusa_nao_exclui_nenhum(self) -> None:
        """Tudo ou nada: um recusado impede o lote inteiro."""
        natal = criar_feriado("Natal")
        tiradentes = criar_feriado("Tiradentes")
        vincular_evento(tiradentes)

        with self.assertRaises(FeriadoCalendarioError) as contexto:
            self.servico.excluir(
                [natal.codigo_uuid, tiradentes.codigo_uuid, uuid4(), uuid4()],
                JOAO,
            )

        self.assertEqual(
            contexto.exception.codigo, CODIGO_FERIADO_EXCLUSAO_NAO_PERMITIDA
        )
        self.assertEqual(
            contexto.exception.mensagem,
            [
                MENSAGEM_FERIADO_EXCLUSAO_NAO_PERMITIDA,
                "O feriado 'Tiradentes' possui eventos vinculados e não "
                "pode ser alterado nem excluído.",
                MENSAGEM_FERIADO_SELECIONADO_NAO_ENCONTRADO,
            ],
        )
        natal.refresh_from_db()
        self.assertFalse(natal.excluido)

    def test_um_codigo_devolve_o_erro_do_proprio_registro(self) -> None:
        """Com um só código, o erro é o do registro, não o do lote."""
        natal = criar_feriado("Natal")
        vincular_evento(natal)

        with self.assertRaises(FeriadoCalendarioError) as conflito:
            self.servico.excluir([natal.codigo_uuid], JOAO)
        with self.assertRaises(FeriadoCalendarioError) as inexistente:
            self.servico.excluir([uuid4()], JOAO)

        self.assertEqual(
            conflito.exception.codigo, CODIGO_FERIADO_BLOQUEADO_POR_EVENTOS
        )
        self.assertEqual(
            inexistente.exception.codigo, CODIGO_FERIADO_NAO_ENCONTRADO
        )

    def test_recusa_selecao_vazia_ou_que_nao_e_lista(self) -> None:
        """É preciso informar ao menos um código, numa lista."""
        selecoes: tuple[object, ...] = ([], (), None, "abc")
        for selecao in selecoes:
            with (
                self.subTest(selecao=selecao),
                self.assertRaises(FeriadoCalendarioError) as contexto,
            ):
                self.servico.excluir(selecao, JOAO)

            self.assertEqual(
                contexto.exception.codigo, CODIGO_FERIADO_SELECAO_VAZIA
            )

    def test_recusa_codigo_que_nao_e_uuid(self) -> None:
        """O service valida os códigos sem depender do serializer."""
        natal = criar_feriado("Natal")

        with self.assertRaises(FeriadoCalendarioError) as contexto:
            self.servico.excluir([natal.codigo_uuid, True], JOAO)

        self.assertEqual(
            contexto.exception.codigo, CODIGO_FERIADO_UUID_INVALIDO
        )
        natal.refresh_from_db()
        self.assertFalse(natal.excluido)

    def test_codigo_ja_excluido_conta_como_inexistente(self) -> None:
        """Excluir de novo não repete a exclusão nem altera a auditoria."""
        natal = criar_feriado("Natal")
        self.servico.excluir([natal.codigo_uuid], JOAO)
        tiradentes = criar_feriado("Tiradentes")

        with self.assertRaises(FeriadoCalendarioError) as sozinho:
            self.servico.excluir([natal.codigo_uuid], OUTRO_USUARIO)
        with self.assertRaises(FeriadoCalendarioError) as lote:
            self.servico.excluir(
                [tiradentes.codigo_uuid, natal.codigo_uuid], OUTRO_USUARIO
            )

        self.assertEqual(
            sozinho.exception.codigo, CODIGO_FERIADO_NAO_ENCONTRADO
        )
        self.assertEqual(
            lote.exception.mensagem,
            [
                MENSAGEM_FERIADO_EXCLUSAO_NAO_PERMITIDA,
                MENSAGEM_FERIADO_SELECIONADO_NAO_ENCONTRADO,
            ],
        )
        natal.refresh_from_db()
        tiradentes.refresh_from_db()
        self.assertEqual(natal.alterado_por, "Joao")
        self.assertFalse(tiradentes.excluido)
