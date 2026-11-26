"""Consultas SQL parametrizadas, usadas só pelo repository."""

SQL_TIPO_CALENDARIO = """
    SELECT id, ano_letivo, periodo, id_modalidade, semestre
      FROM tipo_calendario
     WHERE id = %s
       AND NOT excluido
"""

SQL_BIMESTRES = """
    SELECT bimestre, periodo_inicio, periodo_fim
      FROM periodo_escolar
     WHERE tipo_calendario_id = %s
     ORDER BY bimestre
"""

SQL_EVENTOS = """
    SELECT e.id,
           t.codigo,
           t.letivo,
           t.local_ocorrencia,
           CAST(e.letivo AS INTEGER),
           e.data_inicio,
           e.data_fim,
           e.dre_id,
           e.ue_id
      FROM evento e
      JOIN evento_tipo t ON t.id = e.tipo_evento_id
     WHERE e.tipo_calendario_id = %s
       AND e.status = %s
       AND NOT e.excluido
       AND t.ativo
       AND NOT t.excluido
       AND ((e.dre_id IS NULL AND e.ue_id IS NULL) OR e.ue_id = %s)
     ORDER BY e.data_inicio, e.id
"""

SQL_FERIADOS_FIXOS = """
    SELECT data_feriado, nome
      FROM feriado_calendario
     WHERE CAST(tipo AS TEXT) = %s
       AND ativo
       AND NOT excluido
     ORDER BY data_feriado
"""

SQL_ALTERACOES = """
    SELECT criado_em, alterado_em
      FROM tipo_calendario
     WHERE id = %s
     UNION ALL
    SELECT criado_em, alterado_em
      FROM periodo_escolar
     WHERE tipo_calendario_id = %s
     UNION ALL
    SELECT criado_em, alterado_em
      FROM evento
     WHERE tipo_calendario_id = %s
       AND ((dre_id IS NULL AND ue_id IS NULL) OR ue_id = %s)
"""

SQL_DRE_DA_UE = """
    SELECT dre_id
      FROM evento
     WHERE ue_id = %s
       AND dre_id IS NOT NULL
     ORDER BY id DESC
     LIMIT 1
"""
