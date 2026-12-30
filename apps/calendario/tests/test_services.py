"""Testes dos services do app calendario."""

from datetime import date
from unittest.mock import create_autospec
from uuid import UUID

from django.core.exceptions import ObjectDoesNotExist
from django.test import SimpleTestCase, TestCase

from apps.abrangencia.dominio.abrangencia_vigente import ABRANGENCIA_SME
from apps.calendario.erros import CODIGO_NAO_ENCONTRADO
from apps.calendario.exceptions import TipoCalendarioError
from apps.calendario.repository import (
    RepositorioFeriadoCalendario,
    RepositorioModalidade,
    RepositorioTipoCalendario,
)
from apps.calendario.services import (
    ServicoModalidade,
    ServicoReplicacaoEventosFeriado,
    ServicoTipoCalendario,
)
from apps.core.auditoria import SISTEMA, UsuarioAuditoria
from apps.core.constants import (
    EventoLetivo,
    LocalOcorrencia,
    ModalidadePedagogica,
    TipoFeriado,
)
from apps.eventos.repository import RepositorioEvento, RepositorioTipoEvento
from apps.motor_dias_letivos.services import ServicoVisaoCalendario

UUID_TIPO = UUID("e7412d9c-e17d-481a-9726-c1a531f42a3f")
UUID_MODALIDADE = UUID("a7412d9c-e17d-481a-9726-c1a531f42a3f")
UUID_MODALIDADE_ALTERNATIVA = UUID("b7412d9c-e17d-481a-9726-c1a531f42a3f")


class TestServicoReplicacaoEventosFeriado(TestCase):
    """Valida a replicação interna dos feriados do calendário."""

    def setUp(self) -> None:
        """Configura os repositórios isolados da replicação."""
        self.repositorio_feriado = create_autospec(
            RepositorioFeriadoCalendario,
            instance=True,
        )
        self.repositorio_tipo_evento = create_autospec(
            RepositorioTipoEvento,
            instance=True,
        )
        self.repositorio_evento = create_autospec(
            RepositorioEvento,
            instance=True,
        )
        self.servico = ServicoReplicacaoEventosFeriado(
            self.repositorio_feriado,
            self.repositorio_tipo_evento,
            self.repositorio_evento,
        )
        self.repositorio_feriado.existe_com_nome.return_value = True
        self.repositorio_tipo_evento.obter_feriado_ativo.return_value = {
            "id": 4,
            "letivo": EventoLetivo.NAO,
            "local_ocorrencia": LocalOcorrencia.SME,
        }
        existe_evento = (
            self.repositorio_evento.existe_para_calendario_e_feriado
        )
        existe_evento.return_value = False

    def test_cria_evento_para_feriado_fixo_no_ano_letivo(self) -> None:
        """Converte a data-base fixa e mantém os vínculos do evento."""
        self.repositorio_feriado.listar_aplicaveis_ao_ano.return_value = [
            {
                "id": 8,
                "nome": "Confraternização Universal",
                "data_feriado": date(1900, 1, 1),
                "tipo": TipoFeriado.FIXO,
            }
        ]

        self.servico.replicar(20, 2027)

        dados = self.repositorio_evento.inserir.call_args.args[0]
        self.assertEqual(dados["data_inicio"], date(2027, 1, 1))
        self.assertEqual(dados["data_fim"], date(2027, 1, 1))
        self.assertEqual(dados["feriado_id"], 8)
        self.assertEqual(dados["tipo_calendario_id"], 20)
        self.assertEqual(dados["tipo_evento_id"], 4)
        self.assertEqual(dados["letivo"], str(EventoLetivo.NAO))
        self.assertIsNone(dados["dre_id"])
        self.assertIsNone(dados["ue_id"])
        self.assertEqual(
            self.repositorio_evento.inserir.call_args.args[1], SISTEMA
        )

    def test_persiste_apenas_feriados_moveis_ausentes(self) -> None:
        """Calcula os feriados móveis e reutiliza os existentes."""
        self.repositorio_feriado.existe_com_nome.side_effect = [
            True,
            False,
            True,
        ]
        self.repositorio_feriado.listar_aplicaveis_ao_ano.return_value = []

        self.servico.replicar(20, 2027)

        self.repositorio_feriado.inserir.assert_called_once()
        dados = self.repositorio_feriado.inserir.call_args.args[0]
        self.assertEqual(dados["nome"], "Páscoa")
        self.assertEqual(dados["data_feriado"], date(2027, 3, 28))
        self.assertEqual(dados["tipo"], TipoFeriado.MOVEL)
        self.assertEqual(
            self.repositorio_feriado.inserir.call_args.args[1], SISTEMA
        )

    def test_nao_duplica_evento_existente(self) -> None:
        """Ignora a associação de calendário e feriado já criada."""
        self.repositorio_feriado.listar_aplicaveis_ao_ano.return_value = [
            {
                "id": 8,
                "nome": "Feriado",
                "data_feriado": date(1900, 1, 1),
                "tipo": TipoFeriado.FIXO,
            }
        ]
        existe_evento = (
            self.repositorio_evento.existe_para_calendario_e_feriado
        )
        existe_evento.return_value = True

        self.servico.replicar(20, 2027)

        self.repositorio_evento.inserir.assert_not_called()

    def test_falha_sem_tipo_evento_feriado_ativo(self) -> None:
        """Interrompe a replicação quando falta o tipo exigido."""
        self.repositorio_tipo_evento.obter_feriado_ativo.side_effect = (
            ObjectDoesNotExist
        )

        with self.assertRaises(TipoCalendarioError) as contexto:
            self.servico.replicar(20, 2027)

        self.assertEqual(
            contexto.exception.codigo,
            "TIPO_EVENTO_FERIADO_NAO_ENCONTRADO",
        )
        self.repositorio_evento.inserir.assert_not_called()


