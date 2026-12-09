"""
Prueba de la interfaz web por HTTP (31 casos): portada, inicio de sesión, permisos,
las seis funcionalidades, contingencia, filtros y actualización del dashboard.

    1) En una consola:  python main.py
    2) En otra consola: python pruebas/prueba_web.py

OJO: crea y cancela reservas REALES en los datos. Después de probar, ejecute
python generar_historial_ficticio.py para volver a dejar los datos limpios.
"""
import re
import sys
import urllib.parse
import urllib.request
from datetime import date, timedelta
from http.cookiejar import CookieJar

BASE = "http://127.0.0.1:8000"
ok = fallas = 0


def check(nombre, cond, extra=""):
    global ok, fallas
    if cond:
        ok += 1
    else:
        fallas += 1
        print("FALLA:", nombre, extra[:300])


class Navegador:
    def __init__(self):
        self.op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(CookieJar()))

    def get(self, ruta):
        with self.op.open(BASE + ruta) as r:
            return r.geturl(), r.read().decode()

    def post(self, ruta, campos):
        datos = urllib.parse.urlencode(campos, doseq=True).encode()
        with self.op.open(BASE + ruta, datos) as r:
            return r.geturl(), r.read().decode()


def mensaje(html):
    m = re.findall(r'<div class="msg (\w+)">(.*?)</div>', html)
    return m


def cifras(html):
    return re.findall(r'<h2>([^<]+)</h2><div class="cifra">(.*?)</div>', html)


manana = date.today() + timedelta(days=1)
while manana.weekday() >= 5:
    manana += timedelta(days=1)

# --- Portada y login
anon = Navegador()
url, html = anon.get("/")
check("portada con 3 roles", all(r in html for r in ("/login?rol=propietario", "/login?rol=cliente", "/login?rol=administrador")))
url, html = anon.get("/admin")
check("sin sesión redirige a login", "/login?rol=administrador" in url, url)
url, html = anon.post("/login", {"rol": "administrador", "usuario": "admin", "clave": "mala"})
check("clave incorrecta rechazada", "incorrectos" in html)
url, html = anon.post("/login", {"rol": "cliente", "usuario": "admin", "clave": "admin123"})
check("rol equivocado rechazado", "incorrectos" in html)

admin = Navegador()
url, html = admin.post("/login", {"rol": "administrador", "usuario": "admin", "clave": "admin123"})
check("login admin", url.endswith("/admin") and "Administración" in html, url)
url, dash0 = admin.get(f"/admin/dashboard?desde={date.today() - timedelta(days=27)}&hasta={manana}")
antes = dict(cifras(dash0))
check("dashboard 6 tarjetas", len(antes) == 6, str(antes))
check("dashboard 3 gráficos svg", dash0.count("<svg") == 3)
check("dashboard autorefresco", 'http-equiv="refresh"' in dash0)
print("KPI antes:", antes)

# --- Cliente reserva y paga
cli = Navegador()
url, html = cli.post("/login", {"rol": "cliente", "usuario": "c04", "clave": "cli123"})
check("login cliente (minúsculas)", url.endswith("/cliente"), url)
check("cliente no entra a admin", "/login?rol=administrador" in cli.get("/admin")[0])
url, html = cli.post("/cliente/buscar", {"fecha": str(manana), "inicio": "10:00", "fin": "13:00"})
opciones = re.findall(r'name="estacionamiento" value="(E\d+)"', html)
check("opciones de reserva", len(opciones) >= 3, html[-500:])
url, html = cli.post("/cliente/reservar", {"fecha": str(manana), "inicio": "10:00", "fin": "13:00", "estacionamiento": opciones[0]})
msg = mensaje(html)
check("reserva pagada", msg and msg[0][0] == "ok" and "pagada" in msg[0][1], str(msg))
rid = re.search(r"Reserva (R\d+)", msg[0][1]).group(1)
est = opciones[0]
url, html = cli.post("/cliente/buscar", {"fecha": str(manana), "inicio": "11:00", "fin": "12:00"})
url, html = cli.post("/cliente/reservar", {"fecha": str(manana), "inicio": "11:00", "fin": "12:00", "estacionamiento": opciones[1]})
check("vehículo doble rechazado", mensaje(html)[0][0] == "error", str(mensaje(html)))
url, html = cli.post("/cliente/reservar", {"fecha": str(manana), "inicio": "21:00", "fin": "23:00", "estacionamiento": "E01"})
check("sin cupo de noche", mensaje(html)[0][0] == "error")

