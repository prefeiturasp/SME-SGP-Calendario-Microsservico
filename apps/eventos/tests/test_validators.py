"""Testes dos validators do app eventos."""

from collections.abc import Callable
from uuid import UUID

from django.test import SimpleTestCase

from apps.eventos.erros import (
    CODIGO_TIPO_EVENTO_CAMPO_OBRIGATORIO,
    CODIGO_TIPO_EVENTO_CODIGO_UUID_INVALIDO,
    CODIGO_TIPO_EVENTO_DESCRICAO_DUPLICADA,
    CODIGO_TIPO_EVENTO_DESCRICAO_INVALIDA,
    CODIGO_TIPO_EVENTO_EXCLUSAO_BLOQUEADA_POR_EVENTOS,
    CODIGO_TIPO_EVENTO_LETIVO_INVALIDO,
    CODIGO_TIPO_EVENTO_LOCAL_OCORRENCIA_INVALIDO,
    CODIGO_TIPO_EVENTO_NAO_ENCONTRADO,
    CODIGO_TIPO_EVENTO_PAGINA_INVALIDA,
    CODIGO_TIPO_EVENTO_TAMANHO_PAGINA_INVALIDA,
    CODIGO_TIPO_EVENTO_TIPO_DATA_INVALIDO,
    MENSAGEM_TIPO_EVENTO_CODIGO_UUID_INVALIDO,
    MENSAGEM_TIPO_EVENTO_DESCRICAO_DUPLICADA,
    MENSAGEM_TIPO_EVENTO_DESCRICAO_NAO_TEXTUAL,
    MENSAGEM_TIPO_EVENTO_EXCLUSAO_BLOQUEADA_POR_EVENTOS,
    MENSAGEM_TIPO_EVENTO_LETIVO_INVALIDO,
    MENSAGEM_TIPO_EVENTO_LOCAL_OCORRENCIA_INVALIDO,
    MENSAGEM_TIPO_EVENTO_NAO_ENCONTRADO,
    MENSAGEM_TIPO_EVENTO_PAGINA_INVALIDA,
    MENSAGEM_TIPO_EVENTO_TAMANHO_PAGINA_INVALIDA,
    MENSAGEM_TIPO_EVENTO_TIPO_DATA_INVALIDO,
)
from apps.eventos.exceptions import TipoEventoError
from apps.eventos.validators import ValidadorTipoEvento

UUID_A = UUID("e7412d9c-e17d-481a-9726-c1a531f42a3f")
UUID_B = UUID("a7412d9c-e17d-481a-9726-c1a531f42a3f")


def _dados(**alteracoes: object) -> dict[str, object]:
    """Monta um payload válido de tipo de evento."""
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


class ValidadorTestCase(SimpleTestCase):
    """Base com o validador e um verificador de erros."""

    def setUp(self) -> None:
        """Instancia o validador."""
        self.validador = ValidadorTipoEvento()

    def afirmar_erro(
        self,
        codigo: str,
        mensagem: str | None,
        chamada: Callable[..., object],
        *args: object,
        **kwargs: object,
    ) -> None:
        """Confirma que a chamada lança TipoEventoError esperado."""
        with self.assertRaises(TipoEventoError) as contexto:
            chamada(*args, **kwargs)
        self.assertEqual(contexto.exception.codigo, codigo)
        if mensagem is not None:
            self.assertEqual(contexto.exception.mensagem, mensagem)
            self.assertEqual(str(contexto.exception), mensagem)


