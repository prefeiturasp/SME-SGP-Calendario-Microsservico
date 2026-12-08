"""Testes das views do app reaberturas."""

from datetime import date
from unittest.mock import MagicMock, patch
from uuid import UUID

from django.core.checks import Tags, run_checks
from django.test import SimpleTestCase, override_settings
from django.urls import reverse
from rest_framework.test import APIClient

from apps.core.permissoes import obter_permissoes_exigidas
from apps.core.permissoes_novosgp import Permissao
from apps.core.tests.test_bearer import (
    AUDIENCIA_TESTE,
    CHAVE_TESTE,
    EMISSOR_TESTE,
    gerar_token,
)
from apps.core.tests.usuarios import autenticar_usuario
from apps.reaberturas.api import views
from apps.reaberturas.erros import CodigoErroReabertura, erro_reabertura

SERVICO = "apps.reaberturas.api.views.ServicoReabertura"
CALENDARIO = "00000000-0000-0000-0000-000000000001"
REABERTURA = "00000000-0000-0000-0000-000000000002"
CONSULTA = Permissao.PERIODO_FECHAMENTO_REABERTURA_CONSULTA
OUTRAS_PERMISSOES = (
    Permissao.PERIODO_FECHAMENTO_REABERTURA_INCLUSAO,
    Permissao.PERIODO_FECHAMENTO_REABERTURA_EXCLUSAO,
    Permissao.PERIODO_FECHAMENTO_REABERTURA_ALTERACAO,
)
DETALHE = {
    "codigo_uuid": UUID(REABERTURA),
    "descricao": "Reabertura de teste",
    "data_inicio": date(2026, 7, 4),
    "data_fim": date(2026, 9, 14),
    "bimestres": [1, 2],
    "quantidade_bimestres_calendario": 4,
    "tipo_calendario_uuid": UUID(CALENDARIO),
    "dre_codigo": "100000",
    "ue_codigo": None,
    "abrangencia": "DRE",
    "criado_em": None,
    "criado_por": None,
    "criado_rf": None,
    "alterado_em": None,
    "alterado_por": None,
    "alterado_rf": None,
}


class ViewsReaberturaBase(SimpleTestCase):
    """Prepara o cliente autenticado e o serviço substituído."""

    def setUp(self) -> None:
        """Autentica o cliente e substitui o serviço."""
        self.cliente = APIClient()
        autenticar_usuario(self.cliente, permissoes=[CONSULTA])
        patcher = patch(SERVICO)
        self.addCleanup(patcher.stop)
        self.servico: MagicMock = patcher.start().return_value


class ListarTest(ViewsReaberturaBase):
    """Confere a rota de lista."""

    def test_lista_a_pagina(self) -> None:
        """Devolve a página no formato do contrato."""
        self.servico.listar.return_value = {
            "itens": [
                {
                    key: DETALHE[key]
                    for key in (
                        "codigo_uuid",
                        "descricao",
                        "data_inicio",
                        "data_fim",
                        "bimestres",
                        "quantidade_bimestres_calendario",
                    )
                }
            ],
            "tamanho_pagina": 10,
            "total_itens": 1,
            "pagina_atual": 1,
        }

        resposta = self.cliente.get(
            reverse("reaberturas-lista"),
            {"tipo_calendario_uuid": CALENDARIO, "dre_codigo": "100000"},
        )

        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(
            resposta.json(),
            {
                "itens": [
                    {
                        "codigo_uuid": REABERTURA,
                        "descricao": "Reabertura de teste",
                        "data_inicio": "2026-07-04",
                        "data_fim": "2026-09-14",
                        "bimestres": [1, 2],
                        "quantidade_bimestres_calendario": 4,
                    }
                ],
                "tamanho_pagina": 10,
                "total_itens": 1,
                "pagina_atual": 1,
            },
        )
        filtro = self.servico.listar.call_args.args[0]
        self.assertEqual(filtro["tipo_calendario_uuid"], UUID(CALENDARIO))
        self.assertEqual(filtro["dre_codigo"], "100000")

    def test_sem_calendario_400_detalhado(self) -> None:
        """O erro de validação sai com o campo."""
        resposta = self.cliente.get(reverse("reaberturas-lista"))

        self.assertEqual(resposta.status_code, 400)
        corpo = resposta.json()
        self.assertEqual(corpo["codigo"], "VALIDACAO")
        self.assertEqual(corpo["erros"][0]["campo"], "tipo_calendario_uuid")
        self.servico.listar.assert_not_called()

    def test_erros_do_servico(self) -> None:
        """UE sem DRE é 400 e calendário inexistente é 404."""
        casos = (
            (CodigoErroReabertura.UE_SEM_DRE, 400),
            (CodigoErroReabertura.CALENDARIO_NAO_ENCONTRADO, 404),
        )
        for codigo, status in casos:
            with self.subTest(codigo=codigo):
                self.servico.listar.side_effect = erro_reabertura(codigo)

                resposta = self.cliente.get(
                    reverse("reaberturas-lista"),
                    {"tipo_calendario_uuid": CALENDARIO},
                )

                self.assertEqual(resposta.status_code, status)
                self.assertEqual(resposta.json()["codigo"], codigo.value)
                self.assertEqual(resposta.json()["erros"], [])


