"""Erro de regra de negócio compartilhado entre os apps."""

from collections.abc import Iterable


class ErroDominio(Exception):  # noqa: N818
    """Regra de negócio que impede a operação."""

    def __init__(
        self,
        codigo: str,
        mensagem: str,
        detalhes: Iterable[object] | None = None,
    ) -> None:
        """Cria o erro.

        Args:
            codigo: Código do erro, para quem chama tratar cada caso.
            mensagem: Texto que pode ser mostrado ao usuário.
            detalhes: O que causou o erro, como as violações de uma
                validação.
        """
        super().__init__(mensagem)
        self.codigo = codigo
        self.mensagem = mensagem
        self.detalhes = list(detalhes or [])


class NegocioError(Exception):
    """Indica que uma regra de negócio impediu a operação."""

    def __init__(
        self,
        mensagem: str | list[str],
        codigo: str,
        status_code: int = 400,
        detalhes: list[dict[str, object]] | None = None,
    ) -> None:
        """Guarda a mensagem, o código e o status HTTP do erro.

        Args:
            mensagem: Texto ou lista de textos exibidos ao usuário.
            codigo: Código do erro, em maiúsculas.
            status_code: Status HTTP da resposta.
            detalhes: Informações adicionais sobre os erros de validação.
        """
        super().__init__(mensagem)
        self.mensagem = mensagem
        self.codigo = codigo
        self.status_code = status_code
        self.detalhes = detalhes or []
