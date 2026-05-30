# =============================================================================
# python — Astronomical Transient Triage
# =============================================================================
SHELL := /bin/sh
COMPOSE ?= docker compose
ENV_FILE ?= .env

.DEFAULT_GOAL := help

.PHONY: help
help:  ## Show this help
	@awk 'BEGIN {FS = ":.*?## "} /^[a-zA-Z_%-]+:.*?## / {printf "  \033[36m%-14s\033[0m %s\n", $$1, $$2}' $(MAKEFILE_LIST)

$(ENV_FILE):
	@cp .env.example $(ENV_FILE)
	@echo "Created $(ENV_FILE) from .env.example — edit as desired."

.PHONY: build
build: $(ENV_FILE)  ## Build images (proves @latest install)
	$(COMPOSE) --env-file $(ENV_FILE) build

.PHONY: up
up: $(ENV_FILE)  ## Bring up ollama + runtime + alert-source + client
	$(COMPOSE) --env-file $(ENV_FILE) up --build --abort-on-container-exit --remove-orphans

.PHONY: up-detached
up-detached: $(ENV_FILE)  ## Bring up in the background
	$(COMPOSE) --env-file $(ENV_FILE) up -d --build

.PHONY: down
down:  ## Stop and remove containers
	$(COMPOSE) --env-file $(ENV_FILE) down --remove-orphans

.PHONY: logs
logs:  ## Tail logs from all services
	$(COMPOSE) --env-file $(ENV_FILE) logs -f --tail=200

.PHONY: replay
replay: $(ENV_FILE)  ## Re-run just the alert-source against an already-running runtime
	$(COMPOSE) --env-file $(ENV_FILE) run --rm alert-source

.PHONY: watch
watch: $(ENV_FILE)  ## Tail night_reports as new artifacts land
	@mkdir -p night_reports
	@echo "Watching ./night_reports/ — Ctrl-C to stop"
	@if command -v fswatch >/dev/null 2>&1; then \
	  fswatch -r night_reports; \
	else \
	  while true; do clear; ls -lR night_reports || true; sleep 2; done; \
	fi

.PHONY: shell
shell:  ## Shell into the client container
	$(COMPOSE) --env-file $(ENV_FILE) run --rm --entrypoint /bin/sh arcp-client

.PHONY: test
test:  ## Run the offline pytest smoke suite
	pytest tests/ -q

.PHONY: verify
verify:  ## docker build only — proves @latest install resolves cleanly
	docker build --build-arg ARCP_SDK_VERSION=$${ARCP_SDK_VERSION:-latest} -t arcp-sdk-examples/python-verify:test .

.PHONY: clean
clean: down  ## Remove built images
	-docker rmi \
	  arcp-sdk-examples/python-runtime:dev \
	  arcp-sdk-examples/python-alert-source:dev \
	  arcp-sdk-examples/python-client:dev \
	  arcp-sdk-examples/python-verify:test 2>/dev/null || true
