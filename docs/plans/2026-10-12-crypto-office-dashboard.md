# Crypto Office Dashboard Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use godmode:task-runner to implement this plan task-by-task.

**Goal:** Give the Trader a Simple and Full Crypto dashboard inside the authenticated Virtual Office.

**Architecture:** Simple reads Trader tasks and CEO plans from OfficeCore and a sanitized paper-only PnL summary from the local bot. Full loads the existing Crypto UI through a fixed same-origin Office proxy, so browser clients do not connect to port 12803 or use a separate hostname. Public Office traffic is accepted only for the configured DATS hostname through the local Cloudflare Tunnel; Commander authentication, TOTP, and CSRF remain enforced.

**Tech Stack:** Buildless HTML/CSS/JavaScript, Node.js HTTP server, Python aiohttp paper bot, node:test/jsdom.

---

## Tasks

1. Add failing tests for Simple/Full controls, OfficeCore task/plan display, sanitized paper summaries, same-origin proxy rewriting, unsupported methods, and exact Cloudflare-host/local-peer admission.
2. Add a fixed-loopback Crypto relay. Expose only an allowlisted state summary, proxy the existing full UI under `/crypto/`, rewrite its API calls to that prefix, cap response/request sizes, and keep proxy responses same-origin frameable.
3. Add Simple/Full UI. Simple shows Trader ToDo, the current delegated plan, paper PnL in SOL, and an honest unavailable state. Full embeds `/crypto/`. Add a Crypto tab under Pekerjaan and retain the Trader desk shortcut.
4. Configure the Office listener for loopback when used with the local Tunnel; allow the exact configured HTTPS Office hostname only from the loopback Tunnel peer. Preserve Commander session, TOTP, and CSRF checks.
5. Update Crypto manifest/deployment docs and register focused tests. Run the focused tests, full `npm test`, and local HTTP smoke tests; do not deploy or edit Cloudflare routing.
