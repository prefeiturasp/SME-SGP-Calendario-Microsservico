"""Testes da gravação de reaberturas no serviço e no repositório."""

from datetime import date, datetime
from typing import Any
from uuid import uuid4

from django.db import connection
from django.test import TestCase

from apps.calendario.models import (
    PeriodoEscolar,
    PeriodoFechamento,
    PeriodoFechamentoBimestre,
)
from apps.core.auditoria import UsuarioAuditoria
from apps.core.models import AcaoOutbox, Outbox
from apps.core.excecoes import ErroDominio
from apps.eventos.models import Evento, EventoFechamento
from apps.reaberturas.constants import APLICACAO_SGP, StatusReabertura
from apps.reaberturas.models import FechamentoReabertura, FechamentoReaberturaBimestre
from apps.reaberturas.repository import HorarioLocal
from apps.reaberturas.services import ServicoReabertura
from apps.reaberturas.tests.test_repository import (
    DRE_A,
    DRE_B,
    FUSO,
    UE_A,
    UE_B,
    RepositorioReaberturaBase,
    _local,
)

USUARIO = UsuarioAuditoria(nome="Pessoa de Teste", rf="000123")
OUTRO_USUARIO = UsuarioAuditoria(nome="Outra Pessoa", rf="000456")


class EscritaBase(RepositorioReaberturaBase):
    """Prepara o serviço sobre o repositório de teste."""

    def setUp(self) -> None:
        """Cria o serviço."""
        super().setUp()
        self.servico = ServicoReabertura(self.repositorio)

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

        reabertura = FechamentoReabertura.objects.get(codigo_uuid=detalhe["codigo_uuid"])
        self.assertEqual(reabertura.status, StatusReabertura.APROVADA)
        self.assertEqual(reabertura.aplicacao, APLICACAO_SGP)
        self.assertIs(reabertura.migrado, False)
        self.assertIs(reabertura.excluido, False)
        self.assertEqual(reabertura.dre_id, self.dre_a.id)
        self.assertEqual(reabertura.ue_id, self.ue_a.id)
        self.assertEqual(reabertura.inicio, _local(2026, 7, 4))
        self.assertEqual(reabertura.fim, _local(2026, 9, 14))
        self.assertEqual(reabertura.criado_por, "Pessoa de Teste")
        self.assertEqual(reabertura.criado_rf, "000123")
        self.assertIsNotNone(reabertura.criado_em)
        self.assertIsNone(reabertura.wf_aprovacao_id)
        bimestres = FechamentoReaberturaBimestre.objects.filter(reabertura=reabertura)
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
        casos = (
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
            dre=self.dre_a,
            ue=self.ue_a,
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
        periodo = {"inicio": _local(2026, 8, 10), "fim": _local(2026, 8, 20)}
        self.rede = self._reabertura(**periodo)
        self._reabertura(dre=self.dre_a, **periodo)
        self._reabertura(dre=self.dre_a, ue=self.ue_a, **periodo)

    def test_cruzamentos_sao_recusados_em_cada_escopo(self) -> None:
        """Total, parcial, contida e bordas cruzam, nos três escopos."""
        periodos = (
            (date(2026, 8, 1), date(2026, 8, 31)),
            (date(2026, 8, 15), date(2026, 8, 25)),
            (date(2026, 8, 12), date(2026, 8, 13)),
            (date(2026, 8, 1), date(2026, 8, 10)),
            (date(2026, 8, 20), date(2026, 8, 30)),
        )
        escopos = (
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
        FechamentoReabertura.objects.filter(id=self.rede.id).update(excluido=True)
        casos = (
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
            dre=self.dre_b,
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
        self._reabertura(dre=self.dre_b)
        FechamentoReabertura.objects.filter(dre=self.dre_b).update(inicio=None)

        self.servico.cadastrar(self._dados(dre_codigo=DRE_B), USUARIO)


class AlterarTest(EscritaBase):
    """Confere a alteração."""

    def setUp(self) -> None:
        """Cria uma reabertura de DRE com os bimestres 1 e 2."""
        super().setUp()
        self.reabertura = self._reabertura(
            dre=self.dre_a,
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
        FechamentoReabertura.objects.filter(id=self.reabertura.id).update(status=None)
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
        self.assertEqual(reabertura.ue_id, self.ue_a.id)
        self.assertEqual(reabertura.inicio, _local(2026, 7, 10))
        self.assertEqual(reabertura.fim, _local(2026, 7, 20))
        self.assertEqual(reabertura.status, StatusReabertura.APROVADA)
        self.assertEqual(reabertura.criado_rf, "000123")
        self.assertEqual(reabertura.alterado_por, "Outra Pessoa")
        self.assertEqual(reabertura.alterado_rf, "000456")
        self.assertIsNotNone(reabertura.alterado_em)
        bimestres = FechamentoReaberturaBimestre.objects.filter(reabertura=reabertura)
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
            dre=self.dre_a,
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
            FechamentoReaberturaBimestre.objects.filter(reabertura=reabertura).count(),
            2,
        )


class ExcluirTest(EscritaBase):
    """Confere a exclusão em lote."""

    def test_resultado_por_item(self) -> None:
        """Válida é excluída; inexistente e já excluída são informadas."""
        valida = self._reabertura()
        ja_excluida = self._reabertura(excluido=True)
        inexistente = uuid4()

        resultado = self.servico.excluir(
            [
                valida.codigo_uuid,
                inexistente,
                valida.codigo_uuid,
                ja_excluida.codigo_uuid,
            ],
            OUTRO_USUARIO,
        )

        self.assertEqual(
            resultado,
            [
                {
                    "codigo_uuid": valida.codigo_uuid,
                    "sucesso": True,
                    "codigo": None,
                    "mensagem": "Reabertura excluída com sucesso.",
                },
                {
                    "codigo_uuid": inexistente,
                    "sucesso": False,
                    "codigo": "REABERTURA_NAO_ENCONTRADA",
                    "mensagem": (
                        "Não foi possível localizar esta Reabertura de "
                        "Fechamento."
                    ),
                },
                {
                    "codigo_uuid": ja_excluida.codigo_uuid,
                    "sucesso": False,
                    "codigo": "REABERTURA_NAO_ENCONTRADA",
                    "mensagem": (
                        "Não foi possível localizar esta Reabertura de "
                        "Fechamento."
                    ),
                },
            ],
        )
        excluida = FechamentoReabertura.objects.get(id=valida.id)
        self.assertIs(excluida.excluido, True)
        self.assertEqual(excluida.alterado_rf, "000456")
        bimestres = FechamentoReaberturaBimestre.objects.filter(reabertura=excluida)
        self.assertTrue(bimestres.exists())
        self.assertEqual(
            set(bimestres.values_list("excluido", "alterado_rf")),
            {(True, "000456")},
        )
        self.assertFalse(
            FechamentoReaberturaBimestre.objects.get(
                reabertura=ja_excluida
            ).excluido
        )

    def test_nenhuma_valida(self) -> None:
        """Sem reabertura ativa no lote, nada é excluído."""
        self.assertEqual(
            self._erro(self.servico.excluir, [uuid4()], USUARIO),
            "EXCLUSAO_SEM_REGISTROS",
        )

    def test_aguardando_aprovacao_pode_ser_excluida(self) -> None:
        """A exclusão não depende da situação de aprovação."""
        reabertura = self._reabertura(
            status=StatusReabertura.AGUARDANDO_APROVACAO
        )

        resultado = self.servico.excluir([reabertura.codigo_uuid], USUARIO)

        self.assertTrue(resultado[0]["sucesso"])


class OutboxTest(EscritaBase):
    """Cada linha gravada gera sua mensagem na outbox."""

    TABELA = "fechamento_reabertura"
    TABELA_BIMESTRE = "fechamento_reabertura_bimestre"

    def _mensagens(self) -> list[tuple[str, int, str]]:
        """Lista tabela, id e ação das mensagens, na ordem gravada."""
        return list(
            Outbox.objects.order_by("criado_em", "tabela", "registro_id")
            .values_list("tabela", "registro_id", "acao")
        )

    def test_cadastro_insere_reabertura_e_bimestres(self) -> None:
        """A reabertura e cada bimestre geram uma inserção."""
        detalhe = self.servico.cadastrar(self._dados(), USUARIO)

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

    def test_alteracao_sincroniza_bimestres(self) -> None:
        """Retirado gera exclusão, novo gera inserção e mantido nada."""
        reabertura = self._reabertura(
            dre=self.dre_a,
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
        exclusao = Outbox.objects.get(acao=AcaoOutbox.EXCLUIR)
        self.assertEqual(exclusao.codigo_uuid, retirado.codigo_uuid)
        self.assertEqual(exclusao.payload["bimestre"], 1)
        self.assertIs(exclusao.payload["excluido"], True)

    def test_exclusao_so_das_validas(self) -> None:
        """Só as excluídas e seus bimestres geram mensagem, já excluídos."""
        valida = self._reabertura(bimestres=(1, 2))
        ja_excluida = self._reabertura(excluido=True)

        self.servico.excluir(
            [valida.codigo_uuid, ja_excluida.codigo_uuid, uuid4()],
            OUTRO_USUARIO,
        )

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
        reabertura = self._reabertura(dre=self.dre_a, bimestres=(1, 2))

        self._erro(
            self.servico.cadastrar, self._dados(bimestres=[5]), USUARIO
        )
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
        compilador = FechamentoReabertura.objects.all().query.get_compiler("default")

        sql, parametros = expressao.as_sqlite(compilador, connection)

        self.assertNotIn("timezone", sql.lower())
        self.assertEqual(len(parametros), 1)
