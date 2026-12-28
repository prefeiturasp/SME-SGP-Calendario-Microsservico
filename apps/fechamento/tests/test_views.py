"""Testes das views do app fechamento."""

from datetime import date, datetime
from typing import Any
from unittest.mock import MagicMock, patch
from uuid import UUID, uuid4

from django.core.checks import Tags, run_checks
from django.test import SimpleTestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from apps.abrangencia.constants import (
    CODIGO_FORA_DA_ABRANGENCIA,
    MENSAGEM_TIPO_CALENDARIO_FORA_DA_ABRANGENCIA,
)
from apps.calendario.models import PeriodoEscolar, PeriodoFechamento
from apps.core.constants import Aplicacao
from apps.core.excecoes import ErroDominio
from apps.core.permissoes import obter_permissoes_exigidas
from apps.core.permissoes_novosgp import Permissao
from apps.core.tests.test_bearer import (
    AUDIENCIA_TESTE,
    CHAVE_TESTE,
    EMISSOR_TESTE,
    gerar_token,
)
from apps.core.tests.usuarios import autenticar_usuario
from apps.fechamento.api import views
from apps.fechamento.erros import CodigoErroReabertura, erro_reabertura
from apps.fechamento.tests.base_periodos import PeriodoFechamentoApiBase

SERVICO = "apps.fechamento.api.views.ServicoReabertura"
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

    def test_exclui_e_responde_sem_corpo(self) -> None:
        """Responde 204, sem corpo."""
        self.servico.excluir.return_value = None

        resposta = self.cliente.delete(
            reverse("reaberturas-lista"),
            {"codigos_uuid": [REABERTURA]},
            format="json",
        )

        self.assertEqual(resposta.status_code, 204)
        self.assertEqual(resposta.content, b"")
        codigos, usuario = self.servico.excluir.call_args.args
        self.assertEqual(codigos, [UUID(REABERTURA)])
        self.assertEqual(usuario.nome, "Pessoa de Teste")

    def test_lista_vazia_ou_codigo_invalido(self) -> None:
        """O corpo precisa de ao menos um código UUID."""
        corpos: tuple[dict[str, list[str]], ...] = (
            {"codigos_uuid": []},
            {"codigos_uuid": ["10"]},
            {},
        )
        for corpo in corpos:
            with self.subTest(corpo=corpo):
                resposta = self.cliente.delete(
                    reverse("reaberturas-lista"), corpo, format="json"
                )

                self.assertEqual(resposta.status_code, 400)
        self.servico.excluir.assert_not_called()

    def test_codigo_invalido_no_lote(self) -> None:
        """Código que não é de reabertura ativa responde 400."""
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


