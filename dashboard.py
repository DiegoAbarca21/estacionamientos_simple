"""
Dashboard operacional y económico (opción A de la entrega final).

Los indicadores se CALCULAN EN CADA VISITA a partir de los mismos datos que usa
el sistema (reservas en memoria/CSV, liberaciones e historial.csv), y la página
se recarga sola cada 15 segundos. Por eso, cualquier operación hecha en la
interfaz (reservar, cancelar, bloquear...) se refleja sin reconstruir nada.

Los gráficos se dibujan como SVG desde Python: no requieren librerías ni internet.
"""
from datetime import date, datetime, timedelta
from html import escape

import datos
from modelos import BLOQUE, CANCELADA, FINALIZADA, LIBERADA, ASIGNADA, PENDIENTE, bloques
from paginas import pagina, pesos

ESTADOS_USADOS = (PENDIENTE, ASIGNADA, FINALIZADA, LIBERADA)   # ocuparon o tienen derecho a ocupar

DEFINICIONES = [
    ("Utilización de la capacidad ofrecida",
     "Bloques reservados ÷ bloques ofrecidos × 100", "%",
     "reservas.csv (reservas pendientes, asignadas, finalizadas o liberadas) y liberaciones.csv (bloques ofrecidos que cumplen el umbral de 80 %)"),
    ("Ingresos", "Σ monto_cobrado de las reservas del período", "CLP",
     "reservas.csv; incluye lo retenido por cancelaciones tardías; 80 % propietario / 20 % operador"),
    ("Duración promedio de estadía", "Σ horas usadas ÷ N.º de reservas finalizadas o liberadas", "horas",
     "reservas.csv (inicio y fin, o fin_real si el cliente liberó antes)"),
    ("Tasa de cancelación", "Reservas canceladas ÷ reservas creadas × 100", "%",
     "reservas.csv (estado CANCELADA)"),
    ("Frecuencia de contingencias", "Reservas afectadas por un bloqueo ÷ reservas creadas × 100", "%",
     "historial.csv (eventos AFECTADA_POR_BLOQUEO)"),
]


# ===========================================================================
# Filtros
# ===========================================================================
def dec(valor, decimales=1):
    """Número con coma decimal (formato chileno)."""
    return f"{valor:.{decimales}f}".replace(".", ",")


def leer_filtros(s, consulta):
    hoy = s.ahora().date()

    def fecha(nombre, defecto):
        try:
            return datetime.strptime(consulta.get(nombre, [""])[0], "%Y-%m-%d").date()
        except ValueError:
            return defecto

    return {"desde": fecha("desde", hoy - timedelta(days=20)), "hasta": fecha("hasta", hoy),
            "est": consulta.get("est", ["todos"])[0], "origen": consulta.get("origen", ["todos"])[0]}


def pasa_filtro(f, dia, est, origen):
    return (f["desde"] <= dia <= f["hasta"] and f["est"] in ("todos", est)
            and f["origen"] in ("todos", origen))


