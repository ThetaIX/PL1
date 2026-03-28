# PL1: Архиватор/распаковщик на Python

Простой консольный инструмент для архивирования и распаковки.

## Возможности

- Выбор алгоритма по расширению:
  - `.zst` — zstd
  - `.bz2` — bz2
- При источнике-`директория` перед сжатием создаётся tar (через `tarfile`)
- CLI-параметры через `argparse`
- `--benchmark` для времени + размеров
- `--progress` для текстового прогресс-бара


## Использование

```bash
python archivator.py <source> <target> [--benchmark] [--progress]
```

### Примеры

Архивация файла zstd
```bash
python archivator.py t1.txt t1.zst --benchmark --progress
```

Архивация директории в tar.zst
```bash
python archivator.py myfolder archive.tar.zst --benchmark --progress
```

Распаковка zstd
```bash
python archivator.py archive.zst output.bin --benchmark --progress
```

Распаковка tar.bz2
```bash
python archivator.py archive.tar.bz2 extracted_dir --benchmark --progress
```
