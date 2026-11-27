"""Exceções das regras do domínio de eventos."""


class TipoEventoError(ValueError):
    """Representa uma violação das regras de tipo de evento."""

    def __init__(self, codigo: str, mensagem: str) -> None:
        """Configura o código estável e a mensagem do erro.

        Args:
            codigo: Identificador do erro para consumidores da aplicação.
            mensagem: Descrição legível da regra violada.
        """
        super().__init__(mensagem)
        self.codigo = codigo
        self.mensagem = mensagem
