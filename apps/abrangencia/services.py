"""Serviço que obtém a abrangência vigente do usuário no MS-Abrangência."""

import logging
from collections.abc import Callable, Mapping
from http import HTTPStatus
from typing import Any, cast
from uuid import UUID

import httpx
from rest_framework import serializers

from apps.abrangencia.client import (
    ClienteAbrangencia,
    obter_cliente_abrangencia,
)
from apps.abrangencia.constants import (
    CODIGO_ABRANGENCIA_INDISPONIVEL,
    CODIGO_FORA_DA_ABRANGENCIA,
    MENSAGEM_ABRANGENCIA_INDISPONIVEL,
    MENSAGEM_TIPO_CALENDARIO_FORA_DA_ABRANGENCIA,
    TipoNivelAcesso,
)
from apps.abrangencia.dominio.abrangencia_vigente import (
    ABRANGENCIA_SME,
    AbrangenciaVigente,
)
from apps.abrangencia.serializers import (
    DreAbrangenciaSerializer,
    ModalidadeAbrangenciaSerializer,
    NivelAcessoVigenteSerializer,
    UeConsultaAbrangenciaSerializer,
)
from apps.calendario.services import ServicoModalidade, ServicoTipoCalendario
from apps.core.auditoria import UsuarioAuditoria
from apps.core.authentication import UsuarioSGP
from apps.core.constants import ModalidadePedagogica
from apps.core.excecoes import ErroDominio
from apps.core.repository import RespostaPaginada

logger = logging.getLogger(__name__)
MENSAGEM_PERFIL_USUARIO_OBRIGATORIO = "O perfil do usuário deve ser informado."


def abrangencia_do_usuario(usuario: object) -> AbrangenciaVigente:
    """Obtém as DREs e UEs do perfil selecionado do usuário.

    Args:
        usuario: Usuário autenticado na requisição.

    Returns:
        Abrangência do perfil selecionado, ou a de nível SME.

    Raises:
        ErroDominio: Quando o usuário não tem o perfil ou o MS-Abrangência
            não responde.
    """
    abrangencia = getattr(usuario, "abrangencia", None)
    if isinstance(abrangencia, AbrangenciaVigente):
        return abrangencia
    if isinstance(usuario, UsuarioSGP):
        return ServicoAbrangencia().obter_vigente(
            usuario.login, usuario.perfil
        )
    return ABRANGENCIA_SME


