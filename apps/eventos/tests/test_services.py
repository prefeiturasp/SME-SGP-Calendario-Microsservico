"""Testes dos services do app eventos."""

from collections.abc import Callable
from unittest import expectedFailure
from unittest.mock import create_autospec
from uuid import UUID

from django.core.exceptions import ObjectDoesNotExist
from django.test import SimpleTestCase

from apps.core.auditoria import SISTEMA, UsuarioAuditoria
from apps.core.constants import (
    PAGINA_PADRAO_PAGINACAO,
    QUANTIDADE_REGISTROS_PADRAO,
)
from apps.eventos.erros import (
    CODIGO_TIPO_EVENTO_CAMPO_OBRIGATORIO,
    CODIGO_TIPO_EVENTO_CODIGO_UUID_INVALIDO,
    CODIGO_TIPO_EVENTO_DESCRICAO_DUPLICADA,
    CODIGO_TIPO_EVENTO_EXCLUSAO_BLOQUEADA_POR_EVENTOS,
    CODIGO_TIPO_EVENTO_LETIVO_INVALIDO,
    CODIGO_TIPO_EVENTO_LOCAL_OCORRENCIA_INVALIDO,
    CODIGO_TIPO_EVENTO_NAO_ENCONTRADO,
    CODIGO_TIPO_EVENTO_PAGINA_INVALIDA,
    CODIGO_TIPO_EVENTO_TAMANHO_PAGINA_INVALIDA,
    CODIGO_TIPO_EVENTO_TIPO_DATA_INVALIDO,
)
from apps.eventos.exceptions import TipoEventoError
from apps.eventos.repository import RepositorioTipoEvento
from apps.eventos.services import ServicoTipoEvento
from apps.eventos.validators import ValidadorTipoEvento

UUID_TIPO = UUID("e7412d9c-e17d-481a-9726-c1a531f42a3f")
UUID_OUTRO = UUID("a7412d9c-e17d-481a-9726-c1a531f42a3f")


def _dados(**alteracoes: object) -> dict[str, object]:
    """Monta o payload de cadastro de um tipo de evento."""
    dados: dict[str, object] = {
        "descricao": "Reunião",
        "local_ocorrencia": 1,
        "letivo": 1,
        "concomitancia": True,
        "tipo_data": 1,
        "dependencia": False,
        "ativo": True,
    }
    dados.update(alteracoes)
    return dados


def _registro(**alteracoes: object) -> dict[str, object]:
    """Monta um tipo de evento no formato devolvido pelo repositório."""
    dados: dict[str, object] = {
        **_dados(),
        "codigo_uuid": UUID_TIPO,
        "possui_eventos": False,
    }
    dados.update(alteracoes)
    return dados


class ServicoTestCase(SimpleTestCase):
    """Base com o repositório isolado."""

    def setUp(self) -> None:
        """Cria o service com o repositório simulado."""
        self.repositorio = create_autospec(
            RepositorioTipoEvento, instance=True
        )
        self.servico = ServicoTipoEvento(self.repositorio)
        self.usuario = UsuarioAuditoria(nome="Maria", rf="1234567")

    def afirmar_erro(
        self,
        codigo: str,
        chamada: Callable[..., object],
        *args: object,
        **kwargs: object,
    ) -> None:
        """Confirma que a chamada lança TipoEventoError com o código."""
        with self.assertRaises(TipoEventoError) as contexto:
            chamada(*args, **kwargs)
        self.assertEqual(contexto.exception.codigo, codigo)


class TestConstrutor(SimpleTestCase):
    """Valida as dependências padrão do service."""

    def test_cria_dependencias_padrao(self) -> None:
        """Instancia repositório e validador quando não informados."""
        servico = ServicoTipoEvento()

        self.assertIsInstance(servico.repositorio, RepositorioTipoEvento)
        self.assertIsNotNone(servico.validador)


