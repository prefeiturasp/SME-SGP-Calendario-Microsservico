"""Testes dos validators do app eventos."""

from collections.abc import Callable
from typing import Any, cast
from uuid import UUID

from django.test import SimpleTestCase

from apps.core.constants import CodigoTipoEvento, LocalOcorrencia, TipoData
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
    CodigoErroEvento,
)
from apps.eventos.exceptions import TipoEventoError
from apps.eventos.validators import ValidadorEvento, ValidadorTipoEvento


def _dados_evento(**alteracoes: Any) -> dict[str, Any]:
    """Monta um payload válido, com as alterações pedidas."""
    dados = {
        "nome": "Evento de teste",
        "descricao": "Texto",
        "data_inicio": "2026-03-10",
        "data_fim": "2026-03-10",
        "tipo_calendario_id": 1,
        "tipo_evento_id": 1,
        "feriado_id": None,
        "dre_id": None,
        "ue_id": None,
        "bimestre": [],
    }
    dados.update(alteracoes)
    return dados


def _tipo(**alteracoes: Any) -> dict[str, Any]:
    """Monta um tipo comum, cadastrável em qualquer nível."""
    tipo = {
        "codigo": CodigoTipoEvento.ORGANIZACAO_ESCOLAR,
        "tipo_data": TipoData.UNICO,
        "local_ocorrencia": LocalOcorrencia.TODOS,
    }
    tipo.update(alteracoes)
    return tipo


def _codigos(dados: dict[str, Any], tipo: dict[str, Any] | None) -> list:
    """Devolve os pares (código, campo) das violações."""
    return [
        (v.codigo, v.campo) for v in ValidadorEvento().validar(dados, tipo)
    ]


class CamposBasicosTest(SimpleTestCase):
    """Obrigatoriedade, tamanho e escopo dos campos fixos."""

    def test_evento_valido_nao_tem_violacao(self) -> None:
        """Payload completo e tipo comum passam."""
        self.assertEqual(
            ValidadorEvento().validar(_dados_evento(), _tipo()), []
        )

    def test_obrigatorios_ausentes(self) -> None:
        """Cada campo obrigatório vazio gera uma violação."""
        for campo in (
            "nome",
            "tipo_calendario_id",
            "tipo_evento_id",
            "data_inicio",
        ):
            with self.subTest(campo=campo):
                for vazio in (None, "", "  "):
                    self.assertEqual(
                        _codigos(_dados_evento(**{campo: vazio}), None),
                        [(CodigoErroEvento.CAMPO_OBRIGATORIO, campo)],
                    )

    def test_id_zero_conta_como_informado(self) -> None:
        """O valor 0 não é tratado como vazio."""
        self.assertEqual(
            _codigos(_dados_evento(tipo_calendario_id=0), None), []
        )

    def test_tamanho_maximo(self) -> None:
        """Nome acima de 200 e descrição acima de 500 são recusados."""
        casos = (("nome", 200), ("descricao", 500))
        for campo, limite in casos:
            with self.subTest(campo=campo):
                self.assertEqual(
                    _codigos(_dados_evento(**{campo: "a" * limite}), None), []
                )
                self.assertEqual(
                    _codigos(
                        _dados_evento(**{campo: "a" * (limite + 1)}), None
                    ),
                    [(CodigoErroEvento.CAMPO_EXCEDE_TAMANHO, campo)],
                )

    def test_ue_sem_dre(self) -> None:
        """UE exige DRE, mesmo sem o tipo carregado."""
        self.assertEqual(
            _codigos(_dados_evento(ue_id="900001"), None),
            [(CodigoErroEvento.ESCOPO_INVALIDO, "dre_id")],
        )

    def test_sem_tipo_so_aplica_regras_dos_campos(self) -> None:
        """Sem tipo, regras de feriado e bimestre não são avaliadas."""
        self.assertEqual(ValidadorEvento().validar(_dados_evento(), None), [])


