"""Testes do repository do app eventos."""

from uuid import uuid4

from django.core.exceptions import ObjectDoesNotExist
from django.test import SimpleTestCase, TestCase

from apps.calendario.models import Modalidade, TipoCalendario
from apps.core.auditoria import SISTEMA, UsuarioAuditoria
from apps.core.constants import (
    CodigoTipoEvento,
    EventoLetivo,
    LocalOcorrencia,
    TipoData,
)
from apps.core.repository import RepositorioBase
from apps.eventos.models import Evento, EventoTipo
from apps.eventos.repository import (
    CAMPOS_PUBLICOS_TIPO_EVENTO,
    RepositorioTipoEvento,
)


def _dados_tipo(**extras: object) -> dict[str, object]:
    """Monta os campos obrigatórios de um tipo de evento."""
    dados: dict[str, object] = {
        "descricao": "Reunião",
        "local_ocorrencia": LocalOcorrencia.UE.value,
        "tipo_data": TipoData.UNICO.value,
        "letivo": EventoLetivo.SIM.value,
        "concomitancia": True,
        "dependencia": False,
        "ativo": True,
        "codigo": CodigoTipoEvento.SEM_ATRIBUICAO.value,
    }
    dados.update(extras)
    return dados


def _criar_evento(tipo: EventoTipo, **extras: object) -> Evento:
    """Cria um evento vinculado ao tipo informado."""
    modalidade = Modalidade.objects.create(
        descricao="Fundamental", codigo_uuid=uuid4()
    )
    calendario = TipoCalendario.objects.create(
        ano_letivo=2026, nome="Anual", modalidade=modalidade
    )
    dados: dict[str, object] = {
        "nome": "Evento",
        "data_inicio": "2026-03-01",
        "letivo": "2026",
        "tipo_calendario": calendario,
        "tipo_evento": tipo,
    }
    dados.update(extras)
    return Evento.objects.create(**dados)


class TestRepositorioTipoEventoConfiguracao(SimpleTestCase):
    """Valida a configuração do repositório."""

    def test_herda_repositorio_base_com_modelo_configurado(self) -> None:
        """Reutiliza as operações comuns com o model correto."""
        repositorio = RepositorioTipoEvento()

        self.assertIsInstance(repositorio, RepositorioBase)
        self.assertIs(repositorio.modelo, EventoTipo)


class RepositorioTestCase(TestCase):
    """Base com o repositório e um criador de tipos."""

    def setUp(self) -> None:
        """Instancia o repositório."""
        self.repositorio = RepositorioTipoEvento()
        self.usuario = UsuarioAuditoria(nome="Maria", rf="1234567")

    @staticmethod
    def criar_tipo(**extras: object) -> EventoTipo:
        """Cria um tipo de evento persistido."""
        return EventoTipo.objects.create(**_dados_tipo(**extras))


class TestListarComFiltros(RepositorioTestCase):
    """Valida a listagem paginada e filtrada."""

    def test_rejeita_parametros_negativos(self) -> None:
        """Lança ValueError para página ou tamanho negativos."""
        for pagina, tamanho in ((-1, 10), (0, -1)):
            with (
                self.subTest(pagina=pagina, tamanho=tamanho),
                self.assertRaises(ValueError),
            ):
                self.repositorio.listar_com_filtros(pagina, tamanho, {})

    def test_lista_vazia(self) -> None:
        """Devolve página vazia sem registros."""
        resposta = self.repositorio.listar_com_filtros(0, 10, {})

        self.assertEqual(
            resposta,
            {
                "itens": [],
                "tamanho_pagina": 10,
                "total_itens": 0,
                "pagina_atual": 0,
            },
        )

    def test_expoe_apenas_campos_publicos_com_possui_eventos(self) -> None:
        """Não vaza campos internos como excluido e codigo."""
        tipo = self.criar_tipo()
        _criar_evento(tipo)

        item = self.repositorio.listar_com_filtros(0, 10, {})["itens"][0]

        self.assertEqual(set(item), set(CAMPOS_PUBLICOS_TIPO_EVENTO))
        self.assertTrue(item["possui_eventos"])

    def test_ignora_excluidos(self) -> None:
        """Não lista tipos excluídos logicamente."""
        self.criar_tipo(descricao="Ativo")
        self.criar_tipo(descricao="Excluído", excluido=True)

        resposta = self.repositorio.listar_com_filtros(0, 10, {})

        self.assertEqual(resposta["total_itens"], 1)
        self.assertEqual(resposta["itens"][0]["descricao"], "Ativo")

    def test_pagina_ordenando_por_id(self) -> None:
        """Respeita a ordem de criação e o deslocamento da página."""
        for indice in range(5):
            self.criar_tipo(descricao=f"Tipo {indice}")

        pagina_0 = self.repositorio.listar_com_filtros(0, 2, {})
        pagina_2 = self.repositorio.listar_com_filtros(2, 2, {})

        self.assertEqual(pagina_0["total_itens"], 5)
        self.assertEqual(
            [i["descricao"] for i in pagina_0["itens"]], ["Tipo 0", "Tipo 1"]
        )
        self.assertEqual(
            [i["descricao"] for i in pagina_2["itens"]], ["Tipo 4"]
        )
        self.assertEqual(pagina_2["pagina_atual"], 2)

    def test_filtra_por_descricao_parcial(self) -> None:
        """Aplica icontains na descrição."""
        self.criar_tipo(descricao="Reunião Pedagógica")
        self.criar_tipo(descricao="Feriado")

        resposta = self.repositorio.listar_com_filtros(
            0, 10, {"descricao__icontains": "REUNI"}
        )

        self.assertEqual(
            [i["descricao"] for i in resposta["itens"]], ["Reunião Pedagógica"]
        )

    def test_filtra_por_letivo_e_local(self) -> None:
        """Combina os filtros de letivo e local de ocorrência."""
        self.criar_tipo(descricao="A", letivo=1, local_ocorrencia=1)
        self.criar_tipo(descricao="B", letivo=2, local_ocorrencia=1)
        self.criar_tipo(descricao="C", letivo=1, local_ocorrencia=2)

        resposta = self.repositorio.listar_com_filtros(
            0, 10, {"letivo": 1, "local_ocorrencia": 2}
        )

        self.assertEqual([i["descricao"] for i in resposta["itens"]], ["C"])

    def test_possui_eventos_falso_sem_evento(self) -> None:
        """Marca possui_eventos como falso quando não há eventos."""
        self.criar_tipo()

        item = self.repositorio.listar_com_filtros(0, 10, {})["itens"][0]

        self.assertFalse(item["possui_eventos"])


