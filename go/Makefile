# =============================================================================
# go — LLM honeypot persona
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
up: $(ENV_FILE)  ## Bring up ollama + runtime + ssh-frontend + dashboard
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

.PHONY: ssh
ssh:  ## Print the demo SSH connection string for the running honeypot
	@PORT=$$(grep '^HONEYPOT_SSH_PORT=' $(ENV_FILE) 2>/dev/null | cut -d= -f2); \
	if [ -z "$$PORT" ]; then PORT=2222; fi; \
	echo "Connect to the honeypot with:"; \
	echo "    ssh -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null root@localhost -p $$PORT"; \
	echo "(any password is accepted; see dashboard for the session)"

.PHONY: test
test:  ## Run fast local smoke tests (no docker, no Ollama, no network)
	go test ./...

.PHONY: verify
verify:  ## docker build only — proves @latest install resolves cleanly
	docker build --build-arg ARCP_SDK_VERSION=$${ARCP_SDK_VERSION:-latest} --build-arg BINARY=runtime -t arcp-sdk-examples/go-verify:test .

.PHONY: clean
clean: down  ## Remove built images
	-docker rmi arcp-sdk-examples/go-honeypot-runtime:dev arcp-sdk-examples/go-honeypot-sshfrontend:dev arcp-sdk-examples/go-honeypot-client:dev arcp-sdk-examples/go-verify:test 2>/dev/null || true
