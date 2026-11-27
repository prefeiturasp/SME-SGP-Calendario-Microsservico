"""Testes dos models do app eventos."""

from typing import cast
from uuid import uuid4

from django.core.exceptions import ValidationError
from django.db import models
from django.test import SimpleTestCase, TestCase

from apps.calendario.models import Modalidade, TipoCalendario
from apps.core.auditoria import UsuarioAuditoria
from apps.core.constants import (
    CodigoTipoEvento,
    EventoLetivo,
    LocalOcorrencia,
    TipoData,
)
from apps.core.models import ModeloBase
from apps.eventos.models import Evento, EventoTipo, _choices

CAMPOS_AUDITORIA = [
    "criado_em",
    "criado_por",
    "criado_rf",
    "alterado_em",
    "alterado_por",
    "alterado_rf",
    "codigo_uuid",
]


class TestEvento(SimpleTestCase):
    """Valida o mapeamento da tabela externa de eventos."""

    def test_herda_campos_de_auditoria_do_modelo_base(self) -> None:
        """Reutiliza o contrato comum de auditoria e exclusão lógica."""
        self.assertTrue(issubclass(Evento, ModeloBase))

    def test_mapeia_tabela_gerenciada_por_migrations(self) -> None:
        """Administra a tabela existente por migrations do projeto."""
        self.assertEqual(Evento._meta.db_table, "evento")
        self.assertTrue(Evento._meta.managed)

    def test_mapeia_tipo_calendario_como_chave_estrangeira(self) -> None:
        """Usa a coluna tipo_calendario_id para consultar vínculos."""
        campo = Evento._meta.get_field("tipo_calendario")

        self.assertIsInstance(campo, models.ForeignKey)
        self.assertEqual(campo.remote_field.model, TipoCalendario)
        self.assertEqual(campo.column, "tipo_calendario_id")

    def test_mapeia_exclusao_logica_sem_filtrar_repository(self) -> None:
        """Representa o indicador de exclusão existente no evento."""
        campo = Evento._meta.get_field("excluido")

        self.assertIsInstance(campo, models.BooleanField)
        self.assertIs(campo.default, False)

    def test_herda_codigo_uuid_do_modelo_base(self) -> None:
        """Usa o UUID obrigatório e autogerado do modelo base."""
        campo = Evento._meta.get_field("codigo_uuid")

        self.assertIsInstance(campo, models.UUIDField)
        self.assertFalse(campo.null)
        self.assertTrue(campo.unique)
        self.assertTrue(callable(campo.default))

    def test_mapeia_textos_opcionais_como_nulos(self) -> None:
        """Descrição, DRE e UE ausentes ficam nulos, como na tabela."""
        for nome in ("descricao", "dre_id", "ue_id"):
            with self.subTest(nome=nome):
                campo = cast(
                    "models.Field[object, object]",
                    Evento._meta.get_field(nome),
                )
                self.assertIsInstance(campo, models.CharField)
                self.assertTrue(campo.null)
                self.assertTrue(campo.blank)

    def test_mapeia_tipo_evento_como_chave_estrangeira(self) -> None:
        """Usa a coluna tipo_evento_id da tabela existente."""
        campo = Evento._meta.get_field("tipo_evento")

        self.assertIsInstance(campo, models.ForeignKey)
        self.assertEqual(campo.remote_field.model, EventoTipo)
        self.assertEqual(campo.column, "tipo_evento_id")


def _campo(
    modelo: type[models.Model], nome: str
) -> "models.Field[object, object]":
    """Retorna o campo do model pelo nome."""
    return cast("models.Field[object, object]", modelo._meta.get_field(nome))


def _dados_tipo(**extras: object) -> dict[str, object]:
    """Monta os campos obrigatórios de um tipo de evento."""
    dados: dict[str, object] = {
        "descricao": "Reunião de Planejamento",
        "local_ocorrencia": LocalOcorrencia.TODOS.value,
        "tipo_data": TipoData.UNICO.value,
        "letivo": EventoLetivo.SIM.value,
        "codigo": CodigoTipoEvento.SEM_ATRIBUICAO.value,
    }
    dados.update(extras)
    return dados


