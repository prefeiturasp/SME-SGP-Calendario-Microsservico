"""Testes do repository do app eventos."""

from datetime import UTC, date, datetime, timedelta
from typing import Any, cast
from uuid import UUID, uuid4

from django.core.exceptions import ObjectDoesNotExist
from django.db import connection
from django.test import SimpleTestCase, TestCase

from apps.abrangencia.constants import TipoNivelAcesso
from apps.abrangencia.dominio.abrangencia_vigente import (
    ABRANGENCIA_SME,
    AbrangenciaVigente,
)
from apps.calendario.models import (
    Dre,
    FeriadoCalendario,
    Modalidade,
    PeriodoEscolar,
    PeriodoFechamento,
    PeriodoFechamentoBimestre,
    TipoCalendario,
    Ue,
)
from apps.core.auditoria import SISTEMA, UsuarioAuditoria
from apps.core.constants import (
    CodigoTipoEvento,
    EventoLetivo,
    LocalOcorrencia,
    StatusEvento,
    TipoData,
    TipoFeriado,
)
from apps.core.repository import RepositorioBase, RespostaPaginada
from apps.eventos.models import Evento, EventoFechamento, EventoTipo
from apps.eventos.repository import (
    CAMPOS_PUBLICOS_TIPO_EVENTO,
    FiltroEventosDoPeriodo,
    RepositorioEvento,
    RepositorioEventoFechamento,
    RepositorioTipoEvento,
)

DRE_A = "100000"
DRE_B = "100001"
UE_A = "900001"
UE_B = "900002"


def _tipo(descricao: str = "Tipo de teste", **campos: object) -> EventoTipo:
    """Cria um tipo de evento fictício."""
    valores = {
        "descricao": descricao,
        "local_ocorrencia": 5,
        "concomitancia": True,
        "tipo_data": 2,
        "dependencia": False,
        "letivo": 2,
        "ativo": True,
        "codigo": 1,
        "somente_leitura": False,
        "evento_escolaaqui": False,
    }
    valores.update(campos)
    return EventoTipo.objects.create(**valores)


class RepositorioTipoEventoTest(TestCase):
    """Confere a listagem dos tipos de evento."""

    def test_lista_so_tipos_ativos_e_nao_excluidos(self) -> None:
        """Tipos inativos e excluídos ficam de fora, em ordem de id."""
        primeiro = _tipo("Primeiro")
        _tipo("Inativo", ativo=False)
        _tipo("Excluido", excluido=True)
        ultimo = _tipo("Ultimo")

        tipos = RepositorioTipoEvento().listar_ativos()

        self.assertEqual(
            [tipo["id"] for tipo in tipos], [primeiro.id, ultimo.id]
        )


class RepositorioEventoBase(TestCase):
    """Prepara calendário, tipos e tabelas de DRE e UE."""

    @classmethod
    def setUpClass(cls) -> None:
        """Cria as tabelas de DRE e UE, que o projeto não gerencia."""
        with connection.schema_editor() as editor:
            editor.create_model(Dre)
            editor.create_model(Ue)
        super().setUpClass()

    @classmethod
    def tearDownClass(cls) -> None:
        """Remove as tabelas de DRE e UE."""
        super().tearDownClass()
        with connection.schema_editor() as editor:
            editor.delete_model(Ue)
            editor.delete_model(Dre)

    def setUp(self) -> None:
        """Cria o calendário e dois tipos de evento."""
        self.calendario = TipoCalendario.objects.create(
            ano_letivo=2026, nome="Calendário de teste"
        )
        self.outro_calendario = TipoCalendario.objects.create(
            ano_letivo=2026, nome="Outro calendário"
        )
        self.tipo = _tipo("Tipo A")
        self.outro_tipo = _tipo("Tipo B")
        self.repositorio = RepositorioEvento()

    def _evento(
        self,
        nome: str,
        inicio: str,
        fim: str | None = None,
        **campos: object,
    ) -> Evento:
        """Cria um evento no calendário de teste."""
        valores = {
            "nome": nome,
            "data_inicio": date.fromisoformat(inicio),
            "data_fim": date.fromisoformat(fim or inicio),
            "letivo": "2",
            "tipo_calendario": self.calendario,
            "tipo_evento": self.tipo,
            "migrado": False,
        }
        valores.update(campos)
        return Evento.objects.create(**valores)

    def _listar(
        self, pagina: int = 0, tamanho: int = 50, **filtro: object
    ) -> RespostaPaginada:
        """Lista os eventos do calendário de teste com o filtro dado."""
        filtro.setdefault("tipo_calendario_id", self.calendario.id)
        return self.repositorio.listar_filtrado(filtro, pagina, tamanho)

    def _nomes(
        self, pagina: int = 0, tamanho: int = 50, **filtro: object
    ) -> list[str]:
        """Devolve só os nomes dos eventos listados."""
        return [
            cast(str, item["nome"])
            for item in self._listar(pagina, tamanho, **filtro)["itens"]
        ]


