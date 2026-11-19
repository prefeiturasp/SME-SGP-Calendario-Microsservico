"""Testes dos serializers do app calendario."""

from datetime import datetime
from zoneinfo import ZoneInfo

from django.test import SimpleTestCase

from apps.calendario.serializers import (
    ParametrosListagemSerializer,
    TipoCalendarioCadastroSerializer,
    TipoCalendarioDetalheSerializer,
    TipoCalendarioItemSerializer,
    TipoCalendarioPaginadoSerializer,
)

FUSO = ZoneInfo("America/Sao_Paulo")


def montar_tipo_calendario(**alteracoes: object) -> dict[str, object]:
    """Monta um tipo de calendário no formato devolvido pelo service.

    Args:
        **alteracoes: Campos que substituem os valores padrão.

    Returns:
        Dicionário com as chaves em snake_case.
    """
    dados: dict[str, object] = {
        "id": 1,
        "ano_letivo": 2026,
        "nome": "Calendário anual",
        "situacao": True,
        "migrado": False,
        "semestre": None,
        "modalidade_id": 1,
        "periodo": 1,
        "criado_em": datetime(2026, 1, 10, 9, 30, tzinfo=FUSO),
        "criado_por": "Sistema",
        "criado_rf": "0",
        "alterado_em": None,
        "alterado_por": None,
        "alterado_rf": None,
        "excluido": False,
        "codigo_uuid": None,
    }
    dados.update(alteracoes)
    return dados


class ParametrosListagemSerializerTest(SimpleTestCase):
    """Testes do ``ParametrosListagemSerializer``."""

    def test_usa_valores_padrao(self) -> None:
        """Sem parâmetros, usa a página 1 com 10 registros."""
        serializer = ParametrosListagemSerializer(data={})

        self.assertTrue(serializer.is_valid(), serializer.errors)
        self.assertEqual(
            serializer.validated_data,
            {"numeroPagina": 1, "numeroRegistros": 10},
        )

    def test_aceita_valores_nos_limites(self) -> None:
        """Aceita a página 1 e até 100 registros."""
        serializer = ParametrosListagemSerializer(
            data={"numeroPagina": "1", "numeroRegistros": "100"}
        )

        self.assertTrue(serializer.is_valid(), serializer.errors)
        self.assertEqual(
            serializer.validated_data,
            {"numeroPagina": 1, "numeroRegistros": 100},
        )

    def test_rejeita_valores_invalidos(self) -> None:
        """Rejeita página menor que 1 e registros fora de 1 a 100."""
        casos = [
            ({"numeroPagina": "0"}, "numeroPagina"),
            ({"numeroPagina": "-1"}, "numeroPagina"),
            ({"numeroPagina": "abc"}, "numeroPagina"),
            ({"numeroRegistros": "0"}, "numeroRegistros"),
            ({"numeroRegistros": "101"}, "numeroRegistros"),
        ]
        for dados, campo in casos:
            with self.subTest(dados=dados):
                serializer = ParametrosListagemSerializer(data=dados)

                self.assertFalse(serializer.is_valid())
                self.assertEqual(list(serializer.errors), [campo])


class TipoCalendarioItemSerializerTest(SimpleTestCase):
    """Testes do ``TipoCalendarioItemSerializer``."""

    def test_converte_nomes_para_camel_case(self) -> None:
        """Devolve somente os campos da listagem, em camelCase."""
        dados = TipoCalendarioItemSerializer(montar_tipo_calendario()).data

        self.assertEqual(
            dados,
            {
                "id": 1,
                "nome": "Calendário anual",
                "anoLetivo": 2026,
                "periodo": 1,
                "descricaoPeriodo": "Anual",
                "modalidade": 1,
                "semestre": None,
                "migrado": False,
                "situacao": True,
            },
        )

    def test_descricao_do_periodo(self) -> None:
        """Descreve os períodos conhecidos e deixa vazio os demais."""
        casos = [(1, "Anual"), (2, "Semestral"), (None, ""), (9, "")]
        for periodo, descricao in casos:
            with self.subTest(periodo=periodo):
                dados = TipoCalendarioItemSerializer(
                    montar_tipo_calendario(periodo=periodo)
                ).data

                self.assertEqual(dados["descricaoPeriodo"], descricao)

    def test_modalidade_nula(self) -> None:
        """Mantém a modalidade nula quando não informada."""
        dados = TipoCalendarioItemSerializer(
            montar_tipo_calendario(modalidade_id=None)
        ).data

        self.assertIsNone(dados["modalidade"])


class TipoCalendarioDetalheSerializerTest(SimpleTestCase):
    """Testes do ``TipoCalendarioDetalheSerializer``."""

    def test_inclui_auditoria_e_possui_eventos(self) -> None:
        """Acrescenta a auditoria e o ``possuiEventos`` aos campos."""
        tipo = montar_tipo_calendario(
            possui_eventos=True,
            alterado_em=datetime(2026, 2, 1, 14, 0, tzinfo=FUSO),
            alterado_por="Usuário",
            alterado_rf="1234567",
        )

        dados = TipoCalendarioDetalheSerializer(tipo).data

        self.assertTrue(dados["possuiEventos"])
        self.assertEqual(dados["criadoEm"], "2026-01-10T09:30:00-03:00")
        self.assertEqual(dados["criadoPor"], "Sistema")
        self.assertEqual(dados["criadoRF"], "0")
        self.assertEqual(dados["alteradoEm"], "2026-02-01T14:00:00-03:00")
        self.assertEqual(dados["alteradoPor"], "Usuário")
        self.assertEqual(dados["alteradoRF"], "1234567")
        self.assertEqual(dados["descricaoPeriodo"], "Anual")

    def test_possui_eventos_ausente_vale_false(self) -> None:
        """Sem a chave ``possui_eventos``, devolve ``False``."""
        dados = TipoCalendarioDetalheSerializer(montar_tipo_calendario()).data

        self.assertFalse(dados["possuiEventos"])
        self.assertIsNone(dados["alteradoEm"])


