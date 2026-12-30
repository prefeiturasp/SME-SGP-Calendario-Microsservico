"""Testes do serviço que traduz o nível de acesso vigente do MS."""

import json
from unittest.mock import MagicMock, call
from uuid import UUID

import httpx
from django.test import SimpleTestCase, override_settings

from apps.abrangencia.client import ClienteAbrangencia
from apps.abrangencia.constants import (
    CODIGO_ABRANGENCIA_INDISPONIVEL,
    CODIGO_FORA_DA_ABRANGENCIA,
    MENSAGEM_ABRANGENCIA_INDISPONIVEL,
    MENSAGEM_TIPO_CALENDARIO_FORA_DA_ABRANGENCIA,
    TipoNivelAcesso,
)
from apps.abrangencia.dominio.abrangencia_vigente import AbrangenciaVigente
from apps.abrangencia.services import ServicoAbrangencia
from apps.calendario.services import ServicoModalidade, ServicoTipoCalendario
from apps.core.auditoria import UsuarioAuditoria
from apps.core.constants import ModalidadePedagogica
from apps.core.excecoes import ErroDominio

LOGIN = "1234567"
PERFIL = UUID("40e1e074-37d6-e911-abd6-f81654fe895d")
UUID_MODALIDADE = UUID("a7412d9c-e17d-481a-9726-c1a531f42a3f")
PEDIDO = httpx.Request("GET", "https://abrangencia.teste/usuarios")
SEM_CORPO = object()


def erro_http(status: int, corpo: object = SEM_CORPO) -> httpx.HTTPStatusError:
    """Monta o erro que o SDK retorna numa resposta 4xx ou 5xx.

    Args:
        status: Status HTTP da resposta.
        corpo: Corpo JSON da resposta; sem ele, a resposta vem vazia.
    """
    if corpo is SEM_CORPO:
        resposta = httpx.Response(status, request=PEDIDO)
    else:
        resposta = httpx.Response(status, json=corpo, request=PEDIDO)
    return httpx.HTTPStatusError("erro", request=PEDIDO, response=resposta)


