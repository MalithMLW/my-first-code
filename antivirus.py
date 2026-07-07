#!/usr/bin/env python3
"""
GuardianAV - Advanced File Security Scanner
=============================================
A professional-grade signature + heuristic based malware scanning tool.

Features:
  - Hash-based signature detection (MD5 / SHA-256)
  - Heuristic analysis (entropy, suspicious strings, double extensions)
  - Real-time directory monitoring
  - Automatic quarantine of infected files
  - Detailed logging with timestamps
  - Clean professional CLI

Author: Built for educational / authorized use only.
DISCLAIMER: This is a learning/demo-grade scanner, not a replacement for
commercial endpoint protection. Only use on systems you own or are
authorized to test.
"""

import os
import sys
import json
import math
import shutil
import hashlib
import logging
import argparse
from datetime import datetime
from pathlib import Path

try:
    from colorama import Fore, Style, init as colorama_init
    colorama_init(autoreset=True)
except ImportError:
    class _Dummy:
        def __getattr__(self, _):
            return ""
    Fore = Style = _Dummy()

# ---------------------------------------------------------------------------
# Paths / Config
# ---------------------------------------------------------------------------
BASE_DIR = Path(__file__).resolve().parent
SIGNATURES_FILE = BASE_DIR / "signatures.json"
QUARANTINE_DIR = BASE_DIR / "quarantine"
LOG_FILE = BASE_DIR / "guardianav.log"

QUARANTINE_DIR.mkdir(exist_ok=True)

logging.basicConfig(
    filename=LOG_FILE,
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
)

SUSPICIOUS_EXTENSIONS = {
    ".exe.txt", ".pdf.exe", ".jpg.exe", ".doc.exe", ".scr", ".vbs", ".bat.exe"
}

SUSPICIOUS_STRINGS = [
    b"eval(base64_decode",
    b"powershell -enc",
    b"powershell.exe -nop -w hidden",
    b"cmd.exe /c",
    b"WScript.Shell",
    b"CreateRemoteThread",
    b"VirtualAllocEx",
    b"reg add HKLM\\Software\\Microsoft\\Windows\\CurrentVersion\\Run",
    b"/bin/sh -c",
    b"nc -e /bin/sh",
    b"bash -i >& /dev/tcp",
    b"os.system(",
    b"subprocess.Popen",
]

ENTROPY_THRESHOLD = 7.2   # Above this = likely packed/encrypted/compressed payload
MAX_STRING_SCAN_BYTES = 5 * 1024 * 1024  # only scan first 5MB for strings (perf)


# ---------------------------------------------------------------------------
# Signature Database
# ---------------------------------------------------------------------------
class SignatureDatabase:
    """Loads and manages known-malware hash signatures."""

    def __init__(self, path: Path = SIGNATURES_FILE):
        self.path = path
        self.md5_hashes = set()
        self.sha256_hashes = set()
        self._load()

    def _load(self):
        if not self.path.exists():
            self._create_default()
        with open(self.path, "r") as f:
            data = json.load(f)
        self.md5_hashes = set(h.lower() for h in data.get("md5", []))
        self.sha256_hashes = set(h.lower() for h in data.get("sha256", []))

    def _create_default(self):
        # A small starter set of well-known PUBLIC test signatures
        # (EICAR test file hashes - the industry-standard AV test string)
        default = {
            "md5": [
                "44d88612fea8a8f36de82e1278abb02f"  # EICAR test file
            ],
            "sha256": [
                "275a021bbfb6489e54d471899f7db9d1663fc695ec2fe2a2c4538aabf651fd0"  # EICAR
            ],
        }
        with open(self.path, "w") as f:
            json.dump(default, f, indent=2)

    def add_signature(self, md5=None, sha256=None):
        if md5:
            self.md5_hashes.add(md5.lower())
        if sha256:
            self.sha256_hashes.add(sha256.lower())
        self._save()

    def _save(self):
        with open(self.path, "w") as f:
            json.dump(
                {"md5": sorted(self.md5_hashes), "sha256": sorted(self.sha256_hashes)},
                f, indent=2,
            )

    def is_known_malware(self, md5_hash: str, sha256_hash: str):
        if md5_hash.lower() in self.md5_hashes:
            return True, "MD5"
        if sha256_hash.lower() in self.sha256_hashes:
            return True, "SHA256"
        return False, None


