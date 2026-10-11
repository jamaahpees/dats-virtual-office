# =============================================================================
# Makefile — store.hanzserver.online
# Windows: use `mingw32-make` or run the equivalent commands in scripts/*.ps1
# =============================================================================

BINARY      := store
BINARY_LINUX := store-linux
MAIN        := ./cmd/server
PORT        := 7575

GO          := go
GOFLAGS     := -trimpath
LDFLAGS     := -s -w

# Tailwind standalone CLI (no Node.js required) — download once:
#   https://github.com/tailwindlabs/tailwindcss/releases/latest
# Put the binary on PATH as `tailwindcss`, or set TAILWIND below.
TAILWIND    ?= tailwindcss

.PHONY: all build run test fmt vet tidy tailwind db-seed clean deploy-linux help

all: tailwind build

## build: compile the current-platform binary
build:
	$(GO) build $(GOFLAGS) -ldflags "$(LDFLAGS)" -o $(BINARY) $(MAIN)

## build-linux: cross-compile for the Tencent VPS (Ubuntu amd64)
build-linux:
	CGO_ENABLED=0 GOOS=linux GOARCH=amd64 $(GO) build $(GOFLAGS) -ldflags "$(LDFLAGS)" -o $(BINARY_LINUX) $(MAIN)

## tailwind: build the production CSS bundle
tailwind:
	$(TAILWIND) -c tailwind.config.js -i web/assets/css/input.css -o web/assets/css/dist.css --minify

## run: start the dev server with hot template reload
run:
	$(GO) run $(MAIN)

## test: run the whole test suite
test:
	$(GO) test ./... -race -cover

## db-seed: create schema + seed demo data (destructive: wipes existing rows)
db-seed:
	$(GO) run $(MAIN) -migrate-only
	@echo "Then run: go run ./cmd/server -seed-only"

## fmt / vet / tidy: housekeeping
fmt:
	$(GO) fmt ./...

vet:
	$(GO) vet ./...

tidy:
	$(GO) mod tidy

## clean: remove build artifacts
clean:
	rm -f $(BINARY) $(BINARY_LINUX) web/assets/css/dist.css

## deploy-linux: build for Linux and upload to the Tencent VPS
deploy-linux: build-linux
	powershell -ExecutionPolicy Bypass -File scripts/deploy.ps1

help:
	@grep -E '^## ' $(MAKEFILE_LIST) | sed 's/^## //; s/:/  =>  /'
