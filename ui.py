import logging
import os
import threading
import time
import tkinter as tk
from tkinter import ttk
from typing import Any, Dict, Optional

import cv2
from PIL import Image, ImageTk

from main import CameraCaptureState, CaptureResult, ClipCaptureService, ConfigError, bootstrap_service
LOGGER = logging.getLogger(__name__)


class ClipGigantinhoApp:
    def __init__(self, service: ClipCaptureService) -> None:
        self.service = service
        self.root = tk.Tk()
        self.root.title("ClipGigantinho")
        self.root.attributes("-fullscreen", True)
        self.root.configure(bg="black")
        self.capture_in_progress = False
        self.status_message = tk.StringVar(value="Pronto")

        self.video_labels: Dict[str, tk.Label] = {}
        self.video_status_labels: Dict[str, tk.Label] = {}
        self._latest_frames: Dict[str, Optional[Any]] = {}
        self._latest_frames_lock = threading.Lock()
        self._preview_threads: Dict[str, threading.Thread] = {}
        self._preview_stop = threading.Event()
        self._running = True
        self._prefix_popup: Optional[tk.Toplevel] = None

        self._build_layout()
        self._open_video_streams()
        self._refresh_clip_list()
        self._bind_events()
        self._schedule_video_refresh()

    def _build_layout(self) -> None:
        self.root.grid_columnconfigure(0, weight=1, uniform="layout")
        self.root.grid_columnconfigure(1, weight=4, uniform="layout")
        self.root.grid_rowconfigure(0, weight=1)

        left_panel = tk.Frame(self.root, bg="#1f1f1f")
        left_panel.grid(row=0, column=0, sticky="nsew")
        left_panel.grid_rowconfigure(1, weight=1)
        left_panel.grid_columnconfigure(0, weight=1)

        header = tk.Label(
            left_panel,
            text="Clips salvos",
            bg="#1f1f1f",
            fg="white",
            font=("Segoe UI", 16, "bold"),
        )
        header.grid(row=0, column=0, sticky="ew", padx=12, pady=(12, 4))

        list_container = tk.Frame(left_panel, bg="#1f1f1f")
        list_container.grid(row=1, column=0, sticky="nsew", padx=12, pady=8)
        list_container.grid_rowconfigure(0, weight=1)
        list_container.grid_columnconfigure(0, weight=1)

        self.clip_listbox = tk.Listbox(
            list_container, bg="#2d2d2d", fg="white", bd=1, relief="solid", font=("Consolas", 12)
        )
        self.clip_listbox.grid(row=0, column=0, sticky="nsew")
        scrollbar = ttk.Scrollbar(list_container, orient="vertical", command=self.clip_listbox.yview)
        scrollbar.grid(row=0, column=1, sticky="ns")
        self.clip_listbox.configure(yscrollcommand=scrollbar.set)

        self.empty_state_label = tk.Label(
            left_panel,
            text="Nenhum clip salvo ainda",
            bg="#1f1f1f",
            fg="#b0b0b0",
            font=("Segoe UI", 11),
        )
        self.empty_state_label.grid(row=2, column=0, sticky="ew", padx=12)

        status_label = tk.Label(
            left_panel,
            textvariable=self.status_message,
            bg="#1f1f1f",
            fg="#a7d7ff",
            wraplength=300,
            justify="left",
            font=("Segoe UI", 11),
        )
        status_label.grid(row=3, column=0, sticky="ew", padx=12, pady=(8, 12))

        right_panel = tk.Frame(self.root, bg="black")
        right_panel.grid(row=0, column=1, sticky="nsew")
        right_panel.grid_rowconfigure(0, weight=1)
        right_panel.grid_rowconfigure(1, weight=1)
        right_panel.grid_columnconfigure(0, weight=1)

        self._create_camera_panel(right_panel, "CAM1", 0)
        self._create_camera_panel(right_panel, "CAM2", 1)

    def _create_camera_panel(self, parent: tk.Frame, camera_id: str, row: int) -> None:
        panel = tk.Frame(parent, bg="black")
        panel.grid(row=row, column=0, sticky="nsew", padx=10, pady=10)
        panel.grid_rowconfigure(0, weight=1)
        panel.grid_columnconfigure(0, weight=1)

        image_label = tk.Label(panel, bg="black")
        image_label.grid(row=0, column=0, sticky="nsew")

        status_overlay = tk.Label(
            panel,
            text=f"{camera_id} indisponível",
            bg="#000000",
            fg="#ff6b6b",
            font=("Segoe UI", 14, "bold"),
        )
        status_overlay.place(relx=0.5, rely=0.5, anchor="center")

        title = tk.Label(
            panel,
            text=camera_id,
            bg="#000000",
            fg="white",
            font=("Segoe UI", 11, "bold"),
        )
        title.place(relx=0.02, rely=0.03, anchor="nw")

        self.video_labels[camera_id] = image_label
        self.video_status_labels[camera_id] = status_overlay

    def _bind_events(self) -> None:
        self.root.bind("<Return>", self._on_capture_key)
        self.root.bind_all("<Escape>", self._on_exit_key)
        self.root.protocol("WM_DELETE_WINDOW", self.close)

    def _on_exit_key(self, _event=None) -> None:
        LOGGER.info("ESC pressionado, encerrando aplicação")
        self.close()

    def _open_video_streams(self) -> None:
        os.environ.setdefault(
            "OPENCV_FFMPEG_CAPTURE_OPTIONS",
            "rtsp_transport;tcp|max_delay;500000|fflags;nobuffer|flags;low_delay|reorder_queue_size;0",
        )
        self._preview_stop.clear()
        for camera_id, url in self.service.preview_urls().items():
            self._latest_frames[camera_id] = None
            worker = threading.Thread(
                target=self._capture_preview_worker,
                args=(camera_id, url),
                daemon=True,
                name=f"{camera_id}-preview-worker",
            )
            worker.start()
            self._preview_threads[camera_id] = worker

    def _capture_preview_worker(self, camera_id: str, url: str) -> None:
        reconnect_wait_seconds = 0.3
        while not self._preview_stop.is_set():
            cap = cv2.VideoCapture(url, cv2.CAP_FFMPEG)
            cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
            if not cap.isOpened():
                cap.release()
                self._preview_stop.wait(reconnect_wait_seconds)
                continue
            try:
                while not self._preview_stop.is_set():
                    ok, frame = cap.read()
                    if not ok or frame is None:
                        with self._latest_frames_lock:
                            self._latest_frames[camera_id] = None
                        break
                    with self._latest_frames_lock:
                        self._latest_frames[camera_id] = frame
                    time.sleep(0.001)
            finally:
                cap.release()
            self._preview_stop.wait(reconnect_wait_seconds)

    def _refresh_clip_list(self) -> None:
        clips = self.service.list_history()
        self.clip_listbox.delete(0, tk.END)
        for clip_name in clips:
            self.clip_listbox.insert(tk.END, clip_name)
        if clips:
            self.empty_state_label.configure(text="")
        else:
            self.empty_state_label.configure(text="Nenhum clip salvo ainda")

    def _on_capture_key(self, _event=None) -> None:
        if self.capture_in_progress:
            self.status_message.set("Captura já em processamento. Aguarde a conclusão.")
            return
        if self.service.is_naming_enabled():
            self._open_prefix_popup()
            return
        self._start_capture("")

    def _open_prefix_popup(self) -> None:
        if self._prefix_popup is not None and self._prefix_popup.winfo_exists():
            self._prefix_popup.focus_force()
            return
        popup = tk.Toplevel(self.root)
        popup.title("Nome do clip")
        popup.transient(self.root)
        popup.grab_set()
        popup.configure(bg="#1f1f1f")
        popup.resizable(False, False)
        popup.geometry("+300+250")

        label = tk.Label(
            popup,
            text="Prefixo opcional:",
            bg="#1f1f1f",
            fg="white",
            font=("Segoe UI", 11),
        )
        label.grid(row=0, column=0, padx=12, pady=(12, 4), sticky="w")

        entry = tk.Entry(popup, width=40, font=("Segoe UI", 11))
        entry.grid(row=1, column=0, padx=12, pady=(0, 10), sticky="ew")
        entry.focus_set()

        button_row = tk.Frame(popup, bg="#1f1f1f")
        button_row.grid(row=2, column=0, padx=12, pady=(0, 12), sticky="e")

        def confirm_capture(_event=None) -> None:
            prefix = entry.get()
            popup.destroy()
            self._prefix_popup = None
            self._start_capture(prefix)

        def cancel_capture(_event=None) -> None:
            popup.destroy()
            self._prefix_popup = None
            self.status_message.set("Captura cancelada pelo operador.")

        ttk.Button(button_row, text="Cancelar", command=cancel_capture).pack(side=tk.RIGHT, padx=(8, 0))
        ttk.Button(button_row, text="Salvar", command=confirm_capture).pack(side=tk.RIGHT)

        popup.bind("<Return>", confirm_capture)
        popup.bind("<Escape>", cancel_capture)
        popup.protocol("WM_DELETE_WINDOW", cancel_capture)
        self._prefix_popup = popup

    def _start_capture(self, prefix: str) -> None:
        self.capture_in_progress = True
        self.status_message.set("Capturando clips das duas câmeras...")
        LOGGER.info("Iniciando captura de clip (prefixo=%r)", prefix)

        def worker() -> None:
            try:
                result = self.service.capture_clip_pair(prefix)
            except RuntimeError as exc:
                LOGGER.error("Falha ao capturar clip: %s", exc)
                self.root.after(0, lambda: self._on_capture_error(str(exc)))
                return
            self.root.after(0, lambda: self._on_capture_finished(result))

        threading.Thread(target=worker, daemon=True, name="capture-worker").start()

    def _on_capture_error(self, message: str) -> None:
        self.capture_in_progress = False
        self.status_message.set(message)
        LOGGER.error("Erro de captura: %s", message)

    def _on_capture_finished(self, result: CaptureResult) -> None:
        self.capture_in_progress = False
        self._refresh_clip_list()
        summary = self._build_capture_summary(result)
        self.status_message.set(summary)
        for item in result.camera_results:
            if item.state == CameraCaptureState.COMPLETED:
                continue
            level = logging.WARNING if item.state in {CameraCaptureState.PARTIAL, CameraCaptureState.INSUFFICIENT_HISTORY} else logging.ERROR
            LOGGER.log(level, "[%s] %s: %s", item.camera_id, item.state.value, item.message)
        LOGGER.info("Resultado da captura: %s", summary)

    def _build_capture_summary(self, result: CaptureResult) -> str:
        parts = []
        for camera_result in result.camera_results:
            camera = camera_result.camera_id
            if camera_result.state == CameraCaptureState.COMPLETED:
                parts.append(f"{camera}: salvo")
            elif camera_result.state == CameraCaptureState.PARTIAL:
                parts.append(f"{camera}: salvo parcial ({camera_result.used_segments}s)")
            elif camera_result.state == CameraCaptureState.INSUFFICIENT_HISTORY:
                parts.append(f"{camera}: histórico insuficiente")
            elif camera_result.state == CameraCaptureState.UNAVAILABLE_SOURCE:
                parts.append(f"{camera}: câmera indisponível")
            elif camera_result.state == CameraCaptureState.FFMPEG_FAILURE:
                details = camera_result.message.split(":", 1)[-1].strip()
                if len(details) > 80:
                    details = f"{details[:77]}..."
                parts.append(f"{camera}: erro FFmpeg ({details})")
            elif camera_result.state == CameraCaptureState.STORAGE_FAILURE:
                parts.append(f"{camera}: erro de armazenamento")
            else:
                parts.append(f"{camera}: {camera_result.state.value}")
        return " | ".join(parts)

    def _schedule_video_refresh(self) -> None:
        if not self._running:
            return
        for camera_id in self.video_labels:
            with self._latest_frames_lock:
                frame = self._latest_frames.get(camera_id)
            status_label = self.video_status_labels[camera_id]
            image_label = self.video_labels[camera_id]
            if frame is None:
                status_label.lift()
                continue
            status_label.lower()
            frame = frame.copy()
            frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            frame = cv2.resize(frame, (1200, 360))
            image = Image.fromarray(frame)
            image_tk = ImageTk.PhotoImage(image=image)
            image_label.image = image_tk
            image_label.configure(image=image_tk)
        self.root.after(30, self._schedule_video_refresh)

    def close(self) -> None:
        if not self._running:
            return
        self._running = False
        self._preview_stop.set()
        for worker in self._preview_threads.values():
            if worker.is_alive():
                worker.join(timeout=1)
        self.service.stop()
        self.root.destroy()

    def run(self) -> None:
        self.root.mainloop()


def configure_logging() -> None:
    level_name = os.getenv("CLIP_LOG_LEVEL", "INFO").strip().upper()
    level = getattr(logging, level_name, logging.INFO)
    log_file = os.getenv("CLIP_LOG_FILE", "clipgigantinho.log").strip() or "clipgigantinho.log"
    handlers: list[logging.Handler] = [logging.StreamHandler(), logging.FileHandler(log_file, encoding="utf-8")]
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
        handlers=handlers,
        force=True,
    )
    LOGGER.info("Logging inicializado em %s (nível=%s)", log_file, level_name)


def run_application() -> None:
    configure_logging()
    try:
        service = bootstrap_service()
    except ConfigError as exc:
        LOGGER.error("[config] %s", exc)
        raise SystemExit(1) from exc

    app = ClipGigantinhoApp(service)
    app.run()


if __name__ == "__main__":
    run_application()
