"""Testes da gravação de reaberturas no serviço e no repositório."""

from datetime import date, datetime
from typing import Any
from unittest.mock import MagicMock
from uuid import uuid4

from django.db import connection
from django.test import TestCase, override_settings

from apps.abrangencia.conferencia import ConferenciaAbrangencia
from apps.abrangencia.constants import TipoNivelAcesso
from apps.abrangencia.dominio.abrangencia_vigente import AbrangenciaVigente
from apps.abrangencia.services import ServicoAbrangencia
from apps.calendario.models import (
    PeriodoEscolar,
    PeriodoFechamento,
    PeriodoFechamentoBimestre,
    TipoCalendario,
)
from apps.core.auditoria import UsuarioAuditoria
from apps.core.constants import Aplicacao, StatusEvento
from apps.core.excecoes import ErroDominio
from apps.core.models import AcaoOutbox, Outbox
from apps.eventos.models import Evento, EventoFechamento
from apps.fechamento.constants import APLICACAO_SGP, StatusReabertura
from apps.fechamento.models import (
    FechamentoReabertura,
    FechamentoReaberturaBimestre,
)
from apps.fechamento.repository import HorarioLocal
from apps.fechamento.services import ServicoReabertura
from apps.fechamento.tests.base_periodos import PeriodoFechamentoApiBase
from apps.fechamento.tests.test_repository import (
    DRE_A,
    DRE_B,
    FUSO,
    UE_A,
    UE_B,
    RepositorioReaberturaBase,
    _local,
)
from apps.institucional.services import ServicoInstitucional

USUARIO = UsuarioAuditoria(nome="Pessoa de Teste", rf="000123")
OUTRO_USUARIO = UsuarioAuditoria(nome="Outra Pessoa", rf="000456")


class EscritaBase(RepositorioReaberturaBase):
    """Prepara o serviço sobre o repositório de teste."""

    def setUp(self) -> None:
        """Cria o serviço."""
        super().setUp()
        self.servico_institucional = MagicMock(spec=ServicoInstitucional)
        self.servico_institucional.obter_dre.side_effect = self._obter_dre
        self.servico_institucional.obter_ue.side_effect = self._obter_ue
        self.abrangencia = MagicMock(spec=ConferenciaAbrangencia)
        self.servico = ServicoReabertura(
            self.repositorio,
            self.servico_institucional,
            abrangencia=self.abrangencia,
        )

    @staticmethod
    def _obter_dre(codigo: str) -> dict[str, str] | None:
        """Devolve uma DRE fictícia para códigos conhecidos."""
        if codigo not in (DRE_A, DRE_B):
            return None
        return {"codigo": codigo, "nome": f"DRE {codigo}", "sigla": codigo}

    @staticmethod
    def _obter_ue(codigo: str) -> dict[str, str] | None:
        """Devolve uma UE fictícia vinculada à DRE A."""
        if codigo not in (UE_A, UE_B):
            return None
        return {
            "codigo": codigo,
            "nome": f"UE {codigo}",
            "dre_codigo": DRE_A,
            "dre_nome": "DRE A",
            "dre_sigla": "DRE-A",
        }

    def _dados(self, **campos: Any) -> dict[str, Any]:
        """Monta os dados de uma reabertura da rede no calendário EJA."""
        dados: dict[str, Any] = {
            "tipo_calendario_uuid": self.calendario.codigo_uuid,
            "dre_codigo": None,
            "ue_codigo": None,
            "descricao": "Reabertura de teste",
            "data_inicio": date(2026, 7, 4),
            "data_fim": date(2026, 9, 14),
            "bimestres": [2, 1],
        }
        dados.update(campos)
        return dados

    def _erro(self, chamada: Any, *args: Any) -> str:
        """Executa a chamada e devolve o código do erro de domínio."""
        with self.assertRaises(ErroDominio) as erro:
            chamada(*args)
        return erro.exception.codigo


class CadastrarTest(EscritaBase):
    """Confere o cadastro."""

    def test_grava_cabecalho_bimestres_e_auditoria(self) -> None:
        """A reabertura nasce aprovada, do SGP e com quem cadastrou."""
        detalhe = self.servico.cadastrar(
            self._dados(dre_codigo=DRE_A, ue_codigo=UE_A), USUARIO
        )

        reabertura = FechamentoReabertura.objects.get(
            codigo_uuid=detalhe["codigo_uuid"]
        )
        self.assertEqual(reabertura.status, StatusReabertura.APROVADA)
        self.assertEqual(reabertura.aplicacao, APLICACAO_SGP)
        self.assertIs(reabertura.migrado, False)
        self.assertIs(reabertura.excluido, False)
        self.assertEqual(reabertura.dre_id, DRE_A)
        self.assertEqual(reabertura.ue_id, UE_A)
        self.assertEqual(reabertura.inicio, _local(2026, 7, 4))
        self.assertEqual(reabertura.fim, _local(2026, 9, 14))
        self.assertEqual(reabertura.criado_por, "Pessoa de Teste")
        self.assertEqual(reabertura.criado_rf, "000123")
        self.assertIsNotNone(reabertura.criado_em)
        self.assertIsNone(reabertura.wf_aprovacao_id)
        bimestres = FechamentoReaberturaBimestre.objects.filter(
            reabertura=reabertura
        )
        self.assertEqual(
            sorted(bimestres.values_list("bimestre", flat=True)), [1, 2]
        )
        self.assertEqual(
            set(bimestres.values_list("criado_rf", flat=True)), {"000123"}
        )
        self.assertEqual(detalhe["abrangencia"], "UE")
        self.assertEqual(detalhe["bimestres"], [1, 2])
        self.assertEqual(detalhe["data_inicio"], date(2026, 7, 4))
        self.assertEqual(detalhe["criado_por"], "Pessoa de Teste")

    def test_abrangencia_rede_e_dre(self) -> None:
        """Sem DRE vale a rede; com DRE e sem UE, a DRE."""
        rede = self.servico.cadastrar(self._dados(dre_codigo=""), USUARIO)
        dre = self.servico.cadastrar(self._dados(dre_codigo=DRE_A), USUARIO)

        self.assertEqual(rede["abrangencia"], "REDE")
        self.assertIsNone(rede["dre_codigo"])
        self.assertEqual(dre["abrangencia"], "DRE")
        self.assertEqual(dre["dre_codigo"], DRE_A)

    def test_inicio_igual_ao_fim(self) -> None:
        """Um único dia é um período válido."""
        detalhe = self.servico.cadastrar(
            self._dados(
                data_inicio=date(2026, 8, 1), data_fim=date(2026, 8, 1)
            ),
            USUARIO,
        )

        self.assertEqual(detalhe["data_fim"], date(2026, 8, 1))

    def test_regras_que_recusam_o_cadastro(self) -> None:
        """Cada regra violada tem o seu código e nada é gravado."""
        casos: tuple[tuple[dict[str, Any], str], ...] = (
            ({"ue_codigo": UE_A}, "UE_SEM_DRE"),
            ({"dre_codigo": "199999"}, "DRE_NAO_ENCONTRADA"),
            (
                {"dre_codigo": DRE_A, "ue_codigo": "999999"},
                "UE_NAO_ENCONTRADA",
            ),
            ({"dre_codigo": DRE_B, "ue_codigo": UE_A}, "UE_FORA_DA_DRE"),
            (
                {
                    "data_inicio": date(2026, 9, 15),
                    "data_fim": date(2026, 9, 14),
                },
                "PERIODO_INVALIDO",
            ),
            ({"bimestres": []}, "BIMESTRES_INVALIDOS"),
            ({"bimestres": [1, 1]}, "BIMESTRES_INVALIDOS"),
            ({"bimestres": [3]}, "BIMESTRES_INVALIDOS"),
            ({"bimestres": [0]}, "BIMESTRES_INVALIDOS"),
            ({"tipo_calendario_uuid": uuid4()}, "CALENDARIO_NAO_ENCONTRADO"),
        )
        for campos, codigo in casos:
            with self.subTest(codigo=codigo, campos=campos):
                self.assertEqual(
                    self._erro(
                        self.servico.cadastrar, self._dados(**campos), USUARIO
                    ),
                    codigo,
                )
        self.assertFalse(FechamentoReabertura.objects.exists())
        self.assertFalse(FechamentoReaberturaBimestre.objects.exists())

    def test_calendario_de_quatro_bimestres(self) -> None:
        """Fora de EJA e CELP, o calendário aceita até o 4º bimestre."""
        detalhe = self.servico.cadastrar(
            self._dados(
                tipo_calendario_uuid=self.outro_calendario.codigo_uuid,
                bimestres=[4, 3],
            ),
            USUARIO,
        )

        self.assertEqual(detalhe["bimestres"], [3, 4])
        self.assertEqual(detalhe["quantidade_bimestres_calendario"], 4)


