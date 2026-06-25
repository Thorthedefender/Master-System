# Client and Server Boundary

Status: v010-p6-s1 baseline

Classification: MY EYES ONLY

## Purpose

Master System must support client access while preserving owner control.

The early web UI and API placeholders are foundation only.

The target direction includes a Windows client and future Android client, but Master System must not become web-only.

## Server Boundary

The server side is responsible for future platform-level API behavior, control surfaces, status surfaces, governance data, and approved platform operations.

In v0.1 foundation, server behavior is not live.

The current API layer is placeholder contracts only.

## Client Boundary

Clients must not bypass Thor approval gates.

Clients must not create hidden write paths.

Clients must not perform production controls from placeholder routes.

Clients must not silently activate AI, monitoring, alerts, database writes, or deployment actions.

## API Contract Rule

A static API placeholder contract is not a runtime API endpoint.

A static response file is not a live server response.

A route contract is not an API listener.

## v010-p6-s1 Boundary

This slice adds architecture documentation only.

No runtime server is built in this slice.

No client app connection is built in this slice.

No API listener is built in this slice.

No write action is built in this slice.

No dangerous automation is built in this slice.

## v011-p1-s2 Architecture Update

The current foundation remains static and documentation-first.

Client and server boundaries are planned boundaries only.

No runtime server is built.

No API listener is built.

No client connection runtime is built.

No Windows client runtime connection is built.

No Android client runtime connection is built.

No browser production runtime connection is built.

Future client/server work requires later Thor-approved slices.