class ObterTest(ViewsReaberturaBase):
    """Confere a rota de detalhe."""

    def test_obtem_o_detalhe(self) -> None:
        """Devolve o detalhe pelo código UUID."""
        self.servico.obter.return_value = DETALHE

        resposta = self.cliente.get(
            reverse("reaberturas-detalhe", args=[REABERTURA])
        )

        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(resposta.json()["abrangencia"], "DRE")
        self.assertEqual(resposta.json()["tipo_calendario_uuid"], CALENDARIO)
        self.servico.obter.assert_called_once_with(UUID(REABERTURA))

    def test_inexistente_404(self) -> None:
        """Reabertura ausente responde 404 com a mensagem do domínio."""
        self.servico.obter.side_effect = erro_reabertura(
            CodigoErroReabertura.REABERTURA_NAO_ENCONTRADA
        )

        resposta = self.cliente.get(
            reverse("reaberturas-detalhe", args=[REABERTURA])
        )

        self.assertEqual(resposta.status_code, 404)
        self.assertEqual(
            resposta.json()["mensagem"],
            "Não foi possível localizar esta Reabertura de Fechamento.",
        )

    def test_codigo_que_nao_e_uuid_nao_tem_rota(self) -> None:
        """O id inteiro não identifica a reabertura."""
        resposta = self.cliente.get("/api/v1/reaberturas/10/")

        self.assertEqual(resposta.status_code, 404)
        self.servico.obter.assert_not_called()


class PermissaoTest(ViewsReaberturaBase):
    """Confere a permissão exigida em cada rota."""

    def test_rotas_exigem_a_consulta(self) -> None:
        """Só a permissão de consulta autoriza as leituras."""
        for operacao in (
            views.ReaberturasView.get,
            views.ReaberturaDetalheView.get,
        ):
            with self.subTest(operacao=operacao.__qualname__):
                self.assertEqual(obter_permissoes_exigidas(operacao), {"76"})

    def test_outras_permissoes_da_reabertura_recebem_403(self) -> None:
        """Incluir, alterar ou excluir não autoriza consultar."""
        autenticar_usuario(self.cliente, permissoes=OUTRAS_PERMISSOES)

        for url in (
            reverse("reaberturas-lista")
            + f"?tipo_calendario_uuid={CALENDARIO}",
            reverse("reaberturas-detalhe", args=[REABERTURA]),
        ):
            with self.subTest(url=url):
                self.assertEqual(self.cliente.get(url).status_code, 403)
        self.servico.listar.assert_not_called()
        self.servico.obter.assert_not_called()

    def test_check_de_protecao_aceita_as_rotas(self) -> None:
        """Todas as rotas novas declaram Bearer e permissão."""
        self.assertEqual(run_checks(tags=[Tags.urls]), [])


@override_settings(
    BEARER_TOKEN_SIGNING_KEY=CHAVE_TESTE,
    BEARER_TOKEN_ISSUER=EMISSOR_TESTE,
    BEARER_TOKEN_AUDIENCE=AUDIENCIA_TESTE,
)
class TokenTest(SimpleTestCase):
    """Confere as rotas com o JWT do NOVO-SGP."""

    def setUp(self) -> None:
        """Substitui o serviço."""
        patcher = patch(SERVICO)
        self.addCleanup(patcher.stop)
        self.servico: MagicMock = patcher.start().return_value
        self.servico.obter.return_value = DETALHE
        self.url = reverse("reaberturas-detalhe", args=[REABERTURA])

    def test_sem_token_ou_token_invalido_401(self) -> None:
        """Nenhuma rota de reabertura é pública."""
        cliente = APIClient()
        lista = reverse("reaberturas-lista")

        for url in (lista, self.url):
            with self.subTest(url=url):
                self.assertEqual(cliente.get(url).status_code, 401)
                self.assertEqual(
                    cliente.get(
                        url, HTTP_AUTHORIZATION="Bearer invalido"
                    ).status_code,
                    401,
                )
        self.servico.obter.assert_not_called()

    def test_token_com_e_sem_a_permissao(self) -> None:
        """O perfil precisa da permissão 76."""
        cliente = APIClient()
        com = gerar_token(roles=["76"])
        sem = gerar_token(roles=["77", "78", "79"])

        self.assertEqual(
            cliente.get(
                self.url, HTTP_AUTHORIZATION=f"Bearer {com}"
            ).status_code,
            200,
        )
        self.assertEqual(
            cliente.get(
                self.url, HTTP_AUTHORIZATION=f"Bearer {sem}"
            ).status_code,
            403,
        )