class ListarFiltradoTest(RepositorioEventoBase):
    """Confere os filtros e a paginação da lista."""

    def test_so_eventos_do_calendario_e_nao_excluidos(self) -> None:
        """Eventos de outro calendário ou excluídos não aparecem."""
        self._evento("Dentro", "2026-03-01")
        self._evento("Excluido", "2026-03-02", excluido=True)
        self._evento(
            "Outro calendario",
            "2026-03-03",
            tipo_calendario=self.outro_calendario,
        )

        self.assertEqual(self._nomes(), ["Dentro"])

    def test_ordena_do_mais_recente_criado_ou_alterado(self) -> None:
        """Começa pelo evento criado ou alterado mais recentemente."""
        antigo = self._evento("Antigo", "2026-03-01")
        novo = self._evento("Novo", "2026-03-02")
        alterado = self._evento("Alterado", "2026-03-03")
        base = datetime(2026, 1, 5, 8, 0, tzinfo=UTC)
        Evento.objects.filter(pk=antigo.pk).update(criado_em=base)
        Evento.objects.filter(pk=novo.pk).update(
            criado_em=base + timedelta(days=1)
        )
        Evento.objects.filter(pk=alterado.pk).update(
            criado_em=base, alterado_em=base + timedelta(days=2)
        )

        ids = [item["id"] for item in self._listar()["itens"]]

        self.assertEqual(ids, [alterado.id, novo.id, antigo.id])

    def test_empate_comeca_pelo_ultimo_gravado(self) -> None:
        """Com a mesma data de criação, o último gravado vem primeiro."""
        primeiro = self._evento("Primeiro", "2026-03-01")
        segundo = self._evento("Segundo", "2026-03-01")

        ids = [item["id"] for item in self._listar()["itens"]]

        self.assertEqual(ids, [segundo.id, primeiro.id])

    def test_sem_dre_nao_recorta_por_dre(self) -> None:
        """Sem DRE no filtro, todos os eventos entram."""
        self._evento("Rede", "2026-03-01")
        self._evento("DRE", "2026-03-02", dre_id=DRE_A)
        self._evento("UE", "2026-03-03", dre_id=DRE_B, ue_id=UE_B)

        self.assertCountEqual(self._nomes(), ["Rede", "DRE", "UE"])

    def test_dre_traz_so_os_eventos_da_dre(self) -> None:
        """Com DRE, entram os eventos dela e das suas UEs, sem os da rede."""
        self._evento("Rede", "2026-03-01")
        self._evento("DRE A", "2026-03-02", dre_id=DRE_A)
        self._evento("UE da A", "2026-03-03", dre_id=DRE_A, ue_id=UE_A)
        self._evento("DRE B", "2026-03-04", dre_id=DRE_B)

        self.assertCountEqual(self._nomes(dre_id=DRE_A), ["DRE A", "UE da A"])

    def test_dre_e_ue_traz_so_os_eventos_da_ue(self) -> None:
        """Com DRE e UE, entram só os eventos da UE."""
        self._evento("Rede", "2026-03-01")
        self._evento("DRE A", "2026-03-02", dre_id=DRE_A)
        self._evento("UE A", "2026-03-03", dre_id=DRE_A, ue_id=UE_A)
        self._evento("UE B", "2026-03-04", dre_id=DRE_A, ue_id=UE_B)

        self.assertEqual(self._nomes(dre_id=DRE_A, ue_id=UE_A), ["UE A"])

    def test_ue_de_outra_dre_nao_entra(self) -> None:
        """A UE só é considerada junto com a DRE dela."""
        self._evento("UE A na DRE A", "2026-03-01", dre_id=DRE_A, ue_id=UE_A)

        self.assertEqual(self._nomes(dre_id=DRE_B, ue_id=UE_A), [])

    def test_ue_sem_dre_e_ignorada(self) -> None:
        """Sem DRE, o filtro de UE não recorta a lista."""
        self._evento("Rede", "2026-03-01")
        self._evento("UE A", "2026-03-02", dre_id=DRE_A, ue_id=UE_A)

        self.assertCountEqual(self._nomes(ue_id=UE_A), ["Rede", "UE A"])

    def test_abrangencia_de_dre_ve_a_rede_e_as_suas_dres(self) -> None:
        """O usuário de DRE vê a rede e os eventos das DREs dele."""
        self._evento("Rede", "2026-03-01")
        self._evento("DRE A", "2026-03-02", dre_id=DRE_A)
        self._evento("UE da A", "2026-03-03", dre_id=DRE_A, ue_id=UE_A)
        self._evento("DRE B", "2026-03-04", dre_id=DRE_B)
        abrangencia = AbrangenciaVigente(
            TipoNivelAcesso.DRE, frozenset({DRE_A}), frozenset()
        )

        self.assertCountEqual(
            self._nomes(abrangencia=abrangencia),
            ["Rede", "DRE A", "UE da A"],
        )

    def test_abrangencia_de_ue_ve_a_rede_e_as_suas_ues(self) -> None:
        """O usuário de UE vê a rede e os eventos das UEs dele."""
        self._evento("Rede", "2026-03-01")
        self._evento("DRE A", "2026-03-02", dre_id=DRE_A)
        self._evento("UE A", "2026-03-03", dre_id=DRE_A, ue_id=UE_A)
        self._evento("UE B", "2026-03-04", dre_id=DRE_A, ue_id=UE_B)
        abrangencia = AbrangenciaVigente(
            TipoNivelAcesso.UE, frozenset(), frozenset({(DRE_A, UE_A)})
        )

        self.assertCountEqual(
            self._nomes(abrangencia=abrangencia), ["Rede", "UE A"]
        )

    def test_abrangencia_sme_ve_tudo(self) -> None:
        """O nível SME não recorta a lista."""
        self._evento("Rede", "2026-03-01")
        self._evento("DRE B", "2026-03-02", dre_id=DRE_B)

        self.assertCountEqual(
            self._nomes(abrangencia=ABRANGENCIA_SME), ["Rede", "DRE B"]
        )

    def test_so_eventos_de_toda_a_rede(self) -> None:
        """O indicador de rede traz só eventos sem DRE e sem UE."""
        self._evento("Rede", "2026-03-01")
        self._evento("DRE A", "2026-03-02", dre_id=DRE_A)

        self.assertEqual(self._nomes(eh_eventos_toda_rede=True), ["Rede"])

    def test_filtra_por_tipo_de_evento(self) -> None:
        """Traz só os eventos do tipo pedido."""
        self._evento("Do tipo A", "2026-03-01")
        self._evento("Do tipo B", "2026-03-02", tipo_evento=self.outro_tipo)

        self.assertEqual(
            self._nomes(tipo_evento_id=self.outro_tipo.id), ["Do tipo B"]
        )

    def test_filtra_por_trecho_do_nome(self) -> None:
        """A busca por nome ignora maiúsculas e minúsculas."""
        self._evento("Reunião de pais", "2026-03-01")
        self._evento("Passeio", "2026-03-02")

        self.assertEqual(self._nomes(nome_evento="REUNI"), ["Reunião de pais"])

    def test_filtra_por_sobreposicao_de_periodo(self) -> None:
        """Entra o evento cujo intervalo toca o período pedido."""
        self._evento("Antes", "2026-03-01", "2026-03-05")
        self._evento("Atravessa o inicio", "2026-03-08", "2026-03-12")
        self._evento("Dentro", "2026-03-15")
        self._evento("Atravessa o fim", "2026-03-19", "2026-03-25")
        self._evento("Depois", "2026-04-01")

        nomes = self._nomes(
            data_inicio=date(2026, 3, 10), data_fim=date(2026, 3, 20)
        )

        self.assertCountEqual(
            nomes, ["Atravessa o inicio", "Dentro", "Atravessa o fim"]
        )

    def test_so_data_inicial_ou_so_data_final(self) -> None:
        """Cada limite do período funciona sozinho."""
        self._evento("Marco", "2026-03-01")
        self._evento("Abril", "2026-04-01")

        self.assertEqual(self._nomes(data_inicio=date(2026, 3, 15)), ["Abril"])
        self.assertEqual(self._nomes(data_fim=date(2026, 3, 15)), ["Marco"])

    def test_evento_sem_data_final_conta_como_data_unica(self) -> None:
        """Sem data final, vale a data de início para o período."""
        self._evento("Sem fim", "2026-03-15", data_fim=None)
        Evento.objects.filter(nome="Sem fim").update(data_fim=None)

        self.assertEqual(
            self._nomes(data_inicio=date(2026, 3, 10)), ["Sem fim"]
        )
        self.assertEqual(self._nomes(data_inicio=date(2026, 3, 16)), [])

    def test_paginacao(self) -> None:
        """Devolve a página pedida e o total geral."""
        for dia in range(1, 6):
            self._evento(f"Evento {dia}", f"2026-03-0{dia}")

        pagina = self._listar(pagina=1, tamanho=2)

        self.assertEqual(
            [item["nome"] for item in pagina["itens"]],
            ["Evento 3", "Evento 2"],
        )
        self.assertEqual(pagina["total_itens"], 5)
        self.assertEqual(pagina["pagina_atual"], 1)
        self.assertEqual(pagina["tamanho_pagina"], 2)

    def test_pagina_alem_do_fim_vem_vazia(self) -> None:
        """Página inexistente devolve lista vazia e o total."""
        self._evento("Unico", "2026-03-01")

        pagina = self._listar(pagina=3, tamanho=10)

        self.assertEqual(pagina["itens"], [])
        self.assertEqual(pagina["total_itens"], 1)

    def test_paginacao_negativa_e_recusada(self) -> None:
        """Parâmetros negativos levantam erro."""
        for pagina, tamanho in ((-1, 10), (0, -1)):
            with (
                self.subTest(pagina=pagina, tamanho=tamanho),
                self.assertRaises(ValueError),
            ):
                self._listar(pagina=pagina, tamanho=tamanho)

    def test_monta_o_item(self) -> None:
        """O item traz o tipo agrupado e a descrição da UE."""
        Dre.objects.create(id=1, dre_id=DRE_A, nome="DRE FICTICIA")
        Ue.objects.create(id=1, ue_id=UE_A, nome="UE FICTICIA")
        evento = self._evento("Com UE", "2026-03-01", dre_id=DRE_A, ue_id=UE_A)

        item = self._listar()["itens"][0]

        self.assertEqual(item["id"], evento.id)
        self.assertEqual(
            item["tipo_evento"],
            {"id": self.tipo.id, "descricao": "Tipo A"},
        )
        self.assertNotIn("tipo_evento__descricao", item)
        self.assertNotIn("tipo_calendario__codigo_uuid", item)
        self.assertEqual(
            item["tipo_calendario_uuid"], self.calendario.codigo_uuid
        )
        self.assertEqual(item["descricao_dre_ue"], "UE FICTICIA")
        self.assertEqual(item["status"], 1)

    def test_descricao_da_dre_e_vazia_na_rede(self) -> None:
        """Evento de DRE usa o nome da DRE; evento de rede fica sem nome."""
        Dre.objects.create(id=1, dre_id=DRE_A, nome="DRE FICTICIA")
        self._evento("Da DRE", "2026-03-01", dre_id=DRE_A)
        self._evento("Da rede", "2026-03-02")

        itens = self._listar()["itens"]

        self.assertEqual(
            {item["nome"]: item["descricao_dre_ue"] for item in itens},
            {"Da DRE": "DRE FICTICIA", "Da rede": None},
        )

    def test_nao_faz_consulta_por_item(self) -> None:
        """O número de consultas não cresce com o tamanho da página."""
        Dre.objects.create(id=1, dre_id=DRE_A, nome="DRE FICTICIA")
        Ue.objects.create(id=1, ue_id=UE_A, nome="UE FICTICIA")
        for dia in range(1, 6):
            self._evento(
                f"Evento {dia}", f"2026-03-0{dia}", dre_id=DRE_A, ue_id=UE_A
            )

        with self.assertNumQueries(4):
            self._listar()


