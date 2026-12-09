"""
Interfaz web del sistema, hecha solo con la biblioteca estándar (http.server).

Rutas principales:
  /                       portada: elegir rol (propietario, cliente, administrador)
  /login?rol=...          usuario y contraseña
  /propietario            liberar, bloquear, horario recurrente
  /cliente                reservar (y pagar), cancelar, liberar, reserva recurrente
  /admin                  asignar, reasignar, contingencias, historial
  /admin/dashboard        dashboard de indicadores (opción A de la entrega final)
"""
import secrets
from datetime import date, datetime, time, timedelta
from html import escape
from http.server import BaseHTTPRequestHandler
from urllib.parse import parse_qs, quote, urlparse

import dashboard
import datos
import usuarios
from modelos import AFECTADA, ASIGNADA, DIAS, PENDIENTE, bloques
from paginas import (boton_post, campos_periodo, casillas_dias, etiqueta_estado, mensajes,
                     pagina, periodo, pesos)

SISTEMA = None          # se asigna en main.py
SESIONES = {}           # token de la cookie -> {"usuario": ..., "rol": ...}
NOMBRE_ROL = {"propietario": "Propietario", "cliente": "Cliente", "administrador": "Administrador"}
INICIO_ROL = {"propietario": "/propietario", "cliente": "/cliente", "administrador": "/admin"}


# ===========================================================================
# Utilidades para leer formularios
# ===========================================================================
def leer_fecha_hora(form, campo_fecha="fecha", campo_hora="inicio"):
    try:
        return datetime.strptime(f"{form[campo_fecha]} {form[campo_hora]}", "%Y-%m-%d %H:%M")
    except (KeyError, ValueError):
        raise ValueError("Fecha u hora no válida.")


def leer_periodo(form):
    inicio = leer_fecha_hora(form, "fecha", "inicio")
    fin = leer_fecha_hora(form, "fecha", "fin")
    if fin <= inicio and form.get("fin") == "00:00":
        fin += timedelta(days=1)        # hasta medianoche
    return inicio, fin


def leer_hora(texto):
    try:
        return datetime.strptime(texto, "%H:%M").time()
    except (TypeError, ValueError):
        raise ValueError("Hora no válida.")


def leer_dia(texto):
    try:
        return datetime.strptime(texto, "%Y-%m-%d").date()
    except (TypeError, ValueError):
        raise ValueError("Fecha no válida.")


