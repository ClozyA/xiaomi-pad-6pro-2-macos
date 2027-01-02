# AGENTS.md — ClozyA/xiaomi-pad-6pro-2-macos (UniXNU-liuqin)

Independent optimization repository for Xiaomi Pad 6 Pro (`liuqin`, SM8475), maintained on top of upstream [`fangjiejiee/xiaomi-pad-6pro-2-macos`](https://github.com/fangjiejiee/xiaomi-pad-6pro-2-macos) and synced to CNB mirror [`ClozyAA/xiaomi-pad-6pro-2-macos`](https://cnb.cool/ClozyAA/xiaomi-pad-6pro-2-macos). Default build targets 12 GB + 512 GB Tianma panel (`touch-fw=1`) while keeping the upstream multi-model installer and periodic `upstream/main` merges. Integrate changes on `dev`, then fast-forward `main` for approved stable releases.

## Parallel development and handoffs

- **Assess before starting a feature.** Check `git status -sb`, `git worktree list`, overlapping edits and build outputs. Resume an existing task in its own worktree. Small, isolated edits can stay in the current checkout. For a new task needing isolation, [fetch `dev` and create a worktree](README.md#并行开发与交接) from the freshly fetched `origin/dev`. If the fetch fails, report it before relying on a stale base. Never switch, reset or stash another thread's checkout.
- **Isolate concurrent tasks.** Give each task its own branch and `worktrees/<task>/source/` directory. Keep writable dependencies, logs and build products under the corresponding task directory. `scripts/build-mac.sh` writes to the parent of `source/`.
- **Keep handoffs local.** Write `HANDOFF.md` at the root of the task's worktree. If a session lacks a dedicated worktree at handoff, create one from its current commit and record where any uncommitted edits remain. Never overwrite a shared or sibling handoff. Include the worktree path, branch, commit and the five sections below. Exclude secrets. Preserve the worktree until the handoff is complete.
  1. 当前总目标与验收标准
  2. 已完成改动清单（路径和关键符号）
  3. 已运行验证与真实结果（命令、通过项和失败摘要）
  4. 未完成事项与下一步第一条指令
  5. 关键约束与已排雷结论
- **Resume in the same worktree.** Provide a copyable prompt with the handoff path, next task and acceptance check. The next session reads the handoff and the referenced files in full, checks the branch and working state, then resumes in that worktree.

## Local Mac incremental builds

- Resume in the task's own directory. Keep its XNU objects and generated headers for incremental builds. Use `scripts/build-mac.sh boot` or `pack` and follow the [cross-worktree cache guide](docs/BUILD.md#跨工作区编译缓存).
- Prefer the trusted build directory specified by the workspace instructions unless the user overrides it. Set `LIUQIN_CACHE_FROM` for that command to the directory containing both `source/` and `UniXNU/`. Local hits take precedence. Without an explicit source, linked worktrees check the main workspace. `LIUQIN_CACHE_FROM=off` disables cross-worktree imports. CI skips them.
- Only import the Rust Metal bridge and XNU RELEASE reference through the script's input and SHA-256 checks. Let misses rebuild locally. Keep writable outputs separate, preserve signing and image verification, and check `logs/runtime.log` and `logs/archive-*-build-fileset-release-reference.log` under the task's UniXNU build directory before reporting cache hits. On older checkouts without cache support, preserve the requested revision and use its normal build flow.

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