@override_settings(
    BEARER_TOKEN_SIGNING_KEY="chave-de-teste-bearer",
    BEARER_TOKEN_ISSUER="emissor-de-teste",
    BEARER_TOKEN_AUDIENCE="audiencia-de-teste",
)
class PeriodosFechamentosConsultaTest(PeriodoFechamentoApiBase):
    """Valida a consulta HTTP dos períodos de fechamento."""

    def test_rota_compativel_com_legado(self) -> None:
        """Mantém o endereço usado pela tela de fechamento e abertura."""
        self.assertEqual(
            self.url,
            "/api/v1/periodos/fechamentos/aberturas",
        )

    def test_sem_fechamento_usa_datas_dos_periodos(self) -> None:
        """Monta valores iniciais e consulta a modalidade por UUID."""
        resposta = self.cliente.get(
            self.url,
            {
                "tipoCalendarioId": self.tipo_calendario_uuid,
                "aplicacao": "null",
            },
        )

        self.assertEqual(resposta.status_code, 200, resposta.data)
        self.assertEqual(resposta.data["id"], 0)
        self.assertEqual(
            resposta.data["tipoCalendarioId"], self.tipo_calendario_uuid
        )
        self.assertFalse(resposta.data["ehRegistroExistente"])
        self.assertEqual(resposta.data["aplicacao"], Aplicacao.SGP.value)
        self.assertEqual(
            resposta.data["fechamentosBimestres"][0]["bimestre"], 1
        )
        self.assertEqual(
            resposta.data["fechamentosBimestres"][0]["periodoEscolar"][
                "tipoCalendario"
            ]["modalidade"],
            str(self.modalidade.codigo_uuid),
        )
        self.assertTrue(
            resposta.data["fechamentosBimestres"][0][
                "inicioDoFechamento"
            ].startswith("2026-02-01T00:00:00")
        )

    def test_aplicacao_nula_persistida_equivale_a_sgp(self) -> None:
        """Reproduz o COALESCE do legado para registros antigos."""
        fechamento = self._criar_fechamento(None)

        resposta = self.cliente.get(
            self.url,
            {"tipoCalendarioId": self.tipo_calendario_uuid, "aplicacao": "1"},
        )

        self.assertEqual(resposta.status_code, 200, resposta.data)
        self.assertEqual(resposta.data["id"], fechamento.id)
        self.assertEqual(resposta.data["aplicacao"], 1)
        self.assertTrue(resposta.data["ehRegistroExistente"])

    def test_retorna_mais_recente_da_aplicacao_solicitada(self) -> None:
        """Separa aplicações e ordena pela última alteração ou criação."""
        antigo = timezone.make_aware(datetime(2026, 1, 1))
        recente = timezone.make_aware(datetime(2026, 1, 2))
        self._criar_fechamento(2, criado_em=antigo)
        esperado = self._criar_fechamento(2, criado_em=recente)
        self._criar_fechamento(1, criado_em=timezone.now())

        resposta = self.cliente.get(
            self.url,
            {"tipoCalendarioId": self.tipo_calendario_uuid, "aplicacao": "2"},
        )

        self.assertEqual(resposta.status_code, 200, resposta.data)
        self.assertEqual(resposta.data["id"], esperado.id)
        self.assertEqual(resposta.data["aplicacao"], 2)

    def test_normaliza_aplicacao_ausente_ou_zero_para_sgp(self) -> None:
        """Usa SGP sem uma aplicação válida explícita na query."""
        parametros_consulta: tuple[dict[str, str], ...] = (
            {"tipoCalendarioId": self.tipo_calendario_uuid},
            {"tipoCalendarioId": self.tipo_calendario_uuid, "aplicacao": "0"},
            {"tipoCalendarioId": self.tipo_calendario_uuid, "aplicacao": ""},
        )
        for parametros in parametros_consulta:
            with self.subTest(parametros=parametros):
                resposta = self.cliente.get(self.url, parametros)
                self.assertEqual(resposta.status_code, 200, resposta.data)
                self.assertEqual(resposta.data["aplicacao"], 1)

    def test_rejeita_aplicacao_fora_do_enum(self) -> None:
        """Aceita somente os códigos definidos pelo legado."""
        resposta = self.cliente.get(
            self.url,
            {"tipoCalendarioId": self.tipo_calendario_uuid, "aplicacao": "4"},
        )

        self.assertEqual(resposta.status_code, 400)
        self.assertEqual(
            resposta.data["codigo"],
            "PERIODO_FECHAMENTO_APLICACAO_INVALIDA",
        )

    def test_rejeita_id_numerico_no_lugar_do_uuid(self) -> None:
        """Não consulta o calendário pela chave primária interna."""
        resposta = self.cliente.get(
            self.url,
            {"tipoCalendarioId": str(self.calendario.id), "aplicacao": "1"},
        )

        self.assertEqual(resposta.status_code, 400)
        self.assertEqual(resposta.data["codigo"], "INVALID")

    def test_retorna_404_para_calendario_ou_periodos_ausentes(self) -> None:
        """Diferencia calendário inexistente de calendário sem períodos."""
        inexistente = self.cliente.get(
            self.url, {"tipoCalendarioId": str(uuid4()), "aplicacao": "1"}
        )
        self.assertEqual(inexistente.status_code, 404)
        PeriodoEscolar.objects.all().delete()
        sem_periodos = self.cliente.get(
            self.url,
            {"tipoCalendarioId": self.tipo_calendario_uuid, "aplicacao": "1"},
        )
        self.assertEqual(sem_periodos.status_code, 404)

    def test_aceita_token_sem_api_key(self) -> None:
        """Segue o padrão das rotas do microfrontend usando só Bearer."""
        self.cliente.credentials(
            HTTP_AUTHORIZATION="Bearer " + gerar_token(roles=["72"]),
        )

        resposta = self.cliente.get(
            self.url,
            {"tipoCalendarioId": self.tipo_calendario_uuid, "aplicacao": "1"},
        )

        self.assertEqual(resposta.status_code, 200)

    def test_exige_token_e_permissao_de_consulta(self) -> None:
        """Recusa requisições sem token ou sem a permissão 72."""
        casos: tuple[tuple[dict[str, str], int], ...] = (
            ({}, 401),
            (
                {"HTTP_AUTHORIZATION": "Bearer " + gerar_token(roles=["73"])},
                403,
            ),
        )
        for credenciais, status_esperado in casos:
            with self.subTest(credenciais=tuple(credenciais)):
                self.cliente.credentials(**credenciais)
                resposta = self.cliente.get(
                    self.url,
                    {
                        "tipoCalendarioId": self.tipo_calendario_uuid,
                        "aplicacao": "1",
                    },
                )
                self.assertEqual(resposta.status_code, status_esperado)


