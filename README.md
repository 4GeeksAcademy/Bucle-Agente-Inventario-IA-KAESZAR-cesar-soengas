# Arrancar el sistema

## Cómo debe arrancar

- La API debe estar en ejecución antes de iniciar el agente.
- Necesitas dos terminales abiertas al mismo tiempo: una para la API y otra para el agente.

### Terminal 1 — arrancar la API

```bash
uvicorn api.app:app --reload
```

### Terminal 2 — arrancar el agente

```bash
python agent.py
```

## Detener el sistema

Pulsa `Ctrl + C` en cada terminal para detener el proceso correspondiente. Detén primero el agente y luego la API. El fichero `conversation_log.csv` se escribe de forma incremental, por lo que no se pierde ningún dato al detener la ejecución a mitad de sesión.

## Relanzar el agente

Ejecuta `python agent.py` de nuevo en el Terminal 2. No es necesario reiniciar la API. El agente iniciará una nueva sesión, pero todo el historial de conversaciones anteriores permanecerá intacto en `conversation_log.csv`: las filas nuevas siempre se añaden, nunca se sobreescriben.

## Instalar dependencias

Con el entorno listo, instala las dependencias:

```bash
uv add fastapi uvicorn openai python-dotenv
```