class TestValidarParametrosListagem(ValidadorTestCase):
    """Valida os parâmetros de listagem."""

    def validar(
        self, pagina: object = 0, tamanho: object = 10, **filtros: object
    ) -> None:
        """Chama a validação com filtros vazios por padrão."""
        argumentos: dict[str, object] = {
            "descricao": "",
            "local_ocorrencia": None,
            "letivo": None,
        }
        argumentos.update(filtros)
        self.validador.validar_parametros_listagem(
            pagina, tamanho, **argumentos  # type: ignore[arg-type]
        )

    def test_aceita_parametros_validos(self) -> None:
        """Não lança erro para paginação e filtros válidos."""
        self.validar(0, 1, descricao="Reunião", local_ocorrencia=2, letivo=3)

    def test_filtros_vazios_ou_zero_sao_ignorados(self) -> None:
        """Não valida filtros ausentes."""
        self.validar(local_ocorrencia=0, letivo=0, descricao="")

    def test_pagina_invalida(self) -> None:
        """Recusa página negativa ou não inteira."""
        for pagina in (-1, "1", None, 1.5):
            with self.subTest(pagina=pagina):
                self.afirmar_erro(
                    CODIGO_TIPO_EVENTO_PAGINA_INVALIDA,
                    MENSAGEM_TIPO_EVENTO_PAGINA_INVALIDA,
                    self.validar,
                    pagina,
                )

    def test_tamanho_pagina_invalido(self) -> None:
        """Recusa tamanho zero, negativo ou não inteiro."""
        for tamanho in (0, -5, "10", None):
            with self.subTest(tamanho=tamanho):
                self.afirmar_erro(
                    CODIGO_TIPO_EVENTO_TAMANHO_PAGINA_INVALIDA,
                    MENSAGEM_TIPO_EVENTO_TAMANHO_PAGINA_INVALIDA,
                    self.validar,
                    0,
                    tamanho,
                )

    def test_local_ocorrencia_invalido(self) -> None:
        """Recusa local fora do domínio."""
        self.afirmar_erro(
            CODIGO_TIPO_EVENTO_LOCAL_OCORRENCIA_INVALIDO,
            MENSAGEM_TIPO_EVENTO_LOCAL_OCORRENCIA_INVALIDO,
            self.validar,
            local_ocorrencia=99,
        )

    def test_letivo_invalido(self) -> None:
        """Recusa letivo fora do domínio."""
        self.afirmar_erro(
            CODIGO_TIPO_EVENTO_LETIVO_INVALIDO,
            MENSAGEM_TIPO_EVENTO_LETIVO_INVALIDO,
            self.validar,
            letivo=99,
        )


