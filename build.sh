#!/bin/sh
set -eu
source_dir="$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)"
output_dir="${1:-$PWD}"
mkdir -p "$output_dir"
output_dir="$(CDPATH='' cd -- "$output_dir" && pwd)"
staging="$(mktemp -d)"
trap 'rm -rf -- "$staging"' EXIT
cp -R "$source_dir/app" "$source_dir/cmd" "$source_dir/config" "$source_dir/manifest" \
    "$source_dir/ICON.PNG" "$source_dir/ICON_256.PNG" "$staging/"
cd "$staging"
for script in main hdmi client-start client-session; do
    chmod 755 "cmd/$script"
    sh -n "cmd/$script"
done
for hook in install_init install_callback upgrade_init upgrade_callback uninstall_init uninstall_callback config_init config_callback; do
    printf '#!/bin/sh\nexec "$(dirname "$0")/main" %s "$@"\n' "$hook" >"cmd/$hook"
    chmod 755 "cmd/$hook"
done
fnpack build
version="$(awk -F '[[:space:]]*=[[:space:]]*' '$1 == "version" { print $2 }' manifest)"
artifact="moonlight-fnos-${version}-x86.fpk"
mv moonlight-fnos.fpk "$output_dir/$artifact"
cd "$output_dir"
sha256sum "$artifact" >"$artifact.sha256"