# --- Dashboard cambia solo
url, dash1 = admin.get(f"/admin/dashboard?desde={date.today() - timedelta(days=27)}&hasta={manana}")
despues = dict(cifras(dash1))
print("KPI después de reservar:", despues)
check("ingresos aumentan", antes["Ingresos"] != despues["Ingresos"])
check("reales cuentan", re.search(r"<b>(\d+)</b> reales", dash1).group(1) != re.search(r"<b>(\d+)</b> reales", dash0).group(1))

# --- Admin asigna
url, html = admin.post("/admin/asignar", {"reserva": rid})
check("asignar", mensaje(html)[0][0] == "ok", str(mensaje(html)))

# --- Propietario bloquea con reserva vigente (paso de confirmación)
prop = Navegador()
url, html = prop.post("/login", {"rol": "propietario", "usuario": "P" + est[1:], "clave": "prop123"})
check("login propietario", url.endswith("/propietario") and est in html, url)
check("grilla de disponibilidad", 'class="grilla"' in html)
url, html = prop.post("/propietario/bloquear", {"fecha": str(manana), "inicio": "10:00", "fin": "13:00", "motivo": "regreso"})
check("pide confirmación", "Confirmar bloqueo" in html and rid in html)
url, html = prop.post("/propietario/bloquear", {"fecha": str(manana), "inicio": "10:00", "fin": "13:00", "motivo": "regreso", "confirmar": "si"})
check("bloqueo aplicado y afectada", any("AFECTADA" in t for _, t in mensaje(html)), str(mensaje(html)))
url, html = prop.post("/propietario/liberar", {"fecha": "2020-01-01", "inicio": "10:00", "fin": "11:00"})
check("no libera pasado", mensaje(html)[0][0] == "error")

# --- Contingencia
url, html = admin.post("/admin/compensar", {"reserva": rid})
check("compensar con alternativa rechazado", mensaje(html)[0][0] == "error" and "reasignar" in mensaje(html)[0][1], str(mensaje(html)))
url, html = admin.post("/admin/resolver", {"reserva": rid})
check("regla reasigna", "reasignada" in mensaje(html)[0][1], str(mensaje(html)))
url, html = admin.post("/admin/reasignar", {"reserva": rid, "estacionamiento": est, "motivo": "x"})
check("reasignar a bloqueado rechazado", mensaje(html)[0][0] == "error", str(mensaje(html)))

# --- Cancelación con >= 2 h: devolución total
url, html = cli.post("/cliente/cancelar", {"reserva": rid})
check("cancelar devuelve todo", "Se devuelven $3.000." in mensaje(html)[0][1], str(mensaje(html)))

# --- Reserva recurrente
lunes = date.today() + timedelta(days=7 - date.today().weekday())
cli10 = Navegador()
cli10.post("/login", {"rol": "cliente", "usuario": "C10", "clave": "cli123"})
url, html = cli10.post("/cliente/recurrente", {"dias": ["0", "1", "2", "3", "4"], "hora_inicio": "09:00", "hora_fin": "13:00",
                                               "desde": str(lunes), "hasta": str(lunes + timedelta(days=4))})
check("serie recurrente", "5 reservas pagadas" in mensaje(html)[0][1] and "10%" in mensaje(html)[0][1], str(mensaje(html)))

# --- Propietario: horario recurrente fin de semana
url, html = prop.post("/propietario/horario", {"dias": ["5", "6"], "hora_inicio": "10:00", "hora_fin": "18:00",
                                               "desde": str(date.today()), "hasta": str(date.today() + timedelta(days=13))})
check("horario recurrente", mensaje(html)[0][0] == "ok" and "32 h" in mensaje(html)[0][1], str(mensaje(html)))

# --- Filtros
url, html = admin.get(f"/admin/dashboard?desde={date.today() - timedelta(days=27)}&hasta={manana}&origen=REAL")
check("filtro solo reales", "<b>0</b> del historial FICTICIO" in html)
url, html = admin.get(f"/admin/dashboard?desde={date.today() - timedelta(days=6)}&hasta={date.today()}&est=E05")
check("filtro estacionamiento", 'value="E05" selected' in html)
url, html = admin.get("/salir")
check("cerrar sesión", "/login" in admin.get("/admin")[0])
print(f"{ok} pruebas web OK, {fallas} fallas")
