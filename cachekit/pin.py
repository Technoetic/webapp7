"""Build an explicit staging plan from trusted local build output, without fetching it."""
from __future__ import annotations

import json
import os
from pathlib import Path
import stat

from .policy import MAX_FILE, MAX_TOTAL, MIMES, json_object, require, sha, valid_path, validate


def check(path, directory):
    info = path.lstat()
    require(not stat.S_ISLNK(info.st_mode)
            and not getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT,
            "linked_input")
    if directory:
        require(stat.S_ISDIR(info.st_mode), "invalid_directory")
    else:
        require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1, "invalid_input_file")
    return info


def pin(template, root, output):
    """Only hash the files enumerated by the local build. Never derive pins from a live server."""
    source, root, dst = Path(template), Path(root), Path(output)
    require(check(source, False).st_size <= 128 * 1024, "invalid_template")
    check(root, True)
    plan = json_object(source.read_bytes())
    assets, worker = plan.get("assets"), plan.get("worker")
    require(isinstance(assets, list) and 1 <= len(assets) <= 128 and all(valid_path(k) for k in assets)
            and len(set(assets)) == len(assets), "invalid_asset_list")
    if worker is not None:
        require(isinstance(worker, dict) and set(worker) == {"path", "cachePrefix"}
                and valid_path(worker["path"]), "invalid_worker_template")
    total = 0

    def digest(path):
        nonlocal total
        require(Path(path).suffix in MIMES, "invalid_asset")
        file = root
        for segment in path[1:].split("/")[:-1]:
            file = file / segment
            check(file, True)
        file = file / path.rsplit("/", 1)[1]
        info = check(file, False)
        require(0 < info.st_size <= MAX_FILE, "invalid_asset_size")
        with file.open("rb") as stream:
            require(os.path.samestat(os.fstat(stream.fileno()), info), "input_changed")
            data = stream.read(MAX_FILE + 1)
        require(len(data) == info.st_size, "input_changed")
        total += len(data)
        require(total <= MAX_TOTAL, "preview_too_large")
        return sha(data)

    plan["assets"] = {path: digest(path) for path in assets}
    if worker is not None:
        worker["sha256"] = digest(worker["path"])
    validate(plan)
    data = (json.dumps(plan, ensure_ascii=True, indent=2) + "\n").encode("utf-8")
    require(len(data) <= 128 * 1024, "plan_too_large")
    with dst.open("xb") as stream:
        stream.write(data)
    return plan
