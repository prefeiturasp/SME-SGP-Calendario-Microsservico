"""Testes das validações próprias do cadastro de eventos."""

from typing import Any

from django.test import SimpleTestCase

from apps.core.constants import LocalOcorrencia, TipoData, TipoEvento
from apps.eventos.erros import CodigoErroEvento
from apps.eventos.validators import ValidadorEvento


def _dados(**alteracoes: Any) -> dict[str, Any]:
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
        "codigo": TipoEvento.ORGANIZACAO_ESCOLAR,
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
        self.assertEqual(ValidadorEvento().validar(_dados(), _tipo()), [])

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
                        _codigos(_dados(**{campo: vazio}), None),
                        [(CodigoErroEvento.CAMPO_OBRIGATORIO, campo)],
                    )

    def test_id_zero_conta_como_informado(self) -> None:
        """O valor 0 não é tratado como vazio."""
        self.assertEqual(_codigos(_dados(tipo_calendario_id=0), None), [])

    def test_tamanho_maximo(self) -> None:
        """Nome acima de 200 e descrição acima de 500 são recusados."""
        casos = (("nome", 200), ("descricao", 500))
        for campo, limite in casos:
            with self.subTest(campo=campo):
                self.assertEqual(
                    _codigos(_dados(**{campo: "a" * limite}), None), []
                )
                self.assertEqual(
                    _codigos(_dados(**{campo: "a" * (limite + 1)}), None),
                    [(CodigoErroEvento.CAMPO_EXCEDE_TAMANHO, campo)],
                )

    def test_ue_sem_dre(self) -> None:
        """UE exige DRE, mesmo sem o tipo carregado."""
        self.assertEqual(
            _codigos(_dados(ue_id="900001"), None),
            [(CodigoErroEvento.ESCOPO_INVALIDO, "dre_id")],
        )

    def test_sem_tipo_so_aplica_regras_dos_campos(self) -> None:
        """Sem tipo, regras de feriado e bimestre não são avaliadas."""
        self.assertEqual(ValidadorEvento().validar(_dados(), None), [])


class RegrasDoTipoTest(SimpleTestCase):
    """Regras que dependem do tipo de evento."""

    def test_descricao_obrigatoria(self) -> None:
        """Tipos 16, 17 e 18 exigem descrição."""
        for codigo in (16, 17, 18):
            with self.subTest(codigo=codigo):
                self.assertEqual(
                    _codigos(_dados(descricao=" "), _tipo(codigo=codigo)),
                    [(CodigoErroEvento.DESCRICAO_OBRIGATORIA, "descricao")],
                )
                self.assertEqual(
                    ValidadorEvento().validar(_dados(), _tipo(codigo=codigo)),
                    [],
                )

    def test_descricao_opcional_nos_demais_tipos(self) -> None:
        """Outros tipos aceitam descrição vazia."""
        self.assertEqual(
            ValidadorEvento().validar(_dados(descricao=None), _tipo()), []
        )

    def test_feriado_obrigatorio(self) -> None:
        """O tipo Feriado exige o feriado."""
        tipo = _tipo(codigo=TipoEvento.FERIADO)

        self.assertEqual(
            _codigos(_dados(), tipo),
            [(CodigoErroEvento.FERIADO_OBRIGATORIO, "feriado_id")],
        )
        self.assertEqual(
            ValidadorEvento().validar(_dados(feriado_id=5), tipo), []
        )

    def test_bimestre_obrigatorio(self) -> None:
        """O Fechamento de Bimestre exige ao menos um bimestre."""
        tipo = _tipo(codigo=TipoEvento.FECHAMENTO_BIMESTRE)

        for ausente in ([], None):
            self.assertEqual(
                _codigos(_dados(bimestre=ausente), tipo),
                [(CodigoErroEvento.BIMESTRE_OBRIGATORIO, "bimestre")],
            )
        self.assertEqual(
            ValidadorEvento().validar(_dados(bimestre=[10]), tipo), []
        )

    def test_data_fim_obrigatoria_no_inicio_fim(self) -> None:
        """Tipo de início e fim exige a data final."""
        tipo = _tipo(tipo_data=TipoData.INICIO_FIM)

        self.assertEqual(
            _codigos(_dados(data_fim=None), tipo),
            [(CodigoErroEvento.DATA_FIM_OBRIGATORIA, "data_fim")],
        )
        self.assertEqual(ValidadorEvento().validar(_dados(), tipo), [])

    def test_data_fim_opcional_no_tipo_unico(self) -> None:
        """Tipo de data única aceita a data final vazia."""
        self.assertEqual(
            ValidadorEvento().validar(_dados(data_fim=None), _tipo()), []
        )


class NivelDeCadastroTest(SimpleTestCase):
    """Nível do evento contra o local de ocorrência do tipo."""

    SME = {}
    DRE = {"dre_id": "100000"}
    UE = {"dre_id": "100000", "ue_id": "900001"}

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
                        _dados(**nivel), _tipo(local_ocorrencia=local)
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
            ValidadorEvento().validar(_dados(), _tipo(local_ocorrencia=99)), []
        )

    def test_ue_sem_dre_nao_repete_o_erro_de_nivel(self) -> None:
        """UE sem DRE gera só o erro de escopo."""
        self.assertEqual(
            _codigos(_dados(ue_id="900001"), _tipo(local_ocorrencia=1)),
            [(CodigoErroEvento.ESCOPO_INVALIDO, "dre_id")],
        )

    def test_acumula_violacoes(self) -> None:
        """Erros de regras diferentes aparecem juntos."""
        tipo = _tipo(codigo=TipoEvento.FERIADO, tipo_data=TipoData.INICIO_FIM)

        self.assertEqual(
            _codigos(_dados(nome="", data_fim=None), tipo),
            [
                (CodigoErroEvento.CAMPO_OBRIGATORIO, "nome"),
                (CodigoErroEvento.FERIADO_OBRIGATORIO, "feriado_id"),
                (CodigoErroEvento.DATA_FIM_OBRIGATORIA, "data_fim"),
            ],
        )
