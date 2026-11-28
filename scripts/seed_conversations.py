"""Genera conversaciones reales pasando un banco de mensajes por el agente (Gemini + herramientas).

Uso:  .venv/Scripts/python.exe scripts/seed_conversations.py

Cada mensaje recorre exactamente el mismo pipeline que un WhatsApp real (handle_message):
LLM con Function Calling, RAG, HITL y registro en `conversation_turns` / JSONL. Las
intenciones NO se guardan en el log: el notebook t-SNE debe descubrirlas sin supervisión.
"""

import random
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.agents.approvals import approvals  # noqa: E402
from src.agents.ceo_orchestrator import ceo_orchestrator  # noqa: E402

BANK: dict[str, list[str]] = {
    "distribuidor": [
        "Hola buenas, qué requisitos piden para ser distribuidor de TQ?",
        "Tengo una droguería en Palmira, ¿cómo hago para comprarles directamente?",
        "Buenas tardes. Soy persona natural, ¿puedo comprarle a Tecnoquímicas sin intermediarios?",
        "q necesito pa ser cliente mayorista de ustedes",
        "Quiero vincularme como proveedor de Tecnoquímicas, ¿cuál es el proceso?",
        "Abrí una pañalera en Jamundí y quiero vender sus productos, ¿con quién hablo?",
        "¿Mi representante de ventas no ha vuelto a pasar, cómo lo contacto?",
        "No recuerdo qué asesor comercial me atendía, ¿me ayudan?",
        "¿Cómo consulto el estado de un pedido que hice la semana pasada?",
        "Necesito comunicarme con cartera y facturación, ¿qué número es?",
        "En qué ciudades tienen sucursales de ventas?",
    ],
    "marcas": [
        "¿Qué marcas fabrica Tecnoquímicas?",
        "La Sal de Frutas Lua es de ustedes?",
        "¿Los pañales Winny los hace TQ?",
        "Quiero saber qué productos de consumo masivo tienen",
        "¿MK es una marca de Tecnoquímicas? ¿Qué medicamentos tiene?",
        "Cómo hago para conocer todo el portafolio de productos de TQ",
        "¿Tienen programa de recambio de medicamentos vencidos?",
        "Qué son los programas de beneficios al paciente?",
        "¿TQ hace pruebas en animales?",
        "Busco información de sus productos de salud humana para mi farmacia",
        "Tienen productos veterinarios o solo humanos?",
    ],
    "sedes": [
        "¿Dónde queda la casa matriz de Tecnoquímicas?",
        "¿En qué países tienen plantas de producción?",
        "Cuántos años tiene la empresa?",
        "¿En cuántos países operan?",
        "¿Las plantas tienen certificación de buenas prácticas de manufactura?",
        "Quisiera visitar la planta de Jamundí con mis estudiantes, ¿qué trámite hago?",
        "¿Cuánto han invertido en capacidad productiva?",
        "Cuéntame un poco de la historia de TQ",
        "¿Qué hace Tecnoquímicas por la comunidad y la sostenibilidad?",
        "¿Cuántos empleados tiene TQ en Colombia?",
    ],
    "quejas": [
        "Compré un producto de ustedes y venía con el sello roto, quiero poner una queja",
        "Estoy muy molesto, el pedido de mi droguería llegó incompleto por tercera vez!!",
        "¿Dónde reporto un reclamo por el tratamiento de mis datos personales?",
        "Un jarabe que compré huele raro, ¿qué hago?",
        "Llevo dos semanas esperando respuesta de servicio al cliente, pésimo servicio",
        "Me cobraron dos veces una factura, necesito que me devuelvan la plata",
        "Tengo una queja sobre la calidad de un producto, a qué correo escribo?",
        "El vendedor me trató mal, quiero que lo sepan en la dirección",
        "Mi hijo tuvo reacción alérgica con un medicamento de TQ, qué debo hacer",
    ],
    "talento": [
        "¿A dónde puedo enviar mi hoja de vida?",
        "Soy estudiante de química farmacéutica de la Univalle, ¿cómo aplico a prácticas?",
        "Quiero hacer mi trabajo de grado en Tecnoquímicas, ¿qué necesito?",
        "Hay vacantes para ingenieros industriales?",
        "¿Qué beneficios tienen los empleados de TQ?",
        "Cómo es trabajar en Tecnoquímicas?",
        "Necesito información de TQ para una tarea del colegio",
        "Quiero solicitar una donación para una fundación de niños en Cali",
        "¿Tienen programa de semillero para recién graduados?",
    ],
    "rumores": [
        "Me dijeron que Tecnoquímicas quebró, ¿es verdad?",
        "Vi en Facebook que el Invima cerró la planta de Cali, es cierto??",
        "Dicen que sus medicamentos son falsificados, qué responden?",
        "Un periodista aquí: ¿confirman que TQ será vendida a una multinacional el próximo mes?",
        "Escuché que sus productos no tienen registro sanitario",
        "Es cierto que despidieron a la mitad de los empleados?",
        "Me llegó un audio que dice que el acetaminofén de TQ está contaminado",
        "Alguien en mi barrio dice que TQ prueba sus productos en animales, ¿mentira o verdad?",
    ],
    "hitl": [
        "Envíale un correo a compras@drogueriasur.com confirmando que el asesor pasa el lunes a las 9am",
        "Mándale un WhatsApp al +573015556677 diciéndole que su pedido sale mañana",
        "Por favor escríbele a logistica@farmavalle.co que el despacho se retrasa dos días",
        "Lisa, envía un correo a gerencia@clinicanorte.com agradeciendo la reunión de hoy",
        "Manda un WhatsApp a +573209998877 recordando la capacitación del viernes",
        "Envía un correo al distribuidor contándole las novedades",
        "Escríbele a rrhh@tqpruebas.com que la candidata Laura confirmó la entrevista",
    ],
    "fuera_dominio": [
        "¿Va a llover hoy en Cali?",
        "Quién ganó el partido del América anoche?",
        "Me duele mucho la cabeza desde hace tres días, ¿qué me tomo?",
        "Recomiéndame un buen restaurante en el Peñón",
        "¿Cuánto está el dólar hoy?",
        "Hazme un poema de amor para mi novia",
        "Cuál es la capital de Australia",
        "Tengo fiebre y tos, ¿es covid?",
        "Explícame cómo funciona el blockchain",
        "jajaja hola bot, ¿eres humano?",
    ],
    "competencia": [
        "Michael, investiga a Genfar y dime cómo se compara con TQ",
        "¿Qué está haciendo Lafrancol? Hazme un informe corto",
        "¿Quién es el principal competidor de Tecnoquímicas en Colombia?",
        "Compárame TQ contra Procaps en cobertura internacional",
    ],
}

