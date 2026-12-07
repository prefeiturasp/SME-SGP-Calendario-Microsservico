"""Configurações Django do SME-SGP-Calendario-Microsservico.

Todo valor que muda entre ambientes vem de variáveis de ambiente.
As variáveis suportadas estão documentadas no ``.env.example``.
"""

import os
import sys
import urllib.parse
from pathlib import Path
from typing import Any

from corsheaders.defaults import default_headers

BASE_DIR = Path(__file__).resolve().parent.parent


def _ler_booleano(nome: str, padrao: str = "0") -> bool:
    """Lê uma variável de ambiente booleana.

    Args:
        nome: Nome da variável de ambiente.
        padrao: Valor usado quando a variável não está definida.

    Returns:
        True se o valor for ``1`` ou ``true`` (sem diferenciar
        maiúsculas), False caso contrário.
    """
    return os.environ.get(nome, padrao).strip().lower() in ("1", "true")


# Segurança. Sem DJANGO_SECRET_KEY o servidor não sobe: ver
# config/wsgi.py.
SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "")
DEBUG = _ler_booleano("DJANGO_DEBUG")
ALLOWED_HOSTS = [
    host.strip()
    for host in os.environ.get("DJANGO_ALLOWED_HOSTS", "").split(",")
    if host.strip()
]

# Autenticação entre serviços.
API_KEY = os.environ.get("API_KEY", "")
API_KEY_HEADER = os.environ.get("API_KEY_HEADER", "X-API-Key")
BEARER_TOKEN_SIGNING_KEY = os.environ.get("BEARER_TOKEN_SIGNING_KEY", "")
BEARER_TOKEN_ISSUER = os.environ.get("BEARER_TOKEN_ISSUER", "")
BEARER_TOKEN_AUDIENCE = os.environ.get("BEARER_TOKEN_AUDIENCE", "")
BEARER_TOKEN_ALGORITHMS = [
    algoritmo.strip()
    for algoritmo in os.environ.get("BEARER_TOKEN_ALGORITHMS", "HS256").split(
        ","
    )
    if algoritmo.strip()
]

RABBITMQ_URL = os.environ.get("RABBITMQ_URL", "")
RABBITMQ_EXCHANGE = os.environ.get(
    "RABBITMQ_EXCHANGE", "sme.sgp.calendario.integracao"
)
RABBITMQ_EXCHANGE_TYPE = os.environ.get("RABBITMQ_EXCHANGE_TYPE", "direct")
RABBITMQ_QUEUE = os.environ.get(
    "RABBITMQ_QUEUE", "sme.sgp.calendario.integrador.outbox"
)
RABBITMQ_ROUTING_KEY = os.environ.get(
    "RABBITMQ_ROUTING_KEY", "calendario.outbox.disponivel"
)
RABBITMQ_DEAD_LETTER_EXCHANGE = os.environ.get(
    "RABBITMQ_DEAD_LETTER_EXCHANGE", "sme.sgp.calendario.erros"
)
RABBITMQ_DEAD_LETTER_QUEUE = os.environ.get(
    "RABBITMQ_DEAD_LETTER_QUEUE",
    "sme.sgp.calendario.integrador.outbox.dlq",
)
RABBITMQ_DEAD_LETTER_ROUTING_KEY = os.environ.get(
    "RABBITMQ_DEAD_LETTER_ROUTING_KEY", "calendario.outbox.erro"
)
RABBITMQ_CONNECTION_TIMEOUT = float(
    os.environ.get("RABBITMQ_CONNECTION_TIMEOUT", "5")
)
RABBITMQ_BLOCKED_CONNECTION_TIMEOUT = float(
    os.environ.get("RABBITMQ_BLOCKED_CONNECTION_TIMEOUT", "10")
)
RABBITMQ_HEARTBEAT = int(os.environ.get("RABBITMQ_HEARTBEAT", "60"))
RABBITMQ_PUBLICATION_ATTEMPTS = int(
    os.environ.get("RABBITMQ_PUBLICATION_ATTEMPTS", "3")
)
RABBITMQ_RETRY_INITIAL_DELAY = float(
    os.environ.get("RABBITMQ_RETRY_INITIAL_DELAY", "0.2")
)
RABBITMQ_RETRY_MAX_DELAY = float(
    os.environ.get("RABBITMQ_RETRY_MAX_DELAY", "1")
)
RABBITMQ_CA_CERTIFICATE = os.environ.get("RABBITMQ_CA_CERTIFICATE", "")