class ServicoAbrangenciaTest(SimpleTestCase):
    """Tradução das respostas do MS para o domínio."""

    def consultar(self, resposta: object) -> AbrangenciaVigente:
        """Consulta com um cliente falso que devolve ou retorna a resposta.

        Args:
            resposta: Corpo devolvido ou exceção retornada pelo cliente.
        """
        cliente = MagicMock(spec=ClienteAbrangencia)
        if isinstance(resposta, Exception):
            cliente.buscar_nivel_acesso_vigente.side_effect = resposta
        else:
            cliente.buscar_nivel_acesso_vigente.return_value = resposta
        abrangencia = ServicoAbrangencia(cliente).obter_vigente(LOGIN, PERFIL)
        cliente.buscar_nivel_acesso_vigente.assert_called_once_with(
            LOGIN, PERFIL
        )
        return abrangencia

    def assert_indisponivel(self, resposta: object) -> None:
        """Confere que a resposta vira o erro de abrangência indisponível.

        Args:
            resposta: Corpo devolvido ou exceção retornada pelo cliente.
        """
        with self.assertRaises(ErroDominio) as erro:
            self.consultar(resposta)
        self.assertEqual(
            erro.exception.codigo, CODIGO_ABRANGENCIA_INDISPONIVEL
        )
        self.assertEqual(
            erro.exception.mensagem, MENSAGEM_ABRANGENCIA_INDISPONIVEL
        )

    def test_monta_a_abrangencia_da_resposta_valida(self) -> None:
        """Devolve o nível, as DREs e os pares de UE da resposta."""
        abrangencia = self.consultar(
            {
                "tipo": 2,
                "dres": ["108100"],
                "ues": [{"dre_codigo": "108200", "ue_codigo": "094765"}],
            }
        )
        self.assertEqual(
            abrangencia,
            AbrangenciaVigente(
                TipoNivelAcesso.DRE,
                frozenset({"108100"}),
                frozenset({("108200", "094765")}),
            ),
        )

    def test_404_com_texto_nega_permissao(self) -> None:
        """Repassa ao usuário o texto do MS como permissão negada."""
        texto = "O login não possui este perfil."
        with self.assertRaises(ErroDominio) as erro:
            self.consultar(erro_http(404, texto))
        self.assertEqual(erro.exception.codigo, CODIGO_FORA_DA_ABRANGENCIA)
        self.assertEqual(erro.exception.mensagem, texto)

    def test_404_sem_texto_fica_indisponivel(self) -> None:
        """Trata 404 sem corpo, com objeto ou com texto vazio como falha."""
        for corpo in (SEM_CORPO, {"detail": "x"}, ""):
            with self.subTest(corpo=corpo):
                self.assert_indisponivel(erro_http(404, corpo))

    def test_falhas_do_ms_ficam_indisponiveis(self) -> None:
        """Trata outros status, erro de rede e circuito aberto como falha."""
        for falha in (
            erro_http(400, "x"),
            erro_http(500),
            httpx.ConnectTimeout("tempo esgotado"),
            httpx.ConnectError("circuito aberto"),
        ):
            with self.subTest(falha=type(falha).__name__):
                self.assert_indisponivel(falha)

    def test_resposta_que_nao_e_json_fica_indisponivel(self) -> None:
        """Avisa no log quando o corpo da resposta 200 não é JSON."""
        with self.assertLogs("apps.abrangencia.services", "WARNING"):
            self.assert_indisponivel(json.JSONDecodeError("x", "<html>", 0))

    def test_resposta_recusada_fica_indisponivel(self) -> None:
        """Avisa no log os campos recusados, sem o login."""
        with self.assertLogs("apps.abrangencia.services", "WARNING") as logs:
            self.assert_indisponivel({"tipo": 4, "dres": [], "ues": []})
        self.assertIn("tipo", logs.output[0])
        self.assertNotIn(LOGIN, logs.output[0])

    @override_settings(
        APIS_EXTERNAS={"abrangencia": {"URL": "", "API_KEY": ""}}
    )
    def test_sem_configuracao_falha_so_na_consulta(self) -> None:
        """Cria o serviço sem cliente e só falha ao consultar."""
        servico = ServicoAbrangencia()
        with (
            self.assertLogs("apps.abrangencia.client", "WARNING"),
            self.assertRaises(ErroDominio) as erro,
        ):
            servico.obter_vigente(LOGIN, PERFIL)
        self.assertEqual(
            erro.exception.codigo, CODIGO_ABRANGENCIA_INDISPONIVEL
        )


