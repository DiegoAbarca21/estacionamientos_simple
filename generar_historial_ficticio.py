"""
Genera un HISTORIAL FICTICIO de prueba para el dashboard (exigido en la opción A).

    python generar_historial_ficticio.py

- Borra los datos de operación (liberaciones, bloqueos, reservas, historial,
  usuarios) y vuelve a crear los clientes.
- Simula 3 semanas de operación hasta hoy usando los MISMOS métodos de la clase
  Sistema, por lo que todo respeta las reglas de negocio.
- Todo lo generado queda marcado con origen = FICTICIO (en reservas.csv y en
  historial.csv) y los clientes extra se llaman "Cliente ficticio ...", para no
  confundirlos con observaciones reales. Lo que se haga después en la
  interfaz queda marcado como REAL.
"""
import heapq
import os
import random
from datetime import datetime, time, timedelta

import datos
from modelos import ASIGNADA, PENDIENTE, inicio_de_bloque
from sistema import Sistema

SEMILLA = 2026
DIAS_SIMULADOS = 21
CLIENTES_BASE = [
    ("C01", "Camila Rojas", "KLRT45"), ("C02", "Matías González", "HJPK22"),
    ("C03", "Valentina Muñoz", "FXZD81"), ("C04", "Benjamín Soto", "GGTR19"),
    ("C05", "Fernanda Díaz", "LPKW63"), ("C06", "Joaquín Pérez", "BB4521"),
    ("C07", "Antonia Contreras", "JRDS70"), ("C08", "Tomás Silva", "KTWY38"),
    ("C09", "Isidora Morales", "CZ8812"), ("C10", "Vicente Araya", "HSPL94"),
]
LETRAS = "BCDFGHJKLPRSTVWXYZ"


def reiniciar_archivos():
    for nombre in ("liberaciones.csv", "bloqueos.csv", "reservas.csv", "historial.csv", "usuarios.csv"):
        if datos.existe(nombre):
            os.remove(datos.ruta(nombre))
    # liberaciones.csv vacío: así Sistema() no hace la carga inicial por su cuenta
    datos.escribir_csv("liberaciones.csv", ["estacionamiento", "propietario", "inicio", "fin"], [])
    rnd = random.Random(SEMILLA)
    filas = [{"id": c, "nombre": n, "patente": p, "credito": 0} for c, n, p in CLIENTES_BASE]
    for i in range(11, 31):          # clientes adicionales, claramente ficticios
        patente = "".join(rnd.choice(LETRAS) for _ in range(4)) + f"{rnd.randint(10, 99)}"
        filas.append({"id": f"C{i:02d}", "nombre": f"Cliente ficticio {i}", "patente": patente, "credito": 0})
    datos.escribir_csv("clientes.csv", ["id", "nombre", "patente", "credito"], filas)


