#!/usr/bin/env bash
# Installs Account Organizer for the current user (no root needed) from the folder
# extracted from Account_Organizer_linux_setup.zip, reinstalls it or removes it.
# New versions are installed by the app's own updater, not by this script.

set -euo pipefail
shopt -s nullglob dotglob

readonly APP_NAME="Account Organizer"
readonly APP_ID="account-organizer"
readonly MIN_GLIBC="2.38"
readonly MIN_FREE_MB=600
readonly VERSION_FILE="_internal/app version.txt"
readonly ICON_FILE="_internal/Images/General Icons/App icon.png"
readonly APP_HASHES="_internal/App Hashes"
readonly STAGING_MARKER=".account-organizer-installer"
readonly INSTALL_MARKER=".account-organizer-install"
# User data kept by reinstall and --uninstall. The _internal files must match MOVE_FILES_TO_UPDATE_INTERNAL
# in project_configuration.py (checked by tests/app_tests/test_linux_install.py).
readonly -a USER_DATA=("_internal/Accounts.sqlite" "_internal/User_configuration.toml" "DB Backups" "Logs")
# Bundled Qt files whose system libraries are checked before installing.
readonly -a QT_FILES=(
    "_internal/PySide6/Qt/lib/libQt6Gui.so.6"
    "_internal/PySide6/Qt/plugins/platforms/libqxcb.so"
    "_internal/PySide6/Qt/plugins/platforms/libqwayland-generic.so"
    "_internal/PySide6/Qt/plugins/platforms/libqwayland-egl.so"
)
declare -rA DEBIAN_PACKAGES=(
    [libGL.so.1]=libgl1 [libGLX.so.0]=libgl1 [libGLdispatch.so.0]=libgl1
    [libEGL.so.1]=libegl1 [libxcb.so.1]=libxcb1 [libxcb-cursor.so.0]=libxcb-cursor0
    [libwayland-client.so.0]=libwayland-client0 [libwayland-cursor.so.0]=libwayland-cursor0
    [libwayland-egl.so.1]=libwayland-egl1
)