class TestServicoTipoCalendarioInserir(SimpleTestCase):
    """Valida as regras de cadastro de tipo de calendário."""

    databases = {"default"}

    def setUp(self) -> None:
        """Configura os repositórios isolados usados pelo service."""
        self.repositorio = create_autospec(
            RepositorioTipoCalendario,
            instance=True,
        )
        self.repositorio_modalidade = create_autospec(
            RepositorioModalidade,
            instance=True,
        )
        self.servico_replicacao = create_autospec(
            ServicoReplicacaoEventosFeriado,
            instance=True,
        )
        self.servico = ServicoTipoCalendario(
            self.repositorio,
            self.repositorio_modalidade,
            servico_replicacao=self.servico_replicacao,
        )
        self.usuario = UsuarioAuditoria(nome="Maria", rf="1234567")
        self.dados = {
            "nome": "Calendário 2027",
            "ano_letivo": 2027,
            "modalidade": UUID_MODALIDADE,
            "periodo": 1,
            "situacao": True,
        }
        self.repositorio.existe_com_nome.return_value = False
        self.repositorio_modalidade.obter_por_uuid.return_value = {
            "id": 10,
            "codigo_uuid": UUID_MODALIDADE,
            "descricao": "Fundamental",
            "exigir_semestre": False,
        }
        self.repositorio.inserir.return_value = {
            "codigo_uuid": UUID_TIPO,
            "modalidade_codigo_uuid": UUID_MODALIDADE,
            "possui_eventos": False,
        }
        self.repositorio.obter_id_por_uuid.return_value = 20

    def test_insere_resolvendo_uuid_da_modalidade(self) -> None:
        """Resolve o UUID da modalidade e normaliza o nome."""
        dados = {**self.dados, "nome": "  Calendário 2027  "}

        resultado = self.servico.inserir(dados, self.usuario)

        self.assertEqual(resultado["codigo_uuid"], UUID_TIPO)
        self.repositorio.inserir.assert_called_once_with(
            {
                "nome": "Calendário 2027",
                "ano_letivo": 2027,
                "periodo": 1,
                "situacao": True,
                "modalidade_id": 10,
                "semestre": None,
            },
            self.usuario,
        )
        self.servico_replicacao.replicar.assert_called_once_with(20, 2027)

    def test_adota_situacao_ativa_quando_omitida(self) -> None:
        """Usa a situação ativa como padrão do cadastro."""
        dados = dict(self.dados)
        dados.pop("situacao")

        self.servico.inserir(dados)

        persistidos = self.repositorio.inserir.call_args.args[0]
        self.assertIs(persistidos["situacao"], True)

    def test_rejeita_nome_duplicado_normalizado(self) -> None:
        """Recusa um nome ativo já existente."""
        self.repositorio.existe_com_nome.return_value = True

        with self.assertRaises(TipoCalendarioError) as contexto:
            self.servico.inserir(self.dados)

        self.assertEqual(
            contexto.exception.codigo,
            "TIPO_CALENDARIO_NOME_DUPLICADO",
        )
        self.repositorio.inserir.assert_not_called()

    def test_rejeita_campos_obrigatorios_ausentes(self) -> None:
        """Recusa cada campo obrigatório quando ausente."""
        for campo in ("nome", "ano_letivo", "modalidade"):
            with self.subTest(campo=campo):
                dados = dict(self.dados)
                dados.pop(campo)
                with self.assertRaises(TipoCalendarioError) as contexto:
                    self.servico.inserir(dados)
                self.assertEqual(
                    contexto.exception.codigo,
                    "TIPO_CALENDARIO_CAMPO_OBRIGATORIO",
                )

    def test_rejeita_nome_invalido(self) -> None:
        """Recusa nome vazio, extenso ou com tipo inválido."""
        for nome in ("   ", "a" * 51, 123):
            with self.subTest(nome=nome):
                with self.assertRaises(TipoCalendarioError) as contexto:
                    self.servico.inserir({**self.dados, "nome": nome})
                self.assertEqual(
                    contexto.exception.codigo,
                    "TIPO_CALENDARIO_NOME_INVALIDO",
                )

    def test_rejeita_periodo_invalido_ou_ausente(self) -> None:
        """Aceita somente os períodos anual e semestral."""
        for periodo in (None, 0, 3, True):
            with self.subTest(periodo=periodo):
                with self.assertRaises(TipoCalendarioError) as contexto:
                    self.servico.inserir({**self.dados, "periodo": periodo})
                self.assertEqual(
                    contexto.exception.codigo,
                    "TIPO_CALENDARIO_PERIODO_INVALIDO",
                )

    def test_rejeita_situacao_invalida(self) -> None:
        """Aceita apenas booleanos para representar Ativo ou Inativo."""
        with self.assertRaises(TipoCalendarioError) as contexto:
            self.servico.inserir({**self.dados, "situacao": 1})

        self.assertEqual(
            contexto.exception.codigo,
            "TIPO_CALENDARIO_SITUACAO_INVALIDA",
        )

    def test_rejeita_modalidade_inexistente(self) -> None:
        """Recusa o UUID de uma modalidade não cadastrada."""
        self.repositorio_modalidade.obter_por_uuid.side_effect = (
            ObjectDoesNotExist
        )

        with self.assertRaises(TipoCalendarioError) as contexto:
            self.servico.inserir(self.dados)

        self.assertEqual(
            contexto.exception.codigo,
            "TIPO_CALENDARIO_MODALIDADE_INVALIDA",
        )

    def test_rejeita_modalidade_sem_uuid_valido(self) -> None:
        """Recusa modalidade que não seja representada por UUID."""
        with self.assertRaises(TipoCalendarioError) as contexto:
            self.servico.inserir({**self.dados, "modalidade": "EJA"})

        self.assertEqual(
            contexto.exception.codigo,
            "TIPO_CALENDARIO_MODALIDADE_INVALIDA",
        )

    def test_exige_semestre_conforme_configuracao_da_modalidade(self) -> None:
        """Recusa a modalidade configurada sem semestre."""
        self.repositorio_modalidade.obter_por_uuid.return_value = {
            "id": 10,
            "codigo_uuid": UUID_MODALIDADE,
            "descricao": "Descrição independente da regra",
            "exigir_semestre": True,
        }

        with self.assertRaises(TipoCalendarioError) as contexto:
            self.servico.inserir(self.dados)

        self.assertEqual(
            contexto.exception.codigo,
            "TIPO_CALENDARIO_SEMESTRE_OBRIGATORIO",
        )

    def test_aceita_semestre_para_eja(self) -> None:
        """Persiste o semestre informado para EJA."""
        self.repositorio_modalidade.obter_por_uuid.return_value = {
            "id": 10,
            "codigo_uuid": UUID_MODALIDADE,
            "descricao": "EJA",
            "exigir_semestre": True,
        }

        self.servico.inserir({**self.dados, "periodo": 2, "semestre": 1})

        persistidos = self.repositorio.inserir.call_args.args[0]
        self.assertEqual(persistidos["semestre"], 1)

    def test_rejeita_semestre_para_outra_modalidade(self) -> None:
        """Recusa semestre para modalidade que não o exige."""
        with self.assertRaises(TipoCalendarioError) as contexto:
            self.servico.inserir({**self.dados, "semestre": 1})

        self.assertEqual(
            contexto.exception.codigo,
            "TIPO_CALENDARIO_SEMESTRE_NAO_PERMITIDO",
        )

    def test_rejeita_periodo_semestral_para_modalidade_anual(self) -> None:
        """Recusa calendário semestral para Fundamental, Médio e Infantil."""
        with self.assertRaises(TipoCalendarioError) as contexto:
            self.servico.inserir({**self.dados, "periodo": 2})

        self.assertEqual(
            contexto.exception.codigo,
            "TIPO_CALENDARIO_PERIODO_INCOMPATIVEL_MODALIDADE",
        )
        self.repositorio.inserir.assert_not_called()

    def test_rejeita_periodo_anual_para_modalidade_semestral(self) -> None:
        """Recusa calendário anual para modalidade que exige semestre."""
        self.repositorio_modalidade.obter_por_uuid.return_value = {
            "id": 10,
            "codigo_uuid": UUID_MODALIDADE,
            "descricao": "EJA",
            "exigir_semestre": True,
        }

        with self.assertRaises(TipoCalendarioError) as contexto:
            self.servico.inserir({**self.dados, "semestre": 1})

        self.assertEqual(
            contexto.exception.codigo,
            "TIPO_CALENDARIO_PERIODO_INCOMPATIVEL_MODALIDADE",
        )
        self.repositorio.inserir.assert_not_called()


