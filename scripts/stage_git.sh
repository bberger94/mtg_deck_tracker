#!/usr/bin/env bash
set -euo pipefail

version=2.56.1
root="$PWD/build/desktop"
git_runtime="$root/git-runtime"
mkdir -p "$git_runtime/bin"
if [[ ! -f "$root/git-$version.tar.xz" ]]; then
    curl --fail --location --retry 3 --output "$root/git-$version.tar.xz" "https://www.kernel.org/pub/software/scm/git/git-$version.tar.xz"
fi
printf '%s  %s\n' f0b0bf89264b9bd2e1c640363e7529643989da76281600473c50745cd34a607f "$root/git-$version.tar.xz" | shasum -a 256 -c
tar -xf "$root/git-$version.tar.xz" -C "$root"
source_dir="$root/git-$version"

# The app only calls built-in Git operations against local working copies.
options=(NO_CURL=YesPlease NO_OPENSSL=YesPlease NO_EXPAT=YesPlease
         NO_GETTEXT=YesPlease NO_TCLTK=YesPlease NO_RUST=YesPlease)
make -C "$source_dir" -j 4 git "${options[@]}"
make -C "$source_dir/templates" "${options[@]}"
cp "$source_dir/git" "$git_runtime/bin/git"
cp "$source_dir/COPYING" "$git_runtime/COPYING"
mkdir -p "$git_runtime/share/git-core/templates"
cp -R "$source_dir/templates/blt/." "$git_runtime/share/git-core/templates/"
