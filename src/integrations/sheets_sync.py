"""Google Sheets synchronization adapter for CPIS application tracking.

Upserts tracked job applications into a configured Google Sheet when
credentials and spreadsheet ID are present, and degrades gracefully otherwise.
"""

from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any, Dict, List, Optional

from src.core.config.config import get_settings
from src.core.logger.logger import setup_logger
from src.models.schemas.schemas import JobApplicationRecord

logger = setup_logger("sheets_sync")

HEADERS = [
    "ID",
    "Updated At",
    "Applied At",
    "Company",
    "Role",
    "Status",
    "Fit %",
    "Salary Estimate",
    "Difficulty",
    "Job URL",
    "Notes",
]


class BaseTrackerSync(ABC):
    """Abstract interface for syncing application records to external trackers."""

    @abstractmethod
    def sync_application(self, record: JobApplicationRecord) -> Dict[str, Any]:
        """Sync or upsert a JobApplicationRecord to the external tracker."""


class NoOpTrackerSync(BaseTrackerSync):
    """Fallback sync adapter when Google Sheets is not configured."""

    def __init__(self, reason: str = "Google Sheets sync is not configured.") -> None:
        self.reason = reason

    def sync_application(self, record: JobApplicationRecord) -> Dict[str, Any]:
        return {"synced": False, "reason": self.reason}


class GoogleSheetsTrackerSync(BaseTrackerSync):
    """Upserts JobApplicationRecord rows into a Google Sheets tab via Service Account."""

    SCOPES = ["https://www.googleapis.com/auth/spreadsheets"]

    def __init__(self, settings=None, service=None) -> None:
        self.settings = settings or get_settings()
        self._service = service

    def _is_configured(self) -> bool:
        creds_path = self.settings.GOOGLE_APPLICATION_CREDENTIALS
        sheet_id = self.settings.GOOGLE_SHEETS_SPREADSHEET_ID
        return bool(sheet_id and creds_path and Path(creds_path).is_file())

    def _get_service(self):
        if self._service is not None:
            return self._service

        from google.oauth2 import service_account
        from googleapiclient.discovery import build

        creds = service_account.Credentials.from_service_account_file(
            self.settings.GOOGLE_APPLICATION_CREDENTIALS,
            scopes=self.SCOPES,
        )
        self._service = build("sheets", "v4", credentials=creds, cache_discovery=False)
        return self._service

    def _record_to_row(self, record: JobApplicationRecord) -> List[Any]:
        fit_pct = (
            f"{round(record.fit_analysis.fit_score * 100)}%"
            if record.fit_analysis
            else "—"
        )
        salary = record.research_brief.salary_estimate if record.research_brief else "—"
        difficulty = record.research_brief.interview_difficulty if record.research_brief else "—"
        return [
            record.id,
            record.updated_at,
            record.applied_at or "",
            record.company,
            record.role_title,
            record.status.upper(),
            fit_pct,
            salary,
            difficulty,
            record.job_url or "",
            record.notes,
        ]

    def sync_application(self, record: JobApplicationRecord) -> Dict[str, Any]:
        if not self._service and not self._is_configured():
            return {
                "synced": False,
                "reason": "Google Sheets credentials or spreadsheet ID not configured.",
            }

        try:
            service = self._get_service()
            sheet_id = self.settings.GOOGLE_SHEETS_SPREADSHEET_ID
            tab = self.settings.GOOGLE_SHEETS_TAB_NAME
            sheets_api = service.spreadsheets().values()

            existing = sheets_api.get(
                spreadsheetId=sheet_id,
                range=f"{tab}!A:A",
            ).execute()
            col_a_values = existing.get("values", [])

            if not col_a_values:
                sheets_api.update(
                    spreadsheetId=sheet_id,
                    range=f"{tab}!A1:K1",
                    valueInputOption="USER_ENTERED",
                    body={"values": [HEADERS]},
                ).execute()
                col_a_values = [[HEADERS[0]]]

            row_values = self._record_to_row(record)
            target_row_index: Optional[int] = None
            for idx, cell in enumerate(col_a_values, start=1):
                if cell and cell[0] == record.id:
                    target_row_index = idx
                    break

            if target_row_index is not None:
                sheets_api.update(
                    spreadsheetId=sheet_id,
                    range=f"{tab}!A{target_row_index}:K{target_row_index}",
                    valueInputOption="USER_ENTERED",
                    body={"values": [row_values]},
                ).execute()
                action = "updated"
            else:
                sheets_api.append(
                    spreadsheetId=sheet_id,
                    range=f"{tab}!A:K",
                    valueInputOption="USER_ENTERED",
                    insertDataOption="INSERT_ROWS",
                    body={"values": [row_values]},
                ).execute()
                action = "appended"

            logger.info(f"Synced application '{record.id}' to Google Sheets ({action}).")
            return {"synced": True, "action": action, "reason": f"Row {action} in Google Sheets."}

        except Exception as e:
            logger.warning(f"Google Sheets sync failed for '{record.id}': {e}")
            return {"synced": False, "reason": str(e)}


def get_tracker_sync(settings=None) -> BaseTrackerSync:
    """Return configured GoogleSheetsTrackerSync or NoOpTrackerSync fallback."""
    cfg = settings or get_settings()
    if cfg.GOOGLE_SHEETS_SPREADSHEET_ID and cfg.GOOGLE_APPLICATION_CREDENTIALS:
        return GoogleSheetsTrackerSync(settings=cfg)
    return NoOpTrackerSync()
