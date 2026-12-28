"""Testes dos serializers do app eventos."""

from datetime import UTC, date, datetime
from uuid import UUID

from django.test import SimpleTestCase

from apps.core.constants import (
    PAGINA_PADRAO_PAGINACAO,
    QUANTIDADE_REGISTROS_MAXIMO,
    QUANTIDADE_REGISTROS_PADRAO,
)
from apps.eventos.constants import TAMANHO_MAXIMO_NOME
from apps.eventos.serializers import (
    EventoDetalheSerializer,
    EventoEntradaSerializer,
    EventoPaginadoSerializer,
    ExclusaoEventosSerializer,
    FiltroEventoSerializer,
)

CODIGO_CALENDARIO = UUID("00000000-0000-4000-8000-000000000011")
CODIGO_FERIADO = UUID("00000000-0000-4000-8000-000000000021")


class FiltroEventoSerializerTest(SimpleTestCase):
    """Confere a validação dos filtros da lista."""

    def _validar(self, **dados: object) -> FiltroEventoSerializer:
        serializer = FiltroEventoSerializer(data=dados)
        serializer.is_valid()
        return serializer

    def test_so_o_calendario_e_obrigatorio(self) -> None:
        """Sem calendário é erro; só com ele valem os padrões."""
        self.assertEqual(set(self._validar().errors), {"tipo_calendario_uuid"})

        serializer = self._validar(tipo_calendario_id="3")

        self.assertEqual(serializer.errors, {})
        self.assertEqual(
            serializer.validated_data,
            {
                "tipo_calendario_id": 3,
                "pagina_atual": PAGINA_PADRAO_PAGINACAO,
                "tamanho_pagina": QUANTIDADE_REGISTROS_PADRAO,
            },
        )

    def test_converte_tipos(self) -> None:
        """Datas e indicador chegam convertidos."""
        serializer = self._validar(
            tipo_calendario_id=1,
            data_inicio="2026-03-01",
            data_fim="2026-03-31",
            eh_eventos_toda_rede="true",
        )

        self.assertEqual(
            serializer.validated_data["data_inicio"], date(2026, 3, 1)
        )
        self.assertTrue(serializer.validated_data["eh_eventos_toda_rede"])

    def test_paginacao_fora_dos_limites(self) -> None:
        """Página menor que 1 e tamanho fora dos limites são recusados."""
        for pagina in (0, -1):
            self.assertIn(
                "pagina_atual",
                self._validar(
                    tipo_calendario_id=1, pagina_atual=pagina
                ).errors,
            )
        for tamanho in (0, QUANTIDADE_REGISTROS_MAXIMO + 1):
            self.assertIn(
                "tamanho_pagina",
                self._validar(
                    tipo_calendario_id=1, tamanho_pagina=tamanho
                ).errors,
            )

    def test_data_final_antes_da_inicial(self) -> None:
        """Período invertido é recusado, no campo da data final."""
        serializer = self._validar(
            tipo_calendario_id=1,
            data_inicio="2026-03-10",
            data_fim="2026-03-09",
        )

        self.assertEqual(set(serializer.errors), {"data_fim"})

    def test_periodo_com_um_so_limite_e_aceito(self) -> None:
        """Um limite sem o outro não é comparado."""
        serializer = self._validar(tipo_calendario_id=1, data_fim="2026-03-09")

        self.assertEqual(serializer.errors, {})