class TestServicoTipoCalendarioConsulta(SimpleTestCase):
    """Valida listagem e consulta de tipos de calendário."""

    def setUp(self) -> None:
        """Configura os repositórios isolados usados pelo service."""
        self.repositorio = create_autospec(
            RepositorioTipoCalendario,
            instance=True,
        )
        self.servico = ServicoTipoCalendario(repositorio=self.repositorio)

    def test_listar_delega_paginacao_ao_repositorio(self) -> None:
        """Retorna a página produzida pelo repository."""
        pagina = {
            "itens": [{"codigo_uuid": UUID_TIPO}],
            "tamanho_pagina": 10,
            "total_itens": 1,
            "pagina_atual": 0,
        }
        self.repositorio.listar.return_value = pagina

        resultado = self.servico.listar(0, 10)

        self.assertEqual(resultado, pagina)
        self.repositorio.listar.assert_called_once_with(0, 10)

    def test_listar_por_filtros_delega_ao_repositorio(self) -> None:
        """Delega os filtros sem alterar a listagem existente."""
        pagina = {
            "itens": [{"codigo_uuid": UUID_TIPO}],
            "tamanho_pagina": 10,
            "total_itens": 1,
            "pagina_atual": 0,
        }
        self.repositorio.listar_por_filtros.return_value = pagina

        resultado = self.servico.listar_por_filtros(
            0,
            10,
            2026,
            1,
            [UUID_MODALIDADE, UUID_MODALIDADE_ALTERNATIVA],
            "EJA",
        )

        self.assertEqual(resultado, pagina)
        self.repositorio.listar_por_filtros.assert_called_once_with(
            0,
            10,
            2026,
            1,
            [UUID_MODALIDADE, UUID_MODALIDADE_ALTERNATIVA],
            "EJA",
        )

    def test_listar_por_abrangencia_delega_modalidades_por_ano(self) -> None:
        """Mantém a associação entre ano e modalidades no repository."""
        pagina = {
            "itens": [],
            "tamanho_pagina": 10,
            "total_itens": 0,
            "pagina_atual": 0,
        }
        modalidades_por_ano = {
            2026: [UUID_MODALIDADE],
            2025: [UUID_MODALIDADE_ALTERNATIVA],
        }
        self.repositorio.listar_por_abrangencia.return_value = pagina

        resultado = self.servico.listar_por_abrangencia(
            0, 10, modalidades_por_ano, 1, "Anual"
        )

        self.assertEqual(resultado, pagina)
        self.repositorio.listar_por_abrangencia.assert_called_once_with(
            0, 10, modalidades_por_ano, 1, "Anual", False
        )

    def test_obter_por_uuid_retorna_registro_encontrado(self) -> None:
        """Retorna o tipo de calendário ativo encontrado."""
        self.repositorio.obter_por_uuid.return_value = {
            "codigo_uuid": UUID_TIPO,
            "nome": "Calendário 2027",
        }

        resultado = self.servico.obter_por_uuid(UUID_TIPO)

        self.assertEqual(resultado["codigo_uuid"], UUID_TIPO)
        self.repositorio.obter_por_uuid.assert_called_once_with(UUID_TIPO)

    def test_obter_por_uuid_converte_ausencia_em_erro_de_dominio(self) -> None:
        """Informa código estável quando o registro não existe."""
        self.repositorio.obter_por_uuid.side_effect = ObjectDoesNotExist

        with self.assertRaises(TipoCalendarioError) as contexto:
            self.servico.obter_por_uuid(UUID_TIPO)

        self.assertEqual(
            contexto.exception.codigo,
            "TIPO_CALENDARIO_NAO_ENCONTRADO",
        )

    def test_obter_por_uuid_rejeita_identificador_invalido(self) -> None:
        """Recusa identificador que não representa um UUID."""
        with self.assertRaises(TipoCalendarioError) as contexto:
            self.servico.obter_por_uuid("identificador-invalido")

        self.assertEqual(
            contexto.exception.codigo,
            "TIPO_CALENDARIO_UUID_INVALIDO",
        )
        self.repositorio.obter_por_uuid.assert_not_called()