class ListarPorUuidsTest(RepositorioEventoBase):
    """Confere a busca de eventos por código UUID."""

    def test_traz_so_os_ativos_pedidos(self) -> None:
        """Eventos excluídos, inexistentes e não pedidos ficam de fora."""
        primeiro = self._evento("Primeiro", "2026-03-01")
        segundo = self._evento("Segundo", "2026-03-02")
        self._evento("Nao pedido", "2026-03-03")
        excluido = self._evento("Excluido", "2026-03-04", excluido=True)

        eventos = self.repositorio.listar_por_uuids(
            [
                segundo.codigo_uuid,
                primeiro.codigo_uuid,
                excluido.codigo_uuid,
                UUID("00000000-0000-0000-0000-000000000001"),
            ]
        )

        self.assertEqual(
            [evento["id"] for evento in eventos], [primeiro.id, segundo.id]
        )


class ListarIdsDaSerieTest(RepositorioEventoBase):
    """Confere a busca dos eventos de uma série."""

    def test_traz_so_os_seguintes_da_mesma_serie_ativos(self) -> None:
        """Filtra por pai, data e exclusão, e deixa o evento de fora."""
        pai = self._evento("Pai", "2026-03-03")
        anterior = self._evento("Anterior", "2026-03-10", evento_pai=pai)
        atual = self._evento("Atual", "2026-03-17", evento_pai=pai)
        tardio = self._evento("Tardio", "2026-03-31", evento_pai=pai)
        mesmo_dia = self._evento("Mesmo dia", "2026-03-17", evento_pai=pai)
        self._evento("Excluido", "2026-03-24", evento_pai=pai, excluido=True)
        outro_pai = self._evento("Outro pai", "2026-03-03")
        self._evento("De outra serie", "2026-03-24", evento_pai=outro_pai)
        self.assertIsNotNone(anterior)

        ids = self.repositorio.listar_ids_da_serie(
            pai.id, atual.id, date(2026, 3, 17)
        )

        self.assertEqual(ids, [mesmo_dia.id, tardio.id])


