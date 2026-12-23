"""Integração da reabertura com a abrangência, da rota ao banco.

Só os clientes do MS-Abrangência e do MS Institucional são simulados, com
respostas no contrato deles; a view, o serviço, a regra de abrangência e o
banco são reais.
"""

from collections.abc import Iterable, Sequence
from typing import Any
from unittest.mock import MagicMock, patch

import httpx
from django.urls import reverse
from rest_framework.test import APIClient

from apps.abrangencia.client import ClienteAbrangencia
from apps.abrangencia.constants import (
    MENSAGEM_TIPO_CALENDARIO_FORA_DA_ABRANGENCIA,
    TipoNivelAcesso,
)
from apps.calendario.repository import RepositorioModalidade
from apps.core.constants import ModalidadePedagogica
from apps.core.models import Outbox
from apps.core.tests.usuarios import USUARIO_TESTE, autenticar_usuario
from apps.fechamento.erros import MENSAGEM_REABERTURA_FORA_DA_ABRANGENCIA
from apps.fechamento.models import FechamentoReabertura
from apps.fechamento.tests.test_repository import (
    DRE_A,
    DRE_B,
    UE_A,
    UE_B,
    RepositorioReaberturaBase,
    _local,
)
from apps.institucional.client import ClienteInstitucional

MODALIDADES_EJA = {
    ModalidadePedagogica.EDUCACAO_DE_JOVENS_E_ADULTOS,
    ModalidadePedagogica.CIEJA,
}
UE_FORA = "900003"
DRES_EXISTENTES = (DRE_A, DRE_B)
UES_DA_DRE_A = (UE_A, UE_B, UE_FORA)
LISTA = "reaberturas-lista"
DETALHE = "reaberturas-detalhe"


def _ue(codigo: str) -> dict[str, Any]:
    """Monta uma UE no contrato do MS-Abrangência."""
    return {
        "codigo": codigo,
        "id": int(codigo),
        "nome": f"EMEF {codigo}",
        "nomeSimples": codigo,
        "tipoEscola": 1,
        "ehInfantil": False,
    }


def _dres_institucionais(codigos: Sequence[str]) -> list[dict[str, Any]]:
    """Responde às DREs existentes no contrato do MS Institucional."""
    return [
        {"codigoDRE": codigo, "nomeDRE": f"DRE {codigo}", "siglaDRE": "DRE"}
        for codigo in codigos
        if codigo in DRES_EXISTENTES
    ]


def _ues_institucionais(codigos: Sequence[str]) -> list[dict[str, Any]]:
    """Responde às UEs existentes no contrato do MS Institucional."""
    return [
        {
            "codigoEscola": codigo,
            "nomeEscola": f"EMEF {codigo}",
            "codigoDRE": DRE_A,
            "nomeDRE": f"DRE {DRE_A}",
            "siglaDRE": "DRE",
            "tipoEscola": "1",
            "siglaTipoEscola": "EMEF",
            "codigoTipoEscola": 1,
            "tipoEscolaId": 1,
            "tipoUnidadeId": 1,
            "subprefeituraId": None,
            "dreId": DRE_A,
            "codigoIntegracao": None,
        }
        for codigo in codigos
        if codigo in UES_DA_DRE_A
    ]


