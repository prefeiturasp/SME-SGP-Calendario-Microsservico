"""Testes dos serializers do app calendario."""

from datetime import UTC, datetime
from uuid import UUID

from django.test import SimpleTestCase

from apps.calendario.serializers import (
    ModalidadeItemSerializer,
    ParametrosListagemSerializer,
    TipoCalendarioCadastroSerializer,
    TipoCalendarioDetalheSerializer,
    TipoCalendarioExcluirSerializer,
    TipoCalendarioItemSerializer,
)

CODIGO_TIPO = "e7412d9c-e17d-481a-9726-c1a531f42a3f"
CODIGO_MODALIDADE = "3f1b2c4d-5e6f-4a7b-8c9d-0e1f2a3b4c5d"


def montar_tipo_calendario(**alteracoes: object) -> dict[str, object]:
    """Monta um tipo de calendário no formato devolvido pelo service.

    Args:
        **alteracoes: Campos que substituem os valores padrão.

    Returns:
        Dicionário com as chaves em snake_case.
    """
    dados: dict[str, object] = {
        "id": 1,
        "codigo_uuid": UUID(CODIGO_TIPO),
        "ano_letivo": 2026,
        "nome": "Calendário anual",
        "situacao": True,
        "migrado": False,
        "semestre": None,
        "modalidade_id": 1,
        "modalidade_codigo_uuid": UUID(CODIGO_MODALIDADE),
        "periodo": 1,
        "criado_em": datetime(2026, 1, 10, 12, 30, tzinfo=UTC),
        "criado_por": "Sistema",
        "criado_rf": "0",
        "alterado_em": None,
        "alterado_por": None,
        "alterado_rf": None,
        "excluido": False,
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
            {"pagina_atual": 1, "tamanho_pagina": 10},
        )

    def test_aceita_valores_nos_limites(self) -> None:
        """Aceita a página 1 e até 100 registros."""
        serializer = ParametrosListagemSerializer(
            data={"pagina_atual": "1", "tamanho_pagina": "100"}
        )

        self.assertTrue(serializer.is_valid(), serializer.errors)
        self.assertEqual(
            serializer.validated_data,
            {"pagina_atual": 1, "tamanho_pagina": 100},
        )

    def test_rejeita_valores_invalidos(self) -> None:
        """Rejeita página menor que 1 e registros fora de 1 a 100."""
        casos = [
            ({"pagina_atual": "0"}, "pagina_atual"),
            ({"pagina_atual": "-1"}, "pagina_atual"),
            ({"pagina_atual": "abc"}, "pagina_atual"),
            ({"tamanho_pagina": "0"}, "tamanho_pagina"),
            ({"tamanho_pagina": "101"}, "tamanho_pagina"),
        ]
        for dados, campo in casos:
            with self.subTest(dados=dados):
                serializer = ParametrosListagemSerializer(data=dados)

                self.assertFalse(serializer.is_valid())
                self.assertEqual(list(serializer.errors), [campo])


