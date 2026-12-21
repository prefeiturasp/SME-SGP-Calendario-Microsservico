"""Testes de consulta, cadastro e alteração de bimestres."""

from datetime import UTC, date, datetime
from typing import Any, cast
from unittest.mock import patch
from uuid import UUID, uuid4

from django.core.exceptions import FieldDoesNotExist
from django.db import IntegrityError, connection, models, transaction
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from apps.calendario.api.bimestres import _detalhar_entrada
from apps.calendario.exceptions import PeriodoEscolarError
from apps.calendario.models import PeriodoEscolar, TipoCalendario
from apps.calendario.repository import RepositorioPeriodoEscolar
from apps.calendario.serializers import PeriodosEscolaresSaidaSerializer
from apps.calendario.services import ServicoPeriodoEscolar
from apps.core.auditoria import UsuarioAuditoria
from apps.core.excecoes import ErroDominio
from apps.core.models import AcaoOutbox, Outbox
from apps.core.tests.test_bearer import (
    AUDIENCIA_TESTE,
    CHAVE_TESTE,
    EMISSOR_TESTE,
    gerar_token,
)
from apps.motor_dias_letivos.dominio.dados_calendario import Bimestre

USUARIO = UsuarioAuditoria("Maria", "1234567")
OUTRO_USUARIO = UsuarioAuditoria("João", "7654321")
AVISAR = "apps.calendario.services.registrar_mudanca_no_calendario"


def bimestres() -> list[Bimestre]:
    """Datas de referência para os quatro bimestres de 2026."""
    return [
        Bimestre(1, date(2026, 2, 4), date(2026, 4, 30)),
        Bimestre(2, date(2026, 5, 4), date(2026, 7, 4)),
        Bimestre(3, date(2026, 7, 18), date(2026, 9, 30)),
        Bimestre(4, date(2026, 10, 1), date(2026, 12, 22)),
    ]


def payload(periodos: list[Bimestre] | None = None) -> dict:
    """Monta o payload de cadastro ou alteração dos bimestres."""
    return {
        "periodos": [
            {
                "bimestre": item.numero,
                "periodo_inicio": item.inicio.isoformat(),
                "periodo_fim": item.fim.isoformat(),
            }
            for item in (bimestres() if periodos is None else periodos)
        ]
    }


class PeriodosBase(TestCase):
    """Calendário e serviço usados nos testes de bimestres."""

    def setUp(self) -> None:
        """Cria um calendário sem bimestres."""
        if connection.vendor == "sqlite":
            preparar_timestamps = patch.object(
                RepositorioPeriodoEscolar,
                "_preparar_timestamps",
                autospec=True,
            )
            preparar_timestamps.start()
            self.addCleanup(preparar_timestamps.stop)
        self.calendario = TipoCalendario.objects.create(
            ano_letivo=2026,
            nome="Calendário 2026",
            periodo=1,
        )
        self.servico = ServicoPeriodoEscolar()
        self.uuid = self.calendario.codigo_uuid

    def cadastrar(self) -> dict:
        """Cadastra os quatro bimestres de referência."""
        return self.servico.cadastrar(self.uuid, bimestres(), USUARIO)