class TestObterPorUuid(RepositorioTestCase):
    """Valida a consulta por UUID público."""

    def test_obtem_por_uuid(self) -> None:
        """Devolve os campos públicos do tipo."""
        tipo = self.criar_tipo(descricao="Reunião")

        item = self.repositorio.obter_por_uuid(tipo.codigo_uuid)

        self.assertEqual(item["descricao"], "Reunião")
        self.assertEqual(item["codigo_uuid"], tipo.codigo_uuid)
        self.assertEqual(set(item), set(CAMPOS_PUBLICOS_TIPO_EVENTO))

    def test_aceita_uuid_como_texto(self) -> None:
        """Aceita o UUID em formato string."""
        tipo = self.criar_tipo()

        item = self.repositorio.obter_por_uuid(str(tipo.codigo_uuid))

        self.assertEqual(item["codigo_uuid"], tipo.codigo_uuid)

    def test_inexistente(self) -> None:
        """Lança ObjectDoesNotExist para UUID desconhecido."""
        with self.assertRaises(ObjectDoesNotExist):
            self.repositorio.obter_por_uuid(uuid4())

    def test_excluido(self) -> None:
        """Trata o registro excluído como inexistente."""
        tipo = self.criar_tipo(excluido=True)

        with self.assertRaises(ObjectDoesNotExist):
            self.repositorio.obter_por_uuid(tipo.codigo_uuid)


class TestInserirDevolvePorUuid(RepositorioTestCase):
    """Valida a inserção com retorno enriquecido."""

    def test_insere_com_auditoria_do_usuario(self) -> None:
        """Grava os dados e a autoria da criação."""
        item = self.repositorio.inserir_devolve_por_uuid(
            _dados_tipo(descricao="Novo"), self.usuario
        )

        self.assertEqual(item["descricao"], "Novo")
        self.assertEqual(item["criado_por"], "Maria")
        self.assertEqual(item["criado_rf"], "1234567")
        self.assertFalse(item["possui_eventos"])
        self.assertTrue(EventoTipo.objects.filter(descricao="Novo").exists())

    def test_usa_sistema_como_usuario_padrao(self) -> None:
        """Atribui a autoria ao sistema quando não há usuário."""
        item = self.repositorio.inserir_devolve_por_uuid(_dados_tipo())

        self.assertEqual(item["criado_por"], SISTEMA.nome)
        self.assertEqual(item["criado_rf"], SISTEMA.rf)


