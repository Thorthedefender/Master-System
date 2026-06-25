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

## v011-p1-s2 Architecture Update

AI risk and rollback remain planned architecture only.

No AI rollback engine is built.

No automatic restore is built.

No self-healing is built.

No dangerous automation is built.

No production/local model change can be made silently.

Future AI risk/rollback work requires later Thor-approved slices.

## v011-p1-s3 AI Documentation Update

AI risk and rollback remain planned architecture only.

AI changes must be reviewable before approval.

AI changes must be reversible before live use.

AI must not silently change production or local models.

No AI rollback engine is built in this slice.

No automatic restore is built in this slice.

No self-healing is built in this slice.

No dangerous automation is built in this slice.
