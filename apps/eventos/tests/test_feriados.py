"""Integração dos feriados: API, autorização, persistência e imutabilidade."""

from datetime import date
from unittest.mock import patch

from django.test import TestCase, override_settings
from django.urls import reverse
from rest_framework.test import APIClient

from apps.abrangencia.constants import TipoNivelAcesso
from apps.abrangencia.dominio.abrangencia_vigente import (
    ABRANGENCIA_SME,
    AbrangenciaVigente,
)
from apps.calendario.models import FeriadoCalendario, TipoCalendario
from apps.core.constants import (
    CodigoTipoEvento,
    EventoLetivo,
    LocalOcorrencia,
    TipoData,
    TipoFeriado,
)
from apps.core.excecoes import ErroDominio
from apps.core.models import Outbox
from apps.core.tests.test_bearer import (
    AUDIENCIA_TESTE,
    CHAVE_TESTE,
    EMISSOR_TESTE,
    gerar_token,
)
from apps.core.tests.usuarios import autenticar_usuario
from apps.eventos.models import Evento, EventoTipo


@override_settings(
    BEARER_TOKEN_SIGNING_KEY=CHAVE_TESTE,
    BEARER_TOKEN_ISSUER=EMISSOR_TESTE,
    BEARER_TOKEN_AUDIENCE=AUDIENCIA_TESTE,
)
class FeriadosApiTest(TestCase):
    """Exercita o fluxo real de feriados sem substituir os repositórios."""

    def setUp(self) -> None:
        """Cria um catálogo móvel depois de um calendário existente."""
        self.cliente = APIClient()
        autenticar_usuario(self.cliente)
        self.calendario = TipoCalendario.objects.create(
            nome="Calendário de teste", ano_letivo=2027, periodo=1
        )
        self.tipo = EventoTipo.objects.create(
            descricao="Feriado",
            codigo=CodigoTipoEvento.FERIADO,
            local_ocorrencia=LocalOcorrencia.SME,
            tipo_data=TipoData.UNICO,
            letivo=EventoLetivo.NAO,
            somente_leitura=False,
        )
        self.feriado = FeriadoCalendario.objects.create(
            nome="Carnaval segunda-feira",
            data_feriado=date(2027, 2, 8),
            abrangencia=1,
            tipo=TipoFeriado.MOVEL,
            ativo=True,
        )
        self.url = reverse("eventos-lista")
        self.corpo = {
            "nome": self.feriado.nome,
            "tipo_calendario_uuid": str(self.calendario.codigo_uuid),
            "tipo_evento_id": self.tipo.id,
            "feriado_uuid": str(self.feriado.codigo_uuid),
            "data_inicio": "2027-02-08",
            "letivo": 2,
        }

    def _criar(self) -> Evento:
        """Inclui o feriado e retorna seu registro persistido."""
        resposta = self.cliente.post(self.url, self.corpo, format="json")
        self.assertEqual(resposta.status_code, 200, resposta.data)
        return Evento.objects.get(feriado=self.feriado)

    def test_sme_inclui_movel_e_preserva_auditoria(self) -> None:
        """O cadastro manual produz um evento SME não letivo e auditado."""
        evento = self._criar()
        self.assertIsNone(evento.dre_id)
        self.assertIsNone(evento.ue_id)
        self.assertEqual(evento.data_inicio, self.feriado.data_feriado)
        self.assertEqual(evento.data_fim, evento.data_inicio)
        self.assertEqual(evento.letivo, "2")
        self.assertEqual(evento.criado_rf, "000123")
        self.assertTrue(
            Outbox.objects.filter(
                tabela="evento", registro_id=evento.id
            ).exists()
        )

    def test_recusa_duplicacao_sem_outra_escrita(self) -> None:
        """O segundo POST não duplica evento nem mensagem da Outbox."""
        self._criar()
        antes = Outbox.objects.count()
        resposta = self.cliente.post(self.url, self.corpo, format="json")
        self.assertEqual(resposta.status_code, 400)
        self.assertEqual(resposta.data["codigo"], "FERIADO_JA_CADASTRADO")
        self.assertEqual(Evento.objects.count(), 1)
        self.assertEqual(Outbox.objects.count(), antes)

    def test_sme_pode_informar_data_do_movel_no_ano_do_calendario(
        self,
    ) -> None:
        """Aceita data do mesmo ano, mesmo que diferente da do catálogo."""
        resposta = self.cliente.post(
            self.url,
            {**self.corpo, "data_inicio": "2027-02-09"},
            format="json",
        )
        self.assertEqual(resposta.status_code, 200, resposta.data)
        self.assertEqual(
            Evento.objects.get(feriado=self.feriado).data_inicio,
            date(2027, 2, 9),
        )

    def test_carnaval_segunda_e_terca_sao_inclusoes_explicitas(self) -> None:
        """Cada data aprovada da SME tem sua entrada no catálogo e evento."""
        self._criar()
        terca = FeriadoCalendario.objects.create(
            nome="Carnaval terça-feira",
            data_feriado=date(2027, 2, 9),
            abrangencia=1,
            tipo=TipoFeriado.MOVEL,
        )
        resposta = self.cliente.post(
            self.url,
            {
                **self.corpo,
                "nome": terca.nome,
                "feriado_uuid": str(terca.codigo_uuid),
                "data_inicio": "2027-02-09",
            },
            format="json",
        )
        self.assertEqual(resposta.status_code, 200, resposta.data)
        self.assertEqual(Evento.objects.count(), 2)

    def test_feriado_manual_e_alteravel(self) -> None:
        """Feriado cadastrado por usuário segue editável."""
        evento = self._criar()
        detalhe = reverse("eventos-detalhe", args=[evento.codigo_uuid])
        consulta = self.cliente.get(detalhe)
        self.assertEqual(consulta.status_code, 200)
        self.assertTrue(consulta.data["pode_alterar"])
        alteracao = self.cliente.put(
            detalhe, {**self.corpo, "nome": "Alterado"}, format="json"
        )
        self.assertEqual(alteracao.status_code, 200, alteracao.data)
        evento.refresh_from_db()
        self.assertEqual(evento.nome, "Alterado")

    def test_delete_e_bloqueado_apos_inclusao(self) -> None:
        """Nem SME com permissões completas exclui feriado manual."""
        evento = self._criar()
        antes = Outbox.objects.count()
        detalhe = reverse("eventos-detalhe", args=[evento.codigo_uuid])
        consulta = self.cliente.get(detalhe)
        self.assertEqual(consulta.status_code, 200)
        self.assertFalse(consulta.data["pode_excluir"])
        exclusao = self.cliente.delete(
            self.url,
            {"codigos_uuid": [str(evento.codigo_uuid)]},
            format="json",
        )
        self.assertEqual(exclusao.status_code, 400)
        self.assertEqual(
            exclusao.data["codigo"], "FERIADO_NAO_PODE_SER_EXCLUIDO"
        )
        evento.refresh_from_db()
        self.assertEqual(evento.nome, self.feriado.nome)
        self.assertFalse(evento.excluido)
        self.assertIsNone(evento.alterado_em)
        self.assertEqual(Outbox.objects.count(), antes)

    def test_lote_misto_recusa_todos_os_eventos(self) -> None:
        """A recusa de um feriado preserva também o evento comum do lote."""
        feriado = self._criar()
        comum = Evento.objects.create(
            nome="Comum",
            tipo_calendario=self.calendario,
            tipo_evento=EventoTipo.objects.create(
                descricao="Outro",
                codigo=CodigoTipoEvento.OUTROS,
                local_ocorrencia=LocalOcorrencia.SME,
                tipo_data=TipoData.UNICO,
                letivo=EventoLetivo.NAO,
            ),
            data_inicio=date(2027, 3, 1),
            letivo="2",
        )
        antes = Outbox.objects.count()
        resposta = self.cliente.delete(
            self.url,
            {
                "codigos_uuid": [
                    str(comum.codigo_uuid),
                    str(feriado.codigo_uuid),
                ]
            },
            format="json",
        )
        self.assertEqual(resposta.status_code, 400)
        self.assertFalse(Evento.objects.filter(excluido=True).exists())
        self.assertEqual(Outbox.objects.count(), antes)

    def test_consulta_de_feriado_sme_por_dre_e_ue(self) -> None:
        """O mesmo evento da rede aparece para DREs e UEs diferentes."""
        evento = self._criar()
        for nivel, dres, ues in (
            (TipoNivelAcesso.DRE, ["100001"], []),
            (TipoNivelAcesso.UE, [], [("100002", "900002")]),
        ):
            with self.subTest(nivel=nivel):
                autenticar_usuario(
                    self.cliente,
                    permissoes=["88"],
                    nivel_acesso=nivel,
                    dres=dres,
                    ues=ues,
                )
                resposta = self.cliente.get(
                    self.url,
                    {
                        "tipo_calendario_uuid": str(
                            self.calendario.codigo_uuid
                        ),
                        "eh_eventos_toda_rede": "true",
                    },
                )
                self.assertEqual(resposta.status_code, 200, resposta.data)
                self.assertEqual(resposta.data["total_itens"], 1)
                item = resposta.data["itens"][0]
                self.assertEqual(item["codigo_uuid"], str(evento.codigo_uuid))
                self.assertFalse(item["pode_excluir"])

    def test_bearer_confirma_nivel_no_ms_antes_de_incluir(self) -> None:
        """Permissão de incluir evento não concede nível SME a DRE/UE."""
        cliente = APIClient()
        cliente.credentials(
            HTTP_AUTHORIZATION=f"Bearer {gerar_token(roles=['89'])}"
        )
        for nivel in (TipoNivelAcesso.DRE, TipoNivelAcesso.UE):
            with (
                self.subTest(nivel=nivel),
                patch(
                    "apps.eventos.permissoes_feriado.ServicoAbrangencia"
                ) as servico,
            ):
                servico.return_value.obter_vigente.return_value = (
                    AbrangenciaVigente(
                        nivel,
                        frozenset({"100001"}),
                        frozenset({("100001", "900001")}),
                    )
                )
                resposta = cliente.post(self.url, self.corpo, format="json")
                self.assertEqual(resposta.status_code, 403, resposta.data)
                self.assertEqual(resposta.data["codigo"], "PERMISSION_DENIED")
                servico.return_value.obter_vigente.assert_called_once()
        self.assertFalse(Evento.objects.exists())
        with patch(
            "apps.eventos.permissoes_feriado.ServicoAbrangencia"
        ) as servico:
            servico.return_value.obter_vigente.return_value = ABRANGENCIA_SME
            resposta = cliente.post(self.url, self.corpo, format="json")
        self.assertEqual(resposta.status_code, 200, resposta.data)

    def test_ms_indisponivel_nao_inclui_como_sme(self) -> None:
        """A API informa a indisponibilidade sem permitir a escrita."""
        cliente = APIClient()
        cliente.credentials(
            HTTP_AUTHORIZATION=f"Bearer {gerar_token(roles=['89'])}"
        )
        with patch(
            "apps.eventos.permissoes_feriado.ServicoAbrangencia"
        ) as servico:
            servico.return_value.obter_vigente.side_effect = ErroDominio(
                "ABRANGENCIA_INDISPONIVEL",
                "Não foi possível confirmar o perfil.",
            )
            resposta = cliente.post(self.url, self.corpo, format="json")
        self.assertEqual(resposta.status_code, 503)
        self.assertFalse(Evento.objects.exists())

    def test_data_ano_tipo_e_escopo_invalidos_nao_gravam(self) -> None:
        """Recusa ano, tipo, letividade e escopo inválidos no cadastro."""
        for alteracao_corpo in (
            {"data_inicio": "2028-02-09"},
            {"dre_id": "100001"},
            {"dre_id": "100001", "ue_id": "900001"},
            {"letivo": 1},
        ):
            with self.subTest(mudanca=alteracao_corpo):
                resposta = self.cliente.post(
                    self.url, {**self.corpo, **alteracao_corpo}, format="json"
                )
                self.assertEqual(resposta.status_code, 400, resposta.data)
        for alteracao_catalogo in (
            {"tipo": TipoFeriado.FIXO},
            {"tipo": TipoFeriado.MOVEL, "data_feriado": date(2026, 2, 8)},
        ):
            FeriadoCalendario.objects.filter(pk=self.feriado.id).update(
                **alteracao_catalogo
            )
            resposta = self.cliente.post(self.url, self.corpo, format="json")
            self.assertEqual(resposta.status_code, 400, resposta.data)
            self.assertEqual(
                resposta.data["codigo"], "FERIADO_MANUAL_INVALIDO"
            )
        self.assertFalse(Evento.objects.exists())
        self.assertFalse(Outbox.objects.exists())

    def test_feriado_inativo_excluido_ou_ausente_nao_pode_ser_incluido(
        self,
    ) -> None:
        """Um UUID conhecido não permite usar feriado inativo ou excluído."""
        for mudanca in ({"ativo": False}, {"ativo": True, "excluido": True}):
            with self.subTest(mudanca=mudanca):
                FeriadoCalendario.objects.filter(pk=self.feriado.id).update(
                    **mudanca
                )
                resposta = self.cliente.post(
                    self.url, self.corpo, format="json"
                )
                self.assertEqual(resposta.status_code, 404, resposta.data)
                self.assertEqual(
                    resposta.data["codigo"], "FERIADO_NAO_ENCONTRADO"
                )
        self.assertFalse(Evento.objects.exists())

    def test_tipo_feriado_sem_vinculo_nao_pode_ser_excluido(self) -> None:
        """Sem feriado_id, o código do tipo ainda protege o evento."""
        evento = self._criar()
        Evento.objects.filter(pk=evento.id).update(feriado_id=None)
        resposta = self.cliente.delete(
            self.url,
            {"codigos_uuid": [str(evento.codigo_uuid)]},
            format="json",
        )
        self.assertEqual(resposta.status_code, 400)
        self.assertEqual(
            resposta.data["codigo"], "FERIADO_NAO_PODE_SER_EXCLUIDO"
        )
