"""Testes integrados da replicação de feriados ao criar calendário."""

from datetime import date
from typing import cast
from unittest.mock import create_autospec
from uuid import UUID, uuid4

from django.test import TestCase

from apps.calendario.constants import ANO_FERIADO_FIXO, AbrangenciaFeriado
from apps.calendario.models import (
    FeriadoCalendario,
    Modalidade,
    TipoCalendario,
)
from apps.calendario.services import (
    ServicoReplicacaoEventosFeriado,
    ServicoTipoCalendario,
)
from apps.core.auditoria import SISTEMA
from apps.core.constants import (
    CodigoTipoEvento,
    EventoLetivo,
    LocalOcorrencia,
    TipoData,
    TipoFeriado,
)
from apps.eventos.models import Evento, EventoTipo
from apps.eventos.repository import RepositorioEvento


class ReplicacaoEventosFeriadoTest(TestCase):
    """Confere persistência e atomicidade do fluxo completo."""

    def setUp(self) -> None:
        """Cadastra as dependências mínimas do calendário."""
        self.modalidade = Modalidade.objects.create(
            descricao="Fundamental",
            codigo_uuid=uuid4(),
        )
        self.tipo_evento = EventoTipo.objects.create(
            descricao="Feriado",
            local_ocorrencia=LocalOcorrencia.SME,
            concomitancia=True,
            tipo_data=TipoData.UNICO,
            dependencia=False,
            letivo=EventoLetivo.NAO,
            ativo=True,
            codigo=CodigoTipoEvento.FERIADO,
            somente_leitura=True,
            evento_escolaaqui=False,
        )
        self.feriado_fixo = FeriadoCalendario.objects.create(
            nome="Confraternização Universal",
            abrangencia=AbrangenciaFeriado.NACIONAL,
            data_feriado=date(ANO_FERIADO_FIXO, 1, 1),
            tipo=TipoFeriado.FIXO,
            ativo=True,
        )
        self.dados = {
            "nome": "Calendário 2027",
            "ano_letivo": 2027,
            "modalidade": self.modalidade.codigo_uuid,
            "periodo": 1,
            "situacao": True,
        }

    def test_cria_eventos_fixos_e_moveis_vinculados_ao_calendario(
        self,
    ) -> None:
        """Cria um evento SME para cada feriado aplicável."""
        FeriadoCalendario.objects.create(
            nome="Feriado inativo",
            abrangencia=AbrangenciaFeriado.NACIONAL,
            data_feriado=date(ANO_FERIADO_FIXO, 2, 1),
            tipo=TipoFeriado.FIXO,
            ativo=False,
        )
        FeriadoCalendario.objects.create(
            nome="Feriado de outro ano",
            abrangencia=AbrangenciaFeriado.NACIONAL,
            data_feriado=date(2026, 2, 1),
            tipo=TipoFeriado.MOVEL,
            ativo=True,
        )
        resultado = ServicoTipoCalendario().inserir(self.dados)

        calendario = TipoCalendario.objects.get(
            codigo_uuid=cast(UUID, resultado["codigo_uuid"])
        )
        eventos = Evento.objects.filter(tipo_calendario=calendario).order_by(
            "data_inicio"
        )
        self.assertEqual(eventos.count(), 4)
        self.assertEqual(
            set(eventos.values_list("nome", "data_inicio")),
            {
                ("Confraternização Universal", date(2027, 1, 1)),
                ("Sexta-feira Santa", date(2027, 3, 26)),
                ("Páscoa", date(2027, 3, 28)),
                ("Corpus Christi", date(2027, 5, 27)),
            },
        )
        for evento in eventos:
            self.assertEqual(evento.tipo_evento_id, self.tipo_evento.id)
            self.assertEqual(evento.letivo, str(EventoLetivo.NAO))
            self.assertIsNone(evento.dre_id)
            self.assertIsNone(evento.ue_id)
            self.assertEqual(evento.criado_rf, SISTEMA.rf)

        ServicoReplicacaoEventosFeriado().replicar(calendario.id, 2027)

        self.assertEqual(
            Evento.objects.filter(tipo_calendario=calendario).count(), 4
        )

    def test_reutiliza_feriado_movel_previamente_cadastrado(self) -> None:
        """Não cria outro registro para o feriado móvel existente."""
        FeriadoCalendario.objects.create(
            nome="Páscoa",
            abrangencia=AbrangenciaFeriado.NACIONAL,
            data_feriado=date(2027, 3, 28),
            tipo=TipoFeriado.MOVEL,
            ativo=True,
        )

        ServicoTipoCalendario().inserir(self.dados)

        self.assertEqual(
            FeriadoCalendario.objects.filter(
                nome="Páscoa",
                tipo=TipoFeriado.MOVEL,
                data_feriado__year=2027,
            ).count(),
            1,
        )

    def test_reverte_calendario_sem_tipo_evento_feriado(self) -> None:
        """Cancela o cadastro quando o tipo de evento exigido não existe."""
        self.tipo_evento.delete()

        with self.assertRaisesMessage(
            ValueError,
            "Nenhum tipo de evento de feriado ativo foi encontrado.",
        ):
            ServicoTipoCalendario().inserir(self.dados)

        self.assertFalse(TipoCalendario.objects.exists())
        self.assertFalse(
            FeriadoCalendario.objects.filter(
                tipo=TipoFeriado.MOVEL,
                data_feriado__year=2027,
            ).exists()
        )

    def test_reverte_calendario_e_feriados_quando_evento_falha(self) -> None:
        """Desfaz todas as inclusões feitas pela mesma operação."""
        repositorio_evento = create_autospec(
            RepositorioEvento,
            instance=True,
        )
        repositorio_evento.existe_para_calendario_e_feriado.return_value = (
            False
        )
        repositorio_evento.inserir.side_effect = RuntimeError("falha")
        replicacao = ServicoReplicacaoEventosFeriado(
            repositorio_evento=repositorio_evento
        )
        servico = ServicoTipoCalendario(servico_replicacao=replicacao)

        with self.assertRaises(RuntimeError):
            servico.inserir(self.dados)

        self.assertFalse(
            TipoCalendario.objects.filter(nome="Calendário 2027").exists()
        )
        self.assertEqual(
            FeriadoCalendario.objects.filter(
                tipo=TipoFeriado.MOVEL,
                data_feriado__year=2027,
            ).count(),
            0,
        )
