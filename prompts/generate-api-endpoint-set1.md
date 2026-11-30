v# Task: Implement REST APIs for Accounting Migration Engine

Implement the REST API layer for the existing Accounting Migration Engine using FastAPI.


**Important:** Implement only APIs under `/api/v1/`. Do not create APIs outside this prefix.

## 1. First inspect the existing backend

Before implementation:

1. Inspect the existing backend folder structure.
2. Review SQLAlchemy models, Pydantic schemas, database configuration, and `main.py`.
3. Inspect the actual PostgreSQL initialization SQL and existing table definitions.
4. Understand the existing column names, data types, primary keys, and relationships.
5. Reuse existing models and schemas wherever possible.
6. Do not duplicate models or create unnecessary database tables.
7. Do not modify the existing database schema unless absolutely necessary. Explain any required changes before making them.

Do not assume column names or relationships without checking the existing implementation.

## 2. API endpoints to implement

Implement the following endpoints:

| Method | Endpoint | Description |
|---|---|---|
| GET | `/api/v1/users/me` | Return the first user record |
| GET | `/api/v1/import-history` | List import execution history |
| GET | `/api/v1/import-errors` | List import errors |
| GET | `/api/v1/invoices` | List invoices |
| GET | `/api/v1/partners` | List partners |
| GET | `/api/v1/fx-rates` | List foreign exchange rates |
| GET | `/api/v1/chart-of-accounts` | List chart of accounts |
| GET | `/api/v1/bank-transactions` | List bank transactions |

All endpoints must use appropriate Pydantic response schemas.

## 3. Pagination requirements

All collection/list endpoints must support pagination.

Use the following query parameters:

- `page`: Page number, default `1`, minimum `1`.
- `count`: Number of records per page, default `100`, minimum `1`, maximum `500`.
- `date_from`: From date in all resources [for invoice use invoice date and booking_date for bank_transactions]
- `date_until`: Till Data in all resources [for invoice use invoice date and booking_date for bank_transactions]

Example:

`GET /api/v1/invoices?page=1&count=100`

Use a consistent response structure for all list APIs:

```json
{
  "items": [],
  "pagination": {
    "page": 1,
    "count": 100,
    "total": 250,
    "total_pages": 3
  }
}
```

Requirements:

- `total` must represent the total number of matching records before pagination.
- `total_pages` must be calculated correctly.
- Return an empty `items` array when no records are found.
- Use SQL-level pagination (`OFFSET` and `LIMIT`), not in-memory pagination.
- Apply deterministic ordering, preferably by primary key or another stable column.
- Validate pagination parameters.
- Avoid loading all records into memory.

The `/users/me` endpoint is a single-resource endpoint and does not require pagination.

Create a reusable pagination schema and helper function to avoid duplicating pagination logic.

## 4. Users API

### GET `/api/v1/users/me`

For the initial implementation:
- Fetch the first available record from the users table.
- Return only:
    - email
    - name
- Do not return password hashes, session tokens, or other sensitive fields.
- Do not validate access tokens.
- Do not implement authentication yet.
- Return HTTP 404 if the user table contains no records.
Example response:
```
{
  "email": "admin@example.com",
  "name": "Administrator"
}
```
Use a deterministic ordering, such as the user's creation timestamp followed by ID, if those fields exist.

5. Login decorator placeholder

Create a reusable login decorator or equivalent authentication dependency.

Requirements:
- Implement a placeholder named login_required.
- For this initial phase, it must return True by default and allow requests to continue.
- Do not validate access tokens or session tokens.
- Do not implement actual login or authentication.
- Make the implementation easy to replace with real authentication later.
- Apply it consistently to the protected API routes.
- Do not expose authentication bypass logic through request parameters.

Include a TODO comment explaining that actual session/token validation will be implemented in a future phase.

Prefer a FastAPI dependency-based implementation if that provides cleaner integration with asynchronous or synchronous route handlers. If using a decorator, ensure that FastAPI dependency injection, response validation, and OpenAPI documentation continue to work correctly.

6. Database connection and session management

Implement database access using a reusable context manager (update existing function if available)
Requirements:
- Provide a context-managed database session.
- Ensure sessions are always closed.
- Roll back transactions when exceptions occur.
- Do not establish database connections during module import.
- Do not create a new engine for each API request.
- Do not duplicate database connection configuration.

Use the application's existing database connection implementation.
For FastAPI, prefer a reusable get_db() dependency implemented with yield, or a shared session context manager used by that dependency.

7. Error handling:
Implement consistent HTTP error handling:

- 200 OK: Successful response.
- 404 Not Found: Requested resource or user not found.
- 422 Unprocessable Entity: Invalid query parameters.
- 500 Internal Server Error: Unexpected server-side error.

Do not return raw SQLAlchemy exceptions or database credentials in API responses.

9. Unit and integration tests

Add tests using Pytest and FastAPI TestClient.

Use dependency overrides and a dummy database session or test database.

Do not require the production PostgreSQL instance to run basic unit tests.

Test the following:

- /api/v1/users/me returns the first user with only email and name.
- /api/v1/users/me returns 404 when no user exists.

- All list endpoints return the expected pagination structure.
- Default pagination is page 1 and count 100.
- Custom pagination parameters work.
- Invalid pagination values return HTTP 422.
- Empty database tables return empty item lists.
- Import errors can be filtered by import run ID.
- login_required allows requests by default.
- Database sessions are closed after request completion.
- Bank transactions API handles a missing model/table appropriately.

Finally, provide:

- List of implemented endpoints.
- Files created or modified.
- Example API requests and responses.
- Test execution results.
- Any missing database models or schema dependencies.
- Any remaining TODOs