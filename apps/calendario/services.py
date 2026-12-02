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
    CODIGO_FERIADO_BLOQUEADO_POR_EVENTOS,
    CODIGO_FERIADO_EXCLUSAO_NAO_PERMITIDA,
    CODIGO_FERIADO_NAO_ENCONTRADO,
    CODIGO_FERIADO_NOME_DUPLICADO,
    CODIGO_MODALIDADE_INVALIDA,
    CODIGO_NAO_ENCONTRADO,
    CODIGO_NOME_DUPLICADO,
    MENSAGEM_EXCLUSAO_BLOQUEADA_POR_EVENTOS,
    MENSAGEM_FERIADO_BLOQUEADO_POR_EVENTOS,
    MENSAGEM_FERIADO_EXCLUSAO_NAO_PERMITIDA,
    MENSAGEM_FERIADO_NAO_ENCONTRADO,
    MENSAGEM_FERIADO_NOME_DUPLICADO,
    MENSAGEM_FERIADO_SELECIONADO_NAO_ENCONTRADO,
    MENSAGEM_MODALIDADE_NAO_ENCONTRADA,
    MENSAGEM_NAO_ENCONTRADO,
    MENSAGEM_NOME_DUPLICADO,
    PERIODOS_JA_CADASTRADOS,
    PERIODOS_NAO_CADASTRADOS,
)
from apps.calendario.exceptions import (
    FeriadoCalendarioError,
    PeriodoEscolarError,
    TipoCalendarioError,
)
from apps.calendario.repository import (
    RepositorioFeriadoCalendario,
    RepositorioModalidade,
    RepositorioPeriodoEscolar,
    RepositorioTipoCalendario,
)
from apps.calendario.validacao_periodos_escolares import (
    ValidadorPeriodoEscolar,
)
from apps.calendario.validators import (
    DadosFeriadoCalendarioValidos,
    ValidadorFeriadoCalendario,
    ValidadorTipoCalendario,
)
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


def _erro_feriado_nao_encontrado() -> FeriadoCalendarioError:
    """Cria o erro de tipo de feriado inexistente ou excluído.

    Returns:
        O erro pronto para ser lançado.
    """
    return FeriadoCalendarioError(
        CODIGO_FERIADO_NAO_ENCONTRADO,
        MENSAGEM_FERIADO_NAO_ENCONTRADO,
    )


def _erro_feriado_com_eventos(nome: object) -> FeriadoCalendarioError:
    """Cria o erro de tipo de feriado com evento vinculado.

    Args:
        nome: Nome do tipo de feriado.

    Returns:
        O erro pronto para ser lançado.
    """
    return FeriadoCalendarioError(
        CODIGO_FERIADO_BLOQUEADO_POR_EVENTOS,
        MENSAGEM_FERIADO_BLOQUEADO_POR_EVENTOS.format(nome=nome),
    )


