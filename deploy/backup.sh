#!/usr/bin/env bash
# Backs up every state repository of CoDuck on this machine, for a timer to run, each by coduck state backup: default,
# the state folder's own, into FOLDER/state, and each other, NAME, into FOLDER/state/repositories/NAME, as the state
# folder holds them. Each gets one git bundle, state.bundle, of its branch main, every ref under refs/coduck/, its
# reviews, the comments on its issues and projects and its pins, and the copies of what its remote holds, from which a
# fetch restores them all; beside it the log of actions, the drafts, the registry of clones, the letter of this
# instance and the URL of the remote, all of one moment, since coduck state backup holds the lock that every write
# takes. A clone holds no review, so no clone is bundled. Without a state repository there is nothing to back up, which is no
# failure; a failure is said on standard error, with exit 1, after every other state repository was backed up.
#
# Usage: backup.sh FOLDER
set -u -o pipefail
shopt -s nullglob

if (($# != 1)); then
    echo "usage: ${0##*/} FOLDER" >&2
    exit 2
fi
folder=$1
[[ $folder == /* ]] || folder=$PWD/$folder
# The CoDuck an install puts in place, else the one on the path, which a timer's path may lack.
coduck=$HOME/.local/bin/coduck
[[ -x $coduck ]] || coduck=coduck
# The state folder as every command finds it: CODUCK_STATE_HOME, CoDuck's config file, else XDG_STATE_HOME.
if ! home=$("$coduck" state folder < /dev/null); then
    echo "FAILED to find the state folder" >&2
    exit 1
fi

# Default first, then the others by name, as coduck state list lists them: a folder of repositories/ whose name is one
# a join takes, which the folder a join builds before it renames it into place is not.
names=()
[[ -e $home/state.git ]] && names+=(default)
for found in "$home"/repositories/*/; do
    name=${found%/}
    name=${name##*/}
    if [[ $name =~ ^[a-z0-9]+(-[a-z0-9]+)*$ && ${#name} -le 40 && $name != default && -e $found/state.git ]]; then
        names+=("$name")
    fi
done
if ((${#names[@]} == 0)); then
    echo "nothing to back up: there is no state repository at $home/state.git"
    exit 0
fi

# Writes the backup of the state repository NAME into its folder and says what its bundle holds.
backed_up() {
    local name=$1 target state called heads reviews comments
    local held=()
    if [[ $name == default ]]; then
        target=$folder/state state=$home/state.git called="the state repository"
    else
        target=$folder/state/repositories/$name state=$home/repositories/$name/state.git called="the state repository $name"
    fi
    if ! mkdir -p "$target"; then
        echo "FAILED: cannot write bundles into $folder" >&2
        return 1
    fi
    if ! "$coduck" state backup "$target" "$name" < /dev/null > /dev/null; then
        echo "FAILED bundle of the state repository $state" >&2
        return 1
    fi
    # The refs are counted in the bundle written, not in the repository, which another writer may move meanwhile.
    heads=$(git bundle list-heads "$target/state.bundle" < /dev/null)
    # A review named before 1.5.0 is under refs/coduck/reviews/ and one named by its branch under refs/coduck/branches/.
    reviews=$(grep -cE ' refs/coduck/(reviews|branches)/' <<< "$heads")
    comments=$(grep -c ' refs/coduck/comments/' <<< "$heads")
    if ((reviews == 1)); then
        held+=("its 1 review")
    elif ((reviews > 1)); then
        held+=("its $reviews reviews")
    fi
    if ((comments == 1)); then
        held+=("its 1 ref of comments")
    elif ((comments > 1)); then
        held+=("its $comments refs of comments")
    fi
    case ${#held[@]} in
        0) echo "wrote main of $called to $target/state.bundle" ;;
        1) echo "wrote main of $called and ${held[0]} to $target/state.bundle" ;;
        *) echo "wrote main of $called, ${held[0]} and ${held[1]} to $target/state.bundle" ;;
    esac
}

failed=0
for name in "${names[@]}"; do
    backed_up "$name" || failed=1
done
exit $failed