class TestServicoTipoCalendarioDiasLetivos(SimpleTestCase):
    """Valida a consulta do total de dias letivos."""

    def setUp(self) -> None:
        """Isola o repository e a leitura da visão."""
        self.repositorio = create_autospec(
            RepositorioTipoCalendario, instance=True
        )
        self.servico_visao = create_autospec(
            ServicoVisaoCalendario, instance=True
        )
        self.servico = ServicoTipoCalendario(
            repositorio=self.repositorio, servico_visao=self.servico_visao
        )

    def test_consulta_a_visao_pelo_id_do_calendario(self) -> None:
        """Converte o código UUID no id e devolve o total da visão."""
        self.repositorio.obter_id_por_uuid.return_value = 95
        total = {"dias": 198, "esta_abaixo_permitido": True}
        self.servico_visao.consultar_dias_letivos.return_value = total

        resultado = self.servico.consultar_dias_letivos(
            UUID_TIPO, ABRANGENCIA_SME, "108100", "019715"
        )

        self.assertEqual(resultado, total)
        self.servico_visao.consultar_dias_letivos.assert_called_once_with(
            95, ABRANGENCIA_SME, "108100", "019715"
        )

    def test_calendario_inexistente(self) -> None:
        """Recusa código de calendário inexistente ou excluído."""
        self.repositorio.obter_id_por_uuid.side_effect = ObjectDoesNotExist

        with self.assertRaises(TipoCalendarioError) as contexto:
            self.servico.consultar_dias_letivos(UUID_TIPO, ABRANGENCIA_SME)

        self.assertEqual(contexto.exception.codigo, CODIGO_NAO_ENCONTRADO)
        self.servico_visao.consultar_dias_letivos.assert_not_called()