CORPO = {
    "tipo_calendario_uuid": CALENDARIO,
    "dre_codigo": "100000",
    "ue_codigo": None,
    "descricao": "Reabertura de teste",
    "data_inicio": "2026-07-04",
    "data_fim": "2026-09-14",
    "bimestres": [1, 2],
}
INCLUSAO = Permissao.PERIODO_FECHAMENTO_REABERTURA_INCLUSAO
ALTERACAO = Permissao.PERIODO_FECHAMENTO_REABERTURA_ALTERACAO
EXCLUSAO = Permissao.PERIODO_FECHAMENTO_REABERTURA_EXCLUSAO


class EscritaViewsBase(ViewsReaberturaBase):
    """Autentica com todas as permissões da reabertura."""

    def setUp(self) -> None:
        """Libera as quatro operações."""
        super().setUp()
        autenticar_usuario(
            self.cliente, permissoes=[CONSULTA, INCLUSAO, ALTERACAO, EXCLUSAO]
        )


class CadastrarViewTest(EscritaViewsBase):
    """Confere a rota de cadastro."""

    def test_cadastra_com_o_usuario_do_token(self) -> None:
        """Responde 201 com o detalhe e repassa nome e RF do token."""
        self.servico.cadastrar.return_value = DETALHE

        resposta = self.cliente.post(
            reverse("reaberturas-lista"), CORPO, format="json"
        )

        self.assertEqual(resposta.status_code, 201)
        self.assertEqual(resposta.json()["codigo_uuid"], REABERTURA)
        dados, usuario = self.servico.cadastrar.call_args.args
        self.assertEqual(dados["tipo_calendario_uuid"], UUID(CALENDARIO))
        self.assertEqual(dados["data_inicio"], date(2026, 7, 4))
        self.assertIsNone(dados["ue_codigo"])
        self.assertEqual(usuario.nome, "Pessoa de Teste")
        self.assertEqual(usuario.rf, "000123")

    def test_campos_obrigatorios(self) -> None:
        """Cada campo obrigatório ausente aparece no erro."""
        obrigatorios = (
            "tipo_calendario_uuid",
            "descricao",
            "data_inicio",
            "data_fim",
            "bimestres",
        )
        for campo in obrigatorios:
            with self.subTest(campo=campo):
                corpo = {
                    chave: valor
                    for chave, valor in CORPO.items()
                    if chave != campo
                }

                resposta = self.cliente.post(
                    reverse("reaberturas-lista"), corpo, format="json"
                )

                self.assertEqual(resposta.status_code, 400)
                self.assertEqual(resposta.json()["codigo"], "VALIDACAO")
                self.assertEqual(
                    [erro["campo"] for erro in resposta.json()["erros"]],
                    [campo],
                )
        self.servico.cadastrar.assert_not_called()

    def test_formatos_invalidos(self) -> None:
        """Datas, bimestres, descrição vazia e código longo são recusados."""
        casos = (
            ("data_inicio", "04/07/2026"),
            ("bimestres", ["primeiro"]),
            ("descricao", "   "),
            ("dre_codigo", "1" * 16),
            ("tipo_calendario_uuid", "nao-e-uuid"),
        )
        for campo, valor in casos:
            with self.subTest(campo=campo):
                resposta = self.cliente.post(
                    reverse("reaberturas-lista"),
                    {**CORPO, campo: valor},
                    format="json",
                )

                self.assertEqual(resposta.status_code, 400)
                self.assertEqual(resposta.json()["erros"][0]["campo"], campo)

    def test_dre_e_ue_opcionais(self) -> None:
        """Sem DRE e UE, vale toda a rede."""
        self.servico.cadastrar.return_value = DETALHE
        corpo = {
            chave: valor
            for chave, valor in CORPO.items()
            if chave not in ("dre_codigo", "ue_codigo")
        }

        resposta = self.cliente.post(
            reverse("reaberturas-lista"), corpo, format="json"
        )

        self.assertEqual(resposta.status_code, 201)

    def test_regra_violada_sai_com_o_codigo(self) -> None:
        """O erro de domínio vira 400 com código e mensagem."""
        self.servico.cadastrar.side_effect = erro_reabertura(
            CodigoErroReabertura.PERIODO_INVALIDO
        )

        resposta = self.cliente.post(
            reverse("reaberturas-lista"), CORPO, format="json"
        )

        self.assertEqual(resposta.status_code, 400)
        self.assertEqual(
            resposta.json(),
            {
                "codigo": "PERIODO_INVALIDO",
                "mensagem": (
                    "A data início não pode ser maior que a data fim."
                ),
                "erros": [],
            },
        )


