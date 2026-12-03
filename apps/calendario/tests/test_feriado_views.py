"""Testes dos endpoints de tipo de feriado."""

from datetime import date
from typing import Any
from uuid import UUID, uuid4

from django.test import TestCase, override_settings
from django.urls import reverse
from rest_framework.test import APIClient

from apps.calendario.constants import (
    PAGINACAO_INVALIDA,
    TIPO_FERIADO_FILTRO_INVALIDO,
    TIPO_FERIADO_INVALIDO,
    AbrangenciaFeriado,
)
from apps.calendario.erros import (
    CODIGO_FERIADO_BLOQUEADO_POR_EVENTOS,
    CODIGO_FERIADO_DATA_INVALIDA,
    CODIGO_FERIADO_EXCLUSAO_NAO_PERMITIDA,
    CODIGO_FERIADO_NAO_ENCONTRADO,
    CODIGO_FERIADO_NOME_DUPLICADO,
    MENSAGEM_FERIADO_ABRANGENCIA_INVALIDA,
    MENSAGEM_FERIADO_DATA_29_FEVEREIRO,
    MENSAGEM_FERIADO_DATA_OBRIGATORIA,
    MENSAGEM_FERIADO_EXCLUSAO_NAO_PERMITIDA,
    MENSAGEM_FERIADO_NOME_OBRIGATORIO,
    MENSAGEM_FERIADO_SELECAO_VAZIA,
    MENSAGEM_FERIADO_SITUACAO_INVALIDA,
    MENSAGEM_FERIADO_TIPO_INVALIDO,
    MENSAGEM_FERIADO_UUID_INVALIDO,
)
from apps.calendario.models import FeriadoCalendario
from apps.calendario.tests.cenarios_feriado import (
    criar_feriado,
    vincular_evento,
)
from apps.core.constants import TipoFeriado
from apps.core.tests.test_bearer import (
    AUDIENCIA_TESTE,
    CHAVE_TESTE,
    EMISSOR_TESTE,
    gerar_token,
)
from apps.core.tests.usuarios import USUARIO_TESTE, autenticar_usuario

CHAVE = "chave-de-teste"
URL_LISTA = "/api/v1/calendarios/tipos-feriado"
URL_LOTE = "/api/v1/calendarios/tipos-feriado/excluir"


def corpo_valido(**alteracoes: Any) -> dict[str, Any]:
    """Monta o corpo de cadastro de um feriado fixo.

    Args:
        **alteracoes: Campos a sobrescrever.

    Returns:
        Corpo JSON da requisição.
    """
    corpo: dict[str, Any] = {
        "nome": "Natal",
        "abrangencia": AbrangenciaFeriado.NACIONAL,
        "tipo": TipoFeriado.FIXO,
        "data_feriado": "2026-12-25",
        "ativo": True,
    }
    corpo.update(alteracoes)
    return corpo


def url_detalhe(codigo: UUID | str) -> str:
    """Monta a URL de um tipo de feriado.

    Args:
        codigo: Código do tipo de feriado.

    Returns:
        Caminho do endpoint de detalhe.
    """
    return f"{URL_LISTA}/{codigo}"


@override_settings(API_KEY=CHAVE, API_KEY_HEADER="X-API-Key")
class FeriadoViewsTest(TestCase):
    """Base com cliente autenticado."""

    def setUp(self) -> None:
        """Autentica o cliente para testar o CRUD."""
        self.cliente = APIClient()
        autenticar_usuario(self.cliente)

    def assert_erro(
        self, resposta: Any, status: int, codigo: str
    ) -> list[str]:
        """Confere o formato padrão de erro da API.

        Args:
            resposta: Resposta HTTP.
            status: Status esperado.
            codigo: Código de erro esperado.

        Returns:
            As mensagens do erro.
        """
        self.assertEqual(resposta.status_code, status)
        corpo: dict[str, Any] = resposta.json()
        self.assertEqual(set(corpo), {"codigo", "mensagens"})
        self.assertEqual(corpo["codigo"], codigo)
        mensagens: list[str] = corpo["mensagens"]
        return mensagens


