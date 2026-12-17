# e2e: end-to-end tests

Playwright tests that exercise the whole system (web + api + db + redis via
Docker Compose). Configured in Phase 1 with a single smoke test. Tests never
call live third-party sources.