class TestValidarCamposFormulario(ValidadorTestCase):
    """Valida os campos do formulário."""

    def test_aceita_dados_validos(self) -> None:
        """Não lança erro para um payload válido."""
        self.validador.validar_campos_formulario(_dados())

    def test_aceita_limites_da_descricao(self) -> None:
        """Aceita descrições de 1 e de 50 caracteres."""
        for descricao in ("a", "a" * 50):
            with self.subTest(tamanho=len(descricao)):
                self.validador.validar_campos_formulario(
                    _dados(descricao=descricao)
                )

    def test_descricao_ausente_ou_nula(self) -> None:
        """Exige a descrição."""
        for dados in ({"descricao": None}, {}):
            with self.subTest(dados=dados):
                payload = _dados()
                payload.pop("descricao")
                payload.update(dados)
                self.afirmar_erro(
                    CODIGO_TIPO_EVENTO_CAMPO_OBRIGATORIO,
                    "O campo descricao é obrigatório.",
                    self.validador.validar_campos_formulario,
                    payload,
                )

    def test_descricao_nao_textual(self) -> None:
        """Recusa descrição que não é texto."""
        for valor in (123, ["a"], True):
            with self.subTest(valor=valor):
                self.afirmar_erro(
                    CODIGO_TIPO_EVENTO_DESCRICAO_INVALIDA,
                    MENSAGEM_TIPO_EVENTO_DESCRICAO_NAO_TEXTUAL,
                    self.validador.validar_campos_formulario,
                    _dados(descricao=valor),
                )

    def test_descricao_vazia(self) -> None:
        """Recusa descrição vazia."""
        self.afirmar_erro(
            CODIGO_TIPO_EVENTO_DESCRICAO_INVALIDA,
            None,
            self.validador.validar_campos_formulario,
            _dados(descricao=""),
        )

    def test_campos_obrigatorios_ausentes(self) -> None:
        """Exige local de ocorrência, letivo e tipo de data."""
        for campo in ("local_ocorrencia", "letivo", "tipo_data"):
            with self.subTest(campo=campo):
                payload = _dados()
                del payload[campo]
                self.afirmar_erro(
                    CODIGO_TIPO_EVENTO_CAMPO_OBRIGATORIO,
                    f"O campo {campo} é obrigatório.",
                    self.validador.validar_campos_formulario,
                    payload,
                )

    def test_valores_fora_do_dominio(self) -> None:
        """Recusa códigos inexistentes ou de tipo errado."""
        casos = (
            (
                "local_ocorrencia",
                CODIGO_TIPO_EVENTO_LOCAL_OCORRENCIA_INVALIDO,
                MENSAGEM_TIPO_EVENTO_LOCAL_OCORRENCIA_INVALIDO,
            ),
            (
                "letivo",
                CODIGO_TIPO_EVENTO_LETIVO_INVALIDO,
                MENSAGEM_TIPO_EVENTO_LETIVO_INVALIDO,
            ),
            (
                "tipo_data",
                CODIGO_TIPO_EVENTO_TIPO_DATA_INVALIDO,
                MENSAGEM_TIPO_EVENTO_TIPO_DATA_INVALIDO,
            ),
        )
        for campo, codigo, mensagem in casos:
            for valor in (0, 99, -1, "1", 1.5):
                with self.subTest(campo=campo, valor=valor):
                    self.afirmar_erro(
                        codigo,
                        mensagem,
                        self.validador.validar_campos_formulario,
                        _dados(**{campo: valor}),
                    )

    def test_aceita_todos_os_valores_do_dominio(self) -> None:
        """Aceita cada código permitido."""
        dominios = {
            "local_ocorrencia": range(1, 6),
            "letivo": range(1, 4),
            "tipo_data": range(1, 3),
        }
        for campo, valores in dominios.items():
            for valor in valores:
                with self.subTest(campo=campo, valor=valor):
                    self.validador.validar_campos_formulario(
                        _dados(**{campo: valor})
                    )


class TestValidar(ValidadorTestCase):
    """Valida a normalização dos dados."""

    def test_devolve_dados_para_persistencia(self) -> None:
        """Retorna os campos validados com código padrão zero."""
        self.assertEqual(
            self.validador.validar(_dados()),
            {
                "descricao": "Reunião",
                "local_ocorrencia": 1,
                "letivo": 1,
                "concomitancia": True,
                "tipo_data": 1,
                "dependencia": False,
                "ativo": True,
                "codigo": 0,
            },
        )

    def test_aplica_padroes_dos_indicadores(self) -> None:
        """Assume concomitância e dependência falsas e ativo verdadeiro."""
        dados = _dados()
        for campo in ("concomitancia", "dependencia", "ativo"):
            del dados[campo]

        resultado = self.validador.validar(dados)

        self.assertIs(resultado["concomitancia"], False)
        self.assertIs(resultado["dependencia"], False)
        self.assertIs(resultado["ativo"], True)

    def test_ignora_campos_extras(self) -> None:
        """Não repassa campos desconhecidos."""
        resultado = self.validador.validar(
            _dados(possui_eventos=True, codigo=9, excluido=True)
        )

        self.assertNotIn("possui_eventos", resultado)
        self.assertNotIn("excluido", resultado)
        self.assertEqual(resultado["codigo"], 0)

    def test_propaga_erro_de_validacao(self) -> None:
        """Lança erro de domínio para dados inválidos."""
        self.afirmar_erro(
            CODIGO_TIPO_EVENTO_LETIVO_INVALIDO,
            None,
            self.validador.validar,
            _dados(letivo=99),
        )