# ===========================================================================
# Manejador HTTP
# ===========================================================================
class Manejador(BaseHTTPRequestHandler):

    # --- respuesta -------------------------------------------------------
    def responder(self, html, estado=200, cookie=None):
        cuerpo = html.encode("utf-8")
        self.send_response(estado)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(cuerpo)))
        if cookie is not None:
            self.send_header("Set-Cookie", cookie)
        self.end_headers()
        self.wfile.write(cuerpo)

    def redirigir(self, url, cookie=None):
        self.send_response(303)
        self.send_header("Location", url)
        if cookie is not None:
            self.send_header("Set-Cookie", cookie)
        self.end_headers()

    def volver(self, url, ok="", error="", aviso=""):
        """Redirige mostrando un mensaje (patrón POST -> redirección -> GET)."""
        partes = [f"{k}={quote(v)}" for k, v in (("ok", ok), ("error", error), ("aviso", aviso)) if v]
        self.redirigir(url + ("?" + "&".join(partes) if partes else ""))

    def log_message(self, formato, *args):
        pass                                    # no llenar la consola con cada petición

    # --- sesión ----------------------------------------------------------
    def sesion(self):
        for parte in self.headers.get("Cookie", "").split(";"):
            nombre, _, valor = parte.strip().partition("=")
            if nombre == "sesion" and valor in SESIONES:
                return SESIONES[valor]
        return None

    def exigir(self, rol):
        s = self.sesion()
        if not s or s["rol"] != rol:
            self.redirigir(f"/login?rol={rol}")
            return None
        return s

    # --- despacho --------------------------------------------------------
    def do_GET(self):
        url = urlparse(self.path)
        consulta = parse_qs(url.query)
        SISTEMA.actualizar_estados()            # cierra reservas vencidas, etc. (RN04)
        rutas = {"/": self.portada, "/login": self.pagina_login, "/salir": self.salir,
                 "/propietario": self.pagina_propietario, "/cliente": self.pagina_cliente,
                 "/admin": self.pagina_admin, "/admin/dashboard": self.pagina_dashboard}
        if url.path in rutas:
            rutas[url.path](consulta)
        else:
            self.responder(pagina("No encontrado", "<h1>Página no encontrada</h1>"), 404)

    def do_POST(self):
        largo = int(self.headers.get("Content-Length", 0))
        campos = parse_qs(self.rfile.read(largo).decode("utf-8"), keep_blank_values=True)
        form = {k: v[0] for k, v in campos.items()}
        form["_dias"] = [int(d) for d in campos.get("dias", [])]
        SISTEMA.actualizar_estados()
        acciones = {
            "/login": (None, self.accion_login),
            "/propietario/liberar": ("propietario", self.accion_liberar),
            "/propietario/bloquear": ("propietario", self.accion_bloquear),
            "/propietario/horario": ("propietario", self.accion_horario),
            "/cliente/buscar": ("cliente", self.accion_buscar),
            "/cliente/reservar": ("cliente", self.accion_reservar),
            "/cliente/cancelar": ("cliente", self.accion_cancelar),
            "/cliente/liberar": ("cliente", self.accion_liberar_reserva),
            "/cliente/recurrente": ("cliente", self.accion_recurrente),
            "/admin/asignar": ("administrador", self.accion_asignar),
            "/admin/asignar_todas": ("administrador", self.accion_asignar_todas),
            "/admin/reasignar": ("administrador", self.accion_reasignar),
            "/admin/resolver": ("administrador", self.accion_resolver),
            "/admin/compensar": ("administrador", self.accion_compensar),
        }
        path = urlparse(self.path).path
        if path not in acciones:
            self.responder(pagina("No encontrado", "<h1>Acción no encontrada</h1>"), 404)
            return
        rol, accion = acciones[path]
        sesion = self.exigir(rol) if rol else {}
        if sesion is None:
            return
        try:
            accion(form, sesion)
        except ValueError as error:                         # regla de negocio no cumplida
            self.volver(INICIO_ROL.get(rol, "/"), error=str(error))

    # =======================================================================
    # Portada e inicio de sesión
    # =======================================================================
    def portada(self, consulta):
        tarjetas = "".join(
            f'<a class="rol" href="/login?rol={rol}"><b>{NOMBRE_ROL[rol]}</b>'
            f'<span class="nota">{texto}</span></a>'
            for rol, texto in (("propietario", "Ofrezco o recupero mi estacionamiento."),
                               ("cliente", "Busco, reservo y pago un estacionamiento."),
                               ("administrador", "Asigno reservas, resuelvo contingencias y veo el dashboard.")))
        self.responder(pagina("Inicio", f"""<h1>¿Cómo quiere ingresar?</h1>
            <p class="nota">Sistema de arriendo temporal de estacionamientos residenciales con prioridad del propietario.</p>
            <div class="roles">{tarjetas}</div>"""))

    def pagina_login(self, consulta, error=""):
        rol = consulta.get("rol", ["cliente"])[0]
        if rol not in NOMBRE_ROL:
            rol = "cliente"
        ayuda = {"propietario": "Ej.: P07 (dueño de E07)", "cliente": "Ej.: C01",
                 "administrador": "Ej.: admin"}[rol]
        aviso = f'<div class="msg error">{escape(error)}</div>' if error else ""
        self.responder(pagina("Ingresar", f"""<div class="tarjeta login">
            <h1>Ingreso {NOMBRE_ROL[rol].lower()}</h1>{aviso}
            <form method="post" action="/login"><input type="hidden" name="rol" value="{rol}">
            <label>Usuario</label><input name="usuario" placeholder="{ayuda}" required autofocus>
            <label>Contraseña</label><input name="clave" type="password" required>
            <button>Ingresar</button> <a class="nota" href="/">Volver</a></form></div>"""))

    def accion_login(self, form, _):
        rol, usuario = form.get("rol", ""), form.get("usuario", "").strip().upper()
        if usuario == "ADMIN":
            usuario = "admin"
        if rol not in NOMBRE_ROL or not usuarios.verificar(usuario, form.get("clave", ""), rol):
            self.pagina_login({"rol": [rol]}, error="Usuario o contraseña incorrectos.")
            return
        token = secrets.token_urlsafe(24)
        SESIONES[token] = {"usuario": usuario, "rol": rol}
        self.redirigir(INICIO_ROL[rol], cookie=f"sesion={token}; HttpOnly; Path=/; SameSite=Lax")

    def salir(self, consulta):
        for parte in self.headers.get("Cookie", "").split(";"):
            nombre, _, valor = parte.strip().partition("=")
            if nombre == "sesion":
                SESIONES.pop(valor, None)
        self.redirigir("/", cookie="sesion=; Max-Age=0; Path=/")

    # =======================================================================
    # PROPIETARIO
    # =======================================================================
    def estacionamiento_de(self, sesion):
        return "E" + sesion["usuario"][1:]

    def grilla_disponibilidad(self, est_id):
        """Próximos 7 días x bloques de 30 min (06:00 a 23:30)."""
        s = SISTEMA
        est = s.estacionamientos[est_id]
        hoy = s.ahora().date()
        horas = [datetime.combine(hoy, time(6)) + timedelta(minutes=30 * i) for i in range(36)]
        cab = "".join(f"<th>{h:%H}</th>" if h.minute == 0 else "<th></th>" for h in horas)
        filas = ""
        for d in range(7):
            dia = hoy + timedelta(days=d)
            celdas = ""
            for h in horas:
                b = datetime.combine(dia, h.time())
                if s.reservas_que_ocupan(est_id, b, b + timedelta(minutes=30)):
                    clase = "c-ocu"
                elif b in est.bloques_bloqueados:
                    clase = "c-blo"
                elif b in est.bloques_liberados:
                    clase = "c-lib"
                else:
                    clase = "c-no"
                celdas += f'<td class="{clase}" title="{b:%d/%m %H:%M}"></td>'
            filas += f"<tr><th>{DIAS[dia.weekday()]} {dia:%d/%m}</th>{celdas}</tr>"
        return f"""<div style="overflow-x:auto"><table class="grilla"><tr><th></th>{cab}</tr>{filas}</table></div>
            <p class="nota leyenda"><span class="c-lib"></span>Liberado<span class="c-ocu"></span>Reservado
            <span class="c-blo"></span>Bloqueado<span class="c-no"></span>No ofrecido</p>"""

    def pagina_propietario(self, consulta):
        sesion = self.exigir("propietario")
        if not sesion:
            return
        s = SISTEMA
        est_id = self.estacionamiento_de(sesion)
        est = s.estacionamientos[est_id]
        reservas = [r for r in s.reservas if r.estacionamiento == est_id and r.esta_vigente()]
        filas = "".join(f"<tr><td>{r.id}</td><td>{periodo(r.inicio, r.fin)}</td><td>{r.patente}</td>"
                        f"<td>{etiqueta_estado(r.estado)}</td></tr>" for r in reservas)
        ganado = sum(r.pago_propietario for r in s.reservas if r.estacionamiento == est_id
                     and not r.esta_vigente())
        sugerencias = "".join(
            f"<tr><td>{DIAS[d]}</td><td>{', '.join(f'{a:%H:%M}–{b:%H:%M}' for a, b in s.sugerir_horario(est_id, d)) or '—'}</td></tr>"
            for d in range(5))
        hoy = s.ahora().date()
        manana = hoy + timedelta(days=1)
        contenido = f"""<h1>Estacionamiento {est_id}</h1>{mensajes(consulta)}
        <div class="rejilla">
          <div class="tarjeta"><h2>Estado ahora</h2><div class="cifra">{est.estado_en(s.ahora())}</div></div>
          <div class="tarjeta"><h2>Ingresos cerrados (80 %)</h2><div class="cifra">{pesos(ganado)}</div></div>
        </div><br>
        <div class="tarjeta"><h2>Mi disponibilidad — próximos 7 días</h2>{self.grilla_disponibilidad(est_id)}</div>
        <div class="tarjeta"><h2>Reservas vigentes en mi estacionamiento</h2>
          <table><tr><th>Reserva</th><th>Período</th><th>Patente</th><th>Estado</th></tr>
          {filas or '<tr><td colspan="4" class="nota">Sin reservas vigentes.</td></tr>'}</table></div>
        <div class="rejilla">
          <div class="tarjeta"><h2>Liberar (ofrecer)</h2>
            <form method="post" action="/propietario/liberar">{campos_periodo(manana, "09:00", "17:00")}
            <button>Liberar</button></form></div>
          <div class="tarjeta"><h2>Bloquear (lo usaré yo)</h2>
            <form method="post" action="/propietario/bloquear">{campos_periodo(manana, "10:00", "13:00")}
            <label>Motivo</label><input name="motivo" value="uso personal" required>
            <button class="peligro">Bloquear</button></form>
            <p class="nota">Usted siempre tiene prioridad: si hay reservas, el administrador las reasigna o compensa.</p></div>
        </div><br>
        <div class="tarjeta"><h2>Horario semanal recurrente <span class="nota">(funcionalidad propia)</span></h2>
          <p class="nota">Tramos en que, según el dataset, usted está fuera al menos el 80 % de las semanas:</p>
          <table style="max-width:420px">{sugerencias}</table>
          <form method="post" action="/propietario/horario">
            <label>Días</label>{casillas_dias()}
            <div class="fila"><div><label>Desde (hora)</label><input type="time" name="hora_inicio" value="09:00" step="1800"></div>
            <div><label>Hasta (hora)</label><input type="time" name="hora_fin" value="17:00" step="1800"></div>
            <div><label>Desde (fecha)</label><input type="date" name="desde" value="{hoy}"></div>
            <div><label>Hasta (fecha)</label><input type="date" name="hasta" value="{hoy + timedelta(days=13)}"></div></div>
            <button>Aplicar horario</button></form>
          <p class="nota">Las horas que usted ya bloqueó se respetan y no se liberan.</p></div>"""
        self.responder(pagina("Propietario", contenido, f"Propietario {sesion['usuario']}"))

    def accion_liberar(self, form, sesion):
        inicio, fin = leer_periodo(form)
        bajo = SISTEMA.liberar(sesion["usuario"], self.estacionamiento_de(sesion), inicio, fin)
        aviso = (f"{bajo} bloques tienen disponibilidad histórica bajo 80 % y no se ofrecerán a clientes."
                 if bajo else "")
        self.volver("/propietario", ok=f"Estacionamiento liberado: {periodo(inicio, fin)}.", aviso=aviso)

    def accion_bloquear(self, form, sesion):
        inicio, fin = leer_periodo(form)
        est_id = self.estacionamiento_de(sesion)
        afectadas = SISTEMA.reservas_afectadas(sesion["usuario"], est_id, inicio, fin)
        if afectadas and form.get("confirmar") != "si":
            # Paso de confirmación: mostrar qué reservas se verán afectadas
            ocultos = "".join(f'<input type="hidden" name="{k}" value="{escape(form.get(k, ""))}">'
                              for k in ("fecha", "inicio", "fin", "motivo"))
            lista = "".join(f"<li>{r.id} — {periodo(r.inicio, r.fin)} ({r.patente})</li>" for r in afectadas)
            self.responder(pagina("Confirmar bloqueo", f"""<div class="tarjeta"><h1>Confirmar bloqueo</h1>
                <div class="msg aviso">Hay {len(afectadas)} reserva(s) en ese período:</div><ul>{lista}</ul>
                <p>Usted tiene prioridad. Si confirma, esas reservas quedan AFECTADAS y el administrador
                las reasigna a otro estacionamiento o compensa al cliente.</p>
                <form method="post" action="/propietario/bloquear">{ocultos}
                <input type="hidden" name="confirmar" value="si"><button class="peligro">Confirmar bloqueo</button>
                <a class="boton secundario" href="/propietario" style="background:#fff;color:#1f6feb;border:1px solid #1f6feb">Cancelar</a>
                </form></div>""", f"Propietario {sesion['usuario']}"))
            return
        resultado = SISTEMA.bloquear(sesion["usuario"], est_id, inicio, fin, form.get("motivo", ""))
        aviso = " ".join(f"{r.id} quedó AFECTADA ({n} alternativas)." for r, n in resultado)
        self.volver("/propietario", ok=f"Estacionamiento bloqueado: {periodo(inicio, fin)}.", aviso=aviso)

    def accion_horario(self, form, sesion):
        liberadas, omitidas = SISTEMA.horario_recurrente(
            sesion["usuario"], self.estacionamiento_de(sesion), form["_dias"],
            leer_hora(form.get("hora_inicio")), leer_hora(form.get("hora_fin")),
            leer_dia(form.get("desde")), leer_dia(form.get("hasta")))
        aviso = f"Se respetaron sus bloqueos: {omitidas:g} h no se liberaron." if omitidas else ""
        self.volver("/propietario", ok=f"Horario aplicado: {liberadas:g} h liberadas.", aviso=aviso)

    # =======================================================================
    # CLIENTE
    # =======================================================================
    def pagina_cliente(self, consulta):
        sesion = self.exigir("cliente")
        if not sesion:
            return
        s = SISTEMA
        cid = sesion["usuario"]
        cliente = s.clientes[cid]
        ahora = s.ahora()
        filas = ""
        for r in sorted((r for r in s.reservas if r.cliente == cid), key=lambda r: r.inicio, reverse=True)[:25]:
            accion = ""
            if r.esta_vigente() and ahora < r.inicio:
                accion = boton_post("/cliente/cancelar", {"reserva": r.id}, "Cancelar", "secundario")
            elif r.ocupa_estacionamiento() and r.inicio <= ahora < r.fin:
                accion = boton_post("/cliente/liberar", {"reserva": r.id}, "Liberar", "secundario")
            devuelto = f" (devuelto {pesos(r.reembolso)})" if r.reembolso else ""
            filas += (f"<tr><td>{r.id}</td><td>{periodo(r.inicio, r.fin)}</td><td>{r.estacionamiento}</td>"
                      f"<td>{etiqueta_estado(r.estado)}</td><td>{pesos(r.monto)}{devuelto}</td><td>{accion}</td></tr>")
        manana = ahora.date() + timedelta(days=1)
        lunes = ahora.date() + timedelta(days=7 - ahora.weekday())
        contenido = f"""<h1>Hola, {escape(cliente['nombre'])}</h1>{mensajes(consulta)}
        <div class="rejilla">
          <div class="tarjeta"><h2>Vehículo</h2><div class="cifra">{cliente['patente']}</div></div>
          <div class="tarjeta"><h2>Crédito a favor</h2><div class="cifra">{pesos(cliente['credito'])}</div>
            <p class="nota">Se usa automáticamente en su próximo pago.</p></div>
        </div><br>
        <div class="rejilla">
          <div class="tarjeta"><h2>Reservar</h2>
            <form method="post" action="/cliente/buscar">{campos_periodo(manana, "10:00", "13:00")}
            <button>Buscar estacionamientos</button></form>
            <p class="nota">Tarifa $1.000 por hora. El pago es inmediato al reservar.</p></div>
          <div class="tarjeta"><h2>Política de pago</h2><ul class="nota" style="padding-left:18px;margin:0">
            <li>Se paga el total al reservar.</li>
            <li>Cancelar con 2 h o más de anticipación: se devuelve todo.</li>
            <li>Cancelar con menos de 2 h: se retiene el 50 %.</li>
            <li>Si no usa la reserva o se va antes: no hay devolución.</li>
            <li>Si el propietario recupera su espacio y no hay alternativa: devolución total + crédito del 50 %.</li></ul></div>
        </div><br>
        <div class="tarjeta"><h2>Mis reservas</h2>
          <table><tr><th>Reserva</th><th>Período</th><th>Estac.</th><th>Estado</th><th>Pagado</th><th></th></tr>
          {filas or '<tr><td colspan="6" class="nota">Aún no tiene reservas.</td></tr>'}</table></div>
        <div class="tarjeta"><h2>Reserva recurrente <span class="nota">(funcionalidad propia)</span></h2>
          <form method="post" action="/cliente/recurrente">
            <label>Días</label>{casillas_dias()}
            <div class="fila"><div><label>Desde (hora)</label><input type="time" name="hora_inicio" value="09:00" step="1800"></div>
            <div><label>Hasta (hora)</label><input type="time" name="hora_fin" value="13:00" step="1800"></div>
            <div><label>Desde (fecha)</label><input type="date" name="desde" value="{lunes}"></div>
            <div><label>Hasta (fecha)</label><input type="date" name="hasta" value="{lunes + timedelta(days=4)}"></div></div>
            <button>Reservar y pagar la serie</button></form>
          <p class="nota">Todo o nada: si una fecha no tiene cupo, no se reserva ninguna. 10 % de descuento desde 4 fechas.</p></div>"""
        self.responder(pagina("Cliente", contenido, f"Cliente {cid}"))

    def accion_buscar(self, form, sesion):
        s = SISTEMA
        inicio, fin = leer_periodo(form)
        s.validar_periodo(inicio, fin)
        opciones = s.opciones(inicio, fin)[:5]
        if not opciones:
            s.reservar(sesion["usuario"], inicio, fin)      # registra el rechazo y lanza el error
        precio = s.precio(inicio, fin)
        filas = "".join(
            f"<tr><td><b>{est}</b></td><td>el dueño suele seguir fuera {h:g} h más</td><td>"
            + boton_post("/cliente/reservar", {"fecha": form["fecha"], "inicio": form["inicio"], "fin": form["fin"],
                                               "estacionamiento": est}, f"Reservar y pagar {pesos(precio)}")
            + "</td></tr>" for est, h in opciones)
        self.responder(pagina("Opciones", f"""<div class="tarjeta"><h1>Opciones para {periodo(inicio, fin)}</h1>
            <p class="nota">Ordenadas de menor a mayor riesgo de que el propietario regrese.</p>
            <table><tr><th>Estacionamiento</th><th>Holgura</th><th></th></tr>{filas}</table>
            <p class="nota">Pago simulado: se descuenta primero su crédito a favor ({pesos(s.clientes[sesion['usuario']]['credito'])}).</p>
            <a href="/cliente">Volver</a></div>""", f"Cliente {sesion['usuario']}"))

    def accion_reservar(self, form, sesion):
        inicio, fin = leer_periodo(form)
        r = SISTEMA.reservar(sesion["usuario"], inicio, fin, est_elegido=form.get("estacionamiento", ""))
        self.volver("/cliente", ok=f"Reserva {r.id} creada en {r.estacionamiento} y pagada: "
                                   f"{pesos(r.pagado)} en dinero y {pesos(r.credito_usado)} con crédito.")

    def accion_cancelar(self, form, sesion):
        retenido, devuelto = SISTEMA.cancelar(sesion["usuario"], form.get("reserva", ""))
        self.volver("/cliente", ok=f"Reserva cancelada. Se devuelven {pesos(devuelto)}"
                                   + (f" y se retienen {pesos(retenido)} (menos de 2 h de anticipación)." if retenido else "."))

    def accion_liberar_reserva(self, form, sesion):
        libres = SISTEMA.liberar_reserva(sesion["usuario"], form.get("reserva", ""))
        self.volver("/cliente", ok=f"Estacionamiento liberado. {libres * 30} minutos vuelven a ofrecerse; "
                                   "la reserva ya estaba pagada y no hay devolución.")

    def accion_recurrente(self, form, sesion):
        creadas = SISTEMA.reserva_recurrente(
            sesion["usuario"], form["_dias"], leer_hora(form.get("hora_inicio")), leer_hora(form.get("hora_fin")),
            leer_dia(form.get("desde")), leer_dia(form.get("hasta")))
        total = sum(r.monto for r in creadas)
        mismo = len({r.estacionamiento for r in creadas}) == 1
        self.volver("/cliente", ok=f"Serie {creadas[0].serie}: {len(creadas)} reservas pagadas por {pesos(total)} "
                                   f"(descuento {creadas[0].descuento:.0%})"
                                   + (f", todas en {creadas[0].estacionamiento}." if mismo else "."))

    # =======================================================================
    # ADMINISTRADOR
    # =======================================================================
    def pagina_admin(self, consulta):
        sesion = self.exigir("administrador")
        if not sesion:
            return
        s = SISTEMA
        ahora = s.ahora()
        pendientes = [r for r in s.reservas if r.estado == PENDIENTE]
        afectadas = [r for r in s.reservas if r.estado == AFECTADA]
        activas = [r for r in s.reservas if r.estado == ASIGNADA and r.fin > ahora]

        fil_pend = "".join(
            f"<tr><td>{r.id}</td><td>{periodo(r.inicio, r.fin)}</td><td>{r.cliente}</td><td>{r.estacionamiento}</td><td>"
            + boton_post("/admin/asignar", {"reserva": r.id}, "Asignar") + "</td></tr>" for r in pendientes)
        fil_afec = ""
        for r in afectadas:
            alt = s.alternativas(r)
            fil_afec += (f"<tr><td>{r.id}</td><td>{periodo(r.inicio, r.fin)}</td><td>{r.cliente}</td>"
                         f"<td>{', '.join(alt[:4]) or '<b>ninguna</b>'}</td><td>"
                         + boton_post("/admin/resolver", {"reserva": r.id}, "Aplicar regla") + " "
                         + boton_post("/admin/compensar", {"reserva": r.id}, "Compensar", "peligro") + "</td></tr>")
        opciones_res = "".join(f'<option value="{r.id}">{r.id} · {periodo(r.inicio, r.fin)} · {r.estacionamiento}</option>'
                               for r in activas + pendientes)
        conteo = {}
        for est in s.estacionamientos.values():
            estado = est.estado_en(ahora)
            if s.reservas_que_ocupan(est.id, ahora, ahora + timedelta(minutes=1)):
                estado = "OCUPADO"
            conteo[estado] = conteo.get(estado, 0) + 1
        eventos = datos.leer_csv("historial.csv")[-15:]
        fil_ev = "".join(f"<tr><td>{e['fecha_hora']}</td><td>{e['tipo']}</td><td>{e['reserva']}</td>"
                         f"<td>{e['estacionamiento']}</td><td>{escape(e['actor'])}</td><td class='nota'>{escape(e['detalle'])}</td></tr>"
                         for e in reversed(eventos))
        contenido = f"""<h1>Administración</h1>{mensajes(consulta)}
        <p><a class="boton" href="/admin/dashboard">Abrir dashboard de indicadores</a></p>
        <div class="tarjeta"><h2>Estacionamientos ahora</h2>
          {' · '.join(f'{k}: <b>{v}</b>' for k, v in sorted(conteo.items()))}</div>
        <div class="tarjeta"><h2>Reservas pendientes de asignación ({len(pendientes)})</h2>
          <table><tr><th>Reserva</th><th>Período</th><th>Cliente</th><th>Retenido</th><th></th></tr>
          {fil_pend or '<tr><td colspan="5" class="nota">No hay pendientes.</td></tr>'}</table>
          {'<form method="post" action="/admin/asignar_todas"><button>Asignar todas al sugerido</button></form>' if pendientes else ''}</div>
        <div class="tarjeta"><h2>Contingencias: reservas afectadas ({len(afectadas)}) <span class="nota">(funcionalidad propia)</span></h2>
          <p class="nota">Regla: primero reasignar al estacionamiento de menor riesgo; compensar (devolución total + crédito 50 %) solo si no hay alternativa.</p>
          <table><tr><th>Reserva</th><th>Período</th><th>Cliente</th><th>Alternativas</th><th></th></tr>
          {fil_afec or '<tr><td colspan="5" class="nota">No hay contingencias abiertas.</td></tr>'}</table>
          {'<form method="post" action="/admin/resolver"><button>Resolver todas con la regla</button></form>' if afectadas else ''}</div>
        <div class="tarjeta"><h2>Asignar a otro / reasignar</h2>
          <form method="post" action="/admin/reasignar"><div class="fila">
            <div><label>Reserva</label><select name="reserva">{opciones_res}</select></div>
            <div><label>Nuevo estacionamiento</label><input name="estacionamiento" placeholder="Ej. E12" required></div>
            <div><label>Motivo</label><input name="motivo" value="decisión operativa"></div></div>
            <button>Reasignar</button></form>
          <p class="nota">El sistema verifica que el destino esté liberado, sin bloqueo, sin superposición y sobre el umbral.</p></div>
        <div class="tarjeta"><h2>Últimos eventos del historial</h2>
          <table><tr><th>Fecha y hora</th><th>Tipo</th><th>Reserva</th><th>Estac.</th><th>Actor</th><th>Detalle</th></tr>{fil_ev}</table></div>"""
        self.responder(pagina("Administración", contenido, "Administrador"))

    def accion_asignar(self, form, sesion):
        r = SISTEMA.asignar(form.get("reserva", ""), form.get("estacionamiento", "").upper())
        self.volver("/admin", ok=f"{r.id} asignada a {r.estacionamiento}.")

    def accion_asignar_todas(self, form, sesion):
        pendientes = [r for r in SISTEMA.reservas if r.estado == PENDIENTE]
        for r in pendientes:
            SISTEMA.asignar(r.id)
        self.volver("/admin", ok=f"{len(pendientes)} reservas asignadas.")

    def accion_reasignar(self, form, sesion):
        rid = form.get("reserva", "")
        r = SISTEMA.buscar_reserva(rid)
        destino = form.get("estacionamiento", "").strip().upper()
        if r.estado == PENDIENTE:
            nueva = SISTEMA.asignar(rid, destino)
        else:
            nueva = SISTEMA.reasignar(rid, destino, form.get("motivo", "") or "decisión operativa")
        self.volver("/admin", ok=f"{nueva.id} ahora está en {nueva.estacionamiento}.")

    def accion_resolver(self, form, sesion):
        if form.get("reserva"):
            resultados = [SISTEMA.resolver(SISTEMA.buscar_reserva(form["reserva"]))]
        else:
            resultados = SISTEMA.resolver_contingencias()
        self.volver("/admin", ok=" · ".join(resultados) or "No había contingencias.")

    def accion_compensar(self, form, sesion):
        credito = SISTEMA.compensar(form.get("reserva", ""))
        self.volver("/admin", ok=f"Reserva compensada: devolución total y crédito de {pesos(credito)}.")

    # =======================================================================
    # DASHBOARD
    # =======================================================================
    def pagina_dashboard(self, consulta):
        sesion = self.exigir("administrador")
        if not sesion:
            return
        self.responder(dashboard.pagina_dashboard(SISTEMA, consulta))