class RotasTest(FeriadoViewsTest):
    """Rotas e autenticação."""

    def test_rotas_ficam_em_api_v1_calendarios_sem_barra_final(self) -> None:
        """Os caminhos seguem o prefixo e o formato do domínio."""
        codigo = uuid4()

        self.assertEqual(reverse("tipo-feriado-lista"), URL_LISTA)
        self.assertEqual(
            reverse("tipo-feriado-detalhe", args=[codigo]),
            url_detalhe(codigo),
        )
        self.assertEqual(reverse("tipo-feriado-excluir"), URL_LOTE)

    def test_codigo_que_nao_e_uuid_nao_tem_rota(self) -> None:
        """A rota do detalhe só aceita o código UUID."""
        self.assertEqual(self.cliente.get(f"{URL_LISTA}/7").status_code, 404)

    def test_exclusao_em_lote_so_aceita_delete(self) -> None:
        """A exclusão em lote segue o padrão DELETE com corpo."""
        resposta = self.cliente.post(URL_LOTE, {}, format="json")

        self.assertEqual(resposta.status_code, 405)

    def test_api_key_sozinha_recebe_401(self) -> None:
        """Exige Bearer na lista, no detalhe e na exclusão em lote."""
        cliente = APIClient()
        cliente.credentials(HTTP_X_API_KEY=CHAVE)
        for resposta in (
            cliente.get(URL_LISTA),
            cliente.get(url_detalhe(uuid4())),
            cliente.delete(URL_LOTE, {}, format="json"),
        ):
            self.assert_erro(resposta, 401, "NOT_AUTHENTICATED")

    @override_settings(
        BEARER_TOKEN_SIGNING_KEY=CHAVE_TESTE,
        BEARER_TOKEN_ISSUER=EMISSOR_TESTE,
        BEARER_TOKEN_AUDIENCE=AUDIENCIA_TESTE,
    )
    def test_permissoes_por_operacao(self) -> None:
        """Aplica as permissões em cada operação."""
        detalhe = url_detalhe(uuid4())
        operacoes = (
            ("get", URL_LISTA, ("80", "91", "88"), 200),
            ("get", detalhe, ("80",), 404),
            ("post", URL_LISTA, ("81", "83"), 400),
            ("put", detalhe, ("81", "83"), 400),
            ("delete", detalhe, ("82",), 404),
            ("delete", URL_LOTE, ("82",), 400),
        )
        cliente = APIClient()
        for metodo, url, permitidas, status in operacoes:
            for role in ("80", "81", "82", "83", "88", "91"):
                with self.subTest(metodo=metodo, url=url, role=role):
                    token = gerar_token(roles=[role])
                    cliente.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
                    resposta = getattr(cliente, metodo)(url)
                    esperado = status if role in permitidas else 403
                    self.assertEqual(resposta.status_code, esperado)