class AprovacaoTest(EscritaBase):
    """Confere que toda reabertura é gravada aprovada."""

    def _calendario_do_ano(self, ano: int) -> Any:
        """Muda o ano letivo do calendário de teste."""
        self.calendario.ano_letivo = ano
        self.calendario.save()
        return self.calendario.codigo_uuid

    def _status(self, codigo_uuid: Any) -> int | None:
        """Lê o status gravado da reabertura."""
        return FechamentoReabertura.objects.get(codigo_uuid=codigo_uuid).status

    def test_ue_em_qualquer_ano_nasce_aprovada(self) -> None:
        """Ano anterior, atual e futuro gravam a UE aprovada."""
        for ano in (2025, 2026, 2027):
            with self.subTest(ano=ano):
                FechamentoReaberturaBimestre.objects.all().delete()
                FechamentoReabertura.objects.all().delete()
                self._calendario_do_ano(ano)

                detalhe = self.servico.cadastrar(
                    self._dados(dre_codigo=DRE_A, ue_codigo=UE_A), USUARIO
                )

                self.assertEqual(detalhe["abrangencia"], "UE")
                self.assertEqual(
                    self._status(detalhe["codigo_uuid"]),
                    StatusReabertura.APROVADA,
                )

    def test_rede_e_dre_em_outro_ano_nascem_aprovadas(self) -> None:
        """Rede e DRE também gravam aprovadas fora do ano atual."""
        self._calendario_do_ano(2025)

        rede = self.servico.cadastrar(self._dados(), USUARIO)
        dre = self.servico.cadastrar(self._dados(dre_codigo=DRE_A), USUARIO)

        self.assertEqual(rede["abrangencia"], "REDE")
        self.assertEqual(dre["abrangencia"], "DRE")
        for detalhe in (rede, dre):
            self.assertEqual(
                self._status(detalhe["codigo_uuid"]),
                StatusReabertura.APROVADA,
            )

    def test_alteracao_de_ue_em_outro_ano_fica_aprovada(self) -> None:
        """A alteração de UE fora do ano atual grava aprovada."""
        reabertura = self._reabertura(
            dre_id=DRE_A,
            ue_id=UE_A,
            status=StatusReabertura.AGUARDANDO_APROVACAO,
        )
        self._calendario_do_ano(2025)

        self.servico.alterar(
            reabertura.codigo_uuid,
            self._dados(dre_codigo=DRE_A, ue_codigo=UE_A),
            USUARIO,
        )

        self.assertEqual(
            self._status(reabertura.codigo_uuid), StatusReabertura.APROVADA
        )