class PeriodosDominioTest(PeriodosBase):
    """Testes das regras de negócio dos bimestres."""

    def test_campos_de_data_permanecem_padrao_do_django(self) -> None:
        """Usa DateTimeField nos campos de data e auditoria."""
        for nome in (
            "periodo_inicio",
            "periodo_fim",
            "criado_em",
            "alterado_em",
        ):
            with self.subTest(campo=nome):
                self.assertIs(
                    type(PeriodoEscolar._meta.get_field(nome)),
                    models.DateTimeField,
                )

    def test_repository_preserva_fuso_configurado_com_outro_fuso_ativo(
        self,
    ) -> None:
        """Preserva o horário de São Paulo mesmo com outro fuso ativo."""
        instante = datetime(2026, 12, 1, 1, 45, tzinfo=UTC)
        with (
            timezone.override("Asia/Tokyo"),
            patch("django.utils.timezone.now", return_value=instante),
            patch(AVISAR),
        ):
            criado = self.cadastrar()
            consultado = self.servico.consultar(self.uuid)
        self.assertEqual(consultado, criado)
        self.assertEqual(
            cast(datetime, consultado["criado_em"]).isoformat(),
            "2026-11-30T22:45:00-03:00",
        )
        for esperado, periodo in zip(
            bimestres(), cast(list, consultado["periodos"]), strict=True
        ):
            self.assertEqual(
                periodo["periodo_inicio"],
                esperado.inicio,
            )
        self.assertEqual(
            PeriodosEscolaresSaidaSerializer(consultado).data["criado_em"],
            "2026-11-30T22:45:00-03:00",
        )

    def test_consulta_vazia_anual_e_semestral_nao_grava(self) -> None:
        """Retorna quatro ou dois bimestres sem criar registros."""
        for periodo, quantidade in ((1, 4), (2, 2)):
            with self.subTest(periodo=periodo):
                self.calendario.periodo = periodo
                self.calendario.save()
                dados = self.servico.consultar(self.uuid)
                self.assertFalse(dados["cadastrado"])
                self.assertEqual(dados["quantidade_bimestres"], quantidade)
                self.assertEqual(
                    len(cast(list, dados["periodos"])), quantidade
                )
                self.assertIsNone(dados["criado_em"])
                self.assertIsNone(
                    cast(list, dados["periodos"])[0]["periodo_inicio"]
                )
        self.assertEqual(PeriodoEscolar.objects.count(), 0)
        self.assertEqual(self.servico.obter_bimestres(self.uuid), ())

    def test_cadastro_alteracao_consulta_auditoria_e_identificadores(
        self,
    ) -> None:
        """Mantém IDs, UUIDs e criação ao alterar as datas."""
        with self.captureOnCommitCallbacks(execute=False) as callbacks:
            criado = self.cadastrar()
        self.assertEqual(len(callbacks), 1)
        self.assertEqual(criado["criado_por"], "Maria")
        self.assertIsNone(criado["alterado_por"])
        ids = list(
            PeriodoEscolar.objects.order_by("bimestre").values_list(
                "id", "codigo_uuid"
            )
        )
        self.assertTrue(all(isinstance(codigo, UUID) for _, codigo in ids))
        novos = bimestres()
        novos[0] = Bimestre(1, date(2026, 2, 4), date(2026, 4, 29))
        alterado = self.servico.alterar(self.uuid, novos, OUTRO_USUARIO)
        self.assertEqual(alterado["criado_por"], "Maria")
        self.assertEqual(alterado["alterado_por"], "João")
        self.assertEqual(alterado["alterado_rf"], "7654321")
        self.assertEqual(self.servico.consultar(self.uuid), alterado)
        self.assertEqual(
            list(
                PeriodoEscolar.objects.order_by("bimestre").values_list(
                    "id", "codigo_uuid"
                )
            ),
            ids,
        )
        self.assertEqual(self.servico.obter_bimestres(self.uuid), tuple(novos))
        self.assertNotIn("id", cast(list, alterado["periodos"])[0])
        registro = PeriodoEscolar.objects.get(bimestre=1)
        datas_lidas = RepositorioPeriodoEscolar().listar(self.calendario.id)
        self.assertEqual(
            timezone.localtime(
                cast(datetime, datas_lidas[0]["periodo_inicio"])
            ).hour,
            0,
        )
        self.assertEqual(registro.periodo_fim.date(), date(2026, 4, 29))
        serializado = PeriodosEscolaresSaidaSerializer(alterado).data
        self.assertEqual(
            serializado["periodos"][0]["periodo_inicio"], "2026-02-04"
        )

    def test_semestral_segundo_semestre_tem_bimestres_um_e_dois(self) -> None:
        """Usa bimestres 1 e 2 no segundo semestre."""
        self.calendario.periodo = 2
        self.calendario.semestre = 2
        self.calendario.save()
        periodos = [
            Bimestre(1, date(2026, 7, 22), date(2026, 9, 30)),
            Bimestre(2, date(2026, 10, 1), date(2026, 12, 22)),
        ]
        resposta = self.servico.cadastrar(self.uuid, periodos, USUARIO)
        self.assertEqual(resposta["quantidade_bimestres"], 2)
        self.assertEqual(
            self.servico.obter_bimestres(self.uuid), tuple(periodos)
        )

    def test_aceita_lacunas_um_dia_e_lista_fora_de_ordem(self) -> None:
        """Salva bimestre de um dia e ordena a lista por número."""
        periodos = bimestres()
        periodos[0] = Bimestre(1, date(2026, 2, 4), date(2026, 2, 4))
        resposta = self.servico.cadastrar(
            self.uuid, list(reversed(periodos)), USUARIO
        )
        self.assertEqual(
            [item["bimestre"] for item in cast(list, resposta["periodos"])],
            [1, 2, 3, 4],
        )

    def test_rejeita_conjuntos_invalidos_sem_gravar(self) -> None:
        """Rejeita quantidade, numeração e datas inválidas."""
        base = bimestres()
        cenarios = [
            ([], "QUANTIDADE_DIFERENTE"),
            (base[:3], "QUANTIDADE_DIFERENTE"),
            ([*base[:3], base[0]], "NUMERO_REPETIDO"),
            (
                [Bimestre(0, base[0].inicio, base[0].fim), *base[1:]],
                "NUMERO_FORA_DA_FAIXA",
            ),
            (
                [Bimestre(5, base[0].inicio, base[0].fim), *base[1:]],
                "NUMERO_FORA_DA_FAIXA",
            ),
            (
                [Bimestre(1, date(2026, 5, 1), base[0].fim), *base[1:]],
                "INICIO_APOS_FIM",
            ),
            (
                [Bimestre(1, date(2025, 2, 4), base[0].fim), *base[1:]],
                "FORA_DO_ANO_LETIVO",
            ),
            (
                [*base[:3], Bimestre(4, base[3].inicio, date(2027, 1, 1))],
                "FORA_DO_ANO_LETIVO",
            ),
            (
                [base[0], Bimestre(2, base[0].fim, base[1].fim), *base[2:]],
                "SOBREPOSICAO",
            ),
            (
                [
                    base[0],
                    base[1],
                    Bimestre(3, date(2026, 2, 10), base[2].fim),
                    base[3],
                ],
                "SOBREPOSICAO",
            ),
            (
                [
                    Bimestre(1, base[1].inicio, base[1].fim),
                    Bimestre(2, base[0].inicio, base[0].fim),
                    *base[2:],
                ],
                "SOBREPOSICAO",
            ),
        ]
        for periodos, codigo in cenarios:
            with self.subTest(codigo=codigo, periodos=periodos):
                with self.assertRaises(PeriodoEscolarError) as erro:
                    self.servico.cadastrar(self.uuid, periodos, USUARIO)
                self.assertEqual(erro.exception.codigo, "BIMESTRES_INVALIDOS")
                self.assertIn(
                    codigo,
                    [
                        cast(dict, item)["codigo"]
                        for item in erro.exception.detalhes
                    ],
                )
                self.assertFalse(PeriodoEscolar.objects.exists())

    def test_calendario_inexistente_excluido_ou_sem_politica(self) -> None:
        """Não permite consultar ou gravar um tipo inválido."""
        for operacao in (
            lambda: self.servico.consultar(uuid4()),
            lambda: self.servico.cadastrar(uuid4(), bimestres(), USUARIO),
            lambda: self.servico.obter_bimestres(uuid4()),
        ):
            with self.assertRaises(PeriodoEscolarError):
                operacao()
        self.calendario.excluido = True
        self.calendario.save()
        with self.assertRaises(PeriodoEscolarError):
            self.servico.consultar(self.uuid)
        self.calendario.excluido = False
        self.calendario.periodo = None
        self.calendario.save()
        with self.assertRaises(ErroDominio):
            self.servico.consultar(self.uuid)

    def test_post_duplicado_put_sem_cadastro_e_conjunto_incompleto(
        self,
    ) -> None:
        """Diferencia as operações sem criar novos IDs na alteração."""
        with self.assertRaisesMessage(
            PeriodoEscolarError, "Não existem períodos"
        ):
            self.servico.alterar(self.uuid, bimestres(), USUARIO)
        self.cadastrar()
        with self.assertRaisesMessage(
            PeriodoEscolarError, "Já existem períodos"
        ):
            self.cadastrar()
        PeriodoEscolar.objects.filter(bimestre=4).delete()
        with self.assertRaisesMessage(
            PeriodoEscolarError, "incompleto ou duplicado"
        ):
            self.servico.alterar(self.uuid, bimestres(), USUARIO)
        self.assertEqual(PeriodoEscolar.objects.count(), 3)

    def test_auditoria_agregada_usa_autor_da_primeira_e_ultima_linha(
        self,
    ) -> None:
        """Mantém o autor ligado à data, sem agregar nomes separadamente."""
        self.cadastrar()
        PeriodoEscolar.objects.filter(bimestre=2).update(
            criado_em=datetime(2020, 1, 1, tzinfo=UTC),
            criado_por="Primeira",
            alterado_em=datetime(2026, 11, 1, tzinfo=UTC),
            alterado_por="Última",
        )
        resposta = self.servico.consultar(self.uuid)
        self.assertEqual(resposta["criado_por"], "Primeira")
        self.assertEqual(resposta["alterado_por"], "Última")
        self.assertEqual(
            self.servico._data(date(2026, 1, 1)), date(2026, 1, 1)
        )

    def test_bloqueia_calendario_pai_antes_de_inserir(self) -> None:
        """Solicita bloqueio mesmo quando não existe nenhum bimestre."""
        repositorio = RepositorioPeriodoEscolar()
        with patch.object(
            repositorio, "obter_calendario", wraps=repositorio.obter_calendario
        ) as obter:
            ServicoPeriodoEscolar(repositorio).cadastrar(
                self.uuid, bimestres(), USUARIO
            )
        obter.assert_called_once_with(self.uuid, bloquear=True)

    def test_grava_outbox_para_cada_bimestre(self) -> None:
        """Registra uma inclusão com o estado completo de cada bimestre."""
        self.cadastrar()

        mensagens = list(Outbox.objects.order_by("registro_id"))

        self.assertEqual(len(mensagens), 4)
        self.assertTrue(
            all(mensagem.tabela == "periodo_escolar" for mensagem in mensagens)
        )
        self.assertTrue(
            all(mensagem.acao == AcaoOutbox.INSERIR for mensagem in mensagens)
        )
        self.assertEqual(
            [mensagem.payload["bimestre"] for mensagem in mensagens],
            [1, 2, 3, 4],
        )
        self.assertTrue(
            all("periodo_inicio" in mensagem.payload for mensagem in mensagens)
        )

    def test_rollback_do_cadastro_e_da_alteracao(self) -> None:
        """Uma falha no segundo registro desfaz o conjunto e a auditoria."""
        salvar_original = PeriodoEscolar.save

        def falhar(
            registro: PeriodoEscolar, *args: Any, **kwargs: Any
        ) -> None:
            if registro.bimestre == 2:
                raise RuntimeError("falha de persistência")
            salvar_original(registro, *args, **kwargs)

        with (
            self.captureOnCommitCallbacks(execute=False) as callbacks,
            patch.object(PeriodoEscolar, "save", falhar),
            self.assertRaises(RuntimeError),
        ):
            self.cadastrar()
        self.assertEqual(callbacks, [])
        self.assertFalse(PeriodoEscolar.objects.exists())
        self.assertFalse(Outbox.objects.exists())
        self.cadastrar()
        antes = list(PeriodoEscolar.objects.order_by("id").values())
        mensagens_antes = Outbox.objects.count()
        periodos = bimestres()
        periodos[0] = Bimestre(1, date(2026, 2, 4), date(2026, 4, 29))
        with (
            patch.object(PeriodoEscolar, "save", falhar),
            self.assertRaises(RuntimeError),
        ):
            self.servico.alterar(self.uuid, periodos, OUTRO_USUARIO)
        self.assertEqual(
            list(PeriodoEscolar.objects.order_by("id").values()), antes
        )
        self.assertEqual(Outbox.objects.count(), mensagens_antes)

    def test_restricao_existente_de_datas_e_modelo_sem_exclusao(self) -> None:
        """Mapeia a estrutura existente e respeita o check de datas."""
        with self.assertRaises(FieldDoesNotExist):
            PeriodoEscolar._meta.get_field("excluido")  # type: ignore[misc]
        with self.assertRaises(IntegrityError), transaction.atomic():
            PeriodoEscolar.objects.create(
                tipo_calendario=self.calendario,
                bimestre=1,
                periodo_inicio=datetime(2026, 5, 1, tzinfo=UTC),
                periodo_fim=datetime(2026, 4, 30, tzinfo=UTC),
                criado_em=datetime(2026, 1, 1, tzinfo=UTC),
                criado_por="Maria",
                criado_rf="123",
            )