class TestChoices(SimpleTestCase):
    """Valida a conversão de enums em choices."""

    def test_converte_enum_em_valor_e_nome(self) -> None:
        """Gera uma tupla (valor, nome) por membro, na ordem do enum."""
        self.assertEqual(
            _choices(EventoLetivo),
            [(1, "SIM"), (2, "NAO"), (3, "OPCIONAL")],
        )

    def test_cobre_todos_os_membros(self) -> None:
        """Não omite nenhum membro do enum."""
        self.assertEqual(
            len(_choices(CodigoTipoEvento)), len(CodigoTipoEvento)
        )


class TestEventoTipoEstrutura(SimpleTestCase):
    """Valida a configuração dos campos e da tabela do tipo de evento."""

    def test_herda_modelo_base(self) -> None:
        """Reaproveita as colunas de auditoria."""
        self.assertTrue(issubclass(EventoTipo, ModeloBase))
        for nome in CAMPOS_AUDITORIA:
            with self.subTest(campo=nome):
                _campo(EventoTipo, nome)

    def test_tabela(self) -> None:
        """Mapeia a tabela evento_tipo."""
        self.assertEqual(EventoTipo._meta.db_table, "evento_tipo")

    def test_chave_primaria_autoincremental(self) -> None:
        """Usa BigAutoField como chave primária."""
        self.assertIsInstance(_campo(EventoTipo, "id"), models.BigAutoField)

    def test_descricao(self) -> None:
        """Limita a descrição a 200 caracteres e aceita vazio/nulo."""
        campo = _campo(EventoTipo, "descricao")

        self.assertEqual(campo.max_length, 200)
        self.assertTrue(campo.null)
        self.assertTrue(campo.blank)

    def test_padroes_booleanos(self) -> None:
        """Define os valores padrão dos indicadores."""
        esperados = {
            "concomitancia": True,
            "dependencia": False,
            "ativo": True,
            "somente_leitura": False,
            "evento_escolaaqui": False,
        }
        for nome, valor in esperados.items():
            with self.subTest(campo=nome):
                self.assertIs(_campo(EventoTipo, nome).default, valor)

    def test_choices_dos_enums(self) -> None:
        """Associa cada campo ao enum de domínio correspondente."""
        esperados = {
            "local_ocorrencia": LocalOcorrencia,
            "tipo_data": TipoData,
            "letivo": EventoLetivo,
            "codigo": CodigoTipoEvento,
        }
        for nome, enum in esperados.items():
            with self.subTest(campo=nome):
                self.assertEqual(
                    list(_campo(EventoTipo, nome).choices or []),
                    _choices(enum),
                )