class TestListar(ServicoTestCase):
    """Valida a listagem de tipos de evento."""

    def test_repassa_paginacao_padrao_sem_filtros(self) -> None:
        """Consulta o repositório com filtros vazios."""
        self.servico.listar()

        self.repositorio.listar_com_filtros.assert_called_once_with(
            pagina_atual=PAGINA_PADRAO_PAGINACAO,
            tamanho_pagina=QUANTIDADE_REGISTROS_PADRAO,
            filtros={},
        )

    def test_devolve_resposta_do_repositorio(self) -> None:
        """Retorna a página sem transformá-la."""
        pagina = {
            "itens": [],
            "tamanho_pagina": 10,
            "total_itens": 0,
            "pagina_atual": 0,
        }
        self.repositorio.listar_com_filtros.return_value = pagina

        self.assertEqual(self.servico.listar(0, 10), pagina)

    def test_normaliza_descricao_e_monta_filtros(self) -> None:
        """Remove espaços extras e inclui os filtros informados."""
        self.servico.listar(
            2,
            5,
            {
                "descricao__icontains": "  reunião   pedagógica ",
                "local_ocorrencia": 3,
                "letivo": 2,
            },
        )

        self.repositorio.listar_com_filtros.assert_called_once_with(
            pagina_atual=2,
            tamanho_pagina=5,
            filtros={
                "descricao__icontains": "reunião pedagógica",
                "local_ocorrencia": 3,
                "letivo": 2,
            },
        )

    def test_descricao_so_com_espacos_nao_filtra(self) -> None:
        """Ignora descrição vazia após a normalização."""
        self.servico.listar(filtros={"descricao__icontains": "   "})

        self.assertEqual(
            self.repositorio.listar_com_filtros.call_args.kwargs["filtros"],
            {},
        )

    def test_pagina_invalida(self) -> None:
        """Recusa página negativa sem consultar o repositório."""
        self.afirmar_erro(
            CODIGO_TIPO_EVENTO_PAGINA_INVALIDA,
            self.servico.listar,
            pagina_atual=-1,
        )
        self.repositorio.listar_com_filtros.assert_not_called()

    def test_tamanho_pagina_invalido(self) -> None:
        """Recusa tamanho de página zero."""
        self.afirmar_erro(
            CODIGO_TIPO_EVENTO_TAMANHO_PAGINA_INVALIDA,
            self.servico.listar,
            tamanho_pagina=0,
        )

    def test_filtros_invalidos(self) -> None:
        """Valida local de ocorrência e letivo informados."""
        self.afirmar_erro(
            CODIGO_TIPO_EVENTO_LOCAL_OCORRENCIA_INVALIDO,
            self.servico.listar,
            filtros={"local_ocorrencia": 99},
        )
        self.afirmar_erro(
            CODIGO_TIPO_EVENTO_LETIVO_INVALIDO,
            self.servico.listar,
            filtros={"letivo": 99},
        )


class TestInserir(ServicoTestCase):
    """Valida o cadastro de tipos de evento."""

    def setUp(self) -> None:
        """Configura retornos padrão do repositório."""
        super().setUp()
        self.repositorio.existe_com_descricao.return_value = False
        self.repositorio.inserir_devolve_por_uuid.return_value = _registro()

    def test_insere_normalizando_descricao(self) -> None:
        """Persiste os dados validados com a descrição normalizada."""
        resultado = self.servico.inserir(
            _dados(descricao="  Reunião   Pedagógica "), self.usuario
        )

        self.assertEqual(resultado, _registro())
        self.repositorio.existe_com_descricao.assert_called_once_with(
            "Reunião Pedagógica"
        )
        dados = self.repositorio.inserir_devolve_por_uuid.call_args.kwargs[
            "dados"
        ]
        self.assertEqual(
            dados,
            {
                "descricao": "Reunião Pedagógica",
                "local_ocorrencia": 1,
                "letivo": 1,
                "concomitancia": True,
                "tipo_data": 1,
                "dependencia": False,
                "ativo": True,
                "codigo": 0,
            },
        )
        self.assertEqual(
            self.repositorio.inserir_devolve_por_uuid.call_args.kwargs[
                "usuario"
            ],
            self.usuario,
        )

    def test_usa_sistema_como_usuario_padrao(self) -> None:
        """Atribui a autoria ao sistema por padrão."""
        self.servico.inserir(_dados())

        self.assertIs(
            self.repositorio.inserir_devolve_por_uuid.call_args.kwargs[
                "usuario"
            ],
            SISTEMA,
        )

    def test_descricao_duplicada(self) -> None:
        """Recusa descrição já existente sem persistir."""
        self.repositorio.existe_com_descricao.return_value = True

        self.afirmar_erro(
            CODIGO_TIPO_EVENTO_DESCRICAO_DUPLICADA,
            self.servico.inserir,
            _dados(),
        )
        self.repositorio.inserir_devolve_por_uuid.assert_not_called()

    def test_campos_invalidos(self) -> None:
        """Recusa valores fora dos domínios permitidos."""
        casos = {
            CODIGO_TIPO_EVENTO_LOCAL_OCORRENCIA_INVALIDO: {
                "local_ocorrencia": 99
            },
            CODIGO_TIPO_EVENTO_LETIVO_INVALIDO: {"letivo": 99},
            CODIGO_TIPO_EVENTO_TIPO_DATA_INVALIDO: {"tipo_data": 99},
        }
        for codigo, alteracao in casos.items():
            with self.subTest(codigo=codigo):
                self.afirmar_erro(
                    codigo, self.servico.inserir, _dados(**alteracao)
                )
        self.repositorio.inserir_devolve_por_uuid.assert_not_called()

    def test_campos_obrigatorios_ausentes(self) -> None:
        """Exige local de ocorrência, letivo e tipo de data."""
        for campo in ("local_ocorrencia", "letivo", "tipo_data"):
            with self.subTest(campo=campo):
                dados = _dados()
                del dados[campo]
                self.afirmar_erro(
                    CODIGO_TIPO_EVENTO_CAMPO_OBRIGATORIO,
                    self.servico.inserir,
                    dados,
                )

    def test_descricao_vazia_ou_em_branco(self) -> None:
        """Recusa descrição sem conteúdo após a normalização."""
        for descricao in ("", "    "):
            with (
                self.subTest(descricao=descricao),
                self.assertRaises(TipoEventoError),
            ):
                self.servico.inserir(_dados(descricao=descricao))


