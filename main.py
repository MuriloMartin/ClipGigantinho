import logging
import os
import re
import signal
import subprocess
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Dict, Iterable, List, Optional, Tuple


SEGMENT_PATTERN = "%Y%m%d_%H%M%S"
DEFAULT_CLIP_DURATION_SECONDS = 10
DEFAULT_MAX_BUFFER_SECONDS = 40
DEFAULT_BUFFER_DIR_CAM1 = "clips_buffer_cam1"
DEFAULT_BUFFER_DIR_CAM2 = "clips_buffer_cam2"
DEFAULT_OUTPUT_DIR = "clips"
DEFAULT_ENABLE_NAMING = False
DEFAULT_PREFIX_MAX_LENGTH = 48
SEGMENT_FINALIZATION_GRACE_SECONDS = 1.2
STALE_TEMP_MAX_AGE_SECONDS = 600
LOGGER = logging.getLogger(__name__)


class ConfigError(ValueError):
    pass


class CameraCaptureState(str, Enum):
    PROCESSING = "processing"
    COMPLETED = "completed"
    PARTIAL = "partial"
    INSUFFICIENT_HISTORY = "insufficient_history"
    UNAVAILABLE_SOURCE = "unavailable_source"
    FFMPEG_FAILURE = "ffmpeg_failure"
    STORAGE_FAILURE = "storage_failure"


@dataclass(frozen=True)
class CaptureConfig:
    cam1_url: str
    cam2_url: str
    preview_cam1_url: str
    preview_cam2_url: str
    clip_duration_seconds: int
    max_buffer_seconds: int
    buffer_dir_cam1: Path
    buffer_dir_cam2: Path
    output_dir: Path
    enable_clip_naming: bool
    prefix_max_length: int


@dataclass(frozen=True)
class CameraCaptureResult:
    camera_id: str
    state: CameraCaptureState
    message: str
    output_file: Optional[Path] = None
    used_segments: int = 0


@dataclass(frozen=True)
class CaptureResult:
    requested_at: datetime
    camera_results: List[CameraCaptureResult]

    @property
    def has_any_success(self) -> bool:
        return any(result.state == CameraCaptureState.COMPLETED for result in self.camera_results)

    @property
    def is_partial(self) -> bool:
        return self.has_any_success and any(
            result.state != CameraCaptureState.COMPLETED for result in self.camera_results
        )


@dataclass
class _CameraRuntime:
    camera_id: str
    rtsp_url: str
    buffer_dir: Path
    process: Optional[subprocess.Popen] = None
    stderr_thread: Optional[threading.Thread] = None
    stop_stderr_reader: threading.Event = field(default_factory=threading.Event)


def _read_required_env(env: Dict[str, str], keys: Iterable[str], label: str) -> str:
    for key in keys:
        value = env.get(key)
        if value is not None and value.strip():
            return value.strip()
    keys_list = ", ".join(keys)
    raise ConfigError(f"Missing required environment variable for {label}. Expected one of: {keys_list}")


def _read_int_env(
    env: Dict[str, str],
    keys: Iterable[str],
    label: str,
    minimum: int,
    default: Optional[int] = None,
) -> int:
    raw: Optional[str] = None
    for key in keys:
        if key in env:
            raw = env[key]
            break
    if raw is None:
        if default is None:
            keys_list = ", ".join(keys)
            raise ConfigError(f"Missing required numeric variable for {label}. Expected: {keys_list}")
        return default
    try:
        value = int(raw)
    except (TypeError, ValueError) as exc:
        raise ConfigError(f"Invalid value for {label}: {raw!r}. Expected an integer.") from exc
    if value < minimum:
        raise ConfigError(f"Invalid value for {label}: {value}. Minimum allowed is {minimum}.")
    return value


def _read_bool_env(env: Dict[str, str], keys: Iterable[str], default: bool) -> bool:
    for key in keys:
        if key not in env:
            continue
        raw = str(env[key]).strip().lower()
        if raw in {"1", "true", "yes", "on"}:
            return True
        if raw in {"0", "false", "no", "off"}:
            return False
        raise ConfigError(f"Invalid boolean value for {key}: {env[key]!r}")
    return default


def _read_path_env(env: Dict[str, str], keys: Iterable[str], default: str) -> Path:
    for key in keys:
        value = env.get(key)
        if value is not None and value.strip():
            return Path(value.strip()).resolve()
    return Path(default).resolve()


