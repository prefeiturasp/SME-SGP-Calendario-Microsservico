"""Testes dos repositórios do app calendario."""

from datetime import UTC, date, datetime
from unittest.mock import MagicMock, create_autospec
from uuid import UUID, uuid4

from django.db import connection, models
from django.test import SimpleTestCase, TransactionTestCase
from django.test.utils import CaptureQueriesContext

from apps.calendario.models import Modalidade, TipoCalendario
from apps.calendario.repository import (
    RepositorioModalidade,
    RepositorioTipoCalendario,
)
from apps.core.auditoria import UsuarioAuditoria
from apps.core.models import AcaoOutbox, Outbox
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

    def test_listar_ordena_por_criacao_e_id_decrescentes(self) -> None:
        """Lista primeiro os mais recentes e desempata pelo maior ID."""
        data_antiga = datetime(2026, 1, 1, tzinfo=UTC)
        data_recente = datetime(2026, 2, 1, tzinfo=UTC)
        antigo = TipoCalendario.objects.create(
            ano_letivo=2026,
            nome="Calendário antigo",
            modalidade=self.modalidade,
            periodo=1,
            criado_em=data_antiga,
        )
        recente_menor_id = TipoCalendario.objects.create(
            ano_letivo=2027,
            nome="Calendário recente 1",
            modalidade=self.modalidade,
            periodo=1,
            criado_em=data_recente,
        )
        recente_maior_id = TipoCalendario.objects.create(
            ano_letivo=2028,
            nome="Calendário recente 2",
            modalidade=self.modalidade,
            periodo=1,
            criado_em=data_recente,
        )

        pagina = self.repositorio.listar(0, 10)

        self.assertEqual(
            [item["codigo_uuid"] for item in pagina["itens"]],
            [
                recente_maior_id.codigo_uuid,
                recente_menor_id.codigo_uuid,
                antigo.codigo_uuid,
            ],
        )

    def test_listar_filtra_ano_periodo_e_modalidades(self) -> None:
        """Combina os filtros usados pela consulta por abrangência."""
        outra_modalidade = Modalidade.objects.create(
            descricao="EJA",
            codigo_uuid=uuid4(),
        )
        esperado = TipoCalendario.objects.create(
            ano_letivo=2026,
            nome="Calendário permitido",
            modalidade=self.modalidade,
            periodo=1,
        )
        TipoCalendario.objects.create(
            ano_letivo=2025,
            nome="Outro ano",
            modalidade=self.modalidade,
            periodo=1,
        )
        TipoCalendario.objects.create(
            ano_letivo=2026,
            nome="Outra modalidade",
            modalidade=outra_modalidade,
            periodo=1,
        )
        TipoCalendario.objects.create(
            ano_letivo=2026,
            nome="Nome diferente",
            modalidade=self.modalidade,
            periodo=1,
        )

        modalidade_uuid = self.modalidade.codigo_uuid
        assert modalidade_uuid is not None
        pagina = self.repositorio.listar_por_filtros(
            0,
            10,
            2026,
            1,
            [modalidade_uuid],
            "PERMITIDO",
        )

        self.assertEqual(pagina["total_itens"], 1)
        self.assertEqual(
            pagina["itens"][0]["codigo_uuid"], esperado.codigo_uuid
        )

    def test_listar_por_abrangencia_respeita_modalidades_de_cada_ano(
        self,
    ) -> None:
        """Não combina a modalidade permitida com um ano diferente."""
        outra_modalidade = Modalidade.objects.create(
            descricao="EJA",
            codigo_uuid=uuid4(),
        )
        permitido_2025 = TipoCalendario.objects.create(
            ano_letivo=2025,
            nome="Fundamental 2025",
            modalidade=self.modalidade,
            periodo=1,
        )
        permitido_2026 = TipoCalendario.objects.create(
            ano_letivo=2026,
            nome="EJA 2026",
            modalidade=outra_modalidade,
            periodo=1,
        )
        TipoCalendario.objects.create(
            ano_letivo=2025,
            nome="EJA 2025",
            modalidade=outra_modalidade,
            periodo=1,
        )
        TipoCalendario.objects.create(
            ano_letivo=2026,
            nome="Fundamental 2026",
            modalidade=self.modalidade,
            periodo=1,
        )
        modalidade_uuid = self.modalidade.codigo_uuid
        outra_uuid = outra_modalidade.codigo_uuid
        assert modalidade_uuid is not None
        assert outra_uuid is not None

        pagina = self.repositorio.listar_por_abrangencia(
            0,
            10,
            {2025: [modalidade_uuid], 2026: [outra_uuid]},
            None,
        )

        self.assertEqual(pagina["total_itens"], 2)
        self.assertEqual(
            {item["codigo_uuid"] for item in pagina["itens"]},
            {permitido_2025.codigo_uuid, permitido_2026.codigo_uuid},
        )

    def test_busca_por_nome_com_ano_letivo(self) -> None:
        """Encontra pela descrição composta quando solicitado."""
        esperado = TipoCalendario.objects.create(
            ano_letivo=2026,
            nome="Calendário anual",
            modalidade=self.modalidade,
            periodo=1,
        )
        TipoCalendario.objects.create(
            ano_letivo=2025,
            nome="Calendário anual",
            modalidade=self.modalidade,
            periodo=1,
        )

        pagina = self.repositorio.listar_por_busca(
            0,
            10,
            None,
            None,
            None,
            "2026",
            True,
        )

        self.assertEqual(pagina["total_itens"], 1)
        self.assertEqual(
            pagina["itens"][0]["codigo_uuid"], esperado.codigo_uuid
        )

    def test_filtro_de_nome_simples_nao_considera_ano_letivo(self) -> None:
        """Preserva a busca simples usada fora do endpoint de abrangência."""
        TipoCalendario.objects.create(
            ano_letivo=2026,
            nome="Calendário anual",
            modalidade=self.modalidade,
            periodo=1,
        )

        pagina = self.repositorio.listar_por_busca(
            0,
            10,
            None,
            None,
            None,
            "2026",
        )

        self.assertEqual(pagina["total_itens"], 0)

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

    def test_outbox_inclui_campos_nulos_e_relacionamentos(self) -> None:
        """Serializa o estado completo com nulos e chaves relacionadas."""
        criado = self.repositorio.inserir(
            {
                "ano_letivo": 2027,
                "nome": "Calendário 2027",
                "modalidade": self.modalidade,
                "periodo": 1,
                "semestre": None,
            },
            self.usuario,
        )

        mensagem = Outbox.objects.get(acao=AcaoOutbox.INSERIR)

        self.assertEqual(mensagem.payload["id"], mensagem.registro_id)
        self.assertEqual(
            mensagem.payload["codigo_uuid"],
            str(criado["codigo_uuid"]),
        )
        self.assertEqual(
            mensagem.payload["modalidade_codigo_uuid"],
            str(self.modalidade.codigo_uuid),
        )
        self.assertEqual(mensagem.payload["modalidade_id"], self.modalidade.id)
        self.assertIsNone(mensagem.payload["semestre"])

    def test_outbox_preserva_relacionamento_nulo_como_id_nulo(self) -> None:
        """Serializa como nulo o ID de um relacionamento ausente."""
        self.repositorio.inserir(
            {
                "ano_letivo": 2027,
                "nome": "Calendário sem modalidade",
                "modalidade": None,
                "periodo": 1,
            },
            self.usuario,
        )

        mensagem = Outbox.objects.get(acao=AcaoOutbox.INSERIR)

        self.assertIsNone(mensagem.payload["modalidade_id"])
        self.assertIsNone(mensagem.payload["modalidade_codigo_uuid"])

    def test_outbox_preserva_id_quando_uuid_relacionado_esta_nulo(
        self,
    ) -> None:
        """Preserva o ID quando o UUID do registro relacionado está nulo."""
        modalidade = Modalidade.objects.create(
            descricao="Sem UUID",
            codigo_uuid=None,
        )
        self.repositorio.inserir(
            {
                "ano_letivo": 2027,
                "nome": "Calendário com modalidade legada",
                "modalidade": modalidade,
                "periodo": 1,
            },
            self.usuario,
        )

        mensagem = Outbox.objects.get(acao=AcaoOutbox.INSERIR)

        self.assertEqual(mensagem.payload["modalidade_id"], modalidade.id)
        self.assertIsNone(mensagem.payload["modalidade_codigo_uuid"])

    def test_outbox_obtem_relacionamentos_em_uma_consulta(self) -> None:
        """Obtém o registro e os UUIDs relacionados sem consultas N+1."""
        calendario = TipoCalendario.objects.create(
            ano_letivo=2027,
            nome="Calendário 2027",
            modalidade=self.modalidade,
            periodo=1,
        )

        with CaptureQueriesContext(connection) as consultas:
            estado = self.repositorio.repositorio_outbox._obter_estado_payload(
                TipoCalendario,
                calendario.pk,
            )

        self.assertEqual(len(consultas), 1)
        self.assertEqual(
            estado["modalidade_codigo_uuid"],
            self.modalidade.codigo_uuid,
        )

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
            modalidades_pedagogicas=[3],
            exigir_semestre=True,
        )
        codigo_uuid = modalidade.codigo_uuid
        assert isinstance(codigo_uuid, UUID)

        resultado = self.repositorio.obter_por_uuid(codigo_uuid)

        self.assertEqual(resultado["id"], modalidade.id)
        self.assertEqual(resultado["descricao"], "EJA")
        self.assertEqual(resultado["modalidades_pedagogicas"], [3])
        self.assertIs(resultado["exigir_semestre"], True)

    def test_lista_por_modalidades_pedagogicas_com_intersecao(self) -> None:
        """Filtra arrays com interseção e ordena pelo identificador."""
        gerenciador = MagicMock()
        registros = gerenciador.filter.return_value.order_by.return_value
        registros.values.return_value = [
            {"id": 1, "modalidades_pedagogicas": [5, 6]}
        ]
        self.repositorio.gerenciador = gerenciador

        resultado = self.repositorio.listar_por_modalidades_pedagogicas([5, 6])

        self.assertEqual(
            resultado,
            [{"id": 1, "modalidades_pedagogicas": [5, 6]}],
        )
        gerenciador.filter.assert_called_once_with(
            modalidades_pedagogicas__overlap=[5, 6]
        )
        gerenciador.filter.return_value.order_by.assert_called_once_with("id")

    def test_lista_vazia_sem_consultar_banco(self) -> None:
        """Não monta consulta quando nenhum código foi informado."""
        gerenciador = MagicMock()
        self.repositorio.gerenciador = gerenciador

        resultado = self.repositorio.listar_por_modalidades_pedagogicas([])

        self.assertEqual(resultado, [])
        gerenciador.filter.assert_not_called()
