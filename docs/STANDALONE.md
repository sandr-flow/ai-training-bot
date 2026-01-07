# Standalone Scripts

Utilities for testing, analysis, and maintenance without the bot interface.

## Database

- **db_analyzer.py** — database analysis, statistics, JSON dump
- **db_to_sheets.py** — periodic statistics export to Google Sheets
- **reset_user_stats.py** — reset user statistics
- **cleanup_case_stats.py** — delete statistics by case_id

## Testing

- **test_dialogue_models.py** — test dialogue AI models
- **test_transcription.py** — test audio transcription
- **demo_validation.py** — validation system demo
- **standalone_validation_test.py** — standalone validation tests (no API)
- **interactive_validation_test.py** — interactive validation testing
- **test_validation.py** — validation tests with mocks
- **test_helper.py** — view/reset database data

## Usage

```bash
cd standalone
python script_name.py
```

## Requirements

Most scripts require:
- `DATABASE_URL` — PostgreSQL connection
- `OPENAI_API_KEY` or `GEMINI_API_KEY` — for model testing
- `GSPREAD_SERVICE_ACCOUNT_FILE`, `GSHEETS_*` — for Sheets export

All dependencies in `requirements.txt`
