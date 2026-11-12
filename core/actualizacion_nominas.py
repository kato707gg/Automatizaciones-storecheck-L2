"""Actualizacion de nominas para promotores."""

from __future__ import annotations

import os
import re
import unicodedata
from copy import copy

import openpyxl


def _normalizar(valor: object) -> str:
    texto = unicodedata.normalize("NFKD", str(valor or ""))
    texto = "".join(ch for ch in texto if not unicodedata.combining(ch))
    texto = re.sub(r"\s*-\s*", "-", texto)
    return " ".join(texto.strip().split()).casefold()


def _normalizar_id(valor: object) -> str:
    if valor is None:
        return ""
    try:
        numero = float(valor)
        if numero.is_integer():
            return str(int(numero))
    except (TypeError, ValueError):
        pass
    return _normalizar(valor)


def _buscar_hoja(wb, nombres: tuple[str, ...]):
    objetivos = {_normalizar(nombre) for nombre in nombres}
    for nombre in wb.sheetnames:
        if _normalizar(nombre) in objetivos:
            return wb[nombre]
    return None


def _columnas_en_fila(ws, fila_idx: int, encabezados: tuple[str, ...]) -> dict[str, int]:
    objetivos = {_normalizar(encabezado) for encabezado in encabezados}
    encontradas = {}
    fila = next(ws.iter_rows(min_row=fila_idx, max_row=fila_idx, values_only=True))
    for col_idx, valor in enumerate(fila, start=1):
        normalizado = _normalizar(valor)
        if normalizado in objetivos:
            encontradas.setdefault(normalizado, col_idx)
    return encontradas


def _fila_encabezados(ws, encabezados: tuple[str, ...]) -> int:
    objetivos = {_normalizar(encabezado) for encabezado in encabezados}
    for fila_idx, fila in enumerate(
        ws.iter_rows(min_row=1, max_row=min(ws.max_row, 60), values_only=True),
        start=1,
    ):
        if objetivos.intersection({_normalizar(valor) for valor in fila}):
            return fila_idx
    raise ValueError(f"No se encontraron encabezados requeridos en la hoja '{ws.title}'.")


def _buscar_hoja_con_encabezados(wb, encabezados: tuple[str, ...]):
    for ws in wb.worksheets:
        try:
            fila = _fila_encabezados(ws, encabezados)
        except ValueError:
            continue
        columnas = _columnas_en_fila(ws, fila, encabezados)
        if all(_normalizar(encabezado) in columnas for encabezado in encabezados):
            return ws, fila, columnas
    nombres = ", ".join(wb.sheetnames)
    raise ValueError(
        f"No se encontro una hoja con los encabezados requeridos: "
        f"{', '.join(encabezados)}. Hojas disponibles: {nombres}"
    )


def _valor(fila, columna: int | None):
    return fila[columna - 1] if columna and len(fila) >= columna else None


def _copiar_fila(origen, destino):
    for col_idx in range(1, origen.parent.max_column + 1):
        origen_celda = origen.parent.cell(origen.row, col_idx)
        destino_celda = destino.parent.cell(destino.row, col_idx)
        destino_celda.value = origen_celda.value
        if origen_celda.has_style:
            destino_celda._style = copy(origen_celda._style)
        if origen_celda.number_format:
            destino_celda.number_format = origen_celda.number_format
        if origen_celda.alignment:
            destino_celda.alignment = copy(origen_celda.alignment)
        if origen_celda.protection:
            destino_celda.protection = copy(origen_celda.protection)


def _validar_ruta(ruta: str | None, descripcion: str):
    if not ruta or not os.path.exists(ruta):
        raise ValueError(f"No se encontro {descripcion}.")


def _eliminar_filas_no_coincidentes(ws, fila_inicio: int, columna: int, objetivo: str):
    rangos = []
    inicio_rango = None
    for row_idx in range(fila_inicio, ws.max_row + 1):
        coincide = _normalizar(ws.cell(row_idx, columna).value) == objetivo
        if coincide:
            if inicio_rango is not None:
                rangos.append((inicio_rango, row_idx - inicio_rango))
                inicio_rango = None
        elif inicio_rango is None:
            inicio_rango = row_idx
    if inicio_rango is not None:
        rangos.append((inicio_rango, ws.max_row - inicio_rango + 1))

    for inicio, cantidad in reversed(rangos):
        ws.delete_rows(inicio, cantidad)


