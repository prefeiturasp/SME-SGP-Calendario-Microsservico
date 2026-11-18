"""Testes dos models do app eventos."""

from typing import cast

from django.core.exceptions import ValidationError
from django.db import models
from django.test import SimpleTestCase, TestCase

from apps.core.auditoria import UsuarioAuditoria
from apps.core.constants import (
    CodigoTipoEvento,
    EventoLetivo,
    LocalOcorrencia,
    TipoData,
)
from apps.core.models import ModeloBase
from apps.eventos.models import EventoTipo, _choices

CAMPOS_AUDITORIA = [
    "criado_em",
    "criado_por",
    "criado_rf",
    "alterado_em",
    "alterado_por",
    "alterado_rf",
    "codigo_uuid",
]


def _campo(nome: str) -> "models.Field[object, object]":
    """Retorna o campo do model pelo nome."""
    return cast(
        "models.Field[object, object]", EventoTipo._meta.get_field(nome)
    )


def _dados_validos(**extras: object) -> dict[str, object]:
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
    """Valida a definição dos campos e da tabela."""

    def test_herda_modelo_base(self) -> None:
        """Reaproveita as colunas de auditoria."""
        self.assertTrue(issubclass(EventoTipo, ModeloBase))
        for nome in ("criado_em", "alterado_em", "excluido", "codigo_uuid"):
            self.assertIsNotNone(_campo(nome))

    def test_nome_da_tabela(self) -> None:
        """Mapeia para a tabela legada."""
        self.assertEqual(EventoTipo._meta.db_table, "evento_tipo")

    def test_chave_primaria_autoincremental(self) -> None:
        """Usa BigAutoField como chave primária."""
        campo = _campo("id")
        self.assertIsInstance(campo, models.BigAutoField)
        self.assertTrue(campo.primary_key)

    def test_descricao(self) -> None:
        """Limita a descrição a 200 caracteres."""
        campo = _campo("descricao")
        self.assertIsInstance(campo, models.CharField)
        self.assertEqual(campo.max_length, 200)
        self.assertFalse(campo.null)

    def test_campos_com_choices(self) -> None:
        """Restringe os campos de domínio aos enums do core."""
        esperados = {
            "local_ocorrencia": LocalOcorrencia,
            "tipo_data": TipoData,
            "letivo": EventoLetivo,
            "codigo": CodigoTipoEvento,
        }
        for nome, enum in esperados.items():
            with self.subTest(campo=nome):
                self.assertEqual(_campo(nome).choices, _choices(enum))
                self.assertFalse(_campo(nome).null)

    def test_tipos_dos_campos_de_dominio(self) -> None:
        """Mantém os tipos inteiros do esquema legado."""
        self.assertIsInstance(_campo("local_ocorrencia"), models.IntegerField)
        self.assertIsInstance(_campo("tipo_data"), models.IntegerField)
        self.assertIsInstance(_campo("letivo"), models.IntegerField)
        self.assertIsInstance(_campo("codigo"), models.BigIntegerField)

    def test_padroes_dos_booleanos(self) -> None:
        """Define default de aplicação e de banco para cada flag."""
        esperados = {
            "concomitancia": True,
            "dependencia": False,
            "ativo": True,
            "somente_leitura": False,
            "evento_escolaaqui": False,
        }
        for nome, valor in esperados.items():
            with self.subTest(campo=nome):
                campo = _campo(nome)
                self.assertIsInstance(campo, models.BooleanField)
                self.assertIs(campo.default, valor)
                self.assertIs(campo.db_default, valor)


class TestEventoTipoPersistencia(TestCase):
    """Valida o comportamento do model com o banco."""

    def test_aplica_valores_padrao_ao_criar(self) -> None:
        """Preenche as flags quando não informadas."""
        tipo = EventoTipo.objects.create(**_dados_validos())
        tipo.refresh_from_db()

        self.assertTrue(tipo.concomitancia)
        self.assertFalse(tipo.dependencia)
        self.assertTrue(tipo.ativo)
        self.assertFalse(tipo.somente_leitura)
        self.assertFalse(tipo.evento_escolaaqui)
        self.assertFalse(tipo.excluido)
        self.assertIsNotNone(tipo.criado_em)
        self.assertIsNone(tipo.alterado_em)

    def test_persiste_campos_informados(self) -> None:
        """Grava e recupera os valores recebidos."""
        tipo = EventoTipo.objects.create(
            **_dados_validos(
                descricao="Feriado Nacional",
                codigo=CodigoTipoEvento.FERIADO.value,
                ativo=False,
                somente_leitura=True,
            )
        )

        recuperado = EventoTipo.objects.get(pk=tipo.pk)

        self.assertEqual(recuperado.descricao, "Feriado Nacional")
        self.assertEqual(recuperado.codigo, CodigoTipoEvento.FERIADO)
        self.assertFalse(recuperado.ativo)
        self.assertTrue(recuperado.somente_leitura)

    def test_gera_ids_sequenciais(self) -> None:
        """Atribui chaves distintas a cada registro."""
        primeiro = EventoTipo.objects.create(**_dados_validos())
        segundo = EventoTipo.objects.create(**_dados_validos())

        self.assertIsNotNone(primeiro.pk)
        self.assertGreater(segundo.pk, primeiro.pk)

    def test_marcar_criacao_herdado(self) -> None:
        """Preenche a auditoria de criação com o usuário informado."""
        usuario = UsuarioAuditoria(nome="Maria", rf="1234567")
        tipo = EventoTipo(**_dados_validos())

        tipo.marcar_criacao(usuario)
        tipo.save()
        tipo.refresh_from_db()

        self.assertEqual(tipo.criado_por, "Maria")
        self.assertEqual(tipo.criado_rf, "1234567")

    def test_full_clean_aceita_dados_validos(self) -> None:
        """Não levanta erro para choices válidos."""
        tipo = EventoTipo(**_dados_validos())

        tipo.full_clean(exclude=CAMPOS_AUDITORIA)

    def test_full_clean_rejeita_choice_invalido(self) -> None:
        """Recusa valores fora dos enums."""
        for campo in ("local_ocorrencia", "tipo_data", "letivo", "codigo"):
            with self.subTest(campo=campo):
                tipo = EventoTipo(**_dados_validos(**{campo: 999}))

                with self.assertRaises(ValidationError) as contexto:
                    tipo.full_clean(exclude=CAMPOS_AUDITORIA)

                self.assertIn(campo, contexto.exception.message_dict)

    def test_full_clean_rejeita_descricao_longa(self) -> None:
        """Recusa descrição acima de 200 caracteres."""
        tipo = EventoTipo(**_dados_validos(descricao="a" * 201))

        with self.assertRaises(ValidationError) as contexto:
            tipo.full_clean(exclude=CAMPOS_AUDITORIA)

        self.assertIn("descricao", contexto.exception.message_dict)

    def test_full_clean_rejeita_descricao_vazia(self) -> None:
        """Recusa descrição em branco."""
        tipo = EventoTipo(**_dados_validos(descricao=""))

        with self.assertRaises(ValidationError) as contexto:
            tipo.full_clean(exclude=CAMPOS_AUDITORIA)

        self.assertIn("descricao", contexto.exception.message_dict)