def _read_optional_env(env: Dict[str, str], keys: Iterable[str]) -> Optional[str]:
    for key in keys:
        value = env.get(key)
        if value is not None and value.strip():
            return value.strip()
    return None


def load_config(env: Optional[Dict[str, str]] = None) -> CaptureConfig:
    source = dict(env if env is not None else os.environ)
    cam1_url = _read_required_env(source, ("CAM1_RTSP_URL",), "camera 1 URL")
    cam2_url = _read_required_env(source, ("CAM2_RTSP_URL",), "camera 2 URL")
    preview_cam1_url = _read_optional_env(source, ("PREVIEW_CAM1_RTSP_URL",)) or cam1_url
    preview_cam2_url = _read_optional_env(source, ("PREVIEW_CAM2_RTSP_URL",)) or cam2_url
    clip_duration_seconds = _read_int_env(
        source,
        ("CLIP_DURATION_SECONDS",),
        "clip duration",
        minimum=1,
        default=DEFAULT_CLIP_DURATION_SECONDS,
    )
    max_buffer_seconds = _read_int_env(
        source,
        ("MAX_BUFFER_SECONDS",),
        "max buffer size",
        minimum=clip_duration_seconds,
        default=DEFAULT_MAX_BUFFER_SECONDS,
    )
    output_dir = _read_path_env(source, ("CLIP_OUTPUT_DIR",), DEFAULT_OUTPUT_DIR)
    buffer_dir_cam1 = _read_path_env(source, ("BUFFER_DIR_CAM1",), DEFAULT_BUFFER_DIR_CAM1)
    buffer_dir_cam2 = _read_path_env(source, ("BUFFER_DIR_CAM2",), DEFAULT_BUFFER_DIR_CAM2)
    prefix_max_length = _read_int_env(
        source, ("CLIP_NAME_PREFIX_MAX_LENGTH",), "clip prefix max length", minimum=8, default=DEFAULT_PREFIX_MAX_LENGTH
    )
    enable_clip_naming = _read_bool_env(source, ("ENABLE_CLIP_NAMING",), default=DEFAULT_ENABLE_NAMING)

    return CaptureConfig(
        cam1_url=cam1_url,
        cam2_url=cam2_url,
        preview_cam1_url=preview_cam1_url,
        preview_cam2_url=preview_cam2_url,
        clip_duration_seconds=clip_duration_seconds,
        max_buffer_seconds=max_buffer_seconds,
        buffer_dir_cam1=buffer_dir_cam1,
        buffer_dir_cam2=buffer_dir_cam2,
        output_dir=output_dir,
        enable_clip_naming=enable_clip_naming,
        prefix_max_length=prefix_max_length,
    )


def ensure_directory(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)


def normalize_prefix(raw_prefix: str, max_length: int) -> str:
    stripped = (raw_prefix or "").strip()
    if not stripped:
        return ""
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "_", stripped)
    cleaned = re.sub(r"\s+", "_", cleaned)
    cleaned = re.sub(r"_+", "_", cleaned).strip("._")
    if len(cleaned) > max_length:
        cleaned = cleaned[:max_length].rstrip("._")
    return cleaned


def build_base_name(prefix: str, requested_at: datetime) -> str:
    timestamp = requested_at.strftime(SEGMENT_PATTERN)
    return f"{prefix}_{timestamp}" if prefix else timestamp


def build_unique_clip_path(output_dir: Path, base_name: str, camera_id: str) -> Path:
    candidate = output_dir / f"{base_name}_{camera_id}.mp4"
    if not candidate.exists():
        return candidate
    index = 1
    while True:
        retry = output_dir / f"{base_name}_{camera_id}_{index}.mp4"
        if not retry.exists():
            return retry
        index += 1


def _escaped_ffmpeg_list_path(path: Path) -> str:
    return str(path.resolve()).replace("\\", "/").replace("'", "'\\''")


def write_concat_file(segments: List[Path], output_dir: Path) -> Path:
    tmp_file = NamedTemporaryFile(mode="w", encoding="utf-8", suffix=".concat.tmp", dir=output_dir, delete=False)
    with tmp_file as handle:
        for segment in segments:
            handle.write(f"file '{_escaped_ffmpeg_list_path(segment)}'\n")
    concat_path = Path(tmp_file.name)
    final_path = concat_path.with_suffix(".concat.txt")
    os.replace(concat_path, final_path)
    return final_path