# ---------------------------------------------------------------------------
# Hashing utils
# ---------------------------------------------------------------------------
def compute_hashes(filepath: Path):
    md5 = hashlib.md5()
    sha256 = hashlib.sha256()
    try:
        with open(filepath, "rb") as f:
            while chunk := f.read(65536):
                md5.update(chunk)
                sha256.update(chunk)
    except (PermissionError, FileNotFoundError, OSError):
        return None, None
    return md5.hexdigest(), sha256.hexdigest()


def calculate_entropy(data: bytes) -> float:
    if not data:
        return 0.0
    entropy = 0.0
    length = len(data)
    freq = {}
    for byte in data:
        freq[byte] = freq.get(byte, 0) + 1
    for count in freq.values():
        p = count / length
        entropy -= p * math.log2(p)
    return entropy


# ---------------------------------------------------------------------------
# Heuristic Engine
# ---------------------------------------------------------------------------
class HeuristicEngine:
    """Detects suspicious files that don't match known signatures
    but exhibit malware-like behaviour patterns."""

    @staticmethod
    def check_double_extension(filepath: Path):
        name = filepath.name.lower()
        for ext in SUSPICIOUS_EXTENSIONS:
            if name.endswith(ext):
                return True, f"Suspicious double extension: {ext}"
        return False, None

    @staticmethod
    def check_entropy(filepath: Path):
        try:
            with open(filepath, "rb") as f:
                data = f.read(min(filepath.stat().st_size, MAX_STRING_SCAN_BYTES))
        except (PermissionError, OSError):
            return False, None
        entropy = calculate_entropy(data)
        if entropy >= ENTROPY_THRESHOLD:
            return True, f"High entropy ({entropy:.2f}) — possibly packed/encrypted"
        return False, None

    @staticmethod
    def check_suspicious_strings(filepath: Path):
        try:
            with open(filepath, "rb") as f:
                data = f.read(MAX_STRING_SCAN_BYTES)
        except (PermissionError, OSError):
            return []
        found = []
        for pattern in SUSPICIOUS_STRINGS:
            if pattern in data:
                found.append(pattern.decode(errors="ignore"))
        return found

    @classmethod
    def analyze(cls, filepath: Path):
        """Returns (is_suspicious: bool, reasons: list[str], score: int)"""
        reasons = []
        score = 0

        ext_flag, ext_reason = cls.check_double_extension(filepath)
        if ext_flag:
            reasons.append(ext_reason)
            score += 3

        ent_flag, ent_reason = cls.check_entropy(filepath)
        if ent_flag:
            reasons.append(ent_reason)
            score += 2

        strings_found = cls.check_suspicious_strings(filepath)
        if strings_found:
            reasons.append(f"Suspicious code patterns found: {', '.join(strings_found[:3])}")
            score += 2 * len(strings_found)

        # score >= 3 is treated as suspicious
        return score >= 3, reasons, score


