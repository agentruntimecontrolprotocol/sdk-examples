# =============================================================================
# rust — Coverage-Guided Semantic Fuzzer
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
up: $(ENV_FILE)  ## Bring up ollama + runtime + runner + client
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

.PHONY: shell
shell:  ## Shell into the client container
	$(COMPOSE) --env-file $(ENV_FILE) run --rm --entrypoint /bin/sh arcp-client

.PHONY: test
test:  ## Run the fast workspace tests (no docker, no network)
	cargo test --workspace --no-fail-fast

.PHONY: submit
submit: $(ENV_FILE)  ## Submit a one-shot fuzz job against the running runtime
	$(COMPOSE) --env-file $(ENV_FILE) exec -e ONE_SHOT=1 arcp-runtime /usr/local/bin/app

.PHONY: report
report:  ## Print the latest report from the runtime container
	$(COMPOSE) --env-file $(ENV_FILE) exec arcp-runtime sh -c \
	  'ls -la /work/crashes 2>/dev/null; echo "---"; ls -la /work/corpus 2>/dev/null'

.PHONY: verify
verify:  ## docker build only — proves @latest install resolves cleanly
	docker build --build-arg ARCP_SDK_VERSION=$${ARCP_SDK_VERSION:-latest} \
	             --build-arg BIN=fuzz-runtime \
	             -t arcp-sdk-examples/rust-verify:test .

.PHONY: clean
clean: down  ## Remove built images
	-docker rmi arcp-sdk-examples/rust-runtime:dev \
	            arcp-sdk-examples/rust-runner:dev \
	            arcp-sdk-examples/rust-client:dev \
	            arcp-sdk-examples/rust-verify:test 2>/dev/null || true