class ObterDetalheTest(RepositorioEventoBase):
    """Confere o detalhe do evento."""

    def test_traz_os_campos_e_os_bimestres_ordenados(self) -> None:
        """Devolve o evento com os bimestres vinculados em ordem."""
        evento = self._evento("Fechamento", "2026-03-01")
        fechamento = PeriodoFechamento.objects.create(aplicacao=1)
        for numero, identificador in ((2, 11), (1, 12)):
            periodo = PeriodoEscolar.objects.create(
                tipo_calendario=self.calendario,
                bimestre=numero,
                periodo_inicio="2026-01-01T00:00:00Z",
                periodo_fim="2026-03-01T00:00:00Z",
            )
            vinculo = PeriodoFechamentoBimestre.objects.create(
                periodo_fechamento=fechamento,
                periodo_escolar=periodo,
                inicio_fechamento="2026-02-20T00:00:00Z",
                final_fechamento="2026-03-01T00:00:00Z",
            )
            EventoFechamento.objects.create(
                id=identificador, evento=evento, fechamento=vinculo
            )

        detalhe = self.repositorio.obter_detalhe(evento.codigo_uuid)

        self.assertEqual(detalhe["nome"], "Fechamento")
        self.assertEqual(detalhe["bimestre"], [1, 2])
        self.assertIs(detalhe["originado_por_fechamento"], True)

    def test_traz_os_codigos_uuid_do_calendario_e_do_feriado(self) -> None:
        """O detalhe informa os códigos públicos do calendário e do feriado."""
        feriado = _feriado(TipoFeriado.MOVEL)
        com_feriado = self._evento(
            "Com feriado", "2026-03-01", feriado=feriado
        )
        sem_feriado = self._evento("Sem feriado", "2026-03-02")

        detalhe = self.repositorio.obter_detalhe(com_feriado.codigo_uuid)
        simples = self.repositorio.obter_detalhe(sem_feriado.codigo_uuid)

        self.assertEqual(
            detalhe["tipo_calendario_uuid"], self.calendario.codigo_uuid
        )
        self.assertEqual(detalhe["feriado_uuid"], feriado.codigo_uuid)
        self.assertEqual(detalhe["feriado_id"], feriado.id)
        self.assertIsNone(simples["feriado_uuid"])

    def test_ignora_vinculo_excluido(self) -> None:
        """Vínculo excluído não conta."""
        evento = self._evento("Fechamento", "2026-03-01")
        fechamento = PeriodoFechamento.objects.create(aplicacao=1)
        periodo = PeriodoEscolar.objects.create(
            tipo_calendario=self.calendario,
            bimestre=3,
            periodo_inicio="2026-01-01T00:00:00Z",
            periodo_fim="2026-03-01T00:00:00Z",
        )
        vinculo = PeriodoFechamentoBimestre.objects.create(
            periodo_fechamento=fechamento,
            periodo_escolar=periodo,
            inicio_fechamento="2026-02-20T00:00:00Z",
            final_fechamento="2026-03-01T00:00:00Z",
        )
        EventoFechamento.objects.create(
            id=1, evento=evento, fechamento=vinculo, excluido=True
        )

        detalhe = self.repositorio.obter_detalhe(evento.codigo_uuid)
        self.assertEqual(detalhe["bimestre"], [])
        self.assertIs(detalhe["originado_por_fechamento"], False)

    def test_evento_sem_vinculo_tem_lista_vazia(self) -> None:
        """Evento sem fechamento devolve bimestres vazios."""
        evento = self._evento("Simples", "2026-03-01")

        detalhe = self.repositorio.obter_detalhe(evento.codigo_uuid)
        self.assertEqual(detalhe["bimestre"], [])
        self.assertIs(detalhe["originado_por_fechamento"], False)

    def test_evento_inexistente_ou_excluido(self) -> None:
        """Levanta erro quando o evento não existe ou foi excluído."""
        excluido = self._evento("Excluido", "2026-03-01", excluido=True)

        for codigo in (
            UUID("00000000-0000-0000-0000-000000000005"),
            excluido.codigo_uuid,
        ):
            with (
                self.subTest(codigo=codigo),
                self.assertRaises(ObjectDoesNotExist),
            ):
                self.repositorio.obter_detalhe(codigo)


class EventoFechamentoRepositoryTest(RepositorioEventoBase):
    """Confere a reativação do vínculo que identifica a origem do evento."""

    def test_reativa_e_aponta_para_o_evento_atual(self) -> None:
        """Reutiliza o vínculo excluído e registra quem fez a alteração."""
        antigo = self._evento("Antigo", "2026-03-01")
        atual = self._evento("Atual", "2026-03-02")
        fechamento = PeriodoFechamento.objects.create(aplicacao=1)
        periodo = PeriodoEscolar.objects.create(
            tipo_calendario=self.calendario,
            bimestre=1,
            periodo_inicio="2026-01-01T00:00:00Z",
            periodo_fim="2026-03-01T00:00:00Z",
        )
        bimestre = PeriodoFechamentoBimestre.objects.create(
            periodo_fechamento=fechamento,
            periodo_escolar=periodo,
            inicio_fechamento="2026-02-20T00:00:00Z",
            final_fechamento="2026-03-01T00:00:00Z",
        )
        vinculo = EventoFechamento.objects.create(
            evento=antigo,
            fechamento=bimestre,
            excluido=True,
        )
        usuario = UsuarioAuditoria("Maria", "1234567")

        resultado = RepositorioEventoFechamento().garantir_vinculo(
            atual.id,
            bimestre.id,
            usuario,
        )

        vinculo.refresh_from_db()
        self.assertEqual(resultado["id"], vinculo.id)
        self.assertEqual(vinculo.evento_id, atual.id)
        self.assertFalse(vinculo.excluido)
        self.assertEqual(vinculo.alterado_por, "Maria")
        self.assertEqual(vinculo.alterado_rf, "1234567")
        self.assertIsNotNone(vinculo.alterado_em)


