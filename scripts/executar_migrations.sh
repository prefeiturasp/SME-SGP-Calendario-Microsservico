#!/bin/sh

set -e

echo "==> makemigrations para os apps de dominio"
python manage.py makemigrations calendario eventos motor_dias_letivos

echo "==> migrate banco do calendario"
python manage.py migrate --fake-initial

echo "==> Migrations concluidas."