class TestAtualizarPorUuid(RepositorioTestCase):
    """Valida a atualização por UUID."""

    def test_atualiza_campos_e_auditoria(self) -> None:
        """Altera os campos informados e registra o autor."""
        tipo = self.criar_tipo(descricao="Antigo")

        item = self.repositorio.atualizar_por_uuid(
            tipo.codigo_uuid,
            {"descricao": "Novo", "ativo": False},
            self.usuario,
        )

        self.assertEqual(item["descricao"], "Novo")
        self.assertFalse(item["ativo"])
        self.assertEqual(item["alterado_por"], "Maria")
        self.assertEqual(item["alterado_rf"], "1234567")
        self.assertIsNotNone(item["alterado_em"])

    def test_inexistente(self) -> None:
        """Lança ObjectDoesNotExist para UUID desconhecido."""
        with self.assertRaises(ObjectDoesNotExist):
            self.repositorio.atualizar_por_uuid(uuid4(), {"ativo": False})

    def test_nao_altera_excluido(self) -> None:
        """Não localiza registros excluídos logicamente."""
        tipo = self.criar_tipo(excluido=True)

        with self.assertRaises(ObjectDoesNotExist):
            self.repositorio.atualizar_por_uuid(
                tipo.codigo_uuid, {"ativo": False}
            )


class TestExcluirPorUuids(RepositorioTestCase):
    """Valida a exclusão lógica em lote."""

    def test_exclui_logicamente_e_conta(self) -> None:
        """Marca como excluídos apenas os UUIDs informados."""
        a = self.criar_tipo(descricao="A")
        b = self.criar_tipo(descricao="B")
        c = self.criar_tipo(descricao="C")

        quantidade = self.repositorio.excluir_por_uuids(
            [a.codigo_uuid, b.codigo_uuid], self.usuario
        )

        self.assertEqual(quantidade, 2)
        a.refresh_from_db()
        c.refresh_from_db()
        self.assertTrue(a.excluido)
        self.assertEqual(a.alterado_por, "Maria")
        self.assertEqual(a.alterado_rf, "1234567")
        self.assertIsNotNone(a.alterado_em)
        self.assertFalse(c.excluido)

    def test_ignora_ja_excluidos_e_desconhecidos(self) -> None:
        """Não conta registros já excluídos nem UUIDs inexistentes."""
        excluido = self.criar_tipo(excluido=True)

        quantidade = self.repositorio.excluir_por_uuids(
            [excluido.codigo_uuid, uuid4()]
        )

        self.assertEqual(quantidade, 0)


class TestExisteComDescricao(RepositorioTestCase):
    """Valida a verificação de descrição duplicada."""

    def test_encontra_ignorando_caixa_e_espacos(self) -> None:
        """Compara descrições em minúsculas e sem espaços nas pontas."""
        self.criar_tipo(descricao="  Reunião Pedagógica ")

        self.assertTrue(
            self.repositorio.existe_com_descricao("reunião pedagógica")
        )

    def test_nao_encontra_descricao_diferente(self) -> None:
        """Devolve falso para descrição inexistente."""
        self.criar_tipo(descricao="Feriado")

        self.assertFalse(self.repositorio.existe_com_descricao("Recesso"))

    def test_desconsidera_o_proprio_registro(self) -> None:
        """Ignora o registro em edição na comparação."""
        tipo = self.criar_tipo(descricao="Feriado")

        self.assertFalse(
            self.repositorio.existe_com_descricao("Feriado", tipo.codigo_uuid)
        )

    def test_detecta_duplicidade_em_outro_registro(self) -> None:
        """Detecta duplicidade em outro registro."""
        self.criar_tipo(descricao="Feriado")
        outro = self.criar_tipo(descricao="Recesso")

        self.assertTrue(
            self.repositorio.existe_com_descricao("Feriado", outro.codigo_uuid)
        )

    def test_ignora_excluidos(self) -> None:
        """Permite reutilizar descrição de registro excluído."""
        self.criar_tipo(descricao="Feriado", excluido=True)

        self.assertFalse(self.repositorio.existe_com_descricao("Feriado"))


class TestPossuiEventos(RepositorioTestCase):
    """Valida a verificação de eventos vinculados."""

    def test_verdadeiro_com_evento(self) -> None:
        """Detecta evento vinculado ao tipo."""
        tipo = self.criar_tipo()
        _criar_evento(tipo)

        self.assertTrue(self.repositorio.possui_eventos([tipo.codigo_uuid]))

    def test_considera_evento_excluido_logicamente(self) -> None:
        """Conta eventos excluídos logicamente."""
        tipo = self.criar_tipo()
        _criar_evento(tipo, excluido=True)

        self.assertTrue(self.repositorio.possui_eventos([tipo.codigo_uuid]))

    def test_falso_sem_evento(self) -> None:
        """Devolve falso quando não há eventos."""
        tipo = self.criar_tipo()

        self.assertFalse(self.repositorio.possui_eventos([tipo.codigo_uuid]))

    def test_qualquer_tipo_da_lista_basta(self) -> None:
        """Retorna verdadeiro se ao menos um tipo tem evento."""
        com_evento = self.criar_tipo(descricao="Com")
        sem_evento = self.criar_tipo(descricao="Sem")
        _criar_evento(com_evento)

        self.assertTrue(
            self.repositorio.possui_eventos(
                [sem_evento.codigo_uuid, com_evento.codigo_uuid]
            )
        )
