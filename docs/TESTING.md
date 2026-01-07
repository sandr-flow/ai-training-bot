# Unit Tests

Project component tests using pytest/pytest-asyncio.

## Repositories

- **test_authorized_users_repository.py** — authorized users repository tests
  - Database connection
  - User role retrieval
  - User creation/update
  - Database error handling

## Keyboards & Callbacks

- **test_callbacks.py** — callback data packing/unpacking tests
  - Packing with prefix and data
  - Unpacking and parsing
  - Edge case handling

## Middlewares

- **test_errors_middleware.py** — error handling middleware tests
  - Exception interception
  - Error logging
  - Sending friendly messages to users
  - Graceful fallback on database errors

## Services

- **test_validation_service.py** — input validation service tests
  - Text message validation (length, lines)
  - Voice message validation (size, duration)
  - Rate limiting
  - Custom validation rules

## AI Response Parsing

- **test_parse_ai_response.py** — AI model response parsing tests
  - JSON response parsing
  - Parse error handling
  - Fallback values for all three cases (fb_peer, fb_employee, career_dialog)

## Running Tests

```bash
# All tests
pytest

# Specific test
pytest tests/test_validation_service.py

# With verbose output
pytest -v

# With coverage
pytest --cov=app
```

## Requirements

- pytest >= 8.0
- pytest-asyncio >= 0.23
- See requirements.txt for all dependencies