class IntegracaoAbrangenciaBase(RepositorioReaberturaBase):
    """Prepara o cliente HTTP e os microsserviços simulados."""

    def setUp(self) -> None:
        """Autentica o usuário e simula os MS e as modalidades locais."""
        super().setUp()
        self.cliente = APIClient()
        autenticar_usuario(self.cliente)
        self.ms = MagicMock(spec=ClienteAbrangencia)
        self.perfil(TipoNivelAcesso.SME)
        self.ms.buscar_modalidades.side_effect = self._modalidades
        self._modalidades_do_perfil: Sequence[int] = ()
        patcher = patch(
            "apps.abrangencia.services.obter_cliente_abrangencia",
            return_value=self.ms,
        )
        patcher.start()
        self.addCleanup(patcher.stop)
        self.institucional = MagicMock(spec=ClienteInstitucional)
        self.institucional.buscar_dres.side_effect = _dres_institucionais
        self.institucional.buscar_ues.side_effect = _ues_institucionais
        institucional = patch(
            "apps.institucional.services.obter_cliente_institucional",
            return_value=self.institucional,
        )
        institucional.start()
        self.addCleanup(institucional.stop)
        # O filtro por interseção de array só existe no PostgreSQL.
        modalidades = patch.object(
            RepositorioModalidade,
            "listar_por_modalidades_pedagogicas",
            autospec=True,
            side_effect=self._modalidades_locais,
        )
        modalidades.start()
        self.addCleanup(modalidades.stop)

    def perfil(
        self,
        nivel: TipoNivelAcesso,
        *,
        dres: tuple[Iterable[str], Iterable[str]] = ((), ()),
        ues: dict[str, tuple[Iterable[str], Iterable[str]]] | None = None,
        modalidades: Sequence[int] = (),
    ) -> None:
        """Define o que o MS responde para o perfil do usuário.

        Args:
            nivel: Nível de acesso vigente do perfil.
            dres: DREs atuais e históricas.
            ues: UEs atuais e históricas por DRE.
            modalidades: Modalidades pedagógicas do perfil no ano.
        """
        self.ms.buscar_nivel_acesso_vigente.return_value = {
            "tipo": nivel,
            "dres": [],
            "ues": [],
        }
        self.ms.buscar_dres.side_effect = (
            lambda login, perfil, historico, *filtros: [
                {"abreviacao": None, "codigo": codigo, "nome": "DRE", "id": 1}
                for codigo in dres[historico]
            ]
        )
        self.ms.buscar_ues.side_effect = (
            lambda login, perfil, dre, historico, *filtros: [
                _ue(codigo)
                for codigo in (ues or {}).get(dre, ((), ()))[historico]
            ]
        )
        self._modalidades_do_perfil = modalidades

    def _modalidades(self, *args: Any) -> list[dict[str, Any]]:
        return [
            {"descricao": "Modalidade", "id": codigo}
            for codigo in self._modalidades_do_perfil
        ]

    def _modalidades_locais(
        self, _repositorio: object, codigos: Sequence[int]
    ) -> list[dict[str, object]]:
        if MODALIDADES_EJA & set(codigos):
            return [{"id": self.eja.id, "codigo_uuid": self.eja.codigo_uuid}]
        return []

    def corpo(self, **campos: Any) -> dict[str, Any]:
        """Monta o corpo de uma reabertura no calendário EJA de 2026."""
        corpo: dict[str, Any] = {
            "tipo_calendario_uuid": str(self.calendario.codigo_uuid),
            "dre_codigo": None,
            "ue_codigo": None,
            "descricao": "Reabertura de teste",
            "data_inicio": "2026-07-04",
            "data_fim": "2026-09-14",
            "bimestres": [1],
        }
        corpo.update(campos)
        return corpo

    def assert_fora(self, resposta: Any, mensagem: str) -> None:
        """Confere a recusa por abrangência no contrato de erro."""
        self.assertEqual(resposta.status_code, 403)
        self.assertEqual(
            resposta.json(),
            {"codigo": "PERMISSION_DENIED", "mensagem": mensagem, "erros": []},
        )


