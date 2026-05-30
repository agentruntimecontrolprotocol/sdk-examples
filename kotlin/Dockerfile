# syntax=docker/dockerfile:1.7
# =============================================================================
# kotlin — Smart Contract Security Auditor
# =============================================================================
FROM gradle:8.10-jdk21 AS build

ARG ARCP_SDK_VERSION=latest

WORKDIR /src

COPY build.gradle.kts settings.gradle.kts gradle.properties ./
COPY src/ ./src/
COPY samples/ ./samples/

RUN if [ "$ARCP_SDK_VERSION" = "latest" ]; then \
      GRADLE_ARCP_VERSION="+"; \
    else \
      GRADLE_ARCP_VERSION="$ARCP_SDK_VERSION"; \
    fi && \
    gradle --no-daemon -PrcpVersion="$GRADLE_ARCP_VERSION" -PuseSdk=true -q shadowJar

# -----------------------------------------------------------------------------
FROM eclipse-temurin:21-jre AS runtime

RUN apt-get update && apt-get install -y --no-install-recommends \
        tini ca-certificates netcat-openbsd \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY --from=build /src/build/libs/arcp-example-all.jar /app/arcp-example.jar
COPY --from=build /src/samples /work/contracts

ENV JAVA_OPTS=-Xmx512m

ENTRYPOINT ["/usr/bin/tini", "--", "sh", "-c", "exec java $JAVA_OPTS -jar /app/arcp-example.jar \"$@\"", "--"]
CMD []
