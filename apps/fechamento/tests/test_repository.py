"""Testes do repository do app fechamento."""

from datetime import date, datetime
from typing import Any
from unittest.mock import patch
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from django.core.exceptions import ObjectDoesNotExist
from django.db import connection
from django.db.models import QuerySet
from django.test import SimpleTestCase, TestCase

from apps.calendario.models import Modalidade, TipoCalendario
from apps.core.constants import ModalidadeTipoCalendario, Periodo
from apps.fechamento.constants import StatusReabertura
from apps.fechamento.models import (
    FechamentoReabertura,
    FechamentoReaberturaBimestre,
)
from apps.fechamento.repository import (
    RepositorioReabertura,
    data_local,
    momento_local,
)

FUSO = ZoneInfo("America/Sao_Paulo")
DRE_A = "100000"
DRE_B = "100001"
UE_A = "900001"
UE_B = "900002"


def _local(ano: int, mes: int, dia: int, hora: int = 0) -> datetime:
    """Monta um horário no fuso padrão."""
    return datetime(ano, mes, dia, hora, tzinfo=FUSO)


class ConversaoDeDatasTest(SimpleTestCase):
    """Confere a leitura das colunas sem fuso."""

    def test_valor_sem_fuso_e_horario_local(self) -> None:
        """O horário gravado sem fuso é o horário local."""
        gravado = datetime(2026, 9, 14, 23, 59)

        self.assertEqual(
            momento_local(gravado),
            datetime(2026, 9, 14, 23, 59, tzinfo=FUSO),
        )
        self.assertEqual(data_local(gravado), date(2026, 9, 14))

    def test_valor_com_fuso_vai_para_o_fuso_padrao(self) -> None:
        """Um valor em UTC é convertido para o horário local."""
        utc = datetime(2026, 7, 4, 3, tzinfo=ZoneInfo("UTC"))

        self.assertEqual(data_local(utc), date(2026, 7, 4))

    def test_nulo_continua_nulo(self) -> None:
        """Datas ausentes não viram data."""
        self.assertIsNone(momento_local(None))
        self.assertIsNone(data_local(None))


class RepositorioReaberturaBase(TestCase):
    """Prepara as tabelas que o projeto não gerencia e um calendário."""

    @classmethod
    def setUpClass(cls) -> None:
        """Cria as tabelas de reabertura."""
        with connection.schema_editor() as editor:
            editor.create_model(FechamentoReabertura)
            editor.create_model(FechamentoReaberturaBimestre)
        super().setUpClass()

    @classmethod
    def tearDownClass(cls) -> None:
        """Remove as tabelas criadas para os testes."""
        super().tearDownClass()
        with connection.schema_editor() as editor:
            editor.delete_model(FechamentoReaberturaBimestre)
            editor.delete_model(FechamentoReabertura)

    def setUp(self) -> None:
        """Cria os calendários fictícios."""
        self.eja = Modalidade.objects.create(
            id=ModalidadeTipoCalendario.EJA,
            descricao="EJA",
            codigo_uuid=uuid4(),
        )
        self.calendario = TipoCalendario.objects.create(
            ano_letivo=2026,
            nome="Calendário de teste",
            modalidade=self.eja,
            periodo=Periodo.SEMESTRAL,
        )
        self.outro_calendario = TipoCalendario.objects.create(
            ano_letivo=2026,
            nome="Outro calendário",
            periodo=Periodo.ANUAL,
        )
        self.repositorio = RepositorioReabertura()

    def _reabertura(
        self,
        inicio: datetime | None = None,
        fim: datetime | None = None,
        bimestres: tuple[int, ...] = (1,),
        **campos: Any,
    ) -> FechamentoReabertura:
        """Cria uma reabertura com os bimestres informados."""
        valores: dict[str, Any] = {
            "descricao": "Reabertura de teste",
            "inicio": inicio or _local(2026, 7, 4),
            "fim": fim or _local(2026, 9, 14),
            "tipo_calendario": self.calendario,
            "status": StatusReabertura.APROVADA,
            "excluido": False,
            "codigo_uuid": uuid4(),
        }
        valores.update(campos)
        reabertura = FechamentoReabertura.objects.create(**valores)
        for numero in bimestres:
            FechamentoReaberturaBimestre.objects.create(
                reabertura=reabertura, bimestre=numero, codigo_uuid=uuid4()
            )
        return reabertura

    def _listar(
        self,
        dre: str | None = None,
        ue: str | None = None,
        pagina: int = 0,
        tamanho: int = 10,
        calendario: TipoCalendario | None = None,
    ) -> dict[str, Any]:
        """Lista as reaberturas de um escopo do calendário de teste."""
        tipo = calendario or self.calendario
        return dict(
            self.repositorio.listar_por_escopo(
                tipo.id, dre, ue, pagina, tamanho
            )
        )

    @staticmethod
    def _codigos(resposta: dict[str, Any]) -> list[UUID]:
        """Extrai os códigos dos itens listados."""
        return [item["codigo_uuid"] for item in resposta["itens"]]