class TestServicoTipoCalendarioAtualizar(SimpleTestCase):
    """Valida as regras de substituição de tipo de calendário."""

    def setUp(self) -> None:
        """Configura dependências e dados completos do PUT."""
        self.repositorio = create_autospec(
            RepositorioTipoCalendario,
            instance=True,
        )
        self.repositorio_modalidade = create_autospec(
            RepositorioModalidade,
            instance=True,
        )
        self.servico = ServicoTipoCalendario(
            repositorio=self.repositorio,
            repositorio_modalidade=self.repositorio_modalidade,
        )
        self.usuario = UsuarioAuditoria(nome="Maria", rf="1234567")
        self.dados = {
            "nome": "Calendário atualizado",
            "ano_letivo": 2027,
            "modalidade": UUID_MODALIDADE,
            "periodo": 1,
            "situacao": False,
            "campo_indevido": "ignorado",
        }
        self.registro_atual = {
            "codigo_uuid": UUID_TIPO,
            "nome": "Calendário 2027",
            "ano_letivo": 2027,
            "modalidade_codigo_uuid": UUID_MODALIDADE,
            "periodo": 1,
            "situacao": True,
            "semestre": None,
        }
        self.repositorio.obter_por_uuid.return_value = self.registro_atual
        self.repositorio_modalidade.obter_por_uuid.return_value = {
            "id": 10,
            "codigo_uuid": UUID_MODALIDADE,
            "descricao": "Fundamental",
            "exigir_semestre": False,
        }
        self.repositorio.existe_com_nome.return_value = False
        self.repositorio.possui_eventos.return_value = False
        self.repositorio.atualizar_por_uuid.return_value = {
            "codigo_uuid": UUID_TIPO
        }

    def test_atualiza_somente_campos_permitidos(self) -> None:
        """Descarta campos fora da lista branca produzida pelo validator."""
        resultado = self.servico.atualizar(
            UUID_TIPO,
            self.dados,
            self.usuario,
        )

        self.assertEqual(resultado, {"codigo_uuid": UUID_TIPO})
        self.repositorio.atualizar_por_uuid.assert_called_once_with(
            UUID_TIPO,
            {
                "nome": "Calendário atualizado",
                "ano_letivo": 2027,
                "periodo": 1,
                "situacao": False,
                "modalidade_id": 10,
                "semestre": None,
            },
            self.usuario,
        )

    def test_atualiza_campos_permitidos_quando_possui_eventos(self) -> None:
        """Permite nome e situação sem mudar os campos bloqueados."""
        self.repositorio.possui_eventos.return_value = True

        self.servico.atualizar(UUID_TIPO, self.dados, self.usuario)

        self.repositorio.atualizar_por_uuid.assert_called_once()

    def test_atualiza_semestre_quando_possui_eventos(self) -> None:
        """Permite alterar semestre sem mudar modalidade, ano ou período."""
        self.registro_atual.update(
            modalidade_codigo_uuid=UUID_MODALIDADE_ALTERNATIVA,
            periodo=2,
            semestre=1,
        )
        self.repositorio_modalidade.obter_por_uuid.return_value = {
            "id": 20,
            "codigo_uuid": UUID_MODALIDADE_ALTERNATIVA,
            "descricao": "EJA",
            "exigir_semestre": True,
        }
        self.repositorio.possui_eventos.return_value = True
        dados = {
            **self.dados,
            "modalidade": UUID_MODALIDADE_ALTERNATIVA,
            "periodo": 2,
            "semestre": 2,
        }

        self.servico.atualizar(UUID_TIPO, dados)

        persistidos = self.repositorio.atualizar_por_uuid.call_args.args[1]
        self.assertEqual(persistidos["semestre"], 2)

    def test_atualiza_campos_restritos_quando_nao_possui_eventos(self) -> None:
        """Permite alterar ano quando não existe evento vinculado."""
        dados = {**self.dados, "ano_letivo": 2028}

        self.servico.atualizar(UUID_TIPO, dados)

        persistidos = self.repositorio.atualizar_por_uuid.call_args.args[1]
        self.assertEqual(persistidos["ano_letivo"], 2028)

    def test_rejeita_periodo_incompativel_na_atualizacao(self) -> None:
        """Aplica a regra da modalidade também na edição sem eventos."""
        with self.assertRaises(TipoCalendarioError) as contexto:
            self.servico.atualizar(
                UUID_TIPO,
                {**self.dados, "periodo": 2},
            )

        self.assertEqual(
            contexto.exception.codigo,
            "TIPO_CALENDARIO_PERIODO_INCOMPATIVEL_MODALIDADE",
        )
        self.repositorio.atualizar_por_uuid.assert_not_called()

    def test_ignora_campos_restritos_quando_possui_eventos(self) -> None:
        """Mantém ano, período e modalidade atuais quando há eventos."""
        self.repositorio.possui_eventos.return_value = True
        alteracoes = {
            "ano_letivo": 2028,
            "periodo": 2,
            "modalidade": "modalidade-ignorada",
        }

        for campo, valor in alteracoes.items():
            with self.subTest(campo=campo):
                dados = {**self.dados, campo: valor}

                self.servico.atualizar(UUID_TIPO, dados)

                persistidos = (
                    self.repositorio.atualizar_por_uuid.call_args.args[1]
                )
                self.assertEqual(persistidos["ano_letivo"], 2027)
                self.assertEqual(persistidos["periodo"], 1)
                self.assertEqual(persistidos["modalidade_id"], 10)

    def test_rejeita_nome_duplicado_desconsiderando_proprio_uuid(self) -> None:
        """Verifica duplicidade sem comparar o registro em edição."""
        self.repositorio.existe_com_nome.return_value = True

        with self.assertRaises(TipoCalendarioError) as contexto:
            self.servico.atualizar(UUID_TIPO, self.dados)

        self.assertEqual(
            contexto.exception.codigo,
            "TIPO_CALENDARIO_NOME_DUPLICADO",
        )
        self.repositorio.existe_com_nome.assert_called_once_with(
            "Calendário atualizado",
            UUID_TIPO,
        )
        self.repositorio.atualizar_por_uuid.assert_not_called()

    def test_rejeita_put_incompleto(self) -> None:
        """Aplica as validações obrigatórias ao corpo completo."""
        dados = dict(self.dados)
        dados.pop("ano_letivo")

        with self.assertRaises(TipoCalendarioError) as contexto:
            self.servico.atualizar(UUID_TIPO, dados)

        self.assertEqual(
            contexto.exception.codigo,
            "TIPO_CALENDARIO_CAMPO_OBRIGATORIO",
        )