class ServicoAbrangencia:
    """Obtém o escopo do perfil ativo do usuário."""

    def __init__(
        self,
        cliente: ClienteAbrangencia | None = None,
        servico_modalidade: ServicoModalidade | None = None,
        servico_tipo_calendario: ServicoTipoCalendario | None = None,
    ) -> None:
        """Guarda o cliente do MS.

        Args:
            cliente: Cliente do MS-Abrangência, informado nos testes.
            servico_modalidade: Consulta das modalidades locais.
            servico_tipo_calendario: Consulta dos tipos de calendário locais.
        """
        self._cliente = cliente
        self._servico_modalidade = servico_modalidade or ServicoModalidade()
        self._servico_tipo_calendario = (
            servico_tipo_calendario or ServicoTipoCalendario()
        )

    def obter_vigente(self, login: str, perfil: UUID) -> AbrangenciaVigente:
        """Retorna a abrangência do perfil no nível de acesso vigente.

        Args:
            login: Login do usuário.
            perfil: Perfil ativo do usuário.

        Raises:
            ErroDominio: PERMISSION_DENIED quando o usuário não tem o perfil;
                ABRANGENCIA_INDISPONIVEL quando o MS não responde ou a
                resposta não serve.
        """
        cliente = self._cliente or obter_cliente_abrangencia()
        try:
            corpo = cliente.buscar_nivel_acesso_vigente(login, perfil)
        except httpx.HTTPStatusError as erro:
            raise _traduzir_erro_http(erro.response) from erro
        except httpx.TransportError as erro:
            raise _abrangencia_indisponivel() from erro
        except ValueError as erro:
            logger.warning("Resposta do MS-Abrangência inválida.")
            raise _abrangencia_indisponivel() from erro

        serializer = NivelAcessoVigenteSerializer(data=corpo)
        if not serializer.is_valid():
            logger.warning(
                "Resposta do MS-Abrangência recusada: %s", serializer.errors
            )
            raise _abrangencia_indisponivel()
        return _montar_abrangencia(serializer.validated_data)

    def listar_anos_letivos(
        self,
        login: str,
        perfil: UUID,
        considera_historico: bool = False,
        ano_minimo: int | None = None,
    ) -> list[int]:
        """Lista os anos letivos disponíveis para o perfil.

        Args:
            login: Login do usuário autenticado.
            perfil: Identificador do perfil ativo.
            considera_historico: Indica se vínculos históricos participam.
            ano_minimo: Menor ano letivo aceito, quando informado.

        Returns:
            Anos letivos validados; lista vazia quando o MS responde 204.

        Raises:
            ErroDominio: Quando o MS falha ou devolve um contrato inválido.
        """
        dados = self._consultar_lista(
            lambda cliente: cliente.buscar_anos_letivos(
                login, perfil, considera_historico, ano_minimo
            ),
            lambda corpo: serializers.ListSerializer(
                data=corpo, child=serializers.IntegerField()
            ),
        )
        return [int(ano) for ano in dados]

    def listar_modalidades(
        self,
        login: str,
        perfil: UUID,
        ano_letivo: int,
        considera_historico: bool = False,
        considera_novas_modalidades: bool = False,
    ) -> list[dict[str, Any]]:
        """Lista as modalidades disponíveis para o perfil no ano.

        Args:
            login: Login do usuário autenticado.
            perfil: Identificador do perfil ativo.
            ano_letivo: Ano usado para localizar as modalidades.
            considera_historico: Indica se vínculos históricos participam.
            considera_novas_modalidades: Inclui modalidades recém-criadas.

        Returns:
            Modalidades validadas; lista vazia quando o MS responde 204.

        Raises:
            ErroDominio: Quando o MS falha ou devolve um contrato inválido.
        """
        return self._consultar_lista(
            lambda cliente: cliente.buscar_modalidades(
                login,
                perfil,
                ano_letivo,
                considera_historico,
                considera_novas_modalidades,
            ),
            lambda corpo: ModalidadeAbrangenciaSerializer(
                data=corpo, many=True
            ),
        )

    def listar_tipos_calendario(
        self,
        usuario: UsuarioAuditoria,
        ano_letivo: int | None,
        pagina_atual: int,
        tamanho_pagina: int,
        modalidade: ModalidadePedagogica | None = None,
        periodo: int | None = None,
        nome: str | None = None,
    ) -> RespostaPaginada:
        """Lista os tipos de calendário permitidos ao perfil do usuário.

        Args:
            usuario: Usuário autenticado cujo RF identifica o login usado na
                abrangência e que contém o perfil ativo.
            ano_letivo: Ano usado no filtro; ausente considera todos os anos.
            pagina_atual: Número da página, iniciado em zero.
            tamanho_pagina: Quantidade máxima de itens da página.
            modalidade: Modalidade pedagógica usada no filtro, se informada.
            periodo: Período do tipo de calendário, se informado.
            nome: Trecho do nome do tipo de calendário, se informado.

        Returns:
            Página restrita às modalidades da abrangência para perfis UE ou
            sem essa restrição para perfis SME e DRE.

        Raises:
            ValueError: Quando o usuário não possui perfil ativo.
            ErroDominio: Quando a consulta ao MS-Abrangência falha.
        """
        if usuario.perfil is None:
            raise ValueError(MENSAGEM_PERFIL_USUARIO_OBRIGATORIO)
        abrangencia = self.obter_vigente(usuario.rf, usuario.perfil)
        if abrangencia.nivel != TipoNivelAcesso.UE:
            modalidades = self._modalidades_solicitadas(modalidade)
            return self._servico_tipo_calendario.listar_por_busca(
                pagina_atual,
                tamanho_pagina,
                ano_letivo,
                periodo,
                modalidades,
                nome,
                incluir_ano_letivo_no_nome=True,
            )
        anos = self._anos_letivos_para_calendarios(usuario, ano_letivo)
        modalidades_por_ano = {
            ano: self._modalidades_para_calendarios(usuario, ano, modalidade)
            for ano in anos
        }
        return self._servico_tipo_calendario.listar_por_abrangencia(
            pagina_atual,
            tamanho_pagina,
            modalidades_por_ano,
            periodo,
            nome,
            incluir_ano_letivo_no_nome=True,
        )

    def conferir_tipo_calendario(
        self,
        usuario: UsuarioAuditoria,
        ano_letivo: int,
        modalidade_uuid: UUID | None,
    ) -> None:
        """Confirma que o perfil pode acessar um tipo de calendário.

        SME e DRE seguem a consulta ampla já oferecida para tipos de
        calendário. Para UE, o calendário precisa pertencer a uma modalidade
        atual ou histórica do perfil no ano informado.

        Args:
            usuario: Usuário autenticado com RF e perfil ativo.
            ano_letivo: Ano do tipo de calendário.
            modalidade_uuid: Modalidade local vinculada ao calendário.

        Raises:
            ErroDominio: Quando o calendário está fora da abrangência ou o
                MS-Abrangência não permite confirmar o acesso.
        """
        if usuario.perfil is None:
            raise ErroDominio(
                CODIGO_FORA_DA_ABRANGENCIA,
                MENSAGEM_TIPO_CALENDARIO_FORA_DA_ABRANGENCIA,
            )
        abrangencia = self.obter_vigente(usuario.rf, usuario.perfil)
        if abrangencia.nivel != TipoNivelAcesso.UE:
            return
        permitidas = self._modalidades_para_calendarios(
            usuario, ano_letivo, None
        )
        if modalidade_uuid is None or modalidade_uuid not in permitidas:
            raise ErroDominio(
                CODIGO_FORA_DA_ABRANGENCIA,
                MENSAGEM_TIPO_CALENDARIO_FORA_DA_ABRANGENCIA,
            )

    def _modalidades_solicitadas(
        self, modalidade: ModalidadePedagogica | None
    ) -> tuple[UUID, ...] | None:
        """Resolve a modalidade opcional sem consultar a abrangência.

        Args:
            modalidade: Modalidade pedagógica solicitada, quando informada.

        Returns:
            UUIDs das modalidades locais correspondentes ou ``None`` quando
            não existe filtro de modalidade.
        """
        if modalidade is None:
            return None
        locais = self._servico_modalidade.listar_por_modalidades_pedagogicas(
            [modalidade]
        )
        return tuple(
            dict.fromkeys(cast(UUID, item["codigo_uuid"]) for item in locais)
        )

    def _anos_letivos_para_calendarios(
        self,
        usuario: UsuarioAuditoria,
        ano_letivo: int | None,
    ) -> list[int]:
        """Obtém os anos atuais e históricos sem repetição.

        Args:
            usuario: Usuário com login e perfil usados na abrangência.
            ano_letivo: Ano solicitado; quando ausente, consulta todos os anos
                disponíveis na abrangência atual e histórica.

        Returns:
            Anos letivos únicos em ordem decrescente.

        Raises:
            ValueError: Quando o usuário não possui perfil ativo.
            ErroDominio: Quando a consulta ao MS-Abrangência falha.
        """
        if ano_letivo is not None:
            return [ano_letivo]
        if usuario.perfil is None:
            raise ValueError(MENSAGEM_PERFIL_USUARIO_OBRIGATORIO)
        anos = self.listar_anos_letivos(usuario.rf, usuario.perfil, False)
        anos_historicos = self.listar_anos_letivos(
            usuario.rf, usuario.perfil, True
        )
        return sorted(set(anos) | set(anos_historicos), reverse=True)

    def _modalidades_para_calendarios(
        self,
        usuario: UsuarioAuditoria,
        ano_letivo: int,
        modalidade: ModalidadePedagogica | None,
    ) -> tuple[UUID, ...]:
        """Obtém modalidades atuais e históricas sem repetição.

        Args:
            usuario: Usuário com login e perfil usados na abrangência.
            ano_letivo: Ano usado para consultar as modalidades permitidas.
            modalidade: Modalidade pedagógica usada no filtro, se informada.

        Returns:
            UUIDs únicos das modalidades locais permitidas no ano.

        Raises:
            ValueError: Quando o usuário não possui perfil ativo.
            ErroDominio: Quando a consulta ao MS-Abrangência falha.
        """
        if usuario.perfil is None:
            raise ValueError(MENSAGEM_PERFIL_USUARIO_OBRIGATORIO)
        locais = self.listar_modalidades_de_calendario(
            usuario.rf, usuario.perfil, ano_letivo, modalidade
        )
        return tuple(
            dict.fromkeys(cast(UUID, item["codigo_uuid"]) for item in locais)
        )

    def listar_modalidades_de_calendario(
        self,
        login: str,
        perfil: UUID,
        ano_letivo: int,
        modalidade: ModalidadePedagogica | None = None,
    ) -> list[dict[str, object]]:
        """Lista as modalidades de calendário que o perfil alcança no ano.

        Junta as modalidades pedagógicas atuais e as históricas do
        MS-Abrangência e as converte nas modalidades locais dos tipos de
        calendário.

        Args:
            login: Login do usuário autenticado.
            perfil: Identificador do perfil ativo.
            ano_letivo: Ano usado para consultar as modalidades.
            modalidade: Modalidade pedagógica usada no filtro, se informada.

        Returns:
            Modalidades locais permitidas no ano.

        Raises:
            ErroDominio: Quando a consulta ao MS-Abrangência falha.
        """
        atuais = self.listar_modalidades(login, perfil, ano_letivo, False)
        historicas = self.listar_modalidades(login, perfil, ano_letivo, True)
        codigos = {
            ModalidadePedagogica(item["id"])
            for item in [*atuais, *historicas]
            if modalidade is None or item["id"] == modalidade
        }
        return self._servico_modalidade.listar_por_modalidades_pedagogicas(
            sorted(codigos)
        )

    def listar_dres(
        self,
        login: str,
        perfil: UUID,
        considera_historico: bool = False,
        modalidade: int | None = None,
        periodo: int | None = None,
        ano_letivo: int | None = None,
        filtro: str | None = None,
    ) -> list[dict[str, Any]]:
        """Lista as DREs disponíveis para o perfil.

        Args:
            login: Login do usuário autenticado.
            perfil: Identificador do perfil ativo.
            considera_historico: Indica se vínculos históricos participam.
            modalidade: Código opcional da modalidade de ensino.
            periodo: Código opcional do período escolar.
            ano_letivo: Ano letivo opcional da consulta.
            filtro: Trecho opcional do código ou nome da DRE.

        Returns:
            DREs validadas; lista vazia quando o MS responde 204.

        Raises:
            ErroDominio: Quando o MS falha ou devolve um contrato inválido.
        """
        return self._consultar_lista(
            lambda cliente: cliente.buscar_dres(
                login,
                perfil,
                considera_historico,
                modalidade,
                periodo,
                ano_letivo,
                filtro,
            ),
            lambda corpo: DreAbrangenciaSerializer(data=corpo, many=True),
        )

    def listar_ues(
        self,
        login: str,
        perfil: UUID,
        codigo_dre: str,
        considera_historico: bool = False,
        modalidade: int | None = None,
        periodo: int | None = None,
        ano_letivo: int | None = None,
        filtro: str | None = None,
        anos_turma: list[int] | None = None,
        considera_novas_ues: bool = False,
        filtrar_tipo_escola_por_ano_letivo: bool = False,
    ) -> list[dict[str, Any]]:
        """Lista as UEs disponíveis para o perfil em uma DRE.

        Args:
            login: Login do usuário autenticado.
            perfil: Identificador do perfil ativo.
            codigo_dre: Código EOL da DRE.
            considera_historico: Indica se vínculos históricos participam.
            modalidade: Código opcional da modalidade de ensino.
            periodo: Código opcional do período escolar.
            ano_letivo: Ano letivo opcional da consulta.
            filtro: Trecho opcional do código ou nome da UE.
            anos_turma: Anos de turma usados no filtro.
            considera_novas_ues: Inclui unidades recém-criadas.
            filtrar_tipo_escola_por_ano_letivo: Restringe os tipos de escola
                aos configurados para o ano letivo.

        Returns:
            UEs validadas com campos camelCase preservados; lista vazia para
            resposta 204.

        Raises:
            ErroDominio: Quando o MS falha ou devolve um contrato inválido.
        """
        return self._consultar_lista(
            lambda cliente: cliente.buscar_ues(
                login,
                perfil,
                codigo_dre,
                considera_historico,
                modalidade,
                periodo,
                ano_letivo,
                filtro,
                anos_turma,
                considera_novas_ues,
                filtrar_tipo_escola_por_ano_letivo,
            ),
            lambda corpo: UeConsultaAbrangenciaSerializer(
                data=corpo, many=True
            ),
        )

    def _consultar_lista(
        self,
        consultar: Callable[[ClienteAbrangencia], object | None],
        montar_serializer: Callable[[object], serializers.BaseSerializer],
    ) -> list[Any]:
        """Executa e valida uma consulta de coleção ao MS-Abrangência."""
        cliente = self._cliente or obter_cliente_abrangencia()
        try:
            corpo = consultar(cliente)
        except httpx.HTTPStatusError as erro:
            raise _traduzir_erro_http(erro.response) from erro
        except httpx.TransportError as erro:
            raise _abrangencia_indisponivel() from erro
        except ValueError as erro:
            logger.warning("Resposta do MS-Abrangência inválida.")
            raise _abrangencia_indisponivel() from erro
        if corpo is None:
            return []
        serializer = montar_serializer(corpo)
        if not serializer.is_valid():
            logger.warning(
                "Resposta do MS-Abrangência recusada: %s", serializer.errors
            )
            raise _abrangencia_indisponivel()
        return list(serializer.validated_data)


def _traduzir_erro_http(resposta: httpx.Response) -> ErroDominio:
    if resposta.status_code != HTTPStatus.NOT_FOUND:
        return _abrangencia_indisponivel()
    try:
        texto = resposta.json()
    except ValueError:
        return _abrangencia_indisponivel()
    if not isinstance(texto, str) or not texto:
        return _abrangencia_indisponivel()
    return ErroDominio(CODIGO_FORA_DA_ABRANGENCIA, texto)


def _abrangencia_indisponivel() -> ErroDominio:
    return ErroDominio(
        CODIGO_ABRANGENCIA_INDISPONIVEL, MENSAGEM_ABRANGENCIA_INDISPONIVEL
    )


def _montar_abrangencia(dados: Mapping[str, Any]) -> AbrangenciaVigente:
    return AbrangenciaVigente(
        TipoNivelAcesso(dados["tipo"]),
        frozenset(dados["dres"]),
        frozenset((ue["dre_codigo"], ue["ue_codigo"]) for ue in dados["ues"]),
    )