def _feriado(tipo: TipoFeriado, **campos: object) -> FeriadoCalendario:
    """Cria um feriado fictício."""
    valores: dict[str, object] = {
        "nome": "Feriado fictício",
        "abrangencia": 1,
        "data_feriado": date(2026, 4, 21),
        "tipo": tipo,
    }
    valores.update(campos)
    return FeriadoCalendario.objects.create(**valores)


class ChavesInternasTest(RepositorioEventoBase):
    """Confere a conversão dos códigos UUID em chaves internas."""

    def test_id_do_calendario(self) -> None:
        """Encontra o calendário ativo pelo código UUID."""
        self.assertEqual(
            self.repositorio.id_do_calendario(self.calendario.codigo_uuid),
            self.calendario.id,
        )

    def test_id_e_ano_do_calendario(self) -> None:
        """Encontra o calendário ativo e o ano letivo dele."""
        self.assertEqual(
            self.repositorio.id_e_ano_do_calendario(
                self.calendario.codigo_uuid
            ),
            (self.calendario.id, 2026),
        )

    def test_calendario_inexistente_ou_excluido(self) -> None:
        """Calendário inexistente ou excluído retorna erro."""
        excluido = TipoCalendario.objects.create(
            ano_letivo=2026, nome="Excluído", excluido=True
        )
        consultas = (
            self.repositorio.id_do_calendario,
            self.repositorio.id_e_ano_do_calendario,
        )
        for consulta in consultas:
            for codigo in (uuid4(), excluido.codigo_uuid):
                with (
                    self.subTest(consulta=consulta.__name__, codigo=codigo),
                    self.assertRaises(ObjectDoesNotExist),
                ):
                    consulta(codigo)

    def test_id_do_feriado(self) -> None:
        """Encontra o feriado ativo pelo código UUID."""
        feriado = _feriado(TipoFeriado.FIXO)

        self.assertEqual(
            self.repositorio.id_do_feriado(feriado.codigo_uuid), feriado.id
        )

    def test_feriado_inexistente_ou_excluido(self) -> None:
        """Feriado inexistente ou excluído levanta erro."""
        excluido = _feriado(TipoFeriado.FIXO, excluido=True)
        for codigo in (uuid4(), excluido.codigo_uuid):
            with (
                self.subTest(codigo=codigo),
                self.assertRaises(ObjectDoesNotExist),
            ):
                self.repositorio.id_do_feriado(codigo)


def _dados_tipo(**extras: object) -> dict[str, object]:
    """Monta os campos obrigatórios de um tipo de evento."""
    dados: dict[str, object] = {
        "descricao": "Reunião",
        "local_ocorrencia": LocalOcorrencia.UE.value,
        "tipo_data": TipoData.UNICO.value,
        "letivo": EventoLetivo.SIM.value,
        "concomitancia": True,
        "dependencia": False,
        "ativo": True,
        "codigo": CodigoTipoEvento.SEM_ATRIBUICAO.value,
    }
    dados.update(extras)
    return dados


def _criar_evento(tipo: EventoTipo, **extras: object) -> Evento:
    """Cria um evento vinculado ao tipo informado."""
    modalidade = Modalidade.objects.create(
        descricao="Fundamental", codigo_uuid=uuid4()
    )
    calendario = TipoCalendario.objects.create(
        ano_letivo=2026, nome="Anual", modalidade=modalidade
    )
    dados: dict[str, object] = {
        "nome": "Evento",
        "data_inicio": "2026-03-01",
        "letivo": "2026",
        "tipo_calendario": calendario,
        "tipo_evento": tipo,
    }
    dados.update(extras)
    return Evento.objects.create(**dados)


class TestRepositorioTipoEventoConfiguracao(SimpleTestCase):
    """Valida a configuração do repositório."""

    def test_herda_repositorio_base_com_modelo_configurado(self) -> None:
        """Reutiliza as operações comuns com o model correto."""
        repositorio = RepositorioTipoEvento()

        self.assertIsInstance(repositorio, RepositorioBase)
        self.assertIs(repositorio.modelo, EventoTipo)


class RepositorioTestCase(TestCase):
    """Base com o repositório e um criador de tipos."""

    def setUp(self) -> None:
        """Instancia o repositório."""
        self.repositorio = RepositorioTipoEvento()
        self.usuario = UsuarioAuditoria(nome="Maria", rf="1234567")

    @staticmethod
    def criar_tipo(**extras: object) -> EventoTipo:
        """Cria um tipo de evento persistido."""
        return EventoTipo.objects.create(**_dados_tipo(**extras))


