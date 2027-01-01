#!/bin/bash
# SPDX-License-Identifier: BSD-2-Clause-Patent
# Build MiPadTools.app, the menu bar's status app, on a Mac with Xcode: ErhaiStatus at a fixed revision, the patches and the icon of
# status/, its own tests, an ad-hoc signature. usage: build-status-app.sh OUTPUT [a clone to take the source from]
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/.." && pwd)
COMMIT=ca105278565a7bbdecfa836737e0003fbe9a3614   # v1.2.0
OUT=${1:?usage: build-status-app.sh OUTPUT [SOURCE]}
FROM=${2:-https://github.com/yzddmr6/ErhaiStatus.git}
mkdir -p "$OUT"; OUT=$(cd "$OUT" && pwd)
if [ ! -d "$OUT/source/.git" ]; then git clone -q "$FROM" "$OUT/source"; fi
cd "$OUT/source"
git checkout -q --force --detach "$COMMIT"
git apply --index "$ROOT"/status/*.patch
cp "$ROOT/status/AppIcon.icns" resources/AppIcon.icns
# A commit of its own, so that the app calls itself a development build and does not offer to replace itself with one without the
# patches. Its date is fixed: the same sources give the same app.
GIT_AUTHOR_DATE='2026-12-27T00:00:00Z' GIT_COMMITTER_DATE='2026-12-27T00:00:00Z' \
  git -c user.name=liuqin -c user.email=liuqin@localhost commit -q -a -m 'MiPadTools for the Xiaomi Pad 6 Pro'
export SDK=$(xcrun --sdk macosx --show-sdk-path) CC=$(xcrun -f clang) LD=$(xcrun -f ld) LIPO=$(xcrun -f lipo) ARCHS=arm64
# build.py speaks rcodesign's command line; codesign takes the app, its last word.
printf '#!/bin/bash\nexec codesign --force --sign - "${@: -1}"\n' > "$OUT/sign"; chmod 755 "$OUT/sign"
export SIGNER="'$OUT/sign'"
python3 build.py "$OUT/build"
OUT="$OUT/tests" tests/run
"$CC" -isysroot "$SDK" -mmacosx-version-min=14.0 -Wall -Wextra -Werror -fobjc-arc -Isrc \
  "$ROOT/status/tests/update_test.m" src/{Registry,Prefs,Profile,SystemMetrics,Controls,BootSwitch,UpdateChecker,MenuBarRenderer,StatusPopoverView}.m \
  -framework AppKit -framework Foundation -framework CoreGraphics -framework QuartzCore -framework CoreServices \
  -framework ApplicationServices -framework IOKit -framework ServiceManagement -framework SystemConfiguration -o "$OUT/tests/mipad_update_test"
"$OUT/tests/mipad_update_test" menu
"$OUT/tests/mipad_update_test" saved
codesign --verify --strict "$OUT/build/MiPadTools.app"
echo "STATUS APP DONE: $OUT/build/MiPadTools.app"