class RegrasDoTipoTest(SimpleTestCase):
    """Regras que dependem do tipo de evento."""

    def test_descricao_obrigatoria(self) -> None:
        """Tipos 16, 17 e 18 exigem descrição."""
        for codigo in (16, 17, 18):
            with self.subTest(codigo=codigo):
                self.assertEqual(
                    _codigos(
                        _dados_evento(descricao=" "), _tipo(codigo=codigo)
                    ),
                    [(CodigoErroEvento.DESCRICAO_OBRIGATORIA, "descricao")],
                )
                self.assertEqual(
                    ValidadorEvento().validar(
                        _dados_evento(), _tipo(codigo=codigo)
                    ),
                    [],
                )

    def test_descricao_opcional_nos_demais_tipos(self) -> None:
        """Outros tipos aceitam descrição vazia."""
        self.assertEqual(
            ValidadorEvento().validar(_dados_evento(descricao=None), _tipo()),
            [],
        )

    def test_feriado_obrigatorio(self) -> None:
        """O tipo Feriado exige o feriado."""
        tipo = _tipo(codigo=CodigoTipoEvento.FERIADO)

        self.assertEqual(
            _codigos(_dados_evento(), tipo),
            [(CodigoErroEvento.FERIADO_OBRIGATORIO, "feriado_id")],
        )
        self.assertEqual(
            ValidadorEvento().validar(_dados_evento(feriado_id=5), tipo), []
        )

    def test_bimestre_obrigatorio(self) -> None:
        """O Fechamento de Bimestre exige ao menos um bimestre."""
        tipo = _tipo(codigo=CodigoTipoEvento.FECHAMENTO_BIMESTRE)

        ausentes: tuple[list[int] | None, ...] = ([], None)
        for ausente in ausentes:
            self.assertEqual(
                _codigos(_dados_evento(bimestre=ausente), tipo),
                [(CodigoErroEvento.BIMESTRE_OBRIGATORIO, "bimestre")],
            )
        self.assertEqual(
            ValidadorEvento().validar(_dados_evento(bimestre=[10]), tipo), []
        )

    def test_data_fim_obrigatoria_no_inicio_fim(self) -> None:
        """Tipo de início e fim exige a data final."""
        tipo = _tipo(tipo_data=TipoData.INICIO_FIM)

        self.assertEqual(
            _codigos(_dados_evento(data_fim=None), tipo),
            [(CodigoErroEvento.DATA_FIM_OBRIGATORIA, "data_fim")],
        )
        self.assertEqual(ValidadorEvento().validar(_dados_evento(), tipo), [])

    def test_data_fim_opcional_no_tipo_unico(self) -> None:
        """Tipo de data única aceita a data final vazia."""
        self.assertEqual(
            ValidadorEvento().validar(_dados_evento(data_fim=None), _tipo()),
            [],
        )


class NivelDeCadastroTest(SimpleTestCase):
    """Nível do evento contra o local de ocorrência do tipo."""

    SME: dict[str, str] = {}
    DRE: dict[str, str] = {"dre_id": "100000"}
    UE: dict[str, str] = {"dre_id": "100000", "ue_id": "900001"}

    def test_tabela_de_niveis_permitidos(self) -> None:
        """Cada local aceita só os níveis da tabela."""
        casos = {
            LocalOcorrencia.UE: (False, False, True),
            LocalOcorrencia.DRE: (False, True, False),
            LocalOcorrencia.SME: (True, False, False),
            LocalOcorrencia.SME_UE: (True, False, True),
            LocalOcorrencia.TODOS: (True, True, True),
        }
        niveis = (self.SME, self.DRE, self.UE)
        for local, aceitos in casos.items():
            for nivel, aceito in zip(niveis, aceitos, strict=True):
                with self.subTest(local=local, nivel=nivel):
                    violacoes = ValidadorEvento().validar(
                        _dados_evento(**nivel), _tipo(local_ocorrencia=local)
                    )
                    esperado = (
                        []
                        if aceito
                        else [
                            (
                                CodigoErroEvento.LOCAL_OCORRENCIA_INVALIDO,
                                "tipo_evento_id",
                            )
                        ]
                    )
                    self.assertEqual(
                        [(v.codigo, v.campo) for v in violacoes], esperado
                    )

    def test_local_desconhecido_nao_bloqueia(self) -> None:
        """Local fora do catálogo é ignorado."""
        self.assertEqual(
            ValidadorEvento().validar(
                _dados_evento(), _tipo(local_ocorrencia=99)
            ),
            [],
        )

    def test_ue_sem_dre_nao_repete_o_erro_de_nivel(self) -> None:
        """UE sem DRE gera só o erro de escopo."""
        self.assertEqual(
            _codigos(_dados_evento(ue_id="900001"), _tipo(local_ocorrencia=1)),
            [(CodigoErroEvento.ESCOPO_INVALIDO, "dre_id")],
        )

    def test_acumula_violacoes(self) -> None:
        """Erros de regras diferentes aparecem juntos."""
        tipo = _tipo(
            codigo=CodigoTipoEvento.FERIADO, tipo_data=TipoData.INICIO_FIM
        )

        self.assertEqual(
            _codigos(_dados_evento(nome="", data_fim=None), tipo),
            [
                (CodigoErroEvento.CAMPO_OBRIGATORIO, "nome"),
                (CodigoErroEvento.FERIADO_OBRIGATORIO, "feriado_id"),
                (CodigoErroEvento.DATA_FIM_OBRIGATORIA, "data_fim"),
            ],
        )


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
            cast(int, pagina),
            cast(int, tamanho),
            descricao=cast(str, argumentos["descricao"]),
            local_ocorrencia=cast(int | None, argumentos["local_ocorrencia"]),
            letivo=cast(int | None, argumentos["letivo"]),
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