class TestObterCampoObrigatorio(SimpleTestCase):
    """Valida o acesso a campos obrigatórios."""

    def test_devolve_o_valor_informado(self) -> None:
        """Retorna o valor, inclusive os falsos que não são None."""
        for valor in ("x", 0, False, ""):
            with self.subTest(valor=valor):
                self.assertEqual(
                    ValidadorTipoEvento._obter_campo_obrigatorio(
                        {"campo": valor}, "campo"
                    ),
                    valor,
                )

    def test_campo_ausente_ou_nulo(self) -> None:
        """Lança erro com o nome do campo."""
        for dados in ({}, {"campo": None}):
            with self.subTest(dados=dados):
                with self.assertRaises(TipoEventoError) as contexto:
                    ValidadorTipoEvento._obter_campo_obrigatorio(
                        dados, "campo"
                    )
                self.assertEqual(
                    contexto.exception.codigo,
                    CODIGO_TIPO_EVENTO_CAMPO_OBRIGATORIO,
                )
                self.assertEqual(
                    contexto.exception.mensagem,
                    "O campo campo é obrigatório.",
                )


class TestValidarCodigosUuid(ValidadorTestCase):
    """Valida a conversão de códigos UUID."""

    def test_converte_uuids_e_textos(self) -> None:
        """Aceita UUID e string, preservando a ordem."""
        self.assertEqual(
            self.validador.validar_codigos_uuid([str(UUID_A), UUID_B]),
            [UUID_A, UUID_B],
        )

    def test_lista_vazia(self) -> None:
        """Devolve lista vazia para entrada vazia."""
        self.assertEqual(self.validador.validar_codigos_uuid([]), [])

    def test_lista_nula(self) -> None:
        """Exige a lista de códigos."""
        self.afirmar_erro(
            CODIGO_TIPO_EVENTO_CAMPO_OBRIGATORIO,
            "O campo codigos_uuid é obrigatório.",
            self.validador.validar_codigos_uuid,
            None,
        )

    def test_codigo_invalido(self) -> None:
        """Recusa qualquer código que não seja um UUID válido."""
        for entrada in (["abc"], [UUID_A, "xyz"], [None], [123]):
            with self.subTest(entrada=entrada):
                self.afirmar_erro(
                    CODIGO_TIPO_EVENTO_CODIGO_UUID_INVALIDO,
                    MENSAGEM_TIPO_EVENTO_CODIGO_UUID_INVALIDO,
                    self.validador.validar_codigos_uuid,
                    entrada,
                )

    def test_entrada_nao_iteravel(self) -> None:
        """Converte o TypeError em erro de domínio."""
        self.afirmar_erro(
            CODIGO_TIPO_EVENTO_CODIGO_UUID_INVALIDO,
            None,
            self.validador.validar_codigos_uuid,
            123,  # type: ignore[arg-type]
        )


class TestMensagens(ValidadorTestCase):
    """Valida os métodos que lançam erros de regra de negócio."""

    def test_descricao_duplicada(self) -> None:
        """Lança erro somente quando há duplicidade."""
        self.validador.mensagem_descricao_duplicada(False)

        self.afirmar_erro(
            CODIGO_TIPO_EVENTO_DESCRICAO_DUPLICADA,
            MENSAGEM_TIPO_EVENTO_DESCRICAO_DUPLICADA,
            self.validador.mensagem_descricao_duplicada,
            True,
        )

    def test_exclusao_bloqueada_por_eventos(self) -> None:
        """Lança erro somente quando o tipo possui eventos."""
        self.validador.mensagem_exclusao_bloqueada_por_eventos(False)

        self.afirmar_erro(
            CODIGO_TIPO_EVENTO_EXCLUSAO_BLOQUEADA_POR_EVENTOS,
            MENSAGEM_TIPO_EVENTO_EXCLUSAO_BLOQUEADA_POR_EVENTOS,
            self.validador.mensagem_exclusao_bloqueada_por_eventos,
            True,
        )

    def test_evento_nao_encontrado(self) -> None:
        """Lança erro somente quando o tipo não existe."""
        self.validador.mensagem_evento_nao_encontrado(True)

        self.afirmar_erro(
            CODIGO_TIPO_EVENTO_NAO_ENCONTRADO,
            MENSAGEM_TIPO_EVENTO_NAO_ENCONTRADO,
            self.validador.mensagem_evento_nao_encontrado,
            False,
        )