class EventoEntradaSerializerTest(SimpleTestCase):
    """Confere a validação do cadastro e da alteração."""

    def _dados(self, **alteracoes: object) -> dict[str, object]:
        dados = {
            "tipo_calendario_id": 1,
            "tipo_evento_id": 2,
            "nome": "Evento de teste",
            "data_inicio": "2026-03-10",
        }
        dados.update(alteracoes)
        return dados

    def test_dados_minimos_recebem_os_padroes(self) -> None:
        """Só com os obrigatórios, bimestre e confirmação têm padrão."""
        serializer = EventoEntradaSerializer(data=self._dados())

        self.assertTrue(serializer.is_valid(), serializer.errors)
        self.assertEqual(serializer.validated_data["bimestre"], [])
        self.assertFalse(serializer.validated_data["data_confirmada"])
        self.assertEqual(
            serializer.validated_data["data_inicio"], date(2026, 3, 10)
        )

    def test_campos_obrigatorios(self) -> None:
        """Sem os obrigatórios, cada um aparece no erro."""
        serializer = EventoEntradaSerializer(data={})

        self.assertFalse(serializer.is_valid())
        self.assertEqual(
            set(serializer.errors),
            {"tipo_evento_id", "nome", "data_inicio"},
        )

    def test_calendario_obrigatorio_pela_chave_ou_pelo_codigo(self) -> None:
        """Sem chave e sem código UUID, o calendário é cobrado."""
        dados = self._dados()
        del dados["tipo_calendario_id"]

        sem_calendario = EventoEntradaSerializer(data=dados)
        pelo_codigo = EventoEntradaSerializer(
            data={**dados, "tipo_calendario_uuid": str(CODIGO_CALENDARIO)}
        )

        self.assertFalse(sem_calendario.is_valid())
        self.assertEqual(set(sem_calendario.errors), {"tipo_calendario_uuid"})
        self.assertTrue(pelo_codigo.is_valid(), pelo_codigo.errors)
        self.assertEqual(
            pelo_codigo.validated_data["tipo_calendario_uuid"],
            CODIGO_CALENDARIO,
        )

    def test_feriado_pelo_codigo_uuid(self) -> None:
        """O feriado pode vir pelo código UUID."""
        serializer = EventoEntradaSerializer(
            data=self._dados(feriado_uuid=str(CODIGO_FERIADO))
        )

        self.assertTrue(serializer.is_valid(), serializer.errors)
        self.assertEqual(
            serializer.validated_data["feriado_uuid"], CODIGO_FERIADO
        )

    def test_copia_pelo_codigo_uuid_do_destino(self) -> None:
        """O destino da cópia vem pela chave ou pelo código UUID."""
        com_codigo = EventoEntradaSerializer(
            data=self._dados(
                tipos_calendario_para_copiar=[
                    {"tipo_calendario_uuid": str(CODIGO_CALENDARIO)}
                ]
            )
        )
        sem_destino = EventoEntradaSerializer(
            data=self._dados(
                tipos_calendario_para_copiar=[{"nome_calendario": "X"}]
            )
        )

        self.assertTrue(com_codigo.is_valid(), com_codigo.errors)
        self.assertFalse(sem_destino.is_valid())
        self.assertIn("tipos_calendario_para_copiar", sem_destino.errors)

    def test_aceita_campos_opcionais_vazios(self) -> None:
        """Descrição, DRE, UE, letivo e feriado aceitam vazio ou nulo."""
        serializer = EventoEntradaSerializer(
            data=self._dados(
                descricao="",
                dre_id="",
                ue_id=None,
                letivo=None,
                feriado_id=None,
                data_fim=None,
            )
        )

        self.assertTrue(serializer.is_valid(), serializer.errors)

    def test_tamanhos_e_faixas(self) -> None:
        """Nome longo e letivo fora da faixa são recusados."""
        serializer = EventoEntradaSerializer(
            data=self._dados(nome="a" * (TAMANHO_MAXIMO_NOME + 1), letivo=5)
        )

        self.assertFalse(serializer.is_valid())
        self.assertEqual(set(serializer.errors), {"nome", "letivo"})

    def test_alterar_a_serie_e_falso_por_padrao(self) -> None:
        """Sem pedir, a série não é alterada."""
        serializer = EventoEntradaSerializer(data=self._dados())

        self.assertTrue(serializer.is_valid(), serializer.errors)
        self.assertFalse(
            serializer.validated_data["alterar_a_recorrencia_completa"]
        )

    def test_repeticao_e_copia_tem_padroes(self) -> None:
        """Sem informar, o evento não se repete nem é copiado."""
        serializer = EventoEntradaSerializer(data=self._dados())

        self.assertTrue(serializer.is_valid(), serializer.errors)
        self.assertNotIn("recorrencia_eventos", serializer.validated_data)
        self.assertEqual(
            serializer.validated_data["tipos_calendario_para_copiar"], []
        )

    def test_aceita_repeticao_e_copia(self) -> None:
        """Repetição e destinos chegam convertidos."""
        serializer = EventoEntradaSerializer(
            data=self._dados(
                recorrencia_eventos={
                    "data_inicio": "2026-03-10",
                    "padrao": "1",
                    "dias_da_semana": ["2", 4],
                },
                tipos_calendario_para_copiar=[{"tipo_calendario_id": 2}],
            )
        )

        self.assertTrue(serializer.is_valid(), serializer.errors)
        repeticao = serializer.validated_data["recorrencia_eventos"]
        self.assertEqual(repeticao["padrao"], 1)
        self.assertEqual(repeticao["dias_da_semana"], [2, 4])
        self.assertEqual(repeticao["repete_a_cada"], 1)
        self.assertEqual(
            serializer.validated_data["tipos_calendario_para_copiar"],
            [{"tipo_calendario_id": 2, "nome_calendario": ""}],
        )

    def test_repeticao_invalida(self) -> None:
        """Padrão desconhecido, dia fora da faixa e período invertido."""
        casos = {
            "padrao": {"data_inicio": "2026-03-10", "padrao": 9},
            "dias_da_semana": {
                "data_inicio": "2026-03-10",
                "padrao": 1,
                "dias_da_semana": [7],
            },
            "data_fim": {
                "data_inicio": "2026-03-10",
                "data_fim": "2026-03-09",
                "padrao": 1,
            },
        }
        for campo, repeticao in casos.items():
            with self.subTest(campo):
                serializer = EventoEntradaSerializer(
                    data=self._dados(recorrencia_eventos=repeticao)
                )

                self.assertFalse(serializer.is_valid())
                self.assertIn(campo, serializer.errors["recorrencia_eventos"])

    def test_data_com_horario_e_recusada(self) -> None:
        """Só data, sem horário, é aceita."""
        serializer = EventoEntradaSerializer(
            data=self._dados(data_inicio="2026-03-10T03:00:00.000Z")
        )

        self.assertFalse(serializer.is_valid())
        self.assertIn("data_inicio", serializer.errors)