class SobreposicaoTest(EscritaBase):
    """Confere a sobreposição no mesmo calendário e escopo."""

    def setUp(self) -> None:
        """Cria uma reabertura de 10/08 a 20/08 em cada escopo."""
        super().setUp()
        inicio = _local(2026, 8, 10)
        fim = _local(2026, 8, 20)
        self.rede = self._reabertura(inicio=inicio, fim=fim)
        self._reabertura(dre_id=DRE_A, inicio=inicio, fim=fim)
        self._reabertura(dre_id=DRE_A, ue_id=UE_A, inicio=inicio, fim=fim)

    def test_cruzamentos_sao_recusados_em_cada_escopo(self) -> None:
        """Total, parcial, contida e bordas cruzam, nos três escopos."""
        periodos = (
            (date(2026, 8, 1), date(2026, 8, 31)),
            (date(2026, 8, 15), date(2026, 8, 25)),
            (date(2026, 8, 12), date(2026, 8, 13)),
            (date(2026, 8, 1), date(2026, 8, 10)),
            (date(2026, 8, 20), date(2026, 8, 30)),
        )
        escopos: tuple[dict[str, Any], ...] = (
            {},
            {"dre_codigo": DRE_A},
            {"dre_codigo": DRE_A, "ue_codigo": UE_A},
        )
        for escopo in escopos:
            for inicio, fim in periodos:
                with self.subTest(escopo=escopo, inicio=inicio, fim=fim):
                    dados = self._dados(
                        data_inicio=inicio, data_fim=fim, **escopo
                    )
                    with self.assertRaises(ErroDominio) as erro:
                        self.servico.cadastrar(dados, USUARIO)

                    self.assertEqual(
                        erro.exception.codigo, "SOBREPOSICAO_REABERTURA"
                    )
                    self.assertEqual(
                        erro.exception.mensagem,
                        "Não é possível persistir pois já existe uma "
                        "reabertura cadastrada que começa em 10/08/2026 e "
                        "termina em 20/08/2026",
                    )

    def test_sem_conflito(self) -> None:
        """Outro período, escopo, calendário ou excluída não conflitam."""
        FechamentoReabertura.objects.filter(id=self.rede.id).update(
            excluido=True
        )
        casos: tuple[dict[str, Any], ...] = (
            {"data_inicio": date(2026, 8, 21), "data_fim": date(2026, 8, 30)},
            {"dre_codigo": DRE_B},
            {"dre_codigo": DRE_A, "ue_codigo": UE_B},
            {"tipo_calendario_uuid": self.outro_calendario.codigo_uuid},
            {},
        )
        for campos in casos:
            with self.subTest(campos=campos):
                dados = self._dados(
                    data_inicio=date(2026, 8, 10),
                    data_fim=date(2026, 8, 20),
                )
                dados.update(campos)
                self.servico.cadastrar(dados, USUARIO)

    def test_aguardando_aprovacao_conta(self) -> None:
        """Reabertura aguardando aprovação também ocupa o período."""
        self._reabertura(
            dre_id=DRE_B,
            inicio=_local(2026, 10, 1),
            fim=_local(2026, 10, 5),
            status=StatusReabertura.AGUARDANDO_APROVACAO,
        )

        self.assertEqual(
            self._erro(
                self.servico.cadastrar,
                self._dados(
                    dre_codigo=DRE_B,
                    data_inicio=date(2026, 10, 5),
                    data_fim=date(2026, 10, 9),
                ),
                USUARIO,
            ),
            "SOBREPOSICAO_REABERTURA",
        )

    def test_registro_sem_datas_nao_conflita(self) -> None:
        """Registros carregados sem início ou fim ficam de fora."""
        self._reabertura(dre_id=DRE_B)
        FechamentoReabertura.objects.filter(dre_id=DRE_B).update(inicio=None)

        self.servico.cadastrar(self._dados(dre_codigo=DRE_B), USUARIO)


class AlterarTest(EscritaBase):
    """Confere a alteração."""

    def setUp(self) -> None:
        """Cria uma reabertura de DRE com os bimestres 1 e 2."""
        super().setUp()
        self.reabertura = self._reabertura(
            dre_id=DRE_A,
            bimestres=(1, 2),
            criado_por="Pessoa de Teste",
            criado_rf="000123",
        )
        self.bimestre_mantido = FechamentoReaberturaBimestre.objects.get(
            reabertura=self.reabertura, bimestre=2
        )

    def test_altera_campos_e_sincroniza_bimestres(self) -> None:
        """Retirado é excluído logicamente, o novo entra e o mantido fica.

        O bimestre 1 sai na primeira alteração e volta na segunda: a
        linha antiga continua excluída e uma nova é incluída.
        """
        self.servico.alterar(
            self.reabertura.codigo_uuid,
            self._dados(
                dre_codigo=DRE_A,
                ue_codigo=UE_A,
                descricao="Nova descrição",
                data_inicio=date(2026, 7, 10),
                data_fim=date(2026, 7, 20),
                bimestres=[2],
            ),
            OUTRO_USUARIO,
        )
        FechamentoReabertura.objects.filter(id=self.reabertura.id).update(
            status=None
        )
        self.servico.alterar(
            self.reabertura.codigo_uuid,
            self._dados(
                dre_codigo=DRE_A,
                ue_codigo=UE_A,
                descricao="Nova descrição",
                data_inicio=date(2026, 7, 10),
                data_fim=date(2026, 7, 20),
                bimestres=[2, 1],
            ),
            OUTRO_USUARIO,
        )

        reabertura = FechamentoReabertura.objects.get(id=self.reabertura.id)
        self.assertEqual(reabertura.descricao, "Nova descrição")
        self.assertEqual(reabertura.ue_id, UE_A)
        self.assertEqual(reabertura.inicio, _local(2026, 7, 10))
        self.assertEqual(reabertura.fim, _local(2026, 7, 20))
        self.assertEqual(reabertura.status, StatusReabertura.APROVADA)
        self.assertEqual(reabertura.criado_rf, "000123")
        self.assertEqual(reabertura.alterado_por, "Outra Pessoa")
        self.assertEqual(reabertura.alterado_rf, "000456")
        self.assertIsNotNone(reabertura.alterado_em)
        bimestres = FechamentoReaberturaBimestre.objects.filter(
            reabertura=reabertura
        )
        ativos = bimestres.filter(excluido=False)
        self.assertEqual(
            sorted(ativos.values_list("bimestre", flat=True)), [1, 2]
        )
        self.assertTrue(ativos.filter(id=self.bimestre_mantido.id).exists())
        retirado = bimestres.get(excluido=True)
        self.assertEqual(retirado.bimestre, 1)
        self.assertEqual(retirado.alterado_rf, "000456")
        self.assertIsNotNone(retirado.alterado_em)
        mantido = bimestres.get(id=self.bimestre_mantido.id)
        self.assertIsNone(mantido.alterado_rf)

    def test_devolve_o_detalhe(self) -> None:
        """A resposta é o detalhe atualizado."""
        detalhe = self.servico.alterar(
            self.reabertura.codigo_uuid,
            self._dados(dre_codigo=DRE_A, bimestres=[1]),
            OUTRO_USUARIO,
        )

        self.assertEqual(detalhe["bimestres"], [1])
        self.assertEqual(detalhe["alterado_por"], "Outra Pessoa")
        self.assertEqual(detalhe["abrangencia"], "DRE")

    def test_nao_conflita_consigo_mesma(self) -> None:
        """O período atual da própria reabertura não é sobreposição."""
        detalhe = self.servico.alterar(
            self.reabertura.codigo_uuid,
            self._dados(dre_codigo=DRE_A, data_fim=date(2026, 9, 15)),
            USUARIO,
        )

        self.assertEqual(detalhe["data_fim"], date(2026, 9, 15))

    def test_conflita_com_outra_do_mesmo_escopo(self) -> None:
        """Outra reabertura da DRE impede o novo período."""
        self._reabertura(
            dre_id=DRE_A,
            inicio=_local(2026, 10, 1),
            fim=_local(2026, 10, 10),
        )

        self.assertEqual(
            self._erro(
                self.servico.alterar,
                self.reabertura.codigo_uuid,
                self._dados(
                    dre_codigo=DRE_A,
                    data_inicio=date(2026, 9, 1),
                    data_fim=date(2026, 10, 1),
                ),
                USUARIO,
            ),
            "SOBREPOSICAO_REABERTURA",
        )

    def test_calendario_nao_muda(self) -> None:
        """Outro calendário no corpo é recusado."""
        self.assertEqual(
            self._erro(
                self.servico.alterar,
                self.reabertura.codigo_uuid,
                self._dados(
                    tipo_calendario_uuid=self.outro_calendario.codigo_uuid
                ),
                USUARIO,
            ),
            "CALENDARIO_NAO_PODE_SER_ALTERADO",
        )

    def test_inexistente_excluida_ou_recusada(self) -> None:
        """Só reaberturas ativas podem ser alteradas."""
        excluida = self._reabertura(excluido=True)
        recusada = self._reabertura(status=StatusReabertura.RECUSADA)

        for codigo in (uuid4(), excluida.codigo_uuid, recusada.codigo_uuid):
            with self.subTest(codigo=codigo):
                self.assertEqual(
                    self._erro(
                        self.servico.alterar, codigo, self._dados(), USUARIO
                    ),
                    "REABERTURA_NAO_ENCONTRADA",
                )

    def test_erro_nao_grava_nada(self) -> None:
        """Uma regra violada não deixa alteração parcial."""
        self._erro(
            self.servico.alterar,
            self.reabertura.codigo_uuid,
            self._dados(dre_codigo=DRE_A, bimestres=[1, 5]),
            OUTRO_USUARIO,
        )

        reabertura = FechamentoReabertura.objects.get(id=self.reabertura.id)
        self.assertIsNone(reabertura.alterado_rf)
        self.assertEqual(
            FechamentoReaberturaBimestre.objects.filter(
                reabertura=reabertura
            ).count(),
            2,
        )