class EscopoTest(RepositorioReaberturaBase):
    """Confere o filtro por escopo exato."""

    def setUp(self) -> None:
        """Cria uma reabertura em cada escopo."""
        super().setUp()
        self.rede = self._reabertura()
        self.da_dre = self._reabertura(dre_id=DRE_A)
        self.da_ue = self._reabertura(dre_id=DRE_A, ue_id=UE_A)
        self._reabertura(dre_id=DRE_B)
        self._reabertura(dre_id=DRE_A, ue_id=UE_B)

    def test_sem_dre_lista_so_as_da_rede(self) -> None:
        """As de DRE e de UE não aparecem no filtro da rede."""
        self.assertEqual(
            self._codigos(self._listar()), [self.rede.codigo_uuid]
        )

    def test_com_dre_lista_so_as_da_dre(self) -> None:
        """As da rede, de outra DRE e das UEs não aparecem."""
        self.assertEqual(
            self._codigos(self._listar(DRE_A)), [self.da_dre.codigo_uuid]
        )

    def test_com_dre_e_ue_lista_so_as_da_ue(self) -> None:
        """As da rede, da DRE e de outra UE não aparecem."""
        self.assertEqual(
            self._codigos(self._listar(DRE_A, UE_A)),
            [self.da_ue.codigo_uuid],
        )

    def test_dre_inexistente_nao_lista_nada(self) -> None:
        """Um código de DRE sem cadastro devolve a página vazia."""
        resposta = self._listar("199999")

        self.assertEqual(resposta["itens"], [])
        self.assertEqual(resposta["total_itens"], 0)

    def test_outro_calendario_nao_aparece(self) -> None:
        """Só entram as reaberturas do calendário informado."""
        self.assertEqual(
            self._listar(calendario=self.outro_calendario)["itens"], []
        )


class SituacaoTest(RepositorioReaberturaBase):
    """Confere quais registros contam como ativos."""

    def test_ignora_excluidas_e_recusadas(self) -> None:
        """Excluídas e recusadas ficam de fora; status nulo continua."""
        ativa = self._reabertura(inicio=_local(2026, 7, 1))
        aguardando = self._reabertura(
            inicio=_local(2026, 7, 3),
            status=StatusReabertura.AGUARDANDO_APROVACAO,
        )
        sem_status = self._reabertura(inicio=_local(2026, 7, 4), status=None)
        self._reabertura(excluido=True)
        self._reabertura(status=StatusReabertura.RECUSADA)

        self.assertEqual(
            self._codigos(self._listar()),
            [
                ativa.codigo_uuid,
                aguardando.codigo_uuid,
                sem_status.codigo_uuid,
            ],
        )