class TestServicoTipoCalendarioExcluirPorCodigosUuid(SimpleTestCase):
    """Valida a exclusão em lote de tipos de calendário."""

    def setUp(self) -> None:
        """Configura os repositories isolados usados na exclusão."""
        self.repositorio = create_autospec(
            RepositorioTipoCalendario,
            instance=True,
        )
        self.servico = ServicoTipoCalendario(repositorio=self.repositorio)

    def test_exclui_lista_de_tipos_sem_eventos(self) -> None:
        """Delega a exclusão dos UUIDs validados ao repository."""
        usuario = UsuarioAuditoria(nome="Maria", rf="1234567")
        self.repositorio.possui_eventos_por_uuids.return_value = False
        self.repositorio.excluir_por_uuids.return_value = 1

        resultado = self.servico.excluir_por_codigos_uuid(
            [str(UUID_TIPO)], usuario
        )

        self.assertEqual(resultado, 1)
        self.repositorio.excluir_por_uuids.assert_called_once_with(
            [UUID_TIPO], usuario
        )

    def test_bloqueia_lista_quando_algum_tipo_possui_eventos(self) -> None:
        """Recusa todo o lote diante de qualquer evento vinculado."""
        self.repositorio.possui_eventos_por_uuids.return_value = True

        with self.assertRaises(TipoCalendarioError):
            self.servico.excluir_por_codigos_uuid([UUID_TIPO])

        self.repositorio.excluir_por_uuids.assert_not_called()


