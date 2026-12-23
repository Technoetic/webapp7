"""Write a plan from the output folder of a trusted local build. Nothing is fetched."""
from __future__ import annotations

import json
import os
from pathlib import Path
import stat

from .policy import (MAX_FILE, MAX_FILES, MAX_PLAN, MAX_TOTAL, MIMES, check_fields, json_object, require, sha, valid_path,
                     valid_version, validate, version_of)


def check(path, directory):
    info = path.lstat()
    require(not stat.S_ISLNK(info.st_mode)
            and not getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT, "linked_input")
    if directory:
        require(stat.S_ISDIR(info.st_mode), "invalid_directory")
    else:
        require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1, "invalid_input_file")
    return info


def listed(root, worker):
    """All scripts and style sheets of the folder, as addresses."""
    found = []
    for folder, names, files in os.walk(root):
        names.sort()
        for name in names:
            check(Path(folder) / name, True)
        for name in sorted(files):
            if Path(name).suffix in MIMES:
                found.append("/" + (Path(folder) / name).relative_to(root).as_posix())
                require(len(found) <= MAX_FILES + 1, "invalid_asset_count")
    return [path for path in found if path != worker]


def pin(template, root, output):
    """Hash the local files. Never take the expected hashes from a running server."""
    source, root, target = Path(template), Path(root), Path(output)
    require(check(source, False).st_size <= MAX_PLAN, "invalid_template")
    check(root, True)
    plan = {"version": "/version.json", **json_object(source.read_bytes())}
    check_fields(plan, later=("build", "assets"))
    worker = plan.get("worker")
    if worker is not None:
        require(isinstance(worker, dict) and set(worker) == {"path", "cachePrefix"} and valid_path(worker["path"]), "invalid_worker")
    assets = plan.get("assets")
    if assets is None:
        assets = listed(root, worker and worker["path"])
    require(isinstance(assets, list) and 1 <= len(assets) <= MAX_FILES and all(valid_path(k) for k in assets)
            and len(set(assets)) == len(assets), "invalid_asset_list")
    total = 0

    def read(path):
        nonlocal total
        file = root
        for segment in path[1:].split("/")[:-1]:
            file = file / segment
            check(file, True)
        file = file / path.rsplit("/", 1)[1]
        info = check(file, False)
        require(0 < info.st_size <= MAX_FILE, "invalid_asset_size", path)
        with file.open("rb") as stream:
            require(os.path.samestat(os.fstat(stream.fileno()), info), "input_changed", path)
            data = stream.read(MAX_FILE + 1)
        require(len(data) == info.st_size, "input_changed", path)
        total += len(data)
        require(total <= MAX_TOTAL, "preview_too_large")
        return data

    def digest(path):
        require(Path(path).suffix in MIMES, "invalid_asset", path)
        return sha(read(path))

    if "build" not in plan:
        require(valid_version(plan["version"]), "invalid_version")
        path, key = version_of(plan)
        plan["build"] = json_object(read(path)).get(key)
    plan["assets"] = {path: digest(path) for path in assets}
    if worker is not None:
        plan["worker"] = {**worker, "sha256": digest(worker["path"])}
    plan = validate(plan)
    data = (json.dumps(plan, ensure_ascii=True, indent=2) + "\n").encode("utf-8")
    require(len(data) <= MAX_PLAN, "plan_too_large")
    with target.open("xb") as stream:
        stream.write(data)
    return plan