class ExcluirTest(EscritaBase):
    """Confere a exclusão em lote."""

    def test_exclui_todas_do_lote(self) -> None:
        """Exclui reaberturas e bimestres, ignorando códigos repetidos."""
        primeira = self._reabertura()
        segunda = self._reabertura()

        self.servico.excluir(
            [primeira.codigo_uuid, segunda.codigo_uuid, primeira.codigo_uuid],
            OUTRO_USUARIO,
        )

        for reabertura in (primeira, segunda):
            excluida = FechamentoReabertura.objects.get(id=reabertura.id)
            self.assertIs(excluida.excluido, True)
            self.assertEqual(excluida.alterado_rf, "000456")
            bimestres = FechamentoReaberturaBimestre.objects.filter(
                reabertura=excluida
            )
            self.assertTrue(bimestres.exists())
            self.assertEqual(
                set(bimestres.values_list("excluido", "alterado_rf")),
                {(True, "000456")},
            )

    def test_codigo_invalido_impede_o_lote(self) -> None:
        """Código inexistente ou já excluído impede excluir o lote."""
        valida = self._reabertura()
        ja_excluida = self._reabertura(excluido=True)

        for invalido in (uuid4(), ja_excluida.codigo_uuid):
            with self.subTest(invalido=invalido):
                self.assertEqual(
                    self._erro(
                        self.servico.excluir,
                        [valida.codigo_uuid, invalido],
                        USUARIO,
                    ),
                    "EXCLUSAO_SEM_REGISTROS",
                )

        self.assertIs(
            FechamentoReabertura.objects.get(id=valida.id).excluido, False
        )
        self.assertFalse(
            FechamentoReaberturaBimestre.objects.filter(
                reabertura=valida, excluido=True
            ).exists()
        )

    def test_aguardando_aprovacao_pode_ser_excluida(self) -> None:
        """A exclusão não depende da situação de aprovação."""
        reabertura = self._reabertura(
            status=StatusReabertura.AGUARDANDO_APROVACAO
        )

        self.servico.excluir([reabertura.codigo_uuid], USUARIO)

        self.assertIs(
            FechamentoReabertura.objects.get(id=reabertura.id).excluido, True
        )