class ExclusaoEventosSerializerTest(SimpleTestCase):
    """Confere a validação da lista de exclusão."""

    def test_lista_vazia_ou_ausente_e_recusada(self) -> None:
        """É preciso informar ao menos um código UUID."""
        invalidos: tuple[dict[str, list[str]], ...] = (
            {},
            {"codigos_uuid": []},
            {"codigos_uuid": ["abc"]},
        )
        for dados in invalidos:
            with self.subTest(dados=dados):
                self.assertFalse(
                    ExclusaoEventosSerializer(data=dados).is_valid()
                )

    def test_aceita_lista_de_uuids(self) -> None:
        """Códigos UUID válidos passam."""
        serializer = ExclusaoEventosSerializer(
            data={
                "codigos_uuid": [
                    "00000000-0000-0000-0000-000000000001",
                    "00000000-0000-0000-0000-000000000002",
                ]
            }
        )

        self.assertTrue(serializer.is_valid())
        self.assertEqual(
            serializer.validated_data["codigos_uuid"],
            [
                UUID("00000000-0000-0000-0000-000000000001"),
                UUID("00000000-0000-0000-0000-000000000002"),
            ],
        )


class SaidaTest(SimpleTestCase):
    """Confere o formato das respostas."""

    def test_pagina_de_eventos(self) -> None:
        """A lista traz o tipo agrupado e os metadados da página."""
        criado = datetime(2026, 3, 1, 9, tzinfo=UTC)
        item = {
            "id": 1,
            "codigo_uuid": UUID("00000000-0000-0000-0000-000000000005"),
            "tipo_calendario_id": 1,
            "tipo_calendario_uuid": CODIGO_CALENDARIO,
            "nome": "Evento",
            "pode_excluir": True,
            "pode_alterar_excluir_por_perfil_abrangencia": True,
            "tipo_evento": {"id": 2, "descricao": "Tipo"},
            "dre_id": None,
            "ue_id": None,
            "descricao_dre_ue": None,
            "status": 1,
            "criado_por": "Fulano de Tal",
            "criado_rf": "0000001",
            "criado_em": criado,
            "data_inicio": date(2026, 3, 10),
            "data_fim": date(2026, 3, 10),
        }

        dados = EventoPaginadoSerializer(
            {
                "itens": [item],
                "tamanho_pagina": 10,
                "total_itens": 1,
                "pagina_atual": 1,
            }
        ).data

        self.assertEqual(dados["itens"][0]["tipo_evento"]["descricao"], "Tipo")
        self.assertEqual(dados["itens"][0]["data_inicio"], "2026-03-10")
        self.assertEqual(
            dados["itens"][0]["codigo_uuid"],
            "00000000-0000-0000-0000-000000000005",
        )
        self.assertEqual(
            dados["itens"][0]["tipo_calendario_uuid"], str(CODIGO_CALENDARIO)
        )
        self.assertEqual(dados["total_itens"], 1)

    def test_detalhe_do_evento(self) -> None:
        """O detalhe traz os bimestres e o código UUID, sem campos internos."""
        evento = {
            "id": 1,
            "nome": "Evento",
            "descricao": None,
            "data_inicio": date(2026, 3, 10),
            "data_fim": date(2026, 3, 10),
            "letivo": 2,
            "pode_alterar": True,
            "pode_excluir": True,
            "pode_alterar_excluir_por_perfil_abrangencia": True,
            "recorrencia_eventos": None,
            "feriado_id": None,
            "feriado_uuid": None,
            "tipo_calendario_id": 1,
            "tipo_calendario_uuid": CODIGO_CALENDARIO,
            "tipo_evento_id": 2,
            "dre_id": None,
            "ue_id": None,
            "evento_pai_id": None,
            "status": 1,
            "bimestre": [1, 2],
            "criado_em": datetime(2026, 3, 1, 9, tzinfo=UTC),
            "criado_por": "Fulano de Tal",
            "criado_rf": "0000001",
            "alterado_em": None,
            "alterado_por": None,
            "alterado_rf": None,
            "migrado": False,
            "codigo_uuid": UUID("00000000-0000-0000-0000-000000000005"),
        }

        dados = EventoDetalheSerializer(evento).data

        self.assertEqual(dados["bimestre"], [1, 2])
        self.assertEqual(dados["letivo"], 2)
        self.assertTrue(dados["pode_alterar"])
        self.assertIsNone(dados["recorrencia_eventos"])
        self.assertNotIn("migrado", dados)
        self.assertEqual(dados["tipo_calendario_uuid"], str(CODIGO_CALENDARIO))
        self.assertIsNone(dados["feriado_uuid"])
        self.assertEqual(
            dados["codigo_uuid"], "00000000-0000-0000-0000-000000000005"
        )