def cleanup_stale_temp_files(directory: Path, max_age_seconds: int = STALE_TEMP_MAX_AGE_SECONDS) -> int:
    now = time.time()
    removed = 0
    for path in directory.rglob("*"):
        if not path.is_file():
            continue
        if not (
            path.name.endswith(".tmp")
            or path.name.endswith(".concat.tmp")
            or path.name.endswith(".clip.tmp")
            or path.name.endswith(".tmp.mp4")
        ):
            continue
        age_seconds = now - path.stat().st_mtime
        if age_seconds < max_age_seconds:
            continue
        try:
            path.unlink()
            removed += 1
        except OSError as exc:
            LOGGER.warning("[cleanup] failed removing stale temp file %s: %s", path, exc)
    return removed


def list_segment_files(buffer_dir: Path) -> List[Path]:
    if not buffer_dir.exists():
        return []
    return sorted(path for path in buffer_dir.iterdir() if path.is_file() and path.suffix.lower() == ".mp4")


def is_finalized_segment(path: Path, capture_time: float) -> bool:
    try:
        return path.stat().st_mtime <= (capture_time - SEGMENT_FINALIZATION_GRACE_SECONDS)
    except OSError:
        return False


def list_finalized_segments(buffer_dir: Path, capture_time: float) -> List[Path]:
    return [segment for segment in list_segment_files(buffer_dir) if is_finalized_segment(segment, capture_time)]


def rotate_buffer(buffer_dir: Path, max_segments: int, capture_time: Optional[float] = None) -> int:
    effective_capture_time = capture_time if capture_time is not None else time.time()
    finalized = list_finalized_segments(buffer_dir, effective_capture_time)
    if len(finalized) <= max_segments:
        return 0
    removable = finalized[: len(finalized) - max_segments]
    removed = 0
    for segment in removable:
        try:
            segment.unlink()
            removed += 1
        except OSError as exc:
            LOGGER.warning("[rotation] failed removing %s: %s", segment, exc)
    return removed


def select_segments_for_clip(buffer_dir: Path, duration_seconds: int, capture_time: float) -> Tuple[List[Path], bool]:
    finalized = list_finalized_segments(buffer_dir, capture_time)
    if not finalized:
        return [], True
    insufficient_history = len(finalized) < duration_seconds
    selected = finalized[-duration_seconds:] if duration_seconds > 0 else finalized
    return selected, insufficient_history


def list_final_clip_names(output_dir: Path) -> List[str]:
    if not output_dir.exists():
        return []
    clips: List[str] = []
    for path in output_dir.rglob("*.mp4"):
        if not path.is_file():
            continue
        name = path.name
        if "_CAM1" not in name and "_CAM2" not in name:
            continue
        clips.append(name)
    clips.sort()
    return clips