RABBITMQ_URL = os.environ.get("RABBITMQ_URL", "")
RABBITMQ_EXCHANGE = os.environ.get(
    "RABBITMQ_EXCHANGE", "sme.sgp.calendario.integracao"
)
RABBITMQ_EXCHANGE_TYPE = os.environ.get("RABBITMQ_EXCHANGE_TYPE", "direct")
RABBITMQ_QUEUE = os.environ.get(
    "RABBITMQ_QUEUE", "sme.sgp.calendario.integrador.outbox"
)
RABBITMQ_ROUTING_KEY = os.environ.get(
    "RABBITMQ_ROUTING_KEY", "calendario.outbox.disponivel"
)
RABBITMQ_DEAD_LETTER_EXCHANGE = os.environ.get(
    "RABBITMQ_DEAD_LETTER_EXCHANGE", "sme.sgp.calendario.erros"
)
RABBITMQ_DEAD_LETTER_QUEUE = os.environ.get(
    "RABBITMQ_DEAD_LETTER_QUEUE",
    "sme.sgp.calendario.integrador.outbox.dlq",
)
RABBITMQ_DEAD_LETTER_ROUTING_KEY = os.environ.get(
    "RABBITMQ_DEAD_LETTER_ROUTING_KEY", "calendario.outbox.erro"
)
RABBITMQ_CONNECTION_TIMEOUT = float(
    os.environ.get("RABBITMQ_CONNECTION_TIMEOUT", "5")
)
RABBITMQ_BLOCKED_CONNECTION_TIMEOUT = float(
    os.environ.get("RABBITMQ_BLOCKED_CONNECTION_TIMEOUT", "10")
)
RABBITMQ_HEARTBEAT = int(os.environ.get("RABBITMQ_HEARTBEAT", "60"))
RABBITMQ_PUBLICATION_ATTEMPTS = int(
    os.environ.get("RABBITMQ_PUBLICATION_ATTEMPTS", "3")
)
RABBITMQ_RETRY_INITIAL_DELAY = float(
    os.environ.get("RABBITMQ_RETRY_INITIAL_DELAY", "0.2")
)
RABBITMQ_RETRY_MAX_DELAY = float(
    os.environ.get("RABBITMQ_RETRY_MAX_DELAY", "1")
)
RABBITMQ_CA_CERTIFICATE = os.environ.get("RABBITMQ_CA_CERTIFICATE", "")
OUTBOX_PUBLICATION_ENABLED = (
    False
    if "test" in sys.argv
    else _ler_booleano("OUTBOX_PUBLICATION_ENABLED", "true")
)

RABBITMQ_URL = os.environ.get("RABBITMQ_URL", "")
RABBITMQ_EXCHANGE = os.environ.get(
    "RABBITMQ_EXCHANGE", "sme.sgp.calendario.integracao"
)
RABBITMQ_EXCHANGE_TYPE = os.environ.get("RABBITMQ_EXCHANGE_TYPE", "direct")
RABBITMQ_QUEUE = os.environ.get(
    "RABBITMQ_QUEUE", "sme.sgp.calendario.integrador.outbox"
)
RABBITMQ_ROUTING_KEY = os.environ.get(
    "RABBITMQ_ROUTING_KEY", "calendario.outbox.disponivel"
)
RABBITMQ_DEAD_LETTER_EXCHANGE = os.environ.get(
    "RABBITMQ_DEAD_LETTER_EXCHANGE", "sme.sgp.calendario.erros"
)
RABBITMQ_DEAD_LETTER_QUEUE = os.environ.get(
    "RABBITMQ_DEAD_LETTER_QUEUE",
    "sme.sgp.calendario.integrador.outbox.dlq",
)
RABBITMQ_DEAD_LETTER_ROUTING_KEY = os.environ.get(
    "RABBITMQ_DEAD_LETTER_ROUTING_KEY", "calendario.outbox.erro"
)
RABBITMQ_CONNECTION_TIMEOUT = float(
    os.environ.get("RABBITMQ_CONNECTION_TIMEOUT", "5")
)
RABBITMQ_BLOCKED_CONNECTION_TIMEOUT = float(
    os.environ.get("RABBITMQ_BLOCKED_CONNECTION_TIMEOUT", "10")
)
RABBITMQ_HEARTBEAT = int(os.environ.get("RABBITMQ_HEARTBEAT", "60"))
RABBITMQ_PUBLICATION_ATTEMPTS = int(
    os.environ.get("RABBITMQ_PUBLICATION_ATTEMPTS", "3")
)
RABBITMQ_RETRY_INITIAL_DELAY = float(
    os.environ.get("RABBITMQ_RETRY_INITIAL_DELAY", "0.2")
)
RABBITMQ_RETRY_MAX_DELAY = float(
    os.environ.get("RABBITMQ_RETRY_MAX_DELAY", "1")
)
RABBITMQ_CA_CERTIFICATE = os.environ.get("RABBITMQ_CA_CERTIFICATE", "")
OUTBOX_PUBLICATION_ENABLED = (
    False
    if "test" in sys.argv
    else _ler_booleano("OUTBOX_PUBLICATION_ENABLED", "true")
)

