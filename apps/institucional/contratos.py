"""Contratos internos dos dados institucionais."""

from typing import TypedDict


class DreInstitucional(TypedDict):
    """Dados de uma Diretoria Regional de Educação."""

    codigo: str
    nome: str
    sigla: str


class UeInstitucional(TypedDict):
    """Dados de uma unidade escolar e de sua DRE."""

    codigo: str
    nome: str
    dre_codigo: str
    dre_nome: str
    dre_sigla: str
    tipo_escola: str
    sigla_tipo_escola: str
    codigo_tipo_escola: int
    tipo_escola_id: int | None
    tipo_unidade_id: int | None
    subprefeitura_id: int | None
    dre_id: str
    codigo_integracao: str | None
