"""Testes dos repositórios do app calendario."""

from datetime import date
from unittest.mock import create_autospec
from uuid import UUID, uuid4

from django.db import models
from django.test import SimpleTestCase, TransactionTestCase

from apps.calendario.models import Modalidade, TipoCalendario
from apps.calendario.repository import (
    RepositorioModalidade,
    RepositorioTipoCalendario,
)
from apps.core.auditoria import UsuarioAuditoria
from apps.core.repository import RepositorioBase
from apps.eventos.models import Evento, EventoTipo


class TestRepositorioTipoCalendario(TransactionTestCase):
    """Valida o CRUD persistente de tipos de calendário."""

    def setUp(self) -> None:
        """Cria dependências usadas nos testes."""
        self.repositorio = RepositorioTipoCalendario()
        self.usuario = UsuarioAuditoria(nome="Maria", rf="1234567")
        self.modalidade = Modalidade.objects.create(
            descricao="Fundamental",
            codigo_uuid=uuid4(),
        )

    def test_herda_repositorio_base_com_modelo_configurado(self) -> None:
        """Reutiliza as operações comuns com o model correto."""
        self.assertIsInstance(self.repositorio, RepositorioBase)
        self.assertIs(self.repositorio.modelo, TipoCalendario)

    def test_executa_crud_herdado(self) -> None:
        """Inclui, consulta, lista, altera e exclui logicamente."""
        criado = self.repositorio.inserir(
            {
                "ano_letivo": 2027,
                "nome": "Calendário 2027",
                "modalidade": self.modalidade,
                "periodo": 1,
            },
            self.usuario,
        )
        codigo_uuid = criado["codigo_uuid"]
        assert isinstance(codigo_uuid, UUID)

        encontrado = self.repositorio.obter_por_uuid(codigo_uuid)
        pagina = self.repositorio.listar(0, 10)
        atualizado = self.repositorio.atualizar_por_uuid(
            codigo_uuid,
            {"nome": "Calendário atualizado"},
            self.usuario,
        )
        quantidade = self.repositorio.excluir_por_uuids(
            [codigo_uuid],
            self.usuario,
        )

        self.assertEqual(encontrado["nome"], "Calendário 2027")
        self.assertNotIn("id", encontrado)
        self.assertEqual(
            encontrado["modalidade_codigo_uuid"],
            self.modalidade.codigo_uuid,
        )
        self.assertFalse(encontrado["possui_eventos"])
        self.assertEqual(pagina["total_itens"], 1)
        self.assertEqual(atualizado["nome"], "Calendário atualizado")
        self.assertEqual(quantidade, 1)
        registro_excluido = TipoCalendario.objects.get(codigo_uuid=codigo_uuid)
        self.assertTrue(registro_excluido.situacao)
        with self.assertRaises(TipoCalendario.DoesNotExist):
            self.repositorio.obter_por_uuid(codigo_uuid)

    def test_exclui_por_lista_de_uuids(self) -> None:
        """Marca como excluídos somente os tipos informados."""
        primeiro = TipoCalendario.objects.create(
            ano_letivo=2027,
            nome="Calendário 2027",
            modalidade=self.modalidade,
            periodo=1,
        )
        segundo = TipoCalendario.objects.create(
            ano_letivo=2028,
            nome="Calendário 2028",
            modalidade=self.modalidade,
            periodo=1,
        )

        quantidade = self.repositorio.excluir_por_uuids(
            [primeiro.codigo_uuid], self.usuario
        )

        self.assertEqual(quantidade, 1)
        primeiro.refresh_from_db()
        segundo.refresh_from_db()
        self.assertTrue(primeiro.excluido)
        self.assertFalse(segundo.excluido)

    def test_existe_com_nome_ignora_caixa_espacos_e_excluidos(self) -> None:
        """Compara o nome normalizado somente entre registros ativos."""
        TipoCalendario.objects.create(
            ano_letivo=2027,
            nome="  Calendário 2027  ",
            modalidade=self.modalidade,
            periodo=1,
        )
        TipoCalendario.objects.create(
            ano_letivo=2026,
            nome="Calendário excluído",
            modalidade=self.modalidade,
            periodo=1,
            excluido=True,
        )

        self.assertTrue(
            self.repositorio.existe_com_nome("  CALENDÁRIO 2027  ")
        )
        self.assertFalse(
            self.repositorio.existe_com_nome("Calendário excluído")
        )

    def test_existe_com_nome_desconsidera_registro_informado(self) -> None:
        """Ignora o próprio registro durante a verificação de edição."""
        registro = TipoCalendario.objects.create(
            ano_letivo=2027,
            nome="Calendário 2027",
            modalidade=self.modalidade,
            periodo=1,
        )

        resultado = self.repositorio.existe_com_nome(
            "Calendário 2027",
            registro.codigo_uuid,
        )

        self.assertFalse(resultado)

    def test_possui_eventos_respeita_relacao_atual_inclusive_excluidos(
        self,
    ) -> None:
        """Considera também os eventos excluídos do calendário."""
        calendario = TipoCalendario.objects.create(
            ano_letivo=2026,
            nome="Calendário com evento",
            modalidade=self.modalidade,
            periodo=1,
        )
        self.assertFalse(
            self.repositorio.possui_eventos(calendario.codigo_uuid)
        )
        tipo = EventoTipo.objects.create(
            descricao="Feriado",
            local_ocorrencia=3,
            tipo_data=1,
            letivo=1,
            codigo=4,
        )
        Evento.objects.create(
            tipo_calendario=calendario,
            tipo_evento=tipo,
            nome="Evento excluído",
            data_inicio=date(2026, 5, 1),
            letivo="1",
            excluido=True,
        )
        self.assertTrue(
            self.repositorio.possui_eventos(calendario.codigo_uuid)
        )