class PerfilUeTest(IntegracaoAbrangenciaBase):
    """Perfil de UE com a UE A atual e a UE B só no histórico."""

    def setUp(self) -> None:
        """Define a abrangência do perfil de UE."""
        super().setUp()
        self.perfil(
            TipoNivelAcesso.UE,
            dres=((DRE_A,), ()),
            ues={DRE_A: ((UE_A,), (UE_B,))},
            modalidades=(ModalidadePedagogica.EDUCACAO_DE_JOVENS_E_ADULTOS,),
        )

    def test_cadastra_nas_ues_atual_e_historica(self) -> None:
        """As duas UEs que a tela mostra podem ser gravadas."""
        for ue in (UE_A, UE_B):
            with self.subTest(ue=ue):
                resposta = self.cliente.post(
                    reverse(LISTA),
                    self.corpo(dre_codigo=DRE_A, ue_codigo=ue),
                    format="json",
                )

                self.assertEqual(resposta.status_code, 201)
                self.assertEqual(resposta.json()["ue_codigo"], ue)

        login, perfil = self.ms.buscar_nivel_acesso_vigente.call_args.args
        self.assertEqual(login, USUARIO_TESTE.login)
        self.assertEqual(perfil, USUARIO_TESTE.perfil)

    def test_recusa_ue_fora_e_escopos_da_rede_e_da_dre(self) -> None:
        """Fora da lista, sem UE ou sem DRE, nada é gravado."""
        for campos in (
            {"dre_codigo": DRE_A, "ue_codigo": UE_FORA},
            {"dre_codigo": DRE_A},
            {},
        ):
            with self.subTest(campos=campos):
                resposta = self.cliente.post(
                    reverse(LISTA), self.corpo(**campos), format="json"
                )

                self.assert_fora(
                    resposta, MENSAGEM_REABERTURA_FORA_DA_ABRANGENCIA
                )

        self.assertFalse(FechamentoReabertura.objects.exists())
        self.assertFalse(Outbox.objects.exists())

    def test_recusa_calendario_de_outra_modalidade(self) -> None:
        """O calendário precisa ser de uma modalidade do perfil no ano."""
        self.perfil(
            TipoNivelAcesso.UE,
            dres=((DRE_A,), ()),
            ues={DRE_A: ((UE_A,), ())},
            modalidades=(ModalidadePedagogica.ENSINO_FUNDAMENTAL,),
        )

        resposta = self.cliente.post(
            reverse(LISTA),
            self.corpo(dre_codigo=DRE_A, ue_codigo=UE_A),
            format="json",
        )
        lista = self.cliente.get(
            reverse(LISTA),
            {"tipo_calendario_uuid": str(self.calendario.codigo_uuid)},
        )

        self.assert_fora(
            resposta, MENSAGEM_TIPO_CALENDARIO_FORA_DA_ABRANGENCIA
        )
        self.assert_fora(lista, MENSAGEM_TIPO_CALENDARIO_FORA_DA_ABRANGENCIA)
        self.assertFalse(FechamentoReabertura.objects.exists())

    def test_consulta_a_rede_a_propria_dre_e_a_propria_ue(self) -> None:
        """Os filtros da lista precisam estar na abrangência."""
        da_ue = self._reabertura(dre_id=DRE_A, ue_id=UE_A)
        da_dre = self._reabertura(
            dre_id=DRE_A, inicio=_local(2026, 10, 1), fim=_local(2026, 10, 9)
        )
        calendario = str(self.calendario.codigo_uuid)

        rede = self.cliente.get(
            reverse(LISTA), {"tipo_calendario_uuid": calendario}
        )
        propria = self.cliente.get(
            reverse(LISTA),
            {
                "tipo_calendario_uuid": calendario,
                "dre_codigo": DRE_A,
                "ue_codigo": UE_A,
            },
        )
        dre_inteira = self.cliente.get(
            reverse(LISTA),
            {"tipo_calendario_uuid": calendario, "dre_codigo": DRE_A},
        )
        outra_dre = self.cliente.get(
            reverse(LISTA),
            {"tipo_calendario_uuid": calendario, "dre_codigo": DRE_B},
        )

        self.assertEqual(rede.status_code, 200)
        self.assertEqual(
            [item["codigo_uuid"] for item in propria.json()["itens"]],
            [str(da_ue.codigo_uuid)],
        )
        self.assertEqual(
            [item["codigo_uuid"] for item in dre_inteira.json()["itens"]],
            [str(da_dre.codigo_uuid)],
        )
        self.assert_fora(outra_dre, MENSAGEM_REABERTURA_FORA_DA_ABRANGENCIA)

    def test_detalhe_alteracao_e_exclusao_fora_da_abrangencia(self) -> None:
        """A reabertura de outra DRE não é vista nem mexida."""
        de_outra_dre = self._reabertura(dre_id=DRE_B)
        rota = reverse(DETALHE, args=[de_outra_dre.codigo_uuid])

        detalhe = self.cliente.get(rota)
        alteracao = self.cliente.put(
            rota, self.corpo(dre_codigo=DRE_A, ue_codigo=UE_A), format="json"
        )
        exclusao = self.cliente.delete(
            reverse(LISTA),
            {"codigos_uuid": [str(de_outra_dre.codigo_uuid)]},
            format="json",
        )

        for resposta in (detalhe, alteracao, exclusao):
            self.assert_fora(resposta, MENSAGEM_REABERTURA_FORA_DA_ABRANGENCIA)
        de_outra_dre.refresh_from_db()
        self.assertFalse(de_outra_dre.excluido)
        self.assertEqual(de_outra_dre.dre_id, DRE_B)
        self.assertIsNone(de_outra_dre.alterado_rf)
        self.assertFalse(Outbox.objects.exists())


class PerfilDreTest(IntegracaoAbrangenciaBase):
    """Perfil de DRE com a DRE A atual e a DRE B só no histórico."""

    def setUp(self) -> None:
        """Define a abrangência do perfil de DRE."""
        super().setUp()
        self.perfil(
            TipoNivelAcesso.DRE,
            dres=((DRE_A,), (DRE_B,)),
            ues={DRE_A: ((UE_A, UE_B), ())},
        )

    def test_cadastra_para_as_dres_atual_e_historica(self) -> None:
        """Todas as UEs de uma DRE da lista, em qualquer calendário."""
        for dre in (DRE_A, DRE_B):
            with self.subTest(dre=dre):
                resposta = self.cliente.post(
                    reverse(LISTA),
                    self.corpo(
                        tipo_calendario_uuid=str(
                            self.outro_calendario.codigo_uuid
                        ),
                        dre_codigo=dre,
                    ),
                    format="json",
                )

                self.assertEqual(resposta.status_code, 201)
        self.ms.buscar_modalidades.assert_not_called()

    def test_recusa_a_rede(self) -> None:
        """Só o nível SME grava para toda a rede."""
        resposta = self.cliente.post(
            reverse(LISTA), self.corpo(), format="json"
        )

        self.assert_fora(resposta, MENSAGEM_REABERTURA_FORA_DA_ABRANGENCIA)