class ConsultasAbrangenciaTest(SimpleTestCase):
    """Consultas usadas pelos filtros do Calendário."""

    def setUp(self) -> None:
        """Cria o serviço com um client isolado."""
        self.cliente = MagicMock(spec=ClienteAbrangencia)
        self.servico = ServicoAbrangencia(self.cliente)

    def test_lista_anos_letivos_e_repassa_filtros(self) -> None:
        """Valida os anos e repassa histórico e ano mínimo."""
        self.cliente.buscar_anos_letivos.return_value = [2026, 2025]

        resultado = self.servico.listar_anos_letivos(LOGIN, PERFIL, True, 2025)

        self.assertEqual(resultado, [2026, 2025])
        self.cliente.buscar_anos_letivos.assert_called_once_with(
            LOGIN, PERFIL, True, 2025
        )

    def test_lista_modalidades_preserva_contrato(self) -> None:
        """Mantém descrição e identificador das modalidades."""
        resposta = [{"descricao": "Fundamental", "id": 5}]
        self.cliente.buscar_modalidades.return_value = resposta

        resultado = self.servico.listar_modalidades(LOGIN, PERFIL, 2026)

        self.assertEqual(resultado, resposta)

    def test_lista_dres_preserva_contrato(self) -> None:
        """Mantém os campos completos das DREs."""
        resposta = [
            {
                "abreviacao": "DRE JT",
                "codigo": "108100",
                "nome": "DRE JAÇANÃ TREMEMBÉ",
                "id": 1,
            }
        ]
        self.cliente.buscar_dres.return_value = resposta

        resultado = self.servico.listar_dres(LOGIN, PERFIL)

        self.assertEqual(resultado, resposta)

    def test_lista_ues_preserva_campos_camel_case(self) -> None:
        """Mantém os campos camelCase consumidos pelo frontend."""
        resposta = [
            {
                "codigo": "094765",
                "nomeSimples": "UE TESTE",
                "tipoEscola": 1,
                "id": 10,
                "nome": "EMEF UE TESTE",
                "ehInfantil": False,
            }
        ]
        self.cliente.buscar_ues.return_value = resposta

        resultado = self.servico.listar_ues(LOGIN, PERFIL, "108100")

        self.assertEqual(resultado, resposta)

    def test_sem_conteudo_vira_lista_vazia(self) -> None:
        """Converte a ausência de conteúdo em coleção vazia."""
        self.cliente.buscar_dres.return_value = None

        self.assertEqual(self.servico.listar_dres(LOGIN, PERFIL), [])

    def test_resposta_invalida_fica_indisponivel(self) -> None:
        """Recusa uma UE sem todos os campos obrigatórios."""
        self.cliente.buscar_ues.return_value = [{"codigo": "094765"}]

        with (
            self.assertLogs("apps.abrangencia.services", "WARNING"),
            self.assertRaises(ErroDominio) as erro,
        ):
            self.servico.listar_ues(LOGIN, PERFIL, "108100")

        self.assertEqual(
            erro.exception.codigo, CODIGO_ABRANGENCIA_INDISPONIVEL
        )


