"""
Usuarios y contraseñas (biblioteca estándar: hashlib y secrets).

Las contraseñas NO se guardan en texto plano: se guarda una "sal" aleatoria
y el hash PBKDF2-SHA256 de la contraseña con esa sal (datos/usuarios.csv).

Cuentas de demostración que se crean la primera vez:
  administrador:  admin       / admin123
  propietarios:   P01 ... P50 / prop123    (P07 es dueño de E07)
  clientes:       C01 ... C10 / cli123
"""
import hashlib
import secrets

import datos

COLUMNAS = ["usuario", "rol", "sal", "hash"]
ITERACIONES = 100_000


def calcular_hash(clave, sal):
    return hashlib.pbkdf2_hmac("sha256", clave.encode("utf-8"), bytes.fromhex(sal), ITERACIONES).hex()


def nuevo_usuario(usuario, rol, clave):
    sal = secrets.token_hex(16)
    return {"usuario": usuario, "rol": rol, "sal": sal, "hash": calcular_hash(clave, sal)}


def crear_usuarios_iniciales(ids_estacionamientos, ids_clientes):
    """Crea datos/usuarios.csv si no existe."""
    if datos.existe("usuarios.csv"):
        return
    filas = [nuevo_usuario("admin", "administrador", "admin123")]
    for est_id in ids_estacionamientos:
        filas.append(nuevo_usuario("P" + est_id[1:], "propietario", "prop123"))
    for cliente in ids_clientes:
        filas.append(nuevo_usuario(cliente, "cliente", "cli123"))
    datos.escribir_csv("usuarios.csv", COLUMNAS, filas)


def verificar(usuario, clave, rol):
    """True si el usuario existe, tiene ese rol y la contraseña es correcta."""
    for fila in datos.leer_csv("usuarios.csv"):
        if fila["usuario"].upper() == usuario.upper() and fila["rol"] == rol:
            # compare_digest compara sin revelar información por el tiempo de respuesta
            return secrets.compare_digest(calcular_hash(clave, fila["sal"]), fila["hash"])
    return False
