"""
Prueba de reglas de negocio (40 casos) con un reloj controlado.

    python pruebas/verificar_reglas.py

Trabaja sobre una COPIA temporal de los datos: no modifica la carpeta datos/.
"""
import os, shutil, sys, tempfile
from datetime import datetime, date, time, timedelta
RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)
import datos, sistema
from modelos import *

tmp = tempfile.mkdtemp()
for f in ("dataset_estacionamientos.csv", "clientes.csv"):
    shutil.copy(os.path.join(RAIZ, "datos", f), tmp)
datos.CARPETA = tmp
ok = fallas = 0
def check(nombre, cond):
    global ok, fallas
    if cond: ok += 1
    else: fallas += 1; print("FALLA:", nombre)
def error(nombre, f):
    try: f(); check(nombre + " (debía fallar)", False)
    except ValueError as e: check(nombre, True); return str(e)

s = sistema.Sistema(reloj=datetime(2026, 11, 10, 7, 0))   # martes
def reloj(d, h, m=0): s.reloj = datetime.combine(d, time(h, m))
D = date(2026, 11, 10)
P = lambda a, b, d=D: (datetime.combine(d, time(*a)), datetime.combine(d, time(*b)))
check("carga inicial liberó", sum(len(e.bloques_liberados) for e in s.estacionamientos.values()) > 1000)
check("E30 nunca ofertable", len(s.estacionamientos["E30"].bloques_liberados) == 0)

# --- Pago instantáneo
r = s.reservar("C04", *P((10,0),(13,0)))
check("pago al reservar", r.estado == PENDIENTE and r.monto == 3000 and r.pagado == 3000 and r.monto_cobrado == 3000 and r.pago_propietario == 2400)
error("vehiculo doble", lambda: s.reservar("C04", *P((11,0),(12,0))))
error("patente invalida", lambda: s.reservar("C05", *P((10,0),(11,0)), patente="123"))
error("pasado", lambda: s.reservar("C05", *P((6,0),(6,30))))
error("sin oferta de noche", lambda: s.reservar("C05", *P((21,0),(23,0))))
error("superposicion", lambda: s.reservar("C05", *P((11,0),(12,0)), est_elegido=r.estacionamiento))
s.asignar(r.id); check("asignada", r.estado == ASIGNADA)
est = r.estacionamiento; prop = s.estacionamientos[est].propietario
res = s.bloquear(prop, est, *P((10,0),(13,0)), "regreso")
check("afectada", r.estado == AFECTADA and res[0][1] > 0)
error("compensar con alternativa", lambda: s.compensar(r.id))
s.resolver_contingencias()
check("reasignada sin nuevo cobro", r.estado == ASIGNADA and r.estacionamiento != est and r.monto_cobrado == 3000)

# --- Liberar anticipadamente: sin devolución
reloj(D, 10, 40)
libres = s.liberar_reserva("C04", r.id)
check("liberar sin devolucion", r.estado == LIBERADA and r.monto_cobrado == 3000 and r.reembolso == 0 and libres == 4)
check("resto vuelve a ofrecerse", s.motivo_no_disponible(r.estacionamiento, *P((11,0),(13,0))) == "")

# --- Cancelación tardía (<2 h): retiene 50 %
r2 = s.reservar("C04", *P((12,0),(14,0)))
ret, dev = s.cancelar("C04", r2.id)
check("cancelar tarde retiene 50%", (ret, dev) == (1000, 1000) and r2.monto_cobrado == 1000 and r2.reembolso == 1000 and r2.pago_propietario == 800)
# --- Cancelación con 2 h o más: devuelve todo
r3 = s.reservar("C04", *P((14,0),(15,0)))
reloj(D, 11, 0)
check("cancelar a tiempo devuelve todo", s.cancelar("C04", r3.id) == (0, 1000) and r3.monto_cobrado == 0)
error("liberar algo no iniciado", lambda: s.liberar_reserva("C04", s.reservar("C04", *P((15,0),(16,0))).id))
error("cancelar algo iniciado", lambda: (reloj(D, 15, 10), s.cancelar("C04", [x for x in s.reservas if x.cliente == "C04" and x.esta_vigente()][-1].id)))
reloj(D, 11, 0)

# --- No-show: termina sin uso y no se devuelve nada
r9 = s.reservar("C09", *P((12,0),(13,0)))
reloj(D, 13, 0); s.actualizar_estados()
check("no-show sin devolucion", r9.estado == FINALIZADA and r9.monto_cobrado == 1000 and r9.reembolso == 0)