class TipoCalendarioItemSerializerTest(SimpleTestCase):
    """Testes do ``TipoCalendarioItemSerializer``."""

    def test_devolve_os_campos_da_listagem(self) -> None:
        """Devolve só os campos da listagem, sem o id, em snake_case."""
        dados = TipoCalendarioItemSerializer(montar_tipo_calendario()).data

        self.assertEqual(
            dados,
            {
                "codigo_uuid": CODIGO_TIPO,
                "nome": "Calendário anual",
                "ano_letivo": 2026,
                "periodo": 1,
                "descricao_periodo": "Anual",
                "modalidade": CODIGO_MODALIDADE,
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

                self.assertEqual(dados["descricao_periodo"], descricao)

    def test_modalidade_nula(self) -> None:
        """Mantém a modalidade nula quando não informada."""
        dados = TipoCalendarioItemSerializer(
            montar_tipo_calendario(modalidade_codigo_uuid=None)
        ).data

        self.assertIsNone(dados["modalidade"])


class TipoCalendarioDetalheSerializerTest(SimpleTestCase):
    """Testes do ``TipoCalendarioDetalheSerializer``."""

    def test_inclui_auditoria_e_possui_eventos(self) -> None:
        """Acrescenta a auditoria e o ``possui_eventos`` aos campos."""
        tipo = montar_tipo_calendario(
            possui_eventos=True,
            alterado_em=datetime(2026, 2, 1, 17, tzinfo=UTC),
            alterado_por="Usuário",
            alterado_rf="1234567",
        )

        dados = TipoCalendarioDetalheSerializer(tipo).data

        self.assertEqual(
            dados,
            {
                "codigo_uuid": CODIGO_TIPO,
                "nome": "Calendário anual",
                "ano_letivo": 2026,
                "periodo": 1,
                "descricao_periodo": "Anual",
                "modalidade": CODIGO_MODALIDADE,
                "semestre": None,
                "migrado": False,
                "situacao": True,
                "possui_eventos": True,
                "criado_em": "2026-01-10T09:30:00-03:00",
                "criado_por": "Sistema",
                "criado_rf": "0",
                "alterado_em": "2026-02-01T14:00:00-03:00",
                "alterado_por": "Usuário",
                "alterado_rf": "1234567",
            },
        )

    def test_possui_eventos_ausente_vale_false(self) -> None:
        """Sem a chave ``possui_eventos``, devolve ``False``."""
        dados = TipoCalendarioDetalheSerializer(montar_tipo_calendario()).data

        self.assertFalse(dados["possui_eventos"])
        self.assertIsNone(dados["alterado_em"])


class ModalidadeItemSerializerTest(SimpleTestCase):
    """Testes do ``ModalidadeItemSerializer``."""

    def test_devolve_configuracao_da_modalidade(self) -> None:
        """Devolve a identificação e as configurações da modalidade."""
        dados = ModalidadeItemSerializer(
            {
                "id": 2,
                "descricao": "EJA",
                "codigo_uuid": UUID(CODIGO_MODALIDADE),
                "exigir_semestre": True,
            }
        ).data

        self.assertEqual(
            dados,
            {
                "descricao": "EJA",
                "codigo_uuid": CODIGO_MODALIDADE,
                "exigir_semestre": True,
            },
        )


def montar_cadastro(**alteracoes: object) -> dict[str, object]:
    """Monta o payload de cadastro no formato enviado pelo front.

    Args:
        **alteracoes: Campos que substituem os valores padrão.

    Returns:
        Dicionário com as chaves em snake_case.
    """
    dados: dict[str, object] = {
        "ano_letivo": 2026,
        "nome": "Calendário EJA 2026",
        "modalidade": CODIGO_MODALIDADE,
        "periodo": 2,
        "situacao": True,
        "semestre": 1,
    }
    dados.update(alteracoes)
    return dados


class TipoCalendarioExcluirSerializerTest(SimpleTestCase):
    """Valida o corpo da exclusão em lote."""

    def test_valida_lista_de_uuids(self) -> None:
        """Converte os códigos recebidos em UUIDs."""
        serializer = TipoCalendarioExcluirSerializer(
            data={"codigos_uuid": [CODIGO_TIPO]}
        )

        self.assertTrue(serializer.is_valid())
        self.assertEqual(
            serializer.validated_data["codigos_uuid"],
            [UUID(CODIGO_TIPO)],
        )


class TipoCalendarioCadastroSerializerTest(SimpleTestCase):
    """Testes do ``TipoCalendarioCadastroSerializer``."""

    def test_converte_para_os_campos_do_service(self) -> None:
        """Converte o payload, com a modalidade como uuid, e ignora ids."""
        serializer = TipoCalendarioCadastroSerializer(
            data=montar_cadastro(
                codigo_uuid=CODIGO_TIPO,
                id=0,
                ano_letivo="2026",
                nome="  Calendário EJA  ",
                semestre="1",
            )
        )

        self.assertTrue(serializer.is_valid(), serializer.errors)
        self.assertEqual(
            serializer.validated_data,
            {
                "ano_letivo": 2026,
                "nome": "Calendário EJA",
                "modalidade": UUID(CODIGO_MODALIDADE),
                "periodo": 2,
                "situacao": True,
                "semestre": 1,
            },
        )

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
                "ano_letivo": ["O campo Ano Letivo é obrigatório"],
                "nome": ["O campo Nome do Calendário é obrigatório"],
                "modalidade": ["A Modalidade é obrigatória."],
                "periodo": ["O Período é obrigatório."],
                "situacao": ["O campo Situação é obrigatório"],
            },
        )

    def test_valores_invalidos(self) -> None:
        """Cada valor inválido devolve a mensagem do seu campo."""
        casos = [
            ("ano_letivo", None, "O campo Ano Letivo é obrigatório"),
            (
                "ano_letivo",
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
            ("modalidade", "2", "A Modalidade informada é inválida."),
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
