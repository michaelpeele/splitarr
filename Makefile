# Splitarr — developer entry points
#
# The host has no system ffmpeg/pytest, so the backend test suite runs inside
# the sandbox image. Frontend build uses the host's npm.
#
#   make check       # run backend tests + frontend build
#   make test        # backend tests only (in container)
#   make build       # frontend type-check + build only
#   make sandbox     # build + run the dev sandbox on :8010
#   make verify-sandbox # full sandbox checks on :8011/:8012, prod untouched
#   make up          # build + run the prod (Tailscale) stack
#   make logs        # tail sandbox logs

SHELL          := /bin/bash
REPO           := $(CURDIR)
SANDBOX_IMAGE  ?= splitarr-dev-splitarr-sandbox:latest

.PHONY: check test build sandbox verify-sandbox up logs clean

# Build the sandbox image (ffmpeg + backend runtime) so `test` has an env with
# the real media toolchain.
build-sandbox:
	docker compose -f docker-compose.dev.yml build

# Run the full backend suite (unit + API smoke) in an ephemeral container.
# Runs as the host user (and writes no caches) so nothing in the bind mount ends
# up root-owned — root-owned __pycache__/.pytest_cache break later non-root runs.
test: build-sandbox
	docker run --rm \
	  --user "$$(id -u):$$(id -g)" -e HOME=/tmp \
	  -v $(REPO)/backend:/app/backend -w /app/backend \
	  $(SANDBOX_IMAGE) \
	  sh -c "pip install -q --user pytest==8.3.4 httpx==0.28.1 && PYTHONDONTWRITEBYTECODE=1 python3 -m pytest tests -q -p no:cacheprovider"

# Type-check + build the frontend. Runs in a Node container so it works on a
# host that has no Node installed (this repo's host is node-less). Also runs as
# the host user so node_modules/dist never become root-owned.
build:
	docker run --rm \
	  --user "$$(id -u):$$(id -g)" -e HOME=/tmp \
	  -v $(REPO)/frontend:/work -w /work \
	  node:20-alpine sh -c "npm ci && npm run build"

check: test build
	@echo "check: backend tests + frontend build OK"

# Dev sandbox: read-only test media, writable .test-output, host :8010.
sandbox:
	docker compose -f docker-compose.dev.yml up -d --build

# Full sandbox verification on :8011/:8012. Never touches the prod stack.
verify-sandbox: build-sandbox
	bash scripts/verify-sandbox.sh

# Production stack (Tailscale sidecar + app) on host :8010.
up:
	docker compose up -d --build

logs:
	docker compose -f docker-compose.dev.yml logs -f

clean:
	rm -rf frontend/dist frontend/node_modules