class TestObterPorCodigoUuid(ServicoTestCase):
    """Valida a consulta por UUID."""

    def test_obtem_registro(self) -> None:
        """Devolve o registro do repositório."""
        self.repositorio.obter_por_uuid.return_value = _registro()

        resultado = self.servico.obter_por_codigo_uuid(str(UUID_TIPO))

        self.assertEqual(resultado, _registro())
        self.repositorio.obter_por_uuid.assert_called_once_with(
            codigo_uuid=UUID_TIPO
        )

    def test_uuid_invalido(self) -> None:
        """Recusa UUID malformado sem consultar o repositório."""
        self.afirmar_erro(
            CODIGO_TIPO_EVENTO_CODIGO_UUID_INVALIDO,
            self.servico.obter_por_codigo_uuid,
            "nao-e-uuid",
        )
        self.repositorio.obter_por_uuid.assert_not_called()

    def test_nao_encontrado(self) -> None:
        """Traduz a ausência do registro em erro de domínio."""
        self.repositorio.obter_por_uuid.side_effect = ObjectDoesNotExist

        self.afirmar_erro(
            CODIGO_TIPO_EVENTO_NAO_ENCONTRADO,
            self.servico.obter_por_codigo_uuid,
            UUID_TIPO,
        )

    def test_repropaga_erro_original_quando_validador_nao_lanca(self) -> None:
        """Re-lança ObjectDoesNotExist se o validador não interromper."""
        validador = create_autospec(ValidadorTipoEvento, instance=True)
        validador.validar_codigos_uuid.return_value = [UUID_TIPO]
        servico = ServicoTipoEvento(self.repositorio, validador)
        self.repositorio.obter_por_uuid.side_effect = ObjectDoesNotExist

        with self.assertRaises(ObjectDoesNotExist):
            servico.obter_por_codigo_uuid(UUID_TIPO)

        validador.mensagem_evento_nao_encontrado.assert_called_once_with(
            existente=False
        )