class TestServicoModalidade(SimpleTestCase):
    """Valida a listagem de modalidades de ensino."""

    def test_listar_delega_paginacao_ao_repository(self) -> None:
        """Retorna a página produzida pelo repository de modalidades."""
        repositorio = create_autospec(RepositorioModalidade, instance=True)
        pagina = {
            "itens": [
                {
                    "codigo_uuid": UUID_MODALIDADE,
                    "descricao": "Fundamental",
                }
            ],
            "tamanho_pagina": 10,
            "total_itens": 1,
            "pagina_atual": 0,
        }
        repositorio.listar.return_value = pagina

        resultado = ServicoModalidade(repositorio).listar(0, 10)

        self.assertEqual(resultado, pagina)
        repositorio.listar.assert_called_once_with(0, 10)

    def test_lista_por_modalidades_pedagogicas(self) -> None:
        """Converte enums, elimina repetições e delega a consulta."""
        repositorio = create_autospec(RepositorioModalidade, instance=True)
        modalidades = [{"id": 1, "descricao": "Fundamental/Médio"}]
        repositorio.listar_por_modalidades_pedagogicas.return_value = (
            modalidades
        )

        resultado = ServicoModalidade(
            repositorio
        ).listar_por_modalidades_pedagogicas(
            [
                ModalidadePedagogica.ENSINO_MEDIO,
                ModalidadePedagogica.ENSINO_FUNDAMENTAL,
                ModalidadePedagogica.ENSINO_MEDIO,
            ]
        )

        self.assertEqual(resultado, modalidades)
        repositorio.listar_por_modalidades_pedagogicas.assert_called_once_with(
            [5, 6]
        )

    def test_lista_vazia_sem_consultar_modalidades(self) -> None:
        """Devolve vazio sem acessar o banco quando não há códigos."""
        repositorio = create_autospec(RepositorioModalidade, instance=True)
        repositorio.listar_por_modalidades_pedagogicas.return_value = []

        resultado = ServicoModalidade(
            repositorio
        ).listar_por_modalidades_pedagogicas([])

        self.assertEqual(resultado, [])
        repositorio.listar_por_modalidades_pedagogicas.assert_called_once_with(
            []
        )