# ---------------------------------------------------------------------------
# Scanner
# ---------------------------------------------------------------------------
class GuardianScanner:
    def __init__(self, quarantine=True):
        self.sig_db = SignatureDatabase()
        self.quarantine_enabled = quarantine
        self.stats = {"scanned": 0, "infected": 0, "suspicious": 0, "errors": 0}

    def scan_file(self, filepath: Path, verbose=True):
        filepath = Path(filepath)
        if not filepath.is_file():
            return None

        self.stats["scanned"] += 1
        md5_hash, sha256_hash = compute_hashes(filepath)

        if md5_hash is None:
            self.stats["errors"] += 1
            if verbose:
                print(f"{Fore.YELLOW}[!] Cannot read: {filepath}{Style.RESET_ALL}")
            return {"file": str(filepath), "status": "error"}

        # 1. Signature check
        is_known, match_type = self.sig_db.is_known_malware(md5_hash, sha256_hash)
        if is_known:
            self.stats["infected"] += 1
            logging.warning(f"MALWARE DETECTED (signature/{match_type}): {filepath}")
            if verbose:
                print(f"{Fore.RED}[INFECTED] {filepath}{Style.RESET_ALL}")
                print(f"    Match: known malware signature ({match_type})")
            if self.quarantine_enabled:
                self.quarantine_file(filepath)
            return {
                "file": str(filepath), "status": "infected",
                "detection": "signature", "match_type": match_type,
                "md5": md5_hash, "sha256": sha256_hash,
            }

        # 2. Heuristic check
        is_suspicious, reasons, score = HeuristicEngine.analyze(filepath)
        if is_suspicious:
            self.stats["suspicious"] += 1
            logging.warning(f"SUSPICIOUS (heuristic, score={score}): {filepath} | {reasons}")
            if verbose:
                print(f"{Fore.YELLOW}[SUSPICIOUS] {filepath} (score={score}){Style.RESET_ALL}")
                for r in reasons:
                    print(f"    - {r}")
            return {
                "file": str(filepath), "status": "suspicious",
                "detection": "heuristic", "reasons": reasons, "score": score,
                "md5": md5_hash, "sha256": sha256_hash,
            }

        if verbose:
            print(f"{Fore.GREEN}[CLEAN] {filepath}{Style.RESET_ALL}")
        return {"file": str(filepath), "status": "clean", "md5": md5_hash, "sha256": sha256_hash}

    def scan_directory(self, directory: Path, recursive=True):
        directory = Path(directory)
        print(f"{Fore.CYAN}Scanning: {directory}{Style.RESET_ALL}\n")
        results = []
        walker = os.walk(directory) if recursive else [(str(directory), [], os.listdir(directory))]
        for root, _, files in walker:
            for name in files:
                fp = Path(root) / name
                result = self.scan_file(fp)
                if result:
                    results.append(result)
        self.print_summary()
        return results

    def quarantine_file(self, filepath: Path):
        try:
            filepath = Path(filepath)
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            dest_name = f"{filepath.name}_{timestamp}.quarantined"
            dest = QUARANTINE_DIR / dest_name

            metadata = {
                "original_path": str(filepath.resolve()),
                "quarantined_at": timestamp,
            }
            shutil.move(str(filepath), str(dest))
            with open(str(dest) + ".meta.json", "w") as f:
                json.dump(metadata, f, indent=2)

            logging.info(f"Quarantined: {filepath} -> {dest}")
            print(f"    {Fore.MAGENTA}-> Quarantined to {dest}{Style.RESET_ALL}")
        except Exception as e:
            logging.error(f"Failed to quarantine {filepath}: {e}")
            print(f"    {Fore.RED}-> Quarantine failed: {e}{Style.RESET_ALL}")

    def print_summary(self):
        print(f"\n{Fore.CYAN}{'=' * 50}")
        print("SCAN SUMMARY")
        print(f"{'=' * 50}{Style.RESET_ALL}")
        print(f"  Files scanned : {self.stats['scanned']}")
        print(f"  {Fore.RED}Infected      : {self.stats['infected']}{Style.RESET_ALL}")
        print(f"  {Fore.YELLOW}Suspicious    : {self.stats['suspicious']}{Style.RESET_ALL}")
        print(f"  Errors        : {self.stats['errors']}")
        print(f"{Fore.CYAN}{'=' * 50}{Style.RESET_ALL}\n")


# ---------------------------------------------------------------------------
# Restore from quarantine
# ---------------------------------------------------------------------------
def restore_quarantine(filename: str):
    src = QUARANTINE_DIR / filename
    meta_path = QUARANTINE_DIR / (filename + ".meta.json")
    if not src.exists() or not meta_path.exists():
        print(f"{Fore.RED}Quarantine entry not found: {filename}{Style.RESET_ALL}")
        return
    with open(meta_path) as f:
        meta = json.load(f)
    dest = meta["original_path"]
    shutil.move(str(src), dest)
    meta_path.unlink()
    print(f"{Fore.GREEN}Restored to: {dest}{Style.RESET_ALL}")


def list_quarantine():
    entries = list(QUARANTINE_DIR.glob("*.quarantined"))
    if not entries:
        print("Quarantine is empty.")
        return
    print(f"{Fore.CYAN}Quarantined files:{Style.RESET_ALL}")
    for e in entries:
        print(f"  - {e.name}")


