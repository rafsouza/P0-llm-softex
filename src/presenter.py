import csv
import json
import logging
from datetime import datetime
from pathlib import Path
from fastapi.responses import FileResponse, JSONResponse

logger = logging.getLogger(__name__)

GOOGLE_CALENDAR_CSV_FIELDS = [
    "Subject",
    "Start Date",
    "Start Time",
    "End Date",
    "End Time",
    "All Day Event",
    "Description",
    "Location",
]


def _iso_to_google_date(iso_date: str) -> str:
    """Converte YYYY-MM-DD para MM/DD/YYYY (formato oficial do importador CSV do Google Agenda)."""
    if not iso_date:
        return ""
    try:
        return datetime.strptime(iso_date, "%Y-%m-%d").strftime("%m/%d/%Y")
    except ValueError:
        return iso_date


def _to_google_calendar_row(event: dict) -> dict:
    """Mapeia um evento padronizado para o esquema oficial de importação CSV do Google Agenda."""
    prioridade = event.get("prioridade", "média").capitalize()
    descricao = event.get("descricao", "").strip()
    description_with_priority = (
        f"[Prioridade: {prioridade}] {descricao}".strip()
        if descricao
        else f"[Prioridade: {prioridade}]"
    )

    return {
        "Subject": event.get("titulo", ""),
        "Start Date": _iso_to_google_date(event.get("data_inicio", "")),
        "Start Time": "" if event.get("dia_inteiro") else event.get("hora_inicio", ""),
        "End Date": _iso_to_google_date(event.get("data_fim", "")),
        "End Time": "" if event.get("dia_inteiro") else event.get("hora_fim", ""),
        "All Day Event": "True" if event.get("dia_inteiro") else "False",
        "Description": description_with_priority,
        "Location": event.get("local", ""),
    }
class ResultPresenter:
    ALLOWED_EXTENSIONS = {".csv", ".json"}

    def __init__(self, output_dir: str):
        self.output_dir = Path(output_dir)

    def ensure_output_dir(self) -> None:
        self.output_dir.mkdir(parents=True, exist_ok=True)

    def save_event(self, event_data: dict, output_format: str) -> Path:
        """CSV ou JSON com timestamp para evitar sobrescrita."""
        self.ensure_output_dir()
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")[:-3]
        filepath = self.output_dir / f"evento_{timestamp}.{output_format}"

        if output_format == "csv":
            rows = [_to_google_calendar_row(event) for event in event_data]
            with open(filepath, mode="w", encoding="utf-8", newline="") as csv_file:
                writer = csv.DictWriter(
                    csv_file,
                    fieldnames=GOOGLE_CALENDAR_CSV_FIELDS,
                    extrasaction="ignore",
                )
                writer.writeheader()
                writer.writerows(rows)
        else:
            with open(filepath, mode="w", encoding="utf-8") as json_file:
                json.dump(event_data, json_file, ensure_ascii=False, indent=4)

        logger.info(
            "Arquivo de evento salvo | arquivo=%s | formato=%s | eventos=%d",
            filepath.name,
            output_format,
            len(event_data),
        )
        return filepath

    def build_data_response(self, event_data: dict, filepath: Path) -> JSONResponse:
        """Retorno dos dados extraídos."""
        return JSONResponse(
            content=event_data,
            headers={
                "X-File-Saved": filepath.name,
                "X-Events-Count": str(len(event_data)),
                "Access-Control-Expose-Headers": "X-File-Saved, X-Events-Count",
            },
        )

    def build_download_response(self, filepath: Path, output_format: str) -> FileResponse:
        """Download do arquivo gerado."""
        media_type = (
            "text/csv; charset=utf-8"
            if output_format == "csv"
            else "application/json; charset=utf-8"
        )
        return FileResponse(
            path=filepath,
            filename=filepath.name,
            media_type=media_type,
            headers={
                "X-File-Saved": filepath.name,
                "Access-Control-Expose-Headers": "Content-Disposition, X-File-Saved",
            },
        )

    def list_files(self) -> dict:
        """Listagem de todos os arquivos CSV e JSON na pasta de saída."""
        base_dir = self.output_dir.resolve()
        if not base_dir.exists():
            return {"output_dir": str(self.output_dir), "total": 0, "files": []}

        files = sorted(
            [
                f.name
                for f in base_dir.iterdir()
                if f.is_file() and f.suffix.lower() in self.ALLOWED_EXTENSIONS
            ],
            reverse=True,
        )
        return {
            "output_dir": str(self.output_dir),
            "total": len(files),
            "files": files,
        }

    def resolve_safe_file(self, filename: str) -> Path | None:
        """Validação do nome do arquivo."""
        base_dir = self.output_dir.resolve()
        target_file = (base_dir / filename).resolve()

        if (
            target_file.parent != base_dir
            or target_file.suffix.lower() not in self.ALLOWED_EXTENSIONS
        ):
            logger.warning("Tentativa de acesso a nome de arquivo inválido bloqueada.")
            return None

        return target_file
   