"""
Vista - Actualizacion de nominas.

Carga los archivos requeridos y ejecuta la actualizacion de nominas para promotores.
"""

from __future__ import annotations

import os
from datetime import datetime

import openpyxl
from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ui.components.action_buttons import (
    create_back_button,
    create_primary_action_button,
    create_status_action_button,
    create_process_progress_bar,
)
from ui.components.drop_zone import DropZone
from core.actualizacion_nominas import procesar_actualizacion_nominas


class _ProcesoThread(QThread):
    progreso = Signal(int, str)
    terminado = Signal(str)
    error_ocurrido = Signal(str)

    def __init__(self, rutas: tuple[str, str, str]):
        super().__init__()
        self._rutas = rutas

    def run(self):
        try:
            carpeta = os.path.join(
                os.path.expanduser("~/Downloads"),
                f"Actualizacion_nominas_{datetime.now().strftime('%Y%m%d_%H%M%S')}",
            )
            ruta_salida = procesar_actualizacion_nominas(
                *self._rutas,
                carpeta,
                progreso_cb=lambda valor, mensaje: self.progreso.emit(valor, mensaje),
            )
            self.terminado.emit(ruta_salida)
        except BaseException as exc:
            self.error_ocurrido.emit(str(exc))


class VistaActualizacionNominas(QWidget):
    """Interfaz para cargar los archivos de la actualizacion de nominas."""

    def __init__(self, back_cb=None, parent=None):
        super().__init__(parent)
        self.setStyleSheet("VistaActualizacionNominas { background-color: #FFFFFF; }")

        outer = QVBoxLayout(self)
        outer.setContentsMargins(40, 36, 40, 36)
        outer.setSpacing(0)

        self._btn_back = create_back_button(on_click=back_cb)
        outer.addWidget(self._btn_back, 0, Qt.AlignLeft)
        outer.addSpacing(24)

        title = QLabel("Actualización de nóminas")
        title.setFont(QFont("Segoe UI", 24, QFont.Bold))
        title.setStyleSheet("color: #0098C4;")
        outer.addWidget(title)
        outer.addSpacing(10)

        desc = QLabel(
            "Carga los archivos necesarios para preparar la actualización de las "
            "nóminas y validar que sus formatos sean legibles."
        )
        desc.setFont(QFont("Segoe UI", 13))
        desc.setStyleSheet("color: #333;")
        desc.setWordWrap(True)
        outer.addWidget(desc)
        outer.addSpacing(22)

        section_title = QLabel("Archivos requeridos")
        section_title.setFont(QFont("Segoe UI", 13, QFont.Bold))
        section_title.setStyleSheet("color: #0098C4;")
        outer.addWidget(section_title)
        outer.addSpacing(6)

        req_body = QLabel(
            "  · Catálogo de puestos\n"
            "  · layout_roles\n"
            "  · layout_targets"
        )
        req_body.setFont(QFont("Segoe UI", 12))
        req_body.setStyleSheet("color: #333;")
        outer.addWidget(req_body)
        outer.addSpacing(18)

        drops = QHBoxLayout()
        drops.setSpacing(16)
        self._dz_catalogo = DropZone(
            "Arrastra aquí el archivo\nCatálogo de puestos",
            patron="puestos",
        )
        self._dz_layout_roles = DropZone(
            "Arrastra aquí el archivo\nlayout_roles",
            patron="layout_roles",
        )
        self._dz_layout_targets = DropZone(
            "Arrastra aquí el archivo\nlayout_targets",
            patron="layout_targets",
        )
        drops.addWidget(self._dz_catalogo)
        drops.addWidget(self._dz_layout_roles)
        drops.addWidget(self._dz_layout_targets)
        outer.addLayout(drops)
        outer.addSpacing(22)

        self._estado = QStackedWidget()
        self._estado.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.MinimumExpanding)
        outer.addWidget(self._estado)

        idle = QWidget()
        idle_layout = QVBoxLayout(idle)
        idle_layout.setContentsMargins(0, 0, 0, 0)
        idle_layout.setAlignment(Qt.AlignCenter)
        self._btn_validar = create_primary_action_button(
            "Validar archivos",
            on_click=self._validar_archivos,
        )
        idle_layout.addWidget(self._btn_validar)
        self._estado.addWidget(idle)

        progress = QWidget()
        progress_layout = QVBoxLayout(progress)
        progress_layout.setContentsMargins(0, 0, 0, 0)
        progress_layout.setAlignment(Qt.AlignCenter)
        progress_label = QLabel(
            "Procesando archivos…\n"
            "Este archivo puede tardar varios minutos por su tamaño."
        )
        progress_label.setFont(QFont("Segoe UI", 11))
        progress_label.setStyleSheet("color: #555;")
        progress_label.setAlignment(Qt.AlignCenter)
        progress_layout.addWidget(progress_label)
        self._progress_label = progress_label
        self._progress_bar = create_process_progress_bar(
            size=(420, 12),
            maximum=100,
            value=0,
        )
        progress_layout.addWidget(self._progress_bar)
        self._estado.addWidget(progress)

        error = QWidget()
        error_layout = QVBoxLayout(error)
        error_layout.setContentsMargins(0, 0, 0, 0)
        error_layout.setAlignment(Qt.AlignCenter)
        error_layout.setSpacing(10)
        self._lbl_error = QLabel()
        self._lbl_error.setFont(QFont("Segoe UI", 10))
        self._lbl_error.setStyleSheet("color: #C62828;")
        self._lbl_error.setWordWrap(True)
        self._lbl_error.setAlignment(Qt.AlignCenter)
        error_layout.addWidget(self._lbl_error)
        error_layout.addWidget(
            create_status_action_button(
                "↺  Volver a intentar",
                on_click=self._reiniciar,
                tone="error",
            ),
            0,
            Qt.AlignHCenter,
        )
        self._estado.addWidget(error)

        success = QWidget()
        success_layout = QVBoxLayout(success)
        success_layout.setContentsMargins(0, 0, 0, 0)
        success_layout.setAlignment(Qt.AlignCenter)
        success_layout.setSpacing(10)
        self._lbl_ok = QLabel()
        self._lbl_ok.setFont(QFont("Segoe UI", 11))
        self._lbl_ok.setStyleSheet("color: #2E7D32;")
        self._lbl_ok.setWordWrap(True)
        self._lbl_ok.setAlignment(Qt.AlignCenter)
        success_layout.addWidget(self._lbl_ok)
        success_layout.addWidget(
            create_status_action_button(
                "↺  Preparar de nuevo",
                on_click=self._reiniciar,
                tone="success",
            ),
            0,
            Qt.AlignHCenter,
        )
        self._estado.addWidget(success)

        self._estado.setCurrentIndex(0)
        outer.addStretch()

    def _archivos(self) -> tuple[tuple[str | None, str], ...]:
        return (
            (self._dz_catalogo.ruta, "catálogo de puestos"),
            (self._dz_layout_roles.ruta, "layout_roles"),
            (self._dz_layout_targets.ruta, "layout_targets"),
        )

    def _error_validacion(self) -> str | None:
        faltantes = [
            etiqueta
            for ruta, etiqueta in self._archivos()
            if not ruta or not os.path.exists(ruta)
        ]
        if faltantes:
            return "Faltan archivos requeridos: " + ", ".join(faltantes) + "."

        for ruta, etiqueta in self._archivos():
            try:
                wb = openpyxl.load_workbook(ruta, read_only=True, data_only=True)
                wb.close()
            except PermissionError:
                return f"El archivo {etiqueta} está abierto en Excel. Ciérralo e intenta de nuevo."
            except Exception:
                return f"No se pudo leer el archivo {etiqueta}. Asegúrate de que no esté dañado."
        return None

    def _validar_archivos(self):
        error = self._error_validacion()
        if error:
            self._lbl_error.setText(f"⚠  {error}")
            self._estado.setCurrentIndex(1)
            return

        self._btn_back.setEnabled(False)
        for drop_zone in (self._dz_catalogo, self._dz_layout_roles, self._dz_layout_targets):
            drop_zone.setEnabled(False)
        self._estado.setCurrentIndex(1)
        self._hilo = _ProcesoThread((
            self._dz_catalogo.ruta,
            self._dz_layout_roles.ruta,
            self._dz_layout_targets.ruta,
        ))
        self._hilo.terminado.connect(self._on_terminado)
        self._hilo.progreso.connect(self._on_progreso)
        self._hilo.error_ocurrido.connect(self._on_error)
        self._hilo.finished.connect(lambda: setattr(self, "_hilo", None))
        self._hilo.start()

    def _on_progreso(self, valor: int, mensaje: str):
        self._progress_bar.setValue(valor)
        self._progress_label.setText(
            f"{mensaje}\nEste archivo puede tardar varios minutos por su tamaño."
        )

    def _on_terminado(self, ruta_salida: str):
        self._btn_back.setEnabled(True)
        self._lbl_ok.setText(
            f"✓  Archivo guardado en Descargas:\n{ruta_salida}"
        )
        self._estado.setCurrentIndex(3)

    def _on_error(self, mensaje: str):
        self._btn_back.setEnabled(True)
        for drop_zone in (self._dz_catalogo, self._dz_layout_roles, self._dz_layout_targets):
            drop_zone.setEnabled(True)
        self._lbl_error.setText(f"⚠  {mensaje}")
        self._estado.setCurrentIndex(2)

    def _reiniciar(self):
        self._estado.setCurrentIndex(0)
        self._btn_back.setEnabled(True)
        self._dz_catalogo.reset()
        self._dz_layout_roles.reset()
        self._dz_layout_targets.reset()
        for drop_zone in (self._dz_catalogo, self._dz_layout_roles, self._dz_layout_targets):
            drop_zone.setEnabled(True)
