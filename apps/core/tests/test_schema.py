"""Testes da documentação OpenAPI."""

from typing import Any, cast

from django.test import SimpleTestCase
from django.urls import reverse


class OpenAPITest(SimpleTestCase):
    """Confere os contratos publicados."""

    def _schema(self) -> dict[str, Any]:
        resposta = self.client.get(reverse("schema"), {"format": "json"})
        self.assertEqual(resposta.status_code, 200)
        return cast(dict[str, Any], resposta.json())

    def test_exclusao_em_lote_documenta_o_corpo(self) -> None:
        """A exclusão em lote mostra onde informar os identificadores."""
        operacao = self._schema()["paths"]["/api/v1/eventos/"]["delete"]

        corpo = operacao["requestBody"]["content"]["application/json"]
        self.assertIn("schema", corpo)

    def test_delete_sem_o_pedido_nao_ganha_corpo(self) -> None:
        """Só as views que pedem têm corpo em DELETE."""
        paths = self._schema()["paths"]
        deletes = [
            rota
            for rota, operacoes in paths.items()
            if "delete" in operacoes and "requestBody" in operacoes["delete"]
        ]

        self.assertEqual(
            sorted(deletes),
            [
                "/api/v1/calendarios/tipos-feriado/excluir",
                "/api/v1/calendarios/tipos/excluir",
                "/api/v1/eventos/",
                "/api/v1/eventos/tipos-de-evento/excluir/",
                "/api/v1/reaberturas/",
            ],
        )

    def test_operacoes_documentam_bearer_e_erros(self) -> None:
        """Documenta Bearer e os retornos 401 e 403 das rotas protegidas."""
        caminhos = self._schema()["paths"]
        bimestres = "/api/v1/bimestres/calendarios/{tipo_calendario_uuid}"
        rotas = (
            ("/api/v1/calendarios/tipos", {"get", "post"}),
            ("/api/v1/calendarios/tipos-feriado", {"get", "post"}),
            (
                "/api/v1/calendarios/tipos-feriado/{codigo_uuid}",
                {"get", "put", "delete"},
            ),
            ("/api/v1/calendarios/tipos-feriado/excluir", {"delete"}),
            (bimestres, {"get", "post", "put"}),
        )
        for caminho, metodos in rotas:
            with self.subTest(caminho=caminho):
                self.assertEqual(set(caminhos[caminho]), metodos)
                for metodo, operacao in caminhos[caminho].items():
                    with self.subTest(metodo=metodo):
                        self.assertEqual(
                            operacao["security"], [{"Bearer": []}]
                        )
                        self.assertIn("401", operacao["responses"])
                        self.assertIn("403", operacao["responses"])
                        if caminho == bimestres:
                            self.assertEqual(
                                {p["name"] for p in operacao["parameters"]},
                                {"tipo_calendario_uuid"},
                            )
