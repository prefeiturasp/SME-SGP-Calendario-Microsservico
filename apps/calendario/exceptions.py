"""Exceções das regras do domínio de calendário."""

from apps.core.excecoes import ErroDominio


class PeriodoEscolarError(ErroDominio):
    """Impede a operação com o conjunto de bimestres do calendário."""


class TipoCalendarioError(ValueError):
    """Representa uma violação das regras de tipo de calendário."""

    def __init__(self, codigo: str, mensagem: str) -> None:
        """Configura o código estável e a mensagem do erro.

        Args:
            codigo: Identificador do erro para consumidores da aplicação.
            mensagem: Descrição legível da regra violada.
        """
        super().__init__(mensagem)
        self.codigo = codigo
        self.mensagem = mensagem


class FeriadoCalendarioError(ValueError):
    """Representa uma violação das regras de tipo de feriado."""

    def __init__(self, codigo: str, mensagem: str | list[str]) -> None:
        """Configura o código estável e as mensagens do erro.

        Args:
            codigo: Identificador do erro para consumidores da aplicação.
            mensagem: Descrição legível da regra violada; na exclusão em
                lote, a lista com o motivo de cada recusa.
        """
        super().__init__(mensagem)
        self.codigo = codigo
        self.mensagem = mensagem
