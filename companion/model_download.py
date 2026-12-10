"""model_download.py - downloads one model file into B:\\quarantine\\ (R2c-3c-1, SPEC-GATE-006).

- name: only model_install.name_ok names. The head makes the quarantine name
  from numbers only (quarantine_name). No outside text in file names.
- url: checked by net_fetch against the download host list (model_search.host_allowed),
  again on every redirect.
- No link on the destination path. Final file or .part already there -> refuse
  before connecting.
- Disk: refuse before connecting if used + max_bytes would go over 90 %.
- Writes ".<name>.part" with "xb" (never overwrites), fsync, then renames it in
  the same folder only after net_fetch matched the sha256.
- Size: max_bytes = expected size + 1 MiB (sizeKB from the site is rounded).
  The sha256 match fixes the exact bytes. size_diff is returned for the log.
- Any failure removes our .part. Errors carry only a reason word.
- Checking the safetensors header and moving to checkpoints is model_install (later step).
"""
import os
import shutil

import model_install as mi
import model_search as ms
import net_fetch as nf

SIZE_SLACK = 1 << 20
MAX_USED = mi.MAX_USED


class DownloadError(Exception):
    def __init__(self, reason):
        self.reason = reason
        super().__init__(reason)


def _fetch_reason(e):
    """R2c-3c-4: clearer words for the status codes the user can act on."""
    if e.reason == "http_status" and e.status in (401, 403):
        return "fetch_auth_required"
    if e.reason == "http_status" and e.status == 404:
        return "fetch_not_found"
    return "fetch_" + e.reason


def quarantine_name(version_id):
    if type(version_id) is not int or version_id <= 0:
        raise DownloadError("bad_version_id")
    return "civitai_%d.safetensors" % version_id


def download(url, dest_dir, name, expected_sha256, expected_size, *, fetch_to=None,
             disk_usage=shutil.disk_usage, host_ok=ms.host_allowed, cancel=None,
             on_progress=None, **net_kw):
    if not mi.name_ok(name):
        raise DownloadError("bad_name")
    if type(expected_size) is not int or expected_size <= 0:
        raise DownloadError("bad_expected_size")
    exp = expected_sha256.strip().lower() if isinstance(expected_sha256, str) else ""
    if not nf.HEX64.fullmatch(exp):
        raise DownloadError("bad_expected_hash")
    max_bytes = expected_size + SIZE_SLACK
    try:
        if not os.path.isdir(dest_dir) or mi._chain_has_link(dest_dir):
            raise DownloadError("bad_dest_dir")
        final = os.path.join(dest_dir, name)
        tmp = os.path.join(dest_dir, "." + name + ".part")
        if os.path.lexists(final):
            raise DownloadError("already_exists")
        if os.path.lexists(tmp):
            raise DownloadError("temp_exists")
        du = disk_usage(dest_dir)
    except OSError:
        raise DownloadError("bad_path") from None
    if (du.used + max_bytes) / du.total > MAX_USED:
        raise DownloadError("disk_full")
    try:
        fo = open(tmp, "xb")
    except FileExistsError:
        raise DownloadError("temp_exists") from None
    except OSError:
        raise DownloadError("io_error") from None
    try:
        with fo:
            r = (fetch_to or nf.fetch_to)(url, fo, host_ok=host_ok, max_bytes=max_bytes,
                                          expected_sha256=exp, cancel=cancel,
                                          on_progress=on_progress, **net_kw)
            fo.flush()
            os.fsync(fo.fileno())
        os.rename(tmp, final)
    except nf.FetchError as e:
        mi._remove_quiet(tmp)
        raise DownloadError(_fetch_reason(e)) from None
    except OSError:
        mi._remove_quiet(tmp)
        raise DownloadError("io_error") from None
    except BaseException:
        mi._remove_quiet(tmp)
        raise
    return {"path": final, "bytes": r["bytes"], "size_diff": r["bytes"] - expected_size,
            "host": r["host"]}