# Changelog

## 2026-12-16

- docs: first-screen if/then block, control map with OSCAL file, plainer README prose

## Unreleased
- docs: plain wording in README (2026-12-14)

## 2026-12-13
- build: Makefile install hint points at the hash-locked requirements file

- ci: hash-locked test dependencies (--require-hashes) and SHA-pinned actions
- feat: add make targets and spec

| Date | Change |
|---|---|
| 2026-11-26 | feat: calibration gate with kappa, weighted kappa, seeded bootstrap interval and two bias probes, six seeded graders, mutation check |
| 2026-11-26 | fix: probe tolerance compared as exact fractions, huge ints and non-finite tolerance refused with ValueError, undefined bootstrap resample scores -1.0, 24 mutants scored on every check, every test file run in verify and CI, README wording for the 92 percent setting and quadratic weights |
| 2026-12-03 | ci: test matrix 3.10 and 3.12; the hosted runner image no longer ships 3.9 |
| 2026-12-09 | docs: run line in README top lines |
- docs: selftest make target runs mutants.py, named in the README Quickstart (2026-12-15)