class ServicoFeriadoCalendario:
    """Define os casos de uso do catálogo de tipos de feriado."""

    def __init__(
        self,
        repositorio: RepositorioFeriadoCalendario | None = None,
        validador: ValidadorFeriadoCalendario | None = None,
    ) -> None:
        """Configura o repository e o validador usados pelo service.

        Args:
            repositorio: Persistência dos tipos de feriado.
            validador: Validação dos campos do tipo de feriado.
        """
        self.repositorio = repositorio or RepositorioFeriadoCalendario()
        self.validador = validador or ValidadorFeriadoCalendario()

    def listar(
        self,
        pagina_atual: int,
        tamanho_pagina: int,
        nome: str | None = None,
        abrangencia: int | None = None,
        tipo: int | None = None,
    ) -> RespostaPaginada:
        """Lista uma página dos tipos de feriado ativos.

        Args:
            pagina_atual: Número da página, iniciado em zero.
            tamanho_pagina: Quantidade máxima de itens da página.
            nome: Parte do nome, sem diferenciar maiúsculas.
            abrangencia: Código da abrangência.
            tipo: Código do tipo.

        Returns:
            Página de tipos de feriado e metadados da paginação.

        Raises:
            ValueError: Quando os parâmetros de paginação são negativos.
        """
        return self.repositorio.listar(
            pagina_atual,
            tamanho_pagina,
            nome=nome,
            abrangencia=abrangencia,
            tipo=tipo,
        )

    def listar_ativos(self) -> list[dict[str, object]]:
        """Lista os tipos de feriado ativos para outros services do domínio.

        Usado para inserir feriados nos calendários e cadastrar eventos.
        Inativos e excluídos nunca são devolvidos.

        Returns:
            Registros com id, código, nome, abrangência, tipo e data.
        """
        return self.repositorio.listar_ativos()

    def obter_por_uuid(self, codigo_uuid: object) -> dict[str, object]:
        """Obtém um tipo de feriado, ativo ou inativo, com o vínculo.

        Args:
            codigo_uuid: Identificador público do tipo de feriado.

        Returns:
            Dados públicos, com a auditoria e ``possui_eventos``.

        Raises:
            FeriadoCalendarioError: Quando o UUID é inválido ou o registro
                não existe ou foi excluído.
        """
        codigo = self.validador.validar_codigo_uuid(codigo_uuid)
        try:
            return self.repositorio.obter_por_uuid(codigo)
        except ObjectDoesNotExist as erro:
            raise _erro_feriado_nao_encontrado() from erro

    def inserir(
        self,
        dados: Mapping[str, object],
        usuario: UsuarioAuditoria = SISTEMA,
    ) -> dict[str, object]:
        """Valida e cadastra um tipo de feriado.

        Cadastrar não cria evento nem vínculo com calendário.

        Args:
            dados: Nome, abrangência, tipo, data do feriado e situação.
            usuario: Responsável pela criação.

        Returns:
            Tipo de feriado persistido.

        Raises:
            FeriadoCalendarioError: Quando um campo é inválido ou o nome
                está em uso.
        """
        validos = self.validador.validar(dados)
        self._garantir_nome_livre(validos)
        return self.repositorio.inserir(validos, usuario)

    def atualizar(
        self,
        codigo_uuid: object,
        dados: Mapping[str, object],
        usuario: UsuarioAuditoria = SISTEMA,
    ) -> dict[str, object]:
        """Valida e altera um tipo de feriado sem evento vinculado.

        A linha fica travada até o fim da transação, para que um evento
        vinculado ao mesmo tempo não seja ignorado.

        Args:
            codigo_uuid: Identificador público do tipo de feriado.
            dados: Nome, abrangência, tipo, data do feriado e situação.
            usuario: Responsável pela alteração.

        Returns:
            Tipo de feriado alterado.

        Raises:
            FeriadoCalendarioError: Quando o registro não existe, tem
                evento vinculado, um campo é inválido ou o nome está em uso.
        """
        codigo = self.validador.validar_codigo_uuid(codigo_uuid)
        with transaction.atomic():
            registros = self.repositorio.obter_para_alteracao([codigo])
            if not registros:
                raise _erro_feriado_nao_encontrado()
            if registros[0]["possui_eventos"]:
                raise _erro_feriado_com_eventos(registros[0]["nome"])
            validos = self.validador.validar(dados)
            self._garantir_nome_livre(validos, codigo)
            return self.repositorio.atualizar_por_uuid(
                codigo, validos, usuario
            )

    def excluir(
        self,
        codigos_uuid: object,
        usuario: UsuarioAuditoria = SISTEMA,
    ) -> int:
        """Exclui logicamente um ou vários tipos de feriado.

        A operação é tudo ou nada: se algum código não existir, já estiver
        excluído ou tiver evento vinculado, nenhum é excluído.

        Args:
            codigos_uuid: Lista de UUIDs; repetidos contam uma vez.
            usuario: Responsável pela exclusão.

        Returns:
            Quantidade de tipos de feriado excluídos.

        Raises:
            FeriadoCalendarioError: Com um código só, o motivo dele
                (inexistente ou com eventos). No lote,
                ``TIPO_FERIADO_EXCLUSAO_NAO_PERMITIDA`` com o motivo de
                cada recusa.
        """
        codigos = self.validador.validar_codigos_uuid(codigos_uuid)
        with transaction.atomic():
            encontrados = {
                registro["codigo_uuid"]: registro
                for registro in self.repositorio.obter_para_alteracao(codigos)
            }
            recusas = self._recusas_da_exclusao(codigos, encontrados)
            if recusas and len(codigos) == 1:
                raise recusas[0]
            if recusas:
                raise FeriadoCalendarioError(
                    CODIGO_FERIADO_EXCLUSAO_NAO_PERMITIDA,
                    [
                        MENSAGEM_FERIADO_EXCLUSAO_NAO_PERMITIDA,
                        *dict.fromkeys(
                            self._motivo_no_lote(recusa) for recusa in recusas
                        ),
                    ],
                )
            return self.repositorio.excluir_por_uuids(codigos, usuario)

    @staticmethod
    def _recusas_da_exclusao(
        codigos: list[UUID],
        encontrados: Mapping[object, Mapping[str, object]],
    ) -> list[FeriadoCalendarioError]:
        """Aponta, na ordem pedida, os códigos que não podem ser excluídos.

        Args:
            codigos: UUIDs pedidos.
            encontrados: Registros travados, pelo UUID.

        Returns:
            Um erro por código recusado.
        """
        recusas = []
        for codigo in codigos:
            registro = encontrados.get(codigo)
            if registro is None:
                recusas.append(_erro_feriado_nao_encontrado())
            elif registro["possui_eventos"]:
                recusas.append(_erro_feriado_com_eventos(registro["nome"]))
        return recusas

    @staticmethod
    def _motivo_no_lote(recusa: FeriadoCalendarioError) -> str:
        """Escreve o motivo de uma recusa na mensagem do lote.

        O registro que não existe mais não tem nome a mostrar; a mensagem
        do lote fala da seleção.

        Args:
            recusa: Erro de um código recusado.

        Returns:
            Texto do motivo.
        """
        if recusa.codigo == CODIGO_FERIADO_NAO_ENCONTRADO:
            return MENSAGEM_FERIADO_SELECIONADO_NAO_ENCONTRADO
        return str(recusa.mensagem)

    def _garantir_nome_livre(
        self,
        dados: DadosFeriadoCalendarioValidos,
        codigo_uuid_desconsiderado: UUID | None = None,
    ) -> None:
        """Recusa nome em uso por outro tipo de feriado não excluído.

        Args:
            dados: Dados já validados.
            codigo_uuid_desconsiderado: O próprio registro, na alteração.

        Raises:
            FeriadoCalendarioError: Quando o nome está em uso.
        """
        if self.repositorio.existe_com_nome(
            dados["nome"],
            dados["tipo"],
            dados["data_feriado"].year,
            codigo_uuid_desconsiderado,
        ):
            raise FeriadoCalendarioError(
                CODIGO_FERIADO_NOME_DUPLICADO,
                MENSAGEM_FERIADO_NOME_DUPLICADO.format(nome=dados["nome"]),
            )