INSTALLED_APPS = [
    "django.contrib.staticfiles",
    "corsheaders",
    "rest_framework",
    "drf_spectacular",
    "apps.core",
    "apps.calendario",
    "apps.eventos",
    "apps.motor_dias_letivos",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "apps.core.middleware.VerificarProtecaoDaApiMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
]

CORS_ALLOWED_ORIGINS = [
    origin.strip()
    for origin in os.environ.get("CORS_ALLOWED_ORIGINS", "").split(",")
    if origin.strip()
]
CORS_ALLOW_CREDENTIALS = _ler_booleano("CORS_ALLOW_CREDENTIALS", "true")
CORS_ALLOW_HEADERS = (*default_headers, API_KEY_HEADER.lower())
CORS_EXPOSE_HEADERS = ["Content-Disposition", "X-Mensagem"]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

# Banco de dados.
_DB_POOL_SIZE = int(os.environ.get("DB_POOL_SIZE", "5"))
_POOL_OPTIONS: dict[str, Any] = {
    "POOL_SIZE": _DB_POOL_SIZE,
    "MAX_OVERFLOW": 0,
    "POOL_TIMEOUT": 30,
    "POOL_RECYCLE": 1800,
    "PRE_PING": True,
}


def _url_para_bd(url: str, search_path: str = "") -> dict[str, Any]:
    """Converte a URL do banco do Calendário em configuração Django.

    Args:
        url: URL PostgreSQL no formato
            ``postgresql://usuario:senha@host:porta/nome_banco``.
        search_path: Schemas em que as tabelas são procuradas, separados
            por vírgula; vazio mantém o padrão do usuário do banco.

    Returns:
        Dicionário de configuração do Django com pool de conexões via
        ``dj_db_conn_pool``. Sem URL, retorna SQLite em memória.
    """
    if not url:
        return {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}

    partes = urllib.parse.urlparse(url)
    banco = {
        "ENGINE": "dj_db_conn_pool.backends.postgresql",
        "NAME": partes.path.lstrip("/"),
        "USER": urllib.parse.unquote(partes.username or ""),
        "PASSWORD": urllib.parse.unquote(partes.password or ""),
        "HOST": partes.hostname or "",
        "PORT": str(partes.port or ""),
        "OPTIONS": {"options": "-c search_path=calendario,public"},
        "POOL_OPTIONS": _POOL_OPTIONS,
    }
    if search_path:
        banco["OPTIONS"] = {"options": f"-c search_path={search_path}"}
    return banco


if "test" in sys.argv or _ler_booleano("USE_SQLITE_TEST"):
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": ":memory:",
        }
    }
else:
    DATABASES = {
        "default": _url_para_bd(
            os.environ.get("URL_BANCO_CALENDARIO", ""),
            os.environ.get("BANCO_SCHEMA", "calendario,public"),
        ),
    }

LANGUAGE_CODE = "pt-br"
TIME_ZONE = "America/Sao_Paulo"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

TEST_RUNNER = "apps.calendario.tests.runner.CalendarioTestRunner"

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "apps.core.authentication.AutenticacaoApiKey",
    ],
    "EXCEPTION_HANDLER": "apps.core.api.excecoes.tratar_excecao",
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
    "DEFAULT_SCHEMA_CLASS": "apps.core.schema.AutoSchema",
    "UNAUTHENTICATED_USER": None,
    "UNAUTHENTICATED_TOKEN": None,
}

SPECTACULAR_SETTINGS = {
    "TITLE": "SME-SGP-Calendario-Microsservico API",
    "DESCRIPTION": "API do Calendário Escolar do SGP.",
    "VERSION": "0.1.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "APPEND_COMPONENTS": {
        "securitySchemes": {
            "ApiKey": {
                "type": "apiKey",
                "in": "header",
                "name": API_KEY_HEADER,
            },
        },
    },
}
