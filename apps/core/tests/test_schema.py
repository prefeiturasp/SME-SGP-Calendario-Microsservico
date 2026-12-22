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

    def test_abrangencia_calendarios_documenta_itens_da_pagina(self) -> None:
        """Expõe no schema os campos dos calendários por abrangência."""
        schema = self._schema()
        resposta = schema["paths"]["/api/v1/abrangencia/calendarios"]["get"][
            "responses"
        ]["200"]["content"]["application/json"]["schema"]

        self.assertEqual(
            resposta["$ref"],
            "#/components/schemas/CalendariosAbrangenciaResposta",
        )
        pagina = schema["components"]["schemas"][
            "CalendariosAbrangenciaResposta"
        ]
        self.assertEqual(
            pagina["properties"]["itens"]["items"]["$ref"],
            "#/components/schemas/TipoCalendarioAbrangenciaItem",
        )

    def test_abrangencia_calendarios_descreve_modalidades(self) -> None:
        """Relaciona os códigos de modalidade com os nomes do legado."""
        operacao = self._schema()["paths"]["/api/v1/abrangencia/calendarios"][
            "get"
        ]
        modalidade = next(
            parametro
            for parametro in operacao["parameters"]
            if parametro["name"] == "modalidade"
        )

        self.assertEqual(
            modalidade["schema"]["enum"],
            [1, 3, 4, 5, 6, 7, 8, 9, 10],
        )
        for descricao in (
            "`1` - Educação Infantil",
            "`3` - Educação de Jovens e Adultos",
            "`4` - CIEJA",
            "`5` - Ensino Fundamental",
            "`6` - Ensino Médio",
            "`7` - CMCT",
            "`8` - MOVA",
            "`9` - ETEC",
            "`10` - CELP",
        ):
            self.assertIn(descricao, modalidade["description"])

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

    def test_fechamento_documenta_bearer_e_validacoes(self) -> None:
        """A rota informa o Bearer e os erros do domínio."""
        schema = self._schema()
        operacoes = schema["paths"]["/api/v1/periodos/fechamentos/aberturas"]
        esquemas = schema["components"]["securitySchemes"]
        self.assertIn("ApiKey", esquemas)
        self.assertIn("Bearer", esquemas)
        self.assertNotIn("ApiKeyFechamento", esquemas)
        self.assertNotIn("BearerFechamento", esquemas)

        for metodo in ("get", "post"):
            operacao = operacoes[metodo]
            self.assertEqual(
                operacao["security"],
                [{"Bearer": []}],
            )
            self.assertEqual(
                set(operacao["responses"]), {"200", "400", "401", "403", "404"}
            )
            exemplos = operacao["responses"]["400"]["content"][
                "application/json"
            ]["examples"]
            self.assertIn("AplicaçãoInválida", exemplos)
            self.assertIn("BimestreDuplicado", exemplos)
