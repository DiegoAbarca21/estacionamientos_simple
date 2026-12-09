"""
Piezas de HTML que comparten todas las páginas (estilo, encabezado, tablas,
mensajes). Solo arma texto HTML; no contiene reglas de negocio.
"""
from html import escape

from modelos import DIAS

ESTILO = """
:root { --fondo:#f4f6f8; --tarjeta:#fff; --texto:#1d2733; --suave:#5d6b7a; --borde:#dde3ea;
        --primario:#1f6feb; --ok:#1a7f37; --ok-f:#e6f4ea; --error:#c62828; --error-f:#fdecea;
        --aviso:#9a6700; --aviso-f:#fff6dd; }
* { box-sizing: border-box; }
body { margin:0; font-family: system-ui, -apple-system, "Segoe UI", Roboto, Arial, sans-serif;
       background:var(--fondo); color:var(--texto); font-size:15px; }
header { background:#0f2742; color:#fff; padding:14px 24px; display:flex; align-items:center;
         justify-content:space-between; gap:16px; flex-wrap:wrap; }
header a { color:#cfe3ff; text-decoration:none; margin-left:14px; }
header b { font-size:17px; }
main { max-width:1100px; margin:0 auto; padding:20px 16px 48px; }
h1 { font-size:22px; margin:6px 0 16px; }
h2 { font-size:17px; margin:0 0 12px; }
.tarjeta { background:var(--tarjeta); border:1px solid var(--borde); border-radius:10px;
           padding:18px; margin-bottom:18px; }
.rejilla { display:grid; grid-template-columns:repeat(auto-fit, minmax(300px, 1fr)); gap:18px; }
.rejilla .tarjeta { margin-bottom:0; }
label { display:block; font-size:13px; color:var(--suave); margin:8px 0 4px; }
input, select { width:100%; padding:8px 10px; border:1px solid var(--borde); border-radius:6px;
                font-size:15px; background:#fff; }
.fila { display:flex; gap:10px; } .fila > div { flex:1; }
button, .boton { display:inline-block; background:var(--primario); color:#fff; border:0;
                 border-radius:6px; padding:9px 16px; font-size:14px; cursor:pointer;
                 margin-top:12px; text-decoration:none; }
button.secundario { background:#fff; color:var(--primario); border:1px solid var(--primario); }
button.peligro { background:var(--error); }
button.chico { padding:5px 10px; margin:0; font-size:13px; }
table { width:100%; border-collapse:collapse; font-size:14px; }
th, td { text-align:left; padding:7px 8px; border-bottom:1px solid var(--borde); vertical-align:middle; }
th { color:var(--suave); font-weight:600; font-size:13px; }
td form { display:inline; }
.msg { padding:10px 14px; border-radius:8px; margin-bottom:16px; }
.msg.ok { background:var(--ok-f); color:var(--ok); }
.msg.error { background:var(--error-f); color:var(--error); }
.msg.aviso { background:var(--aviso-f); color:var(--aviso); }
.estado { font-size:12px; font-weight:600; padding:2px 8px; border-radius:10px; background:#eef1f5; }
.estado.PENDIENTE { background:#fff6dd; color:#9a6700; } .estado.ASIGNADA { background:#e6f0ff; color:#1f4fb5; }
.estado.AFECTADA { background:#fdecea; color:#c62828; } .estado.FINALIZADA { background:#e6f4ea; color:#1a7f37; }
.estado.COMPENSADA { background:#f3e8ff; color:#6b21a8; }
.nota { color:var(--suave); font-size:13px; }
.dias label { display:inline-flex; align-items:center; gap:4px; margin-right:10px; color:var(--texto); }
.dias input { width:auto; }
.cifra { font-size:26px; font-weight:700; } .cifra small { font-size:14px; color:var(--suave); font-weight:400; }
.grilla td { padding:0; border:1px solid #fff; height:18px; min-width:12px; }
.grilla th { font-size:11px; padding:2px 4px; }
.c-lib { background:#9fd3a8; } .c-blo { background:#f2a7a0; } .c-ocu { background:#7ea6f2; } .c-no { background:#e8ebef; }
.leyenda span { display:inline-block; width:12px; height:12px; border-radius:2px; vertical-align:middle; margin:0 4px 0 12px; }
.roles { display:grid; grid-template-columns:repeat(auto-fit, minmax(220px, 1fr)); gap:18px; margin-top:20px; }
.rol { display:block; background:#fff; border:1px solid var(--borde); border-radius:12px; padding:24px;
       text-decoration:none; color:var(--texto); }
.rol:hover { border-color:var(--primario); }
.rol b { font-size:18px; display:block; margin-bottom:6px; }
.login { max-width:380px; margin:40px auto; }
"""


def pagina(titulo, contenido, usuario="", refrescar=0):
    """Página completa. `refrescar` = segundos para recargar sola (dashboard)."""
    meta = f'<meta http-equiv="refresh" content="{refrescar}">' if refrescar else ""
    menu = ""
    if usuario:
        menu = f'<span>{escape(usuario)}<a href="/salir">Cerrar sesión</a></span>'
    return f"""<!DOCTYPE html>
<html lang="es"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">{meta}
<title>{escape(titulo)} · Estacionamientos</title><style>{ESTILO}</style></head>
<body><header><b>Gestión de Estacionamientos</b>{menu}</header>
<main>{contenido}</main></body></html>"""


def mensajes(consulta):
    """Muestra el mensaje que viene en la URL (?ok=... o ?error=...)."""
    html = ""
    for tipo in ("ok", "error", "aviso"):
        for texto in consulta.get(tipo, []):
            html += f'<div class="msg {tipo}">{escape(texto)}</div>'
    return html


def pesos(valor):
    return "$" + f"{int(valor):,}".replace(",", ".")


def periodo(inicio, fin):
    return f"{DIAS[inicio.weekday()]} {inicio:%d/%m %H:%M}–{fin:%H:%M}"


def etiqueta_estado(estado):
    return f'<span class="estado {estado}">{estado}</span>'


def boton_post(accion, campos, texto, clase=""):
    """Formulario de un solo botón (para acciones sobre una fila)."""
    ocultos = "".join(f'<input type="hidden" name="{k}" value="{escape(str(v))}">' for k, v in campos.items())
    return f'<form method="post" action="{accion}">{ocultos}<button class="chico {clase}">{texto}</button></form>'


def campos_periodo(fecha_defecto, inicio="09:00", fin="13:00"):
    return f"""<div class="fila">
  <div><label>Fecha</label><input type="date" name="fecha" value="{fecha_defecto}" required></div>
  <div><label>Desde</label><input type="time" name="inicio" value="{inicio}" step="1800" required></div>
  <div><label>Hasta</label><input type="time" name="fin" value="{fin}" step="1800" required></div></div>"""


def casillas_dias(marcados=(0, 1, 2, 3, 4)):
    return '<div class="dias">' + "".join(
        f'<label><input type="checkbox" name="dias" value="{d}"{" checked" if d in marcados else ""}>{DIAS[d]}</label>'
        for d in range(7)) + "</div>"
