"""Helpers that forge or damage a copy of the real bundle in controlled ways (tests only).

Each helper keeps every other part of the bundle consistent (RECORD, PROVENANCE.json sha256 values, SHA256SUMS), so a
`verify` failure can only come from the one thing that was changed.
"""

import base64
import hashlib
import io
import json
import os
import tarfile
import zipfile

from lifecycle.release_bundle_support import EPOCH, copy_of_real_bundle, load_script

rb = load_script()


def read_bytes(path):
    with open(path, "rb") as stream:
        return stream.read()


def write_bytes(path, data):
    with open(path, "wb") as stream:
        stream.write(data)


def wheel_name(bundle):
    return [n for n in sorted(os.listdir(bundle)) if n.endswith(".whl")][0]


class Member:
    def __init__(self, name, data, date_time, external_attr, compress_type=zipfile.ZIP_DEFLATED):
        self.name, self.data, self.date_time = name, data, date_time
        self.external_attr, self.compress_type = external_attr, compress_type


def load_members(path):
    with zipfile.ZipFile(path) as archive:
        return [Member(i.filename, archive.read(i), i.date_time, i.external_attr, i.compress_type)
                for i in archive.infolist()]


def dist_info(members, leaf=""):
    prefix = [m.name.split("/")[0] for m in members if m.name.split("/")[0].endswith(".dist-info")][0]
    return prefix + "/" + leaf if leaf else prefix


def find(members, name):
    return [m for m in members if m.name == name][0]


def record_line(member):
    digest = base64.urlsafe_b64encode(hashlib.sha256(member.data).digest()).rstrip(b"=").decode("ascii")
    return "%s,sha256=%s,%d\n" % (member.name, digest, len(member.data))


def fix_record(members):
    record_name = dist_info(members, "RECORD")
    lines = "".join(record_line(m) for m in members if m.name != record_name) + record_name + ",,\n"
    find(members, record_name).data = lines.encode("utf-8")


def store_members(path, members):
    with zipfile.ZipFile(path, "w") as archive:
        for member in members:
            info = zipfile.ZipInfo(member.name, date_time=member.date_time)
            info.compress_type = member.compress_type
            info.external_attr = member.external_attr
            info.create_system = 3
            archive.writestr(info, member.data)


def refresh(bundle, provenance_changes=None):
    """Re-derive PROVENANCE artifact hashes and SHA256SUMS from the files now in `bundle`."""
    path = os.path.join(bundle, "PROVENANCE.json")
    record = json.loads(read_bytes(path).decode("utf-8"))
    for artifact in record["artifacts"]:
        data = read_bytes(os.path.join(bundle, artifact["name"]))
        artifact["sha256"], artifact["size_bytes"] = hashlib.sha256(data).hexdigest(), len(data)
    if provenance_changes:
        provenance_changes(record)
    write_bytes(path, rb.provenance_bytes(record))
    rewrite_sums(bundle)


def rewrite_sums(bundle):
    names = [n for n in os.listdir(bundle) if n != "SHA256SUMS" and os.path.isfile(os.path.join(bundle, n))]
    digests = {n: hashlib.sha256(read_bytes(os.path.join(bundle, n))).hexdigest() for n in names}
    write_bytes(os.path.join(bundle, "SHA256SUMS"), rb.sums_text(digests).encode("utf-8"))


def sdist_name(bundle):
    return [n for n in sorted(os.listdir(bundle)) if n.endswith(".tar.gz")][0]


def sdist_version(bundle):
    return sdist_name(bundle)[len("hermes_second_brain-"):-len(".tar.gz")]


def load_sdist_files(bundle):
    """Member bytes of the bundle sdist by name relative to its top directory (read with tarfile, nothing extracted)."""
    top = "hermes_second_brain-%s/" % sdist_version(bundle)
    with tarfile.open(os.path.join(bundle, sdist_name(bundle)), "r:gz") as archive:
        return {m.name[len(top):]: archive.extractfile(m).read() for m in archive.getmembers()}


def write_sdist(bundle, files, epoch=EPOCH):
    """Replace the sdist by the canonical writer output for `files`; the name and the version stay."""
    write_bytes(os.path.join(bundle, sdist_name(bundle)), rb.build_sdist(sdist_version(bundle), files, epoch))


def forged_wheel_bundle(mutate, fix=True, sync_sdist=True):
    """Copy of the real bundle whose wheel was changed by `mutate(members)`; RECORD, hashes and sums stay consistent.

    The sdist PKG-INFO follows the wheel METADATA (it must equal it), so a forged METADATA breaks one rule only.
    """
    bundle = copy_of_real_bundle()
    path = os.path.join(bundle, wheel_name(bundle))
    members = load_members(path)
    mutate(members)
    if fix:
        fix_record(members)
    store_members(path, members)
    metadata = [m for m in members if m.name.endswith(".dist-info/METADATA")]
    if sync_sdist and len(metadata) == 1:
        files = load_sdist_files(bundle)
        files["PKG-INFO"] = metadata[0].data
        write_sdist(bundle, files)
    refresh(bundle)
    return bundle


def forged_sdist_bundle(mutate):
    """Copy of the real bundle whose sdist was rewritten by the canonical writer from `mutate(files)` (a dict)."""
    bundle = copy_of_real_bundle()
    files = load_sdist_files(bundle)
    mutate(files)
    write_sdist(bundle, files)
    refresh(bundle)
    return bundle


def forged_raw_sdist_bundle(transform):
    """Copy of the real bundle whose sdist bytes were replaced by `transform(bytes)`; sums and provenance stay consistent."""
    bundle = copy_of_real_bundle()
    path = os.path.join(bundle, sdist_name(bundle))
    write_bytes(path, transform(read_bytes(path)))
    refresh(bundle)
    return bundle


def forged_pyz_bundle(mutate):
    bundle = copy_of_real_bundle()
    path = os.path.join(bundle, rb.PYZ_NAME)
    data = read_bytes(path)
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        members = [Member(i.filename, archive.read(i), i.date_time, i.external_attr, i.compress_type)
                   for i in archive.infolist()]
    mutate(members)
    buffer = io.BytesIO()
    buffer.write(rb.PYZ_SHEBANG)
    with zipfile.ZipFile(buffer, "w") as archive:
        for member in members:
            info = zipfile.ZipInfo(member.name, date_time=member.date_time)
            info.compress_type = member.compress_type
            info.external_attr = member.external_attr
            info.create_system = 3
            archive.writestr(info, member.data)
    write_bytes(path, buffer.getvalue())
    refresh(bundle)
    return bundle


def forged_provenance_bundle(mutate):
    bundle = copy_of_real_bundle()
    refresh(bundle, provenance_changes=mutate)
    return bundle


def snapshot(directory):
    return {name: read_bytes(os.path.join(directory, name)) for name in sorted(os.listdir(directory))
            if os.path.isfile(os.path.join(directory, name))}
