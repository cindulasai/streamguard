# StreamGuard Implementation Plan

> **For Hermes:** Build and verify StreamGuard, but keep daemon inactive until user explicitly approves activation.

**Goal:** Create a production-grade generic Fire TV streaming/video app quota guard with the same schedule/carry-forward policy as TubeGuard and FlixGuard.

**Architecture:** Reuse the proven app-quota pattern: pure policy module, config-driven devices and app catalog, SQLite usage state, ADB foreground package detection, CLI, optional daemon installer, and sanitized repo-ready packaging.

**Tech Stack:** Python 3.11, PyYAML, SQLite, ADB, pytest, launchd/systemd templates.

---

## Implemented Tasks

### Task 1: Policy tests and generic quota policy

**Files:**
- `tests/test_policy.py`
- `src/streamguard/policy.py`

**Coverage:**
- outside window blocks;
- video app inside active slot is allowed;
- carry-forward across slots;
- exhausted quota blocks;
- hard stop blocks;
- non-video app does not require blocking;
- service day resets at 06:00.

### Task 2: Video app classification tests

**Files:**
- `tests/test_device_classification.py`
- `src/streamguard/device.py`

**Coverage:**
- YouTube activity classification;
- Netflix activity classification;
- non-video launcher not classified;
- catalog includes multiple built-in streaming apps.

### Task 3: Config and DB

**Files:**
- `src/streamguard/config.py`
- `src/streamguard/db.py`

**Behavior:**
- runtime config in `~/.streamguard/config.yaml`;
- private-IP device validation;
- `extra_video_apps` support for future package additions;
- usage stored by device/service date.

### Task 4: CLI and optional daemon

**Files:**
- `src/streamguard/cli.py`
- `src/streamguard/daemon.py`
- `scripts/streamguard.sh`

**Commands:**
- `init`, `add`, `list`, `status`, `reset`, `history`, `block`, `config`, `install`, `uninstall`.

**Important:** Do not run `install` unless user explicitly asks to activate StreamGuard.

### Task 5: Documentation and package readiness

**Files:**
- `SKILL.md`
- `SPEC.md`
- `README.md`
- `PLAN.md`

## Validation Required Before Final Sign-off

- Unit tests pass.
- Syntax compile passes.
- `streamguard status` works against configured TVs without activating daemon.
- No StreamGuard LaunchAgent or daemon is running.
- Sensitive scan passes.
- Hermes publish scan returns SAFE.
- Repo-ready directory and safe zip are created without pushing.
