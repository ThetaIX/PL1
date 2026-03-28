import argparse
import os
import subprocess
import sys
import tarfile
import tempfile
import time
from pathlib import Path
import bz2


def format_mib(n):
    return f"{n / 1024 / 1024:.2f} MiB"


def get_args():
    parser = argparse.ArgumentParser(
        description="Консольный архиватор/распаковщик с поддержкой zstd и bz2.",
        epilog="""
Примеры:
  python archivator.py data.txt data.zst --benchmark
  python archivator.py dir1 backup.tar.bz2 --progress
  python archivator.py archive.tar.zst restore_dir --benchmark
  python archivator.py file.bz2 output.txt
""",
    )
    parser.add_argument("source", help="Исходный путь: файл/директория/архив")
    parser.add_argument("target", help="Целевой путь: архив/директория/файл")
    parser.add_argument("--benchmark", action="store_true", help="Показать время работы и размеры")
    parser.add_argument("--progress", action="store_true", help="Показывать прогресс бар")
    return parser.parse_args()


def progress_line(done, total, label=""):
    if total <= 0:
        return
    width = 30
    ratio = done / total
    filled = int(width * ratio)
    rest = width - filled
    bar = "█" * filled + ">" + "░" * max(0, rest - 1)
    sys.stdout.write(f"\r{label} [{bar}] {ratio*100:5.1f}%")
    sys.stdout.flush()
    if done >= total:
        print()


def tar_pack(source, out_path):
    with tarfile.open(out_path, "w") as archive:
        archive.add(source, arcname=os.path.basename(source))


def tar_unpack(source, dest):
    os.makedirs(dest, exist_ok=True)
    with tarfile.open(source, "r") as archive:
        archive.extractall(dest)


def compress_bz2(source, dest, progress=False):
    raw = Path(source).read_bytes()
    packed = bz2.compress(raw)
    Path(dest).write_bytes(packed)
    if progress:
        progress_line(len(raw), len(raw), "bz2")


def decompress_bz2(source, dest, progress=False):
    raw = Path(source).read_bytes()
    out = bz2.decompress(raw)
    Path(dest).write_bytes(out)
    if progress:
        progress_line(len(raw), len(raw), "bz2")


def compress_zstd(source, dest, progress=False):
    raw = Path(source).read_bytes()
    total = len(raw)

    # Пробуем Python-модули
    for proto in ("compression.zstd", "zstandard"):
        try:
            module = __import__(proto, fromlist=["*"])
            break
        except ModuleNotFoundError:
            module = None
    else:
        module = None

    if module:
        comp = module.ZstdCompressor()
        chunk = 256 * 1024
        result = bytearray()
        for i in range(0, total, chunk):
            part = raw[i : i + chunk]
            result.extend(comp.compress(part))
            if progress:
                progress_line(i + len(part), total, "zstd")
        result.extend(comp.flush())
        Path(dest).write_bytes(result)
        if progress:
            print("")
        return

    # Fallback на CLI zstd
    cmd = ["zstd", "-q", "-o", str(dest), str(source)]
    try:
        subprocess.run(cmd, check=True)
    except FileNotFoundError:
        raise RuntimeError("zstd не найден, установите пакет 'zstandard' или утилиту zstd")
    if progress:
        progress_line(total, total, "zstd")


def decompress_zstd(source, dest, progress=False):
    raw = Path(source).read_bytes()
    total = len(raw)

    for proto in ("compression.zstd", "zstandard"):
        try:
            module = __import__(proto, fromlist=["*"])
            break
        except ModuleNotFoundError:
            module = None
    else:
        module = None

    if module:
        decompressor = module.ZstdDecompressor()
        chunk = 256 * 1024
        result = bytearray()
        for i in range(0, total, chunk):
            part = raw[i : i + chunk]
            result.extend(decompressor.decompress(part))
            if progress:
                progress_line(i + len(part), total, "zstd")
        Path(dest).write_bytes(result)
        if progress:
            print("")
        return

    cmd = ["zstd", "-d", "-q", "-o", str(dest), str(source)]
    try:
        subprocess.run(cmd, check=True)
    except FileNotFoundError:
        raise RuntimeError("zstd не найден, установите пакет 'zstandard' или утилиту zstd")
    if progress:
        progress_line(total, total, "zstd")


def get_size(path):
    p = Path(path)
    if p.is_file():
        return p.stat().st_size
    if p.is_dir():
        return sum(f.stat().st_size for f in p.rglob("*") if f.is_file())
    return 0


def main():
    args = get_args()
    src = Path(args.source)
    dst = Path(args.target)

    source_is_dir = src.is_dir()
    source_is_file = src.is_file()
    compress_mode = dst.suffix in [".zst", ".bz2"]
    extract_mode = src.suffix in [".zst", ".bz2"]

    if not source_is_dir and not source_is_file and not extract_mode:
        print("Источник не найден или имеет неподдерживаемый тип.")
        sys.exit(1)

    if compress_mode == extract_mode:
        print("Целевое расширение должно указывать режим (например .zst/.bz2 для архивации, при распаковке исходное расширение .zst/.bz2).")
        sys.exit(1)

    start = time.time() if args.benchmark else None

    if compress_mode:
        if source_is_dir:
            with tempfile.TemporaryDirectory() as tmp:
                tmp_tar = Path(tmp) / "tmp.tar"
                tar_pack(src, tmp_tar)
                worker_src = tmp_tar
                if dst.suffix == ".bz2":
                    compress_bz2(worker_src, dst, args.progress)
                else:
                    compress_zstd(worker_src, dst, args.progress)
        else:
            if dst.suffix == ".bz2":
                compress_bz2(src, dst, args.progress)
            else:
                compress_zstd(src, dst, args.progress)
    else:
        tar_source = src.suffixes == [".tar", ".zst"] or src.suffixes == [".tar", ".bz2"]
        if tar_source:
            with tempfile.TemporaryDirectory() as tmp:
                tmp_tar = Path(tmp) / "tmp.tar"
                if src.suffixes == [".tar", ".bz2"]:
                    decompress_bz2(src, tmp_tar, args.progress)
                else:
                    decompress_zstd(src, tmp_tar, args.progress)
                tar_unpack(tmp_tar, dst)
        else:
            if src.suffix == ".bz2":
                decompress_bz2(src, dst, args.progress)
            else:
                decompress_zstd(src, dst, args.progress)

    if args.benchmark and start is not None:
        elapsed = time.time() - start
        src_size = get_size(src)
        dst_size = get_size(dst)
        print("\n" + "=" * 45)
        print(f"Время: {elapsed:.2f} сек")
        print(f"Исходный размер: {format_mib(src_size)}")
        print(f"Итоговый размер: {format_mib(dst_size)}")
        if src_size > 0:
            print(f"Коэффициент: {dst_size/src_size:.3f}")
        print("=" * 45)


if __name__ == "__main__":
    main()