class AbrangenciaEscritaTest(EscritaBase):
    """Confere que a escrita fora da abrangência não grava nada."""

    def setUp(self) -> None:
        """Usa um perfil de UE que alcança só a UE A da DRE A."""
        super().setUp()
        self.ms = MagicMock(spec=ServicoAbrangencia)
        self.ms.obter_vigente.return_value = AbrangenciaVigente(
            TipoNivelAcesso.UE, frozenset(), frozenset()
        )
        self.ms.listar_ues.side_effect = (
            lambda login, perfil, dre, historico, *, ano_letivo: (
                [{"codigo": UE_A, "id": 1, "nome": "UE A"}]
                if dre == DRE_A and not historico
                else []
            )
        )
        self.ms.listar_modalidades_de_calendario.return_value = [
            {"id": self.eja.id, "codigo_uuid": self.eja.codigo_uuid}
        ]
        self.servico = self._novo_servico()

    def _assert_fora(self, chamada: Any, *args: Any) -> None:
        """Confere a recusa e que nenhuma mensagem foi para a outbox."""
        self.assertEqual(self._erro(chamada, *args), "PERMISSION_DENIED")
        self.assertFalse(Outbox.objects.exists())

    def test_cadastra_so_na_propria_ue(self) -> None:
        """A UE fora da lista é recusada; a da lista é gravada."""
        self._assert_fora(
            self.servico.cadastrar,
            self._dados(dre_codigo=DRE_A, ue_codigo=UE_B),
            USUARIO,
        )
        self._assert_fora(
            self.servico.cadastrar, self._dados(dre_codigo=DRE_A), USUARIO
        )
        self.assertFalse(FechamentoReabertura.objects.exists())

        detalhe = self.servico.cadastrar(
            self._dados(dre_codigo=DRE_A, ue_codigo=UE_A), USUARIO
        )

        self.assertEqual(detalhe["ue_codigo"], UE_A)

    def test_altera_so_dentro_da_abrangencia(self) -> None:
        """O escopo atual e o novo precisam estar na abrangência."""
        de_outra_ue = self._reabertura(dre_id=DRE_A, ue_id=UE_B)
        da_propria_ue = self._reabertura(
            dre_id=DRE_A,
            ue_id=UE_A,
            inicio=_local(2026, 10, 1),
            fim=_local(2026, 10, 9),
        )

        self._assert_fora(
            self.servico.alterar,
            de_outra_ue.codigo_uuid,
            self._dados(dre_codigo=DRE_A, ue_codigo=UE_A),
            OUTRO_USUARIO,
        )
        self._assert_fora(
            self.servico.alterar,
            da_propria_ue.codigo_uuid,
            self._dados(dre_codigo=DRE_A, ue_codigo=UE_B),
            OUTRO_USUARIO,
        )

        self.assertFalse(
            FechamentoReabertura.objects.filter(
                alterado_rf=OUTRO_USUARIO.rf
            ).exists()
        )

    def test_exclusao_com_uma_fora_nao_exclui_o_lote(self) -> None:
        """Uma reabertura de outra UE impede excluir as demais."""
        da_propria_ue = self._reabertura(dre_id=DRE_A, ue_id=UE_A)
        da_rede = self._reabertura(
            inicio=_local(2026, 10, 1), fim=_local(2026, 10, 9)
        )

        self._assert_fora(
            self.servico.excluir,
            [da_propria_ue.codigo_uuid, da_rede.codigo_uuid],
            USUARIO,
        )

        self.assertFalse(
            FechamentoReabertura.objects.filter(excluido=True).exists()
        )

    def test_consulta_os_ms_antes_de_travar_o_calendario(self) -> None:
        """A espera pelos outros serviços não segura a trava."""
        fora_da_gravacao = len(connection.atomic_blocks)
        profundidades: list[int] = []

        def registrar(resposta: Any) -> Any:
            def consultar(*args: Any, **kwargs: Any) -> Any:
                profundidades.append(len(connection.atomic_blocks))
                if callable(resposta):
                    return resposta(*args, **kwargs)
                return resposta

            return consultar

        for consulta in (
            self.ms.obter_vigente,
            self.ms.listar_ues,
            self.ms.listar_modalidades_de_calendario,
            self.servico_institucional.obter_dre,
            self.servico_institucional.obter_ue,
        ):
            consulta.side_effect = registrar(
                consulta.side_effect or consulta.return_value
            )
        reabertura = self._reabertura(
            dre_id=DRE_A,
            ue_id=UE_A,
            inicio=_local(2026, 10, 1),
            fim=_local(2026, 10, 9),
        )

        self._novo_servico().cadastrar(
            self._dados(dre_codigo=DRE_A, ue_codigo=UE_A), USUARIO
        )
        self._novo_servico().alterar(
            reabertura.codigo_uuid,
            self._dados(
                dre_codigo=DRE_A,
                ue_codigo=UE_A,
                data_inicio=date(2026, 10, 1),
                data_fim=date(2026, 10, 9),
            ),
            OUTRO_USUARIO,
        )

        self.assertEqual(self.servico_institucional.obter_ue.call_count, 2)
        self.assertEqual(set(profundidades), {fora_da_gravacao})

    def _novo_servico(self) -> ServicoReabertura:
        """Cria o serviço de uma nova requisição, sem as listas guardadas."""
        return ServicoReabertura(
            self.repositorio,
            self.servico_institucional,
            abrangencia=ConferenciaAbrangencia(
                "login", uuid4(), "Fora da abrangência.", self.ms
            ),
        )

    def test_sem_resposta_do_ms_nada_e_gravado(self) -> None:
        """A falha da abrangência desfaz a gravação."""
        self.ms.listar_ues.side_effect = ErroDominio(
            "ABRANGENCIA_INDISPONIVEL", "Fora do ar."
        )

        self.assertEqual(
            self._erro(
                self.servico.cadastrar,
                self._dados(dre_codigo=DRE_A, ue_codigo=UE_A),
                USUARIO,
            ),
            "ABRANGENCIA_INDISPONIVEL",
        )
        self.assertFalse(FechamentoReabertura.objects.exists())
        self.assertFalse(Outbox.objects.exists())


class OutboxTest(EscritaBase):
    """Cada linha gravada gera sua mensagem na outbox."""

    TABELA = "fechamento_reabertura"
    TABELA_BIMESTRE = "fechamento_reabertura_bimestre"

    def _mensagens(self) -> list[tuple[str, int, str]]:
        """Lista tabela, id e ação das mensagens, na ordem gravada."""
        return list(
            Outbox.objects.order_by(
                "criado_em", "tabela", "registro_id"
            ).values_list("tabela", "registro_id", "acao")
        )

    def test_cadastro_insere_reabertura_e_bimestres(self) -> None:
        """A reabertura e cada bimestre geram uma inserção."""
        detalhe = self.servico.cadastrar(
            self._dados(dre_codigo=DRE_A, ue_codigo=UE_A), USUARIO
        )

        reabertura = FechamentoReabertura.objects.get(
            codigo_uuid=detalhe["codigo_uuid"]
        )
        bimestres = sorted(
            FechamentoReaberturaBimestre.objects.filter(
                reabertura=reabertura
            ).values_list("id", flat=True)
        )
        self.assertCountEqual(
            self._mensagens(),
            [
                (self.TABELA, reabertura.id, AcaoOutbox.INSERIR),
                *(
                    (self.TABELA_BIMESTRE, id_, AcaoOutbox.INSERIR)
                    for id_ in bimestres
                ),
            ],
        )
        mensagem = Outbox.objects.get(tabela=self.TABELA)
        self.assertEqual(mensagem.codigo_uuid, reabertura.codigo_uuid)
        self.assertEqual(mensagem.payload["descricao"], "Reabertura de teste")
        self.assertEqual(mensagem.payload["criado_rf"], "000123")
        self.assertEqual(mensagem.payload["dre_id"], DRE_A)
        self.assertEqual(mensagem.payload["ue_id"], UE_A)

    def test_alteracao_sincroniza_bimestres(self) -> None:
        """Retirado gera exclusão, novo gera inserção e mantido nada."""
        reabertura = self._reabertura(
            dre_id=DRE_A,
            bimestres=(1, 2),
            tipo_calendario=self.outro_calendario,
        )
        retirado = FechamentoReaberturaBimestre.objects.get(
            reabertura=reabertura, bimestre=1
        )

        self.servico.alterar(
            reabertura.codigo_uuid,
            self._dados(
                tipo_calendario_uuid=self.outro_calendario.codigo_uuid,
                dre_codigo=DRE_A,
                bimestres=[2, 3],
            ),
            OUTRO_USUARIO,
        )

        novo = FechamentoReaberturaBimestre.objects.get(
            reabertura=reabertura, bimestre=3
        )
        self.assertCountEqual(
            self._mensagens(),
            [
                (self.TABELA, reabertura.id, AcaoOutbox.ALTERAR),
                (self.TABELA_BIMESTRE, retirado.id, AcaoOutbox.EXCLUIR),
                (self.TABELA_BIMESTRE, novo.id, AcaoOutbox.INSERIR),
            ],
        )
        alteracao = Outbox.objects.get(tabela=self.TABELA)
        self.assertEqual(alteracao.payload["alterado_rf"], "000456")
        self.assertEqual(alteracao.payload["dre_id"], DRE_A)
        self.assertIsNone(alteracao.payload["ue_id"])
        exclusao = Outbox.objects.get(acao=AcaoOutbox.EXCLUIR)
        self.assertEqual(exclusao.codigo_uuid, retirado.codigo_uuid)
        self.assertEqual(exclusao.payload["bimestre"], 1)
        self.assertIs(exclusao.payload["excluido"], True)

    def test_exclusao_gera_mensagens(self) -> None:
        """A reabertura e seus bimestres geram mensagem, já excluídos."""
        valida = self._reabertura(bimestres=(1, 2))
        self._reabertura(excluido=True)

        self.servico.excluir([valida.codigo_uuid], OUTRO_USUARIO)

        bimestres = FechamentoReaberturaBimestre.objects.filter(
            reabertura=valida
        ).values_list("id", flat=True)
        self.assertCountEqual(
            self._mensagens(),
            [
                (self.TABELA, valida.id, AcaoOutbox.EXCLUIR),
                *(
                    (self.TABELA_BIMESTRE, id_, AcaoOutbox.EXCLUIR)
                    for id_ in bimestres
                ),
            ],
        )
        for mensagem in Outbox.objects.all():
            with self.subTest(tabela=mensagem.tabela):
                self.assertIs(mensagem.payload["excluido"], True)
                self.assertEqual(mensagem.payload["alterado_rf"], "000456")

    def test_erro_de_validacao_nao_gera_mensagem(self) -> None:
        """Cadastro, alteração e exclusão recusados não gravam na outbox."""
        reabertura = self._reabertura(dre_id=DRE_A, bimestres=(1, 2))

        self._erro(self.servico.cadastrar, self._dados(bimestres=[5]), USUARIO)
        self._erro(
            self.servico.alterar,
            reabertura.codigo_uuid,
            self._dados(dre_codigo=DRE_A, bimestres=[1, 5]),
            USUARIO,
        )
        self._erro(self.servico.excluir, [uuid4()], USUARIO)

        self.assertFalse(Outbox.objects.exists())


