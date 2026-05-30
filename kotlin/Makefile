# =============================================================================
# kotlin — Smart Contract Security Auditor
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
up: $(ENV_FILE)  ## Bring up ollama + analyzer-pool + runtime + client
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

.PHONY: audit
audit: $(ENV_FILE)  ## Audit a contract: make audit FILE=samples/Reentrant.sol
	@if [ -z "$(FILE)" ]; then echo "usage: make audit FILE=samples/Foo.sol"; exit 2; fi
	$(COMPOSE) --env-file $(ENV_FILE) run --rm arcp-client audit submit /work/contracts/$$(basename "$(FILE)")

.PHONY: test
test:  ## Run the in-process smoke tests (no docker required)
	./gradlew --no-daemon test

.PHONY: verify
verify:  ## docker build only — proves @latest install resolves cleanly
	docker build --build-arg ARCP_SDK_VERSION=$${ARCP_SDK_VERSION:-latest} -t arcp-sdk-examples/kotlin-verify:test .

.PHONY: clean
clean: down  ## Remove built images
	-docker rmi arcp-sdk-examples/kotlin-runtime:dev arcp-sdk-examples/kotlin-client:dev arcp-sdk-examples/kotlin-analyzer-pool:dev arcp-sdk-examples/kotlin-verify:test 2>/dev/null || true
