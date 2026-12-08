"""Regras de negócio do app reaberturas."""

from collections.abc import Mapping, Sequence
from typing import Any
from uuid import UUID

from django.core.exceptions import ObjectDoesNotExist
from django.db import transaction

from apps.core.auditoria import UsuarioAuditoria
from apps.core.constants import (
    PAGINA_PADRAO_PAGINACAO,
    QUANTIDADE_REGISTROS_MAXIMO,
    QUANTIDADE_REGISTROS_PADRAO,
)
from apps.core.repository import RespostaPaginada
from apps.reaberturas.constants import MENSAGEM_REABERTURA_EXCLUIDA
from apps.reaberturas.erros import (
    CodigoErroReabertura,
    erro_reabertura,
    mensagem_reabertura,
)
from apps.reaberturas.repository import RepositorioReabertura
from apps.reaberturas.validators import (
    abrangencia,
    quantidade_bimestres,
    validar_bimestres,
    validar_periodo,
    validar_sobreposicao,
)


class ServicoReabertura:
    """Define os casos de uso da reabertura de fechamento."""

    def __init__(
        self, repositorio: RepositorioReabertura | None = None
    ) -> None:
        """Configura o repositório usado pelo serviço.

        Args:
            repositorio: Consultas e gravações de reabertura.
        """
        self._repositorio = repositorio or RepositorioReabertura()

    def listar(self, filtro: Mapping[str, Any]) -> RespostaPaginada:
        """Lista uma página das reaberturas de um escopo do calendário.

        Args:
            filtro: Código UUID do calendário (obrigatório), códigos da
                DRE e da UE (vazios valem "Todas") e paginação, com a
                página a partir de 1.

        Returns:
            Itens da página com a quantidade de bimestres do calendário,
            e metadados da paginação com a página a partir de 1.

        Raises:
            ErroDominio: ``UE_SEM_DRE`` quando a UE vem sem DRE e
                ``CALENDARIO_NAO_ENCONTRADO`` quando o calendário não
                existe ou foi excluído.
        """
        dre_codigo = filtro.get("dre_codigo") or None
        ue_codigo = filtro.get("ue_codigo") or None
        if ue_codigo and not dre_codigo:
            raise erro_reabertura(CodigoErroReabertura.UE_SEM_DRE)
        calendario = self._calendario(filtro["tipo_calendario_uuid"])
        pagina = filtro.get("pagina_atual") or PAGINA_PADRAO_PAGINACAO
        tamanho = min(
            filtro.get("tamanho_pagina") or QUANTIDADE_REGISTROS_PADRAO,
            QUANTIDADE_REGISTROS_MAXIMO,
        )
        resposta = self._repositorio.listar_por_escopo(
            calendario["id"], dre_codigo, ue_codigo, pagina - 1, tamanho
        )
        quantidade = quantidade_bimestres(
            calendario["modalidade_id"], calendario["ano_letivo"]
        )
        itens = [
            {**item, "quantidade_bimestres_calendario": quantidade}
            for item in resposta["itens"]
        ]
        return {**resposta, "itens": itens, "pagina_atual": pagina}

    def obter(self, codigo_uuid: UUID) -> dict[str, Any]:
        """Obtém uma reabertura com a abrangência e a auditoria.

        Args:
            codigo_uuid: Código UUID da reabertura.

        Returns:
            Dados da reabertura.

        Raises:
            ErroDominio: ``REABERTURA_NAO_ENCONTRADA`` quando ela não
                existe, foi excluída ou recusada.
        """
        try:
            reabertura = self._repositorio.obter_por_uuid(codigo_uuid)
        except ObjectDoesNotExist:
            raise erro_reabertura(
                CodigoErroReabertura.REABERTURA_NAO_ENCONTRADA
            ) from None
        return {
            **reabertura,
            "quantidade_bimestres_calendario": quantidade_bimestres(
                reabertura["modalidade_id"], reabertura["ano_letivo"]
            ),
            "abrangencia": abrangencia(
                reabertura["dre_codigo"], reabertura["ue_codigo"]
            ),
        }

    def cadastrar(
        self, dados: Mapping[str, Any], usuario: UsuarioAuditoria
    ) -> dict[str, Any]:
        """Cadastra uma reabertura aprovada, em qualquer abrangência e ano.

        Não cria evento e não depende do período de fechamento.

        Args:
            dados: Calendário, DRE, UE, descrição, datas e bimestres.
            usuario: Quem fez o cadastro.

        Returns:
            Dados da reabertura criada.

        Raises:
            ErroDominio: Quando alguma regra da reabertura é violada.
        """
        with transaction.atomic():
            calendario = self._calendario(
                dados["tipo_calendario_uuid"], bloquear=True
            )
            campos = self._validar(dados, calendario, ignorar_id=None)
            codigo_uuid = self._repositorio.inserir(
                campos, dados["bimestres"], usuario
            )
        return self.obter(codigo_uuid)

    def alterar(
        self,
        codigo_uuid: UUID,
        dados: Mapping[str, Any],
        usuario: UsuarioAuditoria,
    ) -> dict[str, Any]:
        """Altera uma reabertura; o calendário dela não muda.

        Args:
            codigo_uuid: Código UUID da reabertura.
            dados: Calendário, DRE, UE, descrição, datas e bimestres.
            usuario: Quem fez a alteração.

        Returns:
            Dados da reabertura alterada.

        Raises:
            ErroDominio: ``REABERTURA_NAO_ENCONTRADA``,
                ``CALENDARIO_NAO_PODE_SER_ALTERADO`` ou outra regra da
                reabertura violada.
        """
        with transaction.atomic():
            try:
                atual = self._repositorio.obter_para_alteracao(codigo_uuid)
            except ObjectDoesNotExist:
                raise erro_reabertura(
                    CodigoErroReabertura.REABERTURA_NAO_ENCONTRADA
                ) from None
            calendario_atual = atual["tipo_calendario__codigo_uuid"]
            if dados["tipo_calendario_uuid"] != calendario_atual:
                raise erro_reabertura(
                    CodigoErroReabertura.CALENDARIO_NAO_PODE_SER_ALTERADO
                )
            calendario = self._calendario(calendario_atual, bloquear=True)
            campos = self._validar(dados, calendario, ignorar_id=atual["id"])
            self._repositorio.atualizar(
                atual["id"], campos, dados["bimestres"], usuario
            )
        return self.obter(codigo_uuid)

    def excluir(
        self, codigos_uuid: Sequence[UUID], usuario: UsuarioAuditoria
    ) -> list[dict[str, Any]]:
        """Exclui logicamente as reaberturas e informa o resultado de cada.

        Args:
            codigos_uuid: Códigos UUID das reaberturas.
            usuario: Quem fez a exclusão.

        Returns:
            Resultado por código, na ordem recebida e sem repetição.

        Raises:
            ErroDominio: ``EXCLUSAO_SEM_REGISTROS`` quando nenhum código é
                de uma reabertura ativa.
        """
        codigos = list(dict.fromkeys(codigos_uuid))
        with transaction.atomic():
            ids = self._repositorio.listar_ids_ativos(codigos)
            if not ids:
                raise erro_reabertura(
                    CodigoErroReabertura.EXCLUSAO_SEM_REGISTROS
                )
            self._repositorio.excluir(list(ids.values()), usuario)
        nao_encontrada = CodigoErroReabertura.REABERTURA_NAO_ENCONTRADA
        return [
            (
                {
                    "codigo_uuid": codigo,
                    "sucesso": True,
                    "codigo": None,
                    "mensagem": MENSAGEM_REABERTURA_EXCLUIDA,
                }
                if codigo in ids
                else {
                    "codigo_uuid": codigo,
                    "sucesso": False,
                    "codigo": nao_encontrada.value,
                    "mensagem": mensagem_reabertura(nao_encontrada),
                }
            )
            for codigo in codigos
        ]

    def _validar(
        self,
        dados: Mapping[str, Any],
        calendario: Mapping[str, Any],
        ignorar_id: int | None,
    ) -> dict[str, Any]:
        """Aplica as regras de gravação e resolve DRE e UE.

        Args:
            dados: Dados recebidos.
            calendario: Id, ano letivo e modalidade do calendário.
            ignorar_id: Reabertura em alteração, que não conflita
                consigo mesma.

        Returns:
            Campos para gravar, com os ids internos de DRE e UE.

        Raises:
            ErroDominio: Quando alguma regra da reabertura é violada.
        """
        dre_codigo = dados.get("dre_codigo") or None
        ue_codigo = dados.get("ue_codigo") or None
        dre_id, ue_id = self._escopo(dre_codigo, ue_codigo)
        validar_periodo(dados["data_inicio"], dados["data_fim"])
        validar_bimestres(
            dados["bimestres"],
            quantidade_bimestres(
                calendario["modalidade_id"], calendario["ano_letivo"]
            ),
        )
        validar_sobreposicao(
            dados["data_inicio"],
            dados["data_fim"],
            self._repositorio.listar_periodos_do_escopo(
                calendario["id"], dre_id, ue_id, ignorar_id
            ),
        )
        return {
            "descricao": dados["descricao"],
            "data_inicio": dados["data_inicio"],
            "data_fim": dados["data_fim"],
            "tipo_calendario_id": calendario["id"],
            "dre_id": dre_id,
            "ue_id": ue_id,
        }

    def _escopo(
        self, dre_codigo: str | None, ue_codigo: str | None
    ) -> tuple[int | None, int | None]:
        """Resolve os códigos de DRE e UE nos ids internos.

        Args:
            dre_codigo: Código da DRE, ou nulo para toda a rede.
            ue_codigo: Código da UE, ou nulo para todas as UEs.

        Returns:
            Ids internos da DRE e da UE, nulos quando não informadas.

        Raises:
            ErroDominio: ``UE_SEM_DRE``, ``DRE_NAO_ENCONTRADA``,
                ``UE_NAO_ENCONTRADA`` ou ``UE_FORA_DA_DRE``.
        """
        if ue_codigo and not dre_codigo:
            raise erro_reabertura(CodigoErroReabertura.UE_SEM_DRE)
        if not dre_codigo:
            return None, None
        dre_id = self._repositorio.obter_dre_id(dre_codigo)
        if dre_id is None:
            raise erro_reabertura(CodigoErroReabertura.DRE_NAO_ENCONTRADA)
        if not ue_codigo:
            return dre_id, None
        ue = self._repositorio.obter_ue(ue_codigo)
        if ue is None:
            raise erro_reabertura(CodigoErroReabertura.UE_NAO_ENCONTRADA)
        if ue["dre_id"] != dre_id:
            raise erro_reabertura(CodigoErroReabertura.UE_FORA_DA_DRE)
        return dre_id, ue["id"]

    def _calendario(
        self, codigo_uuid: UUID, *, bloquear: bool = False
    ) -> dict[str, Any]:
        """Obtém o calendário ativo ou falha.

        Args:
            codigo_uuid: Código UUID do tipo de calendário.
            bloquear: Bloqueia o calendário até o fim da transação.

        Returns:
            Id, ano letivo e modalidade do calendário.

        Raises:
            ErroDominio: ``CALENDARIO_NAO_ENCONTRADO`` quando o calendário
                não existe ou foi excluído.
        """
        try:
            return self._repositorio.obter_calendario(
                codigo_uuid, bloquear=bloquear
            )
        except ObjectDoesNotExist:
            raise erro_reabertura(
                CodigoErroReabertura.CALENDARIO_NAO_ENCONTRADO
            ) from None
