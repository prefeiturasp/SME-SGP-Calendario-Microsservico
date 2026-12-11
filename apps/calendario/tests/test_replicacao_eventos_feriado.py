"""Testes integrados da replicação de feriados ao criar calendário."""

from concurrent.futures import ThreadPoolExecutor
from datetime import date
from threading import Barrier
from typing import cast
from unittest import skipUnless
from unittest.mock import create_autospec, patch
from uuid import UUID, uuid4

from django.db import close_old_connections, connection
from django.test import TestCase, TransactionTestCase

from apps.calendario.constants import ANO_FERIADO_FIXO, AbrangenciaFeriado
from apps.calendario.models import (
    FeriadoCalendario,
    Modalidade,
    TipoCalendario,
)
from apps.calendario.repository import RepositorioFeriadoCalendario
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
        if connection.vendor == "sqlite":
            bloquear_moveis = patch.object(
                RepositorioFeriadoCalendario,
                "bloquear_geracao_moveis",
                autospec=True,
            )
            bloquear_moveis.start()
            self.addCleanup(bloquear_moveis.stop)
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
        self.assertEqual(eventos.count(), 6)
        self.assertEqual(
            set(eventos.values_list("nome", "data_inicio")),
            {
                ("Confraternização Universal", date(2027, 1, 1)),
                ("Carnaval (segunda-feira)", date(2027, 2, 8)),
                ("Carnaval", date(2027, 2, 9)),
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
            Evento.objects.filter(tipo_calendario=calendario).count(), 6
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

    def test_reutiliza_carnaval_do_legado_e_completa_segunda(self) -> None:
        """Reutiliza a terça Carnaval e gera somente a segunda ausente."""
        terca = FeriadoCalendario.objects.create(
            nome="Carnaval",
            abrangencia=AbrangenciaFeriado.NACIONAL,
            data_feriado=date(2027, 2, 9),
            tipo=TipoFeriado.MOVEL,
            ativo=True,
        )

        resultado = ServicoTipoCalendario().inserir(self.dados)
        calendario = TipoCalendario.objects.get(
            codigo_uuid=cast(UUID, resultado["codigo_uuid"])
        )
        ServicoReplicacaoEventosFeriado().replicar(calendario.id, 2027)

        self.assertEqual(
            FeriadoCalendario.objects.filter(
                nome__icontains="Carnaval", data_feriado__year=2027
            ).count(),
            2,
        )
        self.assertEqual(
            Evento.objects.filter(
                tipo_calendario=calendario, feriado_id=terca.id
            ).count(),
            1,
        )
        self.assertEqual(
            set(
                Evento.objects.filter(
                    tipo_calendario=calendario, nome__icontains="Carnaval"
                ).values_list("nome", "data_inicio", "data_fim")
            ),
            {
                (
                    "Carnaval (segunda-feira)",
                    date(2027, 2, 8),
                    date(2027, 2, 8),
                ),
                ("Carnaval", date(2027, 2, 9), date(2027, 2, 9)),
            },
        )

    def test_tres_abrangencias_recebem_o_mesmo_tratamento(self) -> None:
        """Os três alcances produzem eventos SME, sem cópias por unidade."""
        for abrangencia in (
            AbrangenciaFeriado.ESTADUAL,
            AbrangenciaFeriado.MUNICIPAL,
        ):
            FeriadoCalendario.objects.create(
                nome=f"Feriado {abrangencia}",
                abrangencia=abrangencia,
                data_feriado=date(1900, 4, int(abrangencia)),
                tipo=TipoFeriado.FIXO,
            )
        resultado = ServicoTipoCalendario().inserir(self.dados)
        eventos = Evento.objects.filter(
            tipo_calendario__codigo_uuid=cast(UUID, resultado["codigo_uuid"])
        )
        self.assertEqual(eventos.count(), 8)
        self.assertFalse(eventos.exclude(dre_id=None, ue_id=None).exists())
        self.assertEqual(eventos.filter(nome__icontains="Carnaval").count(), 2)

    def test_configuracao_invalida_reverte_toda_a_criacao(self) -> None:
        """Tipo letivo ou fora da SME não gera um calendário parcial."""
        for alteracoes in (
            {"letivo": EventoLetivo.SIM},
            {
                "letivo": EventoLetivo.NAO,
                "local_ocorrencia": LocalOcorrencia.UE,
            },
        ):
            with self.subTest(alteracoes=alteracoes):
                EventoTipo.objects.filter(pk=self.tipo_evento.id).update(
                    **alteracoes
                )
                with self.assertRaisesMessage(ValueError, "nível SME"):
                    ServicoTipoCalendario().inserir(self.dados)
                self.assertFalse(TipoCalendario.objects.exists())
                self.assertFalse(Evento.objects.exists())
                self.assertFalse(
                    FeriadoCalendario.objects.filter(
                        tipo=TipoFeriado.MOVEL
                    ).exists()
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


@skipUnless(
    connection.vendor == "postgresql", "Exige bloqueios reais do PostgreSQL"
)
class ReplicacaoConcorrenteTest(TransactionTestCase):
    """Dois calendários usam o mesmo catálogo sem duplicar os móveis."""

    def test_calendarios_simultaneos_reutilizam_catalogo_anual(self) -> None:
        """O bloqueio por ano impede duplicação entre calendários."""
        modalidade = Modalidade.objects.create(
            descricao="Fundamental", codigo_uuid=uuid4()
        )
        EventoTipo.objects.create(
            descricao="Feriado",
            codigo=CodigoTipoEvento.FERIADO,
            local_ocorrencia=LocalOcorrencia.SME,
            tipo_data=TipoData.UNICO,
            letivo=EventoLetivo.NAO,
        )
        barreira = Barrier(2)

        def cadastrar(numero: int) -> None:
            close_old_connections()
            try:
                barreira.wait(timeout=10)
                ServicoTipoCalendario().inserir(
                    {
                        "nome": f"Calendário {numero}",
                        "ano_letivo": 2027,
                        "modalidade": modalidade.codigo_uuid,
                        "periodo": 1,
                        "situacao": True,
                    }
                )
            finally:
                connection.close()

        with ThreadPoolExecutor(max_workers=2) as executor:
            tarefas = [executor.submit(cadastrar, n) for n in (1, 2)]
            for tarefa in tarefas:
                tarefa.result(timeout=20)
        self.assertEqual(TipoCalendario.objects.count(), 2)
        self.assertEqual(FeriadoCalendario.objects.count(), 5)
        self.assertEqual(Evento.objects.count(), 10)