@override_settings(
    API_KEY="chave-de-teste",
    BEARER_TOKEN_SIGNING_KEY=CHAVE_TESTE,
    BEARER_TOKEN_ISSUER=EMISSOR_TESTE,
    BEARER_TOKEN_AUDIENCE=AUDIENCIA_TESTE,
)
class PeriodosApiTest(PeriodosBase):
    """Testes HTTP de consulta, cadastro e alteração de bimestres."""

    def setUp(self) -> None:
        """Autentica o cliente e informa o usuário para auditoria."""
        super().setUp()
        conferir = patch(
            "apps.abrangencia.services.ServicoAbrangencia."
            "conferir_tipo_calendario"
        )
        self.conferir_abrangencia = conferir.start()
        self.addCleanup(conferir.stop)
        self.url = f"/api/v1/bimestres/calendarios/{self.uuid}"
        self.cliente = APIClient()
        self._usar_token()

    def _usar_token(self, **claims: object) -> None:
        dados = {"nome": "Maria", "rf": "1234567", "roles": ["68", "69", "71"]}
        token = gerar_token(**(dados | claims))
        self.cliente.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")

    def test_rotas_de_bimestres_sao_exclusivas(self) -> None:
        """Atende a rota de bimestres e retorna 404 no endereço antigo."""
        self.assertEqual(
            reverse(
                "bimestres-calendario",
                kwargs={"tipo_calendario_uuid": self.uuid},
            ),
            self.url,
        )
        antigo = f"/api/v1/calendarios/tipos/{self.uuid}/periodos-escolares"
        self.assertEqual(self.cliente.get(antigo).status_code, 404)
        self.assertEqual(self.cliente.get(self.url).status_code, 200)

    def test_fluxo_get_post_put_get_com_persistencia(self) -> None:
        """Confirma cadastro e alteração em uma nova consulta."""
        consulta = self.cliente.get(self.url)
        self.assertEqual(consulta.status_code, 200)
        self.assertFalse(consulta.data["cadastrado"])
        criado = self.cliente.post(self.url, payload(), format="json")
        self.assertEqual(criado.status_code, 201, criado.data)
        self.assertEqual(criado["Location"], self.url)
        self.assertTrue(criado.data["cadastrado"])
        self.assertEqual(criado.data["criado_rf"], "1234567")
        dados = payload()
        dados["periodos"][0]["periodo_fim"] = "2026-04-29"
        atualizado = self.cliente.put(self.url, dados, format="json")
        self.assertEqual(atualizado.status_code, 200, atualizado.data)
        self.assertEqual(atualizado.data["alterado_por"], "Maria")
        self.assertEqual(self.cliente.get(self.url).data, atualizado.data)
        self.assertEqual(
            atualizado.data["periodos"][0]["periodo_fim"], "2026-04-29"
        )
        self.assertEqual(self.conferir_abrangencia.call_count, 4)

    def test_abrangencia_negada_em_consulta_cadastro_e_alteracao(self) -> None:
        """Devolve 403 e não grava quando o calendário está fora do perfil."""
        self.conferir_abrangencia.side_effect = ErroDominio(
            "PERMISSION_DENIED",
            "O perfil não permite esta operação neste calendário.",
        )

        self.assertEqual(self.cliente.get(self.url).status_code, 403)
        for operacao in (self.cliente.post, self.cliente.put):
            resposta = operacao(self.url, payload(), format="json")
            self.assertEqual(resposta.status_code, 403)
            self.assertEqual(resposta.data["codigo"], "PERMISSION_DENIED")
        self.assertFalse(PeriodoEscolar.objects.exists())

    def test_abrangencia_indisponivel_nao_grava(self) -> None:
        """Devolve 503 quando não é possível confirmar a abrangência."""
        self.conferir_abrangencia.side_effect = ErroDominio(
            "ABRANGENCIA_INDISPONIVEL",
            "Não foi possível confirmar a abrangência do usuário.",
        )

        resposta = self.cliente.post(self.url, payload(), format="json")

        self.assertEqual(resposta.status_code, 503)
        self.assertEqual(resposta.data["codigo"], "ABRANGENCIA_INDISPONIVEL")
        self.assertFalse(PeriodoEscolar.objects.exists())

    def test_exige_bearer_em_todas_as_operacoes(self) -> None:
        """Recusa API Key e cabeçalhos de usuário sem token Bearer."""
        for cabecalhos in (
            {},
            {
                "HTTP_X_USUARIO_NOME": "Maria",
                "HTTP_X_USUARIO_RF": "1234567",
                "HTTP_X_USUARIO_PERMISSOES": "68,69,71",
            },
            {"HTTP_X_API_KEY": "chave-de-teste"},
        ):
            with self.subTest(cabecalhos=cabecalhos):
                self.cliente.credentials(**cabecalhos)
                self.assertEqual(self.cliente.get(self.url).status_code, 401)
                for operacao in (self.cliente.post, self.cliente.put):
                    self.assertEqual(
                        operacao(
                            self.url, payload(), format="json"
                        ).status_code,
                        401,
                    )
        self.assertFalse(PeriodoEscolar.objects.exists())

    def test_troca_de_perfil_revalida_a_abrangencia(self) -> None:
        """Usa o perfil do token atual em cada nova requisição."""
        primeiro_perfil = UUID("5be1e074-37d6-e911-abd6-f81654fe895d")
        segundo_perfil = uuid4()

        self.assertEqual(self.cliente.get(self.url).status_code, 200)
        self._usar_token(perfil=str(segundo_perfil))
        self.assertEqual(self.cliente.get(self.url).status_code, 200)

        perfis = [
            chamada.args[0].perfil
            for chamada in self.conferir_abrangencia.call_args_list
        ]
        self.assertEqual(perfis, [primeiro_perfil, segundo_perfil])

    def test_permissoes_de_consulta_e_escrita(self) -> None:
        """Exige permissões distintas para consultar, incluir e alterar."""
        self._usar_token(roles=["68"])
        self.assertEqual(self.cliente.get(self.url).status_code, 200)
        self.assertEqual(
            self.cliente.post(self.url, payload(), format="json").status_code,
            403,
        )
        self.assertEqual(
            self.cliente.put(self.url, payload(), format="json").status_code,
            403,
        )
        self._usar_token(roles=["71"])
        self.assertEqual(self.cliente.get(self.url).status_code, 403)
        self.assertEqual(
            self.cliente.post(self.url, payload(), format="json").status_code,
            403,
        )
        self._usar_token(roles=["69"])
        self.assertEqual(
            self.cliente.post(self.url, payload(), format="json").status_code,
            201,
        )
        self.assertEqual(
            self.cliente.put(self.url, payload(), format="json").status_code,
            403,
        )
        self._usar_token(roles=["71"])
        self.assertEqual(
            self.cliente.put(self.url, payload(), format="json").status_code,
            200,
        )

    def test_alteracao_preserva_autor_da_criacao(self) -> None:
        """Registra quem alterou o período e preserva quem o criou."""
        criado = self.cliente.post(self.url, payload(), format="json")
        self.assertEqual(criado.status_code, 201)
        self._usar_token(nome="Joana", rf="7654321")
        alterado = self.cliente.put(self.url, payload(), format="json")
        self.assertEqual(alterado.status_code, 200)
        self.assertEqual(alterado.data["criado_por"], "Maria")
        self.assertEqual(alterado.data["criado_rf"], "1234567")
        self.assertEqual(alterado.data["alterado_por"], "Joana")
        self.assertEqual(alterado.data["alterado_rf"], "7654321")

    def test_validacao_de_domino_devolve_bimestre_e_campo(self) -> None:
        """Informa o bimestre e o campo do erro de validação."""
        dados = payload()
        dados["periodos"][1]["periodo_inicio"] = "2026-04-30"
        resposta = self.cliente.post(self.url, dados, format="json")
        self.assertEqual(resposta.status_code, 400)
        self.assertEqual(resposta.data["codigo"], "BIMESTRES_INVALIDOS")
        detalhe = resposta.data["detalhes"][0]
        self.assertEqual(detalhe["bimestre"], 2)
        self.assertEqual(detalhe["bimestre_relacionado"], 1)
        self.assertEqual(detalhe["campo"], "periodo_inicio")
        self.assertFalse(PeriodoEscolar.objects.exists())

    def test_rejeita_datas_ausentes_invalidas_e_estrutura_invalida(
        self,
    ) -> None:
        """Rejeita datas e estruturas inválidas no payload."""
        for valor in (None, "", "2026-02-30", "04/02/2026"):
            dados = payload()
            cast(list, dados["periodos"])[0]["periodo_inicio"] = valor
            resposta = self.cliente.post(self.url, dados, format="json")
            self.assertEqual(resposta.status_code, 400, resposta.data)
            self.assertEqual(resposta.data["detalhes"][0]["bimestre"], 1)
            self.assertEqual(
                resposta.data["detalhes"][0]["campo"], "periodo_inicio"
            )
        for dados in (
            {},
            {"periodos": None},
            {"periodos": "inválido"},
            {"periodos": [None]},
            {"periodos": [{}]},
        ):
            resposta = self.cliente.post(self.url, dados, format="json")
            self.assertEqual(resposta.status_code, 400, resposta.data)
        self.assertFalse(PeriodoEscolar.objects.exists())

    def test_auditoria_opcional_respeita_limites_das_colunas(self) -> None:
        """Rejeita nome ou RF maiores que as colunas antes de gravar."""
        for nome, rf in (
            ("x" * 201, "123"),
            ("Maria", "1" * 101),
        ):
            self._usar_token(nome=nome, rf=rf)
            for operacao in (self.cliente.post, self.cliente.put):
                resposta = operacao(self.url, payload(), format="json")
                self.assertEqual(resposta.status_code, 400)
                self.assertEqual(
                    resposta.data["codigo"], "USUARIO_AUDITORIA_INVALIDO"
                )
        self.assertFalse(PeriodoEscolar.objects.exists())

    def test_auditoria_ignora_headers_e_corpo(self) -> None:
        """Grava somente o autor identificado no Bearer."""
        resposta = self.cliente.post(
            self.url,
            {**payload(), "criado_por": "Forjado", "criado_rf": "9999999"},
            format="json",
            HTTP_X_USUARIO_NOME="Outra pessoa",
            HTTP_X_USUARIO_RF="9999999",
        )
        self.assertEqual(resposta.status_code, 201, resposta.data)
        self.assertEqual(resposta.data["criado_por"], "Maria")
        self.assertEqual(resposta.data["criado_rf"], "1234567")

    def test_nao_encontrado_e_conflitos(self) -> None:
        """Retorna 404 para calendário inexistente e 409 para conflitos."""
        inexistente = self.url.replace(str(self.uuid), str(uuid4()))
        self.assertEqual(self.cliente.get(inexistente).status_code, 404)
        self.assertEqual(
            self.cliente.put(self.url, payload(), format="json").status_code,
            409,
        )
        self.cliente.post(self.url, payload(), format="json")
        self.assertEqual(
            self.cliente.post(self.url, payload(), format="json").status_code,
            409,
        )

    def test_detalhamento_preserva_campo_sem_bimestre_valido(self) -> None:
        """Informa o campo mesmo quando não há um bimestre válido."""
        dados: object
        for dados in (
            None,
            {},
            {"periodos": []},
            {"periodos": [None]},
            {"periodos": [{"bimestre": "a"}]},
        ):
            detalhes = _detalhar_entrada(
                {"periodos": [{"bimestre": ["Inválido"]}]}, dados
            )
            self.assertIsNone(detalhes[0]["bimestre"])
            self.assertEqual(detalhes[0]["campo"], "bimestre")
