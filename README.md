# Gestión de Estacionamientos Particulares — Entrega final

Sistema web del Hito Evaluativo Integrativo ICIF (Universidad San Sebastián).
Incluye las seis funcionalidades consolidadas, las correcciones de la segunda entrega
(interfaz HTML con usuario y contraseña, y pago instantáneo) y la extensión
**opción A: dashboard dinámico**.

## Requisitos

- Python 3.8 o superior. **No hay que instalar nada**: solo se usa la biblioteca estándar
  (`http.server`, `csv`, `datetime`, `hashlib`, `secrets`, `os`, `re`, `random`, `heapq`).
- Un navegador web (Chrome, Edge o Firefox).

## Cómo ejecutar

```
python generar_historial_ficticio.py     (opcional: crea un historial de prueba de 3 semanas)
python main.py                           (inicia el sistema)
```

`main.py` abre el navegador en **http://localhost:8000**. Para detenerlo: `Ctrl+C` en la consola.

La carpeta entregada ya trae un historial ficticio generado. Conviene volver a ejecutar
`generar_historial_ficticio.py` el día anterior a la presentación, para que las fechas
queden alrededor de ese día.

## Cuentas de prueba

| Rol | Usuario | Contraseña |
|---|---|---|
| Administrador | `admin` | `admin123` |
| Propietario | `P01` a `P50` (P07 es dueño de E07) | `prop123` |
| Cliente | `C01` a `C30` (C11 a C30 son clientes ficticios) | `cli123` |

Las contraseñas se guardan cifradas con PBKDF2-SHA256 y sal aleatoria (`datos/usuarios.csv`).
Si se borra `usuarios.csv`, se vuelve a crear al iniciar.

## Archivos

| Archivo | Contenido |
|---|---|
| `main.py` | Inicia el servidor web y crea las cuentas de prueba |
| `web.py` | Rutas y páginas de cada rol (portada, inicio de sesión, propietario, cliente, administrador) |
| `dashboard.py` | Cálculo de los KPI, gráficos SVG y filtros del dashboard |
| `paginas.py` | Estilo y piezas HTML compartidas |
| `sistema.py` | Clase `Sistema`: reglas de negocio, pagos y las seis funcionalidades |
| `modelos.py` | Clases `Estacionamiento` y `Reserva`; funciones de fechas |
| `datos.py` | Lectura y escritura de los CSV y del dataset |
| `usuarios.py` | Cuentas y verificación de contraseñas |
| `generar_historial_ficticio.py` | Historial de prueba marcado como FICTICIO |
| `datos/dataset_estacionamientos.csv` | Dataset original de la Entrega 1 (720 registros, 50 estacionamientos) |
| `datos/clientes.csv` | Clientes y su crédito a favor |
| `datos/liberaciones.csv`, `bloqueos.csv` | Disponibilidad declarada por los propietarios |
| `datos/reservas.csv` | Estado de cada reserva y sus montos (pagado, devuelto, cobrado, reparto 80/20) |
| `datos/historial.csv` | Todos los eventos con fecha, hora, identificadores y origen (REAL o FICTICIO) |

## Reglas de pago (corrección de la segunda entrega)

| Situación | Resultado |
|---|---|
| Al reservar | Se paga el total en ese momento (primero se usa el crédito a favor) |
| Cancelación con 2 h o más de anticipación | Se devuelve todo |
| Cancelación con menos de 2 h | Se retiene el 50 % |
| Reserva no usada (no llegó) | No hay devolución |
| Liberación anticipada (se fue antes) | No hay devolución; el resto del período vuelve a ofrecerse |
| Propietario recupera su espacio y no hay alternativa | Devolución total + crédito del 50 % |

## Guion de demostración (≈ 6 minutos de sistema + dashboard)

1. Portada → **Administrador** → *Abrir dashboard*: anotar ingresos, tasa de cancelación y reservas reales (0).
2. En otra pestaña: **Cliente C04** → reservar mañana 10:00–13:00 → elegir la primera opción → *Reservar y pagar*.
3. Volver al dashboard (se actualiza solo): ingresos +$3.000 y 1 reserva real.
4. **Administrador** → *Asignar*.
5. **Propietario** del estacionamiento reservado (ej. P05) → *Bloquear* mañana 10:00–13:00 → el sistema pide confirmación → confirmar: la reserva queda AFECTADA.
6. **Administrador** → *Compensar* → rechazado (hay alternativa). *Aplicar regla* → reasignada.
7. **Cliente C04** → *Cancelar* (más de 2 h antes): se devuelve todo. Dashboard: la tasa de cancelación sube.
8. Mostrar las funciones propias: horario recurrente (propietario, `sáb` y `dom` 10:00–18:00) y reserva recurrente (cliente C10, L-V de la próxima semana).
9. Dashboard: filtrar por *Solo reales* y por estacionamiento; explicar los KPI.
10. Detener (`Ctrl+C`) y volver a iniciar: los datos siguen ahí.

Para empezar desde cero, sin historial: borrar los CSV de `datos/` excepto el dataset y ejecutar `python main.py`.

## Pruebas

```
python pruebas/verificar_reglas.py     (40 casos de reglas; usa una copia temporal de los datos)
python pruebas/prueba_web.py           (31 casos por HTTP; requiere python main.py en otra consola)
```