class TestRepositorioTipoCalendarioEventos(SimpleTestCase):
    """Valida a consulta ORM de eventos vinculados ao tipo."""

    def test_possui_eventos_inclui_registros_excluidos(self) -> None:
        """Não adiciona filtro de exclusão lógica aos eventos."""
        repositorio = RepositorioTipoCalendario()
        gerenciador = create_autospec(models.Manager, instance=True)
        registros = gerenciador.filter.return_value
        registros.exists.return_value = True
        repositorio.gerenciador = gerenciador

        codigo_uuid = uuid4()
        resultado = repositorio.possui_eventos(codigo_uuid)

        self.assertTrue(resultado)
        gerenciador.filter.assert_called_once_with(
            codigo_uuid=codigo_uuid,
            evento__isnull=False,
        )
        registros.exists.assert_called_once_with()


class TestRepositorioModalidade(TransactionTestCase):
    """Valida a listagem paginada de modalidades."""

    def setUp(self) -> None:
        """Cria o repositório usado nos testes."""
        self.repositorio = RepositorioModalidade()

    def test_listar_retorna_pagina_ordenada(self) -> None:
        """Retorna o recorte e os metadados da paginação."""
        Modalidade.objects.create(descricao="Primeira", codigo_uuid=uuid4())
        Modalidade.objects.create(descricao="Segunda", codigo_uuid=uuid4())
        terceira = Modalidade.objects.create(
            descricao="Terceira",
            codigo_uuid=uuid4(),
        )

        resposta = self.repositorio.listar(1, 2)

        self.assertEqual(
            [registro["codigo_uuid"] for registro in resposta["itens"]],
            [terceira.codigo_uuid],
        )
        self.assertEqual(resposta["tamanho_pagina"], 2)
        self.assertEqual(resposta["total_itens"], 3)
        self.assertEqual(resposta["pagina_atual"], 1)

    def test_listar_rejeita_parametros_negativos(self) -> None:
        """Rejeita página ou tamanho menores que zero."""
        with self.assertRaises(ValueError):
            self.repositorio.listar(-1, 10)

        with self.assertRaises(ValueError):
            self.repositorio.listar(0, -1)

    def test_obter_por_uuid_retorna_dicionario(self) -> None:
        """Retorna os dados da modalidade identificada."""
        modalidade = Modalidade.objects.create(
            descricao="EJA",
            codigo_uuid=uuid4(),
        )
        codigo_uuid = modalidade.codigo_uuid
        assert isinstance(codigo_uuid, UUID)

        resultado = self.repositorio.obter_por_uuid(codigo_uuid)

        self.assertEqual(resultado["id"], modalidade.id)
        self.assertEqual(resultado["descricao"], "EJA")