class TipoCalendarioPaginadoSerializerTest(SimpleTestCase):
    """Testes do ``TipoCalendarioPaginadoSerializer``."""

    def test_formata_pagina(self) -> None:
        """Devolve os itens e os totais da paginação."""
        dados = TipoCalendarioPaginadoSerializer(
            {
                "items": [montar_tipo_calendario()],
                "totalPaginas": 3,
                "totalRegistros": 21,
            }
        ).data

        self.assertEqual(len(dados["items"]), 1)
        self.assertEqual(dados["items"][0]["anoLetivo"], 2026)
        self.assertEqual(dados["totalPaginas"], 3)
        self.assertEqual(dados["totalRegistros"], 21)


def montar_cadastro(**alteracoes: object) -> dict[str, object]:
    """Monta o payload de cadastro no formato enviado pelo front.

    Args:
        **alteracoes: Campos que substituem os valores padrão.

    Returns:
        Dicionário com as chaves em camelCase.
    """
    dados: dict[str, object] = {
        "id": 0,
        "anoLetivo": 2026,
        "nome": "Calendário EJA 2026",
        "modalidade": "2",
        "periodo": 2,
        "situacao": True,
        "semestre": "1",
    }
    dados.update(alteracoes)
    return dados


class TipoCalendarioCadastroSerializerTest(SimpleTestCase):
    """Testes do ``TipoCalendarioCadastroSerializer``."""

    def test_converte_para_os_campos_do_model(self) -> None:
        """Converte o payload do front nos campos do model, sem o id."""
        serializer = TipoCalendarioCadastroSerializer(
            data=montar_cadastro(anoLetivo="2026", nome="  Calendário EJA  ")
        )

        self.assertTrue(serializer.is_valid(), serializer.errors)
        self.assertEqual(
            serializer.validated_data,
            {
                "ano_letivo": 2026,
                "nome": "Calendário EJA",
                "modalidade_id": 2,
                "periodo": 2,
                "situacao": True,
                "semestre": 1,
            },
        )

    def test_aceita_modalidade_como_numero(self) -> None:
        """Aceita a modalidade como número, além de string."""
        serializer = TipoCalendarioCadastroSerializer(
            data=montar_cadastro(modalidade=1, periodo=1, semestre=None)
        )

        self.assertTrue(serializer.is_valid(), serializer.errors)
        self.assertEqual(serializer.validated_data["modalidade_id"], 1)

    def test_semestre_ausente_ou_nulo_vale_none(self) -> None:
        """Sem semestre, ou com semestre nulo, o valor é ``None``."""
        sem_semestre = montar_cadastro()
        del sem_semestre["semestre"]
        for dados in [sem_semestre, montar_cadastro(semestre=None)]:
            with self.subTest(dados=dados):
                serializer = TipoCalendarioCadastroSerializer(data=dados)

                self.assertTrue(serializer.is_valid(), serializer.errors)
                self.assertIsNone(serializer.validated_data["semestre"])

    def test_aceita_nome_com_50_caracteres(self) -> None:
        """Aceita o nome no limite de 50 caracteres."""
        serializer = TipoCalendarioCadastroSerializer(
            data=montar_cadastro(nome="x" * 50)
        )

        self.assertTrue(serializer.is_valid(), serializer.errors)

    def test_campos_obrigatorios(self) -> None:
        """Sem os campos, devolve as mensagens do legado."""
        serializer = TipoCalendarioCadastroSerializer(data={})

        self.assertFalse(serializer.is_valid())
        self.assertEqual(
            serializer.errors,
            {
                "anoLetivo": ["O campo Ano Letivo é obrigatório"],
                "nome": ["O campo Nome do Calendário é obrigatório"],
                "modalidade": ["A Modalidade é obrigatória."],
                "periodo": ["O Período é obrigatório."],
                "situacao": ["O campo Situação é obrigatório"],
            },
        )

    def test_valores_invalidos(self) -> None:
        """Cada valor inválido devolve a mensagem do seu campo."""
        casos = [
            ("anoLetivo", None, "O campo Ano Letivo é obrigatório"),
            (
                "anoLetivo",
                "abc",
                "O campo Ano Letivo deve ser um número inteiro.",
            ),
            ("nome", "   ", "O campo Nome do Calendário é obrigatório"),
            (
                "nome",
                "x" * 51,
                "O Nome do Calendário deve conter no máximo 50 caracteres.",
            ),
            ("modalidade", None, "A Modalidade é obrigatória."),
            ("modalidade", "9", "A Modalidade informada é inválida."),
            ("periodo", 3, "O Período informado é inválido."),
            (
                "situacao",
                "talvez",
                "O campo Situação deve ser verdadeiro ou falso.",
            ),
            ("semestre", "abc", "O Semestre deve ser um número inteiro."),
            ("semestre", 0, "O Semestre deve ser 1 ou 2."),
            ("semestre", 3, "O Semestre deve ser 1 ou 2."),
        ]
        for campo, valor, mensagem in casos:
            with self.subTest(campo=campo, valor=valor):
                serializer = TipoCalendarioCadastroSerializer(
                    data=montar_cadastro(**{campo: valor})
                )

                self.assertFalse(serializer.is_valid())
                self.assertEqual(serializer.errors, {campo: [mensagem]})