# ===========================================================================
# Cálculo de indicadores
# ===========================================================================
def calcular(s, f):
    reservas = [r for r in s.reservas if pasa_filtro(f, r.inicio.date(), r.estacionamiento, r.origen)]
    creadas = [r for r in reservas if not r.reserva_origen]          # sin contar continuaciones
    ids_creadas = {r.id for r in creadas}
    historial = datos.leer_csv("historial.csv")

    # Capacidad ofrecida: bloques liberados que cumplen la política de oferta
    ofrecidos = set()
    for est in s.estacionamientos.values():
        if f["est"] not in ("todos", est.id):
            continue
        for b in est.bloques_liberados:
            if f["desde"] <= b.date() <= f["hasta"]:
                p = s.perfil.get((est.id, b.weekday(), b.strftime("%H:%M")))
                if p is None or p >= 0.80:
                    ofrecidos.add((est.id, b))
    # Bloques reservados (dentro de la oferta)
    ocupados = set()
    horas_usadas, n_usadas = 0.0, 0
    for r in reservas:
        if r.estado in ESTADOS_USADOS:
            for b in bloques(r.inicio, r.fin_real or r.fin):
                if (r.estacionamiento, b) in ofrecidos:
                    ocupados.add((r.estacionamiento, b))
        if r.estado in (FINALIZADA, LIBERADA) and not r.reserva_origen:
            horas_usadas += ((r.fin_real or r.fin) - r.inicio).total_seconds() / 3600
            n_usadas += 1

    afectadas = {e["reserva"] for e in historial if e["tipo"] == "AFECTADA_POR_BLOQUEO" and e["reserva"] in ids_creadas}
    rechazos = [e for e in historial if e["tipo"] == "SOLICITUD_RECHAZADA" and e["inicio"]
                and pasa_filtro(f, datetime.strptime(e["inicio"], "%Y-%m-%d %H:%M").date(), f["est"], e["origen"])]
    if f["est"] != "todos":
        rechazos = []                         # un rechazo no pertenece a ningún estacionamiento

    def porcentaje(a, b):
        return 100 * a / b if b else 0.0

    kpi = {
        "utilizacion": porcentaje(len(ocupados), len(ofrecidos)),
        "horas_ofrecidas": len(ofrecidos) / 2, "horas_reservadas": len(ocupados) / 2,
        "ingresos": sum(r.monto_cobrado for r in reservas),
        "ingresos_propietarios": sum(r.pago_propietario for r in reservas),
        "ingresos_operador": sum(r.comision_operador for r in reservas),
        "duracion": horas_usadas / n_usadas if n_usadas else 0.0, "n_usadas": n_usadas,
        "cancelacion": porcentaje(sum(1 for r in creadas if r.estado == CANCELADA), len(creadas)),
        "n_canceladas": sum(1 for r in creadas if r.estado == CANCELADA),
        "contingencias": porcentaje(len(afectadas), len(creadas)), "n_afectadas": len(afectadas),
        "creadas": len(creadas), "rechazos": len(rechazos),
        "compensaciones": sum(r.compensacion for r in reservas),
        "reales": sum(1 for r in creadas if r.origen == "REAL"),
        "ficticias": sum(1 for r in creadas if r.origen == "FICTICIO"),
    }

    # Datos para gráficos
    ingresos_dia = {}
    dia = f["desde"]
    while dia <= f["hasta"]:
        ingresos_dia[dia] = 0
        dia += timedelta(days=1)
    for r in reservas:
        ingresos_dia[r.inicio.date()] = ingresos_dia.get(r.inicio.date(), 0) + r.monto_cobrado

    por_hora = {}
    for h in range(6, 24):
        of = sum(1 for (_, b) in ofrecidos if b.hour == h)
        oc = sum(1 for (_, b) in ocupados if b.hour == h)
        por_hora[f"{h:02d}"] = porcentaje(oc, of)

    por_estado = {}
    for r in creadas:
        por_estado[r.estado] = por_estado.get(r.estado, 0) + 1
    return kpi, ingresos_dia, por_hora, por_estado


# ===========================================================================
# Gráficos SVG
# ===========================================================================
def tope_redondo(valor):
    """Redondea hacia arriba a 1, 2, 2,5 o 5 por potencia de 10 (ejes legibles)."""
    if valor <= 0:
        return 1
    potencia = 10 ** (len(str(int(valor))) - 1)
    for paso in (1, 2, 2.5, 5, 10):
        if valor <= paso * potencia:
            return paso * potencia
    return 10 * potencia