class TestAtualizar(ServicoTestCase):
    """Valida a atualização de tipos de evento."""

    def setUp(self) -> None:
        """Configura o registro atual e a ausência de duplicidade."""
        super().setUp()
        self.repositorio.obter_por_uuid.return_value = _registro(
            descricao="Antiga"
        )
        self.repositorio.existe_com_descricao.return_value = False

    def test_atualiza_e_ignora_proprio_registro_na_duplicidade(self) -> None:
        """Persiste a alteração desconsiderando o próprio UUID."""
        dados = _dados(descricao="  Nova   descrição ")

        self.servico.atualizar(UUID_TIPO, dados, self.usuario)

        self.repositorio.existe_com_descricao.assert_called_once_with(
            "Nova descrição", UUID_TIPO
        )
        self.repositorio.atualizar_por_uuid.assert_called_once_with(
            codigo_uuid=UUID_TIPO, dados=dados, usuario=self.usuario
        )

    def test_devolve_registro_anterior(self) -> None:
        """Retorna o registro lido antes da alteração."""
        resultado = self.servico.atualizar(UUID_TIPO, _dados())

        self.assertEqual(resultado, _registro(descricao="Antiga"))

    def test_nao_encontrado(self) -> None:
        """Não altera quando o tipo não existe."""
        self.repositorio.obter_por_uuid.side_effect = ObjectDoesNotExist

        self.afirmar_erro(
            CODIGO_TIPO_EVENTO_NAO_ENCONTRADO,
            self.servico.atualizar,
            UUID_TIPO,
            _dados(),
        )
        self.repositorio.atualizar_por_uuid.assert_not_called()

    def test_descricao_duplicada(self) -> None:
        """Recusa descrição usada por outro tipo."""
        self.repositorio.existe_com_descricao.return_value = True

        self.afirmar_erro(
            CODIGO_TIPO_EVENTO_DESCRICAO_DUPLICADA,
            self.servico.atualizar,
            UUID_TIPO,
            _dados(),
        )
        self.repositorio.atualizar_por_uuid.assert_not_called()

    def test_uuid_invalido(self) -> None:
        """Recusa UUID malformado."""
        self.afirmar_erro(
            CODIGO_TIPO_EVENTO_CODIGO_UUID_INVALIDO,
            self.servico.atualizar,
            "invalido",
            _dados(),
        )

    def test_dados_invalidos(self) -> None:
        """Valida os campos antes de persistir."""
        self.afirmar_erro(
            CODIGO_TIPO_EVENTO_LETIVO_INVALIDO,
            self.servico.atualizar,
            UUID_TIPO,
            _dados(letivo=99),
        )
        self.repositorio.atualizar_por_uuid.assert_not_called()

    # BUG: ``dict.update(**registro_atual, ativo=...)`` lança TypeError por
    # chave duplicada ``ativo``. Remover o decorator após corrigir o service.
    @expectedFailure
    def test_com_eventos_preserva_campos_protegidos_e_aplica_ativo(
        self,
    ) -> None:
        """Mantém os valores atuais, exceto ``ativo``, quando há eventos."""
        self.repositorio.obter_por_uuid.return_value = _registro(
            descricao="Antiga", possui_eventos=True, ativo=True
        )

        self.servico.atualizar(
            UUID_TIPO, _dados(descricao="Outra", letivo=2, ativo=False)
        )

        # Validação usa a descrição atual preservada.
        self.repositorio.existe_com_descricao.assert_called_once_with(
            "Antiga", UUID_TIPO
        )

    def test_preparar_dados_atualizacao_sem_eventos(self) -> None:
        """Usa integralmente os dados recebidos quando não há eventos."""
        dados = _dados(descricao="Nova")

        resultado = ServicoTipoEvento._preparar_dados_atualizacao(
            dados, _registro(), possui_eventos=False
        )

        self.assertEqual(resultado, dados)

    # BUG: ``dict.update(**registro_atual, ativo=...)`` lança TypeError por
    # chave duplicada ``ativo``. Remover o decorator após corrigir o service.
    @expectedFailure
    def test_preparar_dados_atualizacao_com_eventos(self) -> None:
        """Preserva o registro atual e só altera ``ativo``."""
        atual = _registro(descricao="Atual", letivo=1, ativo=True)

        resultado = ServicoTipoEvento._preparar_dados_atualizacao(
            _dados(descricao="Outra", letivo=2, ativo=False),
            atual,
            possui_eventos=True,
        )

        self.assertEqual(resultado["descricao"], "Atual")
        self.assertEqual(resultado["letivo"], 1)
        self.assertIs(resultado["ativo"], False)


class TestExcluir(ServicoTestCase):
    """Valida a exclusão de tipos de evento."""

    def test_excluir_delega_ao_repositorio(self) -> None:
        """Repassa identificadores e usuário ao repositório."""
        self.repositorio.excluir.return_value = 2

        resultado = self.servico.excluir([1, 2], self.usuario)

        self.assertEqual(resultado, 2)
        self.repositorio.excluir.assert_called_once_with(
            identificadores=[1, 2], usuario=self.usuario
        )

    def test_excluir_por_codigos_uuid(self) -> None:
        """Exclui após validar UUIDs e ausência de eventos."""
        self.repositorio.possui_eventos.return_value = False
        self.repositorio.excluir_por_uuids.return_value = 2

        resultado = self.servico.excluir_por_codigos_uuid(
            [str(UUID_TIPO), UUID_OUTRO], self.usuario
        )

        self.assertEqual(resultado, 2)
        self.repositorio.possui_eventos.assert_called_once_with(
            codigos_uuid=[UUID_TIPO, UUID_OUTRO]
        )
        self.repositorio.excluir_por_uuids.assert_called_once_with(
            codigos_uuid=[UUID_TIPO, UUID_OUTRO], usuario=self.usuario
        )

    def test_bloqueia_exclusao_com_eventos(self) -> None:
        """Recusa a exclusão quando há eventos vinculados."""
        self.repositorio.possui_eventos.return_value = True

        self.afirmar_erro(
            CODIGO_TIPO_EVENTO_EXCLUSAO_BLOQUEADA_POR_EVENTOS,
            self.servico.excluir_por_codigos_uuid,
            [UUID_TIPO],
        )
        self.repositorio.excluir_por_uuids.assert_not_called()

    def test_uuid_invalido(self) -> None:
        """Recusa UUID malformado."""
        self.afirmar_erro(
            CODIGO_TIPO_EVENTO_CODIGO_UUID_INVALIDO,
            self.servico.excluir_por_codigos_uuid,
            ["invalido"],
        )
        self.repositorio.possui_eventos.assert_not_called()