class TestListarComFiltros(RepositorioTestCase):
    """Valida a listagem paginada e filtrada."""

    def test_rejeita_parametros_negativos(self) -> None:
        """Lança ValueError para página ou tamanho negativos."""
        for pagina, tamanho in ((-1, 10), (0, -1)):
            with (
                self.subTest(pagina=pagina, tamanho=tamanho),
                self.assertRaises(ValueError),
            ):
                self.repositorio.listar_com_filtros(pagina, tamanho, {})

    def test_lista_vazia(self) -> None:
        """Devolve página vazia sem registros."""
        resposta = self.repositorio.listar_com_filtros(0, 10, {})

        self.assertEqual(
            resposta,
            {
                "itens": [],
                "tamanho_pagina": 10,
                "total_itens": 0,
                "pagina_atual": 0,
            },
        )

    def test_expoe_apenas_campos_publicos_com_possui_eventos(self) -> None:
        """Não vaza campos internos como excluido e codigo."""
        tipo = self.criar_tipo()
        _criar_evento(tipo)

        item = self.repositorio.listar_com_filtros(0, 10, {})["itens"][0]

        self.assertEqual(set(item), set(CAMPOS_PUBLICOS_TIPO_EVENTO))
        self.assertTrue(item["possui_eventos"])

    def test_ignora_excluidos(self) -> None:
        """Não lista tipos excluídos logicamente."""
        self.criar_tipo(descricao="Ativo")
        self.criar_tipo(descricao="Excluído", excluido=True)

        resposta = self.repositorio.listar_com_filtros(0, 10, {})

        self.assertEqual(resposta["total_itens"], 1)
        self.assertEqual(resposta["itens"][0]["descricao"], "Ativo")

    def test_pagina_ordenando_por_id(self) -> None:
        """Respeita a ordem de criação e o deslocamento da página."""
        for indice in range(5):
            self.criar_tipo(descricao=f"Tipo {indice}")

        pagina_0 = self.repositorio.listar_com_filtros(0, 2, {})
        pagina_2 = self.repositorio.listar_com_filtros(2, 2, {})

        self.assertEqual(pagina_0["total_itens"], 5)
        self.assertEqual(
            [i["descricao"] for i in pagina_0["itens"]], ["Tipo 4", "Tipo 3"]
        )
        self.assertEqual(
            [i["descricao"] for i in pagina_2["itens"]], ["Tipo 0"]
        )
        self.assertEqual(pagina_2["pagina_atual"], 2)

    def test_filtra_por_descricao_parcial(self) -> None:
        """Aplica icontains na descrição."""
        self.criar_tipo(descricao="Reunião Pedagógica")
        self.criar_tipo(descricao="Feriado")

        resposta = self.repositorio.listar_com_filtros(
            0, 10, {"descricao__icontains": "REUNI"}
        )

        self.assertEqual(
            [i["descricao"] for i in resposta["itens"]], ["Reunião Pedagógica"]
        )

    def test_filtra_por_letivo_e_local(self) -> None:
        """Combina os filtros de letivo e local de ocorrência."""
        self.criar_tipo(descricao="A", letivo=1, local_ocorrencia=1)
        self.criar_tipo(descricao="B", letivo=2, local_ocorrencia=1)
        self.criar_tipo(descricao="C", letivo=1, local_ocorrencia=2)

        resposta = self.repositorio.listar_com_filtros(
            0, 10, {"letivo": 1, "local_ocorrencia": 2}
        )

        self.assertEqual([i["descricao"] for i in resposta["itens"]], ["C"])

    def test_possui_eventos_falso_sem_evento(self) -> None:
        """Marca possui_eventos como falso quando não há eventos."""
        self.criar_tipo()

        item = self.repositorio.listar_com_filtros(0, 10, {})["itens"][0]

        self.assertFalse(item["possui_eventos"])


class TestObterPorUuid(RepositorioTestCase):
    """Valida a consulta por UUID público."""

    def test_obtem_por_uuid(self) -> None:
        """Devolve os campos públicos do tipo."""
        tipo = self.criar_tipo(descricao="Reunião")

        item = self.repositorio.obter_por_uuid(tipo.codigo_uuid)

        self.assertEqual(item["descricao"], "Reunião")
        self.assertEqual(item["codigo_uuid"], tipo.codigo_uuid)
        self.assertEqual(set(item), set(CAMPOS_PUBLICOS_TIPO_EVENTO))

    def test_aceita_uuid_como_texto(self) -> None:
        """Aceita o UUID em formato string."""
        tipo = self.criar_tipo()

        item = self.repositorio.obter_por_uuid(str(tipo.codigo_uuid))

        self.assertEqual(item["codigo_uuid"], tipo.codigo_uuid)

    def test_inexistente(self) -> None:
        """Lança ObjectDoesNotExist para UUID desconhecido."""
        with self.assertRaises(ObjectDoesNotExist):
            self.repositorio.obter_por_uuid(uuid4())

    def test_excluido(self) -> None:
        """Trata o registro excluído como inexistente."""
        tipo = self.criar_tipo(excluido=True)

        with self.assertRaises(ObjectDoesNotExist):
            self.repositorio.obter_por_uuid(tipo.codigo_uuid)


class TestInserir(RepositorioTestCase):
    """Valida a inserção com retorno enriquecido."""

    def test_insere_com_auditoria_do_usuario(self) -> None:
        """Grava os dados e a autoria da criação."""
        item = self.repositorio.inserir(
            _dados_tipo(descricao="Novo"), self.usuario
        )

        self.assertEqual(item["descricao"], "Novo")
        self.assertEqual(item["criado_por"], "Maria")
        self.assertEqual(item["criado_rf"], "1234567")
        self.assertFalse(item["possui_eventos"])
        self.assertTrue(EventoTipo.objects.filter(descricao="Novo").exists())

    def test_usa_sistema_como_usuario_padrao(self) -> None:
        """Atribui a autoria ao sistema quando não há usuário."""
        item = self.repositorio.inserir(_dados_tipo())

        self.assertEqual(item["criado_por"], SISTEMA.nome)
        self.assertEqual(item["criado_rf"], SISTEMA.rf)


class TestAtualizarPorUuid(RepositorioTestCase):
    """Valida a atualização por UUID."""

    def test_atualiza_campos_e_auditoria(self) -> None:
        """Altera os campos informados e registra o autor."""
        tipo = self.criar_tipo(descricao="Antigo")

        item = self.repositorio.atualizar_por_uuid(
            tipo.codigo_uuid,
            {"descricao": "Novo", "ativo": False},
            self.usuario,
        )

        self.assertEqual(item["descricao"], "Novo")
        self.assertFalse(item["ativo"])
        self.assertEqual(item["alterado_por"], "Maria")
        self.assertEqual(item["alterado_rf"], "1234567")
        self.assertIsNotNone(item["alterado_em"])

    def test_inexistente(self) -> None:
        """Lança ObjectDoesNotExist para UUID desconhecido."""
        with self.assertRaises(ObjectDoesNotExist):
            self.repositorio.atualizar_por_uuid(uuid4(), {"ativo": False})

    def test_nao_altera_excluido(self) -> None:
        """Não localiza registros excluídos logicamente."""
        tipo = self.criar_tipo(excluido=True)

        with self.assertRaises(ObjectDoesNotExist):
            self.repositorio.atualizar_por_uuid(
                tipo.codigo_uuid, {"ativo": False}
            )


