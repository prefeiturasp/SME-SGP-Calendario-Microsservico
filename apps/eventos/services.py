"""Regras de negócio do app eventos.

Orquestra os repositórios. Não importa do DRF nem do HTTP do Django.
"""

from collections.abc import Mapping, Sequence
from typing import Any

from django.core.exceptions import ObjectDoesNotExist

from apps.core.auditoria import SISTEMA, UsuarioAuditoria
from apps.core.constants import (
    PAGINA_PADRAO_PAGINACAO,
    QUANTIDADE_REGISTROS_PADRAO,
)
from apps.core.repository import RespostaPaginada
from apps.eventos.repository import (
    FiltroListagemTipoEvento,
    ItemTipoEvento,
    RepositorioTipoEvento,
)
from apps.eventos.validators import ValidadorTipoEvento


class ServicoTipoEvento:
    """Define os casos de uso de tipos de evento."""

    def __init__(
        self,
        repositorio: RepositorioTipoEvento | None = None,
        validador: ValidadorTipoEvento | None = None,
    ) -> None:
        """Configura os repositórios usados pelos casos de uso.

        Args:
            repositorio: Persistência dos tipos de calendário.
            validador: Validação dos campos do tipo de calendário.
        """
        self.repositorio = repositorio or RepositorioTipoEvento()
        self.validador = validador or ValidadorTipoEvento()

    @staticmethod
    def _limpa_espacos_em_branco_descricao(descricao: str) -> str:
        """Limpa os espaços em branco da descrição.

        Args:
            descricao: Descrição a ser limpa.

        Returns:
            Descrição sem espaços em branco nas extremidades e sem
                espaços consecutivos entre as palavras.
        """
        return " ".join(descricao.split())

    @staticmethod
    def _preparar_filtros_listagem(
        descricao: str | None, local_ocorrencia: int | None, letivo: int | None
    ) -> FiltroListagemTipoEvento:
        """Prepara os filtros para a listagem de tipos de evento.

        Args:
            descricao: Descrição do tipo de evento.
            local_ocorrencia: Local de ocorrência do tipo de evento.
            letivo: Indicador se o tipo de evento é letivo.

        Returns:
            Filtros preparados para a consulta.
        """
        filtros_preparados: FiltroListagemTipoEvento = {}

        if descricao:
            filtros_preparados["descricao__icontains"] = descricao
        if local_ocorrencia:
            filtros_preparados["local_ocorrencia"] = local_ocorrencia
        if letivo:
            filtros_preparados["letivo"] = letivo

        return filtros_preparados

    def listar(
        self,
        pagina_atual: int = PAGINA_PADRAO_PAGINACAO,
        tamanho_pagina: int = QUANTIDADE_REGISTROS_PADRAO,
        filtros: Mapping[str, Any] = {},
    ) -> RespostaPaginada:
        """Lista uma página de tipos de evento.

        Args:
            pagina_atual: Número da página, iniciado em zero.
            tamanho_pagina: Quantidade máxima de itens da página.
            filtros: Filtros a serem aplicados na consulta.
        """
        descricao: str = self._limpa_espacos_em_branco_descricao(
            filtros.get("descricao__icontains", "")
        )
        local_ocorrencia: int | None = filtros.get("local_ocorrencia", None)
        letivo: int | None = filtros.get("letivo", None)

        self.validador.validar_parametros_listagem(
            pagina_atual=pagina_atual,
            tamanho_pagina=tamanho_pagina,
            descricao=descricao,
            local_ocorrencia=local_ocorrencia,
            letivo=letivo,
        )

        filtros_preparados: FiltroListagemTipoEvento = (
            self._preparar_filtros_listagem(
                descricao=descricao,
                local_ocorrencia=local_ocorrencia,
                letivo=letivo,
            )
        )

        return self.repositorio.listar_com_filtros(
            pagina_atual=pagina_atual,
            tamanho_pagina=tamanho_pagina,
            filtros=filtros_preparados,
        )

    def inserir(
        self,
        dados: Mapping[str, object],
        usuario: UsuarioAuditoria = SISTEMA,
    ) -> ItemTipoEvento:
        """Insere um tipo de evento."""
        dados_tratados = {
            **dados,
            "descricao": self._limpa_espacos_em_branco_descricao(
                str(dados.get("descricao", ""))
            ),
        }
        dados_persistencia = self.validador.validar(dados_tratados)
        existe_duplicacao = self.repositorio.existe_com_descricao(
            self._limpa_espacos_em_branco_descricao(
                dados_persistencia["descricao"]
            )
        )

        self.validador.mensagem_descricao_duplicada(existe_duplicacao)

        return self.repositorio.inserir_devolve_por_uuid(
            dados=dados_persistencia, usuario=usuario
        )

    def obter_por_codigo_uuid(
        self,
        codigo_uuid: object,
    ) -> ItemTipoEvento:
        """Obtém um tipo de evento pelo código UUID."""
        codigo_uuid_validado = self.validador.validar_codigos_uuid(
            [codigo_uuid]
        )

        try:
            return self.repositorio.obter_por_uuid(
                codigo_uuid=codigo_uuid_validado[0]
            )
        except ObjectDoesNotExist:
            self.validador.mensagem_evento_nao_encontrado(existente=False)
            raise

    def atualizar(
        self,
        codigo_uuid: object,
        dados: Mapping[str, object],
        usuario: UsuarioAuditoria = SISTEMA,
    ) -> ItemTipoEvento:
        """Atualiza um tipo de evento."""
        codigo_uuid_validado = self.validador.validar_codigos_uuid(
            [codigo_uuid]
        )
        codigo_uuid_verificado = codigo_uuid_validado[0]
        registro_atual = self.obter_por_codigo_uuid(codigo_uuid_verificado)
        possui_eventos = registro_atual["possui_eventos"]
        dados_atualizacao = self._preparar_dados_atualizacao(
            dados,
            registro_atual,
            possui_eventos,
        )
        dados_tratados = {
            **dados_atualizacao,
            "descricao": self._limpa_espacos_em_branco_descricao(
                str(dados_atualizacao.get("descricao", ""))
            ),
        }
        dados_persistencia = self.validador.validar(dados_tratados)

        if dados_tratados != registro_atual:
            existe_duplicacao = self.repositorio.existe_com_descricao(
                self._limpa_espacos_em_branco_descricao(
                    dados_persistencia["descricao"]
                ),
                codigo_uuid_verificado,
            )

            self.validador.mensagem_descricao_duplicada(existe_duplicacao)

            self.repositorio.atualizar_por_uuid(
                codigo_uuid=codigo_uuid_verificado,
                dados=dados,
                usuario=usuario,
            )

        return registro_atual

    def excluir(
        self,
        identificadores: Sequence[object],
        usuario: UsuarioAuditoria = SISTEMA,
    ) -> int | None:
        """Exclui tipos de evento."""
        return self.repositorio.excluir(
            identificadores=identificadores, usuario=usuario
        )

    def excluir_por_codigos_uuid(
        self,
        codigos_uuid: Sequence[object],
        usuario: UsuarioAuditoria = SISTEMA,
    ) -> int | None:
        """Exclui tipos de evento."""
        codigos_uuid_validados = self.validador.validar_codigos_uuid(
            list(codigos_uuid)
        )

        possui_eventos = self.repositorio.possui_eventos(
            codigos_uuid=codigos_uuid_validados
        )

        self.validador.mensagem_exclusao_bloqueada_por_eventos(possui_eventos)

        return self.repositorio.excluir_por_uuids(
            codigos_uuid=list(codigos_uuid_validados),
            usuario=usuario,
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
            dados_atualizacao = {
                **registro_atual,
                "ativo": dados_atualizacao.get("ativo"),
            }
        return dados_atualizacao
