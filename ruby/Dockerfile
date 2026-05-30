# syntax=docker/dockerfile:1.7
# =============================================================================
# ruby - authorized CTF post-exploitation orchestrator
# =============================================================================
# Base: ruby:3.3-alpine. `gem install arcp` resolves the newest published gem.
# The Metasploit server lives in its own container; this image hosts runtime and
# client code plus the lab challenge manifests.
# -----------------------------------------------------------------------------
FROM ruby:3.3-alpine AS base

ARG ARCP_SDK_VERSION=latest

ENV BUNDLE_PATH=/usr/local/bundle \
    BUNDLE_DISABLE_PLATFORM_WARNINGS=true \
    BUNDLE_JOBS=4

WORKDIR /app

RUN apk add --no-cache tini ca-certificates build-base

COPY Gemfile ./

# `latest` ⇒ no version constraint (gem picks newest); else pin.
RUN if [ "$ARCP_SDK_VERSION" = "latest" ]; then \
      gem install arcp --no-document; \
    else \
      gem install arcp -v "$ARCP_SDK_VERSION" --no-document; \
    fi \
 && gem install bundler --no-document \
 && bundle install || true

COPY src/ ./src/
COPY samples/ ./samples/

# Stub main so verify-only runs succeed before code is added.
RUN if ! ls src/*.rb >/dev/null 2>&1; then \
      printf 'puts "arcp ruby example stub"\n' > src/main.rb; \
    fi

ENTRYPOINT ["/sbin/tini", "--"]
CMD ["ruby", "src/main.rb"]
