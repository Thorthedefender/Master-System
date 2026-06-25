# AI Risk and Rollback Planned Architecture

Status: v010-p6-s2 baseline

Classification: MY EYES ONLY

Audience: Thor owner/developer only

## Purpose

AI-assisted work must be risk-aware and rollback-aware before it is allowed near live systems.

This document records the planned AI risk and rollback boundary.

## Planned Risk Areas

- unintended code changes
- silent production changes
- unsafe automation
- unclear evidence
- weak rollback plan
- model hallucination
- stale context
- private data exposure
- owner approval bypass
- over-trusting AI conclusions

## Planned Rollback Requirements

Every future AI-assisted change must have a rollback path before it can move toward live behavior.

Every future AI-assisted change must preserve evidence.

Every future AI-assisted change must separate proposal, test, approval, and execution.

Every future AI-assisted change must remain owner-gated.

## Not Built In This Slice

No risk engine is built in this slice.

No rollback engine is built in this slice.

No automatic risk scoring is built in this slice.

No automatic rollback is built in this slice.

No AI execution is built in this slice.

No code changes are built in this slice.

No live system changes are built in this slice.

No dangerous automation is built in this slice.
