# Architecture

## FastAPI Service Responsibilities

The Paper Cutting Optimization Service is a standalone FastAPI microservice responsible for receiving validated optimization requests and, in future iterations, computing cutting plans.

Current responsibilities:
- Expose operational endpoints (`/api/v1/health`, `/api/v1/system/info`).
- Validate and normalize request configuration through Pydantic v2 schemas and settings.
- Provide consistent request/response envelopes and centralized error handling.
- Apply cross-cutting concerns: request IDs, timing, logging, CORS, request size limits, and basic security headers.

Future responsibilities (not implemented yet):
- Accept cutting optimization payloads from the Node.js backend.
- Perform roll/sheet/inventory/waste calculations.
- Integrate Google OR-Tools for pattern generation and optimization.
- Return deterministic, explainable cutting plans and remnant suggestions.

The service does **not** own primary data persistence, user management, or authentication.

## Node.js to Python Communication

- **Ownership boundary:** The Node.js backend owns database operations, domain workflows, and user authentication/authorization.
- **Integration model:** Node.js will call this Python service over HTTP with validated JSON payloads.
- **Stateless processing:** Python receives complete inputs needed for optimization and returns results; it does not query PostgreSQL directly.
- **Security model:** Authentication is enforced in Node.js. Python focuses on request validation, safe processing, and consistent responses. Service-to-service trust (network controls, tokens, or gateway rules) can be added later without changing the core structure.

## Request/Response Architecture

### Request flow
1. Incoming HTTP request enters FastAPI.
2. `RequestContextMiddleware` assigns/propagates `X-Request-ID`, enforces request size limits (by `Content-Length`), measures processing time, and applies security headers.
3. CORS middleware validates allowed origins/methods/headers.
4. The request is routed under the configured API prefix (`/api/v1`).
5. Endpoint handlers use Pydantic schemas for input/output validation and serialization.

### Response conventions
- Successful domain responses return typed schema payloads (health/system endpoints currently return direct schema objects as specified).
- All errors return a standardized envelope:
  ```json
  {
    "success": false,
    "error": {
      "code": "STRING_CODE",
      "message": "Human-readable message",
      "details": []
    },
    "request_id": "uuid"
  }
  ```
- `X-Request-ID` is included on all responses (and `X-Process-Time-Ms` for observability).

### Validation approach
- Pydantic v2 schemas and settings validate types, ranges, enums, and formats at startup and request boundaries.
- Reusable strict base schemas can forbid unexpected fields where appropriate.
- Validation failures are normalized into field-specific `error.details` entries with HTTP 422.

## Roll Management Contract

The Node.js service remains the system of record for roll CRUD and inventory. FastAPI must not query PostgreSQL or duplicate roll mutation APIs.

Confirmed field meaning:
- `rollSize` is the source dimension in `sizeUnit` (`CM`, `INCH`, or `MM`).
- `heightMm` is the server-calculated millimeter conversion of `rollSize`: CM × 10, INCH × 25.4, MM × 1.
- `totalWeight` is original roll weight. `availableWeight` is initialized to `totalWeight` and must only be changed through future inventory/consumption workflows.
- A roll with `status="inactive"` must not be selected for a new cutting job.
- Roll deletion is soft deletion: the record remains historical and is excluded from normal CRUD listings.

Future optimization payload should include only confirmed business dimensions and values:

```json
{
  "rollId": "uuid",
  "quality": "SBS",
  "gsm": 250,
  "availableWidthMm": 1000,
  "availableWeight": 500.50,
  "requiredCuts": [{ "widthMm": 300, "lengthMm": 500, "quantity": 4 }],
  "bladeThicknessMm": 2,
  "edgeTrimMm": 0
}
```

For Roll Management, theoretical roll length is estimated as:

`lengthMeters = (totalWeightKg × 1000) / (gsm × widthMeters)`

`calculatedLengthMm = lengthMeters × 1000`

Width is converted from the selected CM, INCH, or MM unit into meters. Display length is converted back to the selected unit for Node.js clients, while PostgreSQL and future optimization integrations use millimeters. This estimate is theoretical until gross/net weight and GSM measurement assumptions are confirmed.

The cutting model is confirmed as 2D for planning purposes; required width and length, roll/available dimensions, quality/GSM compatibility, status, wastage, and reusable leftovers must be validated before optimization. This contract is not implemented as an endpoint yet.

## Future Optimization Engine Integration

The codebase is structured to add optimization capabilities without restructuring:

- **`app/api/v1/endpoints/`**: add new endpoint modules (e.g., optimization requests) and register them in `app/api/v1/router.py`.
- **`app/schemas/`**: define request/response/domain schemas (rolls, sheets, inventory, constraints) with strict validation.
- **`app/services/`**: implement stateless optimization services (pattern generation, waste minimization, remnant selection). Services should accept typed inputs and return typed results.
- **`app/utils/`**: host pure helpers (unit conversions, normalization) as needed by services.
- **`app/core/`**: extend configuration, logging, and exception types for optimization-specific concerns.

Planned integration notes:
- Google OR-Tools will be introduced as a dependency only when optimization logic is implemented.
- Optimization endpoints should remain idempotent and side-effect free from the database perspective.
- Long-running computations must respect configured timeouts and return structured errors.

## Error Handling Conventions

Centralized handlers in `app/main.py` normalize all failures:

- **`AppError` and subclasses**: controlled application errors mapped to explicit HTTP status and `error.code`.
- **`HTTPException` / Starlette HTTP exceptions**: mapped to standardized envelope (e.g., 404 → `NOT_FOUND`).
- **`RequestValidationError`**: HTTP 422 with `code=VALIDATION_ERROR` and per-field `details`.
- **Unhandled exceptions**: HTTP 500 with `code=INTERNAL_SERVER_ERROR` and a generic message; internal details and tracebacks are never exposed in responses.