class TestExcluirPorUuids(RepositorioTestCase):
    """Valida a exclusão lógica em lote."""

    def test_exclui_logicamente_e_conta(self) -> None:
        """Marca como excluídos apenas os UUIDs informados."""
        a = self.criar_tipo(descricao="A")
        b = self.criar_tipo(descricao="B")
        c = self.criar_tipo(descricao="C")

        quantidade = self.repositorio.excluir_por_uuids(
            [a.codigo_uuid, b.codigo_uuid], self.usuario
        )

        self.assertEqual(quantidade, 2)
        a.refresh_from_db()
        c.refresh_from_db()
        self.assertTrue(a.excluido)
        self.assertEqual(a.alterado_por, "Maria")
        self.assertEqual(a.alterado_rf, "1234567")
        self.assertIsNotNone(a.alterado_em)
        self.assertFalse(c.excluido)

    def test_ignora_ja_excluidos_e_desconhecidos(self) -> None:
        """Não conta registros já excluídos nem UUIDs inexistentes."""
        excluido = self.criar_tipo(excluido=True)

        quantidade = self.repositorio.excluir_por_uuids(
            [excluido.codigo_uuid, uuid4()]
        )

        self.assertEqual(quantidade, 0)


class TestExisteComDescricao(RepositorioTestCase):
    """Valida a verificação de descrição duplicada."""

    def test_encontra_ignorando_caixa_e_espacos(self) -> None:
        """Compara descrições em minúsculas e sem espaços nas pontas."""
        self.criar_tipo(descricao="  Reunião Pedagógica ")

        self.assertTrue(
            self.repositorio.existe_com_descricao("reunião pedagógica")
        )

    def test_nao_encontra_descricao_diferente(self) -> None:
        """Devolve falso para descrição inexistente."""
        self.criar_tipo(descricao="Feriado")

        self.assertFalse(self.repositorio.existe_com_descricao("Recesso"))

    def test_desconsidera_o_proprio_registro(self) -> None:
        """Ignora o registro em edição na comparação."""
        tipo = self.criar_tipo(descricao="Feriado")

        self.assertFalse(
            self.repositorio.existe_com_descricao("Feriado", tipo.codigo_uuid)
        )

    def test_detecta_duplicidade_em_outro_registro(self) -> None:
        """Detecta duplicidade em outro registro."""
        self.criar_tipo(descricao="Feriado")
        outro = self.criar_tipo(descricao="Recesso")

        self.assertTrue(
            self.repositorio.existe_com_descricao("Feriado", outro.codigo_uuid)
        )

    def test_ignora_excluidos(self) -> None:
        """Permite reutilizar descrição de registro excluído."""
        self.criar_tipo(descricao="Feriado", excluido=True)

        self.assertFalse(self.repositorio.existe_com_descricao("Feriado"))


class TestPossuiEventos(RepositorioTestCase):
    """Valida a verificação de eventos vinculados."""

    def test_verdadeiro_com_evento(self) -> None:
        """Detecta evento vinculado ao tipo."""
        tipo = self.criar_tipo()
        _criar_evento(tipo)

        self.assertTrue(self.repositorio.possui_eventos([tipo.codigo_uuid]))

    def test_considera_evento_excluido_logicamente(self) -> None:
        """Conta eventos excluídos logicamente."""
        tipo = self.criar_tipo()
        _criar_evento(tipo, excluido=True)

        self.assertTrue(self.repositorio.possui_eventos([tipo.codigo_uuid]))

    def test_falso_sem_evento(self) -> None:
        """Devolve falso quando não há eventos."""
        tipo = self.criar_tipo()

        self.assertFalse(self.repositorio.possui_eventos([tipo.codigo_uuid]))

    def test_qualquer_tipo_da_lista_basta(self) -> None:
        """Retorna verdadeiro se ao menos um tipo tem evento."""
        com_evento = self.criar_tipo(descricao="Com")
        sem_evento = self.criar_tipo(descricao="Sem")
        _criar_evento(com_evento)

        self.assertTrue(
            self.repositorio.possui_eventos(
                [sem_evento.codigo_uuid, com_evento.codigo_uuid]
            )
        )


PENDENTE = StatusEvento.AGUARDANDO_APROVACAO
RF_CRIADOR = "0000123"


