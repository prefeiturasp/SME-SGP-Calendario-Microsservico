"""Testes do repositório base compartilhado."""

from typing import cast
from unittest.mock import MagicMock, patch
from uuid import UUID, uuid4

from django.db import IntegrityError, connection, models
from django.test import TransactionTestCase
from django.test.utils import CaptureQueriesContext

from apps.core.auditoria import UsuarioAuditoria
from apps.core.models import AcaoOutbox, ModeloBase, Outbox
from apps.core.repository import RepositorioBase


class RegistroTeste(ModeloBase):
    """Entidade concreta usada para validar o repositório base."""

    nome = models.CharField(max_length=100)

    class Meta:
        """Configura o model somente para a suíte de testes."""

        app_label = "core"


class TestRepositorioBase(TransactionTestCase):
    """Valida as operações comuns de persistência."""

    @classmethod
    def setUpClass(cls) -> None:
        """Cria a tabela do model exclusivo desta suíte."""
        super().setUpClass()
        with connection.schema_editor() as editor:
            editor.create_model(RegistroTeste)

    @classmethod
    def tearDownClass(cls) -> None:
        """Remove a tabela do model exclusivo desta suíte."""
        with connection.schema_editor() as editor:
            editor.delete_model(RegistroTeste)
        super().tearDownClass()

    def setUp(self) -> None:
        """Cria o repositório e o usuário usados em cada teste."""
        self.repositorio = RepositorioBase(RegistroTeste)
        self.usuario = UsuarioAuditoria(nome="Maria", rf="1234567")

    def test_inserir_aplica_auditoria_de_criacao(self) -> None:
        """Persiste os dados e a autoria da criação."""
        codigo_uuid = uuid4()
        registro = self.repositorio.inserir(
            {"nome": "Evento", "codigo_uuid": codigo_uuid},
            self.usuario,
        )

        self.assertEqual(registro["nome"], "Evento")
        self.assertEqual(registro["codigo_uuid"], codigo_uuid)
        self.assertEqual(registro["criado_por"], "Maria")
        self.assertEqual(registro["criado_rf"], "1234567")
        self.assertFalse(registro["excluido"])

    def test_inserir_grava_outbox_com_estado_completo(self) -> None:
        """Grava a inclusão e o estado persistido na mesma operação."""
        registro = self.repositorio.inserir({"nome": "Evento"})

        mensagem = Outbox.objects.get()

        self.assertEqual(mensagem.tabela, RegistroTeste._meta.db_table)
        self.assertEqual(mensagem.registro_id, registro["id"])
        self.assertEqual(mensagem.codigo_uuid, registro["codigo_uuid"])
        self.assertEqual(mensagem.acao, AcaoOutbox.INSERIR)
        self.assertEqual(mensagem.sequencia, 1)
        self.assertEqual(mensagem.versao_payload, 1)
        self.assertEqual(mensagem.payload["id"], registro["id"])
        self.assertEqual(mensagem.payload["nome"], "Evento")
        self.assertEqual(
            mensagem.payload["codigo_uuid"],
            str(registro["codigo_uuid"]),
        )

    @patch("apps.core.repository.publicar_outbox_apos_commit")
    def test_inserir_registra_publicacao_da_outbox_apos_commit(
        self, publicar_apos_commit: MagicMock
    ) -> None:
        """Registra o identificador persistido para publicar após o commit."""
        self.repositorio.inserir({"nome": "Evento"})

        mensagem = Outbox.objects.get()
        publicar_apos_commit.assert_called_once_with(
            mensagem.transaction_id,
            self.repositorio.repositorio_outbox,
        )

    def test_falha_da_outbox_desfaz_insercao(self) -> None:
        """Reverte o registro quando a mensagem não pode ser persistida."""
        with (
            patch.object(
                self.repositorio.repositorio_outbox,
                "inserir_registro",
                side_effect=RuntimeError("falha na outbox"),
            ),
            self.assertRaises(RuntimeError),
        ):
            self.repositorio.inserir({"nome": "Evento"})

        self.assertFalse(RegistroTeste._default_manager.exists())
        self.assertFalse(Outbox.objects.exists())

    def test_codigo_uuid_nao_pode_ser_repetido(self) -> None:
        """Rejeita dois registros com o mesmo UUID informado."""
        codigo_uuid = uuid4()
        self.repositorio.inserir(
            {"nome": "Primeiro", "codigo_uuid": codigo_uuid}
        )

        with self.assertRaises(IntegrityError):
            self.repositorio.inserir(
                {"nome": "Segundo", "codigo_uuid": codigo_uuid}
            )

    def test_obter_por_id_retorna_registro_ativo(self) -> None:
        """Consulta um registro ativo pelo identificador."""
        registro = self.repositorio.inserir({"nome": "Evento"})

        encontrado = self.repositorio.obter_por_id(registro["id"])

        self.assertEqual(encontrado, registro)

    def test_obter_por_id_rejeita_registro_excluido(self) -> None:
        """Não retorna um registro excluído logicamente."""
        registro = self.repositorio.inserir({"nome": "Evento"})
        self.repositorio.excluir([registro["id"]])

        with self.assertRaises(RegistroTeste.DoesNotExist):
            self.repositorio.obter_por_id(registro["id"])

    def test_obter_por_uuid_retorna_registro_ativo(self) -> None:
        """Consulta um registro ativo pelo UUID público."""
        registro = self.repositorio.inserir({"nome": "Evento"})

        encontrado = self.repositorio.obter_por_uuid(
            cast(UUID, registro["codigo_uuid"])
        )

        self.assertEqual(encontrado, registro)

    def test_listar_retorna_pagina_somente_com_registros_ativos(self) -> None:
        """Pagina registros ativos e informa o total antes do recorte."""
        self.repositorio.inserir({"nome": "Primeiro"})
        self.repositorio.inserir({"nome": "Segundo"})
        terceiro = self.repositorio.inserir({"nome": "Terceiro"})
        excluido = self.repositorio.inserir({"nome": "Excluído"})
        self.repositorio.excluir([excluido["id"]])

        resposta = self.repositorio.listar(
            pagina_atual=1,
            tamanho_pagina=2,
        )

        self.assertEqual(
            [registro["id"] for registro in resposta["itens"]],
            [terceiro["id"]],
        )
        self.assertEqual(resposta["tamanho_pagina"], 2)
        self.assertEqual(resposta["total_itens"], 3)
        self.assertEqual(resposta["pagina_atual"], 1)

    def test_listar_rejeita_parametros_negativos(self) -> None:
        """Rejeita página ou tamanho menores que zero."""
        with self.assertRaises(ValueError):
            self.repositorio.listar(pagina_atual=-1, tamanho_pagina=10)

        with self.assertRaises(ValueError):
            self.repositorio.listar(pagina_atual=0, tamanho_pagina=-1)

    def test_atualizar_aplica_dados_e_auditoria(self) -> None:
        """Atualiza o registro ativo e identifica o responsável."""
        registro = self.repositorio.inserir({"nome": "Anterior"})

        atualizado = self.repositorio.atualizar(
            registro["id"],
            {"nome": "Atualizado"},
            self.usuario,
        )

        self.assertEqual(atualizado["nome"], "Atualizado")
        self.assertEqual(atualizado["alterado_por"], "Maria")
        self.assertEqual(atualizado["alterado_rf"], "1234567")
        self.assertIsNotNone(atualizado["alterado_em"])

    def test_atualizar_grava_nova_sequencia_na_outbox(self) -> None:
        """Grava a alteração com o estado atualizado e nova sequência."""
        registro = self.repositorio.inserir({"nome": "Anterior"})

        self.repositorio.atualizar(
            registro["id"],
            {"nome": "Atualizado"},
            self.usuario,
        )

        mensagens = list(Outbox.objects.order_by("sequencia"))
        self.assertEqual(len(mensagens), 2)
        self.assertEqual(mensagens[1].acao, AcaoOutbox.ALTERAR)
        self.assertEqual(mensagens[1].sequencia, 2)
        self.assertEqual(mensagens[1].payload["nome"], "Atualizado")
        self.assertEqual(mensagens[1].payload["alterado_por"], "Maria")

    def test_atualizar_nao_regrava_a_criacao(self) -> None:
        """Grava só os campos enviados e a autoria da alteração.

        Regravar ``criado_em`` em coluna ``timestamp`` sem fuso desloca a
        data de criação pelo fuso horário a cada alteração.
        """
        registro = self.repositorio.inserir({"nome": "Anterior"})

        with CaptureQueriesContext(connection) as consultas:
            self.repositorio.atualizar(
                registro["id"], {"nome": "Atualizado"}, self.usuario
            )

        alteracoes = [
            consulta["sql"]
            for consulta in consultas.captured_queries
            if consulta["sql"].upper().startswith("UPDATE")
        ]
        self.assertEqual(len(alteracoes), 1)
        self.assertNotIn("criado_em", alteracoes[0])
        self.assertIn("alterado_em", alteracoes[0])

    def test_atualizar_rejeita_registro_excluido(self) -> None:
        """Não permite atualizar um registro excluído logicamente."""
        registro = self.repositorio.inserir({"nome": "Evento"})
        self.repositorio.excluir([registro["id"]])

        with self.assertRaises(RegistroTeste.DoesNotExist):
            self.repositorio.atualizar(
                registro["id"],
                {"nome": "Atualizado"},
            )

    def test_atualizar_por_uuid_aplica_dados_e_auditoria(self) -> None:
        """Atualiza pelo UUID e identifica o responsável."""
        registro = self.repositorio.inserir({"nome": "Anterior"})

        atualizado = self.repositorio.atualizar_por_uuid(
            cast(UUID, registro["codigo_uuid"]),
            {"nome": "Atualizado"},
            self.usuario,
        )

        self.assertEqual(atualizado["nome"], "Atualizado")
        self.assertEqual(atualizado["alterado_por"], "Maria")
        self.assertEqual(atualizado["alterado_rf"], "1234567")

    def test_excluir_atualiza_lista_de_registros(self) -> None:
        """Marca os registros ativos e retorna a quantidade afetada."""
        primeiro = self.repositorio.inserir({"nome": "Primeiro"})
        segundo = self.repositorio.inserir({"nome": "Segundo"})

        quantidade = self.repositorio.excluir(
            [primeiro["id"], segundo["id"]],
            self.usuario,
        )

        self.assertEqual(quantidade, 2)
        registros = RegistroTeste._default_manager.order_by("id")
        self.assertTrue(all(registro.excluido for registro in registros))
        self.assertTrue(
            all(registro.alterado_por == "Maria" for registro in registros)
        )

    def test_excluir_por_uuids_atualiza_lista_de_registros(self) -> None:
        """Marca pelos UUIDs os registros ativos e informa a quantidade."""
        primeiro = self.repositorio.inserir({"nome": "Primeiro"})
        segundo = self.repositorio.inserir({"nome": "Segundo"})

        quantidade = self.repositorio.excluir_por_uuids(
            [
                cast(UUID, primeiro["codigo_uuid"]),
                cast(UUID, segundo["codigo_uuid"]),
            ],
            self.usuario,
        )

        self.assertEqual(quantidade, 2)
        registros = RegistroTeste._default_manager.order_by("id")
        self.assertTrue(all(registro.excluido for registro in registros))
        exclusoes = Outbox.objects.filter(acao=AcaoOutbox.EXCLUIR)
        self.assertEqual(exclusoes.count(), 2)
        self.assertTrue(
            all(mensagem.payload["excluido"] for mensagem in exclusoes)
        )