class ListarTest(FeriadoViewsTest):
    """GET da listagem."""

    def test_lista_ativos_paginados_a_partir_da_pagina_1(self) -> None:
        """Responde a página com código, nome, abrangência e tipo."""
        natal = criar_feriado("Natal")
        criar_feriado("Inativo", ativo=False)

        resposta = self.cliente.get(URL_LISTA)

        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(
            resposta.json(),
            {
                "itens": [
                    {
                        "codigo_uuid": str(natal.codigo_uuid),
                        "nome": "Natal",
                        "abrangencia": 1,
                        "tipo": 1,
                    }
                ],
                "tamanho_pagina": 10,
                "total_itens": 1,
                "pagina_atual": 1,
            },
        )

    def test_aplica_filtros_e_paginacao(self) -> None:
        """Filtros e paginação vêm da query string."""
        criar_feriado("Natal")
        criar_feriado(
            "Aniversario de Sao Paulo",
            abrangencia=AbrangenciaFeriado.MUNICIPAL,
        )
        criar_feriado(
            "Aniversario de Santos", abrangencia=AbrangenciaFeriado.MUNICIPAL
        )

        resposta = self.cliente.get(
            URL_LISTA,
            {
                "nome": "aniversario",
                "abrangencia": "3",
                "tipo": "1",
                "pagina_atual": "2",
                "tamanho_pagina": "1",
            },
        )

        corpo = resposta.json()
        self.assertEqual(
            [item["nome"] for item in corpo["itens"]],
            ["Aniversario de Sao Paulo"],
        )
        self.assertEqual(corpo["total_itens"], 2)
        self.assertEqual(corpo["pagina_atual"], 2)

    def test_recusa_paginacao_invalida(self) -> None:
        """Página e tamanho seguem a paginação comum do domínio."""
        for parametros in (
            {"tamanho_pagina": 0},
            {"tamanho_pagina": 101},
            {"pagina_atual": 0},
        ):
            with self.subTest(parametros=parametros):
                self.assert_erro(
                    self.cliente.get(URL_LISTA, parametros),
                    400,
                    PAGINACAO_INVALIDA,
                )

    def test_recusa_filtro_invalido(self) -> None:
        """Abrangência e tipo fora do domínio são 400 com a mensagem."""
        mensagens = self.assert_erro(
            self.cliente.get(URL_LISTA, {"abrangencia": 9, "tipo": 5}),
            400,
            TIPO_FERIADO_FILTRO_INVALIDO,
        )

        self.assertEqual(
            mensagens,
            [
                MENSAGEM_FERIADO_ABRANGENCIA_INVALIDA,
                MENSAGEM_FERIADO_TIPO_INVALIDO,
            ],
        )


class ConsultarTest(FeriadoViewsTest):
    """GET do detalhe."""

    def test_consulta_com_vinculo_e_auditoria(self) -> None:
        """Traz todos os campos, o vínculo e a auditoria, sem o id."""
        feriado = criar_feriado("Natal")
        vincular_evento(feriado)

        resposta = self.cliente.get(url_detalhe(feriado.codigo_uuid))

        self.assertEqual(resposta.status_code, 200)
        corpo = resposta.json()
        self.assertEqual(corpo["codigo_uuid"], str(feriado.codigo_uuid))
        self.assertEqual(corpo["data_feriado"], "1900-12-25")
        self.assertTrue(corpo["possui_eventos"])
        self.assertTrue(corpo["ativo"])
        self.assertEqual(corpo["criado_por"], "Sistema")
        self.assertEqual(
            set(corpo),
            {
                "codigo_uuid",
                "nome",
                "abrangencia",
                "tipo",
                "data_feriado",
                "ativo",
                "possui_eventos",
                "criado_em",
                "criado_por",
                "criado_rf",
                "alterado_em",
                "alterado_por",
                "alterado_rf",
            },
        )

    def test_inexistente_e_404(self) -> None:
        """Código inexistente responde 404 padronizado."""
        self.assert_erro(
            self.cliente.get(url_detalhe(uuid4())),
            404,
            CODIGO_FERIADO_NAO_ENCONTRADO,
        )


