"""Testes do repository de tipo de feriado."""

from datetime import date
from uuid import uuid4

from django.core.exceptions import ObjectDoesNotExist
from django.test import TestCase

from apps.calendario.constants import AbrangenciaFeriado
from apps.calendario.models import FeriadoCalendario
from apps.calendario.repository import RepositorioFeriadoCalendario
from apps.calendario.tests.cenarios_feriado import (
    criar_feriado,
    vincular_evento,
)
from apps.core.auditoria import UsuarioAuditoria
from apps.core.constants import TipoFeriado
from apps.core.repository import RepositorioBase

USUARIO = UsuarioAuditoria(nome="Maria", rf="1234567")


class RepositorioFeriadoCalendarioTest(TestCase):
    """Valida o acesso ao banco dos tipos de feriado."""

    def setUp(self) -> None:
        """Cria o repository."""
        self.repositorio = RepositorioFeriadoCalendario()

    def test_reutiliza_o_repositorio_base(self) -> None:
        """Herda as operações comuns com o model correto."""
        self.assertIsInstance(self.repositorio, RepositorioBase)
        self.assertIs(self.repositorio.modelo, FeriadoCalendario)

    def test_listar_traz_so_ativos_nao_excluidos_ordenados_por_nome(
        self,
    ) -> None:
        """Inativos e excluídos não aparecem; a ordem é pelo nome."""
        natal = criar_feriado("Natal")
        tiradentes = criar_feriado(
            "Tiradentes", data_feriado=date(1900, 4, 21)
        )
        carnaval = criar_feriado(
            "Carnaval",
            data_feriado=date(2026, 2, 17),
            tipo=TipoFeriado.MOVEL,
        )
        criar_feriado("Inativo", ativo=False)
        criar_feriado("Excluido", excluido=True)

        pagina = self.repositorio.listar(0, 10)

        self.assertEqual(
            [item["codigo_uuid"] for item in pagina["itens"]],
            [carnaval.codigo_uuid, natal.codigo_uuid, tiradentes.codigo_uuid],
        )
        self.assertEqual(pagina["total_itens"], 3)
        self.assertEqual(
            set(pagina["itens"][0]),
            {"codigo_uuid", "nome", "abrangencia", "tipo"},
        )
        self.assertEqual(pagina["itens"][0]["tipo"], TipoFeriado.MOVEL)

    def test_listar_filtra_por_nome_sem_diferenciar_maiusculas(self) -> None:
        """Busca por parte do nome, em maiúsculas ou minúsculas."""
        natal = criar_feriado("Natal")
        criar_feriado("Tiradentes")

        pagina = self.repositorio.listar(0, 10, nome="  NAT ")

        self.assertEqual(
            [item["codigo_uuid"] for item in pagina["itens"]],
            [natal.codigo_uuid],
        )

    def test_listar_combina_filtros(self) -> None:
        """Abrangência e tipo filtram juntos."""
        criar_feriado("Natal")
        municipal = criar_feriado(
            "Aniversario de Sao Paulo",
            abrangencia=AbrangenciaFeriado.MUNICIPAL,
        )
        criar_feriado(
            "Carnaval municipal",
            abrangencia=AbrangenciaFeriado.MUNICIPAL,
            tipo=TipoFeriado.MOVEL,
            data_feriado=date(2026, 2, 17),
        )

        pagina = self.repositorio.listar(
            0,
            10,
            abrangencia=AbrangenciaFeriado.MUNICIPAL,
            tipo=TipoFeriado.FIXO,
        )

        self.assertEqual(
            [item["codigo_uuid"] for item in pagina["itens"]],
            [municipal.codigo_uuid],
        )

    def test_listar_pagina_e_informa_total(self) -> None:
        """Recorta a página pedida e informa o total antes do recorte."""
        for nome in ("A", "B", "C"):
            criar_feriado(nome)

        pagina = self.repositorio.listar(1, 2)

        self.assertEqual([item["nome"] for item in pagina["itens"]], ["C"])
        self.assertEqual(pagina["total_itens"], 3)
        self.assertEqual(pagina["pagina_atual"], 1)
        self.assertEqual(pagina["tamanho_pagina"], 2)

    def test_listar_rejeita_paginacao_negativa(self) -> None:
        """Página ou tamanho negativos são erro de programação."""
        with self.assertRaises(ValueError):
            self.repositorio.listar(-1, 10)
        with self.assertRaises(ValueError):
            self.repositorio.listar(0, -1)

    def test_inserir_gera_codigo_e_devolve_dados_publicos(self) -> None:
        """O cadastro gera o UUID e não expõe a chave primária."""
        criado = self.repositorio.inserir(
            {
                "nome": "Natal",
                "abrangencia": AbrangenciaFeriado.NACIONAL,
                "tipo": TipoFeriado.FIXO,
                "data_feriado": date(1900, 12, 25),
                "ativo": True,
            },
            USUARIO,
        )

        self.assertNotIn("id", criado)
        self.assertIsNotNone(criado["codigo_uuid"])
        self.assertEqual(criado["criado_por"], "Maria")
        self.assertEqual(criado["criado_rf"], "1234567")
        self.assertFalse(criado["possui_eventos"])
        self.assertEqual(criado["data_feriado"], date(1900, 12, 25))

    def test_obter_por_uuid_traz_inativo_e_recusa_excluido(self) -> None:
        """Inativo é consultável; excluído não existe para a API."""
        inativo = criar_feriado("Inativo", ativo=False)
        excluido = criar_feriado("Excluido", excluido=True)

        registro = self.repositorio.obter_por_uuid(inativo.codigo_uuid)

        self.assertFalse(registro["ativo"])
        with self.assertRaises(ObjectDoesNotExist):
            self.repositorio.obter_por_uuid(excluido.codigo_uuid)

    def test_possui_eventos_conta_inclusive_eventos_excluidos(self) -> None:
        """Como no legado, qualquer evento vinculado conta."""
        natal = criar_feriado("Natal")
        vincular_evento(natal, excluido=True)

        registro = self.repositorio.obter_por_uuid(natal.codigo_uuid)

        self.assertTrue(registro["possui_eventos"])

    def test_atualizar_grava_campos_e_autoria_sem_tocar_na_criacao(
        self,
    ) -> None:
        """Só os campos alterados e a autoria da alteração são gravados."""
        natal = criar_feriado("Natal")
        criado_em = FeriadoCalendario.objects.get(pk=natal.pk).criado_em

        alterado = self.repositorio.atualizar_por_uuid(
            natal.codigo_uuid, {"nome": "Natal cristão"}, USUARIO
        )

        self.assertEqual(alterado["nome"], "Natal cristão")
        self.assertEqual(alterado["alterado_por"], "Maria")
        self.assertIsNotNone(alterado["alterado_em"])
        self.assertEqual(alterado["criado_em"], criado_em)

    def test_excluir_por_uuids_marca_so_os_nao_excluidos(self) -> None:
        """Exclusão lógica com a autoria; repetir não conta de novo."""
        natal = criar_feriado("Natal")
        finados = criar_feriado("Finados", excluido=True)

        quantidade = self.repositorio.excluir_por_uuids(
            [natal.codigo_uuid, finados.codigo_uuid], USUARIO
        )

        natal.refresh_from_db()
        self.assertEqual(quantidade, 1)
        self.assertTrue(natal.excluido)
        self.assertEqual(natal.alterado_por, "Maria")

    def test_existe_com_nome_no_fixo_ignora_caixa_espacos_e_excluidos(
        self,
    ) -> None:
        """Fixo repetido é pelo nome; excluído e o próprio não contam."""
        natal = criar_feriado("  Natal ")
        criar_feriado("Finados", excluido=True)

        self.assertTrue(
            self.repositorio.existe_com_nome(" natal ", TipoFeriado.FIXO, 1900)
        )
        self.assertFalse(
            self.repositorio.existe_com_nome("Finados", TipoFeriado.FIXO, 1900)
        )
        self.assertFalse(
            self.repositorio.existe_com_nome(
                "Natal", TipoFeriado.FIXO, 1900, natal.codigo_uuid
            )
        )

    def test_existe_com_nome_no_movel_considera_o_ano(self) -> None:
        """O mesmo móvel pode existir em anos diferentes."""
        criar_feriado(
            "Carnaval",
            data_feriado=date(2026, 2, 17),
            tipo=TipoFeriado.MOVEL,
        )

        self.assertTrue(
            self.repositorio.existe_com_nome(
                "Carnaval", TipoFeriado.MOVEL, 2026
            )
        )
        self.assertFalse(
            self.repositorio.existe_com_nome(
                "Carnaval", TipoFeriado.MOVEL, 2027
            )
        )
        self.assertFalse(
            self.repositorio.existe_com_nome(
                "Carnaval", TipoFeriado.FIXO, 1900
            )
        )

    def test_obter_para_alteracao_traz_nao_excluidos_com_vinculo(
        self,
    ) -> None:
        """Devolve código, nome e vínculo dos existentes, por ordem de id."""
        inativo = criar_feriado("Inativo", ativo=False)
        com_evento = criar_feriado("Com evento")
        excluido = criar_feriado("Excluido", excluido=True)
        vincular_evento(com_evento)

        registros = self.repositorio.obter_para_alteracao(
            [
                com_evento.codigo_uuid,
                inativo.codigo_uuid,
                excluido.codigo_uuid,
                uuid4(),
            ]
        )

        self.assertEqual(
            registros,
            [
                {
                    "codigo_uuid": inativo.codigo_uuid,
                    "nome": "Inativo",
                    "possui_eventos": False,
                },
                {
                    "codigo_uuid": com_evento.codigo_uuid,
                    "nome": "Com evento",
                    "possui_eventos": True,
                },
            ],
        )

    def test_listar_ativos_traz_id_e_campos_de_negocio(self) -> None:
        """Serviço interno: ativos e não excluídos, por data e nome."""
        natal = criar_feriado("Natal")
        tiradentes = criar_feriado(
            "Tiradentes", data_feriado=date(1900, 4, 21)
        )
        criar_feriado("Inativo", ativo=False)
        criar_feriado("Excluido", excluido=True)

        ativos = self.repositorio.listar_ativos()

        self.assertEqual(
            [item["id"] for item in ativos], [tiradentes.pk, natal.pk]
        )
        self.assertEqual(
            ativos[1],
            {
                "id": natal.pk,
                "codigo_uuid": natal.codigo_uuid,
                "nome": "Natal",
                "abrangencia": AbrangenciaFeriado.NACIONAL,
                "tipo": TipoFeriado.FIXO,
                "data_feriado": date(1900, 12, 25),
            },
        )