class NaoAcoplamentoTest(EscritaBase):
    """A reabertura não mexe em eventos nem no período de fechamento."""

    def _contagens(self) -> list[int]:
        """Conta os registros das tabelas que não podem mudar."""
        return [
            modelo.objects.count()
            for modelo in (
                Evento,
                EventoFechamento,
                PeriodoEscolar,
                PeriodoFechamento,
                PeriodoFechamentoBimestre,
            )
        ]

    def test_escrita_nao_cria_evento_nem_exige_fechamento(self) -> None:
        """Cadastro, alteração e exclusão funcionam sem fechamento."""
        antes = self._contagens()

        detalhe = self.servico.cadastrar(self._dados(), USUARIO)
        self.servico.alterar(
            detalhe["codigo_uuid"], self._dados(bimestres=[1]), USUARIO
        )
        self.servico.excluir([detalhe["codigo_uuid"]], USUARIO)

        self.assertEqual(self._contagens(), antes)
        self.assertEqual(antes, [0, 0, 0, 0, 0])


class HorarioLocalTest(TestCase):
    """Confere a conversão do horário gravado."""

    def test_postgresql_converte_para_o_horario_local(self) -> None:
        """O SQL usa a função timezone com o fuso padrão."""
        expressao = HorarioLocal(datetime(2026, 7, 4, tzinfo=FUSO))

        self.assertEqual(expressao.function, "timezone")
        fuso, valor = expressao.get_source_expressions()
        self.assertEqual(getattr(fuso, "value", None), "America/Sao_Paulo")
        self.assertEqual(
            getattr(valor, "value", None), datetime(2026, 7, 4, tzinfo=FUSO)
        )

    def test_sqlite_grava_o_proprio_horario(self) -> None:
        """No SQLite o horário segue sem a função."""
        if connection.vendor != "sqlite":
            self.skipTest("Só se aplica ao SQLite.")
        expressao = HorarioLocal(datetime(2026, 7, 4, tzinfo=FUSO))
        compilador = FechamentoReabertura.objects.all().query.get_compiler(
            "default"
        )

        sql, parametros = expressao.as_sqlite(compilador, connection)

        self.assertNotIn("timezone", sql.lower())
        self.assertEqual(len(parametros), 1)