def main():
    reiniciar_archivos()
    rnd = random.Random(SEMILLA)
    ahora_real = inicio_de_bloque(datetime.now())
    inicio = datetime.combine(ahora_real.date() - timedelta(days=DIAS_SIMULADOS), time(6, 0))
    s = Sistema(reloj=inicio, origen="FICTICIO")
    s.carga_inicial(semanas=DIAS_SIMULADOS // 7 + 4)       # horarios desde el inicio hasta 4 semanas a futuro

    cola, contador = [], [0]

    def programar(cuando, accion, *args):
        if inicio <= cuando <= ahora_real:
            heapq.heappush(cola, (cuando, contador[0], accion, args))
            contador[0] += 1

    def intentar(funcion, *args):
        try:
            return funcion(*args)
        except ValueError:
            return None                                     # una regla lo impidió: igual que en la vida real

    # --- acciones simuladas ---------------------------------------------
    def solicitud(ini, fin):
        ocupados = {r.cliente for r in s.reservas if r.esta_vigente() and r.se_cruza_con(ini, fin)}
        libres = [c for c in s.clientes if c not in ocupados]
        if not libres:
            return
        cliente = rnd.choice(libres)
        r = intentar(s.reservar, cliente, ini, fin)
        if r is None:
            return
        azar = rnd.random()
        if azar < 0.12:                                     # cancela (a veces tarde)
            margen = (ini - s.ahora()).total_seconds()
            programar(s.ahora() + timedelta(seconds=rnd.uniform(0.3, 0.97) * margen), intentar, s.cancelar, cliente, r.id)
        elif azar < 0.24:                                   # se va antes
            programar(ini + (fin - ini) * rnd.uniform(0.3, 0.8), intentar, s.liberar_reserva, cliente, r.id)

    def ronda_asignacion():
        for r in [r for r in s.reservas if r.estado == PENDIENTE]:
            intentar(s.asignar, r.id)

    def retorno_propietario(dia):
        candidatas = [r for r in s.reservas if r.estado in (PENDIENTE, ASIGNADA)
                      and r.inicio.date() == dia and r.fin > s.ahora() + timedelta(hours=1)]
        if not candidatas:
            return
        r = rnd.choice(candidatas)
        est = s.estacionamientos[r.estacionamiento]
        desde = max(inicio_de_bloque(s.ahora()) + timedelta(minutes=30), r.inicio)
        intentar(s.bloquear, est.propietario, est.id, desde, r.fin,
                 rnd.choice(["regreso anticipado", "visita familiar", "uso personal"]))
        programar(s.ahora() + timedelta(minutes=rnd.choice([15, 30, 45])), intentar, s.resolver_contingencias)

    def fin_de_semana(dia):
        """Sábado: pocos propietarios ofrecen (el dataset no tiene historial de fines
        de semana), así que un retorno del propietario suele quedar sin alternativa."""
        for est_id in rnd.sample([e for e in s.ids if s.sugerir_horario(e, 0)], 3):
            intentar(s.liberar, "P" + est_id[1:], est_id, datetime.combine(dia, time(10)), datetime.combine(dia, time(18)))
        for _ in range(rnd.randint(4, 6)):
            ini = datetime.combine(dia, time(rnd.choice([10, 11, 12, 13, 14])))
            programar(s.ahora() + timedelta(hours=rnd.randint(1, 10)), solicitud, ini, ini + timedelta(hours=rnd.choice([2, 3, 4])))
        programar(datetime.combine(dia, time(rnd.choice([9, 10]), 30)), retorno_propietario, dia)

    # --- calendario de la simulación --------------------------------------
    lunes = inicio.date() + timedelta(days=(7 - inicio.weekday()) % 7)
    programar(inicio + timedelta(hours=2), intentar, s.reserva_recurrente, "C01", [0, 1, 2, 3, 4],
              time(9), time(13), lunes, lunes + timedelta(days=11))
    programar(inicio + timedelta(hours=3), intentar, s.reserva_recurrente, "C02", [0, 2, 4],
              time(10), time(14), lunes, lunes + timedelta(days=13))
    dia = inicio.date()
    while dia <= ahora_real.date() + timedelta(days=2):
        for h in range(7, 21, 2):
            programar(datetime.combine(dia, time(h, 15)), ronda_asignacion)
        if dia.weekday() < 5:
            for _ in range(rnd.randint(24, 36)):
                ini = datetime.combine(dia, time(8)) + timedelta(minutes=30 * rnd.randint(0, 16))
                fin = ini + timedelta(hours=rnd.choice([1, 1.5, 2, 2, 3, 3, 4, 4, 5, 6]))
                programar(max(ini - timedelta(minutes=rnd.randint(20, 36 * 60)), inicio + timedelta(minutes=5)),
                          solicitud, ini, fin)
            for _ in range(rnd.randint(1, 3)):
                programar(datetime.combine(dia, time(rnd.randint(8, 13), rnd.choice([0, 30]))), retorno_propietario, dia)
        if dia.weekday() == 5:
            programar(datetime.combine(dia - timedelta(days=1), time(20)), fin_de_semana, dia)
        dia += timedelta(days=1)

    while cola:
        cuando, _, accion, args = heapq.heappop(cola)
        s.reloj = cuando
        s.actualizar_estados()
        accion(*args)
    s.reloj = ahora_real
    s.actualizar_estados()
    s.guardar()

    reservas = [r for r in s.reservas]
    print(f"Historial ficticio generado: {DIAS_SIMULADOS} días hasta {ahora_real:%d-%m-%Y %H:%M}")
    ingresos = f"{sum(r.monto_cobrado for r in reservas):,}".replace(",", ".")
    print(f"  {len(reservas)} reservas, {len(datos.leer_csv('historial.csv'))} eventos, ingresos ${ingresos}")
    print("  Todo quedó marcado como FICTICIO. Ahora ejecute:  python main.py")


if __name__ == "__main__":
    main()
