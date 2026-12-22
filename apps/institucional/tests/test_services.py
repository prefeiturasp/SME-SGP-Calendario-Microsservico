"""Testes do serviço de dados institucionais."""

from unittest.mock import MagicMock

import httpx
from django.test import SimpleTestCase

from apps.core.excecoes import ErroDominio
from apps.institucional.client import ClienteInstitucional
from apps.institucional.constants import CODIGO_INSTITUCIONAL_INDISPONIVEL
from apps.institucional.services import ServicoInstitucional


class ServicoInstitucionalTest(SimpleTestCase):
    """Valida a fronteira usada pelos consumidores institucionais."""

    def setUp(self) -> None:
        """Prepara o cliente isolado da rede."""
        self.cliente = MagicMock(spec=ClienteInstitucional)
        self.servico = ServicoInstitucional(self.cliente)

    def test_normaliza_e_indexa_dres(self) -> None:
        """Converte o contrato externo e indexa pelo código EOL."""
        self.cliente.buscar_dres.return_value = [
            {
                "codigoDRE": "108100",
                "nomeDRE": "DRE BUTANTÃ",
                "siglaDRE": "DRE - BT",
            },
            {
                "codigoDRE": "108200",
                "nomeDRE": "DRE CAMPO LIMPO",
                "siglaDRE": "DRE - CL",
            },
        ]

        resultado = self.servico.consultar_dres(["108100", "108200"])

        self.assertEqual(
            resultado["108100"],
            {
                "codigo": "108100",
                "nome": "DRE BUTANTÃ",
                "sigla": "DRE - BT",
            },
        )

    def test_normaliza_e_indexa_ues(self) -> None:
        """Preserva códigos com zeros e normaliza os dados da UE e DRE."""
        self.cliente.buscar_ues.return_value = [
            {
                "codigoEscola": "019251",
                "nomeEscola": "EMEF EXEMPLO",
                "codigoDRE": "108100",
                "nomeDRE": "DRE BUTANTÃ",
                "siglaDRE": "DRE - BT",
                "tipoEscola": "ESCOLA MUNICIPAL DE ENSINO FUNDAMENTAL",
                "siglaTipoEscola": "EMEF",
                "codigoTipoEscola": 1,
                "tipoEscolaId": 1,
                "tipoUnidadeId": 1,
                "subprefeituraId": 13,
                "dreId": "108100",
                "codigoIntegracao": "INT001",
            }
        ]

        resultado = self.servico.consultar_ues(["019251"])

        self.assertEqual(
            resultado["019251"],
            {
                "codigo": "019251",
                "nome": "EMEF EXEMPLO",
                "dre_codigo": "108100",
                "dre_nome": "DRE BUTANTÃ",
                "dre_sigla": "DRE - BT",
                "tipo_escola": ("ESCOLA MUNICIPAL DE ENSINO FUNDAMENTAL"),
                "sigla_tipo_escola": "EMEF",
                "codigo_tipo_escola": 1,
                "tipo_escola_id": 1,
                "tipo_unidade_id": 1,
                "subprefeitura_id": 13,
                "dre_id": "108100",
                "codigo_integracao": "INT001",
            },
        )

    def test_consulta_vazia_nao_chama_o_cliente(self) -> None:
        """Responde vazio localmente quando nenhum código foi pedido."""
        self.assertEqual(self.servico.consultar_dres([]), {})
        self.assertEqual(self.servico.consultar_ues([]), {})
        self.cliente.buscar_dres.assert_not_called()
        self.cliente.buscar_ues.assert_not_called()

    def test_resposta_parcial_mantem_apenas_encontrados(self) -> None:
        """Não inventa registros para códigos ausentes na resposta."""
        self.cliente.buscar_dres.return_value = [
            {
                "codigoDRE": "108100",
                "nomeDRE": "DRE BUTANTÃ",
                "siglaDRE": "DRE - BT",
            }
        ]

        resultado = self.servico.consultar_dres(["108100", "999999"])

        self.assertEqual(set(resultado), {"108100"})

    def test_obtem_registros_e_valida_vinculo(self) -> None:
        """Obtém uma unidade e confirma sua DRE pelos códigos EOL."""
        self.cliente.buscar_ues.return_value = [
            {
                "codigoEscola": "019251",
                "nomeEscola": "EMEF EXEMPLO",
                "codigoDRE": "108100",
                "nomeDRE": "DRE BUTANTÃ",
                "siglaDRE": "DRE - BT",
                "tipoEscola": "ESCOLA MUNICIPAL DE ENSINO FUNDAMENTAL",
                "siglaTipoEscola": "EMEF",
                "codigoTipoEscola": 1,
                "tipoEscolaId": None,
                "tipoUnidadeId": None,
                "subprefeituraId": None,
                "dreId": "108100",
                "codigoIntegracao": None,
            }
        ]

        self.assertIsNotNone(self.servico.obter_ue("019251"))
        self.assertTrue(self.servico.validar_ue_da_dre("019251", "108100"))
        self.assertFalse(self.servico.validar_ue_da_dre("019251", "108200"))

    def test_resposta_sem_conteudo_vira_colecao_vazia(self) -> None:
        """Converte a resposta 204 do cliente em coleção vazia."""
        self.cliente.buscar_dres.return_value = None

        self.assertEqual(self.servico.consultar_dres(["108100"]), {})
        self.assertIsNone(self.servico.obter_dre("108100"))

    def test_recusa_contrato_invalido(self) -> None:
        """Transforma campos ausentes em indisponibilidade institucional."""
        self.cliente.buscar_ues.return_value = [{"codigoEscola": "019251"}]

        with self.assertRaises(ErroDominio) as erro:
            self.servico.consultar_ues(["019251"])

        self.assertEqual(
            erro.exception.codigo, CODIGO_INSTITUCIONAL_INDISPONIVEL
        )

    def test_recusa_codigo_duplicado(self) -> None:
        """Não aceita dois registros institucionais para o mesmo código."""
        dre = {
            "codigoDRE": "108100",
            "nomeDRE": "DRE BUTANTÃ",
            "siglaDRE": "DRE - BT",
        }
        self.cliente.buscar_dres.return_value = [dre, dre]

        with self.assertRaises(ErroDominio) as erro:
            self.servico.consultar_dres(["108100"])

        self.assertEqual(
            erro.exception.codigo, CODIGO_INSTITUCIONAL_INDISPONIVEL
        )

    def test_traduz_falha_http(self) -> None:
        """Expõe erro de domínio quando o MS Institucional falha."""
        requisicao = httpx.Request("POST", "https://institucional/dres/")
        resposta = httpx.Response(500, request=requisicao)
        self.cliente.buscar_dres.side_effect = httpx.HTTPStatusError(
            "erro", request=requisicao, response=resposta
        )

        with self.assertRaises(ErroDominio) as erro:
            self.servico.consultar_dres(["108100"])

        self.assertEqual(
            erro.exception.codigo, CODIGO_INSTITUCIONAL_INDISPONIVEL
        )