class ClipCaptureService:
    def __init__(self, config: CaptureConfig) -> None:
        self.config = config
        self._segmenters: Dict[str, _CameraRuntime] = {
            "CAM1": _CameraRuntime("CAM1", config.cam1_url, config.buffer_dir_cam1),
            "CAM2": _CameraRuntime("CAM2", config.cam2_url, config.buffer_dir_cam2),
        }
        self._capture_lock = threading.Lock()
        self._capture_active = threading.Event()
        self._rotation_thread: Optional[threading.Thread] = None
        self._rotation_stop = threading.Event()
        self._running = False
        self._signal_handlers_registered = False

    def camera_urls(self) -> Dict[str, str]:
        return {camera_id: runtime.rtsp_url for camera_id, runtime in self._segmenters.items()}

    def preview_urls(self) -> Dict[str, str]:
        return {
            "CAM1": self.config.preview_cam1_url,
            "CAM2": self.config.preview_cam2_url,
        }

    def is_naming_enabled(self) -> bool:
        return self.config.enable_clip_naming

    def start(self) -> None:
        if self._running:
            return
        for runtime in self._segmenters.values():
            ensure_directory(runtime.buffer_dir)
            self._clear_buffer(runtime.buffer_dir)
            cleanup_stale_temp_files(runtime.buffer_dir)
        ensure_directory(self.config.output_dir)
        cleanup_stale_temp_files(self.config.output_dir)
        for runtime in self._segmenters.values():
            runtime.process = self._start_segmenter(runtime)
            runtime.stop_stderr_reader.clear()
            runtime.stderr_thread = threading.Thread(
                target=self._read_ffmpeg_stderr, args=(runtime,), daemon=True, name=f"{runtime.camera_id}-stderr"
            )
            runtime.stderr_thread.start()
        self._rotation_stop.clear()
        self._rotation_thread = threading.Thread(target=self._rotation_loop, daemon=True, name="buffer-rotation")
        self._rotation_thread.start()
        self._register_signal_handlers()
        self._running = True

    def stop(self) -> None:
        if not self._running:
            return
        self._rotation_stop.set()
        if self._rotation_thread and self._rotation_thread.is_alive():
            self._rotation_thread.join(timeout=2)
        for runtime in self._segmenters.values():
            runtime.stop_stderr_reader.set()
            self._stop_process(runtime.process)
            runtime.process = None
        self._running = False

    def list_history(self) -> List[str]:
        return list_final_clip_names(self.config.output_dir)

    def capture_clip_pair(self, raw_prefix: str) -> CaptureResult:
        if not self._running:
            raise RuntimeError("Capture service is not running.")
        if not self._capture_lock.acquire(blocking=False):
            raise RuntimeError("A capture is already in progress.")
        self._capture_active.set()
        try:
            requested_at = datetime.now()
            capture_time = time.time()
            normalized_prefix = normalize_prefix(raw_prefix, self.config.prefix_max_length)
            base_name = build_base_name(normalized_prefix, requested_at)
            camera_results = [
                self._capture_single_camera(camera_id, runtime, base_name, capture_time)
                for camera_id, runtime in self._segmenters.items()
            ]
            return CaptureResult(requested_at=requested_at, camera_results=camera_results)
        finally:
            self._capture_active.clear()
            self._capture_lock.release()

    def _capture_single_camera(
        self, camera_id: str, runtime: _CameraRuntime, base_name: str, capture_time: float
    ) -> CameraCaptureResult:
        process = runtime.process
        if process is None or process.poll() is not None:
            LOGGER.error("[%s] source unavailable while capturing clip", camera_id)
            return CameraCaptureResult(
                camera_id=camera_id,
                state=CameraCaptureState.UNAVAILABLE_SOURCE,
                message=f"{camera_id} source unavailable.",
            )

        selected_segments, insufficient_history = select_segments_for_clip(
            runtime.buffer_dir, self.config.clip_duration_seconds, capture_time
        )
        selected_segments = [segment for segment in selected_segments if segment.exists()]
        insufficient_history = insufficient_history or len(selected_segments) < self.config.clip_duration_seconds
        if not selected_segments:
            return CameraCaptureResult(
                camera_id=camera_id,
                state=CameraCaptureState.INSUFFICIENT_HISTORY,
                message=f"{camera_id} has no finalized segments yet.",
            )

        destination = build_unique_clip_path(self.config.output_dir, base_name, camera_id)
        temp_destination = destination.with_name(f"{destination.stem}.tmp.mp4")
        concat_path: Optional[Path] = None

        try:
            concat_path = write_concat_file(selected_segments, self.config.output_dir)
            encode_cmd = [
                "ffmpeg",
                "-hide_banner",
                "-loglevel",
                "error",
                "-y",
                "-fflags",
                "+genpts",
                "-f",
                "concat",
                "-safe",
                "0",
                "-i",
                str(concat_path),
                "-map",
                "0:v:0",
                "-map",
                "0:a:0",
                "-c",
                "copy",
                "-movflags",
                "+faststart",
                str(temp_destination),
            ]
            encode_result = subprocess.run(encode_cmd, capture_output=True, text=True, check=False)
            if encode_result.returncode != 0:
                error = encode_result.stderr.strip() or "re-encode mode failed"
                LOGGER.error("[%s] ffmpeg failed while assembling clip. error=%s", camera_id, error)
                return CameraCaptureResult(
                    camera_id=camera_id,
                    state=CameraCaptureState.FFMPEG_FAILURE,
                    message=f"{camera_id}: {error}",
                )
            if not temp_destination.exists() or temp_destination.stat().st_size == 0:
                LOGGER.error("[%s] output file was not created by ffmpeg", camera_id)
                return CameraCaptureResult(
                    camera_id=camera_id,
                    state=CameraCaptureState.STORAGE_FAILURE,
                    message=f"{camera_id}: output file was not created.",
                )

            os.replace(temp_destination, destination)
            if insufficient_history:
                return CameraCaptureResult(
                    camera_id=camera_id,
                    state=CameraCaptureState.PARTIAL,
                    message=f"{camera_id} saved with available history ({len(selected_segments)}s).",
                    output_file=destination,
                    used_segments=len(selected_segments),
                )
            return CameraCaptureResult(
                camera_id=camera_id,
                state=CameraCaptureState.COMPLETED,
                message=f"{camera_id} saved successfully.",
                output_file=destination,
                used_segments=len(selected_segments),
            )
        except OSError as exc:
            LOGGER.exception("[%s] storage failure while saving clip", camera_id)
            return CameraCaptureResult(
                camera_id=camera_id,
                state=CameraCaptureState.STORAGE_FAILURE,
                message=f"{camera_id}: storage failure while saving clip ({exc}).",
            )
        finally:
            if concat_path and concat_path.exists():
                concat_path.unlink(missing_ok=True)
            if temp_destination.exists():
                temp_destination.unlink(missing_ok=True)

    def _rotation_loop(self) -> None:
        while not self._rotation_stop.is_set():
            if self._capture_active.is_set():
                self._rotation_stop.wait(0.1)
                continue
            now = time.time()
            for runtime in self._segmenters.values():
                rotate_buffer(runtime.buffer_dir, self.config.max_buffer_seconds, capture_time=now)
            self._rotation_stop.wait(1.0)

    def _clear_buffer(self, buffer_dir: Path) -> None:
        for path in buffer_dir.glob("*.mp4"):
            try:
                path.unlink()
            except OSError as exc:
                LOGGER.warning("[startup] failed clearing old buffer file %s: %s", path, exc)

    def _start_segmenter(self, runtime: _CameraRuntime) -> subprocess.Popen:
        segment_pattern = str(runtime.buffer_dir / "%Y%m%d_%H%M%S.mp4")
        cmd = [
            "ffmpeg",
            "-hide_banner",
            "-loglevel",
            "warning",
            "-rtsp_transport",
            "tcp",
            "-i",
            runtime.rtsp_url,
            "-map",
            "0:v:0",
            "-map",
            "0:a:0",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-tune",
            "zerolatency",
            "-force_key_frames",
            "expr:gte(t,n_forced*1)",
            "-sc_threshold",
            "0",
            "-c:a",
            "aac",
            "-b:a",
            "32k",
            "-f",
            "segment",
            "-segment_time",
            "1",
            "-reset_timestamps",
            "1",
            "-strftime",
            "1",
            "-segment_format",
            "mp4",
            segment_pattern,
        ]
        return subprocess.Popen(
            cmd,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
            creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0,
        )

    def _read_ffmpeg_stderr(self, runtime: _CameraRuntime) -> None:
        process = runtime.process
        if process is None or process.stderr is None:
            return
        while not runtime.stop_stderr_reader.is_set():
            line = process.stderr.readline()
            if not line:
                if process.poll() is not None:
                    break
                continue
            LOGGER.warning("[%s ffmpeg] %s", runtime.camera_id, line.strip())

    def _stop_process(self, process: Optional[subprocess.Popen]) -> None:
        if process is None:
            return
        if process.poll() is not None:
            return
        try:
            if os.name == "nt":
                process.send_signal(signal.CTRL_BREAK_EVENT)
            else:
                process.terminate()
            process.wait(timeout=5)
        except Exception:
            process.kill()
            process.wait(timeout=5)

    def _register_signal_handlers(self) -> None:
        if self._signal_handlers_registered:
            return

        def _handler(signum, _frame):
            LOGGER.info("[signal] received %s, stopping capture service", signum)
            self.stop()
            raise SystemExit(0)

        signal.signal(signal.SIGINT, _handler)
        signal.signal(signal.SIGTERM, _handler)
        self._signal_handlers_registered = True


def bootstrap_service() -> ClipCaptureService:
    config = load_config()
    service = ClipCaptureService(config)
    service.start()
    return service


if __name__ == "__main__":
    from ui import run_application

    run_application()
