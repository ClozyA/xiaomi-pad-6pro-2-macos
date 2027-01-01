# AGENTS.md — ClozyA/xiaomi-pad-6pro-2-macos (UniXNU-liuqin)

Independent optimization repository for Xiaomi Pad 6 Pro (`liuqin`, SM8475), maintained on top of upstream [`fangjiejiee/xiaomi-pad-6pro-2-macos`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos) and synced to CNB mirror [`ClozyAA/xiaomi-pad-6pro-2-macos`](https://cnb.cool/ClozyAA/xiaomi-pad-6pro-2-macos). Default build targets 12 GB + 512 GB Tianma panel (`touch-fw=1`) while keeping the upstream multi-model installer and periodic `upstream/main` merges. Routine development happens on `dev`, then fast-forward merges into `main`.

## Rules

- **Release versions**
  - Reserve plain `major.minor.patch` for stable releases from `0.3.0` onward. Retire the legacy `-clozya` suffix. Skip the stable tag `0.4.2` because it is already present on CNB.
  - Local pre-releases use `major.minor.patch-pre.N`, starting at `-pre.1` for each target. Increment N for each subsequent publication. For example, `0.4.2-pre.1` precedes `0.4.2-pre.2`. Never reuse or move an existing tag.
  - Match the tag, embedded `pack.json`, external `installer.json`, installed MiPadTools `VERSION` and changelog heading exactly. Verify that both updaters order N numerically, rank the stable version above all its previews and offer previews only when “接收测试版” is enabled (on by default). The legacy `update` request and manual installer checks remain stable-only.
  - Increment `patch` for bug fixes / routine optimizations, `minor` for feature milestones or upstream merges, and `major` only when the owner explicitly asks.
- **Build locally by default**. A version number, a full build, or successful verification grants no permission to publish, upload assets, or start the GitHub Actions installer build (even with `publish_release=false`). If the release channel is unclear, ask the owner first.
- **Stable release (正式版) via GitHub Actions**. Start only when the owner explicitly requests a stable release.
  1. Run all relevant host regression checks (`scripts/run-host-checks.py`, `scripts/check-status.py`, `scripts/check-tm512.py`, etc.) and confirm everything passes. Never claim `device-verified` without real hardware evidence.
  2. Update `CHANGELOG.md` with a `## <version>` section (e.g. `## 0.3.0`) containing clear Markdown release notes, and keep `README.md` / `docs/` in sync with behavior.
  3. Commit on `dev`, fast-forward `main` to `dev`, and push both branches (`git push origin main dev`).
  4. Run `build-tm512-installer.yml` on `main` with the approved version, `publish_release=true` and `prerelease=false`. Use the workflow's build and publication steps for GitHub and CNB. Check both release manifests and the MiPadTools notes.
- **Local build → manual GitHub Pre-release (预发布) → automatic CNB sync**
  1. Verify the local installer, manifest and checksum. Check tag availability and record both stable Latest versions. Show the owner the proposed tag, exact build and tag commits, release notes and each asset's size and SHA-256. **Ask for explicit confirmation for this Pre-release and wait for the reply before creating a tag or draft, uploading anything, or publishing.** Confirm again if the build, tag or attachments change.
  2. After approval, push only the approved tag at the verified commit and check its target. Manually publish the GitHub Pre-release with the three verified files using `gh release create` with `--verify-tag --prerelease --latest=false` or equivalent GitHub UI settings. Never overwrite a stable release, push branches, merge to `main` or trigger an installer build for this path.
  3. Let `sync-cnb.yml` mirror the published GitHub release, notes and assets to CNB automatically with `--prerelease --not-latest`. Verify both platforms by tag, including the Pre-release flags and all three checksums. Keep both stable Latest entries unchanged.
- **Hardware safety**: Every real-tablet run needs the owner's explicit approval, a non-destructive `fastboot boot` first. Writing a partition, changing the slot and wiping data each need an approval of their own. Record hardware starts in `reports/ram-starts.md`.
- **Source-only repository**. Never commit build outputs. The only approved release assets are `installer.img`, `installer.json` and `installer.img.sha256`. Never upload IPSWs, Apple images, intermediate builds, keys, backups or hardware dumps.
- **Documentation hygiene**: Keep `README.md` and `docs/` in step with the code and with what the tablet has shown: say what was tried where, and take out what no longer holds.
- Keep the SoC-wide SM8475 source local in `soc/sm8475` unless a public shared repository is explicitly adopted; do not assume the SM8550 sheng source applies to liuqin.
- Keep `gpu_backend = "m2v"` for liuqin (Adreno 730): it is the fallback behind TurnipMetal (`userland/metal`, `gpu-turnip=1`, which `scripts/build-mac.sh` sets). Official `NativeMetal` targets Adreno 740/750.
- Keep `LIUQIN_VENDOR_HW = 0` until matching stock UEFI DXE modules are verified.
- Default CPU page size is 16 KiB + 4 KiB GPU (`liuqin_macos_defconfig`); `liuqin_macos_4k_defconfig` is the 4 KiB fallback.
- Follow the Format 2 flow: `defconfig` → `fetch` → `status` → `build kernel` → `package` → `firmware` → `prepare-macos-install.py` → `build userdata` → `payload` → `bootimg`. `scripts/build-mac.sh` runs all of it.
- Update `porting.toml` source findings when behavior/configuration changes. Run `python3 ../UniXNU/scripts/porting-record.py check --device .` or the porting-record workflow; only claim `device-verified` with actual hardware evidence.
- Use the toolchain Python 3.13 (`tomllib` is required) and do not rely on system Python 3.9.
