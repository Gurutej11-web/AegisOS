"""
AegisOS Module - File Intelligence
Analyzes the filesystem for duplicate files, unused files, and large files.
"""

import os
import hashlib
import time
from collections import defaultdict
from datetime import datetime


class FileIntelligence:
    def __init__(self, resource_manager):
        self.rm = resource_manager

    def _hash_file(self, path, chunk=65536):
        h = hashlib.md5()
        try:
            with open(path, "rb") as f:
                while chunk_data := f.read(chunk):
                    h.update(chunk_data)
            return h.hexdigest()
        except (PermissionError, OSError):
            return None

    def find_duplicates(self, directory: str) -> list:
        hashes = defaultdict(list)
        for root, _, files in os.walk(directory):
            for fname in files:
                fpath = os.path.join(root, fname)
                try:
                    size = os.path.getsize(fpath)
                    if size == 0:
                        continue
                    fhash = self._hash_file(fpath)
                    if fhash:
                        hashes[(size, fhash)].append(fpath)
                except (PermissionError, OSError):
                    pass
        duplicates = [paths for paths in hashes.values() if len(paths) > 1]
        if duplicates:
            self.rm.add_event(f"Found {len(duplicates)} duplicate file group(s) in {directory}", "file")
        return duplicates

    def find_large_files(self, directory: str, min_mb=100) -> list:
        large = []
        min_bytes = min_mb * 1024 * 1024
        for root, _, files in os.walk(directory):
            for fname in files:
                fpath = os.path.join(root, fname)
                try:
                    size = os.path.getsize(fpath)
                    if size >= min_bytes:
                        large.append({"path": fpath, "size_mb": round(size / 1e6, 1)})
                except (PermissionError, OSError):
                    pass
        large.sort(key=lambda x: x["size_mb"], reverse=True)
        return large[:20]

    def find_unused_files(self, directory: str, days=30) -> list:
        cutoff = time.time() - days * 86400
        unused = []
        for root, _, files in os.walk(directory):
            for fname in files:
                fpath = os.path.join(root, fname)
                try:
                    atime = os.path.getatime(fpath)
                    if atime < cutoff:
                        unused.append({
                            "path": fpath,
                            "last_accessed": datetime.fromtimestamp(atime).strftime("%Y-%m-%d"),
                            "size_kb": round(os.path.getsize(fpath) / 1024, 1)
                        })
                except (PermissionError, OSError):
                    pass
        unused.sort(key=lambda x: x["size_kb"], reverse=True)
        return unused[:20]

    def get_temp_files(self) -> list:
        temp_dirs = [
            os.environ.get("TEMP", ""),
            os.environ.get("TMP", ""),
            r"C:\Windows\Temp"
        ]
        results = []
        for d in temp_dirs:
            if d and os.path.isdir(d):
                for root, _, files in os.walk(d):
                    for fname in files:
                        fpath = os.path.join(root, fname)
                        try:
                            size = os.path.getsize(fpath)
                            results.append({"path": fpath, "size_kb": round(size / 1024, 1)})
                        except (PermissionError, OSError):
                            pass
        results.sort(key=lambda x: x["size_kb"], reverse=True)
        return results[:30]

    def summarize_temp(self) -> dict:
        files = self.get_temp_files()
        total_mb = sum(f["size_kb"] for f in files) / 1024
        return {"count": len(files), "total_mb": round(total_mb, 2), "files": files}
