# ADR 0007: Auto-extensión con aprobación humana e inspección AST

- Estado: aceptada, con riesgo residual asumido por el dueño del proyecto
- Fecha: 2026-11-27

## Contexto

Los usuarios piden tareas que ninguna herramienta cubre (conversión de divisas, cálculo de carga de pallets, agendamiento). Sin una herramienta, el modelo tiende a improvisar o a afirmar que hizo algo que no hizo. El dueño quiere que el sistema aprenda capacidades nuevas en caliente. Generar y ejecutar código a partir de mensajes de terceros es, por definición, ejecución remota de código.

## Decisión

Un ciclo con dos cerraduras, implementado en `src/agents/self_extend.py` y `src/tools/capability_requests.py`:

1. Ante una tarea legítima sin herramienta, el agente llama `request_new_capability`. La herramienta registra la solicitud con el canal y el usuario (`current_requester`), avisa al dueño y le indica al modelo que diga con honestidad que aún no puede hacerlo.
2. **Primera cerradura:** solo el dueño puede activar la construcción con `CREAR <ID>` (se comprueba con `is_owner`).
3. El constructor escribe una herramienta bajo un contrato estricto: un `args_schema` Pydantic, `@tool`, salida de texto y errores devueltos como `ERROR_HERRAMIENTA`. Se usa Claude Code CLI en modo `-p` con solo `Read,Glob,Grep` permitidos; si no está disponible o falla, Gemini.
4. **Segunda cerradura:** `inspect_code` recorre el AST, aplica una lista blanca de imports (`httpx`, `datetime`, `pydantic`, `src.rag.vector_store`, entre otros) y prohíbe `open`, `eval`, `exec`, `compile`, `__import__`, `getattr` y atributos dunder. Después se importa el módulo y se exige un `BaseTool` con `args_schema` y nombre único.
5. `CEOOrchestrator.add_tools` reconstruye el grafo sin reiniciar y se re-ejecuta la petición original. Al arrancar, las herramientas aprendidas se recargan y se vuelven a inspeccionar.

## Consecuencias

- En la prueba del 27/11/2026, la inspección rechazó el primer intento de Claude Code porque usaba `__name__` en un bloque `if __name__ == "__main__"`. El constructor recibió la lista de problemas y el segundo intento se aceptó: `calcular_cajas_por_pallet`, 154 líneas, 98 s.
- Con Gemini como constructor, `convertir_cop_a_usd` se generó y ejecutó contra una API pública de tasas de cambio.
- Riesgo residual: el código aprobado corre en el mismo proceso. Una lista blanca de AST no es un sandbox. `httpx` permite enviar datos a internet, y combinaciones de módulos permitidos podrían eludir la inspección. Se acepta para un entorno académico de un solo dueño.
- La construcción tarda entre 1 y 2 minutos, así que en la demo se lanza temprano.
- La prueba `test_self_extend_inspection_blocks_dangerous_code` verifica que se bloquean `os`, `subprocess`, `open`, `eval`, `pathlib` y el acceso dunder.

## Alternativas consideradas

- **Registrar la solicitud y que un desarrollador la implemente fuera de línea.** Era la propuesta inicial, la más segura. Se mantiene como modo por defecto si el dueño no responde `CREAR`.
- **Sandbox real (contenedor o proceso aislado con red restringida).** Sería la opción correcta para producción; no cabía en el tiempo disponible.
- **Permitir que Claude Code edite el repositorio directamente.** Descartada: pierde el punto de control de la inspección.