@override_settings(
    BEARER_TOKEN_SIGNING_KEY=CHAVE_TESTE,
    BEARER_TOKEN_ISSUER=EMISSOR_TESTE,
    BEARER_TOKEN_AUDIENCE=AUDIENCIA_TESTE,
)
class PeriodosFechamentosAbrangenciaTest(PeriodoFechamentoApiBase):
    """Confere a abrangência na consulta e na gravação dos períodos."""

    def _consultar(self) -> Any:
        return self.cliente.get(
            self.url, {"tipoCalendarioId": self.tipo_calendario_uuid}
        )

    def _recusar_acesso(self) -> None:
        self.conferir_abrangencia.side_effect = ErroDominio(
            CODIGO_FORA_DA_ABRANGENCIA,
            MENSAGEM_TIPO_CALENDARIO_FORA_DA_ABRANGENCIA,
        )

    def test_consulta_confere_ano_e_modalidade_do_calendario(self) -> None:
        """Usa o ano letivo e o UUID da modalidade do calendário."""
        resposta = self._consultar()

        self.assertEqual(resposta.status_code, 200, resposta.data)
        usuario, ano_letivo, modalidade = (
            self.conferir_abrangencia.call_args.args
        )
        self.assertIsNotNone(usuario.perfil)
        self.assertEqual(ano_letivo, 2026)
        self.assertEqual(modalidade, self.modalidade.codigo_uuid)

    def test_consulta_fora_da_abrangencia_recebe_403(self) -> None:
        """Não expõe os períodos de um calendário não permitido."""
        self._recusar_acesso()

        resposta = self._consultar()

        self.assertEqual(resposta.status_code, 403)
        self.assertEqual(resposta.data["codigo"], CODIGO_FORA_DA_ABRANGENCIA)

    def test_gravacao_fora_da_abrangencia_nao_persiste(self) -> None:
        """Recusa o POST sem criar fechamento."""
        corpo = self._payload_salvar()
        self._recusar_acesso()

        resposta = self.cliente.post(self.url, corpo, format="json")

        self.assertEqual(resposta.status_code, 403)
        self.assertFalse(PeriodoFechamento.objects.exists())
