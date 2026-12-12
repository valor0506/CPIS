"""Unit tests for GoogleSheetsTrackerSync and NoOp fallback."""

from unittest.mock import MagicMock

from src.core.config.config import Settings
from src.integrations.sheets_sync import GoogleSheetsTrackerSync, NoOpTrackerSync, get_tracker_sync
from src.models.schemas.schemas import CompanyResearchBrief, JobApplicationRecord, RoleFitAnalysis


def _sample_record() -> JobApplicationRecord:
    return JobApplicationRecord(
        id="app123",
        resume_sha256="sha_123",
        company="Google",
        role_title="SDE II",
        job_url="https://careers.google.com/123",
        job_description="Distributed backend systems.",
        status="applied",
        fit_analysis=RoleFitAnalysis(
            fit_score=0.88,
            matching_skills=["Python"],
            missing_skills=["Go"],
            tailoring_tips=[],
            summary="Great fit.",
        ),
        research_brief=CompanyResearchBrief(
            company="Google",
            role_title="SDE II",
            salary_estimate="$190k - $250k",
            interview_difficulty="Hard",
        ),
        notes="Referred by alumni",
        applied_at="2026-12-12T10:00:00Z",
        created_at="2026-12-12T09:00:00Z",
        updated_at="2026-12-12T10:00:00Z",
    )


def test_noop_tracker_sync_when_unconfigured():
    settings = Settings(GOOGLE_SHEETS_SPREADSHEET_ID=None, GOOGLE_APPLICATION_CREDENTIALS=None)
    sync = get_tracker_sync(settings=settings)
    assert isinstance(sync, NoOpTrackerSync)
    res = sync.sync_application(_sample_record())
    assert res["synced"] is False


def test_google_sheets_sync_appends_and_updates():
    settings = Settings(GOOGLE_SHEETS_SPREADSHEET_ID="sheet_abc", GOOGLE_SHEETS_TAB_NAME="Applications")
    mock_service = MagicMock()
    values_api = mock_service.spreadsheets.return_value.values.return_value

    # First call: empty sheet -> writes header + appends row
    values_api.get.return_value.execute.return_value = {"values": []}
    sync = GoogleSheetsTrackerSync(settings=settings, service=mock_service)

    res1 = sync.sync_application(_sample_record())
    assert res1["synced"] is True
    assert res1["action"] == "appended"
    values_api.update.assert_called_once()
    values_api.append.assert_called_once()

    # Second call: ID already at row 2 -> updates row 2 instead of appending
    values_api.update.reset_mock()
    values_api.append.reset_mock()
    values_api.get.return_value.execute.return_value = {"values": [["ID"], ["app123"]]}

    res2 = sync.sync_application(_sample_record())
    assert res2["synced"] is True
    assert res2["action"] == "updated"
    values_api.update.assert_called_once()
    values_api.append.assert_not_called()