class OrdenacaoEPaginacaoTest(RepositorioReaberturaBase):
    """Confere a ordem e o recorte da página."""

    def test_ordena_por_inicio_fim_e_cadastro(self) -> None:
        """Empates de início e fim seguem a ordem de cadastro."""
        terceira = self._reabertura(
            inicio=_local(2026, 8, 1), fim=_local(2026, 8, 20)
        )
        segunda = self._reabertura(
            inicio=_local(2026, 8, 1), fim=_local(2026, 8, 10)
        )
        primeira = self._reabertura(
            inicio=_local(2026, 7, 1), fim=_local(2026, 8, 30)
        )
        quarta = self._reabertura(
            inicio=_local(2026, 8, 1), fim=_local(2026, 8, 20)
        )

        self.assertEqual(
            self._codigos(self._listar()),
            [
                primeira.codigo_uuid,
                segunda.codigo_uuid,
                terceira.codigo_uuid,
                quarta.codigo_uuid,
            ],
        )

    def test_recorta_a_pagina_e_conta_o_total(self) -> None:
        """A página começa em zero e o total conta todas as linhas."""
        criadas = [
            self._reabertura(inicio=_local(2026, 7, dia)) for dia in (1, 2, 3)
        ]

        resposta = self._listar(pagina=1, tamanho=2)

        self.assertEqual(self._codigos(resposta), [criadas[2].codigo_uuid])
        self.assertEqual(resposta["total_itens"], 3)
        self.assertEqual(resposta["tamanho_pagina"], 2)
        self.assertEqual(resposta["pagina_atual"], 1)


class ItemTest(RepositorioReaberturaBase):
    """Confere os campos de cada item."""

    def test_item_com_datas_locais_e_bimestres_sem_repeticao(self) -> None:
        """Bimestres repetidos aparecem uma vez, em ordem crescente."""
        reabertura = self._reabertura(
            inicio=_local(2026, 7, 4),
            fim=_local(2026, 9, 14, hora=23),
            bimestres=(3, 1, 3),
        )

        item = self._listar()["itens"][0]

        self.assertEqual(
            item,
            {
                "codigo_uuid": reabertura.codigo_uuid,
                "descricao": "Reabertura de teste",
                "data_inicio": date(2026, 7, 4),
                "data_fim": date(2026, 9, 14),
                "bimestres": [1, 3],
            },
        )

    def test_bimestre_excluido_nao_aparece(self) -> None:
        """Bimestre excluído fica fora da lista e do detalhe."""
        reabertura = self._reabertura(bimestres=(1, 2))
        FechamentoReaberturaBimestre.objects.filter(
            reabertura=reabertura, bimestre=1
        ).update(excluido=True)

        self.assertEqual(self._listar()["itens"][0]["bimestres"], [2])
        self.assertEqual(
            self.repositorio.obter_por_uuid(reabertura.codigo_uuid)[
                "bimestres"
            ],
            [2],
        )

    def test_reabertura_sem_bimestres_lista_vazia(self) -> None:
        """Sem bimestres gravados, a lista vem vazia."""
        self._reabertura(bimestres=())

        self.assertEqual(self._listar()["itens"][0]["bimestres"], [])


class ObterTest(RepositorioReaberturaBase):
    """Confere a consulta por código UUID."""

    def test_obtem_detalhe_com_calendario_dre_e_ue(self) -> None:
        """O detalhe traz os códigos e a auditoria."""
        reabertura = self._reabertura(
            dre_id=DRE_A,
            ue_id=UE_A,
            bimestres=(2,),
            criado_em=_local(2026, 6, 1, hora=10),
            criado_por="Pessoa de Teste",
            criado_rf="000123",
        )

        detalhe = self.repositorio.obter_por_uuid(reabertura.codigo_uuid)

        self.assertEqual(detalhe["codigo_uuid"], reabertura.codigo_uuid)
        self.assertEqual(
            detalhe["tipo_calendario_uuid"], self.calendario.codigo_uuid
        )
        self.assertEqual(detalhe["ano_letivo"], 2026)
        self.assertEqual(
            detalhe["modalidade_id"], ModalidadeTipoCalendario.EJA
        )
        self.assertEqual(detalhe["periodo"], Periodo.SEMESTRAL)
        self.assertEqual(detalhe["dre_codigo"], DRE_A)
        self.assertEqual(detalhe["ue_codigo"], UE_A)
        self.assertEqual(detalhe["bimestres"], [2])
        self.assertEqual(detalhe["criado_em"], _local(2026, 6, 1, hora=10))
        self.assertEqual(detalhe["criado_por"], "Pessoa de Teste")
        self.assertEqual(detalhe["criado_rf"], "000123")
        self.assertIsNone(detalhe["alterado_em"])

    def test_da_rede_sem_dre_e_sem_ue(self) -> None:
        """Na reabertura da rede, DRE e UE vêm nulas."""
        reabertura = self._reabertura()

        detalhe = self.repositorio.obter_por_uuid(reabertura.codigo_uuid)

        self.assertIsNone(detalhe["dre_codigo"])
        self.assertIsNone(detalhe["ue_codigo"])

    def test_excluida_recusada_ou_inexistente_nao_e_encontrada(self) -> None:
        """Só reaberturas ativas são encontradas."""
        excluida = self._reabertura(excluido=True)
        recusada = self._reabertura(status=StatusReabertura.RECUSADA)

        for codigo in (excluida.codigo_uuid, recusada.codigo_uuid, uuid4()):
            with (
                self.subTest(codigo=codigo),
                self.assertRaises(ObjectDoesNotExist),
            ):
                self.repositorio.obter_por_uuid(codigo)


