# =============================================================================
# arcp sdk-examples — top-level orchestration
# =============================================================================
# Per-language targets are defined below. Pattern targets fan out so you can
# also run `make up-python`, `make logs-rust`, etc.
# -----------------------------------------------------------------------------

LANGS := csharp fsharp go java kotlin php python ruby rust swift typescript

.DEFAULT_GOAL := help

.PHONY: help
help:  ## Show this help
	@echo "arcp sdk-examples — top-level commands"
	@echo
	@awk 'BEGIN {FS = ":.*?## "} /^[a-zA-Z_%-]+:.*?## / {printf "  \033[36m%-22s\033[0m %s\n", $$1, $$2}' $(MAKEFILE_LIST)
	@echo
	@echo "Per-language commands (substitute any of: $(LANGS)):"
	@echo "  make up-<lang>           # docker compose up for one language"
	@echo "  make down-<lang>         # docker compose down"
	@echo "  make logs-<lang>         # tail container logs"
	@echo "  make verify-<lang>       # docker build only — proves @latest install"
	@echo "  make shell-<lang>        # exec into the client container"

.PHONY: verify
verify:  ## docker build every language (proves @latest installs cleanly)
	@for lang in $(LANGS); do \
		echo "==> verify $$lang"; \
		$(MAKE) verify-$$lang || exit 1; \
	done
	@echo
	@echo "All languages verified."

.PHONY: clean
clean:  ## Remove all built images, containers, and volumes
	@for lang in $(LANGS); do \
		echo "==> clean $$lang"; \
		$(MAKE) -C $$lang clean 2>/dev/null || true; \
	done
	@docker volume ls -q --filter "name=sdk-examples" | xargs -r docker volume rm || true

.PHONY: ls
ls:  ## List languages
	@printf '%s\n' $(LANGS)

# --- pattern targets ---------------------------------------------------------

up-%:
	@$(MAKE) -C $* up

down-%:
	@$(MAKE) -C $* down

logs-%:
	@$(MAKE) -C $* logs

verify-%:
	@$(MAKE) -C $* verify

shell-%:
	@$(MAKE) -C $* shell

build-%:
	@$(MAKE) -C $* build