class PerfilSmeTest(IntegracaoAbrangenciaBase):
    """Perfil SME, que alcança toda a rede."""

    def test_cadastra_altera_e_exclui_na_rede(self) -> None:
        """Só o nível é consultado; as listas não são necessárias."""
        cadastro = self.cliente.post(
            reverse(LISTA), self.corpo(), format="json"
        )
        rota = reverse(DETALHE, args=[cadastro.json()["codigo_uuid"]])
        alteracao = self.cliente.put(
            rota,
            self.corpo(dre_codigo=DRE_B, data_fim="2026-09-15"),
            format="json",
        )
        exclusao = self.cliente.delete(
            reverse(LISTA),
            {"codigos_uuid": [cadastro.json()["codigo_uuid"]]},
            format="json",
        )

        self.assertEqual(
            [
                cadastro.status_code,
                alteracao.status_code,
                exclusao.status_code,
            ],
            [201, 200, 204],
        )
        self.ms.buscar_dres.assert_not_called()
        self.ms.buscar_ues.assert_not_called()
        self.ms.buscar_modalidades.assert_not_called()


class AbrangenciaIndisponivelTest(IntegracaoAbrangenciaBase):
    """Falha do MS-Abrangência."""

    def test_responde_503_e_nao_grava(self) -> None:
        """Sem confirmar a abrangência, a reabertura não é gravada."""
        self.ms.buscar_nivel_acesso_vigente.side_effect = httpx.ConnectError(
            "sem rede"
        )
        reabertura = self._reabertura(
            inicio=_local(2026, 10, 1), fim=_local(2026, 10, 9)
        )

        cadastro = self.cliente.post(
            reverse(LISTA), self.corpo(), format="json"
        )
        exclusao = self.cliente.delete(
            reverse(LISTA),
            {"codigos_uuid": [str(reabertura.codigo_uuid)]},
            format="json",
        )

        for resposta in (cadastro, exclusao):
            self.assertEqual(resposta.status_code, 503)
            self.assertEqual(
                resposta.json()["codigo"], "ABRANGENCIA_INDISPONIVEL"
            )
        self.assertEqual(FechamentoReabertura.objects.count(), 1)
        reabertura.refresh_from_db()
        self.assertFalse(reabertura.excluido)
        self.assertFalse(Outbox.objects.exists())

    def test_falha_nao_expoe_o_detalhe_tecnico(self) -> None:
        """A mensagem é a do contrato, sem o erro de rede."""
        self.ms.buscar_nivel_acesso_vigente.side_effect = httpx.ConnectError(
            "host-interno recusou"
        )

        resposta = self.cliente.get(
            reverse(LISTA),
            {
                "tipo_calendario_uuid": str(self.calendario.codigo_uuid),
                "dre_codigo": DRE_A,
            },
        )

        self.assertEqual(resposta.status_code, 503)
        self.assertNotIn("host-interno", resposta.content.decode())


class InstitucionalIndisponivelTest(IntegracaoAbrangenciaBase):
    """Falha do MS Institucional com o usuário dentro da abrangência."""

    def test_responde_503_e_nao_grava(self) -> None:
        """Sem confirmar que a DRE existe, nada é gravado."""
        self.institucional.buscar_dres.side_effect = httpx.ConnectError(
            "sem rede"
        )
        reabertura = self._reabertura()

        cadastro = self.cliente.post(
            reverse(LISTA), self.corpo(dre_codigo=DRE_A), format="json"
        )
        alteracao = self.cliente.put(
            reverse(DETALHE, args=[reabertura.codigo_uuid]),
            self.corpo(dre_codigo=DRE_A),
            format="json",
        )

        for resposta in (cadastro, alteracao):
            self.assertEqual(resposta.status_code, 503)
            self.assertEqual(
                resposta.json()["codigo"], "INSTITUCIONAL_INDISPONIVEL"
            )
        self.assertEqual(FechamentoReabertura.objects.count(), 1)
        reabertura.refresh_from_db()
        self.assertIsNone(reabertura.dre_id)
        self.assertFalse(Outbox.objects.exists())
