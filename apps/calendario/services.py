"""Regras de negócio do app calendario.

Orquestra os repositórios. Não importa do DRF nem do HTTP do Django.
"""

from collections.abc import Mapping, Sequence
from dataclasses import asdict
from datetime import date, datetime
from typing import cast
from uuid import UUID

from django.core.exceptions import ObjectDoesNotExist
from django.db import transaction

from apps.calendario.erros import (
    BIMESTRES_INVALIDOS,
    CODIGO_EXCLUSAO_BLOQUEADA_POR_EVENTOS,
    CODIGO_MODALIDADE_INVALIDA,
    CODIGO_NAO_ENCONTRADO,
    CODIGO_NOME_DUPLICADO,
    MENSAGEM_EXCLUSAO_BLOQUEADA_POR_EVENTOS,
    MENSAGEM_MODALIDADE_NAO_ENCONTRADA,
    MENSAGEM_NAO_ENCONTRADO,
    MENSAGEM_NOME_DUPLICADO,
    PERIODOS_JA_CADASTRADOS,
    PERIODOS_NAO_CADASTRADOS,
)
from apps.calendario.exceptions import PeriodoEscolarError, TipoCalendarioError
from apps.calendario.repository import (
    RepositorioModalidade,
    RepositorioPeriodoEscolar,
    RepositorioTipoCalendario,
)
from apps.calendario.validacao_periodos_escolares import (
    ValidadorPeriodoEscolar,
)
from apps.calendario.validators import ValidadorTipoCalendario
from apps.core.auditoria import SISTEMA, UsuarioAuditoria
from apps.core.repository import RespostaPaginada
from apps.motor_dias_letivos.dominio.dados_calendario import Bimestre, Escopo
from apps.motor_dias_letivos.dominio.politicas_calendario import obter_politica
from apps.motor_dias_letivos.services import registrar_mudanca_no_calendario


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


