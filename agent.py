import csv
import json
import os
import sys
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

from dotenv import load_dotenv
from openai import OpenAI


BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

LOG_PATH = BASE_DIR / "conversation_log.csv"
API_BASE_URL = os.getenv("INVENTORY_API_URL", "http://127.0.0.1:8000").rstrip("/")
MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-20b")
LLM_BASE_URL = "https://api.groq.com/openai/v1"
MAX_ITERATIONS = 8
LOG_FIELDS = ["actor", "message", "tool_call", "timestamp"]

SYSTEM_PROMPT = """Eres un asistente conversacional de inventario para una tienda con dos locales.
Responde siempre en español, de forma clara y directa. Usa las herramientas para consultar
o modificar datos; nunca afirmes que una acción se completó sin haber recibido el resultado.

El endpoint de actualización establece la cantidad final (no suma ni resta). Para registrar
una entrega o una venta de un producto existente, consulta primero el inventario, identifica
el producto correcto y actualiza su cantidad sumando la entrega o restando la venta. Si no
existe y se registra una entrega, puedes darlo de alta. No permitas que el stock quede negativo;
si una venta supera el stock disponible, informa la cantidad existente y pide confirmación antes
de registrar una cantidad distinta. Si hay productos homónimos en distintos locales, pregunta
cuál corresponde en lugar de elegir uno arbitrariamente. Para preguntas sobre stock, consulta
la API. Si falta información necesaria, pregunta al usuario antes de ejecutar una acción."""

TOOLS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "get_inventory",
            "description": "Obtiene la lista completa de productos y sus cantidades actuales. Úsala antes de actualizar el stock de un producto existente.",
            "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "add_product",
            "description": "Registra un producto nuevo en el inventario.",
            "parameters": {
                "type": "object",
                "properties": {
                    "name": {"type": "string", "description": "Nombre del producto"},
                    "quantity": {"type": "number", "description": "Cantidad inicial"},
                    "unit": {"type": "string", "description": "Unidad de medida, por ejemplo unidades, kg o litros"},
                    "location": {"type": "string", "description": "Local donde se encuentra; si no se especifica, usa general"},
                    "low_stock_threshold": {"type": "number", "description": "Umbral de alerta de stock bajo; si no se especifica, usa 5"},
                },
                "required": ["name", "quantity", "unit"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "update_stock",
            "description": "Establece la cantidad final de un producto existente. Requiere el ID del producto y la cantidad final, no el incremento o decremento.",
            "parameters": {
                "type": "object",
                "properties": {
                    "product_id": {"type": "string", "description": "ID exacto obtenido al consultar el inventario"},
                    "quantity": {"type": "number", "description": "Nueva cantidad total del producto"},
                },
                "required": ["product_id", "quantity"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_low_stock_alerts",
            "description": "Obtiene los productos cuya cantidad está en o por debajo de su umbral de stock bajo.",
            "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
        },
    },
]


def log_event(actor: str, message: str, tool_call: str = "") -> None:
    """Append one conversation event to the CSV log."""
    file_exists = LOG_PATH.exists()
    with LOG_PATH.open("a", newline="", encoding="utf-8") as log_file:
        writer = csv.DictWriter(log_file, fieldnames=LOG_FIELDS)
        if not file_exists or LOG_PATH.stat().st_size == 0:
            writer.writeheader()
        writer.writerow(
            {
                "actor": actor,
                "message": message,
                "tool_call": tool_call,
                "timestamp": datetime.now().astimezone().isoformat(),
            }
        )


def call_inventory_api(tool_name: str, arguments: dict[str, Any]) -> Any:
    """Call a fixed inventory API endpoint selected by the tool name."""
    routes: dict[str, tuple[str, str]] = {
        "get_inventory": ("GET", "/inventory"),
        "add_product": ("POST", "/inventory"),
        "update_stock": (
            "PATCH",
            f"/inventory/{quote(str(arguments.get('product_id', '')), safe='')}",
        ),
        "get_low_stock_alerts": ("GET", "/inventory/alerts"),
    }
    if tool_name not in routes:
        raise ValueError(f"Herramienta no reconocida: {tool_name}")

    method, path = routes[tool_name]
    body = None
    if method in {"POST", "PATCH"}:
        body = json.dumps(arguments).encode("utf-8")
    request = Request(
        f"{API_BASE_URL}{path}",
        data=body,
        headers={"Content-Type": "application/json"},
        method=method,
    )

    try:
        with urlopen(request, timeout=15) as response:
            response_body = response.read().decode("utf-8")
            return json.loads(response_body) if response_body else {"status": "ok"}
    except HTTPError as error:
        error_body = error.read().decode("utf-8", errors="replace")
        return {"error": f"La API respondió HTTP {error.code}", "detail": error_body}
    except URLError as error:
        return {"error": "No se pudo conectar con la API", "detail": str(error.reason)}


def run_turn(client: OpenAI, messages: list[dict[str, Any]], user_text: str) -> str:
    """Run one Observe → Think → Act → Update cycle until a final answer is produced."""
    messages.append({"role": "user", "content": user_text})
    log_event("user", user_text)

    for iteration in range(1, MAX_ITERATIONS + 1):
        try:
            completion = client.chat.completions.create(
                model=MODEL,
                messages=messages,
                tools=TOOLS,
                tool_choice="auto",
            )
        except Exception as error:
            error_message = f"No se pudo consultar el modelo: {error}"
            log_event("agent", error_message)
            return error_message

        assistant_message = completion.choices[0].message
        messages.append(assistant_message.model_dump(exclude_none=True))

        if not assistant_message.tool_calls:
            final_text = assistant_message.content or "No he podido generar una respuesta."
            log_event("agent", final_text)
            return final_text

        for tool_call in assistant_message.tool_calls:
            tool_name = tool_call.function.name
            raw_arguments = tool_call.function.arguments or "{}"
            decision = f"Iteración {iteration}: el modelo seleccionó {tool_name} con argumentos {raw_arguments}"
            log_event("agent", decision, tool_name)

            try:
                arguments = json.loads(raw_arguments)
                result = call_inventory_api(tool_name, arguments)
            except (json.JSONDecodeError, TypeError, ValueError) as error:
                result = {"error": f"No se pudo ejecutar la herramienta: {error}"}

            result_text = json.dumps(result, ensure_ascii=False)
            log_event("tool", result_text, tool_name)
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": tool_call.id,
                    "content": result_text,
                }
            )

    limit_message = f"He alcanzado el límite de {MAX_ITERATIONS} iteraciones. ¿Puedes concretar la solicitud?"
    log_event("agent", limit_message)
    return limit_message


def main() -> None:
    groq_api_key = os.getenv("GROQ_API_KEY")
    if not groq_api_key:
        print("Falta GROQ_API_KEY. Añádela al archivo .env para iniciar el agente.")
        sys.exit(1)

    client = OpenAI(api_key=groq_api_key, base_url=LLM_BASE_URL)
    messages: list[dict[str, Any]] = [{"role": "system", "content": SYSTEM_PROMPT}]
    print("Agente de inventario listo. Escribe 'salir' para terminar.")

    while True:
        try:
            user_text = input("Carla: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nSesión finalizada.")
            break

        if not user_text:
            continue
        if user_text.lower() in {"salir", "exit", "quit"}:
            print("Sesión finalizada.")
            break

        response = run_turn(client, messages, user_text)
        print(f"Agente: {response}")


if __name__ == "__main__":
    main()