class ListarDoPeriodoTest(RepositorioEventoBase):
    """Valida a consulta de eventos de um mês ou de um dia."""

    def _filtro(self, **campos: Any) -> FiltroEventosDoPeriodo:
        """Monta o filtro com os eventos da SME."""
        valores: dict[str, Any] = {
            "tipo_calendario_id": self.calendario.id,
            "inicio": date(2026, 2, 1),
            "fim": date(2026, 2, 28),
        }
        valores.update(campos)
        return FiltroEventosDoPeriodo(**valores)

    def _nomes_do_periodo(self, **campos: Any) -> set[str]:
        """Devolve só os nomes dos eventos encontrados."""
        eventos = self.repositorio.listar_do_periodo(self._filtro(**campos))
        return {evento["nome"] for evento in eventos}

    def test_traz_eventos_que_cruzam_o_periodo(self) -> None:
        """Entra o evento com algum dia no período; sem fim, vale o início."""
        self._evento("Atravessa", "2026-01-28", "2026-02-03")
        self._evento("Dentro", "2026-02-10")
        self._evento("Sem fim", "2026-02-20", data_fim=None)
        self._evento("Antes", "2026-01-10", "2026-01-31")
        self._evento("Sem fim antes", "2026-01-31", data_fim=None)
        self._evento("Depois", "2026-03-01")

        self.assertEqual(
            self._nomes_do_periodo(), {"Atravessa", "Dentro", "Sem fim"}
        )

    def test_devolve_os_dados_do_evento(self) -> None:
        """Datas, códigos, textos e o tipo do evento."""
        evento = self._evento(
            "Reunião",
            "2026-02-10",
            dre_id=DRE_A,
            ue_id=UE_A,
            descricao="Pauta",
        )

        eventos = self.repositorio.listar_do_periodo(
            self._filtro(dre_codigo=DRE_A, ue_codigo=UE_A)
        )

        self.assertEqual(
            eventos,
            [
                {
                    "codigo_uuid": evento.codigo_uuid,
                    "nome": "Reunião",
                    "descricao": "Pauta",
                    "data_inicio": date(2026, 2, 10),
                    "data_fim": date(2026, 2, 10),
                    "dre_id": DRE_A,
                    "ue_id": UE_A,
                    "tipo_evento": "Tipo A",
                }
            ],
        )

    def test_nivel_dos_eventos_pelos_codigos_informados(self) -> None:
        """Sem DRE, só SME; com DRE, também a DRE; com UE, também a UE."""
        self._evento("SME", "2026-02-10")
        self._evento("DRE A", "2026-02-10", dre_id=DRE_A)
        self._evento("UE A", "2026-02-10", dre_id=DRE_A, ue_id=UE_A)
        self._evento("UE B", "2026-02-10", dre_id=DRE_A, ue_id=UE_B)
        self._evento("DRE B", "2026-02-10", dre_id=DRE_B)
        casos: tuple[tuple[dict[str, Any], set[str]], ...] = (
            ({}, {"SME"}),
            ({"dre_codigo": DRE_A}, {"SME", "DRE A"}),
            (
                {"dre_codigo": DRE_A, "ue_codigo": UE_A},
                {"SME", "DRE A", "UE A"},
            ),
            (
                {"dre_codigo": DRE_A, "ue_codigo": UE_A, "evento_sme": False},
                {"DRE A", "UE A"},
            ),
        )
        for campos, esperados in casos:
            with self.subTest(**campos):
                self.assertEqual(self._nomes_do_periodo(**campos), esperados)

    def test_so_eventos_aprovados_e_de_tipo_ativo(self) -> None:
        """Ficam de fora pendentes, recusados, excluídos e tipos inativos."""
        self._evento("Aprovado", "2026-02-10")
        self._evento("Pendente", "2026-02-10", status=PENDENTE)
        self._evento("Recusado", "2026-02-10", status=StatusEvento.RECUSADO)
        self._evento("Excluído", "2026-02-10", excluido=True)
        self._evento(
            "Outro calendário",
            "2026-02-10",
            tipo_calendario=self.outro_calendario,
        )
        self._evento(
            "Tipo inativo",
            "2026-02-10",
            tipo_evento=_tipo("Inativo", ativo=False),
        )
        self._evento(
            "Tipo excluído",
            "2026-02-10",
            tipo_evento=_tipo("Excluído", excluido=True),
        )

        self.assertEqual(self._nomes_do_periodo(), {"Aprovado"})

    def test_inclui_pendentes_quando_o_perfil_ve(self) -> None:
        """Com o critério ligado, entram também os que aguardam aprovação."""
        self._evento("Aprovado", "2026-02-10")
        self._evento("Pendente", "2026-02-10", status=PENDENTE)
        self._evento("Recusado", "2026-02-10", status=StatusEvento.RECUSADO)

        self.assertEqual(
            self._nomes_do_periodo(inclui_pendentes=True),
            {"Aprovado", "Pendente"},
        )

    def test_pendentes_do_criador_pelos_codigos_informados(self) -> None:
        """Sem DRE, todos do criador; com DRE, os dela; com UE, os da UE."""
        do_criador: dict[str, Any] = {
            "status": PENDENTE,
            "criado_rf": RF_CRIADOR,
        }
        self._evento("SME", "2026-02-10", **do_criador)
        self._evento("DRE A", "2026-02-10", dre_id=DRE_A, **do_criador)
        self._evento(
            "UE A", "2026-02-10", dre_id=DRE_A, ue_id=UE_A, **do_criador
        )
        self._evento(
            "UE B", "2026-02-10", dre_id=DRE_A, ue_id=UE_B, **do_criador
        )
        self._evento(
            "Outro criador",
            "2026-02-10",
            dre_id=DRE_A,
            status=PENDENTE,
            criado_rf="0000999",
        )
        casos: tuple[tuple[dict[str, Any], set[str]], ...] = (
            ({}, {"SME", "DRE A", "UE A", "UE B"}),
            ({"evento_sme": False}, {"DRE A", "UE A", "UE B"}),
            ({"dre_codigo": DRE_A}, {"DRE A", "UE A", "UE B"}),
            ({"dre_codigo": DRE_A, "ue_codigo": UE_A}, {"UE A"}),
        )
        for campos, esperados in casos:
            with self.subTest(**campos):
                self.assertEqual(
                    self._nomes_do_periodo(criador_rf=RF_CRIADOR, **campos),
                    esperados,
                )

    def test_pendente_do_criador_aparece_uma_vez(self) -> None:
        """O evento que atende o perfil e o criador não se repete."""
        self._evento(
            "Pendente", "2026-02-10", status=PENDENTE, criado_rf=RF_CRIADOR
        )

        eventos = self.repositorio.listar_do_periodo(
            self._filtro(inclui_pendentes=True, criador_rf=RF_CRIADOR)
        )

        self.assertEqual(len(eventos), 1)

    def test_esconde_tipo_com_local_dre(self) -> None:
        """Sai o tipo de local DRE, inclusive dos pendentes do criador."""
        local_dre = _tipo("Local DRE", local_ocorrencia=LocalOcorrencia.DRE)
        self._evento("Local DRE", "2026-02-10", tipo_evento=local_dre)
        self._evento(
            "Local DRE do criador",
            "2026-02-10",
            tipo_evento=local_dre,
            status=PENDENTE,
            criado_rf=RF_CRIADOR,
        )
        self._evento("Outro local", "2026-02-10")

        self.assertEqual(
            self._nomes_do_periodo(
                esconde_local_dre=True, criador_rf=RF_CRIADOR
            ),
            {"Outro local"},
        )

    def test_itinerancia_paai_pelo_perfil(self) -> None:
        """O PAAI só vê a Itinerância; a regra não vale para o criador."""
        itinerancia = _tipo(
            "Itinerância", codigo=CodigoTipoEvento.ITINERANCIA_PAAI
        )
        self._evento("Itinerância", "2026-02-10", tipo_evento=itinerancia)
        self._evento("Outro tipo", "2026-02-10")
        self._evento(
            "Itinerância do criador",
            "2026-02-10",
            tipo_evento=itinerancia,
            status=PENDENTE,
            criado_rf=RF_CRIADOR,
        )
        casos: tuple[tuple[dict[str, Any], set[str]], ...] = (
            ({"so_itinerancia_paai": True}, {"Itinerância"}),
            ({"esconde_itinerancia_paai": True}, {"Outro tipo"}),
            (
                {"esconde_itinerancia_paai": True, "criador_rf": RF_CRIADOR},
                {"Outro tipo", "Itinerância do criador"},
            ),
        )
        for campos, esperados in casos:
            with self.subTest(**campos):
                self.assertEqual(self._nomes_do_periodo(**campos), esperados)
