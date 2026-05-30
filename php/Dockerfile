# syntax=docker/dockerfile:1.7
# =============================================================================
# php - phishing-kit teardown sandbox
# =============================================================================
# Base: php:8.4-cli-alpine. Composer installs `arcp/sdk` at the requested
# version. `latest` => unpinned (picks newest matching composer.json).
# The sandbox and runtime share this image; ROLE decides what starts.
# -----------------------------------------------------------------------------
FROM composer:2 AS composer
FROM php:8.4-cli-alpine AS base

ARG ARCP_SDK_VERSION=latest

WORKDIR /app

RUN apk add --no-cache tini ca-certificates git oniguruma sqlite-libs \
 && apk add --no-cache --virtual .build-deps $PHPIZE_DEPS oniguruma-dev sqlite-dev linux-headers \
 && docker-php-ext-install mbstring pdo_sqlite sockets \
 && pecl install ev || true \
 && docker-php-ext-enable ev || true \
 && apk del .build-deps

COPY --from=composer /usr/bin/composer /usr/bin/composer

COPY composer.json ./
COPY src/ ./src/
COPY samples/ ./samples/

# Pin or float the arcp/sdk dependency.
RUN if [ "$ARCP_SDK_VERSION" = "latest" ]; then \
      composer require arcp/sdk --no-interaction --prefer-stable --no-progress; \
    else \
      composer require "arcp/sdk:${ARCP_SDK_VERSION}" --no-interaction --no-progress; \
    fi \
 && composer install --no-interaction --no-progress --optimize-autoloader

# Stub main so verify-only builds succeed before code is added.
RUN if ! ls src/*.php >/dev/null 2>&1; then \
      printf '<?php\nrequire __DIR__."/../vendor/autoload.php";\necho "arcp php example stub\\n";\n' \
        > src/main.php; \
    fi

ENTRYPOINT ["/sbin/tini", "--"]
CMD ["php", "src/main.php"]