def grafico_barras(etiquetas, valores, formato, color="#1f6feb", alto=230, etiqueta_cada=1):
    ancho, izq, abajo, arriba = 760, 56, 34, 14
    n = max(len(valores), 1)
    maximo = tope_redondo(max(valores) if valores else 0)
    paso = (ancho - izq - 10) / n
    svg = [f'<svg viewBox="0 0 {ancho} {alto}" width="100%" role="img" style="max-width:{ancho}px">']
    for i in range(5):                                    # líneas guía
        y = arriba + (alto - abajo - arriba) * i / 4
        valor = maximo * (4 - i) / 4
        svg.append(f'<line x1="{izq}" x2="{ancho - 10}" y1="{y:.1f}" y2="{y:.1f}" stroke="#e3e8ee"/>')
        svg.append(f'<text x="{izq - 6}" y="{y + 4:.1f}" font-size="11" text-anchor="end" fill="#5d6b7a">{formato(valor)}</text>')
    for i, (etq, v) in enumerate(zip(etiquetas, valores)):
        h = (alto - abajo - arriba) * v / maximo
        x = izq + i * paso + paso * 0.15
        y = alto - abajo - h
        svg.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{paso * 0.7:.1f}" height="{h:.1f}" fill="{color}" rx="2">'
                   f'<title>{escape(str(etq))}: {formato(v)}</title></rect>')
        if i % etiqueta_cada == 0:
            svg.append(f'<text x="{x + paso * 0.35:.1f}" y="{alto - abajo + 16}" font-size="11" text-anchor="middle" '
                       f'fill="#5d6b7a">{escape(str(etq))}</text>')
    svg.append("</svg>")
    return "".join(svg)


def grafico_horizontal(datos_estado, alto_fila=30):
    orden = ["PENDIENTE", "ASIGNADA", "FINALIZADA", "LIBERADA", "CANCELADA", "AFECTADA", "COMPENSADA"]
    colores = {"PENDIENTE": "#d4a72c", "ASIGNADA": "#1f6feb", "FINALIZADA": "#1a7f37", "LIBERADA": "#4c9a64",
               "CANCELADA": "#8c959f", "AFECTADA": "#c62828", "COMPENSADA": "#8250df"}
    filas = [(e, datos_estado.get(e, 0)) for e in orden]
    total = sum(v for _, v in filas) or 1
    maximo = max(v for _, v in filas) or 1
    ancho, izq = 760, 110
    alto = alto_fila * len(filas) + 10
    svg = [f'<svg viewBox="0 0 {ancho} {alto}" width="100%" role="img" style="max-width:{ancho}px">']
    for i, (estado, v) in enumerate(filas):
        y = 5 + i * alto_fila
        w = (ancho - izq - 140) * v / maximo
        svg.append(f'<text x="{izq - 8}" y="{y + 18}" font-size="12" text-anchor="end" fill="#1d2733">{estado}</text>')
        svg.append(f'<rect x="{izq}" y="{y + 5}" width="{w:.1f}" height="{alto_fila - 10}" fill="{colores[estado]}" rx="2"/>')
        svg.append(f'<text x="{izq + w + 8:.1f}" y="{y + 18}" font-size="12" fill="#5d6b7a">{v} ({100 * v / total:.0f} %)</text>')
    svg.append("</svg>")
    return "".join(svg)