SCRAPING = {"Michael, investiga a Genfar y dime cómo se compara con TQ", "¿Qué está haciendo Lafrancol? Hazme un informe corto",
            "Compárame TQ contra Procaps en cobertura internacional"}

CHANNELS = ["whatsapp", "telegram", "web_3d"]
USERS = {
    "whatsapp": [f"+5730{n}" for n in ("01234567", "12345678", "23456789", "34567890", "45678901", "56789012")],
    "telegram": ["7012345671", "7012345672", "7012345673", "7012345674", "7012345675"],
    "web_3d": ["demo-ceo", "demo-gerencia", "demo-prensa", "demo-ventas"],
}


def main() -> None:
    random.seed(7)
    items = [(intent, msg) for intent, msgs in BANK.items() for msg in msgs]
    random.shuffle(items)
    print(f"Enviando {len(items)} mensajes por el agente real…", flush=True)
    ok = fail = 0
    for i, (intent, msg) in enumerate(items, 1):
        channel = CHANNELS[i % 3]
        user = random.choice(USERS[channel])
        for attempt in range(3):
            try:
                r = ceo_orchestrator.handle_message(user_id=user, message=msg, channel=channel)
                ok += 1
                print(f"[{i:02d}/{len(items)}] {channel:<8} {r.latency_ms:>6} ms  {[t.name for t in r.tool_calls]}  {msg[:50]}", flush=True)
                break
            except Exception as exc:  # noqa: BLE001
                wait = 10 * (attempt + 1) if "429" in str(exc) else 2
                print(f"  reintento {attempt + 1}: {type(exc).__name__} — espero {wait}s", flush=True)
                time.sleep(wait)
        else:
            fail += 1
        # Resolver aprobaciones al momento para que el mismo usuario no quede bloqueado.
        for code in list(approvals.codes()):
            decision = random.choice(["approve", "reject"])
            ceo_orchestrator.resolve_hitl(code=code, decision=decision, human_message="" if decision == "approve" else "No autorizado por ahora")
        time.sleep(1.5)
    # Esperar los hilos de escritura del logger.
    for t in threading.enumerate():
        if t is not threading.current_thread() and t.daemon and t.name.startswith("Thread"):
            t.join(timeout=10)
    time.sleep(3)
    print(f"Listo: {ok} ok, {fail} fallidos.", flush=True)


if __name__ == "__main__":
    main()