def procesar_actualizacion_nominas(
    ruta_catalogo_puestos: str,
    ruta_layout_roles: str,
    ruta_layout_targets: str,
    carpeta_salida: str,
    progreso_cb=None,
) -> str:
    """Genera una copia actualizada de layout_targets y devuelve su ruta."""
    def reportar(valor: int, mensaje: str):
        if progreso_cb:
            progreso_cb(valor, mensaje)

    reportar(5, "Validando archivos de entrada…")
    _validar_ruta(ruta_catalogo_puestos, "el catalogo de puestos")
    _validar_ruta(ruta_layout_roles, "la plantilla layout_roles")
    _validar_ruta(ruta_layout_targets, "la plantilla layout_targets")

    nombre_salida = os.path.basename(ruta_layout_targets)
    ruta_salida = os.path.join(carpeta_salida, nombre_salida)
    if os.path.abspath(ruta_salida) == os.path.abspath(ruta_layout_targets):
        raise ValueError("La carpeta de salida debe ser distinta al archivo layout_targets original.")

    wb_catalogo = openpyxl.load_workbook(ruta_catalogo_puestos, data_only=True, read_only=True)
    wb_roles = openpyxl.load_workbook(ruta_layout_roles, data_only=True, read_only=True)
    wb_targets = openpyxl.load_workbook(ruta_layout_targets)
    try:
        reportar(15, "Leyendo catálogo de promotores…")
        ws_catalogo = _buscar_hoja(wb_catalogo, ("Promotores", "Promotor"))
        ws_roles = _buscar_hoja(wb_roles, ("Puestos",))
        if ws_catalogo is None:
            raise ValueError("No se encontro la hoja 'Promotores' en el catalogo de puestos.")
        if ws_roles is None:
            raise ValueError("No se encontro la hoja 'Puestos' en layout_roles.")

        fila_cat = _fila_encabezados(ws_catalogo, ("Puesto", "Nombre completo", "Nomina"))
        columnas_cat = _columnas_en_fila(
            ws_catalogo, fila_cat, ("Puesto", "Nombre completo", "Nomina", "Nómina")
        )
        col_puesto_cat = columnas_cat.get(_normalizar("Puesto"))
        col_nombre_cat = columnas_cat.get(_normalizar("Nombre completo"))
        col_nomina_cat = columnas_cat.get(_normalizar("Nomina")) or columnas_cat.get(_normalizar("Nómina"))
        if not all((col_puesto_cat, col_nombre_cat, col_nomina_cat)):
            raise ValueError("Faltan las columnas Puesto, Nombre completo o Nomina en Promotores.")

        fila_roles = _fila_encabezados(ws_roles, ("ID Puesto", "Puesto"))
        columnas_roles = _columnas_en_fila(ws_roles, fila_roles, ("ID Puesto", "Puesto"))
        col_id_roles = columnas_roles.get(_normalizar("ID Puesto"))
        col_puesto_roles = columnas_roles.get(_normalizar("Puesto"))
        if not col_id_roles or not col_puesto_roles:
            raise ValueError("Faltan las columnas ID Puesto o Puesto en layout_roles/Puestos.")

        ids_por_puesto = {}
        for fila in ws_roles.iter_rows(min_row=fila_roles + 1, values_only=True):
            puesto = _normalizar(_valor(fila, col_puesto_roles))
            if puesto:
                ids_por_puesto[puesto] = _valor(fila, col_id_roles)

        filas_cruces = []
        for fila in ws_catalogo.iter_rows(min_row=fila_cat + 1, values_only=True):
            puesto = _valor(fila, col_puesto_cat)
            puesto_norm = _normalizar(puesto)
            if not puesto_norm:
                continue
            puesto_id = ids_por_puesto.get(puesto_norm)
            if puesto_id is None:
                continue
            filas_cruces.append([
                puesto_id,
                puesto,
                _valor(fila, col_nomina_cat),
                _valor(fila, col_nombre_cat),
            ])
        if not filas_cruces:
            raise ValueError("No se encontraron promotores con un ID de puesto coincidente.")

        reportar(35, "Creando hoja Cruces…")
        if "Cruces" in wb_targets.sheetnames:
            del wb_targets["Cruces"]
        ws_cruces = wb_targets.create_sheet("Cruces")
        for col_idx, encabezado in enumerate(("ID", "Puestos", "Nomina", "Nombre completo"), 1):
            ws_cruces.cell(row=1, column=col_idx, value=encabezado).font = openpyxl.styles.Font(bold=True)
        for row_idx, valores in enumerate(filas_cruces, 2):
            for col_idx, valor in enumerate(valores, 1):
                ws_cruces.cell(row=row_idx, column=col_idx, value=valor)
        ws_cruces.freeze_panes = "A2"

        ws_targets, fila_target, columnas = _buscar_hoja_con_encabezados(
            wb_targets,
            (
                "Indicador-Nombre",
                "Id Usuario",
                "Usuario",
                "Id",
                "Objetivo",
                "Atributo Usuario 1",
                "Accion",
            ),
        )
        columnas.update(
            _columnas_en_fila(
                ws_targets,
                fila_target,
                ("Objetivo tipo texto",),
            )
        )
        col_indicador = columnas[_normalizar("Indicador-Nombre")]
        col_id = columnas[_normalizar("Id Usuario")]
        col_objetivo = columnas[_normalizar("Objetivo")]
        col_atributo = columnas[_normalizar("Atributo Usuario 1")]
        col_accion = columnas[_normalizar("Accion")]
        reportar(50, "Filtrando objetivos de usuario…")
        _eliminar_filas_no_coincidentes(
            ws_targets,
            fila_target + 1,
            col_indicador,
            _normalizar("Objetivos de Usuario - Puesto"),
        )

        cruces_por_id = {
            _normalizar_id(fila[0]): fila
            for fila in filas_cruces
            if fila[0] is not None
        }
        reportar(65, "Actualizando nóminas existentes…")
        for row_idx in range(fila_target + 1, ws_targets.max_row + 1):
            cruce = cruces_por_id.get(_normalizar_id(ws_targets.cell(row_idx, col_id).value))
            if not cruce:
                continue
            _, _, nomina, nombre_completo = cruce
            objetivo = ws_targets.cell(row_idx, col_objetivo).value
            atributo = ws_targets.cell(row_idx, col_atributo).value
            if _normalizar(objetivo) != _normalizar(nomina) or _normalizar(atributo) != _normalizar(nombre_completo):
                ws_targets.cell(row_idx, col_objetivo, value=nomina)
                ws_targets.cell(row_idx, col_atributo, value=nombre_completo)
                ws_targets.cell(row_idx, col_accion, value="UPDATE")

        ids_targets = {
            _normalizar_id(ws_targets.cell(row_idx, col_id).value)
            for row_idx in range(fila_target + 1, ws_targets.max_row + 1)
            if ws_targets.cell(row_idx, col_id).value is not None
        }
        ids_faltantes = [
            cruce
            for cruce in filas_cruces
            if _normalizar_id(cruce[0]) not in ids_targets
        ]
        if ids_faltantes:
            reportar(78, "Agregando promotores nuevos…")
            fila_plantilla = ws_targets.max_row
            if fila_plantilla <= fila_target:
                raise ValueError("No se encontró una fila de objetivos para usar como plantilla.")

            col_id_objetivo = columnas.get(_normalizar("Id"))
            col_usuario = columnas.get(_normalizar("Usuario"))
            col_objetivo_tipo_texto = columnas.get(_normalizar("Objetivo tipo texto"))
            if not col_usuario:
                raise ValueError("No se encontró la columna Usuario en layout_targets.")

            for cruce in ids_faltantes:
                nueva_fila = ws_targets.max_row + 1
                _copiar_fila(
                    ws_targets.cell(fila_plantilla, 1),
                    ws_targets.cell(nueva_fila, 1),
                )
                if col_id_objetivo:
                    ws_targets.cell(nueva_fila, col_id_objetivo).value = None
                if col_objetivo_tipo_texto:
                    ws_targets.cell(nueva_fila, col_objetivo_tipo_texto).value = None
                ws_targets.cell(nueva_fila, col_id, value=cruce[0])
                ws_targets.cell(
                    nueva_fila,
                    col_usuario,
                    value=f"{cruce[0]} - {cruce[1]}",
                )
                ws_targets.cell(nueva_fila, col_objetivo, value=cruce[2])
                ws_targets.cell(nueva_fila, col_atributo, value=cruce[3])
                ws_targets.cell(nueva_fila, col_accion, value="ADD")

        reportar(90, "Guardando layout_targets en Descargas…")
        os.makedirs(carpeta_salida, exist_ok=True)
        wb_targets.save(ruta_salida)
        if not os.path.isfile(ruta_salida):
            raise RuntimeError("No se pudo confirmar la creación del archivo final.")
        reportar(100, "Archivo guardado correctamente en Descargas.")
    except BaseException:
        if os.path.exists(ruta_salida):
            os.remove(ruta_salida)
        if os.path.isdir(carpeta_salida) and not os.listdir(carpeta_salida):
            os.rmdir(carpeta_salida)
        raise
    finally:
        wb_catalogo.close()
        wb_roles.close()
        wb_targets.close()

    return ruta_salida