# ===========================================================================
# Página
# ===========================================================================
def pagina_dashboard(s, consulta):
    f = leer_filtros(s, consulta)
    kpi, ingresos_dia, por_hora, por_estado = calcular(s, f)
    opciones_est = '<option value="todos">Todos</option>' + "".join(
        f'<option value="{e}"{" selected" if f["est"] == e else ""}>{e}</option>' for e in s.ids)
    opciones_origen = "".join(
        f'<option value="{v}"{" selected" if f["origen"] == v else ""}>{t}</option>'
        for v, t in (("todos", "Todos"), ("REAL", "Solo reales"), ("FICTICIO", "Solo ficticios")))

    def tarjeta(titulo, valor, detalle):
        return f'<div class="tarjeta"><h2>{titulo}</h2><div class="cifra">{valor}</div><p class="nota">{detalle}</p></div>'

    tarjetas = "".join([
        tarjeta("Utilización de capacidad ofrecida", f"{dec(kpi['utilizacion'])} %",
                f"{dec(kpi['horas_reservadas'])} h reservadas de {dec(kpi['horas_ofrecidas'])} h ofrecidas"),
        tarjeta("Ingresos", pesos(kpi["ingresos"]),
                f"Propietarios {pesos(kpi['ingresos_propietarios'])} · operador {pesos(kpi['ingresos_operador'])}"),
        tarjeta("Duración promedio de estadía", f"{dec(kpi['duracion'], 2)} <small>h</small>",
                f"sobre {kpi['n_usadas']} reservas usadas"),
        tarjeta("Tasa de cancelación", f"{dec(kpi['cancelacion'])} %",
                f"{kpi['n_canceladas']} de {kpi['creadas']} reservas"),
        tarjeta("Frecuencia de contingencias", f"{dec(kpi['contingencias'])} %",
                f"{kpi['n_afectadas']} reservas afectadas · compensaciones {pesos(kpi['compensaciones'])}"),
        tarjeta("Demanda no atendida", f"{kpi['rechazos']}", "solicitudes rechazadas por falta de cupo"),
    ])
    dias = list(ingresos_dia.keys())
    etiquetas_dias = [d.strftime("%d/%m") for d in dias]
    cada = max(1, len(dias) // 14)
    definiciones = "".join(f"<tr><td><b>{n}</b></td><td>{fo}</td><td>{u}</td><td class='nota'>{fu}</td></tr>"
                           for n, fo, u, fu in DEFINICIONES)
    contenido = f"""<h1>Dashboard de indicadores</h1>
    <p class="nota">Calculado a las {datetime.now():%H:%M:%S} · se actualiza solo cada 15 s ·
      reservas del período: <b>{kpi['reales']}</b> reales y <b>{kpi['ficticias']}</b> del historial FICTICIO de prueba.
      <a href="/admin">← Volver a administración</a></p>
    <form class="tarjeta" method="get" action="/admin/dashboard"><div class="fila">
      <div><label>Desde</label><input type="date" name="desde" value="{f['desde']}"></div>
      <div><label>Hasta</label><input type="date" name="hasta" value="{f['hasta']}"></div>
      <div><label>Estacionamiento</label><select name="est">{opciones_est}</select></div>
      <div><label>Origen de los datos</label><select name="origen">{opciones_origen}</select></div>
      </div><button>Aplicar filtros</button></form>
    <div class="rejilla">{tarjetas}</div><br>
    <div class="tarjeta"><h2>Ingresos por día (CLP)</h2>
      {grafico_barras(etiquetas_dias, list(ingresos_dia.values()), pesos, etiqueta_cada=cada)}</div>
    <div class="tarjeta"><h2>Utilización de la capacidad ofrecida por hora del día (%)</h2>
      {grafico_barras(list(por_hora.keys()), list(por_hora.values()), lambda v: f"{v:.0f} %", color="#1a7f37")}
      <p class="nota">Muestra en qué horas sobra oferta (barras bajas) y dónde conviene buscar más clientes o ajustar la tarifa.</p></div>
    <div class="tarjeta"><h2>Reservas por estado</h2>{grafico_horizontal(por_estado)}</div>
    <div class="tarjeta"><h2>Definición de los indicadores</h2>
      <table><tr><th>Indicador</th><th>Fórmula</th><th>Unidad</th><th>Fuente</th></tr>{definiciones}</table>
      <p class="nota">Período: reservas cuyo inicio cae entre las fechas del filtro. Los datos marcados FICTICIO fueron
      generados por <code>generar_historial_ficticio.py</code> usando las mismas reglas del sistema; no son observaciones reales.</p></div>"""
    return pagina("Dashboard", contenido, "Administrador", refrescar=15)