class AlterarViewTest(EscritaViewsBase):
    """Confere a rota de alteração."""

    def test_altera(self) -> None:
        """Responde 200 com o detalhe."""
        self.servico.alterar.return_value = DETALHE

        resposta = self.cliente.put(
            reverse("reaberturas-detalhe", args=[REABERTURA]),
            CORPO,
            format="json",
        )

        self.assertEqual(resposta.status_code, 200)
        codigo, dados, usuario = self.servico.alterar.call_args.args
        self.assertEqual(codigo, UUID(REABERTURA))
        self.assertEqual(dados["bimestres"], [1, 2])
        self.assertEqual(usuario.rf, "000123")

    def test_inexistente_404(self) -> None:
        """Reabertura ausente responde 404."""
        self.servico.alterar.side_effect = erro_reabertura(
            CodigoErroReabertura.REABERTURA_NAO_ENCONTRADA
        )

        resposta = self.cliente.put(
            reverse("reaberturas-detalhe", args=[REABERTURA]),
            CORPO,
            format="json",
        )

        self.assertEqual(resposta.status_code, 404)


class ExcluirViewTest(EscritaViewsBase):
    """Confere a rota de exclusão."""

    def test_exclui_e_devolve_resultado_por_item(self) -> None:
        """Responde 200 com o resultado de cada código."""
        self.servico.excluir.return_value = [
            {
                "codigo_uuid": UUID(REABERTURA),
                "sucesso": True,
                "codigo": None,
                "mensagem": "Reabertura excluída com sucesso.",
            }
        ]

        resposta = self.cliente.delete(
            reverse("reaberturas-lista"),
            {"codigos_uuid": [REABERTURA]},
            format="json",
        )

        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(
            resposta.json(),
            [
                {
                    "codigo_uuid": REABERTURA,
                    "sucesso": True,
                    "codigo": None,
                    "mensagem": "Reabertura excluída com sucesso.",
                }
            ],
        )
        codigos, usuario = self.servico.excluir.call_args.args
        self.assertEqual(codigos, [UUID(REABERTURA)])
        self.assertEqual(usuario.nome, "Pessoa de Teste")

    def test_lista_vazia_ou_codigo_invalido(self) -> None:
        """O corpo precisa de ao menos um código UUID."""
        for corpo in ({"codigos_uuid": []}, {"codigos_uuid": ["10"]}, {}):
            with self.subTest(corpo=corpo):
                resposta = self.cliente.delete(
                    reverse("reaberturas-lista"), corpo, format="json"
                )

                self.assertEqual(resposta.status_code, 400)
        self.servico.excluir.assert_not_called()

    def test_nenhuma_valida(self) -> None:
        """Sem reabertura ativa no lote, responde 400."""
        self.servico.excluir.side_effect = erro_reabertura(
            CodigoErroReabertura.EXCLUSAO_SEM_REGISTROS
        )

        resposta = self.cliente.delete(
            reverse("reaberturas-lista"),
            {"codigos_uuid": [REABERTURA]},
            format="json",
        )

        self.assertEqual(resposta.status_code, 400)
        self.assertEqual(resposta.json()["codigo"], "EXCLUSAO_SEM_REGISTROS")


class PermissaoEscritaTest(ViewsReaberturaBase):
    """Confere a permissão de cada operação de escrita."""

    def test_matriz_de_permissoes(self) -> None:
        """Cada operação exige a sua permissão do NOVO-SGP."""
        operacoes = (
            (views.ReaberturasView.post, {"77"}),
            (views.ReaberturasView.delete, {"78"}),
            (views.ReaberturaDetalheView.put, {"79"}),
        )
        for operacao, permissoes in operacoes:
            with self.subTest(operacao=operacao.__qualname__):
                self.assertEqual(
                    obter_permissoes_exigidas(operacao), permissoes
                )

    def test_permissao_de_outra_operacao_recebe_403(self) -> None:
        """Consultar, ou ter só outra escrita, não autoriza a operação."""
        detalhe = reverse("reaberturas-detalhe", args=[REABERTURA])
        lista = reverse("reaberturas-lista")
        casos = (
            ("post", lista, [CONSULTA, ALTERACAO, EXCLUSAO]),
            ("put", detalhe, [CONSULTA, INCLUSAO, EXCLUSAO]),
            ("delete", lista, [CONSULTA, INCLUSAO, ALTERACAO]),
        )
        for metodo, url, permissoes in casos:
            with self.subTest(metodo=metodo):
                autenticar_usuario(self.cliente, permissoes=permissoes)

                resposta = getattr(self.cliente, metodo)(
                    url, CORPO, format="json"
                )

                self.assertEqual(resposta.status_code, 403)
        self.servico.cadastrar.assert_not_called()
        self.servico.alterar.assert_not_called()
        self.servico.excluir.assert_not_called()