@override_settings(
    BEARER_TOKEN_SIGNING_KEY="chave-de-teste-bearer",
    BEARER_TOKEN_ISSUER="emissor-de-teste",
    BEARER_TOKEN_AUDIENCE="audiencia-de-teste",
)
class PeriodosFechamentosEscritaTest(PeriodoFechamentoApiBase):
    """Valida a gravação e a sincronização dos períodos de fechamento."""

    def test_post_cadastra_fechamento_com_bimestres(self) -> None:
        """O POST legado cria o fechamento quando ele ainda não existe."""
        payload = self._payload_salvar()

        resposta = self.cliente.post(self.url, payload, format="json")

        self.assertEqual(resposta.status_code, 200, resposta.data)
        fechamento = PeriodoFechamento.objects.get()
        self.assertEqual(fechamento.aplicacao, Aplicacao.SGP.value)
        self.assertEqual(fechamento.criado_por, "Pessoa de Teste")
        self.assertEqual(fechamento.criado_rf, "000123")
        self.assertIsNotNone(fechamento.criado_em)
        self.assertEqual(
            PeriodoFechamentoBimestre.objects.filter(
                periodo_fechamento=fechamento
            ).count(),
            2,
        )
        for bimestre in PeriodoFechamentoBimestre.objects.all():
            self.assertEqual(bimestre.criado_por, "Pessoa de Teste")
            self.assertEqual(bimestre.criado_rf, "000123")
            self.assertIsNotNone(bimestre.criado_em)
        eventos = Evento.objects.order_by("data_inicio")
        self.assertEqual(eventos.count(), 2)
        self.assertEqual(
            list(eventos.values_list("nome", flat=True)),
            ["Fechamento do 1º bimestre", "Fechamento do 2º bimestre"],
        )
        for evento in eventos:
            with self.subTest(evento=evento.nome):
                self.assertIsNone(evento.dre_id)
                self.assertIsNone(evento.ue_id)
                self.assertEqual(
                    evento.tipo_perfil_cadastro, TipoNivelAcesso.SME
                )
                self.assertEqual(evento.status, StatusEvento.APROVADO)
                self.assertEqual(
                    evento.tipo_evento_id, self.tipo_evento_fechamento.id
                )
        self.assertEqual(EventoFechamento.objects.count(), 2)
        self.assertEqual(
            set(
                EventoFechamento.objects.values_list(
                    "fechamento_id", flat=True
                )
            ),
            set(
                PeriodoFechamentoBimestre.objects.values_list("id", flat=True)
            ),
        )
        self.assertEqual(
            Outbox.objects.filter(
                tabela="evento", acao=AcaoOutbox.INSERIR
            ).count(),
            2,
        )
        self.assertEqual(
            Outbox.objects.filter(
                tabela="evento_fechamento", acao=AcaoOutbox.INSERIR
            ).count(),
            2,
        )
        self.assertEqual(
            Outbox.objects.filter(
                tabela="periodo_fechamento", acao=AcaoOutbox.INSERIR
            ).count(),
            1,
        )
        self.assertEqual(
            Outbox.objects.filter(
                tabela="periodo_fechamento_bimestre",
                acao=AcaoOutbox.INSERIR,
            ).count(),
            2,
        )

    def test_post_repetido_atualiza_eventos_sem_duplicar(self) -> None:
        """Mantém um único evento e vínculo para cada fechamento-bimestre."""
        payload = self._payload_salvar()
        primeira = self.cliente.post(self.url, payload, format="json")
        self.assertEqual(primeira.status_code, 200, primeira.data)
        ids_eventos = list(Evento.objects.order_by("id").values_list("id"))
        ids_vinculos = list(
            EventoFechamento.objects.order_by("id").values_list("id")
        )
        Outbox.objects.all().delete()
        payload["fechamentosBimestres"][0][
            "inicioDoFechamento"
        ] = "2026-02-03T00:00:00-03:00"

        segunda = self.cliente.post(self.url, payload, format="json")

        self.assertEqual(segunda.status_code, 200, segunda.data)
        self.assertEqual(
            list(Evento.objects.order_by("id").values_list("id")),
            ids_eventos,
        )
        self.assertEqual(
            list(EventoFechamento.objects.order_by("id").values_list("id")),
            ids_vinculos,
        )
        primeiro = Evento.objects.get(nome="Fechamento do 1º bimestre")
        self.assertEqual(primeiro.data_inicio.day, 3)
        self.assertEqual(
            Outbox.objects.filter(
                tabela="evento", acao=AcaoOutbox.ALTERAR
            ).count(),
            2,
        )
        self.assertFalse(
            Outbox.objects.filter(tabela="evento_fechamento").exists()
        )
        self.assertEqual(
            Outbox.objects.filter(
                tabela="periodo_fechamento", acao=AcaoOutbox.ALTERAR
            ).count(),
            1,
        )
        self.assertEqual(
            Outbox.objects.filter(
                tabela="periodo_fechamento_bimestre",
                acao=AcaoOutbox.ALTERAR,
            ).count(),
            2,
        )

    def test_post_reativa_evento_de_fechamento_excluido(self) -> None:
        """Atualiza e reativa o evento já associado ao fechamento."""
        payload = self._payload_salvar()
        primeira = self.cliente.post(self.url, payload, format="json")
        self.assertEqual(primeira.status_code, 200, primeira.data)
        evento = Evento.objects.get(nome="Fechamento do 1º bimestre")
        Evento.objects.filter(id=evento.id).update(excluido=True)

        segunda = self.cliente.post(self.url, payload, format="json")

        self.assertEqual(segunda.status_code, 200, segunda.data)
        evento.refresh_from_db()
        self.assertFalse(evento.excluido)
        self.assertEqual(Evento.objects.count(), 2)

    def test_post_sem_tipo_evento_desfaz_toda_a_gravacao(self) -> None:
        """A ausência do tipo código 3 causa rollback do fechamento."""
        payload = self._payload_salvar()
        self.tipo_evento_fechamento.delete()

        resposta = self.cliente.post(self.url, payload, format="json")

        self.assertEqual(resposta.status_code, 400, resposta.data)
        self.assertEqual(
            resposta.data["codigo"],
            "PERIODO_FECHAMENTO_TIPO_EVENTO_NAO_ENCONTRADO",
        )
        self.assertFalse(PeriodoFechamento.objects.exists())
        self.assertFalse(PeriodoFechamentoBimestre.objects.exists())
        self.assertFalse(Evento.objects.exists())
        self.assertFalse(EventoFechamento.objects.exists())
        self.assertFalse(Outbox.objects.exists())

    def test_post_altera_fechamento_e_bimestres_existentes(self) -> None:
        """Altera o registro consultado sem criar outro fechamento."""
        fechamento = self._criar_fechamento(None)
        payload = self._payload_salvar()
        payload["migrado"] = True
        payload["fechamentosBimestres"][0][
            "inicioDoFechamento"
        ] = "2026-02-02T00:00:00-03:00"
        resposta = self.cliente.post(self.url, payload, format="json")

        self.assertEqual(resposta.status_code, 200, resposta.data)
        self.assertEqual(PeriodoFechamento.objects.count(), 1)
        fechamento.refresh_from_db()
        self.assertEqual(fechamento.aplicacao, Aplicacao.SGP.value)
        self.assertTrue(fechamento.migrado)
        self.assertEqual(fechamento.alterado_por, "Pessoa de Teste")
        self.assertEqual(fechamento.alterado_rf, "000123")
        primeiro = PeriodoFechamentoBimestre.objects.get(
            periodo_fechamento=fechamento,
            periodo_escolar=self.periodos[0],
        )
        self.assertEqual(primeiro.inicio_fechamento.day, 2)
        self.assertEqual(primeiro.alterado_por, "Pessoa de Teste")
        self.assertEqual(primeiro.alterado_rf, "000123")
        self.assertIsNotNone(primeiro.alterado_em)
        self.assertEqual(
            PeriodoFechamentoBimestre.objects.filter(
                periodo_fechamento=fechamento
            ).count(),
            2,
        )

    def test_post_rejeita_periodo_de_outro_calendario(self) -> None:
        """Não permite vincular bimestre pertencente a outro calendário."""
        outro = TipoCalendario.objects.create(
            ano_letivo=2026,
            nome="Outro calendário",
            modalidade=self.modalidade,
            periodo=1,
        )
        periodo_externo = PeriodoEscolar.objects.create(
            tipo_calendario=outro,
            bimestre=1,
            periodo_inicio="2026-02-01T00:00:00-03:00",
            periodo_fim="2026-04-30T00:00:00-03:00",
        )
        payload = self._payload_salvar()
        payload["fechamentosBimestres"][0][
            "periodoEscolarId"
        ] = periodo_externo.id

        resposta = self.cliente.post(self.url, payload, format="json")

        self.assertEqual(resposta.status_code, 400, resposta.data)
        self.assertEqual(
            resposta.data["codigo"],
            "PERIODO_FECHAMENTO_PERIODO_INVALIDO",
        )
        self.assertFalse(PeriodoFechamento.objects.exists())

    def test_post_rejeita_bimestre_ausente_duplicado_ou_divergente(
        self,
    ) -> None:
        """Exige exatamente os IDs e números dos períodos do calendário."""
        casos = (
            (
                "ausente",
                "PERIODO_FECHAMENTO_BIMESTRES_AUSENTES",
            ),
            (
                "duplicado",
                "PERIODO_FECHAMENTO_BIMESTRES_DUPLICADOS",
            ),
            (
                "divergente",
                "PERIODO_FECHAMENTO_PERIODO_INVALIDO",
            ),
        )
        for alteracao, codigo in casos:
            with self.subTest(alteracao=alteracao):
                payload = self._payload_salvar()
                bimestres = payload["fechamentosBimestres"]
                if alteracao == "ausente":
                    bimestres.pop()
                elif alteracao == "duplicado":
                    bimestres[1]["periodoEscolarId"] = bimestres[0][
                        "periodoEscolarId"
                    ]
                else:
                    bimestres[0]["bimestre"] = 2

                resposta = self.cliente.post(self.url, payload, format="json")

                self.assertEqual(resposta.status_code, 400, resposta.data)
                self.assertEqual(resposta.data["codigo"], codigo)
                self.assertFalse(PeriodoFechamento.objects.exists())

    def test_post_rejeita_calendario_sem_periodos_escolares(self) -> None:
        """Não cadastra fechamento quando o calendário não tem períodos."""
        payload = self._payload_salvar()
        PeriodoEscolar.objects.all().delete()

        resposta = self.cliente.post(self.url, payload, format="json")

        self.assertEqual(resposta.status_code, 404, resposta.data)
        self.assertEqual(
            resposta.data["codigo"],
            "PERIODO_FECHAMENTO_PERIODOS_NAO_ENCONTRADOS",
        )
        self.assertFalse(PeriodoFechamento.objects.exists())

    def test_post_rejeita_calendario_inexistente(self) -> None:
        """Não inicia a gravação para um UUID desconhecido."""
        payload = self._payload_salvar()
        payload["tipoCalendarioId"] = str(uuid4())

        resposta = self.cliente.post(self.url, payload, format="json")

        self.assertEqual(resposta.status_code, 404, resposta.data)
        self.assertEqual(
            resposta.data["codigo"],
            "PERIODO_FECHAMENTO_CALENDARIO_NAO_ENCONTRADO",
        )
        self.assertFalse(PeriodoFechamento.objects.exists())

    def test_post_cadastra_aplicacao_diferente_de_sgp(self) -> None:
        """Mantém registros separados para as aplicações do legado."""
        payload = self._payload_salvar()
        payload["aplicacao"] = Aplicacao.SONDAGEM_APLICACAO.value

        resposta = self.cliente.post(self.url, payload, format="json")

        self.assertEqual(resposta.status_code, 200, resposta.data)
        self.assertEqual(
            PeriodoFechamento.objects.get().aplicacao,
            Aplicacao.SONDAGEM_APLICACAO.value,
        )

    def test_post_exige_datas_inicial_e_final(self) -> None:
        """Recusa bimestres sem qualquer uma das datas obrigatórias."""
        for campo in ("inicioDoFechamento", "finalDoFechamento"):
            with self.subTest(campo=campo):
                payload = self._payload_salvar()
                bimestre = payload["fechamentosBimestres"][0]
                if campo == "inicioDoFechamento":
                    bimestre.pop("inicioDoFechamento")
                else:
                    bimestre.pop("finalDoFechamento")

                resposta = self.cliente.post(self.url, payload, format="json")

                self.assertEqual(resposta.status_code, 400, resposta.data)
                self.assertFalse(PeriodoFechamento.objects.exists())

    def test_post_aceita_datas_diferentes_do_periodo_escolar(self) -> None:
        """As datas de fechamento não ficam limitadas ao período escolar."""
        payload = self._payload_salvar()
        primeiro, segundo = payload["fechamentosBimestres"]
        primeiro["inicioDoFechamento"] = "2026-01-05T00:00:00-03:00"
        primeiro["finalDoFechamento"] = "2026-01-10T00:00:00-03:00"
        segundo["inicioDoFechamento"] = "2026-06-01T00:00:00-03:00"
        segundo["finalDoFechamento"] = "2026-06-05T00:00:00-03:00"

        resposta = self.cliente.post(self.url, payload, format="json")

        self.assertEqual(resposta.status_code, 200, resposta.data)
        datas = list(
            PeriodoFechamentoBimestre.objects.order_by(
                "periodo_escolar__bimestre"
            ).values_list("inicio_fechamento", flat=True)
        )
        self.assertEqual([data.month for data in datas], [1, 6])

    def test_post_rejeita_datas_invertidas_ou_concomitantes(self) -> None:
        """Mantém as validações de datas existentes no legado."""
        casos = (
            (
                "2026-04-10T00:00:00-03:00",
                "2026-04-01T00:00:00-03:00",
                "PERIODO_FECHAMENTO_DATAS_INVALIDAS",
            ),
            (
                "2026-04-01T00:00:00-03:00",
                "2026-04-10T00:00:00-03:00",
                "PERIODO_FECHAMENTO_PERIODOS_CONCOMITANTES",
            ),
        )
        for inicio, final, codigo in casos:
            with self.subTest(codigo=codigo):
                payload = self._payload_salvar()
                payload["fechamentosBimestres"][0][
                    "inicioDoFechamento"
                ] = inicio
                payload["fechamentosBimestres"][0]["finalDoFechamento"] = final
                if codigo.endswith("CONCOMITANTES"):
                    payload["fechamentosBimestres"][1][
                        "inicioDoFechamento"
                    ] = "2026-04-05T00:00:00-03:00"

                resposta = self.cliente.post(self.url, payload, format="json")

                self.assertEqual(resposta.status_code, 400, resposta.data)
                self.assertEqual(resposta.data["codigo"], codigo)
                self.assertFalse(PeriodoFechamento.objects.exists())