class TiposCalendarioAbrangenciaTest(SimpleTestCase):
    """Composição dos tipos de calendário permitidos ao perfil."""

    def setUp(self) -> None:
        """Configura os services isolados usados na composição."""
        self.cliente = MagicMock(spec=ClienteAbrangencia)
        self.modalidades = MagicMock(spec=ServicoModalidade)
        self.tipos_calendario = MagicMock(spec=ServicoTipoCalendario)
        self.servico = ServicoAbrangencia(
            self.cliente,
            self.modalidades,
            self.tipos_calendario,
        )
        self.usuario = UsuarioAuditoria("Maria", LOGIN, PERFIL)
        self.cliente.buscar_nivel_acesso_vigente.return_value = {
            "tipo": TipoNivelAcesso.UE,
            "dres": [],
            "ues": [],
        }

    def test_combina_modalidades_da_abrangencia_com_tipos_locais(self) -> None:
        """Resolve modalidades locais antes de consultar os calendários."""
        self.cliente.buscar_modalidades.side_effect = [
            [{"descricao": "Fundamental", "id": 5}],
            [
                {"descricao": "Fundamental", "id": 5},
                {"descricao": "Médio", "id": 6},
            ],
        ]
        self.modalidades.listar_por_modalidades_pedagogicas.return_value = [
            {"codigo_uuid": UUID_MODALIDADE}
        ]
        pagina = {
            "itens": [],
            "tamanho_pagina": 10,
            "total_itens": 0,
            "pagina_atual": 0,
        }
        self.tipos_calendario.listar_por_abrangencia.return_value = pagina

        resultado = self.servico.listar_tipos_calendario(
            self.usuario,
            2026,
            0,
            10,
            periodo=1,
            nome="Anual",
        )

        self.assertEqual(resultado, pagina)
        self.assertEqual(
            self.cliente.buscar_modalidades.call_args_list,
            [
                call(LOGIN, PERFIL, 2026, False, False),
                call(LOGIN, PERFIL, 2026, True, False),
            ],
        )
        self.modalidades.listar_por_modalidades_pedagogicas.assert_called_once_with(
            [
                ModalidadePedagogica.ENSINO_FUNDAMENTAL,
                ModalidadePedagogica.ENSINO_MEDIO,
            ]
        )
        self.tipos_calendario.listar_por_abrangencia.assert_called_once_with(
            0,
            10,
            {2026: (UUID_MODALIDADE,)},
            1,
            "Anual",
            incluir_ano_letivo_no_nome=True,
        )

    def test_lista_modalidades_locais_do_ano(self) -> None:
        """Junta atuais e históricas e devolve as modalidades locais."""
        self.cliente.buscar_modalidades.side_effect = [
            [{"descricao": "EJA", "id": 3}],
            [
                {"descricao": "EJA", "id": 3},
                {"descricao": "CIEJA", "id": 4},
            ],
        ]
        locais = [{"id": 2, "codigo_uuid": UUID_MODALIDADE}]
        self.modalidades.listar_por_modalidades_pedagogicas.return_value = (
            locais
        )

        resultado = self.servico.listar_modalidades_de_calendario(
            LOGIN, PERFIL, 2025
        )

        self.assertEqual(resultado, locais)
        self.assertEqual(
            self.cliente.buscar_modalidades.call_args_list,
            [
                call(LOGIN, PERFIL, 2025, False, False),
                call(LOGIN, PERFIL, 2025, True, False),
            ],
        )
        self.modalidades.listar_por_modalidades_pedagogicas.assert_called_once_with(
            [
                ModalidadePedagogica.EDUCACAO_DE_JOVENS_E_ADULTOS,
                ModalidadePedagogica.CIEJA,
            ]
        )
        self.cliente.buscar_nivel_acesso_vigente.assert_not_called()

    def test_restringe_a_modalidade_solicitada(self) -> None:
        """Mantém a modalidade solicitada somente quando ela é permitida."""
        self.cliente.buscar_modalidades.return_value = [
            {"descricao": "Fundamental", "id": 5},
            {"descricao": "Médio", "id": 6},
        ]
        self.modalidades.listar_por_modalidades_pedagogicas.return_value = []

        self.servico.listar_tipos_calendario(
            self.usuario,
            2026,
            0,
            10,
            modalidade=ModalidadePedagogica.ENSINO_MEDIO,
        )

        self.modalidades.listar_por_modalidades_pedagogicas.assert_called_once_with(
            [ModalidadePedagogica.ENSINO_MEDIO]
        )

    def test_sem_ano_une_anos_atuais_e_historicos(self) -> None:
        """Deduplica anos e monta as modalidades permitidas em cada um."""
        self.cliente.buscar_anos_letivos.side_effect = [
            [2026, 2025],
            [2025, 2024],
        ]
        self.cliente.buscar_modalidades.return_value = [
            {"descricao": "Fundamental", "id": 5}
        ]
        self.modalidades.listar_por_modalidades_pedagogicas.return_value = [
            {"codigo_uuid": UUID_MODALIDADE}
        ]

        self.servico.listar_tipos_calendario(self.usuario, None, 0, 10)

        self.assertEqual(
            self.cliente.buscar_anos_letivos.call_args_list,
            [
                call(LOGIN, PERFIL, False, None),
                call(LOGIN, PERFIL, True, None),
            ],
        )
        self.tipos_calendario.listar_por_abrangencia.assert_called_once_with(
            0,
            10,
            {
                2026: (UUID_MODALIDADE,),
                2025: (UUID_MODALIDADE,),
                2024: (UUID_MODALIDADE,),
            },
            None,
            None,
            incluir_ano_letivo_no_nome=True,
        )

    def test_sme_busca_calendarios_sem_restricao_de_abrangencia(self) -> None:
        """Consulta calendários diretamente para perfil de nível SME."""
        self.cliente.buscar_nivel_acesso_vigente.return_value = {
            "tipo": TipoNivelAcesso.SME,
            "dres": [],
            "ues": [],
        }
        pagina = {
            "itens": [],
            "tamanho_pagina": 10,
            "total_itens": 0,
            "pagina_atual": 0,
        }
        self.tipos_calendario.listar_por_busca.return_value = pagina

        resultado = self.servico.listar_tipos_calendario(
            self.usuario, None, 0, 10, nome="anual"
        )

        self.assertEqual(resultado, pagina)
        self.tipos_calendario.listar_por_busca.assert_called_once_with(
            0,
            10,
            None,
            None,
            None,
            "anual",
            incluir_ano_letivo_no_nome=True,
        )
        self.cliente.buscar_anos_letivos.assert_not_called()
        self.cliente.buscar_modalidades.assert_not_called()

    def test_dre_mantem_filtro_de_modalidade_na_busca_direta(self) -> None:
        """Resolve o filtro local sem restringi-lo pela abrangência da DRE."""
        self.cliente.buscar_nivel_acesso_vigente.return_value = {
            "tipo": TipoNivelAcesso.DRE,
            "dres": ["DRE-1"],
            "ues": [],
        }
        self.modalidades.listar_por_modalidades_pedagogicas.return_value = [
            {"codigo_uuid": UUID_MODALIDADE}
        ]

        self.servico.listar_tipos_calendario(
            self.usuario,
            2026,
            0,
            10,
            ModalidadePedagogica.ENSINO_FUNDAMENTAL,
            1,
            "anual",
        )

        self.modalidades.listar_por_modalidades_pedagogicas.assert_called_once_with(
            [ModalidadePedagogica.ENSINO_FUNDAMENTAL]
        )
        self.tipos_calendario.listar_por_busca.assert_called_once_with(
            0,
            10,
            2026,
            1,
            (UUID_MODALIDADE,),
            "anual",
            incluir_ano_letivo_no_nome=True,
        )

    def test_sme_e_dre_podem_acessar_tipo_calendario(self) -> None:
        """Mantém para SME e DRE o acesso amplo adotado na listagem."""
        for nivel in (TipoNivelAcesso.SME, TipoNivelAcesso.DRE):
            with self.subTest(nivel=nivel):
                self.cliente.buscar_nivel_acesso_vigente.return_value = {
                    "tipo": nivel,
                    "dres": ["DRE-1"] if nivel == TipoNivelAcesso.DRE else [],
                    "ues": [],
                }
                self.servico.conferir_tipo_calendario(
                    self.usuario, 2026, UUID_MODALIDADE
                )
        self.cliente.buscar_modalidades.assert_not_called()

    def test_ue_pode_acessar_modalidade_atual_ou_historica(self) -> None:
        """Autoriza o calendário quando a modalidade pertence à UE."""
        self.cliente.buscar_modalidades.side_effect = [
            [],
            [{"descricao": "Fundamental", "id": 5}],
        ]
        self.modalidades.listar_por_modalidades_pedagogicas.return_value = [
            {"codigo_uuid": UUID_MODALIDADE}
        ]

        self.servico.conferir_tipo_calendario(
            self.usuario, 2026, UUID_MODALIDADE
        )

        self.modalidades.listar_por_modalidades_pedagogicas.assert_called_once_with(
            [ModalidadePedagogica.ENSINO_FUNDAMENTAL]
        )

    def test_ue_nao_pode_acessar_modalidade_fora_da_abrangencia(self) -> None:
        """Nega um calendário cuja modalidade não pertence à UE."""
        self.cliente.buscar_modalidades.return_value = []
        self.modalidades.listar_por_modalidades_pedagogicas.return_value = []

        with self.assertRaises(ErroDominio) as erro:
            self.servico.conferir_tipo_calendario(
                self.usuario, 2026, UUID_MODALIDADE
            )

        self.assertEqual(erro.exception.codigo, CODIGO_FORA_DA_ABRANGENCIA)
        self.assertEqual(
            erro.exception.mensagem,
            MENSAGEM_TIPO_CALENDARIO_FORA_DA_ABRANGENCIA,
        )

    def test_tipo_calendario_exige_perfil_ativo(self) -> None:
        """Nega a operação quando o token não informa o perfil."""
        usuario = UsuarioAuditoria("Maria", LOGIN)

        with self.assertRaises(ErroDominio) as erro:
            self.servico.conferir_tipo_calendario(
                usuario, 2026, UUID_MODALIDADE
            )

        self.assertEqual(erro.exception.codigo, CODIGO_FORA_DA_ABRANGENCIA)
        self.cliente.buscar_nivel_acesso_vigente.assert_not_called()
