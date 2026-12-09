"""
Sistema de Gestión de Estacionamientos Particulares — Entrega final (HEI ICIF, USS)
Solo biblioteca estándar de Python.

Ejecutar:  python main.py   y abrir  http://localhost:8000
"""
import webbrowser
from http.server import HTTPServer

import usuarios
import web
from sistema import Sistema

PUERTO = 8000


def main():
    sistema = Sistema()
    usuarios.crear_usuarios_iniciales(sistema.ids, list(sistema.clientes))
    web.SISTEMA = sistema
    servidor = HTTPServer(("127.0.0.1", PUERTO), web.Manejador)
    url = f"http://localhost:{PUERTO}"
    print(f"Sistema funcionando en {url}  (Ctrl+C para detener)")
    print("Cuentas de prueba: admin/admin123 · P01..P50/prop123 · clientes/cli123")
    try:
        webbrowser.open(url)
    except Exception:
        pass
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        print("\nServidor detenido. Los datos ya están guardados en la carpeta datos/.")


if __name__ == "__main__":
    main()
