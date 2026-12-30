# AGENTS.md — ClozyA/xiaomi-pad-6pro-2-macos (UniXNU-liuqin)

Independent optimization repository for Xiaomi Pad 6 Pro (`liuqin`, SM8475), maintained on top of upstream [`fangjiejiee/xiaomi-pad-6pro-2-macos`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos) and synced to CNB mirror [`ClozyAA/xiaomi-pad-6pro-2-macos`](https://cnb.cool/ClozyAA/xiaomi-pad-6pro-2-macos). Default build targets 12 GB + 512 GB Tianma panel (`touch-fw=1`) while keeping the upstream multi-model installer and periodic `upstream/main` merges. Routine development happens on `dev`, then fast-forward merges into `main`.

## Rules

- **Versioning (starting at `0.3.0`, no suffix)**:
  - Starting from **`0.3.0`**, releases use plain three-part numeric versions `major.minor.patch` (`0.3.0`, `0.3.1`, `0.3.2`, ...) with **no suffix** (do not append `-clozya` or similar).
  - Increment `patch` for bug fixes / routine optimizations, `minor` for feature milestones or upstream merges, and `major` only when the owner explicitly asks.
- **Automated release workflow after completing a feature**:
  - After finishing a feature or meaningful fix (skip for docs-only tweaks or when the owner asks not to release):
    1. Run all relevant host regression checks (`scripts/run-host-checks.py`, `scripts/check-status.py`, `scripts/check-tm512.py`, etc.) and confirm everything passes. Never claim `device-verified` without real hardware evidence.
    2. Update `CHANGELOG.md` with a `## <version>` section (e.g. `## 0.3.0`) containing clear Markdown release notes, and keep `README.md` / `docs/` in sync with behavior.
    3. Commit on `dev`, fast-forward `main` to `dev`, and push both branches (`git push origin main dev`).
    4. Trigger the release build and dual-platform publication (GitHub Release + CNB Release + `installer.json` `changes`/`notes` for MiPadTools):
       `gh workflow run build-tm512-installer.yml -R ClozyA/xiaomi-pad-6pro-2-macos --ref main -f version=<0.3.x> -f publish_release=true`
- **Hardware safety**: Every real-tablet run needs the owner's explicit approval, a non-destructive `fastboot boot` first. Writing a partition, changing the slot and wiping data each need an approval of their own. Record hardware starts in `reports/ram-starts.md`.
- **Source-only repository**: Never commit or publish IPSW files, Apple images, build outputs (`*.img`, `*.fd`, `*.dbr`, `*.macho`, archives) or hardware dumps.
- **Documentation hygiene**: Keep `README.md` and `docs/` in step with the code and with what the tablet has shown: say what was tried where, and take out what no longer holds.
- Keep the SoC-wide SM8475 source local in `soc/sm8475` unless a public shared repository is explicitly adopted; do not assume the SM8550 sheng source applies to liuqin.
- Keep `gpu_backend = "m2v"` for liuqin (Adreno 730): it is the fallback behind TurnipMetal (`userland/metal`, `gpu-turnip=1`, which `scripts/build-mac.sh` sets). Official `NativeMetal` targets Adreno 740/750.
- Keep `LIUQIN_VENDOR_HW = 0` until matching stock UEFI DXE modules are verified.
- Default CPU page size is 16 KiB + 4 KiB GPU (`liuqin_macos_defconfig`); `liuqin_macos_4k_defconfig` is the 4 KiB fallback.
- Follow the Format 2 flow: `defconfig` → `fetch` → `status` → `build kernel` → `package` → `firmware` → `prepare-macos-install.py` → `build userdata` → `payload` → `bootimg`. `scripts/build-mac.sh` runs all of it.
- Update `porting.toml` source findings when behavior/configuration changes. Run `python3 ../UniXNU/scripts/porting-record.py check --device .` or the porting-record workflow; only claim `device-verified` with actual hardware evidence.
- Use the toolchain Python 3.13 (`tomllib` is required) and do not rely on system Python 3.9.