class CadastrarTest(FeriadoViewsTest):
    """POST do cadastro."""

    def test_cadastra_e_responde_201_com_location(self) -> None:
        """Cria o tipo e devolve o registro completo e a rota dele."""
        resposta = self.cliente.post(URL_LISTA, corpo_valido(), format="json")

        self.assertEqual(resposta.status_code, 201)
        corpo = resposta.json()
        self.assertEqual(corpo["nome"], "Natal")
        self.assertEqual(corpo["data_feriado"], "1900-12-25")
        self.assertFalse(corpo["possui_eventos"])
        self.assertEqual(
            resposta.headers["Location"], url_detalhe(corpo["codigo_uuid"])
        )
        feriado = FeriadoCalendario.objects.get(
            codigo_uuid=corpo["codigo_uuid"]
        )
        self.assertEqual(feriado.criado_por, USUARIO_TESTE.auditoria.nome)
        self.assertEqual(feriado.criado_rf, USUARIO_TESTE.auditoria.rf)

    def test_campos_obrigatorios_ausentes_sao_400_com_todas_as_mensagens(
        self,
    ) -> None:
        """Cada campo ausente traz a própria mensagem."""
        mensagens = self.assert_erro(
            self.cliente.post(URL_LISTA, {}, format="json"),
            400,
            TIPO_FERIADO_INVALIDO,
        )

        self.assertEqual(
            mensagens,
            [
                MENSAGEM_FERIADO_NOME_OBRIGATORIO,
                MENSAGEM_FERIADO_ABRANGENCIA_INVALIDA,
                MENSAGEM_FERIADO_TIPO_INVALIDO,
                MENSAGEM_FERIADO_DATA_OBRIGATORIA,
                MENSAGEM_FERIADO_SITUACAO_INVALIDA,
            ],
        )

    def test_regra_do_service_e_400(self) -> None:
        """Fixo em 29/02 é recusado pelo service com 400."""
        mensagens = self.assert_erro(
            self.cliente.post(
                URL_LISTA,
                corpo_valido(data_feriado="2028-02-29"),
                format="json",
            ),
            400,
            CODIGO_FERIADO_DATA_INVALIDA,
        )

        self.assertEqual(mensagens, [MENSAGEM_FERIADO_DATA_29_FEVEREIRO])

    def test_nome_repetido_e_409(self) -> None:
        """Nome em uso responde 409."""
        criar_feriado("Natal")

        self.assert_erro(
            self.cliente.post(URL_LISTA, corpo_valido(), format="json"),
            409,
            CODIGO_FERIADO_NOME_DUPLICADO,
        )


class AlterarTest(FeriadoViewsTest):
    """PUT da alteração."""

    def test_altera_e_responde_200(self) -> None:
        """Grava os novos valores."""
        feriado = criar_feriado("Natal")

        resposta = self.cliente.put(
            url_detalhe(feriado.codigo_uuid),
            corpo_valido(nome="Natal de Jesus", ativo=False),
            format="json",
        )

        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(resposta.json()["nome"], "Natal de Jesus")
        self.assertIsNotNone(resposta.json()["alterado_em"])

    def test_corpo_invalido_e_400(self) -> None:
        """A alteração valida o corpo como o cadastro."""
        feriado = criar_feriado("Natal")

        self.assert_erro(
            self.cliente.put(
                url_detalhe(feriado.codigo_uuid),
                corpo_valido(tipo=9),
                format="json",
            ),
            400,
            TIPO_FERIADO_INVALIDO,
        )

    def test_vinculado_e_409(self) -> None:
        """Tipo com evento não pode ser alterado."""
        feriado = criar_feriado("Natal")
        vincular_evento(feriado)

        self.assert_erro(
            self.cliente.put(
                url_detalhe(feriado.codigo_uuid),
                corpo_valido(),
                format="json",
            ),
            409,
            CODIGO_FERIADO_BLOQUEADO_POR_EVENTOS,
        )

    def test_inexistente_e_404(self) -> None:
        """Código inexistente responde 404."""
        self.assert_erro(
            self.cliente.put(
                url_detalhe(uuid4()), corpo_valido(), format="json"
            ),
            404,
            CODIGO_FERIADO_NAO_ENCONTRADO,
        )