# --- Compensación sin alternativa (sábado, sin historial): devuelve todo + crédito
reloj(D, 13, 0)
SAB = date(2026, 11, 14)
s.liberar("P01", "E01", *P((10,0),(14,0), SAB))
r4 = s.reservar("C06", *P((10,0),(12,0), SAB))
s.bloquear("P01", "E01", *P((9,0),(14,0), SAB), "visita")
cred = s.compensar(r4.id)
check("compensa: devuelve todo + credito", cred == 1000 and r4.reembolso == 2000 and r4.monto_cobrado == 0 and s.clientes["C06"]["credito"] == 1000)
# El crédito se usa al pagar la siguiente reserva
r5 = s.reservar("C06", *P((14,0),(15,0)))
check("credito usado al pagar", r5.credito_usado == 1000 and r5.pagado == 0 and s.clientes["C06"]["credito"] == 0 and r5.pago_propietario == 800)
# Cancelar a tiempo una reserva pagada con crédito: vuelve como crédito
reloj(D, 13, 30)
s.clientes["C08"]["credito"] = 500
r5c = s.reservar("C08", *P((16,0),(17,0)))
check("pago mixto", r5c.credito_usado == 500 and r5c.pagado == 500)
s.cancelar("C08", r5c.id)
check("devolucion mixta: dinero + credito", r5c.reembolso == 500 and s.clientes["C08"]["credito"] == 500)

# --- Reasignación en curso: divide y conserva lo pagado
reloj(date(2026, 11, 11), 7)
D2 = date(2026, 11, 11)
r6 = s.reservar("C07", *P((9,0),(13,0), D2)); s.asignar(r6.id)
reloj(D2, 10, 10)
e6 = r6.estacionamiento
s.bloquear(s.estacionamientos[e6].propietario, e6, *P((10,0),(13,0), D2), "regreso")
nueva = s.reasignar(r6.id, s.alternativas(r6)[0], "contingencia")
check("division en curso", r6.estado == FINALIZADA and r6.monto_cobrado == 1000 and nueva.reserva_origen == r6.id
      and nueva.monto_cobrado == 3000 and nueva.pagado == 0 and r6.pagado == 4000)

# --- Automáticos
r7 = s.reservar("C08", *P((11,0),(12,0), D2))
reloj(D2, 11); s.actualizar_estados(); check("auto asignada", r7.estado == ASIGNADA)
reloj(D2, 12); s.actualizar_estados(); check("auto finalizada", r7.estado == FINALIZADA and r7.monto_cobrado == 1000)
r8 = s.reservar("C09", *P((14,0),(16,0), D2)); e8 = r8.estacionamiento
s.bloquear(s.estacionamientos[e8].propietario, e8, *P((14,0),(16,0), D2), "x")
reloj(D2, 14); s.actualizar_estados()
check("afectada auto resuelta", r8.estado != AFECTADA)

# --- Recurrentes
reloj(date(2026, 11, 12), 7)
LUN = date(2026, 11, 16)
lib, omi = s.horario_recurrente("P04", "E04", [5, 6], time(10), time(18), LUN, LUN + timedelta(days=13))
check("horario recurrente fin de semana", lib == 32 and omi == 0)
s.bloquear("P25", "E25", *P((12,0),(14,0), LUN), "visita")
lib, omi = s.horario_recurrente("P25", "E25", [0], time(9), time(17), LUN, LUN)
check("horario respeta bloqueo", omi == 2.0)
serie = s.reserva_recurrente("C10", [0,1,2,3,4], time(9), time(13), LUN, LUN + timedelta(days=4))
check("serie pagada con descuento", len(serie) == 5 and all(x.monto == 3600 and x.pagado == 3600 for x in serie)
      and len({x.estacionamiento for x in serie}) == 1)
antes = len(s.reservas)
error("serie todo o nada", lambda: s.reserva_recurrente("C01", [0,1], time(19), time(22), LUN, LUN + timedelta(days=1)))
check("nada creado", len(s.reservas) == antes)
check("cancelar serie devuelve todo", s.cancelar_serie("C10", serie[0].serie) == (0, 18000))

# --- Persistencia
s2 = sistema.Sistema()
campos = lambda r: (r.id, r.estado, r.estacionamiento, r.pagado, r.reembolso, r.monto_cobrado, r.credito_usado, r.origen)
check("reservas persisten", [campos(r) for r in s2.reservas] == [campos(r) for r in s.reservas])
check("bloques persisten", all(s2.estacionamientos[k].bloques_liberados == v.bloques_liberados and s2.estacionamientos[k].bloques_bloqueados == v.bloques_bloqueados for k, v in s.estacionamientos.items()))
check("creditos persisten", s2.clientes == s.clientes)
# --- Invariantes
usos = [(r.estacionamiento, r.inicio, r.fin_real or r.fin, r.id) for r in s.reservas if r.estado in (ASIGNADA, PENDIENTE, FINALIZADA, LIBERADA)]
check("sin superposiciones", not [(a[3], b[3]) for i, a in enumerate(usos) for b in usos[i+1:] if a[0] == b[0] and a[1] < b[2] and b[1] < a[2]])
check("reparto 80/20", all(r.pago_propietario + r.comision_operador == r.monto_cobrado for r in s.reservas))
pagado = sum(r.pagado for r in s.reservas); devuelto = sum(r.reembolso for r in s.reservas)
check("caja cuadra", all(r.reembolso <= r.pagado for r in s.reservas))
h = datos.leer_csv("historial.csv")
check("historial con fecha y origen", len(h) > 40 and all(f["fecha_hora"] and f["origen"] == "REAL" for f in h))
print(f"{ok} verificaciones OK, {fallas} fallas; eventos: {sorted({f['tipo'] for f in h})}")
