"""Validação do cadastro e da alteração de bimestres."""

from collections import Counter, defaultdict, deque
from collections.abc import Sequence
from dataclasses import dataclass
from itertools import pairwise

from apps.calendario.erros import MENSAGEM_SOBREPOSICAO_BIMESTRES
from apps.motor_dias_letivos.constants import (
    MENSAGENS_VIOLACAO,
    CodigoViolacao,
)
from apps.motor_dias_letivos.dominio.dados_calendario import Bimestre
from apps.motor_dias_letivos.dominio.politicas_calendario import (
    PoliticaCalendario,
)
from apps.motor_dias_letivos.dominio.resultados import Violacao


@dataclass(frozen=True)
class ViolacaoPeriodoEscolar(Violacao):
    """Erro de validação de um bimestre, com indicação do campo."""

    bimestre: int | None = None
    campo: str | None = None
    bimestre_relacionado: int | None = None


class ValidadorPeriodoEscolar:
    """Valida os bimestres antes da gravação."""

    def validar(
        self,
        politica: PoliticaCalendario,
        bimestres: Sequence[Bimestre],
        ano_letivo: int,
    ) -> list[ViolacaoPeriodoEscolar]:
        """Valida os bimestres conforme a política do calendário.

        No cadastro e na alteração, o próximo bimestre deve começar
        depois do fim do anterior, sem compartilhar o dia de limite.
        """
        ordenados = sorted(bimestres, key=lambda item: item.numero)
        detalhes = self._detalhes_por_codigo(politica, ordenados, ano_letivo)
        violacoes = []
        quantidade = []
        for item in politica.validar_bimestres(ordenados, ano_letivo):
            if item.codigo == CodigoViolacao.SOBREPOSICAO:
                continue
            if item.codigo == CodigoViolacao.QUANTIDADE_DIFERENTE:
                quantidade.append(
                    ViolacaoPeriodoEscolar(
                        item.codigo, item.mensagem, item.datas
                    )
                )
            else:
                violacoes.append(detalhes[item.codigo].popleft())
        sobrepostos = [
            ViolacaoPeriodoEscolar(
                codigo=CodigoViolacao.SOBREPOSICAO,
                mensagem=MENSAGEM_SOBREPOSICAO_BIMESTRES.format(
                    n=posterior.numero, m=anterior.numero
                ),
                bimestre=posterior.numero,
                campo="periodo_inicio",
                bimestre_relacionado=anterior.numero,
            )
            for anterior, posterior in pairwise(ordenados)
            if anterior.numero != posterior.numero
            and posterior.inicio <= anterior.fim
        ]
        return violacoes + sobrepostos + quantidade

    @staticmethod
    def _detalhes_por_codigo(
        politica: PoliticaCalendario,
        bimestres: Sequence[Bimestre],
        ano_letivo: int,
    ) -> dict[str, deque[ViolacaoPeriodoEscolar]]:
        """Associa os erros da política ao bimestre e ao campo."""
        detalhes: dict[str, deque[ViolacaoPeriodoEscolar]] = defaultdict(deque)
        for bimestre in bimestres:
            for item in politica.validar_bimestre(bimestre, [], ano_letivo):
                campo = "periodo_inicio"
                if item.codigo == CodigoViolacao.NUMERO_FORA_DA_FAIXA:
                    campo = "bimestre"
                elif (
                    item.codigo == CodigoViolacao.FORA_DO_ANO_LETIVO
                    and bimestre.inicio.year == ano_letivo
                ):
                    campo = "periodo_fim"
                detalhes[item.codigo].append(
                    ViolacaoPeriodoEscolar(
                        item.codigo,
                        item.mensagem,
                        item.datas,
                        bimestre=bimestre.numero,
                        campo=campo,
                    )
                )
        for numero, vezes in Counter(b.numero for b in bimestres).items():
            if vezes > 1:
                detalhes[CodigoViolacao.NUMERO_REPETIDO].append(
                    ViolacaoPeriodoEscolar(
                        codigo=CodigoViolacao.NUMERO_REPETIDO,
                        mensagem=MENSAGENS_VIOLACAO[
                            CodigoViolacao.NUMERO_REPETIDO
                        ].format(n=numero),
                        bimestre=numero,
                        campo="bimestre",
                    )
                )
        return detalhes