class ServicoPeriodoEscolar:
    """Consulta, cadastro e alteração dos bimestres de um calendário."""

    def __init__(
        self, repositorio: RepositorioPeriodoEscolar | None = None
    ) -> None:
        """Define o repositório de períodos escolares."""
        self.repositorio = repositorio or RepositorioPeriodoEscolar()

    def _obter_calendario(
        self, codigo_uuid: UUID, *, bloquear: bool = False
    ) -> dict[str, object]:
        """Busca o calendário e trata o caso de não existir."""
        try:
            return self.repositorio.obter_calendario(
                codigo_uuid, bloquear=bloquear
            )
        except ObjectDoesNotExist as erro:
            raise PeriodoEscolarError(
                CODIGO_NAO_ENCONTRADO, MENSAGEM_NAO_ENCONTRADO
            ) from erro

    def consultar(self, codigo_uuid: UUID) -> dict[str, object]:
        """Consulta os bimestres, com datas nulas quando não há cadastro."""
        calendario = self._obter_calendario(codigo_uuid)
        registros = self.repositorio.listar(cast(int, calendario["id"]))
        return self._formatar(calendario, registros)

    def obter_bimestres(self, codigo_uuid: UUID) -> tuple[Bimestre, ...]:
        """Retorna os bimestres cadastrados para uso por outros serviços."""
        calendario = self._obter_calendario(codigo_uuid)
        registros = self.repositorio.listar(cast(int, calendario["id"]))
        return tuple(
            Bimestre(
                cast(int, item["bimestre"]),
                self._data(item["periodo_inicio"]),
                self._data(item["periodo_fim"]),
            )
            for item in registros
        )

    def cadastrar(
        self,
        codigo_uuid: UUID,
        bimestres: Sequence[Bimestre],
        usuario: UsuarioAuditoria,
    ) -> dict[str, object]:
        """Cadastra todos os bimestres do calendário."""
        return self._salvar(codigo_uuid, bimestres, usuario, alterar=False)

    def alterar(
        self,
        codigo_uuid: UUID,
        bimestres: Sequence[Bimestre],
        usuario: UsuarioAuditoria,
    ) -> dict[str, object]:
        """Atualiza as datas dos bimestres cadastrados."""
        return self._salvar(codigo_uuid, bimestres, usuario, alterar=True)

    def _salvar(
        self,
        codigo_uuid: UUID,
        bimestres: Sequence[Bimestre],
        usuario: UsuarioAuditoria,
        *,
        alterar: bool,
    ) -> dict[str, object]:
        """Valida e salva os bimestres em uma única transação.

        O bloqueio do calendário impede dois cadastros simultâneos.
        """
        with transaction.atomic():
            calendario = self._obter_calendario(codigo_uuid, bloquear=True)
            tipo_id = cast(int, calendario["id"])
            politica = obter_politica(cast(int, calendario["periodo"]))
            ordenados = sorted(bimestres, key=lambda item: item.numero)
            violacoes = ValidadorPeriodoEscolar().validar(
                politica, ordenados, cast(int, calendario["ano_letivo"])
            )
            if violacoes:
                raise PeriodoEscolarError(
                    BIMESTRES_INVALIDOS,
                    "Os períodos escolares informados são inválidos.",
                    detalhes=[asdict(item) for item in violacoes],
                )
            existentes = self.repositorio.listar(tipo_id)
            if existentes and not alterar:
                raise PeriodoEscolarError(
                    PERIODOS_JA_CADASTRADOS,
                    "Já existem períodos escolares para este calendário.",
                )
            if alterar and not existentes:
                raise PeriodoEscolarError(
                    PERIODOS_NAO_CADASTRADOS,
                    "Não existem períodos escolares para alterar.",
                )
            if alterar and (
                len(existentes) != politica.quantidade_bimestres
                or {item["bimestre"] for item in existentes}
                != {item.numero for item in ordenados}
            ):
                raise PeriodoEscolarError(
                    "PERIODOS_ESCOLARES_INCONSISTENTES",
                    "O conjunto persistido de bimestres está incompleto "
                    "ou duplicado e precisa ser regularizado.",
                )
            self.repositorio.salvar(
                tipo_id, ordenados, usuario, alterar=alterar
            )
            resposta = self._formatar(
                calendario, self.repositorio.listar(tipo_id)
            )
            registrar_mudanca_no_calendario(None, Escopo(tipo_id, None))
        return resposta

    @staticmethod
    def _data(valor: object) -> date:
        """Retorna a data do período sem o horário."""
        return (
            valor.date() if isinstance(valor, datetime) else cast(date, valor)
        )

    def _formatar(
        self,
        calendario: Mapping[str, object],
        registros: list[dict[str, object]],
    ) -> dict[str, object]:
        """Monta os dados dos bimestres e da auditoria."""
        politica = obter_politica(cast(int, calendario["periodo"]))
        por_numero = {item["bimestre"]: item for item in registros}
        periodos = []
        for numero in range(1, politica.quantidade_bimestres + 1):
            registro = por_numero.get(numero)
            periodos.append(
                {
                    "bimestre": numero,
                    "codigo_uuid": (
                        registro["codigo_uuid"] if registro else None
                    ),
                    "periodo_inicio": (
                        self._data(registro["periodo_inicio"])
                        if registro
                        else None
                    ),
                    "periodo_fim": (
                        self._data(registro["periodo_fim"])
                        if registro
                        else None
                    ),
                }
            )
        criacao = (
            min(registros, key=lambda item: cast(datetime, item["criado_em"]))
            if registros
            else {}
        )
        alterados = [item for item in registros if item["alterado_em"]]
        alteracao = (
            max(
                alterados, key=lambda item: cast(datetime, item["alterado_em"])
            )
            if alterados
            else {}
        )
        return {
            "tipo_calendario": calendario["codigo_uuid"],
            "ano_letivo": calendario["ano_letivo"],
            "quantidade_bimestres": politica.quantidade_bimestres,
            "cadastrado": bool(registros),
            "periodos": periodos,
            **{
                campo: fonte.get(campo)
                for fonte, campos in (
                    (criacao, ("criado_em", "criado_por", "criado_rf")),
                    (
                        alteracao,
                        ("alterado_em", "alterado_por", "alterado_rf"),
                    ),
                )
                for campo in campos
            },
        }
