"""Exceções de negócio compartilhadas entre os apps."""


class NegocioError(Exception):
    """Indica que uma regra de negócio impediu a operação."""

    def __init__(
        self,
        mensagem: str | list[str],
        codigo: str,
        status_code: int = 400,
    ) -> None:
        """Guarda a mensagem, o código e o status HTTP do erro.

        Args:
            mensagem: Texto ou lista de textos exibidos ao usuário.
            codigo: Código do erro, em maiúsculas.
            status_code: Status HTTP da resposta.
        """
        super().__init__(mensagem)
        self.mensagem = mensagem
        self.codigo = codigo
        self.status_code = status_code