# ---------------------------------------------------------------------------
# Real-time monitoring (optional, requires: pip install watchdog)
# ---------------------------------------------------------------------------
def start_realtime_monitor(directory: str):
    try:
        from watchdog.observers import Observer
        from watchdog.events import FileSystemEventHandler
    except ImportError:
        print(f"{Fore.RED}Real-time monitoring requires the 'watchdog' package.")
        print(f"Install it with: pip install watchdog --break-system-packages{Style.RESET_ALL}")
        return

    scanner = GuardianScanner()

    class Handler(FileSystemEventHandler):
        def on_created(self, event):
            if not event.is_directory:
                print(f"\n{Fore.CYAN}[NEW FILE] {event.src_path}{Style.RESET_ALL}")
                scanner.scan_file(event.src_path)

        def on_modified(self, event):
            if not event.is_directory:
                scanner.scan_file(event.src_path, verbose=False)

    observer = Observer()
    observer.schedule(Handler(), directory, recursive=True)
    observer.start()
    print(f"{Fore.GREEN}Real-time protection active on: {directory}")
    print(f"Press Ctrl+C to stop.{Style.RESET_ALL}")
    try:
        while True:
            import time
            time.sleep(1)
    except KeyboardInterrupt:
        observer.stop()
        print(f"\n{Fore.YELLOW}Monitoring stopped.{Style.RESET_ALL}")
    observer.join()


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
BANNER = rf"""{Fore.CYAN}
  ____                     _ _             ___     __
 / ___|_   _  __ _ _ __ __| (_) __ _ _ __  / \ \   / /
| |  _| | | |/ _` | '__/ _` | |/ _` | '_ \/ _ \ \ / /
| |_| | |_| | (_| | | | (_| | | (_| | | | / ___ \ V /
 \____|\__,_|\__,_|_|  \__,_|_|\__,_|_| |_/_/   \_\_/

        Advanced File Security Scanner  v1.0
{Style.RESET_ALL}"""


def main():
    parser = argparse.ArgumentParser(
        description="GuardianAV - Advanced signature & heuristic based malware scanner"
    )
    subparsers = parser.add_subparsers(dest="command")

    scan_file_p = subparsers.add_parser("scan-file", help="Scan a single file")
    scan_file_p.add_argument("path", help="Path to file")
    scan_file_p.add_argument("--no-quarantine", action="store_true")

    scan_dir_p = subparsers.add_parser("scan-dir", help="Scan a directory")
    scan_dir_p.add_argument("path", help="Path to directory")
    scan_dir_p.add_argument("--no-recursive", action="store_true")
    scan_dir_p.add_argument("--no-quarantine", action="store_true")

    monitor_p = subparsers.add_parser("monitor", help="Real-time directory monitoring")
    monitor_p.add_argument("path", help="Directory to monitor")

    add_sig_p = subparsers.add_parser("add-signature", help="Add a known-malware hash")
    add_sig_p.add_argument("--md5", help="MD5 hash")
    add_sig_p.add_argument("--sha256", help="SHA256 hash")

    subparsers.add_parser("list-quarantine", help="List quarantined files")

    restore_p = subparsers.add_parser("restore", help="Restore a file from quarantine")
    restore_p.add_argument("filename", help="Quarantined filename")

    args = parser.parse_args()
    print(BANNER)

    if args.command == "scan-file":
        scanner = GuardianScanner(quarantine=not args.no_quarantine)
        scanner.scan_file(args.path)
        scanner.print_summary()

    elif args.command == "scan-dir":
        scanner = GuardianScanner(quarantine=not args.no_quarantine)
        scanner.scan_directory(args.path, recursive=not args.no_recursive)

    elif args.command == "monitor":
        start_realtime_monitor(args.path)

    elif args.command == "add-signature":
        db = SignatureDatabase()
        db.add_signature(md5=args.md5, sha256=args.sha256)
        print(f"{Fore.GREEN}Signature added.{Style.RESET_ALL}")

    elif args.command == "list-quarantine":
        list_quarantine()

    elif args.command == "restore":
        restore_quarantine(args.filename)

    else:
        parser.print_help()


if __name__ == "__main__":
    main()