class ExcluirTest(FeriadoViewsTest):
    """DELETE individual e POST da exclusão em lote."""

    def test_exclui_um_e_responde_204(self) -> None:
        """A linha fica na base, marcada como excluída."""
        feriado = criar_feriado("Natal")

        resposta = self.cliente.delete(url_detalhe(feriado.codigo_uuid))

        self.assertEqual(resposta.status_code, 204)
        feriado.refresh_from_db()
        self.assertTrue(feriado.excluido)

    def test_excluir_vinculado_e_409(self) -> None:
        """Tipo com evento não pode ser excluído."""
        feriado = criar_feriado("Natal")
        vincular_evento(feriado)

        self.assert_erro(
            self.cliente.delete(url_detalhe(feriado.codigo_uuid)),
            409,
            CODIGO_FERIADO_BLOQUEADO_POR_EVENTOS,
        )

    def test_exclui_lote_e_responde_204(self) -> None:
        """Exclui todos os códigos enviados."""
        natal = criar_feriado("Natal")
        finados = criar_feriado("Finados", data_feriado=date(1900, 11, 2))

        resposta = self.cliente.delete(
            URL_LOTE,
            {
                "codigos_uuid": [
                    str(natal.codigo_uuid),
                    str(finados.codigo_uuid),
                ]
            },
            format="json",
        )

        self.assertEqual(resposta.status_code, 204)
        self.assertEqual(
            FeriadoCalendario.objects.filter(excluido=True).count(), 2
        )

    def test_lote_recusado_e_409_com_motivo_de_cada_recusa(self) -> None:
        """Nenhum é excluído e as mensagens trazem cada motivo."""
        natal = criar_feriado("Natal")
        vincular_evento(natal)
        finados = criar_feriado("Finados")

        mensagens = self.assert_erro(
            self.cliente.delete(
                URL_LOTE,
                {
                    "codigos_uuid": [
                        str(natal.codigo_uuid),
                        str(finados.codigo_uuid),
                    ]
                },
                format="json",
            ),
            409,
            CODIGO_FERIADO_EXCLUSAO_NAO_PERMITIDA,
        )

        self.assertEqual(mensagens[0], MENSAGEM_FERIADO_EXCLUSAO_NAO_PERMITIDA)
        self.assertIn("Natal", mensagens[1])
        finados.refresh_from_db()
        self.assertFalse(finados.excluido)

    def test_lote_vazio_ou_invalido_e_400(self) -> None:
        """A lista precisa ter ao menos um UUID válido."""
        for corpo, mensagem in (
            ({"codigos_uuid": []}, MENSAGEM_FERIADO_SELECAO_VAZIA),
            ({}, MENSAGEM_FERIADO_SELECAO_VAZIA),
            ({"codigos_uuid": "abc"}, MENSAGEM_FERIADO_SELECAO_VAZIA),
            ({"codigos_uuid": ["7"]}, MENSAGEM_FERIADO_UUID_INVALIDO),
        ):
            with self.subTest(corpo=corpo):
                mensagens = self.assert_erro(
                    self.cliente.delete(URL_LOTE, corpo, format="json"),
                    400,
                    TIPO_FERIADO_INVALIDO,
                )
                self.assertEqual(mensagens, [mensagem])


class DocumentacaoTest(FeriadoViewsTest):
    """Contrato publicado no OpenAPI."""

    def test_schema_documenta_o_corpo_da_exclusao_em_lote(self) -> None:
        """O DELETE do lote mostra o corpo com ``codigos_uuid``."""
        operacao = (
            APIClient().get(reverse("schema"), {"format": "json"}).json()
        )["paths"][URL_LOTE]["delete"]

        self.assertIn("application/json", operacao["requestBody"]["content"])

    def test_schema_documenta_os_endpoints_com_bearer(self) -> None:
        """Documenta os métodos e a autenticação Bearer dos endpoints."""
        caminhos = (
            APIClient().get(reverse("schema"), {"format": "json"}).json()
        )["paths"]
        detalhe = f"{URL_LISTA}/{{codigo_uuid}}"

        self.assertEqual(set(caminhos[URL_LISTA]), {"get", "post"})
        self.assertEqual(set(caminhos[detalhe]), {"get", "put", "delete"})
        self.assertEqual(set(caminhos[URL_LOTE]), {"delete"})
        for caminho in (URL_LISTA, detalhe, URL_LOTE):
            for metodo, operacao in caminhos[caminho].items():
                with self.subTest(caminho=caminho, metodo=metodo):
                    self.assertEqual(operacao["security"], [{"Bearer": []}])
