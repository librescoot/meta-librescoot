# Version string for binaries built from a Librescoot source repository.
#
# A release build sets LIBRESCOOT_RELEASE_TAG:pn-<recipe> to the tag its pinned
# SRCREV carries. The tag is part of the do_compile signature, so adding or
# moving a tag rebuilds the recipe instead of restoring a binary that sstate
# compiled before the tag existed; git describe in that restored build ran
# against a download mirror that may not have fetched the tag yet. The tag is
# checked against the remote before use, and a mismatch fails the build.
#
# Without a tag, the version is git describe of the checkout, as before.

LIBRESCOOT_RELEASE_TAG ??= ""

def librescoot_https_remote(d):
    for uri in (d.getVar('SRC_URI') or '').split():
        if uri.startswith('git://'):
            return 'https://' + uri[len('git://'):].split(';', 1)[0]
    return ''

LIBRESCOOT_GIT_REMOTE = "${@librescoot_https_remote(d)}"
LIBRESCOOT_GIT_REMOTE[vardepvalue] = ""

# The tag check runs git ls-remote.
do_compile[network] = "1"

# Prints the version for the checkout in $1.
librescoot_version() {
    gitdir="$1"
    head=$(git -C "$gitdir" rev-parse HEAD)
    tag="${LIBRESCOOT_RELEASE_TAG}"
    if [ -z "$tag" ]; then
        git -C "$gitdir" describe --tags --always --dirty 2>/dev/null || echo "unknown"
        return
    fi
    refs=$(git ls-remote "${LIBRESCOOT_GIT_REMOTE}" "refs/tags/$tag" "refs/tags/$tag^{}") ||
        bbfatal "cannot list tag $tag on ${LIBRESCOOT_GIT_REMOTE}"
    commit=$(printf '%s\n' "$refs" | awk -v peeled="refs/tags/$tag^{}" '$2 == peeled { print $1 }')
    [ -n "$commit" ] || commit=$(printf '%s\n' "$refs" | awk -v ref="refs/tags/$tag" '$2 == ref { print $1 }')
    [ "$commit" = "$head" ] ||
        bbfatal "release tag $tag on ${LIBRESCOOT_GIT_REMOTE} is ${commit:-missing}, checkout is $head"
    echo "$tag"
}
