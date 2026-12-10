"""DREs e UEs que o perfil ativo do usuário alcança."""

from dataclasses import dataclass

from apps.abrangencia.constants import (
    CODIGO_FORA_DA_ABRANGENCIA,
    MENSAGEM_FORA_DA_ABRANGENCIA,
    TipoNivelAcesso,
)
from apps.core.excecoes import ErroDominio


@dataclass(frozen=True)
class AbrangenciaVigente:
    """Escopo do perfil ativo no nível de acesso vigente.

    Attributes:
        nivel: Nível de acesso do perfil.
        dres: Códigos das DREs vistas inteiras, em qualquer nível.
        ues: (DRE, UE) das UEs vistas uma a uma, em qualquer
            nível; a DRE do par pode estar também em `dres`.
    """

    nivel: TipoNivelAcesso
    dres: frozenset[str]
    ues: frozenset[tuple[str, str]]

    def pode_ver(self, dre: str | None, ue: str | None) -> bool:
        """Indica se o usuário vê o registro da DRE e da UE informadas.

        Args:
            dre: Código da DRE do registro, ou None para toda a rede.
            ue: Código da UE do registro, ou None quando não é de UE.
        """
        return dre is None or self.pode_escrever(dre, ue)

    def pode_escrever(self, dre: str | None, ue: str | None) -> bool:
        """Indica se o usuário altera o registro da DRE e da UE informadas.

        Args:
            dre: Código da DRE do registro, ou None para toda a rede.
            ue: Código da UE do registro, ou None quando não é de UE.
        """
        if self.nivel == TipoNivelAcesso.SME:
            return True
        if dre is None:
            return False
        if self.nivel == TipoNivelAcesso.DRE:
            return dre in self.dres or self._acessa_pelas_ues(dre, ue)
        return ue is not None and (dre, ue) in self.ues

    def _acessa_pelas_ues(self, dre: str, ue: str | None) -> bool:
        if ue is None:
            return any(dre_da_ue == dre for dre_da_ue, _ in self.ues)
        return (dre, ue) in self.ues

    def conferir_visao(self, dre: str | None, ue: str | None) -> None:
        """Garante que o usuário vê o registro.

        Raises:
            ErroDominio: Quando o registro está fora da abrangência.
        """
        if not self.pode_ver(dre, ue):
            raise ErroDominio(
                CODIGO_FORA_DA_ABRANGENCIA, MENSAGEM_FORA_DA_ABRANGENCIA
            )

    def conferir_escrita(self, dre: str | None, ue: str | None) -> None:
        """Garante que o usuário altera o registro.

        Raises:
            ErroDominio: Quando o registro está fora da abrangência.
        """
        if not self.pode_escrever(dre, ue):
            raise ErroDominio(
                CODIGO_FORA_DA_ABRANGENCIA, MENSAGEM_FORA_DA_ABRANGENCIA
            )


ABRANGENCIA_SME = AbrangenciaVigente(
    TipoNivelAcesso.SME, frozenset(), frozenset()
)
