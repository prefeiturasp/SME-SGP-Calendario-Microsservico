"""Preparação compartilhada dos testes de períodos de fechamento."""

from datetime import datetime
from typing import NotRequired, TypedDict, cast
from unittest.mock import patch
from uuid import uuid4

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from apps.calendario.models import (
    Modalidade,
    PeriodoEscolar,
    PeriodoFechamento,
    PeriodoFechamentoBimestre,
    TipoCalendario,
)
from apps.core.constants import (
    CodigoTipoEvento,
    EventoLetivo,
    LocalOcorrencia,
    TipoData,
)
from apps.core.tests.test_bearer import gerar_token
from apps.eventos.models import EventoTipo


class FechamentoBimestrePayload(TypedDict):
    """Representa um bimestre no contrato HTTP do fechamento."""

    periodoEscolarId: int
    bimestre: int
    inicioDoFechamento: NotRequired[str]
    finalDoFechamento: NotRequired[str]


class PeriodoFechamentoPayload(TypedDict):
    """Representa o contrato HTTP completo do fechamento."""

    tipoCalendarioId: str
    aplicacao: int
    migrado: bool
    fechamentosBimestres: list[FechamentoBimestrePayload]


class PeriodoFechamentoApiBase(TestCase):
    """Cria o calendário usado pelos testes HTTP de fechamento."""

    def setUp(self) -> None:
        """Cria calendário e períodos usados pelas consultas."""
        conferir = patch(
            "apps.abrangencia.services.ServicoAbrangencia."
            "conferir_tipo_calendario"
        )
        self.conferir_abrangencia = conferir.start()
        self.addCleanup(conferir.stop)
        self.modalidade = Modalidade.objects.create(
            descricao="EJA", codigo_uuid=uuid4()
        )
        self.calendario = TipoCalendario.objects.create(
            id=100,
            ano_letivo=2026,
            nome="Calendário EJA 2026",
            modalidade=self.modalidade,
            periodo=2,
            semestre=1,
        )
        self.periodos = [
            PeriodoEscolar.objects.create(
                tipo_calendario=self.calendario,
                bimestre=numero,
                periodo_inicio=f"2026-{mes:02d}-01T00:00:00-03:00",
                periodo_fim=f"2026-{mes + 1:02d}-20T00:00:00-03:00",
                codigo_uuid=uuid4(),
            )
            for numero, mes in ((1, 2), (2, 7))
        ]
        self.tipo_evento_fechamento = EventoTipo.objects.create(
            descricao="Fechamento de Bimestre",
            local_ocorrencia=LocalOcorrencia.SME,
            concomitancia=True,
            tipo_data=TipoData.INICIO_FIM,
            dependencia=True,
            letivo=EventoLetivo.OPCIONAL,
            ativo=True,
            codigo=CodigoTipoEvento.FECHAMENTO_BIMESTRE,
            somente_leitura=True,
            evento_escolaaqui=False,
        )
        self.url = reverse("periodos-fechamentos-aberturas")
        self.tipo_calendario_uuid = str(self.calendario.codigo_uuid)
        self.cliente = APIClient()
        self.cliente.credentials(
            HTTP_AUTHORIZATION=(
                "Bearer " + gerar_token(roles=["72", "73", "75"])
            ),
        )

    def _payload_salvar(self) -> PeriodoFechamentoPayload:
        """Monta o mesmo corpo completo enviado pela tela legada."""
        consulta = self.cliente.get(
            self.url,
            {
                "tipoCalendarioId": self.tipo_calendario_uuid,
                "aplicacao": "1",
            },
        )
        self.assertEqual(consulta.status_code, 200, consulta.data)
        dados = cast(PeriodoFechamentoPayload, dict(consulta.data))
        for indice, bimestre in enumerate(
            dados["fechamentosBimestres"], start=1
        ):
            mes = indice * 2
            bimestre["inicioDoFechamento"] = (
                f"2026-{mes:02d}-01T00:00:00-03:00"
            )
            bimestre["finalDoFechamento"] = f"2026-{mes:02d}-10T00:00:00-03:00"
        return dados

    def _criar_fechamento(
        self,
        aplicacao: int | None,
        inicio: str = "2026-04-20T00:00:00Z",
        final: str = "2026-04-30T00:00:00Z",
        criado_em: datetime | None = None,
    ) -> PeriodoFechamento:
        """Cria um fechamento completo para os períodos do calendário."""
        fechamento = PeriodoFechamento.objects.create(
            aplicacao=aplicacao,
            criado_em=criado_em or timezone.now(),
            criado_por="Maria",
            criado_rf="1234567",
        )
        for periodo in self.periodos:
            PeriodoFechamentoBimestre.objects.create(
                periodo_fechamento=fechamento,
                periodo_escolar=periodo,
                inicio_fechamento=inicio,
                final_fechamento=final,
                codigo_uuid=uuid4(),
            )
        return fechamento