class ObterCalendarioTest(RepositorioReaberturaBase):
    """Confere a busca do calendário."""

    def test_obtem_id_ano_modalidade_e_periodo(self) -> None:
        """Devolve o que a reabertura usa do calendário."""
        self.assertEqual(
            self.repositorio.obter_calendario(self.calendario.codigo_uuid),
            {
                "id": self.calendario.id,
                "ano_letivo": 2026,
                "modalidade_id": ModalidadeTipoCalendario.EJA,
                "periodo": Periodo.SEMESTRAL,
            },
        )

    def test_excluido_ou_inexistente_nao_e_encontrado(self) -> None:
        """Calendários excluídos não servem para listar reaberturas."""
        self.outro_calendario.excluido = True
        self.outro_calendario.save()

        for codigo in (self.outro_calendario.codigo_uuid, uuid4()):
            with (
                self.subTest(codigo=codigo),
                self.assertRaises(ObjectDoesNotExist),
            ):
                self.repositorio.obter_calendario(codigo)


class ReaberturaParaAlteracaoTest(RepositorioReaberturaBase):
    """Confere a leitura do escopo gravado e a trava da alteração."""

    def test_obtem_o_calendario_e_o_escopo_gravados(self) -> None:
        """Devolve o que a alteração confere antes de gravar."""
        reabertura = self._reabertura(dre_id=DRE_A, ue_id=UE_A)

        self.assertEqual(
            self.repositorio.obter_para_alteracao(reabertura.codigo_uuid),
            {
                "id": reabertura.id,
                "tipo_calendario__codigo_uuid": self.calendario.codigo_uuid,
                "dre_id": DRE_A,
                "ue_id": UE_A,
            },
        )

    def test_trava_so_quando_pedido(self) -> None:
        """A conferência antes da gravação lê sem travar."""
        reabertura = self._reabertura()
        original = QuerySet.select_for_update
        with patch.object(
            QuerySet,
            "select_for_update",
            autospec=True,
            side_effect=original,
        ) as trava:
            self.repositorio.obter_para_alteracao(
                reabertura.codigo_uuid, bloquear=True
            )
            self.repositorio.obter_para_alteracao(reabertura.codigo_uuid)

        trava.assert_called_once()


class ListarAtivasTest(RepositorioReaberturaBase):
    """Confere as reaberturas conferidas na exclusão em lote."""

    def test_lista_o_escopo_na_ordem_do_cadastro(self) -> None:
        """A ordem não depende de como o banco devolve as linhas."""
        da_ue = self._reabertura(dre_id=DRE_A, ue_id=UE_A)
        da_dre = self._reabertura(dre_id=DRE_B)
        calendario = {"ano_letivo": 2026, "modalidade_id": self.eja.id}

        ativas = self.repositorio.listar_ativas(
            [da_dre.codigo_uuid, da_ue.codigo_uuid]
        )

        self.assertEqual(
            ativas,
            [
                {
                    "id": da_ue.id,
                    **calendario,
                    "dre_codigo": DRE_A,
                    "ue_codigo": UE_A,
                },
                {
                    "id": da_dre.id,
                    **calendario,
                    "dre_codigo": DRE_B,
                    "ue_codigo": None,
                },
            ],
        )
