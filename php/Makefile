# =============================================================================
# php - phishing-kit teardown sandbox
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
up: $(ENV_FILE)  ## Bring up ollama + runtime + client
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

.PHONY: verify
verify:  ## docker build only — proves @latest install resolves cleanly
	docker build --build-arg ARCP_SDK_VERSION=$${ARCP_SDK_VERSION:-latest} -t arcp-sdk-examples/php-verify:test .

.PHONY: sample
sample:  ## Build the inert synthetic kit zip under work/kit/incoming
	@mkdir -p work/kit/incoming
	@cd samples && zip -qr ../work/kit/incoming/synthetic-coinbase-kit.zip synthetic-coinbase-kit
	@echo "Created work/kit/incoming/synthetic-coinbase-kit.zip"

.PHONY: submit
submit: $(ENV_FILE) sample  ## Submit the synthetic kit once the CLI exists
	$(COMPOSE) --env-file $(ENV_FILE) run --rm arcp-client php bin/console kit:submit "$${SAMPLE_KIT_PATH:-/work/kit/incoming/synthetic-coinbase-kit.zip}"

.PHONY: report
report: $(ENV_FILE)  ## Download a report once a job id exists (use JOB=...)
	$(COMPOSE) --env-file $(ENV_FILE) run --rm arcp-client php bin/console kit:report "$${JOB:?set JOB=<job_id>}"

.PHONY: clean
clean: down  ## Remove built images
	-docker rmi arcp-sdk-examples/php-runtime:dev arcp-sdk-examples/php-client:dev arcp-sdk-examples/php-verify:test 2>/dev/null || true
