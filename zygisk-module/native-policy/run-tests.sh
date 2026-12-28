#!/bin/sh
# Self-authored native policy host fixture & freestanding Android target compile check.
set -eu
cd "$(dirname "$0")/.."
CXX="${CLANGXX:-$(command -v clang++-19 || command -v clang++ || true)}"
AR="${LLVM_AR:-$(command -v llvm-ar-19 || command -v llvm-ar || command -v ar)}"
NM="${LLVM_NM:-$(command -v llvm-nm-19 || command -v llvm-nm || command -v nm)}"
[ -n "$CXX" ] || { echo "clang++ not found" >&2; exit 1; }
OUT=$(mktemp -d)
trap 'rm -rf "$OUT"' EXIT
"$CXX" --version
"$CXX" -std=c++17 -Wall -Wextra -Werror -pedantic -pthread native-policy/policy.cpp native-policy/fixture.cpp -o "$OUT/fixture"
"$OUT/fixture"
for api in 32 33 34 35 36; do
  "$CXX" --target=aarch64-linux-android${api} -std=c++17 -ffreestanding -fno-exceptions -fno-rtti -Wall -Wextra -Werror -c native-policy/policy.cpp -o "$OUT/policy-api${api}.o"
done
"$AR" rcs "$OUT/libintent-policy-aarch64.a" "$OUT/policy-api32.o"
"$NM" -u "$OUT/policy-api32.o"
printf 'FINAL: PASS host fixture + freestanding Android API 32-36 compile\n'
