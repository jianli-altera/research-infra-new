# Shortcut WebEnv (Migrated)

This directory has been migrated to the Shortcut monorepo as of 2026-01-08.

## What was this?

The Shortcut WebEnv was a Modal-based service for managing browser-automated SpreadJS sessions. It provided:

- **Session Management** - Create and manage isolated browser sessions
- **Browser Automation** - Playwright-based automation for SpreadJS
- **Sandbox Isolation** - Modal sandboxes with independent browser instances
- **File Operations** - Upload/download spreadsheets
- **Video Recording** - Capture browser interactions for debugging

## New Location

**This package now lives in the Shortcut monorepo:**

🔗 **https://github.com/lyfegame/shortcut/tree/main/microservices/shortcut_webenv**

All development should happen in the shortcut monorepo. This folder was removed to prevent confusion and ensure a single source of truth.

## Migration Details

- **Migration Date:** 2026-01-08
- **Commits Migrated:** 28 commits with full history preserved
- **Files Migrated:** 72 files (verified byte-for-byte identical)
- **Migration PR:** https://github.com/lyfegame/shortcut/pull/4936

For full migration documentation:
- `plans/webenv-migration/webenv-migration_001.md` - Migration process
- `plans/webenv-migration/webenv-migration_002.md` - Verification
- `plans/webenv-migration/webenv-migration_003.md` - Post-migration tasks

## History

If you need to access the historical implementation in this repository, you can:

1. View the last commit before migration:
   ```bash
   git show fe5c523a1:shortcut_webenv/
   ```

2. Restore the files from before migration:
   ```bash
   git checkout fe5c523a1 -- shortcut_webenv
   ```

3. Check the full git history:
   ```bash
   git log -- shortcut_webenv
   ```

## Installation

For current installation instructions, see the README in the shortcut monorepo:
https://github.com/lyfegame/shortcut/tree/main/microservices/shortcut_webenv