class TestEventoTipoPersistencia(TestCase):
    """Valida o comportamento do tipo de evento no banco."""

    def test_aplica_valores_padrao(self) -> None:
        """Preenche indicadores e UUID ao criar sem informá-los."""
        tipo = EventoTipo.objects.create(**_dados_tipo())
        tipo.refresh_from_db()

        self.assertTrue(tipo.ativo)
        self.assertTrue(tipo.concomitancia)
        self.assertFalse(tipo.dependencia)
        self.assertFalse(tipo.somente_leitura)
        self.assertFalse(tipo.evento_escolaaqui)
        self.assertFalse(tipo.excluido)
        self.assertIsNotNone(tipo.codigo_uuid)
        self.assertIsNotNone(tipo.criado_em)

    def test_codigo_uuid_e_unico_por_registro(self) -> None:
        """Gera UUIDs diferentes para registros diferentes."""
        primeiro = EventoTipo.objects.create(**_dados_tipo())
        segundo = EventoTipo.objects.create(**_dados_tipo())

        self.assertNotEqual(primeiro.codigo_uuid, segundo.codigo_uuid)

    def test_marcar_criacao_preenche_auditoria(self) -> None:
        """Grava autor e data da criação sem salvar no banco."""
        tipo = EventoTipo(**_dados_tipo())

        tipo.marcar_criacao(UsuarioAuditoria(nome="Maria", rf="1234567"))

        self.assertEqual(tipo.criado_por, "Maria")
        self.assertEqual(tipo.criado_rf, "1234567")
        self.assertIsNotNone(tipo.criado_em)
        self.assertIsNone(tipo.pk)

    def test_marcar_alteracao_preenche_auditoria(self) -> None:
        """Grava autor e data da alteração."""
        tipo = EventoTipo(**_dados_tipo())

        tipo.marcar_alteracao(UsuarioAuditoria(nome="João", rf="7654321"))

        self.assertEqual(tipo.alterado_por, "João")
        self.assertEqual(tipo.alterado_rf, "7654321")
        self.assertIsNotNone(tipo.alterado_em)

    def test_rejeita_choice_invalido(self) -> None:
        """full_clean recusa valores fora dos enums."""
        tipo = EventoTipo(**_dados_tipo(letivo=99))

        with self.assertRaises(ValidationError) as contexto:
            tipo.full_clean(exclude=["codigo_uuid", "criado_em"])

        self.assertIn("letivo", contexto.exception.message_dict)

    def test_rejeita_descricao_acima_do_limite(self) -> None:
        """full_clean recusa descrição com mais de 200 caracteres."""
        tipo = EventoTipo(**_dados_tipo(descricao="a" * 201))

        with self.assertRaises(ValidationError) as contexto:
            tipo.full_clean(exclude=["codigo_uuid", "criado_em"])

        self.assertIn("descricao", contexto.exception.message_dict)


class TestEventoEstrutura(SimpleTestCase):
    """Valida a configuração do model Evento."""

    def test_tabela(self) -> None:
        """Mapeia a tabela evento."""
        self.assertEqual(Evento._meta.db_table, "evento")

    def test_relacionamentos(self) -> None:
        """Aponta as chaves estrangeiras para as colunas legadas."""
        tipo = cast(models.ForeignKey, _campo(Evento, "tipo_evento"))
        calendario = cast(models.ForeignKey, _campo(Evento, "tipo_calendario"))
        pai = cast(models.ForeignKey, _campo(Evento, "evento_pai"))

        self.assertIs(tipo.related_model, EventoTipo)
        self.assertEqual(tipo.column, "tipo_evento_id")
        self.assertIs(calendario.related_model, TipoCalendario)
        self.assertEqual(calendario.column, "tipo_calendario_id")
        self.assertEqual(pai.column, "evento_pai_id")
        self.assertTrue(pai.null)

    def test_padroes(self) -> None:
        """Define status aprovado e não migrado por padrão."""
        self.assertEqual(_campo(Evento, "status").default, 1)
        self.assertIs(_campo(Evento, "migrado").default, False)


class TestEventoPersistencia(TestCase):
    """Valida a relação entre evento e tipo de evento no banco."""

    def test_evento_referencia_tipo(self) -> None:
        """Cria um evento ligado a tipo de evento e tipo de calendário."""
        modalidade = Modalidade.objects.create(
            descricao="Fundamental", codigo_uuid=uuid4()
        )
        calendario = TipoCalendario.objects.create(
            ano_letivo=2026, nome="Anual", modalidade=modalidade
        )
        tipo = EventoTipo.objects.create(**_dados_tipo())

        evento = Evento.objects.create(
            nome="Reunião",
            data_inicio="2026-03-01",
            letivo="2026",
            tipo_calendario=calendario,
            tipo_evento=tipo,
        )

        evento.refresh_from_db()
        self.assertEqual(evento.tipo_evento_id, tipo.pk)
        self.assertEqual(evento.status, 1)
        self.assertTrue(tipo.eventos.filter(pk=evento.pk).exists())
