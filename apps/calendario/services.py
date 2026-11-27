"""Regras de negócio do app calendario.

Orquestra os repositórios. Não importa do DRF nem do HTTP do Django.
"""

from collections.abc import Mapping
from uuid import UUID

from django.core.exceptions import ObjectDoesNotExist

from apps.calendario.erros import (
    CODIGO_EXCLUSAO_BLOQUEADA_POR_EVENTOS,
    CODIGO_MODALIDADE_INVALIDA,
    CODIGO_NAO_ENCONTRADO,
    CODIGO_NOME_DUPLICADO,
    MENSAGEM_EXCLUSAO_BLOQUEADA_POR_EVENTOS,
    MENSAGEM_MODALIDADE_NAO_ENCONTRADA,
    MENSAGEM_NAO_ENCONTRADO,
    MENSAGEM_NOME_DUPLICADO,
)
from apps.calendario.exceptions import TipoCalendarioError
from apps.calendario.repository import (
    RepositorioModalidade,
    RepositorioTipoCalendario,
)
from apps.calendario.validators import ValidadorTipoCalendario
from apps.core.auditoria import SISTEMA, UsuarioAuditoria
from apps.core.repository import RespostaPaginada


class ServicoTipoCalendario:
    """Define os casos de uso de tipos de calendário."""

    def __init__(
        self,
        repositorio: RepositorioTipoCalendario | None = None,
        repositorio_modalidade: RepositorioModalidade | None = None,
        validador: ValidadorTipoCalendario | None = None,
    ) -> None:
        """Configura os repositórios usados pelos casos de uso.

        Args:
            repositorio: Persistência dos tipos de calendário.
            repositorio_modalidade: Consulta das modalidades disponíveis.
            validador: Validação dos campos do tipo de calendário.
        """
        self.repositorio = repositorio or RepositorioTipoCalendario()
        self.repositorio_modalidade = (
            repositorio_modalidade or RepositorioModalidade()
        )
        self.validador = validador or ValidadorTipoCalendario()

    def listar(
        self,
        pagina_atual: int,
        tamanho_pagina: int,
    ) -> RespostaPaginada:
        """Lista uma página de tipos de calendário ativos.

        Args:
            pagina_atual: Número da página, iniciado em zero.
            tamanho_pagina: Quantidade máxima de itens da página.

        Returns:
            Página de tipos de calendário e metadados da paginação.

        Raises:
            ValueError: Quando os parâmetros de paginação são negativos.
        """
        return self.repositorio.listar(pagina_atual, tamanho_pagina)

    def inserir(
        self,
        dados: Mapping[str, object],
        usuario: UsuarioAuditoria = SISTEMA,
    ) -> dict[str, object]:
        """Valida e insere um tipo de calendário.

        Args:
            dados: Campos do tipo, com a modalidade representada pelo UUID.
            usuario: Responsável pela criação.

        Returns:
            Tipo de calendário persistido.

        Raises:
            TipoCalendarioError: Quando uma regra de cadastro não é
                atendida.
        """
        modalidade_uuid = self.validador.validar_modalidade_uuid(
            dados.get("modalidade")
        )
        modalidade = self._obter_modalidade(modalidade_uuid)
        dados_persistencia = self.validador.validar(dados, modalidade)

        if self.repositorio.existe_com_nome(dados_persistencia["nome"]):
            raise TipoCalendarioError(
                CODIGO_NOME_DUPLICADO,
                MENSAGEM_NOME_DUPLICADO,
            )

        return self.repositorio.inserir(dados_persistencia, usuario)

    def _obter_modalidade(
        self,
        codigo_uuid: UUID,
    ) -> dict[str, object]:
        """Obtém a modalidade e converte a ausência em erro de domínio.

        Args:
            codigo_uuid: Identificador público da modalidade.

        Returns:
            Dados da modalidade encontrada.

        Raises:
            TipoCalendarioError: Quando a modalidade não existe.
        """
        try:
            return self.repositorio_modalidade.obter_por_uuid(codigo_uuid)
        except ObjectDoesNotExist as erro:
            raise TipoCalendarioError(
                CODIGO_MODALIDADE_INVALIDA,
                MENSAGEM_MODALIDADE_NAO_ENCONTRADA,
            ) from erro

    def obter_por_uuid(
        self,
        codigo_uuid: object,
    ) -> dict[str, object]:
        """Obtém um tipo de calendário ativo pelo identificador.

        Args:
            codigo_uuid: Identificador público do tipo de calendário.

        Returns:
            Dados do tipo de calendário encontrado.

        Raises:
            TipoCalendarioError: Quando o registro não existe ou está
                excluído logicamente.
        """
        codigo_uuid_validado = self.validador.validar_codigo_uuid(codigo_uuid)
        try:
            return self.repositorio.obter_por_uuid(codigo_uuid_validado)
        except ObjectDoesNotExist as erro:
            raise TipoCalendarioError(
                CODIGO_NAO_ENCONTRADO,
                MENSAGEM_NAO_ENCONTRADO,
            ) from erro

    def atualizar(
        self,
        codigo_uuid: object,
        dados: Mapping[str, object],
        usuario: UsuarioAuditoria = SISTEMA,
    ) -> dict[str, object]:
        """Valida e substitui os dados de um tipo de calendário.

        Args:
            codigo_uuid: Identificador público do tipo de calendário.
            dados: Campos destinados à atualização.
            usuario: Responsável pela alteração.

        Returns:
            Tipo de calendário atualizado.

        Raises:
            TipoCalendarioError: Quando o registro não existe, os dados são
                inválidos ou o nome está em uso.
        """
        codigo_uuid_validado = self.validador.validar_codigo_uuid(codigo_uuid)
        registro_atual = self.obter_por_uuid(codigo_uuid_validado)
        possui_eventos = self.repositorio.possui_eventos(codigo_uuid_validado)
        dados_atualizacao = self._preparar_dados_atualizacao(
            dados,
            registro_atual,
            possui_eventos,
        )
        modalidade_uuid = self.validador.validar_modalidade_uuid(
            dados_atualizacao.get("modalidade")
        )
        modalidade = self._obter_modalidade(modalidade_uuid)
        dados_persistencia = self.validador.validar(
            dados_atualizacao,
            modalidade,
        )

        if self.repositorio.existe_com_nome(
            dados_persistencia["nome"],
            codigo_uuid_validado,
        ):
            raise TipoCalendarioError(
                CODIGO_NOME_DUPLICADO,
                MENSAGEM_NOME_DUPLICADO,
            )

        return self.repositorio.atualizar_por_uuid(
            codigo_uuid_validado,
            dados_persistencia,
            usuario,
        )

    @staticmethod
    def _preparar_dados_atualizacao(
        dados: Mapping[str, object],
        registro_atual: Mapping[str, object],
        possui_eventos: bool,
    ) -> dict[str, object]:
        """Mantém campos protegidos quando existem eventos vinculados.

        Args:
            dados: Campos recebidos para atualização.
            registro_atual: Dados persistidos antes da alteração.
            possui_eventos: Indica a existência de eventos vinculados.

        Returns:
            Campos atualizáveis com os valores protegidos preservados.
        """
        dados_atualizacao = dict(dados)
        if possui_eventos:
            dados_atualizacao.update(
                ano_letivo=registro_atual.get("ano_letivo"),
                periodo=registro_atual.get("periodo"),
                modalidade=registro_atual.get("modalidade_codigo_uuid"),
            )
        return dados_atualizacao

    def excluir(
        self,
        codigo_uuid: object,
        usuario: UsuarioAuditoria = SISTEMA,
    ) -> int:
        """Exclui logicamente um tipo de calendário sem eventos.

        Args:
            codigo_uuid: Identificador público do tipo de calendário.
            usuario: Responsável pela exclusão.

        Returns:
            Quantidade de registros excluídos logicamente.

        Raises:
            TipoCalendarioError: Quando o registro não existe ou possui
                eventos, inclusive eventos excluídos logicamente.
        """
        codigo_uuid_validado = self.validador.validar_codigo_uuid(codigo_uuid)
        self.obter_por_uuid(codigo_uuid_validado)
        if self.repositorio.possui_eventos(codigo_uuid_validado):
            raise TipoCalendarioError(
                CODIGO_EXCLUSAO_BLOQUEADA_POR_EVENTOS,
                MENSAGEM_EXCLUSAO_BLOQUEADA_POR_EVENTOS,
            )
        return self.repositorio.excluir_por_uuid(
            codigo_uuid_validado,
            usuario,
        )

    def excluir_por_codigos_uuid(
        self,
        codigos_uuid: list[object],
        usuario: UsuarioAuditoria = SISTEMA,
    ) -> int:
        """Exclui logicamente tipos de calendário sem eventos."""
        codigos_uuid_validados = self.validador.validar_codigos_uuid(
            codigos_uuid
        )
        if self.repositorio.possui_eventos_por_uuids(codigos_uuid_validados):
            raise TipoCalendarioError(
                CODIGO_EXCLUSAO_BLOQUEADA_POR_EVENTOS,
                MENSAGEM_EXCLUSAO_BLOQUEADA_POR_EVENTOS,
            )
        return self.repositorio.excluir_por_uuids(
            codigos_uuid_validados,
            usuario,
        )


class ServicoModalidade:
    """Define os casos de uso de modalidades de ensino."""

    def __init__(
        self,
        repositorio: RepositorioModalidade | None = None,
    ) -> None:
        """Configura o repository de modalidades.

        Args:
            repositorio: Consulta persistente das modalidades disponíveis.
        """
        self.repositorio = repositorio or RepositorioModalidade()

    def listar(
        self,
        pagina_atual: int,
        tamanho_pagina: int,
    ) -> RespostaPaginada:
        """Lista uma página de modalidades de ensino.

        Args:
            pagina_atual: Número da página, iniciado em zero.
            tamanho_pagina: Quantidade máxima de itens da página.

        Returns:
            Página de modalidades e metadados da paginação.

        Raises:
            ValueError: Quando os parâmetros de paginação são negativos.
        """
        return self.repositorio.listar(pagina_atual, tamanho_pagina)