SCRIPT_PATH=$(realpath -- "${BASH_SOURCE[0]}")
SCRIPT_DIR=$(dirname -- "$SCRIPT_PATH")
DATA_HOME=${XDG_DATA_HOME:-}
[[ $DATA_HOME == /* ]] || DATA_HOME="$HOME/.local/share"
DATA_HOME=$(realpath -m -- "$DATA_HOME")
BIN_DIR="$HOME/.local/bin"
LAUNCHER="$BIN_DIR/$APP_ID"
DESKTOP_FILE="$DATA_HOME/applications/$APP_ID.desktop"

action="install"
prefix=""
assume_yes=false
purge=false
INSTALL_DIR=""


log() { printf '%s\n' "$*"; }
warn() { printf 'Warning: %s\n' "$*" >&2; }
die() { printf 'Error: %s\n' "$*" >&2; exit 1; }


usage() {
    cat <<EOF
Usage: bash install.sh [--prefix DIR] [--yes]
       bash install.sh --uninstall [--purge] [--prefix DIR] [--yes]

Installs $APP_NAME for the current user from this folder (no root needed).
New versions are installed by the app itself.

  --prefix DIR  install folder (default: the existing install,
                otherwise $DATA_HOME/$APP_ID; ~/ is supported)
  --yes         do not ask for confirmation
  --uninstall   remove the program, the launcher and the menu entry, keep your data
  --purge       with --uninstall: also delete your data (accounts, backups, logs)
  -h, --help    show this help

Uninstalling from an installed copy targets that copy unless --prefix is given.
EOF
}


# Succeeds when version $1 is the same as or newer than version $2.
version_ge() {
    [[ $(printf '%s\n%s\n' "$1" "$2" | sort -V | head -n 1) == "$2" ]]
}


read_version() {
    local version
    version=$(<"$1")
    printf '%s' "${version//[[:space:]]/}"
}


confirm() {
    local answer=""
    if $assume_yes; then
        return 0
    fi
    if [[ ! -t 0 ]]; then
        warn "$1 There is no terminal to answer, run the script again with --yes to confirm."
        return 1
    fi
    read -r -p "$1 [y/N] " answer || true
    [[ $answer == [yY]* ]]
}


# Succeeds for a missing or empty folder and for a folder with program files or user data of the app,
# so that a mistyped --prefix never replaces or deletes an unrelated folder.
is_app_folder() {
    local dir=$1 item
    if [[ ! -e $dir ]]; then
        return 0
    fi
    if [[ ! -d $dir ]]; then
        return 1
    fi
    if [[ -z $(ls -A -- "$dir") || -f $dir/$VERSION_FILE ]]; then
        return 0
    fi
    for item in "${USER_DATA[@]}"; do
        if [[ $item == _internal/* && -e $dir/$item ]]; then
            return 0
        fi
    done
    return 1
}


resolve_install_dir() {
    local dir target home
    if [[ -n $prefix ]]; then
        dir=$prefix
        case $dir in
            "~") dir=$HOME ;;
            "~/"*) dir="$HOME/${dir:2}" ;;
            "~"*) die "use ~/ for your home or an absolute path, not $dir" ;;
        esac
    elif [[ $action == uninstall && -f $SCRIPT_DIR/$INSTALL_MARKER \
        && ! -L $SCRIPT_DIR/$INSTALL_MARKER ]] \
        && [[ $(<"$SCRIPT_DIR/$INSTALL_MARKER") == "$APP_ID" ]]; then
        dir=$SCRIPT_DIR
    elif [[ -L $LAUNCHER ]] && target=$(readlink -- "$LAUNCHER") && [[ $target == /*/main ]] \
        && [[ -f ${target%/main}/install.sh && -d ${target%/main}/_internal ]]; then
        # Existing install, possibly made with --prefix
        dir=${target%/main}
    else
        dir="$DATA_HOME/$APP_ID"
    fi
    INSTALL_DIR=$(realpath -m -- "$dir")
    home=$(realpath -m -- "$HOME")
    case $INSTALL_DIR in
        / | "$home" | "$home/.local" | "$DATA_HOME")
            die "$INSTALL_DIR can't be the install folder, choose a dedicated folder with --prefix" ;;
    esac
    if [[ $INSTALL_DIR == *[\"\$\`\\]* || $INSTALL_DIR == *$'\n'* ]]; then
        die "the install folder must not contain \" \$ \` \\ or line breaks: $INSTALL_DIR"
    fi
}


# Finishes or rolls back a swap that was interrupted (see install_app).
recover_interrupted_run() {
    local staging
    for staging in "$INSTALL_DIR.install."*; do
        # A name or app-like contents are not proof that we created a directory.
        if [[ -L $staging || ! -d $staging || ! -O $staging \
            || -L $staging/$STAGING_MARKER || ! -f $staging/$STAGING_MARKER ]]; then
            continue
        fi
        if [[ $(<"$staging/$STAGING_MARKER") != "$INSTALL_DIR" ]]; then
            continue
        fi
        if [[ -L $staging/old || -L $staging/new ]]; then
            die "unexpected symlink in $staging; nothing was removed, inspect this staging folder manually"
        fi
        if app_is_running "$staging"; then
            die "$APP_NAME is running from $staging, close it and run this script again"
        fi
        if [[ -d $staging/old && ! -e $INSTALL_DIR && ! -L $INSTALL_DIR ]]; then
            mv -T -- "$staging/old" "$INSTALL_DIR" \
                || die "could not restore $INSTALL_DIR; your previous install is kept in $staging/old"
        fi
        rm -rf -- "$staging"
    done
}


app_is_running() {
    local directory=$1 exe
    while IFS= read -r exe; do
        if [[ $exe == "$directory"/* ]]; then
            return 0
        fi
    done < <(find /proc -mindepth 2 -maxdepth 2 -name exe -printf '%l\n' 2>/dev/null)
    return 1
}


check_system() {
    local arch glibc file missing lib parent free_mb
    local -a files=() packages=() unmapped=()

    arch=$(uname -m)
    if [[ $arch != x86_64 ]]; then
        die "$APP_NAME is built for x86_64 only, this computer is $arch"
    fi

    glibc=$(getconf GNU_LIBC_VERSION 2>/dev/null) || die "glibc was not found, systems based on other C libraries (e.g. musl) are not supported"
    glibc=${glibc##* }
    if ! version_ge "$glibc" "$MIN_GLIBC"; then
        die "$APP_NAME needs glibc $MIN_GLIBC or newer, this system has $glibc (Ubuntu 24.04, Linux Mint 22, Debian 13, Fedora 39 or newer are supported)"
    fi

    for file in "${QT_FILES[@]}"; do
        if [[ -f $SCRIPT_DIR/$file ]]; then
            files+=("$SCRIPT_DIR/$file")
        fi
    done
    if ((${#files[@]})) && command -v ldd >/dev/null; then
        missing=$({ LD_LIBRARY_PATH="$SCRIPT_DIR/_internal" ldd "${files[@]}" 2>/dev/null || true; } \
            | awk '$2 == "=>" && $3 == "not" {print $1}' | sort -u)
        if [[ -n $missing ]]; then
            log "These system libraries are missing:" >&2
            while IFS= read -r lib; do
                printf '  %s\n' "$lib" >&2
                if [[ -n ${DEBIAN_PACKAGES[$lib]:-} ]]; then
                    packages+=("${DEBIAN_PACKAGES[$lib]}")
                else
                    unmapped+=("$lib")
                fi
            done <<< "$missing"
            if ((${#packages[@]})); then
                log "Known packages on Debian, Ubuntu or Linux Mint:" >&2
                log "  sudo apt install $(printf '%s\n' "${packages[@]}" | sort -u | paste -sd' ')" >&2
            fi
            if ((${#unmapped[@]})); then
                log "No Debian/Ubuntu package hint for these libraries; find them with your package manager:" >&2
                printf '  %s\n' "${unmapped[@]}" >&2
            fi
            die "install the missing libraries with your package manager and run this script again"
        fi
    fi

    parent=$INSTALL_DIR
    while [[ ! -d $parent ]]; do
        parent=$(dirname -- "$parent")
    done
    free_mb=$(df -Pm -- "$parent" | awk 'NR == 2 {print $4}')
    if [[ $free_mb =~ ^[0-9]+$ ]] && ((free_mb < MIN_FREE_MB)); then
        die "$APP_NAME needs $MIN_FREE_MB MB of free space in $parent (the app and its updates), only $free_mb MB are free"
    fi
}


desktop_exec_line() {
    local path="$INSTALL_DIR/main"
    printf 'Exec="%s"' "${path//'%'/'%%'}"
}


write_desktop_entry() {
    mkdir -p -- "$(dirname -- "$DESKTOP_FILE")"
    cat > "$DESKTOP_FILE" <<EOF
[Desktop Entry]
Type=Application
Name=$APP_NAME
GenericName=Finance Organizer
Comment=Handle your incomes and expenses
$(desktop_exec_line)
Icon=$INSTALL_DIR/$ICON_FILE
Terminal=false
Categories=Office;Finance;
Keywords=account;organizer;income;expense;budget;
StartupWMClass=$APP_NAME
EOF
    chmod 755 -- "$DESKTOP_FILE"
    if command -v desktop-file-validate >/dev/null; then
        desktop-file-validate "$DESKTOP_FILE" >&2 || warn "the menu entry $DESKTOP_FILE has errors, see above"
    fi
}


install_app() {
    local staging new old new_version installed_version="" item

    if [[ ! -f $SCRIPT_DIR/main || ! -f $SCRIPT_DIR/$VERSION_FILE ]]; then
        die "run this script from the folder extracted from Account_Organizer_linux_setup.zip"
    fi
    if [[ $SCRIPT_DIR == "$INSTALL_DIR" ]]; then
        die "this is the installed copy of the script, it can only uninstall (--uninstall). To reinstall, run install.sh from a downloaded Account_Organizer_linux_setup.zip"
    fi
    if app_is_running "$INSTALL_DIR"; then
        die "$APP_NAME is running from $INSTALL_DIR, close it and run this script again"
    fi
    recover_interrupted_run
    if ! is_app_folder "$INSTALL_DIR"; then
        die "$INSTALL_DIR already exists and is not an $APP_NAME folder, choose another one with --prefix"
    fi
    check_system

    new_version=$(read_version "$SCRIPT_DIR/$VERSION_FILE")
    if [[ -f $INSTALL_DIR/main ]]; then
        if [[ -f $INSTALL_DIR/$VERSION_FILE ]]; then
            installed_version=$(read_version "$INSTALL_DIR/$VERSION_FILE")
            if ! version_ge "$new_version" "$installed_version"; then
                die "$APP_NAME $installed_version is installed and this folder has the older $new_version." \
                    "Downgrading is not supported because the newer version may already have changed your database." \
                    "Download the latest release instead"
            fi
        fi
        confirm "Replace $APP_NAME ${installed_version:-"(unknown version)"} in $INSTALL_DIR with $new_version? Your data is kept." \
            || die "cancelled, nothing was changed"
    fi

    log "Copying $APP_NAME $new_version to $INSTALL_DIR ..."
    staging=$(mktemp -d -- "$INSTALL_DIR.install.XXXXXXXX")
    printf '%s\n' "$INSTALL_DIR" > "$staging/$STAGING_MARKER"
    new="$staging/new"
    old="$staging/old"
    trap recover_interrupted_run EXIT
    trap 'exit 130' INT
    trap 'exit 143' TERM
    mkdir -- "$new"
    cp -a -- "$SCRIPT_DIR/main" "$SCRIPT_DIR/_internal" "$new/"
    cp -- "$SCRIPT_PATH" "$new/install.sh"
    printf '%s\n' "$APP_ID" > "$new/$INSTALL_MARKER"
    chmod 755 -- "$new/main" "$new/install.sh"
    # The updater compares this hash with the release's GUI library, so it must not describe other files.
    rm -rf -- "${new:?}/$APP_HASHES"
    if [[ -d $INSTALL_DIR ]]; then
        for item in "${USER_DATA[@]}"; do
            if [[ -e $INSTALL_DIR/$item ]]; then
                rm -rf -- "${new:?}/$item"
                cp -a -- "$INSTALL_DIR/$item" "$new/$item"
            fi
        done
        mv -T -- "$INSTALL_DIR" "$old"
    fi
    mv -T -- "$new" "$INSTALL_DIR"
    recover_interrupted_run
    trap - EXIT INT TERM

    mkdir -p -- "$BIN_DIR"
    if [[ -e $LAUNCHER && ! -L $LAUNCHER ]]; then
        warn "$LAUNCHER already exists and is not a link, it was left unchanged"
    else
        ln -sfn -- "$INSTALL_DIR/main" "$LAUNCHER"
    fi
    write_desktop_entry

    log ""
    log "$APP_NAME $new_version is installed in $INSTALL_DIR"
    log "Start it from the applications menu or with the command: $APP_ID"
    case ":$PATH:" in
        *":$BIN_DIR:"*) ;;
        *) log "($BIN_DIR is not in your PATH, so in a terminal use: \"$INSTALL_DIR/main\")" ;;
    esac
    log "The app installs new versions itself. You can delete this setup folder now."
    log "To uninstall: bash \"$INSTALL_DIR/install.sh\" --uninstall"
}


# Deletes everything in $1 except USER_DATA; succeeds only if something was removed.
remove_program_files() {
    local entry relative item keep removed=false
    for entry in "$1"/*; do
        relative=${entry#"$INSTALL_DIR"/}
        keep=false
        for item in "${USER_DATA[@]}"; do
            if [[ $item == "$relative" ]]; then
                keep=true
                break
            fi
            if [[ $item == "$relative"/* ]]; then
                if remove_program_files "$entry"; then
                    removed=true
                fi
                keep=true
                break
            fi
        done
        if ! $keep; then
            rm -rf -- "$entry" || die "could not remove $entry"
            removed=true
        fi
    done
    $removed
}


uninstall_app() {
    local installed=false owns_launcher=false owns_desktop=false removed=false directory

    if app_is_running "$INSTALL_DIR"; then
        die "$APP_NAME is running from $INSTALL_DIR, close it and run this script again"
    fi
    recover_interrupted_run
    if [[ -d $INSTALL_DIR ]] && is_app_folder "$INSTALL_DIR"; then
        installed=true
    fi
    if [[ -L $LAUNCHER && $(readlink -- "$LAUNCHER") == "$INSTALL_DIR/main" ]]; then
        owns_launcher=true
    fi
    if [[ -f $DESKTOP_FILE ]] && grep -qxF -- "$(desktop_exec_line)" "$DESKTOP_FILE"; then
        owns_desktop=true
    fi
    if ! $installed && ! $owns_launcher && ! $owns_desktop; then
        log "$APP_NAME is not installed in $INSTALL_DIR"
        return 0
    fi
    if $purge; then
        confirm "Delete $APP_NAME and ALL your data (accounts, backups, logs) in $INSTALL_DIR?" \
            || die "cancelled, nothing was changed"
    else
        confirm "Uninstall $APP_NAME from $INSTALL_DIR? Your data is kept." || die "cancelled, nothing was changed"
    fi

    if $owns_launcher; then
        rm -f -- "$LAUNCHER"
        removed=true
    fi
    if $owns_desktop; then
        rm -f -- "$DESKTOP_FILE"
        removed=true
    fi
    if $installed; then
        if $purge; then
            rm -rf -- "$INSTALL_DIR"
            removed=true
        else
            if remove_program_files "$INSTALL_DIR"; then
                removed=true
            fi
            for directory in "$INSTALL_DIR/_internal" "$INSTALL_DIR"; do
                if [[ -d $directory && -z $(ls -A -- "$directory") ]]; then
                    rmdir -- "$directory"
                    removed=true
                fi
            done
        fi
    fi

    if $removed; then
        log "$APP_NAME was uninstalled."
    else
        log "Nothing was removed from $INSTALL_DIR."
    fi
    if $installed && [[ -d $INSTALL_DIR ]]; then
        log "Your data is kept in $INSTALL_DIR (accounts: _internal/Accounts.sqlite, backups: DB Backups)."
        log "To reuse it, run this from an extracted setup folder: bash install.sh --prefix \"$INSTALL_DIR\""
        log "Delete the folder to remove the kept data."
    fi
}


main() {
    local parent lock_fd

    while (($#)); do
        case $1 in
            --prefix)
                (($# >= 2)) || die "--prefix needs a folder"
                prefix=$2
                [[ -n $prefix ]] || die "--prefix needs a non-empty folder"
                shift
                ;;
            --prefix=*)
                prefix=${1#*=}
                [[ -n $prefix ]] || die "--prefix needs a non-empty folder"
                ;;
            -y | --yes) assume_yes=true ;;
            --uninstall) action="uninstall" ;;
            --purge) purge=true ;;
            -h | --help)
                usage
                return 0
                ;;
            *) die "unknown option $1, see --help" ;;
        esac
        shift
    done
    if $purge && [[ $action != uninstall ]]; then
        die "--purge works only together with --uninstall"
    fi
    if [[ $(id -u) == 0 ]]; then
        die "don't run this script as root or with sudo, $APP_NAME is installed for your user only"
    fi

    resolve_install_dir
    # Lock the parent inode: recovery must never remove another active install's staging.
    parent=$(dirname -- "$INSTALL_DIR")
    if [[ $action == install ]]; then
        mkdir -p -- "$parent"
    fi
    if [[ -d $parent ]]; then
        command -v flock >/dev/null || die "flock is required; install util-linux with your package manager"
        exec {lock_fd}< "$parent"
        flock -n "$lock_fd" || die "another installer is using $parent, wait for it to finish"
    fi
    if [[ $action == uninstall ]]; then
        uninstall_app
    else
        install_app
    fi
}


main "$@"
exit
