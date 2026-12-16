1. Ensure `queue_job` and `fastapi` are included in `server_wide_modules` inside `odoo.conf` (`server_wide_modules = web,queue_job,fastapi`).
2. Install Python dependencies (`pydantic`, `requests`, `fastapi`, `a2wsgi`, `ujson`) and OCA dependencies (`base_rest`, `fastapi`, `extendable_fastapi`, `endpoint_route_handler`).
3. After installing `ansis_ai_rest`, verify the registered endpoint under Odoo FastAPI configuration and browse `/api/v1/docs` or `/api/v1/redoc` for live interactive API schemas.
